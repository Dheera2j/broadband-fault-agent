# mock_backend.py
import re, sqlite3

SUBS = {
    "BB1001": dict(name="Ravi",  phone="+91-90000-00001", node="N1", dbox="D3"),
    "BB1004": dict(name="Anita", phone="+91-90000-00004", node="N1", dbox="D3"),
    "BB1006": dict(name="Kiran", phone="+91-90000-00006", node="N1", dbox="D3"),
    "BB1002": dict(name="Sita",  phone="+91-90000-00002", node="N2", dbox="D7"),
    "BB1005": dict(name="Mohan", phone="+91-90000-00005", node="N2", dbox="D7"),
    "BB1003": dict(name="Priya", phone="+91-90000-00003", node="N2", dbox="D9"),
}
LINES = {
    "BB1001": dict(online=False, uptime_days=0,  rx_dbm=-60.0, loss_pct=100),
    "BB1004": dict(online=False, uptime_days=0,  rx_dbm=-60.0, loss_pct=100),
    "BB1006": dict(online=False, uptime_days=0,  rx_dbm=-60.0, loss_pct=100),
    "BB1002": dict(online=True,  uptime_days=12, rx_dbm=-29.5, loss_pct=18),
    "BB1005": dict(online=True,  uptime_days=20, rx_dbm=-28.7, loss_pct=11),
    "BB1003": dict(online=False, uptime_days=47, rx_dbm=-19.2, loss_pct=0),
}
NODES = {"N1": dict(status="DOWN", zone="North"), "N2": dict(status="OK", zone="South")}

def api_line_telemetry(acct): return LINES.get(acct)
def api_node_status(node):    return NODES.get(node)
def api_reboot(acct):
    t = LINES[acct]
    ok = t["rx_dbm"] > -27
    if ok: t.update(online=True, uptime_days=0, loss_pct=0)
    return ok

def init_db():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE TABLE tech(id TEXT, name TEXT, zone TEXT, available INT, open_jobs INT)")
    db.executemany("INSERT INTO tech VALUES (?,?,?,?,?)", [
        ("T1", "Suresh", "North", 1, 2), ("T2", "Lakshmi", "North", 1, 0),
        ("T3", "Arjun",  "South", 1, 1), ("T4", "Meena",   "South", 0, 0)])
    return db

def assign_tech(db, zone):
    row = db.execute("SELECT id,name FROM tech WHERE zone=? AND available=1 "
                     "ORDER BY open_jobs LIMIT 1", (zone,)).fetchone()
    if row: db.execute("UPDATE tech SET open_jobs=open_jobs+1 WHERE id=?", (row[0],))
    return row

ISSUE_KEYWORDS = {
    "no_connection": ["no internet", "not working", "down", "no connection", "offline"],
    "slow":          ["slow", "buffering", "lag"],
    "intermittent":  ["keeps dropping", "disconnect", "intermittent", "on and off"],
}
def extract(text, account=None):
    m = re.search(r"\bBB\d{4,}\b", text, re.I)
    acct = (m.group(0).upper() if m else (account or "").upper()) or None
    low = text.lower()
    issue = next((k for k, kws in ISSUE_KEYWORDS.items() if any(w in low for w in kws)), "unspecified")
    return acct, issue

def diagnose(acct):
    sub, line = SUBS[acct], api_line_telemetry(acct)
    node = api_node_status(sub["node"])
    evidence = {"line": line, "node": {"id": sub["node"], **node}, "dbox": sub["dbox"]}
    if node["status"] != "OK":
        return "AREA_OUTAGE", "P1", evidence, f"Node {sub['node']} is {node['status']}."
    if line["rx_dbm"] < -27 or line["loss_pct"] > 5:
        bad = [a for a, s in SUBS.items() if s["dbox"] == sub["dbox"] and a != acct
               and LINES[a]["rx_dbm"] < -27]
        scope = f" {len(bad)} other line(s) on {sub['dbox']} also degraded; likely box/splitter fault." if bad else ""
        evidence["degraded_neighbours"] = bad
        return "HARDWARE_DEGRADATION", "P2" if bad else "P3", evidence, \
            f"Rx power {line['rx_dbm']} dBm (healthy > -27), loss {line['loss_pct']}%." + scope
    if not line["online"] and line["uptime_days"] > 30:
        return "ROUTER_HANG", "P3", evidence, \
            f"Optics and node healthy, CPE offline after {line['uptime_days']}d uptime."
    return "UNKNOWN", "P3", evidence, "No rule matched; manual review needed."

def sms(name, cause, action):
    if action["type"] == "REMOTE_REBOOT":
        return f"Hi {name}, we found your router had hung and restarted it remotely. Your internet should be back now. Reply if not."
    if cause == "AREA_OUTAGE":
        return f"Hi {name}, there's a network outage in your area. Our team is working on it. We'll update you once restored."
    return f"Hi {name}, we found a line fault and booked a technician visit. They'll contact you before arriving."

def bulk_notify(acct, cause, evidence, action):
    if action["type"] != "FIELD_DISPATCH" or action["dispatch"]["scope"] == "LINE":
        return []
    sub = SUBS[acct]
    key, val = ("node", sub["node"]) if action["dispatch"]["scope"] == "NODE" else ("dbox", sub["dbox"])
    return [{"account_id": a, "phone": s["phone"],
             "message": "We're aware of a fault affecting your area and a repair is in progress. No need to call us."}
            for a, s in SUBS.items() if s[key] == val and a != acct]
