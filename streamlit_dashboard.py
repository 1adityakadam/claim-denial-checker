import json
import time
import streamlit as st
from claim_checker import stream_review, ORDER
from agents import CLAIMS
from pdf_reader import extract_claim, validate
import storage

st.set_page_config(page_title="Claim Denial Checker", page_icon=":material/health_and_safety:", layout="wide")

EXAMPLE = json.dumps(CLAIMS[next(iter(CLAIMS))], indent=2)
VERDICT_STYLE = {   # label, background
    "ready_to_send": ("Ready to send", "#16a34a"),
    "fix_before_sending": ("Fix before sending", "#d97706"),
    "needs_billing_worker": ("Needs billing worker", "#dc2626"),
}
STEPS = {   # agent -> (title, what it is doing now)
    "ClaimReader": ("Claim Reader", "Reading the claim and its lines"),
    "RuleFinder": ("Rule Finder", "Looking up coverage rules for each procedure"),
    "InsurerCritic": ("Insurer Critic", "Playing the insurer and trying to reject the claim"),
    "FixWriter": ("Fix Writer", "Writing fixes and the AI summary"),
}
def _svg(body, color):
    return (f'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2" '
            f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>')


ICON = {   # inline SVG icons, one per agent state
    "Pending": _svg('<circle cx="12" cy="12" r="9"/>', "#94a3b8"),
    "Running": '<span class="spin">' + _svg('<path d="M12 3a9 9 0 1 0 9 9"/>', "#3b82f6") + "</span>",
    "Done": _svg('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>', "#16a34a"),
    "Failed": _svg('<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>', "#dc2626"),
    "Skipped": _svg('<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>', "#94a3b8"),
}
TITLE_ICON = ('<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#0f766e" stroke-width="2" '
              'stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-5px;margin-right:10px">'
              '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M12 8.5v5M9.5 11h5"/></svg>')

st.markdown("""
<style>
.block-container {padding-top: 2rem; max-width: 1150px;}
.step {display:flex; align-items:center; gap:12px; padding:10px 14px; margin:6px 0; border-radius:10px;
       border:1px solid rgba(128,128,128,.25);}
.step.running {border-color:#3b82f6; background:rgba(59,130,246,.08);}
.step.done {border-color:rgba(22,163,74,.5); background:rgba(22,163,74,.06);}
.step.failed {border-color:rgba(220,38,38,.6); background:rgba(220,38,38,.07);}
.step .t {font-weight:600;} .step .d {font-size:.85rem; opacity:.7;}
.spin {display:inline-block; animation: sp 1s linear infinite;} @keyframes sp {to {transform: rotate(360deg);}}
.pill {display:inline-block; padding:8px 18px; border-radius:999px; color:#fff; font-weight:600;}
.pill .dot {font-size:.7rem; margin-right:8px;}
.vlabel {font-size:.8rem; opacity:.7; margin-bottom:4px;}
</style>
""", unsafe_allow_html=True)


def steps_html(status, detail=None):
    out = []
    for _, agent in ORDER:
        s = status[agent]
        title, doing = STEPS[agent]
        icon = ICON.get(s, ICON["Pending"])
        desc = doing if s == "Running" else (detail or {}).get(agent, {"Pending": "Waiting", "Done": "Done", "Failed": "Failed"}.get(s, s))
        out.append(f'<div class="step {s.lower()}"><div style="display:flex">{icon}</div>'
                   f'<div><div class="t">{title}</div><div class="d">{desc}</div></div></div>')
    return "".join(out)


# ------------------------------------------------------------------ header
st.markdown(f'<h1 style="margin-bottom:0">{TITLE_ICON}Claim Denial Checker</h1>', unsafe_allow_html=True)
st.caption("Four agents check a medical claim the way an insurer would, before you send it.")

# ------------------------------------------------------------------ input
with st.container(border=True):
    tab_pdf, tab_sample, tab_json = st.tabs(["Upload claim PDF", "Sample claim", "Paste JSON"])
    with tab_pdf:
        st.write("Upload a CMS-1500 claim as a text-based PDF. The claim is read from the form and checked.")
        pdf = st.file_uploader("Claim PDF", type=["pdf"], key="pdf")
        st.caption("Use made-up data only. Real patient information should not be uploaded to a demo.")
    with tab_sample:
        sample_id = st.selectbox("Claim", list(CLAIMS.keys()))
    with tab_json:
        st.write("Upload a claim as a JSON file, or paste it below. Same format as the example.")
        up = st.file_uploader("Claim file (.json)", type=["json"])
        pasted = st.text_area("Or paste claim JSON", value="", height=200, placeholder=EXAMPLE)
        with st.expander("Show example format"):
            st.code(EXAMPLE, language="json")
    run = st.button("Run review", type="primary", use_container_width=True)

# ------------------------------------------------------------------ run with live progress
if run:
    claim, source, pdf_bytes, filename = None, "sample", None, None
    if pdf:
        pdf_bytes, filename = pdf.getvalue(), pdf.name
        with st.spinner("Reading the claim from the PDF"):
            claim, method, err = extract_claim(pdf_bytes)
        if err:
            st.error(err)
            st.stop()
        source = "pdf-" + method
        st.success(f"Claim {claim['claim_id']} read from the PDF" + (" (attached data)" if method == "embedded" else " (AI extraction, please check the result)"))
    else:
        own_text = up.getvalue().decode("utf-8", "replace") if up else pasted.strip()
        if own_text:
            try:
                claim = json.loads(own_text)
            except json.JSONDecodeError as e:
                st.error(f"That is not valid JSON: {e}")
                st.stop()
            err = validate(claim)
            if err:
                st.error(err)
                st.stop()
            source = "json"
    claim_id = claim["claim_id"] if claim else sample_id

    status = {agent: "Pending" for _, agent in ORDER}
    detail = {}
    final = None
    with st.status(f"Reviewing {claim_id}", expanded=True) as box:
        bar = st.progress(0.0, text="Starting")
        board = st.empty()
        status["ClaimReader"] = "Running"
        board.markdown(steps_html(status), unsafe_allow_html=True)
        time.sleep(0.5)   # short pause so each stage is visible; the rule checks themselves take milliseconds
        for i, (node, agent, state) in enumerate(stream_review(claim_id, claim), 1):
            final = state
            status[agent] = state["status"][agent]
            detail[agent] = state["logs"][-1].split(": ", 1)[-1] if state["logs"] else "Done"
            nxt = ORDER[i][1] if i < len(ORDER) else None
            if nxt and status[agent] != "Failed":
                status[nxt] = "Running"
            bar.progress(i / len(ORDER), text=f"{i} of {len(ORDER)} agents finished")
            board.markdown(steps_html(status, detail), unsafe_allow_html=True)
            if nxt:
                time.sleep(0.5)
        box.update(label=f"Review of {claim_id} complete", state="complete", expanded=False)
    st.session_state["result"] = final
    st.session_state["saved"] = storage.save_review(pdf_bytes, filename, claim or CLAIMS[claim_id], final["report"], source) \
        if storage.enabled() else None

# ------------------------------------------------------------------ results
result = st.session_state.get("result")
if result:
    rep = result["report"]
    label, bg = VERDICT_STYLE.get(rep["verdict"], (rep["verdict"], "#475569"))

    with st.container(border=True):
        left, right = st.columns([3, 1])
        left.subheader(f"Claim {rep['claim_id']}")
        left.caption(f"{len(rep['warnings'])} warning(s) · {len(rep['fixes'])} suggested fix(es)")
        right.markdown(
            f'<div style="text-align:right"><div class="vlabel">Verdict</div>'
            f'<span class="pill" style="background:{bg}"><span class="dot">&#9679;</span>{label}</span></div>',
            unsafe_allow_html=True)
        if rep["stop_reason"]:
            st.warning(f"Needs a billing worker: {rep['stop_reason']}")

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.subheader("Warnings")
        if rep["warnings"]:
            st.table([{"Line": w["line_no"], "Rule": w["rule_id"], "Reason": w["reason"]} for w in rep["warnings"]])
        else:
            st.success("No warnings")
    with c2, st.container(border=True):
        st.subheader("Suggested fixes")
        if rep["fixes"]:
            for f in rep["fixes"]:
                st.write(f"- ({f['rule_id']}) {f['suggestion']}")
        else:
            st.write("None needed")

    if rep.get("ai_note"):
        with st.container(border=True):
            st.subheader("AI note")
            st.info(rep["ai_note"])

    saved = st.session_state.get("saved")
    if saved:
        (st.caption if saved[0] else st.warning)(saved[1])

    with st.expander("Agent steps and logs"):
        st.markdown(steps_html(result["status"]), unsafe_allow_html=True)
        st.code("\n".join(result["logs"]))

# ------------------------------------------------------------------ history (only when Supabase is set up)
if storage.enabled():
    with st.expander("Past reviews"):
        rows = storage.recent_reviews()
        if not rows:
            st.write("Nothing saved yet.")
        for r in rows:
            link = storage.pdf_link(r["file_path"]) if r.get("file_path") else None
            st.markdown(f"**{r['claim_id']}** · {VERDICT_STYLE.get(r['verdict'], (r['verdict'],))[0]} · "
                        f"{r['created_at'][:16].replace('T', ' ')} · {r['source']}"
                        + (f" · [open PDF]({link})" if link else ""))
