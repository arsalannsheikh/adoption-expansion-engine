# Adoption & Expansion Engine

A prototype that turns account usage data into a recommended next action for every customer account. Rules decide the clear cases, an AI model second-guesses the rest, and a person settles every disagreement.

> **Unofficial prototype.** This project is not connected to, affiliated with, or endorsed by Langdock. It uses **synthetic data only**. No Langdock customer data is used anywhere.

- **Public demo (read-only, saved run):** https://adoption.arsalansheikh.com
- **Full version with live runs:** https://adoption-lab.arsalansheikh.com (protected by an email login)

## What it does

Each of the 302 synthetic workspaces gets one of four actions:

| Action | When it applies |
|---|---|
| Upgrade conversation | A plan limit is hit, or Governance is switched on while on the Core plan |
| Rescue | Usage is falling and the health score is weak |
| Adoption enablement | Seats are bought but activation and depth are low |
| Monitor | Nothing needs attention |

The decision flow:

1. **Plan rules** decide the upgrade conversations. The AI is not used for these.
2. **The AI** gets a compact summary of every other account and proposes an action.
3. **A validator** rejects any AI answer that is not valid JSON, names an unknown action, or quotes a number that is not in the account data. A rejected answer is retried (up to 2 times) with feedback.
4. **Agreement** between rules and AI is decided automatically.
5. **Disagreement**, or no valid AI answer, goes to a human review queue. A person accepts the rules, accepts the AI, or picks another action.

## Architecture

| Part | What it is |
|---|---|
| `app.py` | Streamlit dashboard: accounts, run results, review queue, Governance list, evaluation, metric sources |
| `engine_core.py` | Rules, tools, validator, triage logic and the synthetic data generator |
| `engine_api.py` | Small internal HTTP service that n8n calls (`/prepare`, `/decide`, `/finish`, `/runs/register`, `/runs/fail`, `/health`). It also paces calls to the model |
| n8n workflows | `Engine Progress` (runs the batch and reports progress) and `Engine Error reporting` (marks a run failed) |
| Model | Groq, `openai/gpt-oss-20b` (free tier) |
| Storage | SQLite files in a mounted `data/` folder |
| Hosting | One Oracle Cloud VM running Docker Compose, with Cloudflare Tunnel and Cloudflare Access in front |

The dashboard starts a run through an n8n webhook that needs a header token. The engine service has no login of its own, so it is only reachable on the internal Docker network and its port is never published.

## Two modes, one codebase

| | Lab | Demo |
|---|---|---|
| Address | `adoption-lab` | `adoption` |
| Access | Email login (Cloudflare Access) | Public |
| Setting | default | `APP_MODE=demo` |
| Starts real runs | Yes, through n8n and Groq | No |
| Secrets in the container | Groq key and webhook token | None |
| Review decisions | Saved to the database | Kept in the visitor's browser session only |
| Data | Live run results | A saved 50-account run (`demo_data/live_runs_snapshot.csv`) |

In the demo, **Run** replays the saved run with a progress bar. No AI is called.

## One measured run

Run 64 processed 50 accounts from the synthetic dataset, before any human review:

| Measure | Result |
|---|---|
| Decided automatically | 37 of 50 (74%) |
| Plan rule decided, AI skipped | 17 |
| Sent to the AI | 33, all with a valid answer |
| Rules and AI disagree, sent to review | 13 |

Accuracy against the simulated answer key was 90% for the rules alone and 67% for the AI alone. The key is generated, not real, so these numbers describe this prototype on synthetic data. They say nothing about real customers. One 50-account run is also a small sample.

## Limits I hit

- **Rate limits.** A first 100-account run failed because requests arrived faster than the free tier's per-minute token limit allows, and the engine handled one request at a time. The engine now serves requests in parallel and spaces its AI calls to stay inside the limit. That is why the saved run has 50 accounts.
- **Speed.** At the free tier's limit, roughly four AI decisions fit in a minute.
- **No uptime history.** The VM setup works, but I have not measured its reliability over time.

## Run it yourself

You need Docker, a Groq API key and an n8n instance.

1. Copy `.env.example` to `.env` and fill in the values. Never commit `.env`.
2. Start the services:
   ```
   docker compose up -d --build
   ```
3. Import the two workflows from the `n8n/` folder into n8n, create a Header Auth credential for the webhook, and point the HTTP nodes at `adoption-engine-api`.
4. To refresh the demo snapshot from a finished run:
   ```
   docker exec -i adoption-engine-live python - 64 < export_demo_snapshot.py > demo_data/live_runs_snapshot.csv
   ```

Dependencies are pinned in `requirements.txt`: Streamlit 1.68.0, pandas 3.1.2, NumPy 2.5.5, Altair 6.4.0 and requests 2.34.2.

## Where the numbers come from

Every figure in the app is tagged **Documented**, **Assumed** or **Unconfirmed**. The Metric sources tab lists them. Plan and price facts follow Langdock's public pages as checked on 23 November 2026. Thresholds such as the Rescue rule were tuned on simulated data and are not validated on real customers.

## Safety notes

- The engine service has no authentication. Keep it internal.
- The n8n editor should sit behind an access policy.
- The public demo has no Groq key and no webhook token.
