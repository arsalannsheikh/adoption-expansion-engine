"""Prints one saved run as CSV so the read-only demo can show it without a database or any AI call.

Run it inside the dashboard container (it reads the same live_runs.db the dashboard shows):
    docker exec -i adoption-engine-live python - 64 < export_demo_snapshot.py > demo_data/live_runs_snapshot.csv
"""
import sys, sqlite3
import pandas as pd
from engine_core import LIVE_DB

run_id = sys.argv[1] if len(sys.argv) > 1 else sys.exit("Give the run number, for example: python - 64")
con = sqlite3.connect(LIVE_DB)
runs = pd.read_sql("select * from live_runs where run_id=?", con, params=(run_id,))
if runs.empty:
    sys.exit(f"Run {run_id} not found in {LIVE_DB}")
try:
    log = pd.read_sql("select workspace_id, decided_by from review_log where run_id=?", con, params=(run_id,))
except Exception:
    log = pd.DataFrame(columns=["workspace_id", "decided_by"])
runs.merge(log, on="workspace_id", how="left").to_csv(sys.stdout, index=False)
