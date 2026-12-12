import os, re, json, sqlite3, html as _html, datetime as dt
import numpy as np
import pandas as pd

END=pd.Timestamp("2026-11-09"); WEEKS=12
INTENDED={"healthy":"monitor","shallow":"adoption_enablement","limit_pressed":"upgrade_conversation",
          "governance_core":"upgrade_conversation","declining":"rescue","new_trial_like":"monitor","anchor":"adoption_enablement"}
VIEWS = """
CREATE VIEW v_scores AS
WITH cur AS (SELECT workspace_id, AVG(active_users) a, SUM(users_beyond_chat)*1.0/SUM(active_users)*AVG(active_users) d FROM weekly_usage WHERE week_start IN ('2026-11-02','2026-11-09') GROUP BY workspace_id),
prv AS (SELECT workspace_id, AVG(active_users) p FROM weekly_usage WHERE week_start IN ('2026-10-05','2026-10-12') GROUP BY workspace_id)
SELECT w.workspace_id, w.plan, w.seats, cur.a AS active_users, 1.0*cur.a/w.seats AS activation,
  CASE WHEN cur.a=0 THEN 0 ELSE 1.0*cur.d/cur.a END AS depth,
  CASE WHEN prv.p=0 THEN 0 ELSE 1.0*(cur.a-prv.p)/prv.p END AS trend_4w
FROM workspaces w JOIN cur USING(workspace_id) JOIN prv USING(workspace_id);
CREATE VIEW v_triggers AS
SELECT s.*, ROUND(100*(0.40*MIN(activation/0.60,1.0)+0.35*MIN(depth/0.40,1.0)+0.25*MAX(0,MIN((trend_4w+0.25)/0.25,1.0))),1) AS health_score,
  (s.plan='Core' AND 1.0*l.workflow_runs_month/l.workflow_cap>=0.8) AS t_workflow,
  (s.plan='Core' AND l.meetings_per_member>=8) AS t_meetings,
  (s.plan='Core' AND l.max_app_share_size>=5) AS t_appshare,
  (s.plan='Core' AND l.governance_enabled=1) AS t_governance,
  l.workflow_runs_month, l.workflow_cap, l.meetings_per_member, g.agents_total, g.agents_inactive_3m
FROM v_scores s JOIN limits_snapshot l USING(workspace_id) JOIN agents g USING(workspace_id);
CREATE VIEW v_actions AS
SELECT *, CASE WHEN seats>=250 THEN 'CSM_rollout' ELSE 'low_touch' END AS route,
 CASE WHEN t_governance=1 OR (t_workflow+t_meetings+t_appshare)>=1 THEN 'upgrade_conversation'
      WHEN health_score<40 AND trend_4w<=-0.15 THEN 'rescue'
      WHEN activation<0.25 AND depth<0.15 THEN 'adoption_enablement'
      ELSE 'monitor' END AS action_type
FROM v_triggers;
"""
def generate(db, seed=42, n=300, noise=True, hybrid_rate=0.20):
    rng=np.random.default_rng(seed)
    weeks=[END-pd.Timedelta(weeks=WEEKS-1-i) for i in range(WEEKS)]
    names=["healthy","shallow","limit_pressed","governance_core","declining","new_trial_like"]; probs=[.25,.30,.15,.10,.12,.08]
    base={"healthy":(.55,.08),"shallow":(.15,.05),"limit_pressed":(.50,.07),"governance_core":(.45,.08),"declining":(.50,.07),"new_trial_like":(.25,.08)}
    depth={"healthy":.45,"shallow":.07,"limit_pressed":.40,"governance_core":.35,"declining":.25,"new_trial_like":.10,"anchor":.08}
    anchors={"ws_anchor_50":(50,.16),"ws_anchor_250":(250,.32)}
    specs=[]
    for i in range(n):
        a=rng.choice(names,p=probs); s=int(np.clip(rng.lognormal(4.2,1.0),10,1500))
        plan="Work" if (a=="healthy" and rng.random()<.5) or s>=1000 else "Core"
        if a in("limit_pressed","governance_core"): plan="Core"
        hyb=None; truth=INTENDED[a]
        if noise and a!="new_trial_like" and rng.random()<hybrid_rate:
            hyb={"shallow":"shallow_gov","healthy":"healthy_limit","declining":"declining_work","limit_pressed":"borderline_shallow","governance_core":"borderline_shallow"}[a]
            if a=="shallow": plan="Core"; truth="upgrade_conversation"
            if a=="healthy": plan="Core"; truth="upgrade_conversation"
            if a=="declining": plan="Work"
            if a in("limit_pressed","governance_core"): a="shallow"; plan="Core"; truth="adoption_enablement"; hyb="borderline_shallow"
        specs.append(dict(workspace_id=f"ws_{i:03d}",arch=a,plan=plan,seats=s,hyb=hyb,truth=truth,
            signup=(END-pd.Timedelta(days=int(rng.integers(30,420)))).date().isoformat()))
    for wid,(s,r) in anchors.items():
        specs.append(dict(workspace_id=wid,arch="anchor",plan="Core",seats=s,hyb=None,truth=INTENDED["anchor"],signup="2026-02-01"))
    use=[];lim=[];ag=[];lab=[];wsr=[]
    for sp in specs:
        a=sp["arch"];s=sp["seats"];hyb=sp["hyb"]
        act0=anchors[sp["workspace_id"]][1] if a=="anchor" else float(np.clip(rng.normal(*base[a]),.03,.9))
        dpt=depth[a]
        if hyb=="borderline_shallow": act0=float(rng.uniform(.26,.32)); dpt=float(rng.uniform(.12,.18))
        for k,wk in enumerate(weeks):
            f=1.0
            if a=="declining": f=1-0.045*k
            if a=="new_trial_like": f=0.6+0.4*k/(WEEKS-1)
            r=np.clip(act0*f+rng.normal(0,.012),.01,.95)
            if noise and a!="anchor": r=np.clip(r*np.exp(rng.normal(0,.10)),.01,.95)
            au=int(round(r*s)) if a!="anchor" else int(round(act0*s))
            d=np.clip(dpt+rng.normal(0,.03),0,.9)
            deep=int(round(au*d)); wf=int(round(deep*rng.uniform(.2,.5))); addin=int(round(au*rng.uniform(.03,.15)))
            use.append(dict(workspace_id=sp["workspace_id"],week_start=wk.date().isoformat(),active_users=au,users_beyond_chat=deep,workflow_users=wf,addin_users=addin))
        cap=2500 if sp["plan"]=="Core" else 10000
        pressed = a=="limit_pressed" or hyb=="healthy_limit"
        runs=int(cap*rng.uniform(.85,1.15)) if pressed else int(cap*rng.uniform(.02,.45))
        mtg=rng.uniform(7,12) if pressed else rng.uniform(0,6)
        appmax=5 if pressed else int(rng.integers(1,5))
        gov=int(a=="governance_core" or hyb=="shallow_gov" or (a in("healthy","declining") and sp["plan"]=="Core" and hyb is None and rng.random()<.2))
        lim.append(dict(workspace_id=sp["workspace_id"],workflow_runs_month=runs,workflow_cap=cap,meetings_per_member=round(mtg,1),max_app_share_size=appmax,governance_enabled=gov))
        n_ag=int(max(1,rng.poisson(max(1,s*(.02 if a=="shallow" else .08)))))
        stale=float(rng.uniform(.5,.8)) if a=="shallow" else float(rng.uniform(.05,.3))
        ag.append(dict(workspace_id=sp["workspace_id"],agents_total=n_ag,agents_inactive_3m=int(round(n_ag*stale))))
        wsr.append(dict(workspace_id=sp["workspace_id"],plan=sp["plan"],seats=s,signup_date=sp["signup"]))
        truth_final = "upgrade_conversation" if (sp["plan"]=="Core" and gov==1) else sp["truth"]
        lab.append(dict(workspace_id=sp["workspace_id"],archetype=a,hybrid=hyb or "",truth_action=truth_final))
    con=sqlite3.connect(db)
    for t in ["v_actions","v_triggers","v_scores"]: con.execute(f"DROP VIEW IF EXISTS {t}")
    for nme,d in [("workspaces",wsr),("weekly_usage",use),("limits_snapshot",lim),("agents",ag),("ground_truth_labels",lab)]:
        pd.DataFrame(d).to_sql(nme,con,if_exists="replace",index=False)
    con.executescript(VIEWS); con.commit(); return con
def evaluate(con, dfx=None):
    lab_=pd.read_sql("select workspace_id,truth_action truth,archetype,hybrid from ground_truth_labels",con)
    if dfx is None: dfx=pd.read_sql("select workspace_id,action_type from v_actions",con)
    df=dfx[["workspace_id","action_type"]].rename(columns={"action_type":"pred"}).merge(lab_,on="workspace_id")
    cls=["upgrade_conversation","rescue","adoption_enablement","monitor"]
    cm=pd.crosstab(df.truth,df.pred).reindex(index=cls,columns=cls,fill_value=0)
    rows=[]
    for c in cls:
        tp=cm.loc[c,c]; fp=cm[c].sum()-tp; fn=cm.loc[c].sum()-tp
        p=tp/(tp+fp) if tp+fp else 0; r=tp/(tp+fn) if tp+fn else 0
        rows.append(dict(action=c,support=int(cm.loc[c].sum()),precision=round(p,3),recall=round(r,3),f1=round(2*p*r/(p+r),3) if p+r else 0))
    return df,cm,pd.DataFrame(rows),float((df.pred==df.truth).mean())

ACTIONS = ["upgrade_conversation","rescue","adoption_enablement","monitor"]
DEFS = {"upgrade_conversation":"Account hits Core plan limits or relies on Governance, so a Work-plan conversation makes sense.",
        "rescue":"Usage is clearly falling and the account is at risk.",
        "adoption_enablement":"Seats are bought but usage is shallow (low activation, mostly chat only).",
        "monitor":"Healthy or still ramping; no action needed now."}
PLAN_FACTS = {"core_seat_eur_per_month":23.20,"work_seat_eur_per_month":31.20,"work_minus_core_eur":8.00,
  "governance":"Included in Core only until 1 January 2027; part of Work afterwards",
  "core_limits":{"transcribed_meetings_per_member_per_month":10,"app_sharing_max_people":5,"workflow_runs_per_month":2500},
  "work_limits":{"workflow_runs_per_month":10000,"meetings":"unlimited (fair use)","app_sharing":"unlimited"},
  "enterprise_rollout_program_min_seats":250}
_BASE = ("You are a revenue-operations analyst for an AI platform vendor. Decide the single best next action for ONE customer workspace. "
  "Actions: " + "; ".join(f"{k} = {v}" for k,v in DEFS.items()) + " ")
_REPLY = ("Reply with ONLY a JSON object: {\"action\": one of the actions, \"confidence\": \"high|medium|low\", \"reason\": \"...\", \"recommendation\": \"...\"}. "
  "Use only numbers that appeared in the data. Never invent customer names, savings, or dates. Keep reason + recommendation under 80 words in total.")
_V2 = ("Check these first: if the plan is Core and governance_enabled is true, or workflow_use_pct is 80 or more, or meetings_per_member is 8 or more, "
  "or largest_shared_app_people is 5 or more, the action is normally upgrade_conversation and you must name the trigger. "
  "Write units: use % for percentages (for example 100% stale agents, not 100 stale agents) and 'seats' for seats. ")
PROMPT_VERSIONS = {"v1 (original)":"v1","v2 (checks limits first, writes units)":"v2"}
def system_prompt(mode, version):
    extra = _V2 if version == "v2" else ""
    if mode == "agent":
        return _BASE + "Call the tools to gather facts (at least get_usage_trend and get_limits_and_plan; get_peer_comparison when unsure; get_plan_facts for prices/limits). " + extra + _REPLY
    return _BASE + "All the facts you need are in the user message. " + extra + _REPLY
TOOL_SPECS = [
 ("get_usage_trend","Seats, last 8 weeks of active users, activation %, depth % (users beyond chat), 4-week trend % for a workspace.",True),
 ("get_limits_and_plan","Plan, workflow runs vs cap, meetings per member, largest shared app, Governance on/off, stale agents % for a workspace.",True),
 ("get_peer_comparison","Median activation and depth of similar-size workspaces on the same plan, and this workspace's percentile.",True),
 ("get_plan_facts","Documented Core and Work prices, limits and the Governance deadline.",False)]
TOOLS_OPENAI = [{"type":"function","function":{"name":n,"description":d,"parameters":{"type":"object","properties":({"workspace_id":{"type":"string"}} if w else {}),"required":(["workspace_id"] if w else [])}}} for n,d,w in TOOL_SPECS]

def make_tools(df, con):
    idx = df.set_index("workspace_id")
    def get_usage_trend(workspace_id):
        h = pd.read_sql("select active_users from weekly_usage where workspace_id=? order by week_start", con, params=(workspace_id,))
        r = idx.loc[workspace_id]
        return {"seats":int(r.seats),"weekly_active_users_last_8_weeks":[int(x) for x in h.active_users.tail(8)],
                "activation_pct":round(100*r.activation),"depth_pct":round(100*r.depth),"trend_4w_pct":round(100*r.trend_4w)}
    def get_limits_and_plan(workspace_id):
        r = idx.loc[workspace_id]
        l = pd.read_sql("select max_app_share_size from limits_snapshot where workspace_id=?", con, params=(workspace_id,)).iloc[0]
        return {"plan":r.plan,"workflow_runs":int(r.workflow_runs_month),"workflow_cap":int(r.workflow_cap),
                "workflow_use_pct":round(100*r.workflow_runs_month/r.workflow_cap),"meetings_per_member":float(r.meetings_per_member),
                "largest_shared_app_people":int(l.max_app_share_size),"governance_enabled":bool(r.t_governance) if r.plan=="Core" else "n/a (Work plan)",
                "stale_agents_pct":round(100*r.agents_inactive_3m/r.agents_total)}
    def get_peer_comparison(workspace_id):
        r = idx.loc[workspace_id]
        p = df[(df.plan==r.plan) & df.seats.between(r.seats*0.5, r.seats*2) & (df.workspace_id!=workspace_id)]
        if len(p)==0: return {"n_peers":0}
        return {"n_peers":int(len(p)),"peer_median_activation_pct":round(100*p.activation.median()),
                "peer_median_depth_pct":round(100*p.depth.median()),"this_activation_percentile":round(100*(p.activation < r.activation).mean())}
    return {"get_usage_trend":get_usage_trend,"get_limits_and_plan":get_limits_and_plan,
            "get_peer_comparison":get_peer_comparison,"get_plan_facts":lambda **k: PLAN_FACTS}

def _dur(s):
    try:
        m = re.findall(r"(\d+(?:\.\d+)?)(ms|m|s)", str(s)); t = 0.0
        for v, u in m: t += float(v)*(60 if u == "m" else 0.001 if u == "ms" else 1)
        return t
    except Exception: return 0.0

class GroqModel:
    URL = "https://api.groq.com/openai/v1/chat/completions"
    def __init__(self, key, model, on_wait=None):
        self.key, self.model, self.on_wait, self.tokens = key, model, on_wait, 0
    def _post(self, body):
        import requests, time
        last = ""
        for attempt in range(8):
            try:
                r = requests.post(self.URL, headers={"Authorization":"Bearer "+self.key,"Content-Type":"application/json"}, json=body, timeout=90)
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:
                last = "network/timeout: " + str(e)[:120]; time.sleep(min(2 ** (attempt + 1), 20)); continue
            if r.status_code == 200:
                rem = r.headers.get("x-ratelimit-remaining-tokens")
                if rem is not None and rem.isdigit() and int(rem) < 2500:
                    w = min(_dur(r.headers.get("x-ratelimit-reset-tokens", "5s")) + 0.5, 30)
                    if self.on_wait: self.on_wait(f"Pacing for the per-minute token limit ({w:.0f}s)...")
                    time.sleep(w)
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code == 429 or r.status_code >= 500:
                wait = _dur(r.headers.get("retry-after", "5")) or 5
                if wait > 90: raise RuntimeError(f"Groq daily limit reached. Try again in about {wait/60:.0f} minutes. Results so far are saved.")
                if self.on_wait: self.on_wait(f"Rate limit reached, waiting {wait+1:.0f}s...")
                time.sleep(wait + 1); continue
            raise RuntimeError(last)
        raise RuntimeError("Groq stayed rate-limited after 8 tries. Last problem: " + last)
    def step(self, messages, use_tools=True):
        body = {"model":self.model,"messages":messages,"temperature":0.2,"max_completion_tokens":700}
        if use_tools: body["tools"] = TOOLS_OPENAI; body["tool_choice"] = "auto"
        else: body["response_format"] = {"type":"json_object"}
        if self.model.startswith("openai/gpt-oss"): body["reasoning_effort"] = "low"
        try: j = self._post(body)
        except RuntimeError as e:
            if "HTTP 400" in str(e) and ("reasoning_effort" in str(e) or "response_format" in str(e)):
                body.pop("reasoning_effort", None); body.pop("response_format", None); j = self._post(body)
            else: raise
        self.tokens += (j.get("usage") or {}).get("total_tokens", 0)
        m = j["choices"][0]["message"]
        calls = []
        for tc in m.get("tool_calls") or []:
            try: args = json.loads(tc["function"].get("arguments") or "{}")
            except Exception: args = {}
            calls.append({"id":tc["id"],"name":tc["function"]["name"],"args":args})
        msg = {"role":"assistant","content":m.get("content") or ""}
        if m.get("tool_calls"): msg["tool_calls"] = m["tool_calls"]
        return {"calls":calls,"text":m.get("content") or "","message":msg}

def list_models(key):
    import requests
    r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization":"Bearer "+key}, timeout=30)
    if r.status_code != 200: raise RuntimeError(f"Could not load models (HTTP {r.status_code}). Check that the key was copied completely.")
    ids = [m["id"] for m in r.json().get("data", [])]
    skip = ("whisper","orpheus","guard","safeguard","tts","embed","playai")
    ids = [i for i in ids if not any(s in i for s in skip)]
    pref = ["openai/gpt-oss-20b","openai/gpt-oss-120b","qwen/qwen3.8-27b"]
    return sorted(ids, key=lambda n: (pref.index(n) if n in pref else 9, n))

def _floats(text):
    return {float(x.replace(",","")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
def check_output(text, allowed):
    t = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try: out = json.loads(t)
    except Exception: return None, "Reply was not valid JSON"
    if out.get("action") not in ACTIONS: return None, "action must be one of " + ", ".join(ACTIONS)
    bad = sorted(n for n in _floats(str(out.get("reason",""))+" "+str(out.get("recommendation",""))) if n not in allowed)
    if bad: return None, "Numbers not found in the data: " + ", ".join(str(b) for b in bad)
    return out, None

def run_agent(model, wid, tools, mode="agent", version="v1", max_steps=8, max_retries=2):
    import time
    t0 = time.time(); tok0 = getattr(model, "tokens", 0)
    system = system_prompt(mode, version); allowed = {1.0, 2027.0, 4.0}; trace = []; retries = 0
    if mode == "compact":
        messages, extra_allowed, trace = prepare_compact(tools, wid, version); allowed |= extra_allowed
    else:
        messages = [{"role":"system","content":system},{"role":"user","content":f"Analyze workspace_id: {wid} and decide the next action."}]
    def done(ok, out, err):
        return {"ok":ok,"output":out,"trace":trace,"retries":retries,"error":err,"seconds":round(time.time()-t0,1),"tokens":getattr(model,"tokens",0)-tok0}
    for _ in range(max_steps):
        s = model.step(messages, use_tools=(mode == "agent"))
        messages.append(s["message"])
        if s["calls"]:
            for c in s["calls"]:
                fn = tools.get(c["name"])
                res = fn(**c["args"]) if fn else {"error":"unknown tool"}
                allowed |= _floats(json.dumps(res)); trace.append((c["name"], c["args"], res))
                messages.append({"role":"tool","tool_call_id":c["id"],"name":c["name"],"content":json.dumps(res)})
            continue
        out, err = check_output(s["text"], allowed)
        if out: return done(True, out, None)
        retries += 1; trace.append(("VALIDATION_ERROR", {}, err))
        if retries > max_retries: return done(False, None, err)
        messages.append({"role":"user","content":"VALIDATION_ERROR: "+err+". Reply again with corrected JSON only."})
    return done(False, None, "max steps reached")

def strat_sample(df, key, n, seed):
    k = key.set_index("workspace_id").truth_action
    d = df.assign(truth=df.workspace_id.map(k)); per = max(1, n // 4)
    parts = [g.sample(min(len(g), per), random_state=seed) for _, g in d.groupby("truth")]
    return pd.concat(parts).sample(frac=1, random_state=seed).head(n)

CACHE = "batch_cache.json"
def cache_load(path=CACHE):
    try: return json.load(open(path))
    except Exception: return {}
def cache_save(c, path=CACHE):
    try: json.dump(c, open(path, "w"))
    except Exception: pass

def wilson(k, n, z=1.96):
    if n == 0: return 0.0, 0.0
    p = k / n; den = 1 + z*z/n; c = (p + z*z/(2*n)) / den
    h = z * ((p*(1-p)/n + z*z/(4*n*n)) ** 0.5) / den
    return max(0.0, c-h), min(1.0, c+h)

RULES = dict(trend=-0.15, health=60, act=0.25, depth=0.15)
ORIGINAL_RULES = dict(trend=-0.15, health=40, act=0.25, depth=0.15)
def apply_rules(d, trend_cut, health_cut, act_cut, depth_cut):
    up = (d.t_governance==1) | ((d.t_workflow+d.t_meetings+d.t_appshare)>=1)
    resc = (d.health_score<health_cut) & (d.trend_4w<=trend_cut)
    adopt = (d.activation<act_cut) & (d.depth<depth_cut)
    return np.select([up,resc,adopt], ["upgrade_conversation","rescue","adoption_enablement"], "monitor")

def per_class(truth, pred):
    cls = ["upgrade_conversation","rescue","adoption_enablement","monitor"]
    truth = pd.Series(list(truth)); pred = pd.Series(list(pred))
    cm = pd.crosstab(truth, pred).reindex(index=cls, columns=cls, fill_value=0); rows = []
    for c in cls:
        tp = cm.loc[c,c]; fp = cm[c].sum()-tp; fn = cm.loc[c].sum()-tp
        p = tp/(tp+fp) if tp+fp else 0; r = tp/(tp+fn) if tp+fn else 0
        rows.append(dict(action=c, support=int(cm.loc[c].sum()), precision=p, recall=r, f1=2*p*r/(p+r) if p+r else 0))
    return pd.DataFrame(rows)
def fresh_test(seed):
    c2 = generate(":memory:", seed=seed)
    d2 = pd.read_sql("select * from v_triggers", c2).merge(pd.read_sql("select workspace_id, truth_action from ground_truth_labels", c2), on="workspace_id")
    c2.close()
    outs = {k: apply_rules(d2, r["trend"], r["health"], r["act"], r["depth"]) for k, r in [("saved", RULES), ("original", ORIGINAL_RULES)]}
    return d2, outs


# ---------------------------------------------------------------------------
# Shared by the Streamlit app and the n8n engine service (engine_api.py).
# One copy of the rules, the validator, the evidence builder and the triage.
# ---------------------------------------------------------------------------
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("DATA_DIR", HERE)
DB_PATH = os.path.join(DATA_DIR, "langdock_sim_v2.db")
LIVE_DB = os.path.join(DATA_DIR, "live_runs.db")
BASE_ALLOWED = {1.0, 2027.0, 4.0}
EXPORT_COLS = ["workspace_id","plan","seats","route","activation","depth","trend_4w","health_score","t_workflow","t_meetings","t_appshare","t_governance",
               "workflow_runs_month","workflow_cap","meetings_per_member","agents_total","agents_inactive_3m"]

def prepare_compact(tools, wid, version):
    trace = []; allowed = set()
    for n in ["get_usage_trend","get_limits_and_plan","get_peer_comparison"]:
        res = tools[n](workspace_id=wid); trace.append((n, {"workspace_id":wid}, res)); allowed |= _floats(json.dumps(res))
    evidence = json.dumps({"workspace_id":wid, **{n:r for n,_,r in trace}, "plan_facts":PLAN_FACTS}); allowed |= _floats(json.dumps(PLAN_FACTS))
    messages = [{"role":"system","content":system_prompt("compact", version)},{"role":"user","content":"Facts (JSON): "+evidence+"\nDecide the next action."}]
    return messages, allowed, trace

def open_engine():
    if not os.path.exists(DB_PATH): generate(DB_PATH).close()
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql("select * from v_actions", con)
    df["action_type"] = apply_rules(df, RULES["trend"], RULES["health"], RULES["act"], RULES["depth"])
    return con, df, make_tools(df, con)

def triage(rule_action, ai_action):
    """Returns (provisional action, status, note). status is 'auto' or 'review'."""
    if rule_action == "upgrade_conversation": return rule_action, "auto", "A plan rule decided (limit or Governance). The AI was not used."
    if ai_action is None: return rule_action, "review", "The AI gave no valid answer, so a person decides."
    if ai_action == rule_action: return rule_action, "auto", "Rules and AI agree."
    return rule_action, "review", "Rules and AI disagree."

_LIVE = {}
def live_con():
    if "c" not in _LIVE:
        c = sqlite3.connect(LIVE_DB, check_same_thread=False, timeout=10)
        c.execute("pragma journal_mode=wal")
        c.execute("""create table if not exists live_runs(run_id text, ts text, workspace_id text, rule_action text, ai_action text, final_action text, status text,
            reason text, recommendation text, retries integer, tokens integer, truth text, human_action text, resolved integer default 0, primary key(run_id, workspace_id))""")
        c.commit(); _LIVE["c"] = c
    return _LIVE["c"]

def log_live(run_id, wid, rule_action, ai_output, retries, tokens, truth):
    ai_action = (ai_output or {}).get("action")
    final, status, note = triage(rule_action, ai_action)
    ai_reason = (ai_output or {}).get("reason", "")
    reason = note if not ai_reason else note + " AI: " + ai_reason
    rec = (ai_output or {}).get("recommendation", "")
    c = live_con()
    c.execute("insert or replace into live_runs values(?,?,?,?,?,?,?,?,?,?,?,?,NULL,0)",
        (run_id, dt.datetime.now().isoformat(sep=" ", timespec="seconds"), wid, rule_action, ai_action, final, status, reason, rec, int(retries or 0), int(tokens or 0), truth))
    c.commit()
    return dict(workspace_id=wid, rule_action=rule_action, ai_action=ai_action, final_action=final, status=status, reason=reason, recommendation=rec)

def export_accounts_csv(path):
    con, df, _ = open_engine()
    out = df[EXPORT_COLS].copy()
    for col in ["activation","depth","trend_4w"]: out[col] = out[col].round(4)
    out["health_score"] = out["health_score"].round(1)
    out.to_csv(path, index=False); con.close()
    return len(out)
