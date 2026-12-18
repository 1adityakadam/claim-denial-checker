import streamlit as st
from claim_checker import review_claim
from agents import CLAIMS

st.set_page_config(page_title="Claim Denial Checker", layout="wide")
st.title("Claim Denial Checker")
st.caption("Check a medical claim before sending")

claim_id = st.selectbox("Claim", list(CLAIMS.keys()))

if st.button("Run review", type="primary"):
    st.session_state["result"] = review_claim(claim_id)

result = st.session_state.get("result")
if result:
    rep = result["report"]
    st.metric("Verdict", rep["verdict"].replace("_", " "))
    if rep["stop_reason"]:
        st.warning(f"Needs a billing worker: {rep['stop_reason']}")

    st.subheader("Warnings")
    if rep["warnings"]:
        st.table([{"Line": w["line_no"], "Rule": w["rule_id"], "Reason": w["reason"]} for w in rep["warnings"]])
    else:
        st.write("None")

    st.subheader("Suggested fixes")
    for f in rep["fixes"]:
        st.write(f"- ({f['rule_id']}) {f['suggestion']}")

    if rep.get("ai_note"):
        st.subheader("AI note")
        st.info(rep["ai_note"])

    st.subheader("Agent status")
    st.table([{"Agent": k, "Status": v} for k, v in result["status"].items()])
    with st.expander("Logs"):
        st.code("\n".join(result["logs"]))
