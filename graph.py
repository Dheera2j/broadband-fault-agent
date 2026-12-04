# graph.py   (pip install langgraph)
import json, os
from datetime import datetime, timezone
from typing import TypedDict, Optional, Any
from langgraph.graph import StateGraph, END
from mock_backend import (SUBS, NODES, api_reboot, init_db, assign_tech,
                          extract, diagnose, sms, bulk_notify)

class State(TypedDict, total=False):
    message: str
    account_hint: Optional[str]
    acct: Optional[str]
    issue: str
    cause: str
    priority: str
    evidence: dict
    reason: str
    action: dict          # {type, result, dispatch}
    sms: str
    bulk: list
    report: dict
    error: str

def build_graph(db):
    # ---- nodes ----
    def extract_node(s: State):
        acct, issue = None, "unspecified"
        if os.getenv("LLM_MODEL"):  # optional LLM extraction, falls back to regex
            try:
                from langchain.chat_models import init_chat_model
                from pydantic import BaseModel
                class Out(BaseModel):
                    account_id: Optional[str] = None
                    issue: str  # no_connection | slow | intermittent | unspecified
                out = init_chat_model(os.environ["LLM_MODEL"]).with_structured_output(Out).invoke(
                    f"Extract the broadband account ID (like BB1234) and issue type "
                    f"(no_connection/slow/intermittent/unspecified) from: {s['message']}")
                acct, issue = (out.account_id or "").upper() or None, out.issue
            except Exception:
                acct = None
        if not acct or issue == "unspecified":
            r_acct, r_issue = extract(s["message"], s.get("account_hint"))
            acct, issue = acct or r_acct, r_issue if issue == "unspecified" else issue
        if acct not in SUBS:
            return {"error": f"Unknown or missing account: {acct}"}
        return {"acct": acct, "issue": issue}

    def diagnose_node(s: State):
        cause, prio, evidence, reason = diagnose(s["acct"])  # telemetry calls + rules
        return {"cause": cause, "priority": prio, "evidence": evidence, "reason": reason}

    def reboot_node(s: State):
        if api_reboot(s["acct"]):
            return {"action": dict(type="REMOTE_REBOOT", result="SUCCESS", dispatch=None)}
        # reboot failed -> escalate to hardware fault
        return {"cause": "HARDWARE_DEGRADATION", "priority": "P2",
                "reason": s["reason"] + " Remote reboot failed; escalating.",
                "action": dict(type="REBOOT_FAILED", result="FAILED", dispatch=None)}

    def dispatch_node(s: State):
        sub = SUBS[s["acct"]]
        zone = NODES[sub["node"]]["zone"]
        tech = assign_tech(db, zone)
        nb = s["evidence"].get("degraded_neighbours")
        scope = "NODE" if s["cause"] == "AREA_OUTAGE" else ("DBOX" if nb else "LINE")
        payload = {
            "ticket_id": f"TKT-{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{s['acct']}",
            "priority": s["priority"], "scope": scope, "fault_type": s["cause"],
            "account_id": s["acct"], "node_id": sub["node"], "dbox_id": sub["dbox"], "zone": zone,
            "assigned_technician": {"id": tech[0], "name": tech[1]} if tech else None,
            "status": "ASSIGNED" if tech else "QUEUED_NO_TECH_AVAILABLE",
            "evidence": {"rx_dbm": s["evidence"]["line"]["rx_dbm"],
                         "loss_pct": s["evidence"]["line"]["loss_pct"],
                         "node_status": s["evidence"]["node"]["status"]},
        }
        return {"action": dict(type="FIELD_DISPATCH", result=payload["status"], dispatch=payload)}

    def respond_node(s: State):
        a = s["action"]
        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "account_id": s["acct"], "reported_issue": s["issue"], "root_cause": s["cause"],
            "priority": s["priority"], "reasoning": s["reason"], "telemetry": s["evidence"],
            "action_taken": {"type": a["type"], "result": a["result"]},
        }
        return {"report": report,
                "sms": sms(SUBS[s["acct"]]["name"], s["cause"], a),
                "bulk": bulk_notify(s["acct"], s["cause"], s["evidence"], a)}

    # ---- routing ----
    after_extract = lambda s: "end" if s.get("error") else "diagnose"
    after_diagnose = lambda s: "reboot" if s["cause"] == "ROUTER_HANG" else "dispatch"
    after_reboot = lambda s: "respond" if s["action"]["result"] == "SUCCESS" else "dispatch"

    g = StateGraph(State)
    for name, fn in [("extract", extract_node), ("diagnose", diagnose_node), ("reboot", reboot_node),
                     ("dispatch", dispatch_node), ("respond", respond_node)]:
        g.add_node(name, fn)
    g.set_entry_point("extract")
    g.add_conditional_edges("extract", after_extract, {"diagnose": "diagnose", "end": END})
    g.add_conditional_edges("diagnose", after_diagnose, {"reboot": "reboot", "dispatch": "dispatch"})
    g.add_conditional_edges("reboot", after_reboot, {"respond": "respond", "dispatch": "dispatch"})
    g.add_edge("dispatch", "respond")
    g.add_edge("respond", END)
    return g.compile()

if __name__ == "__main__":
    app = build_graph(init_db())
    for msg, acct in [("My internet is not working since morning", "BB1001"),
                      ("Connection keeps dropping, account BB1002", None),
                      ("No internet at all. BB1003", None)]:
        print("=" * 70, "\nCOMPLAINT:", msg)
        out = app.invoke({"message": msg, "account_hint": acct})
        print(json.dumps({k: out.get(k) for k in ("error", "report", "sms", "bulk")}, indent=2, default=str))
        print("DISPATCH:", json.dumps(out.get("action", {}).get("dispatch"), indent=2))
