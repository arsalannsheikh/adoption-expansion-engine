import os, re, json, sqlite3, html as _html, datetime as dt
import numpy as np
import pandas as pd
import streamlit as st
import time
from engine_core import *

APP_MODE = os.environ.get("APP_MODE", "live").strip().lower()
DEMO = APP_MODE == "demo"
LIVE_NAME = "Demo run" if DEMO else "Live run"
SNAPSHOT_FILE = os.environ.get("DEMO_SNAPSHOT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "demo_data", "live_runs_snapshot.csv")
SNAPSHOT_DATE = dt.date(2026, 12, 12)
TODAY = SNAPSHOT_DATE if DEMO else dt.date.today()
SNAP_NOTE = f" · snapshot as of {SNAPSHOT_DATE:%d %B %Y}" if DEMO else ""
LAB_URL = os.environ.get("LAB_URL", "https://adoption-lab.arsalansheikh.com")

ACCENT="#4469FC"; INK="#111111"; MUTED="#6B7280"; LINE="#E5E7EB"; DATA_V="d2"
LABELS = {"upgrade_conversation":"Upgrade conversation","rescue":"Rescue","adoption_enablement":"Adoption enablement","monitor":"Monitor"}
COLORS = {"upgrade_conversation":"#4469FC","rescue":"#DC2626","adoption_enablement":"#D97706","monitor":"#059669"}
SHORT = {"upgrade_conversation":"Upgrade","rescue":"Rescue","adoption_enablement":"Adoption","monitor":"Monitor"}
DOT = {"upgrade_conversation":"🔵","rescue":"🔴","adoption_enablement":"🟠","monitor":"🟢"}
ACT_HELP = {"upgrade_conversation":"Plan limit hit or Governance on Core","rescue":"Usage falling and health weak","adoption_enablement":"Seats bought but little used","monitor":"Nothing to do right now"}
PRIORITY = {"upgrade_conversation":0, "rescue":1, "adoption_enablement":2, "monitor":3}
THEME = '[theme]\nbase="light"\nprimaryColor="#4469FC"\nbackgroundColor="#F4F4F5"\nsecondaryBackgroundColor="#FFFFFF"\ntextColor="#1A1C21"\nfont="sans serif"\n'
cfg = os.path.join(os.getcwd(), ".streamlit", "config.toml"); NEW_THEME = False
try:
    cur_cfg = open(cfg).read() if os.path.exists(cfg) else ""
    if cur_cfg.strip() != THEME.strip():
        os.makedirs(os.path.dirname(cfg), exist_ok=True); open(cfg, "w").write(THEME); NEW_THEME = True
except Exception: pass
DB = DB_PATH
st.set_page_config(page_title="Adoption & Expansion Engine", page_icon="◼", layout="wide")
st.markdown("""<style>
:root{--brand:#4469FC;--brand-d:#2F52E0;--ink:#1A1C21;--muted:#667085;--line:#E4E7EC}
.stApp{background:linear-gradient(180deg,#E8EDFF 0%,#F4F4F5 360px) no-repeat,#F4F4F5}
.block-container{padding-top:2rem;max-width:1280px}
header[data-testid="stHeader"]{background:transparent}
section[data-testid="stSidebar"]{background:#fff;border-right:1px solid var(--line);box-shadow:6px 0 28px -14px rgba(16,24,40,.22)}
h1,h2,h3{letter-spacing:-0.02em;color:var(--ink)}
.hero{display:flex;align-items:center;gap:12px;margin-bottom:2px}
.hero .t{font-size:2.15rem;font-weight:800;color:var(--ink);letter-spacing:-.03em}
.sub{color:var(--muted);margin-bottom:1.2rem}
.kpi{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 18px;height:158px;box-sizing:border-box;overflow:hidden;display:flex;flex-direction:column;gap:2px;margin-bottom:10px;box-shadow:0 1px 2px rgba(16,24,40,.06),0 10px 22px -8px rgba(16,24,40,.14);transition:transform .18s ease,box-shadow .18s ease}
.kpi:hover{transform:translateY(-3px);box-shadow:0 2px 4px rgba(16,24,40,.06),0 18px 30px -10px rgba(68,105,252,.35)}
.kl{font-size:.74rem;color:var(--muted);text-transform:uppercase;letter-spacing:.06em;font-weight:600;line-height:1.25;min-height:2.5em;overflow:hidden}
.kv{font-size:1.9rem;font-weight:700;color:var(--ink);line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ks{font-size:.8rem;color:var(--muted);line-height:1.3;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.pill{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.78rem;font-weight:600}
.decision{background:#fff;border:1px solid var(--line);border-left:5px solid var(--brand);border-radius:14px;padding:18px 20px;margin:8px 0 14px 0;box-shadow:0 1px 2px rgba(16,24,40,.06),0 10px 22px -8px rgba(16,24,40,.14)}
.decision .why{margin:10px 0 6px 0;font-size:1rem;color:var(--ink)}
.decision .rec{margin:0;color:#374151}
.bar-row{display:flex;align-items:center;gap:10px;margin:7px 0;font-size:.88rem}
.bar-lab{width:150px;color:#374151}
.bar-bg{flex:1;background:#E9ECF3;border-radius:6px;height:14px;overflow:hidden}
.bar-fg{height:14px;border-radius:6px}
.bar-n{width:60px;text-align:right;color:var(--ink);font-weight:600}
table.hm{border-collapse:separate;border-spacing:4px;width:100%}
table.hm th{font-size:.74rem;color:var(--muted);font-weight:600;padding:4px}
table.hm td{text-align:center;border-radius:8px;padding:14px 4px;font-weight:700;font-size:1rem}
table.src{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:0 1px 2px rgba(16,24,40,.06),0 10px 22px -8px rgba(16,24,40,.12)}
table.src th{background:#F2F4F9;text-align:left;padding:10px 14px;font-size:.78rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
table.src td{padding:11px 14px;border-top:1px solid var(--line);font-size:.9rem;vertical-align:top}
.note{background:#EEF3FF;border:1px solid #D6E0FF;border-radius:14px;padding:14px 18px;color:#243252;font-size:.92rem;box-shadow:0 1px 2px rgba(16,24,40,.04)}
div[data-testid="stDataFrame"]{background:#fff;border:1px solid var(--line);border-radius:16px;overflow:hidden;box-shadow:0 1px 2px rgba(16,24,40,.06),0 12px 26px -10px rgba(16,24,40,.16)}
div[data-testid="stMetric"]{background:#fff;border:1px solid var(--line);border-radius:14px;padding:12px 16px;box-shadow:0 1px 2px rgba(16,24,40,.06),0 8px 18px -8px rgba(16,24,40,.12)}
[class*="st-key-card"]{background:#fff;border-radius:16px;box-shadow:0 1px 2px rgba(16,24,40,.06),0 12px 26px -10px rgba(16,24,40,.16)}
div[data-baseweb="tab-list"]{gap:6px}
button[data-baseweb="tab"]{font-weight:600;color:var(--muted);padding:10px 16px;border-radius:10px 10px 0 0;transition:color .15s ease,background .15s ease}
button[data-baseweb="tab"]:hover{color:var(--brand);background:rgba(68,105,252,.08)}
button[data-baseweb="tab"][aria-selected="true"]{color:var(--brand)}
div[data-baseweb="tab-highlight"]{background-color:var(--brand);height:3px}
div[data-baseweb="tab-border"]{background-color:var(--line)}
.stButton>button,.stDownloadButton>button{border-radius:10px;font-weight:600;transition:transform .15s ease,box-shadow .15s ease}
.stButton>button:hover,.stDownloadButton>button:hover{transform:translateY(-1px);box-shadow:0 8px 16px -8px rgba(68,105,252,.5)}
.stButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:var(--brand);border-color:var(--brand);color:#fff}
.stButton>button[kind="primary"]:hover{background:var(--brand-d);border-color:var(--brand-d)}
div[data-testid="stExpander"]{border-radius:12px;border:1px solid var(--line);background:#fff}
.brand{display:flex;align-items:center;gap:10px;margin:2px 0 18px 0}
.brand .logo{width:36px;height:36px;border-radius:11px;background:linear-gradient(135deg,#4469FC,#7C94FF);color:#fff;font-weight:800;display:flex;align-items:center;justify-content:center;box-shadow:0 8px 16px -6px rgba(68,105,252,.7)}
.brand .bt{font-weight:700;font-size:.98rem;color:var(--ink);line-height:1.15}
.brand .bs{font-size:.74rem;color:var(--muted)}
.side-h{font-size:.7rem;font-weight:700;color:var(--muted);letter-spacing:.09em;text-transform:uppercase;margin:16px 0 6px 0}
.chip{display:inline-block;padding:3px 10px;border-radius:999px;font-size:.75rem;font-weight:600;margin:2px 0 8px 0}
.chip.ok{background:#E7F6EE;color:#067647}
.chip.off{background:#F2F4F7;color:#667085}
.foot{color:#98A2B3;font-size:.76rem;text-align:center;margin:28px 0 6px 0}
.cmp{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px 16px;height:100%;box-shadow:0 1px 2px rgba(16,24,40,.05)}
.cmp .l{font-size:.72rem;font-weight:700;letter-spacing:.07em;color:var(--muted);text-transform:uppercase;margin-bottom:6px}
.cmp .t{color:#374151;font-size:.92rem;margin-top:8px;line-height:1.45}
.acct-h{font-size:1.3rem;font-weight:700;color:var(--ink);margin:0}
.acct-s{color:var(--muted);font-size:.86rem;margin:2px 0 12px 0}

.live-title{font-size:1.8rem!important;font-weight:750!important;margin:0 0 18px!important}
.toolbar-label{font-weight:700;font-size:1rem;margin:0 0 6px}
.kpi{background:#fff!important;border-top:1px solid var(--line)!important;min-height:130px;box-sizing:border-box}
.comparison{display:flex;gap:16px;align-items:stretch;margin-bottom:16px}
.comparison .cmp{flex:1;min-width:0;height:auto;padding:18px}
.eval-table{width:100%;border-collapse:separate;border-spacing:3px;table-layout:fixed;font-size:.8rem}
.eval-table th,.eval-table td{height:52px;padding:6px;text-align:center;overflow-wrap:anywhere;border-radius:7px}
.eval-table th:first-child{width:26%;text-align:left}
.eval-table thead th{color:#667085;font-size:.74rem;font-weight:600}
.eval-table tbody td{background:#f7f8fb;font-weight:600}
.st-key-card_live_bars,.st-key-card_live_matrix{min-height:330px;background:#fff}
.st-key-card_eval_scores,.st-key-card_eval_matrix{background:#fff}
@media(max-width:700px){.comparison{flex-direction:column}}

/* Unified tinted surfaces */
.kpi,.cmp,[data-testid="stMetric"],[data-testid="stVerticalBlockBorderWrapper"]>div{background:linear-gradient(135deg,#F3F1FC 0%,#F7F8FC 100%)!important;border-color:#DDDDEC!important;box-shadow:0 3px 12px rgba(61,48,113,.045)!important}
.kpi{background:linear-gradient(135deg,#F3F1FC,#F7F8FC)!important}
.evidence-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:12px}
.evidence-stat{background:#EEEFF8;border:1px solid #DDDEEE;border-radius:12px;padding:16px;min-width:0}
.evidence-stat div{font-size:.8rem;color:#667085;margin-bottom:6px}
.evidence-stat strong{font-size:1.15rem;font-weight:650;color:#302C52;overflow-wrap:anywhere}
@media(max-width:500px){.evidence-grid{grid-template-columns:1fr}}
</style>""", unsafe_allow_html=True)

def stretch(fn, *a, **kw):
    try: return fn(*a, width="stretch", **kw)
    except TypeError: return fn(*a, use_container_width=True, **kw)
def esc(s): return _html.escape(str(s))
def badge(a): return f'<span class="pill" style="background:{COLORS[a]}1A;color:{COLORS[a]}">{LABELS.get(a,a)}</span>'
def kpi(label, value, sub="", accent=None):
    edge = f' style="border-top:4px solid {accent}"' if accent else ""
    return f'<div class="kpi"{edge}><div class="kl">{label}</div><div class="kv">{value}</div><div class="ks">{sub}</div></div>'
def bars(items, total=None):
    total = total or max([v for _,v,_ in items] + [1]); h = ""
    for lab, v, col in items:
        h += f'<div class="bar-row"><div class="bar-lab">{lab}</div><div class="bar-bg"><div class="bar-fg" style="width:{100*v/total:.0f}%;background:{col}"></div></div><div class="bar-n">{v}</div></div>'
    return h
def acc_card(label, hits, n, extra=""):
    lo, hi = wilson(int(hits), int(n))
    return kpi(label, f"{hits/n:.0%}" if n else "0%", f"{int(hits)} of {int(n)} right · 95% range {lo:.0%}–{hi:.0%}{extra}")

@st.cache_resource
def get_con():
    if not os.path.exists(DB): generate(DB).close()
    return sqlite3.connect(DB, check_same_thread=False)
con = get_con()
df = pd.read_sql("select * from v_actions", con)
df["action_type"] = apply_rules(df, RULES["trend"], RULES["health"], RULES["act"], RULES["depth"])
key = pd.read_sql("select workspace_id, truth_action from ground_truth_labels", con)
truth_map = key.set_index("workspace_id").truth_action; rules_map = df.set_index("workspace_id").action_type
df["prio"] = df.action_type.map(PRIORITY)
tools = make_tools(df, con)


ENGINE_URL = os.environ.get("ENGINE_URL", "http://localhost:8001")
def engine_online(url):
    import urllib.request
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=1.5) as r_: return bool(json.loads(r_.read().decode("utf-8")).get("ok"))
    except Exception: return False
def engine_chip(url):
    st.markdown('<span class="chip ok">● Engine online</span>' if engine_online(url) else '<span class="chip off">○ Engine offline</span>', unsafe_allow_html=True)
def ensure_review_log(lc):
    lc.execute("create table if not exists review_log(run_id text, workspace_id text, decided_by text, ts text, primary key(run_id, workspace_id))"); lc.commit()

with st.sidebar:
    st.markdown('<div class="brand"><div class="logo">A</div><div><div class="bt">Adoption &amp; Expansion</div><div class="bs">Engine for GTM &amp; Operations</div></div></div>', unsafe_allow_html=True)
    if DEMO: st.markdown('<span class="chip ok">● Demo</span>', unsafe_allow_html=True)
    else:
        try: st.fragment(run_every=10)(engine_chip)(ENGINE_URL)
        except Exception: engine_chip(ENGINE_URL)
    with st.expander("How it works"):
        st.caption("Rules → AI check → Human review")

st.markdown('<div class="hero"><span class="t">Adoption &amp; Expansion Engine</span></div><div class="sub">Turns usage data into the next best action for every customer account. Built for Langdock GTM and Operations.</div>', unsafe_allow_html=True)
if NEW_THEME: st.info("Theme installed. Stop the app (Ctrl+C in Command Prompt) and start it again once to apply it.")

tab_acc, tab_live, tab_gov, tab_eval, tab_src = st.tabs(["Accounts", LIVE_NAME, "Governance list", "Eval", "Metric sources"])

def card_box(key):
    try: return st.container(border=True, key=key)
    except TypeError: return st.container(border=True)
def why_action(r):
    if r.t_governance == 1: return "Core plan with Governance switched on. Governance leaves Core on 1 January 2027."
    lim = []
    if r.t_workflow: lim.append("workflow runs at 80% or more of the monthly cap")
    if r.t_meetings: lim.append("8 or more transcribed meetings per member")
    if r.t_appshare: lim.append("apps shared with 5 people, the Core maximum")
    if lim: return "Core plan limit pressure: " + "; ".join(lim) + "."
    if r.action_type == "rescue": return f"Usage fell {abs(100*r.trend_4w):.0f}% in four weeks and the health score is {r.health_score:.0f}, below {RULES['health']}."
    if r.action_type == "adoption_enablement": return f"Only {100*r.activation:.0f}% of seats are active and {100*r.depth:.0f}% of active users go beyond chat."
    return "No rule fired: usage is steady or healthy enough to leave alone."

def page_filters(prefix):
    with st.expander("Filters"):
        cols = st.columns([2, 2, 1])
        p = cols[0].multiselect("Plan", sorted(df.plan.unique()), default=sorted(df.plan.unique()), key=prefix+"_plan")
        r = cols[1].multiselect("Route", sorted(df.route.unique()), default=sorted(df.route.unique()), format_func=lambda v: {"CSM_rollout":"CSM rollout", "low_touch":"Low touch"}.get(v,v), key=prefix+"_route")
        n = cols[2].number_input("Min seats", 0, 2000, 0, key=prefix+"_seats")
    return p, r, n

with tab_acc:
    plan, route, minseats = page_filters("accounts")
    act = st.multiselect("Rule-engine action", list(PRIORITY), default=list(PRIORITY), format_func=lambda a: LABELS[a], key="acc_act")
    f = df[df.plan.isin(plan) & df.route.isin(route) & df.action_type.isin(act) & (df.seats >= minseats)]
    days = (dt.date(2027,1,1) - TODAY).days
    st.markdown("")
    k = st.columns(4)
    k[0].markdown(kpi("Accounts", f"{len(f):,}", f"{int(f.seats.sum()):,} seats in view"), unsafe_allow_html=True)
    k[1].markdown(kpi("Average health", f"{f.health_score.mean():.1f}" if len(f) else "0", "score from 0 to 100"), unsafe_allow_html=True)
    k[2].markdown(kpi("Governance on Core", f"{int(f.t_governance.sum())}", "accounts exposed to the Core change"), unsafe_allow_html=True)
    k[3].markdown(kpi("Days to 1 Jan 2027", f"{max(days,0)}", "Governance leaves Core" + SNAP_NOTE), unsafe_allow_html=True)
    st.subheader("Recommended actions")
    cnt = f.action_type.value_counts(); tot = max(len(f), 1)
    ac = st.columns(4)
    for col, a in zip(ac, PRIORITY):
        n_ = int(cnt.get(a, 0))
        col.markdown(kpi(LABELS[a], f"{n_}", f"{100*n_/tot:.0f}% of accounts in view. {ACT_HELP[a]}", accent=COLORS[a]), unsafe_allow_html=True)
    st.subheader("Where the accounts sit")
    ch1, ch2 = st.columns([2, 3])
    try:
        import altair as alt
        dom = [LABELS[a] for a in PRIORITY]; cs = alt.Scale(domain=dom, range=[COLORS[a] for a in PRIORITY])
        try:
            sel = alt.selection_point(fields=["Action"], bind="legend"); addp = lambda ch: ch.add_params(sel)
        except AttributeError:
            sel = alt.selection_multi(fields=["Action"], bind="legend"); addp = lambda ch: ch.add_selection(sel)
        bd = pd.DataFrame({"Action":dom, "Seats":[int(f[f.action_type==a].seats.sum()) for a in PRIORITY], "Accounts":[int(cnt.get(a, 0)) for a in PRIORITY]})
        bar = alt.Chart(bd).mark_bar(cornerRadiusEnd=6, size=28).encode(
            y=alt.Y("Action:N", sort=dom, title=None), x=alt.X("Seats:Q", title="Seats in view"),
            color=alt.Color("Action:N", scale=cs, legend=None), tooltip=["Action","Accounts","Seats"]).properties(height=280)
        sd = pd.DataFrame({"Account":f.workspace_id, "Action":f.action_type.map(LABELS), "Activation":(100*f.activation).round(1), "Trend":(100*f.trend_4w).round(1),
            "Seats":f.seats, "Health":f.health_score.round(0), "Plan":f.plan})
        sc = alt.Chart(sd).mark_circle(opacity=0.85, stroke="white", strokeWidth=1).encode(
            x=alt.X("Activation:Q", title="Activation (% of seats active)"), y=alt.Y("Trend:Q", title="4-week trend (%)"),
            size=alt.Size("Seats:Q", scale=alt.Scale(range=[40, 600]), legend=None),
            color=alt.Color("Action:N", scale=cs, legend=alt.Legend(title=None, orient="bottom")),
            opacity=alt.condition(sel, alt.value(0.85), alt.value(0.12)),
            tooltip=["Account","Action","Plan","Seats","Activation","Trend","Health"]).properties(height=280)
        sc = addp(sc)
        hl = alt.Chart(pd.DataFrame({"y":[-15]})).mark_rule(strokeDash=[5, 4], color="#98A2B3").encode(y="y:Q")
        vl = alt.Chart(pd.DataFrame({"x":[25]})).mark_rule(strokeDash=[5, 4], color="#98A2B3").encode(x="x:Q")
        with ch1:
            with card_box("card_bar"):
                st.markdown("**Seats by recommended action**"); stretch(st.altair_chart, bar)
        with ch2:
            with card_box("card_scatter"):
                st.markdown("**Activation against 4-week trend**"); stretch(st.altair_chart, (sc + hl + vl).interactive())
                st.caption("Each dot is an account, sized by seats. Dashed lines mark the rule cut-offs (trend -15%, activation 25%). Click a legend entry to highlight one action; drag to pan and scroll to zoom.")
    except Exception:
        st.caption("Charts are unavailable in this environment.")
    st.subheader("All accounts")
    opts = ["All"] + [LABELS[a] for a in PRIORITY]
    try: qv = st.pills("Quick view", opts, default="All")
    except Exception: qv = st.radio("Quick view", opts, horizontal=True)
    t = f.sort_values(["prio","health_score"]).copy()
    if qv and qv != "All": t = t[t.action_type.map(LABELS) == qv]
    st.caption(f"{len(t):,} accounts. Sorted by urgency first, then by lowest health. Click a column header to re-sort.")
    show = pd.DataFrame({"Account":t.workspace_id,"Recommended action":t.action_type.map(lambda a: DOT[a]+" "+LABELS[a]),"Plan":t.plan,"Seats":t.seats,
        "Route":t.route.map({"CSM_rollout":"CSM rollout","low_touch":"Low touch"}),"Health":t.health_score,"Activation":100*t.activation,
        "Depth":100*t.depth,"4-wk trend":100*t.trend_4w})
    cc_ = {"Health":st.column_config.ProgressColumn("Health", min_value=0, max_value=100, format="%.0f"),
        "Activation":st.column_config.NumberColumn("Activation", format="%.0f%%"),
        "Depth":st.column_config.NumberColumn("Depth", format="%.0f%%"),
        "4-wk trend":st.column_config.NumberColumn("4-wk trend", format="%+.0f%%"),
        "Seats":st.column_config.NumberColumn("Seats", format="%d")}
    ev = None; sel_ok = True; sel_rows = []
    try: ev = stretch(st.dataframe, show, hide_index=True, height=460, on_select="rerun", selection_mode="single-row", column_config=cc_)
    except Exception:
        sel_ok = False; stretch(st.dataframe, show, hide_index=True, height=460, column_config=cc_)
    try: sel_rows = list(ev.selection.rows) if ev is not None else []
    except Exception: sel_rows = []
    if sel_ok: st.caption("Tick the box at the start of a row to open that account's detail.")
    st.download_button("Download this view as CSV", show.to_csv(index=False).encode("utf-8"), file_name="accounts_view.csv", mime="text/csv")
    if sel_rows and sel_rows[0] < len(show):
        wsel = show.iloc[sel_rows[0]]["Account"]; r_ = df.set_index("workspace_id").loc[wsel]; ut = tools["get_usage_trend"](workspace_id=wsel)
        st.subheader(f"Account detail: {wsel}")
        dc = st.columns(4)
        dc[0].markdown(kpi("Recommended action", SHORT[r_.action_type], ACT_HELP[r_.action_type], accent=COLORS[r_.action_type]), unsafe_allow_html=True)
        dc[1].markdown(kpi("Plan and seats", f"{r_.plan} · {int(r_.seats)}", "CSM rollout route" if r_.route == "CSM_rollout" else "Low-touch route"), unsafe_allow_html=True)
        dc[2].markdown(kpi("Activation and depth", f"{ut['activation_pct']}% · {ut['depth_pct']}%", "share of seats active · share beyond chat"), unsafe_allow_html=True)
        dc[3].markdown(kpi("4-week trend", f"{ut['trend_4w_pct']:+d}%", f"health score {r_.health_score:.0f} of 100"), unsafe_allow_html=True)
        st.markdown("**Why this action:** " + why_action(r_))
        st.line_chart(pd.DataFrame({"Active users":ut["weekly_active_users_last_8_weeks"]}), height=200)

def decision_card(o):
    return (f'<div class="decision">{badge(o["action"])} <span class="ks">&nbsp; Confidence: {esc(o.get("confidence","n/a"))}</span>'
            f'<p class="why">{esc(o.get("reason",""))}</p><p class="rec"><b>Next step:</b> {esc(o.get("recommendation",""))}</p></div>')
def render_trace(res):
    n = 0
    for name, args, out in res["trace"]:
        if name == "VALIDATION_ERROR":
            st.warning(f"Validator blocked a reply and asked the model to retry: {out}"); continue
        n += 1
        if name == "get_usage_trend":
            st.markdown(f"**Step {n} · Usage trend**")
            m = st.columns(4); m[0].metric("Seats", out["seats"]); m[1].metric("Activation", f'{out["activation_pct"]}%')
            m[2].metric("Depth beyond chat", f'{out["depth_pct"]}%'); m[3].metric("4-week trend", f'{out["trend_4w_pct"]:+d}%')
            st.line_chart(pd.DataFrame({"Active users":out["weekly_active_users_last_8_weeks"]}), height=140)
        elif name == "get_limits_and_plan":
            st.markdown(f"**Step {n} · Plan and limits**")
            m = st.columns(4); m[0].metric("Plan", out["plan"]); m[1].metric("Workflow cap used", f'{out["workflow_use_pct"]}%')
            m[2].metric("Meetings / member", out["meetings_per_member"]); m[3].metric("Governance on", str(out["governance_enabled"]))
        elif name == "get_peer_comparison":
            st.markdown(f"**Step {n} · Peer comparison**")
            if out.get("n_peers"):
                m = st.columns(3); m[0].metric("Peers compared", out["n_peers"]); m[1].metric("Peer median activation", f'{out["peer_median_activation_pct"]}%'); m[2].metric("This account's percentile", out["this_activation_percentile"])
            else: st.caption("No comparable peers.")
        else:
            st.markdown(f"**Step {n} · Plan facts**"); st.caption("Core €23.20 and Work €31.20 per seat per month; Governance leaves Core on 1 January 2027.")

with tab_eval:
    d, cm, pr, acc = evaluate(con, df)
    ok_n = int(round(acc*len(d)))
    st.markdown(f'<div class="note"><b>What this shows.</b> The simulated data was built with a known correct action for every account (the "answer key"). This tab checks how often the rule engine picks that action. It got <b>{ok_n} of {len(d)}</b> right. The key comes from the data generator, not from real customers, so treat it as a test of the logic, not proof about Langdock. <b>Note:</b> the key defines "upgrade" by the same plan-limit and Governance triggers the rules use, so the Upgrade row is correct by construction. Judge the engine on Rescue, Adoption and Monitor.</div>', unsafe_allow_html=True)
    st.markdown("")
    k = st.columns(4)
    k[0].markdown(kpi("Overall accuracy", f"{acc:.1%}", f"{ok_n} of {len(d)} accounts"), unsafe_allow_html=True)
    prx = pr[pr.action != "upgrade_conversation"]
    worst = prx.sort_values("recall").iloc[0]
    k[1].markdown(kpi("Weakest action", SHORT[worst.action], f"finds only {worst.recall:.0%} of real cases"), unsafe_allow_html=True)
    best = prx.sort_values("recall").iloc[-1]
    k[2].markdown(kpi("Strongest (excl. upgrade)", SHORT[best.action], f"finds {best.recall:.0%} of real cases"), unsafe_allow_html=True)
    hy = d[d.hybrid!=""]; k[3].markdown(kpi("Hard cases", f"{(hy.pred==hy.truth).mean():.0%}", f"accuracy on {len(hy)} tricky accounts"), unsafe_allow_html=True)
    st.caption(f"Engine settings used in this tab: Rescue if 4-week trend is at or below {RULES['trend']:.2f} and health score is below {RULES['health']}; Adoption if activation is below {RULES['act']:.2f} and depth is below {RULES['depth']:.2f}. Baselines: always guessing Monitor scores {(d.truth=='monitor').mean():.0%}; always guessing the most common action scores {d.truth.value_counts(normalize=True).iloc[0]:.0%}. The sliders further down only test alternatives; they do not change these saved settings.")
    st.markdown("")
    left, right = st.columns(2)
    with left:
        with card_box("card_eval_scores"):
            st.markdown("### Per action")
            st.caption("Precision · Recall · F1")
            h = '<table class="eval-table"><thead><tr><th>Action</th><th>Cases</th><th>Precision</th><th>Recall</th><th>F1</th></tr></thead><tbody>'
            for _, row in pr.iterrows():
                h += f'<tr><th>{SHORT[row.action]}</th><td>{int(row.support)}</td><td>{row.precision:.0%}</td><td>{row.recall:.0%}</td><td>{row.f1:.0%}</td></tr>'
            st.markdown(h+'</tbody></table>', unsafe_allow_html=True)
    with right:
        with card_box("card_eval_matrix"):
            st.markdown("### Decision matrix")
            st.caption("Rows: correct action · Columns: engine decision")
            mx = max(int(cm.values.max()), 1)
            h = '<table class="eval-table"><thead><tr><th>Correct / Pick</th>'+''.join(f'<th>{SHORT[c]}</th>' for c in cm.columns)+'</tr></thead><tbody>'
            for r_ in cm.index:
                h += f'<tr><th>{SHORT[r_]}</th>'
                for c_ in cm.columns:
                    v = int(cm.loc[r_,c_]); alpha = .08+.75*v/mx if v else .025
                    col = "68,105,252" if r_ == c_ else "220,38,38"
                    h += f'<td style="background:rgba({col},{alpha:.3f});color:{"white" if alpha>.55 else "#344054"}">{v}</td>'
                h += '</tr>'
            st.markdown(h+'</tbody></table>', unsafe_allow_html=True)
    with st.expander("Reading these results"):
        st.write("Precision: how often a recommended action is correct. Recall: how many cases needing that action were found. F1 balances both. In the matrix, blue diagonal cells are correct decisions; red cells are mistakes.")
    st.markdown("---")
    st.subheader("How to improve accuracy")
    st.markdown(f"The biggest gap is **{LABELS[worst.action]}**: the engine finds only {worst.recall:.0%} of those accounts. Try the controls below. They change the rule thresholds and recompute accuracy live.")
    st.caption("Warning: if you tune on the same accounts you score, the number looks better than it really is. So the data is split in half: tune on one half and check the other, held-out half.")
    s1 = st.columns(4)
    trend_cut = s1[0].slider("Rescue if 4-week trend is below", -0.40, 0.0, RULES["trend"], 0.01)
    health_cut = s1[1].slider("...and health score is below", 20, 70, RULES["health"], 1)
    act_cut = s1[2].slider("Adoption if activation is below", 0.10, 0.50, 0.25, 0.01)
    depth_cut = s1[3].slider("...and depth is below", 0.05, 0.40, 0.15, 0.01)
    dd = df.merge(key, on="workspace_id"); dd["split"] = np.where(np.arange(len(dd)) % 2 == 0, "tune", "holdout")
    base_pred = apply_rules(dd, -0.15, 40, 0.25, 0.15); new_pred = apply_rules(dd, trend_cut, health_cut, act_cut, depth_cut)
    res = []
    for sp, lab in [("tune","Tuning half"),("holdout","Held-out half"),(None,"All accounts")]:
        m = (dd.split == sp) if sp else np.ones(len(dd), bool)
        res.append((lab, (base_pred[m] == dd.truth_action[m]).mean(), (new_pred[m] == dd.truth_action[m]).mean()))
    kk = st.columns(3)
    for col, (lab, b0, n0) in zip(kk, res):
        col.markdown(kpi(lab, f"{n0:.1%}", f"{(n0-b0)*100:+.1f} pts vs original settings (health score below 40)"), unsafe_allow_html=True)
    st.markdown("""**Other ways to improve it**
- **Use a longer trend.** The 4-week change is noisy. A 6-week slope would catch more declining accounts.
- **Compare with similar accounts.** A fixed 25% activation cutoff misses borderline accounts. A peer-percentile cutoff adapts to account size.
- **Let the AI handle ambiguous cases.** The """ + LIVE_NAME + """ tab does this: rules decide the hard triggers, the AI second-guesses the rest, and a person settles every disagreement.
- **Test on new data.** Generate a fresh dataset with a different seed and check the accuracy again without retuning.""")

    st.markdown("---")
    st.subheader("Fresh-data test")
    st.caption("Builds a brand-new simulated dataset from a different random seed and scores the saved rule settings on it. Nothing is retuned. Choose a seed once and report what you get. Every run is logged below, so the result cannot be quietly cherry-picked.")
    fc = st.columns([1, 1, 2])
    fseed = fc[0].number_input("Seed", 1, 99999, 2026, 1)
    if fc[1].button("Run fresh-data test", type="primary"):
        d2, outs = fresh_test(int(fseed)); tr = d2.truth_action.reset_index(drop=True); ps = pd.Series(outs["saved"]); po = pd.Series(outs["original"])
        pc_ = per_class(tr, ps)
        st.session_state.setdefault("fresh_log", []).append({"Seed":int(fseed),"Accounts":len(d2),"Saved settings %":round(100*float((ps==tr).mean()),1),"Original settings %":round(100*float((po==tr).mean()),1),
            "Always-Monitor %":round(100*float((tr=="monitor").mean()),1),"Rescue recall %":round(100*float(pc_.loc[pc_.action=="rescue","recall"].iloc[0]),1)})
        st.session_state["fresh_pc"] = pc_
    flog = st.session_state.get("fresh_log")
    if flog:
        L = pd.DataFrame(flog); last = L.iloc[-1]; fk = st.columns(3)
        fk[0].markdown(kpi("Saved settings, new data", f"{last['Saved settings %']:.1f}%", f"seed {int(last['Seed'])} · {int(last['Accounts'])} accounts"), unsafe_allow_html=True)
        fk[1].markdown(kpi("Original settings, same data", f"{last['Original settings %']:.1f}%", "health score below 40"), unsafe_allow_html=True)
        fk[2].markdown(kpi("Always-Monitor baseline", f"{last['Always-Monitor %']:.0f}%", "a rule that never flags anyone"), unsafe_allow_html=True)
        pc_ = st.session_state["fresh_pc"]
        stretch(st.dataframe, pd.DataFrame({"Action":pc_.action.map(LABELS),"Real cases":pc_.support,"Precision":100*pc_.precision,"Recall":100*pc_.recall,"F1":100*pc_.f1}), hide_index=True, column_config={
            "Precision":st.column_config.ProgressColumn("Precision", min_value=0, max_value=100, format="%.0f%%"),
            "Recall":st.column_config.ProgressColumn("Recall", min_value=0, max_value=100, format="%.0f%%"),
            "F1":st.column_config.ProgressColumn("F1", min_value=0, max_value=100, format="%.0f%%")})
        st.markdown("**Every fresh-data run so far**"); stretch(st.dataframe, L, hide_index=True)
        st.caption("Same simulator, new random draw. This shows the settings are not tuned to one seed's noise. It does not show they would work on real customers.")

with tab_src:
    st.markdown("Every number in this tool is tagged by how well it is backed. **Documented** means it comes from Langdock's own pages (last checked 23 November 2026). **Assumed** is my own choice. **Unconfirmed** means I could not verify that Langdock exposes it. **Computed** means it is calculated in this app from the live run.")
    PILL = {"Documented":("#059669","#ECFDF5"),"Assumed":("#D97706","#FFFBEB"),"Unconfirmed":("#DC2626","#FEF2F2"),"Computed":("#4469FC","#EEF3FF")}
    rows = [("Seat activation","Active users in the last 2 weeks ÷ seats","Documented","Active-user definition from admin docs; the healthy level is assumed"),
        ("Depth","Share of active users using more than chat","Documented","Agents, skills and add-ins are tracked in Langdock analytics; weights are assumed"),
        ("Trend","Average of last 2 weeks vs 2 weeks, 4 weeks earlier","Assumed","Langdock shows DAU/WAU/MAU; the cutoff for 'declining' is my choice"),
        ("Workflow cap","2,500 runs (Core) or 10,000 (Work) per month","Documented","Langdock pricing page; the 80% trigger is assumed"),
        ("Meetings","10 transcribed meetings per member on Core","Documented","Cap on pricing page"),
        ("Meetings data","Meetings per member per account","Unconfirmed","Not confirmed that Langdock exposes it per workspace"),
        ("App sharing","Up to 5 people per app on Core","Documented","Cap on pricing page"),
        ("Governance","Included in Core only until 1 January 2027, part of Work afterwards","Documented","Langdock pricing page and facts page"),
        ("Governance usage","Which Core workspaces use it","Unconfirmed","Not confirmed that Langdock sees this per workspace"),
        ("Seat prices","Core €23.20 and Work €31.20 per seat per month on annual billing for seats 1-50. Core €19.20 / €15.20 / €12.80 and Work €25.80 / €20.72 / €17.80 for seats 51-250 / 251-550 / 551+","Documented","Langdock pricing page. Each price applies only to the seats inside its band. Monthly billing is €29 and €39. List prices, before any discount, excluding VAT"),
        ("Routing","250+ seats go to the rollout program","Documented","Langdock rollout playbook: advanced rollout support starts at 250 licenses"),
        ("Rescue rule","Trend at or below -15% and health score below 60","Assumed","Cutoff chosen by tuning on simulated data and checking a held-out half; not validated on real customers"),
        ("Data snapshot","Simulated usage as of 9 November 2026","Assumed","Generated by a simulation, not real customers"),
        ("All usage numbers","Everything else in the tables","Assumed","Generated by a simulation, not real customers"),
        ("Decided automatically","Accounts where a plan rule decided, or the rules and the AI agreed","Computed",f"{LIVE_NAME} tab"),
        ("Needs review","Accounts where the rules and the AI disagreed, or the AI gave no valid answer after retries","Computed",f"{LIVE_NAME} tab"),
        ("AI valid-answer rate","Valid AI answers ÷ accounts sent to the AI (plan-rule accounts skip the AI)","Computed",f"{LIVE_NAME} tab. A valid answer passed the validator: correct JSON, a known action, and no numbers that are not in the data"),
        ("Final accuracy vs key","Share of final decisions that match the simulated answer key. A reviewed account counts the person's choice; every other account counts the rule's decision","Computed",f"{LIVE_NAME} tab. Mostly reflects the rule engine until accounts are reviewed. The key is simulated, not real customers"),
        ("Reviewer sided with","Among reviewed accounts where rules and AI disagreed: how often the person chose the AI, the rules, or neither","Computed",f"{LIVE_NAME} tab. Bulk decisions are not counted")]
    h = "<table class='src'><tr><th>Metric</th><th>Definition</th><th>Status</th><th>Source and caveat</th></tr>"
    for mname, dfn, status, src_ in rows:
        fg, bg = PILL[status]
        h += f"<tr><td><b>{mname}</b></td><td>{dfn}</td><td><span class='pill' style='background:{bg};color:{fg}'>{status}</span></td><td>{src_}</td></tr>"
    st.markdown(h + "</table>", unsafe_allow_html=True)

PRICE_BANDS = [(50, 23.20, 31.20), (200, 19.20, 25.80), (300, 15.20, 20.72), (None, 12.80, 17.80)]  # (seats in band, Core, Work) annual billing, standard seat
def seat_cost(seats, plan_):
    left = int(seats); tot = 0.0
    for size, core_p, work_p in PRICE_BANDS:
        take = left if size is None else min(left, size)
        tot += take * (core_p if plan_ == "core" else work_p); left -= take
        if left <= 0: break
    return tot
def work_uplift(seats): return seat_cost(seats, "work") - seat_cost(seats, "core")

with tab_gov:
    gv = df[df.t_governance == 1].sort_values("seats", ascending=False).copy()
    days_left = max((dt.date(2027,1,1) - TODAY).days, 0)
    gv["uplift"] = gv.seats.map(work_uplift); gv["flat"] = gv.seats * PLAN_FACTS["work_minus_core_eur"]
    st.markdown('<div class="note"><b>Governance deadline list.</b> Governance is included in Core only until 1 January 2027 and is part of Work afterwards. These Core accounts have Governance switched on, so each one either moves to Work or loses it. Ranked by extra revenue, largest first.</div>', unsafe_allow_html=True)
    st.markdown("")
    try: gr = st.pills("Route", ["All", "CSM rollout", "Low touch"], default="All", key="gov_route")
    except Exception: gr = st.radio("Route", ["All", "CSM rollout", "Low touch"], horizontal=True, key="gov_route")
    if gr == "CSM rollout": gv = gv[gv.route == "CSM_rollout"]
    elif gr == "Low touch": gv = gv[gv.route == "low_touch"]
    gv = gv.sort_values("uplift", ascending=False)
    gk = st.columns(4)
    gk[0].markdown(kpi("Core accounts with Governance", f"{len(gv)}", "accounts at risk of losing the feature"), unsafe_allow_html=True)
    gk[1].markdown(kpi("Seats involved", f"{int(gv.seats.sum()):,}", "all seats in these workspaces"), unsafe_allow_html=True)
    gk[2].markdown(kpi("Illustrative extra revenue", f"€{gv.uplift.sum():,.0f}", f"per month, €{12*gv.uplift.sum():,.0f} per year, if every seat moves to Work"), unsafe_allow_html=True)
    gk[3].markdown(kpi("Days left", f"{days_left}", "until 1 January 2027" + SNAP_NOTE), unsafe_allow_html=True)
    gt = pd.DataFrame({"Account":gv.workspace_id,"Seats":gv.seats,"Route":gv.route.map({"CSM_rollout":"CSM rollout","low_touch":"Low touch"}),"Health":gv.health_score,
        "Current rule action":gv.action_type.map(LABELS),"Extra €/month (illustrative)":gv.uplift,"Extra €/seat":gv.uplift / gv.seats})
    st.markdown("")
    stretch(st.dataframe, gt, hide_index=True, height=420, column_config={"Extra €/month (illustrative)":st.column_config.NumberColumn(format="€%.0f"),
        "Extra €/seat":st.column_config.NumberColumn(format="€%.2f"),
        "Health":st.column_config.ProgressColumn("Health", min_value=0, max_value=100, format="%.0f")})
    st.download_button("Download as CSV", gt.to_csv(index=False).encode("utf-8"), file_name="governance_deadline_list.csv", mime="text/csv")
    st.caption(f"Uses Langdock's published annual-billing list prices per standard seat. Each price applies only to the seats inside its band, so the gap shrinks for large teams: €8.00 per seat for seats 1-50, €6.60 for 51-250, €5.52 for 251-550, €5.00 above. A flat €8.00 per seat would give €{gv.flat.sum():,.0f} per month for this list. Real contracts and discounts will differ, so treat the euro figure as an upper-bound illustration. Whether Langdock can see Governance use per workspace is unconfirmed (see Metric sources).")

def matrix_html(cm):
    mx = max(int(cm.values.max()), 1)
    h = '<table class="hm"><tr><th></th>' + "".join(f"<th>AI: {SHORT[c]}</th>" for c in cm.columns) + "</tr>"
    for r_ in cm.index:
        h += f"<tr><th style='text-align:right'>Rules: {SHORT[r_]}</th>"
        for c_ in cm.columns:
            v = int(cm.loc[r_, c_]); a = 0.08 + 0.85*v/mx; col = "68,105,252" if r_ == c_ else "217,119,6"
            h += f"<td style='background:rgba({col},{a if v else 0.04:.2f});color:{'#fff' if a>0.55 and v else '#111'}'>{v}</td>"
        h += "</tr>"
    return h + "</table>"

KIND_COLORS = {"Plan rule decided":"#4469FC", "Rules and AI agree":"#059669", "Rules and AI disagree":"#D97706", "AI gave no valid answer":"#DC2626"}
STATE_ORDER = {"Needs review":0, "Automatic":1, "Reviewed":2}
ROUTE_NAME = {"CSM_rollout":"CSM rollout", "low_touch":"Low touch"}
def rerun_frag():
    try: st.rerun(scope="fragment")
    except Exception: pass
def wbtn(c, label, **kw):
    try: return c.button(label, width="stretch", **kw)
    except TypeError: return c.button(label, use_container_width=True, **kw)
@st.cache_data
def demo_snapshot():
    snap = pd.read_csv(SNAPSHOT_FILE, dtype={"run_id": str})
    for col_ in ["ai_action", "human_action", "reason", "recommendation", "decided_by"]:
        if col_ not in snap: snap[col_] = None
        snap[col_] = snap[col_].astype(object)
    return snap
def demo_frames(snap, rid):
    d_ = snap[snap.run_id == rid].copy()
    rl_ = d_[["workspace_id", "decided_by"]].copy()
    d_ = d_.drop(columns=["decided_by"])
    for wid_, (act_, by_) in st.session_state.get("demo_reviews", {}).items():
        m_ = d_.workspace_id == wid_
        d_.loc[m_, "human_action"] = act_; d_.loc[m_, "resolved"] = 1
        rl_ = pd.concat([rl_[rl_.workspace_id != wid_], pd.DataFrame({"workspace_id": [wid_], "decided_by": [by_]})], ignore_index=True)
    d_["resolved"] = d_["resolved"].fillna(0).astype(int)
    return d_, rl_
def save_decision(lc, rid, wid, action, by="person"):
    if DEMO:
        st.session_state.setdefault("demo_reviews", {})[wid] = (action, by); return
    lc.execute("update live_runs set human_action=?, resolved=1 where run_id=? and workspace_id=?", (action, str(rid), wid))
    lc.execute("insert or replace into review_log values(?,?,?,?)", (str(rid), wid, by, dt.datetime.now().isoformat(sep=" ", timespec="seconds")))
    lc.commit()
def ai_part(reason):
    r_ = str(reason or ""); return r_.split(" AI: ", 1)[1] if " AI: " in r_ else r_
def pick_table(data, key, height, cfg=None):
    cfg = cfg or {}
    try: ev = stretch(st.dataframe, data, hide_index=True, height=height, on_select="rerun", selection_mode="single-row", key=key, column_config=cfg)
    except Exception:
        stretch(st.dataframe, data, hide_index=True, height=height, column_config=cfg); return None
    try: rows_ = list(ev.selection.rows)
    except Exception: rows_ = []
    return rows_[0] if rows_ and rows_[0] < len(data) else None
def evidence_block(wid):
    import altair as alt
    ut = tools["get_usage_trend"](workspace_id=wid)
    lp = tools["get_limits_and_plan"](workspace_id=wid)
    pc = tools["get_peer_comparison"](workspace_id=wid)
    values = ut["weekly_active_users_last_8_weeks"]
    history = pd.DataFrame({"Week": list(range(1, len(values)+1)), "Active users": values})
    st.caption("WEEKLY ACTIVE USERS · oldest to latest")
    chart = alt.Chart(history).mark_line(color="#6558D3", strokeWidth=3, point=alt.OverlayMarkDef(size=65, filled=True)).encode(
        x=alt.X("Week:O", title="Week", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Active users:Q", title="Active users", scale=alt.Scale(zero=True)),
        tooltip=[alt.Tooltip("Week:O"), alt.Tooltip("Active users:Q", format=",.0f")]
    ).properties(height=230).configure_view(strokeOpacity=0).configure_axis(gridColor="#E6E4F1", labelColor="#667085", titleColor="#667085")
    stretch(st.altair_chart, chart)
    gv = lp["governance_enabled"]
    governance = "On" if gv is True else "Off" if gv is False else "Not applicable (Work)"
    percentile = str(pc["this_activation_percentile"])+" / 100" if pc.get("n_peers") else "No peers"
    items = [("Workflow cap used", str(lp["workflow_use_pct"])+"%"), ("Meetings / member", str(lp["meetings_per_member"])), ("Governance", governance), ("Activation percentile", percentile)]
    html = '<div class="evidence-grid">'+''.join(f'<div class="evidence-stat"><div>{esc(label)}</div><strong>{esc(value)}</strong></div>' for label,value in items)+'</div>'
    st.markdown(html, unsafe_allow_html=True)

def compare_boxes(r, s_):
    if isinstance(r.ai_action, str):
        ai = badge(r.ai_action)
        reason = esc(ai_part(r.reason))
    elif r["kind"] == "Plan rule decided":
        ai, reason = "Not used", "A plan rule decided; AI was skipped."
    else:
        ai, reason = "No valid answer", "The AI did not pass validation after retries."
    st.markdown(f'<div class="comparison"><div class="cmp"><div class="l">Rules say</div>{badge(r.rule_action)}<div class="t">{esc(why_action(s_))}</div></div><div class="cmp"><div class="l">AI says</div>{ai}<div class="t">{reason}</div></div></div>', unsafe_allow_html=True)
def facts_row(s_):
    f4 = st.columns(4)
    f4[0].metric("Activation", f"{s_.activation:.0%}"); f4[1].metric("Depth", f"{s_.depth:.0%}"); f4[2].metric("4-week trend", f"{s_.trend_4w:+.0%}"); f4[3].metric("Health", f"{s_.health_score:.0f}")

def tracking_db():
    import sqlite3
    import time
    c = sqlite3.connect(LIVE_DB, timeout=10)
    c.execute("""create table if not exists run_tracking(request_id text primary key, run_id text unique, total integer, state text not null, created real not null, updated real not null, error text)""")
    c.commit()
    return c

def run_trigger_controls():
    import time, uuid
    import urllib.request, urllib.error
    url = os.environ.get("N8N_WEBHOOK_URL", "").strip()
    token = os.environ.get("N8N_WEBHOOK_TOKEN", "").strip()
    reqid = st.session_state.get("tracked_request")
    row = None
    if reqid:
        with tracking_db() as c:
            c.row_factory = __import__("sqlite3").Row
            record = c.execute("select * from run_tracking where request_id=?",(reqid,)).fetchone()
            row = dict(record) if record else None
    count = reviews = 0
    if row and row["run_id"]:
        with tracking_db() as c:
            count = c.execute("select count(distinct workspace_id) from live_runs where run_id=?",(row["run_id"],)).fetchone()[0]
            reviews = c.execute("select count(*) from live_runs where run_id=? and status='review' and coalesce(resolved,0)=0",(row["run_id"],)).fetchone()[0]
    complete = bool(row and row["total"] is not None and count >= row["total"])
    failed = bool(row and row["state"] in ("failed", "rejected"))
    waiting = bool(row and not complete and not failed)
    if st.button("Start run", type="primary", disabled=waiting or not(url and token), key="start_n8n_run"):
        reqid = str(uuid.uuid4())
        with tracking_db() as c:
            now = time.time()
            c.execute("insert into run_tracking values(?,NULL,NULL,'starting',?,?,NULL)",(reqid,now,now))
        st.session_state["tracked_request"] = reqid
        request = urllib.request.Request(url, data=json.dumps({"request_id":reqid}).encode(), headers={"Content-Type":"application/json","X-Engine-Token":token}, method="POST")
        try:
            with urllib.request.urlopen(request,timeout=15) as response: response.read()
        except urllib.error.HTTPError as error:
            with tracking_db() as c:
                state = "rejected" if error.code in (400,401,403,404,405) else "uncertain"
                c.execute("update run_tracking set state=?, error=?, updated=? where request_id=? and run_id is NULL",(state,f"Webhook HTTP {error.code}",time.time(),reqid))
        except Exception:
            with tracking_db() as c:
                c.execute("update run_tracking set state='uncertain',error='No acknowledgement; execution may have started',updated=? where request_id=? and run_id is NULL",(time.time(),reqid))
        st.rerun(scope="fragment")
    if not(url and token): st.caption("Configure N8N_WEBHOOK_URL and N8N_WEBHOOK_TOKEN to enable Start run.")
    if row:
        if failed:
            st.error(row["error"] or "Workflow failed. Check n8n executions.")
            if row["total"]: st.progress(min(count/row["total"],1.0), text=f"Stopped · {count} of {row['total']} account results saved")
        elif row["total"] == 0:
            st.info("No accounts to process. Check the CSV and Limit node.")
        elif complete:
            st.progress(1.0, text=f"Account processing complete · {count} of {row['total']}")
            st.caption(f"{reviews} accounts need review · all expected account results saved; this does not confirm n8n execution termination.")
        elif row["total"] is None:
            st.progress(0.0, text="Starting… waiting for workflow to register account count")
            if row["error"]: st.warning(row["error"])
        else:
            st.progress(min(count/row["total"],1.0), text=f"Processing accounts · {count} of {row['total']}")
        if waiting:
            with st.expander("Run stalled or interrupted?"):
                st.caption("Progress counts saved accounts, not elapsed time. Slow model retries can pause it. A force-stopped workflow may not report failure. Check n8n before clearing this tracker; clearing does not stop a workflow or prevent starts from other browsers.")
                checked = st.checkbox("I checked n8n; no previous execution is running", key="clear_tracker_checked")
                if st.button("Clear local tracker",disabled=not checked):
                    st.session_state.pop("tracked_request",None)
                    st.rerun(scope="fragment")

with tab_live:
    st.markdown(f'<h2 class="live-title">{LIVE_NAME}</h2>', unsafe_allow_html=True)
    if DEMO:
        b_run, b_reset, _gap = st.columns([1, 2, 5])
        if wbtn(b_run, "Run", type="primary", key="demo_run"):
            n_demo = len(demo_snapshot()) if os.path.exists(SNAPSHOT_FILE) else 0
            if n_demo:
                prog = st.progress(0, text="Starting the saved run…")
                for i_ in range(1, n_demo + 1):
                    time.sleep(0.1); prog.progress(i_ / n_demo, text=f"Processed {i_} of {n_demo} accounts")
                prog.empty()
            st.session_state["demo_ran"] = True
        st.markdown("")
        if wbtn(b_reset, "Reset my demo decisions", key="demo_reset"):
            st.session_state["demo_reviews"] = {}; st.rerun()
    else: st.fragment(run_every=2)(run_trigger_controls)()
    if DEMO: controls = None; auto, follow = False, True
    else:
        controls = st.columns([3, 1, 1])
        controls[0].markdown('<div class="toolbar-label">Run</div>', unsafe_allow_html=True)
        auto = controls[1].toggle("Auto-refresh", value=True, key="live_auto")
        follow = controls[2].toggle("Follow latest", value=True, key="live_follow")

    def render_live():
        if DEMO:
            if not st.session_state.get("demo_ran"): return
            if not os.path.exists(SNAPSHOT_FILE):
                st.info("The saved demo run is not installed yet."); return
            lc = None; snap = demo_snapshot()
            runs = snap.groupby("run_id").agg(started=("ts", "min"), n=("workspace_id", "count")).reset_index().sort_values("started", ascending=False)
        else:
            lc = live_con(); ensure_review_log(lc)
            runs = pd.read_sql("select run_id, min(ts) started, count(*) n from live_runs group by run_id order by started desc", lc)
        if runs.empty:
            st.info("No runs yet. Start the n8n workflow and results will appear here."); return
        runs["run_id"] = runs.run_id.astype(str); rmap = runs.set_index("run_id")
        if follow or st.session_state.get("live_run") not in list(runs.run_id): st.session_state["live_run"] = runs.run_id.iloc[0]
        if DEMO: rid = runs.run_id.iloc[0]
        else: rid = controls[0].selectbox("Run", list(runs.run_id), format_func=lambda r: f"Run {r}  ·  {int(rmap.n[r])} accounts", key="live_run", label_visibility="collapsed")
        if DEMO: d, rl = demo_frames(snap, str(rid))
        else:
            d = pd.read_sql("select * from live_runs where run_id=?", lc, params=(str(rid),))
            rl = pd.read_sql("select workspace_id, decided_by from review_log where run_id=?", lc, params=(str(rid),))
        d = d.merge(rl, on="workspace_id", how="left").join(df.set_index("workspace_id")[["plan","seats","route","health_score","t_governance"]], on="workspace_id")
        d["effective"] = np.where(d.resolved == 1, d.human_action, d.final_action)
        ai_na = d.ai_action.isna()
        d["kind"] = np.select([ai_na & (d.rule_action == "upgrade_conversation"), ai_na, d.ai_action == d.rule_action],
                              ["Plan rule decided", "AI gave no valid answer", "Rules and AI agree"], "Rules and AI disagree")
        d["state"] = np.where(d.status == "auto", "Automatic", np.where(d.resolved == 1, "Reviewed", "Needs review"))
        n = len(d); n_skip = int((d["kind"] == "Plan rule decided").sum()); sent = n - n_skip; valid = int(d.ai_action.notna().sum())
        wait = d[d.state == "Needs review"]; q_all = int((d.status == "review").sum()); auto_n = int((d.state == "Automatic").sum())
        n_dis = int((wait["kind"] == "Rules and AI disagree").sum()); n_fail = int((wait["kind"] == "AI gave no valid answer").sum())
        ai_rows = d[d.ai_action.notna()]

        k = st.columns(4)
        k[0].markdown(kpi("Processed", f"{n}", f"{n_skip} skipped the AI"), unsafe_allow_html=True)
        k[1].markdown(kpi("Automatic", f"{auto_n}", f"{auto_n/n:.0%} of accounts" if n else ""), unsafe_allow_html=True)
        k[2].markdown(kpi("Needs review", f"{len(wait)}", f"{n_dis} disagree · {n_fail} no AI answer"), unsafe_allow_html=True)
        k[3].markdown(kpi("AI valid answers", f"{valid/sent:.0%}" if sent else "n/a", f"{valid} of {sent} sent to the AI"), unsafe_allow_html=True)
        st.markdown("")

        t_sum, t_res, t_rev = st.tabs(["Summary", "Results", "Review queue"])

        with t_res:
            plan, route, minseats = page_filters("live")
            try: qv = st.pills("View", ["All", "Needs review", "Disagreements", "AI failures", "Governance"], default="All", key="live_qv", label_visibility="collapsed")
            except Exception: qv = st.radio("View", ["All", "Needs review", "Disagreements", "AI failures", "Governance"], horizontal=True, key="live_qv", label_visibility="collapsed")
            q_text = st.text_input("Search", "", key="live_q", placeholder="Search an account, for example ws_042", label_visibility="collapsed")
            with st.expander("More filters"):
                mf = st.columns(2)
                sel_rule = mf[0].multiselect("Rules said", ACTIONS, default=ACTIONS, format_func=lambda a: LABELS[a], key="live_rule")
                ai_opts = [LABELS[a] for a in ACTIONS] + ["No AI answer"]
                sel_ai = mf[1].multiselect("AI said", ai_opts, default=ai_opts, key="live_ai")
            d["ai_label"] = d.ai_action.map(lambda a: LABELS.get(a, "No AI answer") if isinstance(a, str) else "No AI answer")
            m = d.plan.isin(plan) & d.route.isin(route) & (d.seats >= minseats) & d.rule_action.isin(sel_rule) & d.ai_label.isin(sel_ai)
            if str(q_text).strip(): m &= d.workspace_id.str.contains(str(q_text).strip(), case=False, regex=False)
            if qv == "Needs review": m &= d.state == "Needs review"
            elif qv == "Disagreements": m &= d["kind"] == "Rules and AI disagree"
            elif qv == "AI failures": m &= d["kind"] == "AI gave no valid answer"
            elif qv == "Governance": m &= d.t_governance == 1
            v = d[m].assign(_o=d[m].state.map(STATE_ORDER)).sort_values(["_o", "seats", "ts"], ascending=[True, False, False]).reset_index(drop=True)
            lab = lambda a: (DOT.get(a, "") + " " + LABELS[a]) if isinstance(a, str) and a in LABELS else "not used"
            show = pd.DataFrame({"Account":v.workspace_id, "Plan":v.plan, "Seats":v.seats, "Rules":v.rule_action.map(lab), "AI":v.ai_action.map(lab),
                                 "Decision":v.effective.map(lab), "Status":v.state, "Outcome":v["kind"]})
            st.caption(f"{len(v):,} of {n:,} accounts. Sidebar filters apply. Tick a row to open it.")
            ri = pick_table(show, "live_table", 360, {"Seats":st.column_config.NumberColumn("Seats", format="%d")})
            dd_ = st.columns([1, 1, 4])
            dd_[0].download_button("Download view", show.to_csv(index=False).encode("utf-8"), file_name=f"live_run_{rid}.csv", mime="text/csv", key="dl_view")
            qd = wait[["workspace_id","plan","seats","rule_action","ai_action","reason","recommendation"]]
            dd_[1].download_button("Download queue", qd.to_csv(index=False).encode("utf-8"), file_name=f"live_run_{rid}_queue.csv", mime="text/csv", key="dl_queue")
            if ri is not None:
                wsel = show.iloc[ri]["Account"]; lr = d[d.workspace_id == wsel].iloc[0]; s_ = df.set_index("workspace_id").loc[wsel]
                with card_box("card_detail"):
                    st.markdown(f'<p class="acct-h">{wsel}</p><p class="acct-s">{s_.plan} · {int(s_.seats)} seats · {ROUTE_NAME[s_.route]} · {lr.state}</p>', unsafe_allow_html=True)
                    compare_boxes(lr, s_); st.markdown(""); facts_row(s_)
                    with st.expander("Evidence"): evidence_block(wsel)

        with t_rev:
            waiting = d[d.state == "Needs review"].sort_values(["seats", "ts"], ascending=[False, False]).reset_index(drop=True)
            done_q = q_all - len(waiting)
            if q_all == 0:
                st.info("No accounts need review in this run.")
            else:
                st.caption(f"{done_q} of {q_all} reviewed · {len(waiting)} left")
            if len(waiting):
                lq, rq = st.columns([2, 3])
                with lq:
                    qt = pd.DataFrame({"Account":waiting.workspace_id, "Seats":waiting.seats, "Rules":waiting.rule_action.map(lambda a: SHORT[a]), "AI":waiting.ai_action.map(lambda a: SHORT[a] if isinstance(a, str) else "none")})
                    qi = pick_table(qt, f"queue_table_{rid}", 420, {"Seats":st.column_config.NumberColumn("Seats", format="%d")})
                w = waiting.workspace_id.iloc[qi if qi is not None else 0]
                r = waiting[waiting.workspace_id == w].iloc[0]; s_ = df.set_index("workspace_id").loc[w]; ai_ok = isinstance(r.ai_action, str)
                with rq:
                    with card_box("card_review"):
                        st.markdown(f'<p class="acct-h">{w}</p><p class="acct-s">{s_.plan} · {int(s_.seats)} seats · {ROUTE_NAME[s_.route]}</p>', unsafe_allow_html=True)
                        facts_row(s_); st.markdown(""); compare_boxes(r, s_); st.markdown("")
                        bq = st.columns([1, 1])
                        if wbtn(bq[0], f"Accept rules · {SHORT[r.rule_action]}", key=f"acc_rules_{rid}_{w}"):
                            save_decision(lc, rid, w, r.rule_action); rerun_frag()
                        if wbtn(bq[1], f"Accept AI · {SHORT[r.ai_action]}" if ai_ok else "Accept AI", disabled=not ai_ok, key=f"acc_ai_{rid}_{w}"):
                            save_decision(lc, rid, w, r.ai_action); rerun_frag()
                        try: pop = st.popover("Other action")
                        except Exception: pop = st.expander("Other action")
                        with pop:
                            choice = st.radio("Action", [LABELS[a] for a in ACTIONS], key=f"rev_choice_{rid}_{w}", label_visibility="collapsed")
                            if st.button("Save", key=f"rev_save_{rid}_{w}"):
                                save_decision(lc, rid, w, {v_: k_ for k_, v_ in LABELS.items()}[choice]); rerun_frag()
                        with st.expander("Recommendation and evidence"):
                            if isinstance(r.recommendation, str): st.write(r.recommendation)
                            evidence_block(w)
                with st.expander(f"Bulk decisions for all {len(waiting)} waiting"):
                    st.caption("Saved as bulk, so they are not counted in 'Reviewer sided with'.")
                    sure = st.checkbox("I understand", key=f"bulk_ok_{rid}")
                    bb = st.columns(2)
                    if bb[0].button(f"Accept rules for all {len(waiting)}", disabled=not sure, key=f"bulk_rules_{rid}"):
                        for _, x in waiting.iterrows(): save_decision(lc, rid, x.workspace_id, x.rule_action, by="bulk")
                        rerun_frag()
                    va_ = waiting[waiting.ai_action.notna()]
                    if bb[1].button(f"Accept AI for the {len(va_)} with an answer", disabled=not (sure and len(va_)), key=f"bulk_ai_{rid}"):
                        for _, x in va_.iterrows(): save_decision(lc, rid, x.workspace_id, x.ai_action, by="bulk")
                        rerun_frag()

        with t_sum:
            rv = d[(d.state == "Reviewed") & (d["kind"] == "Rules and AI disagree") & (d.decided_by.fillna("person") != "bulk")]
            k_ai = int((rv.human_action == rv.ai_action).sum()); k_ru = int((rv.human_action == rv.rule_action).sum())
            s4 = st.columns(4)
            s4[0].markdown(kpi("Accuracy with fallback", f"{(d.effective == d.truth).mean():.0%}", "pending reviews use rules · simulated key"), unsafe_allow_html=True)
            s4[1].markdown(kpi("Rules alone", f"{(d.rule_action == d.truth).mean():.0%}", "all accounts"), unsafe_allow_html=True)
            s4[2].markdown(kpi("AI alone", f"{(ai_rows.ai_action == ai_rows.truth).mean():.0%}" if len(ai_rows) else "n/a", f"{len(ai_rows)} valid answers"), unsafe_allow_html=True)
            s4[3].markdown(kpi("Reviewer sided with", f"{k_ai} AI · {k_ru} rules" if len(rv) else "none yet", f"of {len(rv)} reviewed disagreements" if len(rv) else "review some accounts"), unsafe_allow_html=True)
            st.markdown("")
            g1, g2 = st.columns([1, 1])
            with g1:
                with card_box("card_live_bars"):
                    st.markdown("**How accounts were decided**")
                    st.markdown(bars([(k_, int((d["kind"] == k_).sum()), c_) for k_, c_ in KIND_COLORS.items()], max(n, 1)), unsafe_allow_html=True)
            with g2:
                with card_box("card_live_matrix"):
                    st.markdown("**Rules against AI**")
                    if len(ai_rows): st.markdown(matrix_html(pd.crosstab(ai_rows.rule_action, ai_rows.ai_action).reindex(index=ACTIONS, columns=ACTIONS, fill_value=0)), unsafe_allow_html=True)
                    else: st.caption("No AI answers yet.")
                    st.caption("Blue: they agree. Amber: a person decides.")

            st.markdown("#### Review outcomes")
            outcome_cols = st.columns(4)
            counts = [int(((d.state=="Reviewed") & (d.human_action==d.rule_action)).sum()), int(((d.state=="Reviewed") & (d.human_action==d.ai_action) & (d.human_action!=d.rule_action)).sum()), int(((d.state=="Reviewed") & (d.human_action!=d.rule_action) & (d.human_action!=d.ai_action)).sum()), len(wait)]
            for col, label, value in zip(outcome_cols, ["Accepted rules", "Accepted AI", "Other", "Remaining"], counts):
                col.markdown(kpi(label, str(value)), unsafe_allow_html=True)

    try: frag = st.fragment(run_every=3 if auto else None)(render_live)
    except Exception: frag = None
    if frag is not None: frag()
    else:
        st.button("Refresh"); render_live()

st.markdown('<div class="foot">Prototype built on simulated demonstration data. No Langdock customer data is used. Unofficial project: not connected to or endorsed by Langdock.</div>', unsafe_allow_html=True)
