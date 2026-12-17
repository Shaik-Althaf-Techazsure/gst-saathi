"""Poll an AutoScientist run until it ends; print a line per change."""
import json, sys, time
from pathlib import Path
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption
c = Adaption()
run_id = sys.argv[1] if len(sys.argv) > 1 else json.loads((ROOT / "data/state.json").read_text())["run_id"]
last = None
while True:
    try:
        r = c.autoscientist.get(run_id).model_dump()
    except Exception as e:
        print(time.strftime("%H:%M"), "poll error:", str(e)[:200], flush=True); time.sleep(120); continue
    key = (r["status"], r.get("iterations_completed"), r.get("best_win_rate"), r.get("download_available"))
    if key != last:
        print(time.strftime("%H:%M"), json.dumps({k: r.get(k) for k in ["status", "iterations_completed", "best_win_rate", "best_accuracy", "download_available", "error"]}), flush=True)
        last = key
    if r["status"] not in ("running", "pending", "queued", "starting"):
        print(json.dumps(r, default=str, indent=1)); break
    time.sleep(120)
