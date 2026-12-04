# app.py
import streamlit as st
from graph import build_graph
from mock_backend import init_db, SUBS

@st.cache_resource
def get_app():
    return build_graph(init_db())

st.title("Broadband Fault Diagnosis & Dispatch Agent")
st.caption("Demo accounts: " + ", ".join(SUBS))

msg = st.text_area("Customer complaint", "My internet is not working since morning")
acct = st.text_input("Account number", "BB1001")

if st.button("Run agent"):
    out = get_app().invoke({"message": msg, "account_hint": acct or None})
    if out.get("error"):
        st.error(out["error"] + " No action taken.")
    else:
        st.subheader("Incident report")
        st.json(out["report"])
        st.subheader("SMS draft")
        st.code(out["sms"])
        st.subheader("Dispatch payload")
        st.json(out["action"].get("dispatch") or {"note": "Remote reboot, no dispatch needed"})
        if out["bulk"]:
            st.subheader("Bulk notifications")
            st.json(out["bulk"])
