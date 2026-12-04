# test_agent.py
import copy, pytest
import mock_backend, graph

@pytest.fixture
def app():
    saved = copy.deepcopy(mock_backend.LINES)  # reboot changes line state, so restore it after each test
    yield graph.build_graph(mock_backend.init_db())
    mock_backend.LINES.clear()
    mock_backend.LINES.update(saved)

def run(app, msg, acct=None):
    return app.invoke({"message": msg, "account_hint": acct})

def test_area_outage(app):
    out = run(app, "internet not working", "BB1001")
    assert out["cause"] == "AREA_OUTAGE" and out["priority"] == "P1"
    assert out["action"]["dispatch"]["scope"] == "NODE"
    assert {b["account_id"] for b in out["bulk"]} == {"BB1004", "BB1006"}

def test_hardware_degradation(app):
    out = run(app, "Connection keeps dropping, account BB1002")
    assert out["cause"] == "HARDWARE_DEGRADATION"
    assert out["action"]["dispatch"]["scope"] == "DBOX"
    assert [b["account_id"] for b in out["bulk"]] == ["BB1005"]

def test_router_hang_reboots(app):
    out = run(app, "No internet at all. BB1003")
    assert out["action"]["type"] == "REMOTE_REBOOT"
    assert out["action"]["dispatch"] is None

def test_reboot_failure_escalates(app, monkeypatch):
    monkeypatch.setattr(graph, "api_reboot", lambda a: False)
    out = run(app, "No internet at all. BB1003")
    assert out["cause"] == "HARDWARE_DEGRADATION" and out["priority"] == "P2"
    assert out["action"]["type"] == "FIELD_DISPATCH"

def test_unknown_account_fails_safely(app):
    out = run(app, "my internet is down, account BB9999")
    assert out["error"]
    assert "action" not in out and "sms" not in out  # no ticket, no SMS
