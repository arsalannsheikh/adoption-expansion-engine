"""Engine service for the n8n workflow.

Start it in PowerShell:
    $env:GROQ_API_KEY="your key"
    python engine_api.py --port 8001
Check it at:   http://localhost:8001/health    (shows the build tag and whether the key is set)

It holds the single copy of the rules, the validator, the Groq call with its pacing and retries, and the triage logic,
so n8n never needs its own copy. Standard library only, nothing extra to install.
"""
import json, os, re, sys, time, argparse, urllib.request, urllib.error
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
from engine_core import *

BUILD = "2026-12-12-paced-1"
GROQ_URL = os.environ.get("GROQ_URL", "https://api.groq.com/openai/v1/chat/completions")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
MAX_RETRIES = 2
con, df, tools = open_engine()
IDX = df.set_index("workspace_id")
TRUTH = pd.read_sql("select workspace_id, truth_action from ground_truth_labels", con).set_index("workspace_id").truth_action
VERSIONS = sorted(set(PROMPT_VERSIONS.values()))

def features(wid):
    r = IDX.loc[wid]
    return {"plan": r.plan, "seats": int(r.seats), "activation": round(float(r.activation), 3), "depth": round(float(r.depth), 3),
            "trend_4w": round(float(r.trend_4w), 3), "health_score": round(float(r.health_score), 1)}

def clean_version(v):
    v = str(v if v not in (None, "") else "v2").strip().strip('"').lower()
    if v.isdigit(): v = "v" + v
    return v

def as_json(v, default):
    """n8n may send a list or object either as real JSON or as a JSON string."""
    if v is None or v == "": return default
    if isinstance(v, str):
        try: return json.loads(v)
        except Exception: return default
    return v

def prepare(wid, version):
    wid = str(wid or "").strip()
    if not wid or wid in ("None", "undefined"):
        return 400, {"error": "workspace_id is missing.", "hint": "Call /echo with the same settings to see exactly what n8n sends."}
    if wid not in IDX.index: return 404, {"error": f"unknown workspace_id {wid!r}"}
    version = clean_version(version)
    if version not in VERSIONS: return 400, {"error": f"version must be one of {VERSIONS}, got {version!r}", "hint": "Use lowercase v2, or leave version out."}
    messages, extra, _ = prepare_compact(tools, wid, version)
    rule = IDX.loc[wid].action_type
    return 200, {"workspace_id": wid, "version": version, "rule_action": rule, "skip_ai": rule == "upgrade_conversation",
        "messages": messages, "allowed": sorted(BASE_ALLOWED | extra), "features": features(wid)}

def validate(b):
    """Needs only workspace_id and text. The allowed numbers and the prompt are rebuilt here."""
    text = b.get("text") or ""
    if not isinstance(text, str): text = json.dumps(text)
    try: retries = int(float(b.get("retries") or 0))
    except Exception: retries = 0
    wid = str(b.get("workspace_id") or "").strip()
    if wid:
        code, prep = prepare(wid, b.get("version"))
        if code != 200: return code, prep
        allowed, messages = prep["allowed"], prep["messages"]
    else:
        allowed, messages = as_json(b.get("allowed"), []), as_json(b.get("messages"), [])
    out, err = check_output(text, {float(x) for x in allowed})
    if out is not None: return 200, {"ok": True, "output": out, "error": None, "retries": retries, "give_up": False, "workspace_id": wid}
    retries += 1
    nxt = list(messages) + [{"role": "assistant", "content": text}, {"role": "user", "content": "VALIDATION_ERROR: " + err + ". Reply again with corrected JSON only."}]
    return 200, {"ok": False, "output": None, "error": err, "retries": retries, "give_up": retries > MAX_RETRIES, "messages": nxt, "workspace_id": wid}

# ---- Groq call with the same pacing and retry behaviour as the Streamlit app ----
def seconds(s):
    try: return sum(float(v) * (60 if u == "m" else 0.001 if u == "ms" else 1) for v, u in re.findall(r"(\d+\.?\d*)(ms|s|m)", s or ""))
    except Exception: return 0.0

_GROQ_LOCK = threading.Lock()
_GROQ_WINDOW = []
TPM_BUDGET = int(os.environ.get("GROQ_TPM_BUDGET", "7000"))

def _window_used(now):
    _GROQ_WINDOW[:] = [(t, n) for t, n in _GROQ_WINDOW if t > now - 60]
    return sum(n for _, n in _GROQ_WINDOW)

def groq_call(messages):
    """One Groq call at a time, paced so the last 60 seconds never exceed the token budget."""
    need = int(sum(len(str(m.get("content") or "")) for m in messages) / 3) + 1000
    with _GROQ_LOCK:
        while True:
            now = time.time(); used = _window_used(now)
            if used + need <= TPM_BUDGET or not _GROQ_WINDOW: break
            excess, acc, wait = used + need - TPM_BUDGET, 0, 1.0
            for t, n in _GROQ_WINDOW:
                acc += n
                if acc >= excess: wait = max(t + 60 - now, 0.5) + 0.2; break
            print(f"  Pacing for the per-minute token limit, {wait:.0f}s", flush=True); time.sleep(wait)
        started = time.time()
        j = _groq_request(messages)
        spent = int((j.get("usage") or {}).get("total_tokens") or need)
        _GROQ_WINDOW.append((started, spent))
        return j

def _groq_request(messages):
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key: raise RuntimeError('GROQ_API_KEY is not set. Add it to the .env file and restart the engine.')
    body = {"model": GROQ_MODEL, "messages": messages, "temperature": 0.2, "max_completion_tokens": 1500}
    if GROQ_MODEL.startswith("openai/gpt-oss"): body["reasoning_effort"] = "low"
    else: body["response_format"] = {"type": "json_object"}
    last = ""; failures = 0; deadline = time.time() + 600
    while failures < 8 and time.time() < deadline:
        req = urllib.request.Request(GROQ_URL, data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "engine-service"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")[:300]; last = f"HTTP {e.code} {text}"
            if e.code == 400 and ("reasoning_effort" in text or "response_format" in text):
                body.pop("reasoning_effort", None); body.pop("response_format", None); continue
            if e.code == 429:
                ra = str(e.headers.get("retry-after") or "")
                wait = float(ra) if ra.replace(".", "", 1).isdigit() else (seconds(e.headers.get("x-ratelimit-reset-tokens")) or 5)
                if wait > 90: raise RuntimeError(f"Groq daily limit reached. Try again in about {wait / 60:.0f} minutes.")
                print(f"  Groq rate limit, waiting {wait + 1:.0f}s", flush=True); time.sleep(wait + 1); continue
            if e.code in (500, 502, 503):
                failures += 1; time.sleep(min(2 ** failures, 20)); continue
            raise RuntimeError(last)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = "network: " + str(e); failures += 1; time.sleep(min(2 ** failures, 20)); continue
    raise RuntimeError("Groq stayed unavailable. Last problem: " + last)

def decide(b):
    """One call does everything for an account: build the prompt, ask Groq, validate, and retry with feedback."""
    code, prep = prepare(b.get("workspace_id"), b.get("version"))
    if code != 200: return code, prep
    wid = prep["workspace_id"]; t0 = time.time()
    def result(ok, out, err, retries, tokens, **kw):
        return 200, dict({"ok": ok, "output": out, "error": err, "retries": retries, "tokens": tokens, "give_up": not ok, "workspace_id": wid, "seconds": round(time.time() - t0, 1)}, **kw)
    if prep["skip_ai"]: return result(False, None, "A plan rule decided, the AI was not used", 0, 0, skipped=True)
    allowed = {float(x) for x in prep["allowed"]}; messages = list(prep["messages"]); retries = 0; tokens = 0
    while True:
        try: j = groq_call(messages)
        except Exception as e: return result(False, None, str(e)[:300], retries, tokens)
        tokens += int((j.get("usage") or {}).get("total_tokens") or 0)
        text = (((j.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
        out, err = check_output(text, allowed)
        if out is not None: return result(True, out, None, retries, tokens)
        retries += 1
        if retries > MAX_RETRIES: return result(False, None, err, retries, tokens)
        messages += [{"role": "assistant", "content": text or "(no reply)"}, {"role": "user", "content": "VALIDATION_ERROR: " + err + ". Reply again with corrected JSON only."}]


def tracking_con():
    c = sqlite3.connect(LIVE_DB, timeout=10)
    c.execute("pragma journal_mode=wal")
    c.execute("""create table if not exists run_tracking(request_id text primary key, run_id text unique, total integer, state text not null, created real not null, updated real not null, error text)""")
    c.commit()
    return c

def register_run(b):
    rid = str(b.get("run_id") or "").strip()
    req = str(b.get("request_id") or ("manual-"+rid)).strip()
    accounts = as_json(b.get("accounts"), [])
    if not rid or not isinstance(accounts, list): return 400, {"error":"run_id and accounts array required"}
    if any(not isinstance(x,dict) or x.get("workspace_id") not in IDX.index for x in accounts):
        return 400, {"error":"Unknown or missing workspace_id"}
    ids = [x["workspace_id"] for x in accounts]
    if len(set(ids)) != len(ids): return 400, {"error":"Duplicate workspace IDs: fix CSV before processing"}
    now = time.time()
    with tracking_con() as c:
        old = c.execute("select run_id from run_tracking where request_id=?", (req,)).fetchone()
        if old and old[0] and old[0] != rid: return 409, {"error":"Request already registered to another execution"}
        c.execute("""insert into run_tracking values(?,?,?,?,?,?,NULL)
            on conflict(request_id) do update set run_id=excluded.run_id,total=excluded.total,state=excluded.state,updated=excluded.updated""",
            (req,rid,len(ids),"processing" if ids else "empty",now,now))
    return 200, {"run_id":rid,"request_id":req,"total":len(ids),"accounts":accounts}

def fail_run(b):
    rid = str(b.get("run_id") or "")
    if not rid: return 400, {"error":"run_id required"}
    with tracking_con() as c:
        c.execute("update run_tracking set state='failed', error=?, updated=? where run_id=?", (str(b.get("error") or "Workflow failed")[:500], time.time(), rid))
    return 200, {"ok":True}

# One lock keeps database work orderly; the slow Groq call in decide() runs outside it.
_LOCK = threading.RLock()
def _locked(fn):
    def wrapper(*a, **k):
        with _LOCK: return fn(*a, **k)
    return wrapper
prepare = _locked(prepare)
register_run = _locked(register_run)
fail_run = _locked(fail_run)

class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128
    # On Windows, address reuse lets a second copy bind the same port silently while the old copy keeps answering.
    allow_reuse_address = os.name != "nt"

class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): print("  " + (fmt % args), flush=True)
    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def _raw(self):
        """Read the request body whether it arrives with a Content-Length or in chunks."""
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            data = b""
            while True:
                line = self.rfile.readline()
                if not line: break
                s = line.strip()
                if not s: continue
                size = int(s.split(b";")[0], 16)
                if size == 0:
                    self.rfile.readline(); break
                data += self.rfile.read(size); self.rfile.readline()
            return data
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _body(self):
        """Body as a dict. Accepts JSON, form-encoded bodies, and query parameters in the URL."""
        raw = self._raw(); self._last_raw = raw
        ctype = (self.headers.get("Content-Type") or "").lower()
        b = {}
        if raw.strip():
            if "x-www-form-urlencoded" in ctype: b = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}
            else: b = json.loads(raw.decode("utf-8-sig"))
        if isinstance(b, dict):
            b = {str(k).strip(): v for k, v in b.items()}
            for k, v in parse_qs(urlparse(self.path).query).items(): b.setdefault(k, v[0])
        return b

    def _echo(self):
        raw = self._raw()
        shown = {k: v for k, v in self.headers.items() if k.lower() in ("content-type", "content-length", "transfer-encoding", "user-agent")}
        res = {"build": BUILD, "method": self.command, "path": self.path, "headers": shown, "body_text": raw.decode("utf-8", "replace")[:2000], "body_bytes": len(raw)}
        print("  ECHO", res, flush=True); self._send(200, res)

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/health":
            return self._send(200, {"ok": True, "build": BUILD, "accounts": int(len(df)), "rules": RULES, "prompt_versions": VERSIONS,
                                    "groq_key_set": bool(os.environ.get("GROQ_API_KEY", "").strip()), "groq_model": GROQ_MODEL})
        if u.path == "/echo": return self._echo()
        if u.path == "/prepare":
            try: return self._send(*prepare(q.get("workspace_id"), q.get("version")))
            except Exception as e: return self._send(500, {"error": type(e).__name__ + ": " + str(e)})
        self._send(404, {"error": "unknown path"})

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/echo": return self._echo()
        try: b = self._body()
        except Exception as e: return self._send(400, {"error": "The body could not be read as JSON: " + str(e)})
        try:
            if not isinstance(b, dict): return self._send(400, {"error": "Body must be a JSON object"})
            if not b: print("  WARNING empty body on", path, "- n8n sent no fields. Content-Length:", self.headers.get("Content-Length"), flush=True)
            if path == "/runs/register": return self._send(*register_run(b))
            if path == "/runs/fail": return self._send(*fail_run(b))
            if path == "/prepare": return self._send(*prepare(b.get("workspace_id"), b.get("version")))
            if path == "/validate": return self._send(*validate(b))
            if path == "/decide": return self._send(*decide(b))
            if path == "/finish":
                wid = str(b.get("workspace_id") or "").strip()
                if wid not in IDX.index: return self._send(404, {"error": f"unknown workspace_id {wid!r}"})
                ai = as_json(b.get("ai_output"), None)
                with _LOCK:
                    res = log_live(b.get("run_id", "run"), wid, IDX.loc[wid].action_type, ai, b.get("retries", 0), b.get("tokens", 0), TRUTH.get(wid))
                return self._send(200, res)
        except Exception as e:
            return self._send(500, {"error": type(e).__name__ + ": " + str(e)})
        self._send(404, {"error": "unknown path"})

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--export", help="write the accounts CSV for n8n to this path, then exit")
    a = ap.parse_args()
    if a.export:
        print(f"Wrote {export_accounts_csv(a.export)} accounts to {a.export}"); sys.exit(0)
    try: server = Server(("0.0.0.0", a.port), Handler)
    except OSError as e:
        print(f"Could not start on port {a.port}: {e}\nAnother copy is probably still running. Close it, or start this one on a free port: python engine_api.py --port {a.port + 1}")
        sys.exit(1)
    print(f"Engine service build {BUILD} on http://localhost:{a.port}  ({len(df)} accounts, model {GROQ_MODEL}, key {'set' if os.environ.get('GROQ_API_KEY') else 'NOT SET'}). Stop with Ctrl+C.", flush=True)
    server.serve_forever()
