import html
import json
import os
import time
from datetime import datetime

import streamlit as st

import storage
from agents import CLAIMS, RULES
from pdf_reader import extract_claim, validate

st.set_page_config(page_title="Claim Denial Checker", page_icon=":material/health_and_safety:", layout="wide")

esc = html.escape
MAX_FILES = 10
PDF_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claim_pdfs")
THUMB_DPI = 18      # tiny and blurry on purpose: the preview must not show claim details
VIEW_DPI = 80
MODES = ["Upload Claim PDF", "Sample Claim", "Paste JSON"]
EXAMPLE = json.dumps(CLAIMS[next(iter(CLAIMS))], indent=2)
VERDICT = {   # label, css class
    "ready_to_send": ("Ready to Send", "ok"),
    "fix_before_sending": ("Fix Before Sending", "warn"),
    "needs_billing_worker": ("Needs Billing Worker", "bad"),
}
SOURCE = {"pdf-embedded": "PDF Embedded", "pdf-ai": "PDF (AI read)", "sample": "Sample", "json": "JSON"}
AGENTS = {   # agent -> (card title, what it is doing now)
    "ClaimReader": ("1. Claim Reader", "Reading the claim and its lines"),
    "RuleFinder": ("2. Rule Finder", "Looking up coverage rules for each procedure"),
    "InsurerCritic": ("3. Insurer Critic", "Playing the insurer and trying to reject the claim"),
    "FixWriter": ("4. Fix Writer", "Writing fixes and the AI summary"),
}

# ------------------------------------------------------------------ icons (inline SVG)


def svg(body, color="currentColor", size=20, sw=2):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round" style="flex:none">{body}</svg>')


SHIELD = '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M12 8.5v5M9.5 11h5"/>'
SHIELD_PLAIN = '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/>'
CHECK = '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>'
CROSS = '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>'
ALERT = '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18v.01"/>'
RING = '<circle cx="12" cy="12" r="9"/>'
SPIN = '<path d="M12 3a9 9 0 1 0 9 9"/>'
DASH = '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>'
STATE_ICON = {
    "Pending": svg(RING, "#94a3b8", 20), "Done": svg(CHECK, "#16a34a", 20), "Failed": svg(CROSS, "#dc2626", 20),
    "Skipped": svg(DASH, "#94a3b8", 20), "Running": '<span class="spin">' + svg(SPIN, "#2563eb", 20) + "</span>",
}

CSS = """
<style>
#MainMenu, footer {visibility:hidden;}
[data-testid="stHeader"] {background:transparent;}
.block-container {padding-top: 1.2rem; max-width: 1500px;}
/* sidebar */
[data-testid="stSidebar"] {background:#0f1b2d; border-right:0;}
[data-testid="stSidebar"] * {color:#cbd5e1;}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {border-radius:8px; padding:.45rem .7rem; margin:2px 0;}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {background:rgba(255,255,255,.07);}
[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] {background:rgba(255,255,255,.12);}
[data-testid="stSidebar"] a[aria-current="page"] * {color:#fff; font-weight:600;}
.brand {display:flex; align-items:center; gap:12px; padding:.4rem .4rem 1rem; border-bottom:1px solid rgba(255,255,255,.1); margin-bottom:.8rem;}
.brand .t {color:#fff !important; font-weight:700; font-size:1.15rem; line-height:1.2;}
.side-note {display:flex; gap:8px; align-items:center; padding:.6rem .7rem; border:1px solid rgba(255,255,255,.14);
  border-radius:8px; font-size:.78rem; margin-top:2rem;}
/* cards */
.card {background:#fff; border:1px solid #e5e7eb; border-radius:12px; padding:18px 20px; margin-bottom:14px;}
.card h3, .card h3 {margin:0 0 2px !important; padding:0 !important; font-size:1.05rem !important;}
.muted {color:#6b7280; font-size:.85rem;}
.crumb {font-size:1.25rem; color:#6b7280; padding-top:.35rem;} .crumb b {color:#111827; font-weight:600;}
.pill {display:inline-flex; align-items:center; gap:6px; padding:3px 11px; border-radius:999px; font-size:.8rem; font-weight:600;}
.pill i {width:7px; height:7px; border-radius:50%; background:currentColor; display:inline-block;}
.pill.ok {background:#dcfce7; color:#166534;} .pill.warn {background:#fef3c7; color:#92400e;}
.pill.bad {background:#fee2e2; color:#991b1b;} .pill.gray {background:#f1f5f9; color:#334155;}
.head {display:flex; align-items:center; gap:10px; flex-wrap:wrap;}
.head .title {font-size:1.6rem; font-weight:700;}
.metrics {display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:14px;}
.metric {border:1px solid #e5e7eb; border-radius:10px; padding:12px 14px; display:flex; justify-content:space-between; align-items:center;}
.metric .n {font-size:1.7rem; font-weight:700; line-height:1.1;} .metric .l {color:#6b7280; font-size:.85rem;}
.banner {display:flex; gap:14px; border-radius:12px; padding:16px 20px; margin-bottom:14px; border:1px solid;}
.banner.ok {background:#f0fdf4; border-color:#86efac;} .banner.warn {background:#fffbeb; border-color:#fcd34d;}
.banner.bad {background:#fef2f2; border-color:#fca5a5;}
.banner .m {font-weight:600;} .banner .s {color:#374151; font-size:.92rem; margin-top:8px;}
.pipe {display:grid; grid-template-columns:minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1fr); gap:6px; align-items:stretch; margin-top:12px;}
.pipe .arrow {align-self:center;}
.pstep {border:1px solid #e5e7eb; border-radius:10px; padding:10px 12px; display:flex; flex-direction:column;}
.pstep .h {display:flex; gap:8px; align-items:center; font-weight:600; font-size:.88rem; white-space:nowrap;}
.pstep .d {color:#4b5563; font-size:.85rem; margin-top:8px;} .pstep .st {color:#6b7280; font-size:.8rem;}
.pstep.running {border-color:#3b82f6; background:#eff6ff;} .pstep.failed {border-color:#fca5a5; background:#fef2f2;}
.arrow {color:#9ca3af; text-align:center;}
.spin {display:inline-flex; animation: sp 1s linear infinite;} @keyframes sp {to {transform: rotate(360deg);}}
.rev {border-top:1px solid #eef0f3; padding:12px 4px 4px;}
.rev .r1 {display:flex; justify-content:space-between; align-items:center; font-weight:600;}
.rev .r2 {color:#6b7280; font-size:.82rem; margin-top:2px;}
div[data-testid="stExpander"] {background:#fff; border-radius:12px;}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

# ------------------------------------------------------------------ small helpers


def pill(verdict):
    label, cls = VERDICT.get(verdict, (verdict, "gray"))
    return f'<span class="pill {cls}"><i></i>{esc(label)}</span>'


def risk(rep):
    n = len(rep["warnings"])
    if rep["verdict"] == "needs_billing_worker":
        return "Unassessed", "#64748b"
    return ("Low", "#16a34a") if n == 0 else (("Medium", "#d97706") if n == 1 else ("High", "#dc2626"))


def now_label():
    return datetime.now().strftime("%b %d, %Y, %H:%M")


def pretty_when(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%b %d, %Y, %H:%M")
    except Exception:
        return iso[:16]


@st.cache_resource(show_spinner=False)
def sample_pdf(cid):
    """A sample PDF's bytes, read from disk once and then shared by reference (never re-read or copied)."""
    path = os.path.join(PDF_DIR, cid + ".pdf")
    return open(path, "rb").read() if os.path.exists(path) else None


def first_page_png(pdf_bytes, dpi):
    import pymupdf   # imported here so the app starts faster
    return pymupdf.open(stream=pdf_bytes, filetype="pdf")[0].get_pixmap(dpi=dpi).tobytes("png")


@st.cache_resource(show_spinner=False)
def sample_thumb(rid):
    """Tiny blurry first-page preview of ONE sample PDF. Made only when that sample is picked, then cached."""
    data = sample_pdf(rid)
    return first_page_png(data, THUMB_DPI) if data else None


def gate():
    """The agent graph module (it pulls in langgraph). Imported on first use, not when the page loads."""
    import importlib
    return importlib.import_module("claim_checker")


@st.cache_resource(show_spinner=False)
def warm_up():
    """Load the heavy libraries in the background, but only once the user shows intent to review (picked a sample,
    pasted JSON or uploaded a file). Doing it at page load would compete with the first clicks on a slow server."""
    import importlib
    import threading

    def go():
        names = ["claim_checker", "pymupdf"]
        if os.getenv("LLM_PROVIDER", "none").strip().lower() == "anthropic" and os.getenv("ANTHROPIC_API_KEY"):
            names.append("anthropic")
        if storage.enabled():
            names.append("supabase")
        for n in names:
            try:
                importlib.import_module(n)
            except Exception:
                pass
    threading.Thread(target=go, daemon=True).start()
    return True


@st.cache_resource(ttl=120, show_spinner=False)
def load_saved(limit):
    """Saved reviews from Supabase. Only called when the user asks, then cached for two minutes."""
    return storage.recent_reviews(limit)


@st.cache_resource(ttl=300, show_spinner=False, max_entries=10)
def stored_pdf(path):
    """One stored PDF and its page image, fetched and rendered once when View PDF is clicked, then shared by reference
    (the History page and any other view reuse it). A failed fetch raises, so a failure is never cached."""
    data = storage.download(path)
    if not data:
        raise LookupError(path)
    return data, first_page_png(data, VIEW_DPI)


def steps_html(status, detail=None, live=False):
    """Four agent cards in a row (used live while running, and for the final result)."""
    cards = []
    for _, agent in gate().ORDER:
        s = status[agent]
        title, doing = AGENTS[agent]
        line = doing if s == "Running" else (detail or {}).get(agent, "Waiting" if s == "Pending" else s)
        cards.append(f'<div class="pstep {s.lower()}"><div class="h">{STATE_ICON.get(s, STATE_ICON["Pending"])}{title}</div>'
                     f'<div class="d">{esc(line)}</div><div class="st">{"" if s == "Running" else s}</div></div>')
    arrow = '<div class="arrow">&rarr;</div>'
    return '<div class="pipe">' + arrow.join(cards) + "</div>" + ('<div style="height:16px"></div>' if live else "")


def agent_details(state):
    out = {}
    for line in state["logs"]:
        name, _, text = line.partition(": ")
        out[name] = text.replace("_", " ")
    return out


def report_markdown(r):
    rep = r["state"]["report"]
    label = VERDICT.get(rep["verdict"], (rep["verdict"],))[0]
    out = [f"# Claim review: {rep['claim_id']}", "", f"- Verdict: **{label}**", f"- Source: {SOURCE.get(r['source'], r['source'])}",
           f"- Checked: {r['when']}", f"- File: {r['name']}", ""]
    if rep["stop_reason"]:
        out += [f"Needs a billing worker: {rep['stop_reason']}", ""]
    out += ["## Warnings"] + ([f"- Line {w['line_no']} ({w['rule_id']}): {w['reason']}" for w in rep["warnings"]] or ["- None"])
    out += ["", "## Suggested fixes"] + ([f"- ({f['rule_id']}) {f['suggestion']}" for f in rep["fixes"]] or ["- None needed"])
    if rep.get("ai_note"):
        out += ["", "## AI note", rep["ai_note"]]
    out += ["", "## Agent logs"] + [f"- {l}" for l in r["state"]["logs"]]
    return "\n".join(out)


def remember(r, saved):
    """Keep a per-session history so the Past Reviews panel works without Supabase."""
    rep = r["state"]["report"]
    st.session_state.setdefault("history", []).insert(0, {
        "claim_id": rep["claim_id"], "verdict": rep["verdict"], "source": r["source"], "when": r["when"], "path": None})


def saved_items(rows):
    return [{"claim_id": x["claim_id"], "verdict": x["verdict"], "source": x["source"],
             "when": pretty_when(x["created_at"]), "path": x.get("file_path")} for x in rows]


@st.dialog("Stored claim PDF", width="large")
def view_pdf(path, claim_id):
    try:
        with st.spinner("Loading this PDF"):
            data, png = stored_pdf(path)
    except Exception:
        st.error("Could not load this PDF.")
        return
    st.image(png, caption=f"{claim_id}, page 1", width="stretch")
    st.download_button("Download PDF", data, file_name=f"{claim_id}.pdf", mime="application/pdf",
                       width="stretch", icon=":material/download:")


def review_cards(items, prefix):
    for i, it in enumerate(items):
        st.markdown(f'<div class="rev"><div class="r1"><span>{esc(it["claim_id"])}</span>{pill(it["verdict"])}</div>'
                    f'<div class="r2">{esc(SOURCE.get(it["source"], it["source"]))} · {esc(it["when"])}</div></div>',
                    unsafe_allow_html=True)
        if it.get("path") and st.button("View PDF", key=f"{prefix}_{i}", width="stretch", icon=":material/visibility:"):
            view_pdf(it["path"], it["claim_id"])


# ------------------------------------------------------------------ sidebar and navigation
KEEP_KEYS = ("mode", "sample_pick", "paste_text")


def keep_inputs():
    """Streamlit forgets a widget's value when the widget is not drawn in a run (page change, other intake mode).
    Re-assigning the values at the top of each run keeps them, so nothing the user entered is thrown away."""
    for k in KEEP_KEYS:
        if k in st.session_state:
            st.session_state[k] = st.session_state[k]


def _sync_pdfs():
    """Runs when the user adds or removes uploaded PDFs: remember them so they survive a page or mode change."""
    st.session_state["kept_pdfs"] = {f.name: f.getvalue() for f in (st.session_state.get("pdfs") or [])}


def _sync_json():
    f = st.session_state.get("jsonfile")
    st.session_state["kept_json"] = f.getvalue().decode("utf-8", "replace") if f else ""


def _clear_pdfs():
    st.session_state["kept_pdfs"] = {}


def _clear_json():
    st.session_state["kept_json"] = ""


def page_checker():
    keep_inputs()
    st.session_state.setdefault("mode", MODES[0])
    results = st.session_state.get("results")
    current = results[0]["claim_id"] if results and results[0].get("claim_id") else "New review"

    # ---- top bar
    crumb, b1, b2, b3 = st.columns([5, 1.5, 1.4, 1.3])
    crumb.markdown(f'<div class="crumb">Claim Checker / <b>{esc(str(current))}</b></div>', unsafe_allow_html=True)
    for col, m in zip((b1, b2, b3), MODES):
        if col.button(m, key="mode_" + m, type="primary" if st.session_state["mode"] == m else "secondary", width="stretch"):
            st.session_state["mode"] = m
            st.session_state["open_input"] = True
            st.rerun()
    mode = st.session_state["mode"]

    # ---- input
    files, up, pasted, sample_id = [], None, "", None
    with st.expander(f"New review: {mode}", expanded=st.session_state.get("open_input", not results)):
        if mode == MODES[0]:
            st.write("Upload one or more CMS-1500 claims as text or scanned PDFs. Each claim is read from its form and checked.")
            files = st.file_uploader("Claim PDFs", type=["pdf"], accept_multiple_files=True, key="pdfs", label_visibility="collapsed", on_change=_sync_pdfs)
            files = list(st.session_state.get("kept_pdfs", {}).items())   # (name, bytes), kept across pages and modes
            if files and not st.session_state.get("pdfs"):
                st.markdown(f'<div class="muted">Kept from earlier: {esc(", ".join(n for n, _ in files))}</div>', unsafe_allow_html=True)
                st.button("Clear kept files", key="clear_pdfs", on_click=_clear_pdfs)
            st.caption(f"Up to {MAX_FILES} files at a time. Use made-up data only; this is a demo and is not set up for real patient information.")
            if len(files) > MAX_FILES:
                st.warning(f"Only the first {MAX_FILES} files will be checked.")
        elif mode == MODES[1]:
            sample_id = st.selectbox("Claim", key="sample_pick", options=list(CLAIMS.keys()))
            c, thumb = CLAIMS[sample_id], sample_thumb(sample_id)
            left, right = st.columns([4, 1.3])
            with left:
                st.markdown(f"**{sample_id}**")
                st.write(f"Patient {c['patient_ref']}, age {c['patient_age']}")
                st.write(f"Date of service {c['date_of_service']}")
                st.write("Procedures: " + ", ".join(l["procedure_code"] for l in c["lines"]))
                if thumb:
                    st.download_button("Download PDF", data=lambda: sample_pdf(sample_id), file_name=f"{sample_id}.pdf",
                                       mime="application/pdf", icon=":material/download:")
            with right:
                if thumb:
                    st.image(thumb, width=130, caption="Preview (blurred on purpose)")
                else:
                    st.info("No PDF is available for this sample claim.")
        else:
            st.write("Upload a claim as a JSON file, or paste it below. Same format as the example.")
            up = st.file_uploader("Claim file (.json)", type=["json"], key="jsonfile", on_change=_sync_json)
            if st.session_state.get("kept_json") and not up:
                st.markdown('<div class="muted">A JSON file from earlier is kept and will be used.</div>', unsafe_allow_html=True)
                st.button("Clear kept file", key="clear_json", on_click=_clear_json)
            pasted = st.text_area("Or paste claim JSON", value="", height=200, placeholder=EXAMPLE, key="paste_text")
            with st.expander("Show example format"):
                st.code(EXAMPLE, language="json")
        run = st.button("Run review", type="primary", width="stretch", disabled=(mode == MODES[0] and not files))

    if (mode == MODES[0] and files) or mode != MODES[0]:
        warm_up()   # intent shown: preload the review engine while the user finishes

    def build_jobs():
        jobs = []
        if mode == MODES[0]:
            for fname, data in files[:MAX_FILES]:
                claim, method, err = extract_claim(data)
                jobs.append({"name": fname, "claim": claim, "claim_id": claim["claim_id"] if claim else None,
                             "source": ("pdf-" + method) if method else None, "method": method, "pdf": data, "error": err})
        elif mode == MODES[1]:
            jobs.append({"name": sample_id, "claim": None, "claim_id": sample_id, "source": "sample", "method": None,
                         "pdf": None, "error": None})
        else:
            text = st.session_state.get("kept_json") or pasted.strip()
            claim, err = None, None
            if not text:
                err = "Upload a JSON file or paste a claim first."
            else:
                try:
                    claim = json.loads(text)
                    err = validate(claim)
                except json.JSONDecodeError as e:
                    err = f"That is not valid JSON: {e}"
            ok = not err
            jobs.append({"name": claim["claim_id"] if ok else "Pasted JSON", "claim": claim if ok else None,
                         "claim_id": claim["claim_id"] if ok else None, "source": "json", "method": None, "pdf": None, "error": err})
        return jobs

    def run_one(job, pause):
        G = gate()
        status, detail, final = {a: "Pending" for _, a in G.ORDER}, {}, None
        board = st.empty()
        status["ClaimReader"] = "Running"
        board.markdown(steps_html(status, live=True), unsafe_allow_html=True)
        time.sleep(pause)   # short pause so each stage is visible; the rule checks themselves take milliseconds
        for i, (_, agent, state) in enumerate(G.stream_review(job["claim_id"], job["claim"]), 1):
            final = state
            status[agent] = state["status"][agent]
            detail[agent] = (state["logs"][-1].split(": ", 1)[-1] if state["logs"] else "Done").replace("_", " ")
            nxt = G.ORDER[i][1] if i < len(G.ORDER) else None
            if nxt and status[agent] != "Failed":
                status[nxt] = "Running"
            board.markdown(steps_html(status, detail, live=True), unsafe_allow_html=True)
            if nxt:
                time.sleep(pause)
        return final

    # ---- results (Past Reviews lives on its own page)
    if run:
        st.session_state["open_input"] = False
        with st.spinner("Reading the claims"):
            jobs = build_jobs()
        good = [j for j in jobs if not j["error"]]
        out, done = [], 0
        pause = 0.3 if len(good) <= 1 else 0.1
        with st.status(f"Reviewing {len(good)} claim(s)" if good else "Nothing to review", expanded=True) as box:
            overall = st.progress(0.0, text="Starting")
            for j in jobs:
                if j["error"]:
                    st.markdown(f"**{j['name']}**")
                    (st.warning if hasattr(j["error"], "text") else st.error)(j["error"])
                    out.append({**j, "state": None, "saved": None, "when": now_label()})
                    continue
                if len(jobs) > 1:
                    st.markdown(f"**{j['name']}** ({j['claim_id']})")
                final = run_one(j, pause)
                saved = storage.save_review(j["pdf"], j["name"], j["claim"] or CLAIMS[j["claim_id"]],
                                            final["report"], j["source"]) if storage.enabled() else None
                item = {**j, "state": final, "saved": saved, "when": now_label()}
                out.append(item)
                remember(item, saved)
                done += 1
                overall.progress(done / len(good), text=f"{done} of {len(good)} claims reviewed")
            box.update(label=f"Review complete: {done} of {len(jobs)} claim(s)", state="complete", expanded=False)
        st.session_state["results"] = out
        load_saved.clear()
        st.session_state.pop("saved_rows", None)
        st.rerun()   # redraw so the top bar and Past Reviews panel show the new review

    if not results:
        st.markdown(f'<div class="card"><div class="head">{svg(SHIELD, "#1e3a6e", 28)}<div class="title">Ready when you are</div></div>'
                    '<div class="muted" style="margin-top:6px">Choose Upload Claim PDF, Sample Claim or Paste JSON above, then run a review. '
                    "Four agents check the claim the way an insurer would and tell you what to fix before sending.</div></div>",
                    unsafe_allow_html=True)
    elif len(results) == 1:
        show_result(results[0], 0)
    else:
        rows = ""
        unreadable = '<span class="pill gray">Not reviewed</span>'
        for r in results:
            rep = r["state"]["report"] if r["state"] else None
            rows += (f'<tr><td>{esc(r["name"])}</td><td>{esc(r["claim_id"] or "-")}</td>'
                     f'<td>{pill(rep["verdict"]) if rep else unreadable}</td>'
                     f'<td>{len(rep["warnings"]) if rep else "-"}</td></tr>')
        st.markdown('<div class="card"><h3>Summary</h3><div class="muted" style="margin-bottom:8px">'
                    f'{len(results)} files checked</div><table style="width:100%;border-collapse:collapse">'
                    '<thead><tr style="text-align:left;color:#6b7280;font-size:.85rem"><th>File</th><th>Claim</th>'
                    f'<th>Verdict</th><th>Warnings</th></tr></thead><tbody>{rows}</tbody></table></div>', unsafe_allow_html=True)
        for i, (tab, r) in enumerate(zip(st.tabs([r["name"] for r in results]), results)):
            with tab:
                show_result(r, i)


def show_result(r, idx):
    if r["error"]:
        if hasattr(r["error"], "text"):
            st.warning(f"{r['name']}: {r['error']}")
            with st.expander("Text read from this document"):
                st.code(r["error"].text, language=None, wrap_lines=True)
        else:
            st.error(f"{r['name']}: {r['error']}")
        return
    state = r["state"]
    rep = state["report"]
    label, cls = VERDICT.get(rep["verdict"], (rep["verdict"], "gray"))
    saved = r.get("saved")
    saved_html = ""
    if saved:
        tick = svg('<path d="M5 12.5l4.5 4.5L19 7"/>', "#166534", 13, 3)
        saved_html = (f'<span class="pill ok">Saved {tick}</span>' if saved[0]
                      else f'<span class="pill warn" title="{esc(saved[1])}">Not saved</span>')
    lines = len(r["claim"]["lines"]) if r.get("claim") else len(CLAIMS.get(rep["claim_id"], {}).get("lines", []))
    rules = sum(len(v) for v in state["found_rules"].values())
    rk, rk_color = risk(rep)

    top, exp = st.columns([4, 1])
    top.markdown(
        f'<div class="head"><span class="title">Claim {esc(rep["claim_id"])}</span>{pill(rep["verdict"])}{saved_html}</div>'
        f'<div class="muted" style="margin:4px 0 0">Source: {esc(SOURCE.get(r["source"], r["source"]))} · Checked: {esc(r["when"])}'
        f' · {lines} line item{"s" if lines != 1 else ""} · {esc(r["name"])}</div>', unsafe_allow_html=True)
    exp.download_button("Export Report", report_markdown(r), file_name=f"{rep['claim_id']}-report.md", mime="text/markdown",
                        key=f"export_{idx}", width="stretch", icon=":material/download:")
    if r.get("method") == "ai":
        st.caption("This claim was read from the PDF by AI extraction. Please check the fields.")

    st.markdown(
        '<div class="metrics">'
        f'<div class="metric"><div><div class="n">{len(rep["warnings"])}</div><div class="l">Warnings</div></div></div>'
        f'<div class="metric"><div><div class="n">{len(rep["fixes"])}</div><div class="l">Suggested Fixes</div></div></div>'
        f'<div class="metric"><div><div class="n">{rules}</div><div class="l">Rule{"s" if rules != 1 else ""} Matched</div></div></div>'
        f'<div class="metric"><div><div class="n" style="color:{rk_color}">{rk}</div><div class="l">Denial Risk</div></div>'
        f'{svg(SHIELD_PLAIN, rk_color, 40, 1.5)}</div></div>', unsafe_allow_html=True)
    st.write("")

    cid = esc(rep["claim_id"])
    if rep["verdict"] == "ready_to_send":
        icon, head = svg(CHECK, "#16a34a", 26), f"Pre-submission check passed: no rule violations found for {cid}."
    elif rep["verdict"] == "fix_before_sending":
        n = len(rep["warnings"])
        icon, head = svg(ALERT, "#d97706", 26), f"{n} warning{'s' if n != 1 else ''} found for {cid}. Fix before sending."
    else:
        icon, head = svg(ALERT, "#dc2626", 26), f"A billing worker needs to look at {cid}: {esc(rep['stop_reason'] or 'unresolved issue')}."
    summary = rep.get("ai_note") or f"Recommendation is {label} based on {rules} matched rule{'s' if rules != 1 else ''}."
    st.markdown(f'<div class="banner {cls}">{icon}<div><div class="m">{head}</div>'
                f'<div class="s">AI Summary: {esc(summary)}</div></div></div>', unsafe_allow_html=True)

    if rep["warnings"] or rep["fixes"]:
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            st.markdown('<h3 style="font-size:1.05rem;padding:0;margin:0 0 8px">Warnings</h3>', unsafe_allow_html=True)
            st.dataframe([{"Line": w["line_no"], "Rule": w["rule_id"], "Reason": w["reason"]} for w in rep["warnings"]],
                         hide_index=True, width="stretch")
        with c2, st.container(border=True):
            st.markdown('<h3 style="font-size:1.05rem;padding:0;margin:0 0 8px">Suggested fixes</h3>', unsafe_allow_html=True)
            for f in rep["fixes"]:
                st.write(f"- ({f['rule_id']}) {f['suggestion']}")

    st.markdown('<div class="card" style="margin-bottom:6px"><h3>Agent Pipeline &amp; Verification</h3>'
                '<div class="muted">4 AI agents reviewed this claim sequentially</div>'
                + steps_html(state["status"], agent_details(state)) + "</div>", unsafe_allow_html=True)

    with st.expander("Technical Agent Logs (ClaimReader, RuleFinder, InsurerCritic, FixWriter)"):
        st.code("\n".join(state["logs"]))


def page_history():
    st.markdown('<div class="crumb">Past Reviews</div>', unsafe_allow_html=True)
    saved_rows = st.session_state.get("saved_rows")
    if storage.enabled():
        label = "Refresh saved reviews" if saved_rows is not None else "Load saved reviews"
        if st.button(label, key="load_saved", icon=":material/history:"):
            load_saved.clear()
            with st.spinner("Loading saved reviews"):
                st.session_state["saved_rows"] = saved_rows = load_saved(50)
    if saved_rows is not None:
        items, kind = saved_items(saved_rows), "saved"
    else:
        items, kind = st.session_state.get("history", []), "from this visit"
        if not storage.enabled():
            st.info("Reviews are only kept for this visit. Connect Supabase to keep them (see README).")
    st.caption(f"{len(items)} {kind}")
    if not items:
        st.write("Nothing here yet." if not storage.enabled() else "Nothing here yet. Press Load saved reviews to fetch earlier ones.")
    for i, it in enumerate(items):
        with st.container(border=True):
            a, b, c, d = st.columns([2, 2, 3, 1.4])
            a.markdown(f"**{esc(it['claim_id'])}**")
            b.markdown(pill(it["verdict"]), unsafe_allow_html=True)
            c.caption(f"{SOURCE.get(it['source'], it['source'])} · {it['when']}")
            if it.get("path") and d.button("View PDF", key=f"hist_{i}", width="stretch", icon=":material/visibility:"):
                view_pdf(it["path"], it["claim_id"])


@st.cache_resource(show_spinner=False)
def rule_rows():
    return [{"Rule": r["rule_id"], "Title": r["title"], "Procedures": ", ".join(r["procedure_codes"]),
             "Check": r["kind"].replace("_", " "), "Fix": r["fix"]} for r in RULES]


def page_rules():
    st.markdown('<div class="crumb">Payer Rules</div>', unsafe_allow_html=True)
    st.caption("The coverage rules the Rule Finder and Insurer Critic use. These are made-up sample rules for the demo.")
    st.dataframe(rule_rows(), width="stretch", hide_index=True)


pages = [st.Page(page_checker, title="Claim Checker", icon=":material/assignment_turned_in:", default=True),
         st.Page(page_history, title="Past Reviews", icon=":material/history:", url_path="past-reviews"),
         st.Page(page_rules, title="Payer Rules", icon=":material/gavel:", url_path="payer-rules")]
nav = st.navigation(pages, position="hidden")
with st.sidebar:
    st.markdown(f'<div class="brand">{svg(SHIELD, "#2dd4bf", 34, 1.8)}<div class="t">Claim Denial<br>Checker</div></div>', unsafe_allow_html=True)
    for p in pages:
        st.page_link(p)
    st.markdown(f'<div class="side-note">{svg(SHIELD_PLAIN, "#94a3b8", 18)}<span>Demo. Use made-up data only.</span></div>',
                unsafe_allow_html=True)
keep_inputs()   # runs on every page, so the intake choices survive a page change
nav.run()
