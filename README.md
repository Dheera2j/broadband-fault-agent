# Broadband Fault Diagnosis and Dispatch Agent

An agent that reads a customer complaint and account number, inspects (mock) network telemetry, decides the root cause, and then either reboots the router remotely or creates a prioritised field-technician ticket.

**Live demo:** https://broadband-fault-agent-dqcodwyo8qbdcqg65tpevf.streamlit.app/

## What it produces
- Diagnostic incident report (JSON)
- Customer status SMS draft
- Field technician dispatch payload (JSON)
- Bulk notification payload for other subscribers on the same affected node or distribution box (extra credit)

## How it works
The agent is a LangGraph pipeline:

`extract -> diagnose -> (reboot | dispatch) -> respond`

1. **extract**: pulls the account ID and issue type from the complaint text. Regex by default; an optional LLM step is enabled by setting the `LLM_MODEL` environment variable (not used in the live demo).
2. **diagnose**: calls the mock telemetry functions (router uptime, optical Rx power, node status) and applies rules:
   - Node down -> `AREA_OUTAGE` (P1)
   - Rx power below -27 dBm or high packet loss -> `HARDWARE_DEGRADATION` (P2 if neighbours on the same box are also degraded, else P3)
   - Optics and node healthy but router offline after a long uptime -> `ROUTER_HANG` (P3)
3. **reboot**: sends a mock remote reboot. If it fails, the case escalates to a field ticket.
4. **dispatch**: picks the least-loaded available technician in the zone from an SQLite table and builds the ticket JSON.
5. **respond**: builds the report, SMS draft and bulk notifications.

Diagnosis and dispatch decisions are deterministic rules, not LLM output, so they are repeatable and easy to audit.

## Run it locally
```
pip install -r requirements.txt
python graph.py          # runs 3 sample complaints in the terminal
streamlit run app.py     # web UI
python -m pytest -v      # tests
```

Demo accounts: BB1001, BB1004, BB1006 (node N1, down), BB1002, BB1005 (degraded optics), BB1003 (hung router).

## Testing
`test_agent.py` has 5 pytest cases: area outage with bulk notifications, hardware degradation, router hang with auto-reboot, reboot failure escalating to a ticket, and an unknown account.

**Fails safely:** an unknown or missing account (for example BB9999) stops the graph at the first step with an error. No ticket is created, no technician is assigned and no SMS is drafted.

## Limitations
- All telemetry, subscribers and technicians are mock data, and there is no real SMS gateway.
- Thresholds (-27 dBm, 30 days uptime) are illustrative and would need tuning to real OLT/ONT specs.
- The optional LLM extraction path is untested.
- The technician database is in-memory and resets on every restart.
- Telemetry that matches no rule gives `UNKNOWN`, which is currently sent to dispatch as a P3 manual-review ticket.

## What it produces
- Diagnostic incident report (JSON)
- Customer status SMS draft
- Field technician dispatch payload (JSON)
- Bulk notification payload for other subscribers on the same affected node or distribution box (extra credit)

## How it works
The agent is a LangGraph pipeline:

`extract -> diagnose -> (reboot | dispatch) -> respond`

1. **extract**: pulls the account ID and issue type from the complaint text. Regex by default; an optional LLM step is enabled by setting the `LLM_MODEL` environment variable (not used in the live demo).
2. **diagnose**: calls the mock telemetry functions (router uptime, optical Rx power, node status) and applies rules:
   - Node down -> `AREA_OUTAGE` (P1)
   - Rx power below -27 dBm or high packet loss -> `HARDWARE_DEGRADATION` (P2 if neighbours on the same box are also degraded, else P3)
   - Optics and node healthy but router offline after a long uptime -> `ROUTER_HANG` (P3)
3. **reboot**: sends a mock remote reboot. If it fails, the case escalates to a field ticket.
4. **dispatch**: picks the least-loaded available technician in the zone from an SQLite table and builds the ticket JSON.
5. **respond**: builds the report, SMS draft and bulk notifications.

Diagnosis and dispatch decisions are deterministic rules, not LLM output, so they are repeatable and easy to audit.

## Run it locally
```
pip install -r requirements.txt
python graph.py          # runs 3 sample complaints in the terminal
streamlit run app.py     # web UI
python -m pytest -v      # tests
```

Demo accounts: BB1001, BB1004, BB1006 (node N1, down), BB1002, BB1005 (degraded optics), BB1003 (hung router).

## Testing
`test_agent.py` has 5 pytest cases: area outage with bulk notifications, hardware degradation, router hang with auto-reboot, reboot failure escalating to a ticket, and an unknown account.

**Fails safely:** an unknown or missing account (for example BB9999) stops the graph at the first step with an error. No ticket is created, no technician is assigned and no SMS is drafted.

## Limitations
- All telemetry, subscribers and technicians are mock data, and there is no real SMS gateway.
- Thresholds (-27 dBm, 30 days uptime) are illustrative and would need tuning to real OLT/ONT specs.
- The optional LLM extraction path is untested.
- The technician database is in-memory and resets on every restart.
- Telemetry that matches no rule gives `UNKNOWN`, which is currently sent to dispatch as a P3 manual-review ticket.
