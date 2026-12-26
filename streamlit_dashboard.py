import html
import json
import os
import time
from datetime import datetime

import streamlit as st

import smooth_scroll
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
    "Skipped": svg(DASH, "#94a3b8", 20), "Running": '<span class="spin">' + svg(SPIN, "#3b36f0", 20) + "</span>",
}

CSS = """
<style>
#MainMenu, footer {visibility:hidden;}
[data-testid="stHeader"] {background:transparent; pointer-events:none;}
[data-testid="stHeader"] button, [data-testid="stHeader"] a {pointer-events:auto;}
[data-testid="stMain"] {overflow-x:clip;}
[data-testid="stMainBlockContainer"] {padding-top:1.1rem; max-width:1180px; position:relative; isolation:isolate;}
/* blue-violet glow behind the top of the page: short on inner pages, tall behind the home hero */
[data-testid="stMainBlockContainer"]::before {content:""; position:absolute; z-index:-1; top:0; left:50%; width:100vw; height:420px;
  transform:translateX(-50%); pointer-events:none;
  background:radial-gradient(ellipse 62% 78% at 50% 0%, #3b36ee 0%, #433eef 45%, rgba(92,86,240,.85) 66%, rgba(150,148,247,0) 100%),
    linear-gradient(180deg, #4a47ee 0%, #7c7bf2 40%, rgba(251,251,255,0) 100%);}
[data-testid="stMainBlockContainer"]:has(.hero)::before {height:820px;}
/* top nav */
.st-key-topnav {background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.28); border-radius:16px; padding:8px 10px 8px 18px;
  backdrop-filter:blur(14px); max-width:900px; margin:0 auto;}
.brand {display:flex; align-items:center; gap:9px; color:#fff; font-weight:700; font-size:1.05rem; white-space:nowrap;}
.st-key-topnav a[data-testid="stPageLink-NavLink"] {background:transparent; padding:.25rem .5rem;}
.st-key-topnav a[data-testid="stPageLink-NavLink"] * {color:rgba(255,255,255,.78); font-size:.88rem; white-space:nowrap;}
.st-key-topnav a[data-testid="stPageLink-NavLink"]:hover * {color:#fff;}
.st-key-navon a[data-testid="stPageLink-NavLink"] * {color:#fff; font-weight:600;}
.st-key-navon a[data-testid="stPageLink-NavLink"] p {text-decoration:underline; text-underline-offset:5px;}
.st-key-topnav [data-testid="stMarkdownContainer"], [class*="st-key-box_head"] [data-testid="stMarkdownContainer"] {margin-bottom:0;}
.st-key-new_review button {background:#fff; color:#111133; border:0; font-weight:600;}
.st-key-new_review button:hover {background:#eef0ff; color:#2a25c9;}
/* hero and inner page headers */
.hero, .phead {text-align:center; color:#fff;}
.hero {padding:36px 0 44px;} .phead {padding:22px 0 30px;}
.badge {display:inline-flex; align-items:center; gap:7px; padding:5px 12px; border-radius:8px; font-size:.78rem;
  background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.3);}
.hero .h {font-size:clamp(2rem,4.6vw,3.3rem); line-height:1.08; font-weight:700; letter-spacing:-.025em; margin:18px auto 14px;}
.hero .p {max-width:560px; margin:0 auto 24px; font-size:1.05rem; line-height:1.55; color:rgba(255,255,255,.92);}
.cta {display:inline-block; background:#fff; color:#111133 !important; text-decoration:none !important; font-weight:600;
  padding:12px 30px; border-radius:10px; box-shadow:0 10px 30px rgba(20,16,120,.25);}
.cta:hover {background:#eef0ff;}
.phead .h {display:flex; justify-content:center; align-items:center; gap:12px; flex-wrap:wrap; font-size:2.1rem; font-weight:700;
  letter-spacing:-.02em; line-height:1.15;}
.phead .p {margin-top:6px; color:rgba(255,255,255,.9);}
.anchor {display:block; position:relative; top:-16px;}
/* three overlapping home cards */
.home-cards {display:grid; grid-template-columns:1fr 1.7fr 1fr; gap:14px; align-items:stretch; margin-bottom:26px;}
.glass {background:linear-gradient(180deg, rgba(255,255,255,.97), rgba(255,255,255,.82)); border:1px solid rgba(255,255,255,.9);
  border-radius:22px; padding:18px; box-shadow:0 18px 50px rgba(48,42,170,.13); min-width:0; color:#14142b;
  display:flex; flex-direction:column;}
.glass .minis, .glass .bars, .glass .chips {flex:1;}
.glass .hd {display:flex; align-items:center; gap:10px; font-weight:600; margin-bottom:14px;}
.glass .lab {font-size:.75rem; color:#6b7090;} .glass .big {font-size:2rem; font-weight:700; letter-spacing:-.02em; line-height:1.15;}
.glass .big small {font-size:.72rem; font-weight:500; color:#8a8fb0; margin-left:5px; letter-spacing:0;}
.ico {display:inline-flex; align-items:center; justify-content:center; width:38px; height:38px; border-radius:50%; flex:none; color:#fff;
  background:linear-gradient(145deg,#6b66ff,#2b24d9); box-shadow:inset 0 0 0 3px rgba(255,255,255,.28), 0 4px 10px rgba(59,54,240,.3);}
.minis {display:grid; grid-template-columns:1fr 1fr; gap:8px; margin-top:12px;}
.mini {border:1px solid #c9c8fb; border-radius:12px; padding:10px; background:rgba(238,238,255,.45);}
.mini b {display:block; font-size:1.35rem;} .mini span {font-size:.74rem; color:#6b7090; line-height:1.3; display:block;}
.bars {display:grid; grid-template-columns:repeat(3,1fr); gap:10px; margin-top:12px;}
.bar {text-align:center; font-size:.8rem; color:#4a4e6d;}
.bar .track {height:96px; display:flex; flex-direction:column; justify-content:flex-end; margin-bottom:8px;}
.bar .fill {border-radius:6px 6px 8px 8px; background:linear-gradient(180deg, rgba(232,234,252,.25), #e6e8fb);
  display:flex; align-items:flex-start; justify-content:center; padding-top:6px; font-weight:600; min-height:30px;}
.bar.top .fill {background:linear-gradient(180deg, rgba(186,200,248,.25), #9fb4f3); color:#1f1b8f;}
.chips {display:flex; flex-wrap:wrap; gap:7px; margin-top:12px; background:#f6f6fb; border-radius:14px; padding:12px; justify-content:center;
  align-content:center;}
.chips span {width:34px; height:34px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:.7rem;
  font-weight:600; color:#2a25c9; background:linear-gradient(145deg,#fff,#dddcff); border:2px solid #fff; box-shadow:0 2px 6px rgba(48,42,170,.15);}
/* intake switcher */
[data-testid="stLayoutWrapper"]:has(> .st-key-modes) {align-self:center; width:auto;}
.st-key-modes {background:#fff; border:1px solid #e8e9f6; border-radius:14px; padding:5px; width:fit-content !important; align-self:center;
  box-shadow:0 8px 24px rgba(48,42,170,.10);}
.st-key-modes button {border:0;}
/* cards */
div[data-testid="stExpander"] details {background:#fff; border:1px solid #e8e9f6; border-radius:18px; box-shadow:0 10px 30px rgba(48,42,170,.07);}
div[data-testid="stExpander"] div[data-testid="stExpander"] details {box-shadow:none; border-radius:12px;}
.card, [class*="st-key-box_"] {background:#fff; border:1px solid #e8e9f6 !important; border-radius:18px !important;
  box-shadow:0 10px 30px rgba(48,42,170,.07);}
.card {padding:18px 20px; margin-bottom:14px;}
.card h3 {margin:0 0 2px !important; padding:0 !important; font-size:1.05rem !important;}
.muted {color:#6b7090; font-size:.85rem;}
.pill {display:inline-flex; align-items:center; gap:6px; padding:3px 11px; border-radius:999px; font-size:.8rem; font-weight:600;}
.pill i {width:7px; height:7px; border-radius:50%; background:currentColor; display:inline-block;}
.pill.ok {background:#dcfce7; color:#166534;} .pill.warn {background:#fef3c7; color:#92400e;}
.pill.bad {background:#fee2e2; color:#991b1b;} .pill.gray {background:#f1f5f9; color:#334155;}
.head {display:flex; align-items:center; gap:10px; flex-wrap:wrap;}
.head .title {font-size:1.5rem; font-weight:700; letter-spacing:-.02em;}
.metrics {display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-top:6px;}
.metric {background:#fff; border:1px solid #e8e9f6; border-radius:18px; padding:14px 16px; display:flex; flex-direction:column; gap:10px;
  box-shadow:0 10px 30px rgba(48,42,170,.07);}
.metric .l {display:flex; align-items:center; gap:10px; font-weight:600; font-size:.9rem;}
.metric .n {font-size:1.9rem; font-weight:700; line-height:1.1; letter-spacing:-.02em;}
.banner {display:flex; gap:14px; border-radius:18px; padding:16px 20px; margin-bottom:14px; border:1px solid;}
.banner.ok {background:#f0fdf4; border-color:#bbf7d0;} .banner.warn {background:#fffbeb; border-color:#fde68a;}
.banner.bad {background:#fef2f2; border-color:#fecaca;}
.banner .m {font-weight:600;} .banner .s {color:#374151; font-size:.92rem; margin-top:8px;}
.pipe {display:grid; grid-template-columns:minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1fr) 16px minmax(0,1fr); gap:6px; align-items:stretch; margin-top:12px;}
.pipe .arrow {align-self:center;}
.pstep {background:#fff; border:1px solid #e1e2f5; border-radius:14px; padding:12px; display:flex; flex-direction:column;}
.pstep .h {display:flex; gap:8px; align-items:center; font-weight:600; font-size:.86rem;}
.pstep .d {color:#4a4e6d; font-size:.84rem; margin-top:8px;} .pstep .st {color:#6b7090; font-size:.8rem;}
.pstep.running {border-color:#3b36f0; background:#eeeeff;} .pstep.failed {border-color:#fca5a5; background:#fef2f2;}
.arrow {color:#a5a8c8; text-align:center;}
.spin {display:inline-flex; animation: sp 1s linear infinite;} @keyframes sp {to {transform: rotate(360deg);}}
@media (max-width: 800px) {
  .home-cards, .pipe {grid-template-columns:1fr;} .pipe .arrow {display:none;}
  .metrics {grid-template-columns:1fr 1fr;}
  .st-key-topnav a [data-testid="stIconMaterial"] {display:none;}
  .st-key-modes {gap:2px;} .st-key-modes button {padding-left:.5rem; padding-right:.5rem;} .st-key-modes button p {font-size:.85rem;}
  [data-testid="stMainBlockContainer"]:has(.hero)::before {height:760px;}
}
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


# ------------------------------------------------------------------ inputs kept across pages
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


# ------------------------------------------------------------------ layout pieces

DOC = '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>'
BARS = '<path d="M5 20v-7M12 20V5M19 20v-10"/>'
BOOK = '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11"/>'
BOLT = '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>'
WRENCH = '<path d="M14 6a4 4 0 0 0 5 5l-8 8a2.8 2.8 0 0 1-4-4z"/><path d="M14 6l3-3"/>'


def icon_badge(body):
    return f'<span class="ico">{svg(body, "#fff", 18)}</span>'


def page_header(title, subtitle, extra=""):
    """Centred white title on the gradient. `title` and `subtitle` are escaped here; `extra` must be safe markup."""
    st.markdown(f'<div class="phead"><div class="h"><span>{esc(title)}</span>{extra}</div>'
                f'<div class="p">{esc(subtitle)}</div></div>', unsafe_allow_html=True)


def hero():
    st.markdown(
        f'<div class="hero"><span class="badge">{svg(BOLT, "#fff", 14)}Demo with made-up data only</span>'
        '<div class="h">Catch claim denials<br>before you send</div>'
        '<div class="p">Four agents check each claim against payer rules, the way an insurer would, '
        'and tell you what to fix.</div>'
        '<a class="cta" href="#new-review" target="_self">Start a review</a></div>', unsafe_allow_html=True)


def home_cards():
    """Three summary cards under the hero. Every number is real: the rule book, this visit's reviews, the samples."""
    codes = {c for r in RULES for c in r["procedure_codes"]}
    kinds = {r["kind"] for r in RULES}
    history = st.session_state.get("history", [])
    counts = {v: sum(1 for h in history if h["verdict"] == v) for v in VERDICT}
    most = max(counts.values())
    bars = ""
    for verdict, (label, _) in VERDICT.items():
        n = counts[verdict]
        height = 30 + (round(66 * n / most) if most else 0)
        bars += (f'<div class="bar{" top" if most and n == most else ""}"><div class="track">'
                 f'<div class="fill" style="height:{height}px">{n}</div></div>{label}</div>')
    chips = "".join(f"<span>{esc(cid.split('-')[-1])}</span>" for cid in CLAIMS)
    note = f"review{'s' if len(history) != 1 else ''}" if history else "reviews so far"
    st.markdown(
        '<div class="home-cards">'
        f'<div class="glass"><div class="hd">{icon_badge(BOOK)}Payer rules</div><div class="lab">Sample rules loaded</div>'
        f'<div class="big">{len(RULES)}<small>rules</small></div><div class="minis">'
        f'<div class="mini"><b>{len(codes)}</b><span>Procedure codes covered</span></div>'
        f'<div class="mini"><b>{len(kinds)}</b><span>Kinds of rule check</span></div></div></div>'
        f'<div class="glass"><div class="hd">{icon_badge(BARS)}This visit</div><div class="lab">Claims checked</div>'
        f'<div class="big">{len(history)}<small>{note}</small></div><div class="bars">{bars}</div></div>'
        f'<div class="glass"><div class="hd">{icon_badge(DOC)}Sample claims</div><div class="lab">Ready to try</div>'
        f'<div class="big">{len(CLAIMS)}<small>claims</small></div><div class="chips">{chips}</div></div>'
        '</div>', unsafe_allow_html=True)


def top_nav(pages, current):
    with st.container(key="topnav", horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.markdown(f'<div class="brand">{svg(SHIELD, "#fff", 26, 1.9)}Claim Denial Checker</div>',
                    unsafe_allow_html=True, width="content")
        with st.container(horizontal=True, width="content", vertical_alignment="center"):
            for i, p in enumerate(pages):
                with st.container(key="navon" if p.title == current.title else f"navoff_{i}", width="content"):
                    st.page_link(p, icon=None, width="content")
        if st.button("New review", key="new_review"):
            st.session_state.pop("results", None)
            st.session_state["open_input"] = True
            if current.title != pages[0].title:
                st.switch_page(pages[0])
            st.rerun()


def page_checker():
    keep_inputs()
    st.session_state.setdefault("mode", MODES[0])
    results = st.session_state.get("results")

    # ---- header: the hero until something has been reviewed, then a short title
    if not results:
        hero()
        home_cards()
    elif len(results) == 1:
        rep = results[0]["state"]["report"] if results[0]["state"] else None
        page_header(f"Claim {rep['claim_id']}" if rep else results[0]["name"], "Pre-submission review",
                    pill(rep["verdict"]) if rep else "")
    else:
        page_header(f"{len(results)} files checked", "Pre-submission review")

    st.markdown('<span class="anchor" id="new-review"></span>', unsafe_allow_html=True)
    with st.container(key="modes", horizontal=True, width="content"):
        for m in MODES:
            if st.button(m, key="mode_" + m, type="primary" if st.session_state["mode"] == m else "secondary"):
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
        return
    if len(results) == 1:
        show_result(results[0], 0, titled=False)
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


def show_result(r, idx, titled=True):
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

    title = f'<span class="title">Claim {esc(rep["claim_id"])}</span>{pill(rep["verdict"])}' if titled else ""
    head = st.container(key=f"box_head_{idx}", border=True)
    top, exp = head.columns([4, 1], vertical_alignment="center")
    top.markdown(
        f'<div class="head">{title}{saved_html}</div>'
        f'<div class="muted" style="margin:4px 0 0">Source: {esc(SOURCE.get(r["source"], r["source"]))} · Checked: {esc(r["when"])}'
        f' · {lines} line item{"s" if lines != 1 else ""} · {esc(r["name"])}</div>', unsafe_allow_html=True)
    exp.download_button("Export Report", report_markdown(r), file_name=f"{rep['claim_id']}-report.md", mime="text/markdown",
                        key=f"export_{idx}", width="stretch", icon=":material/download:")
    if r.get("method") == "ai":
        st.caption("This claim was read from the PDF by AI extraction. Please check the fields.")

    tiles = [(ALERT, "Warnings", len(rep["warnings"]), ""), (WRENCH, "Suggested fixes", len(rep["fixes"]), ""),
             (BOOK, f"Rule{'s' if rules != 1 else ''} matched", rules, ""), (SHIELD_PLAIN, "Denial risk", rk, f' style="color:{rk_color}"')]
    st.markdown('<div class="metrics">' + "".join(
        f'<div class="metric"><div class="l">{icon_badge(body)}{label}</div><div class="n"{style}>{value}</div></div>'
        for body, label, value, style in tiles) + "</div>", unsafe_allow_html=True)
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
        with c1, st.container(key=f"box_warn_{idx}", border=True):
            st.markdown('<h3 style="font-size:1.05rem;padding:0;margin:0 0 8px">Warnings</h3>', unsafe_allow_html=True)
            st.dataframe([{"Line": w["line_no"], "Rule": w["rule_id"], "Reason": w["reason"]} for w in rep["warnings"]],
                         hide_index=True, width="stretch")
        with c2, st.container(key=f"box_fix_{idx}", border=True):
            st.markdown('<h3 style="font-size:1.05rem;padding:0;margin:0 0 8px">Suggested fixes</h3>', unsafe_allow_html=True)
            for f in rep["fixes"]:
                st.write(f"- ({f['rule_id']}) {f['suggestion']}")

    st.markdown('<div class="card" style="margin-bottom:6px"><h3>Agent Pipeline &amp; Verification</h3>'
                '<div class="muted">4 AI agents reviewed this claim sequentially</div>'
                + steps_html(state["status"], agent_details(state)) + "</div>", unsafe_allow_html=True)

    with st.expander("Technical Agent Logs (ClaimReader, RuleFinder, InsurerCritic, FixWriter)"):
        st.code("\n".join(state["logs"]))


def page_history():
    page_header("Past Reviews", "Claims you have checked before")
    saved_rows = st.session_state.get("saved_rows")
    panel = st.container(key="box_history", border=True)
    if storage.enabled():
        label = "Refresh saved reviews" if saved_rows is not None else "Load saved reviews"
        if panel.button(label, key="load_saved", icon=":material/history:"):
            load_saved.clear()
            with st.spinner("Loading saved reviews"):
                st.session_state["saved_rows"] = saved_rows = load_saved(50)
    if saved_rows is not None:
        items, kind = saved_items(saved_rows), "saved"
    else:
        items, kind = st.session_state.get("history", []), "from this visit"
        if not storage.enabled():
            panel.info("Reviews are only kept for this visit. Connect Supabase to keep them (see README).")
    panel.caption(f"{len(items)} {kind}")
    if not items:
        panel.write("Nothing here yet." if not storage.enabled() else "Nothing here yet. Press Load saved reviews to fetch earlier ones.")
    for i, it in enumerate(items):
        with st.container(key=f"box_hist_{i}", border=True):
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
    page_header("Payer Rules", "The coverage rules the Rule Finder and Insurer Critic use")
    with st.container(key="box_rules", border=True):
        st.caption("These are made-up sample rules for the demo.")
        st.dataframe(rule_rows(), width="stretch", hide_index=True)


pages = [st.Page(page_checker, title="Claim Checker", icon=":material/assignment_turned_in:", default=True),
         st.Page(page_history, title="Past Reviews", icon=":material/history:", url_path="past-reviews"),
         st.Page(page_rules, title="Payer Rules", icon=":material/gavel:", url_path="payer-rules")]
nav = st.navigation(pages, position="hidden")
keep_inputs()   # runs on every page, so the intake choices survive a page change
top_nav(pages, nav)
nav.run()
smooth_scroll.enable()
