"""Upload the v3 training set and start AutoScientist on it (retrying while the launch rate limit holds).

  .venv/bin/python -I scripts/train_v3.py [MODEL] [TAG]
"""
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

MODEL = sys.argv[1] if len(sys.argv) > 1 else "Qwen/Qwen3.5-2B"
TAG = sys.argv[2] if len(sys.argv) > 2 else "v3"
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
c = Adaption()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def save():
    state_p.write_text(json.dumps(state, indent=2))


fkey, rkey = ("final_v3_id" if TAG == "v3" else f"final_{TAG}_id"), f"run_{TAG}_id"  # one run per dataset at a time
if not state.get(fkey):
    r = c.datasets.upload_file(ROOT / f"data/processed/final_upload_{TAG if (ROOT / f'data/processed/final_upload_{TAG}.jsonl').exists() else 'v3'}.jsonl", name=f"gst-saathi-final-{TAG}",
                               processing_mode="raw", column_mapping={"prompt": "prompt", "completion": "completion"})
    state[fkey] = r.dataset_id
    save()
    log("uploaded", r.dataset_id)
while True:
    s = c.datasets.get_status(state[fkey]).model_dump()
    log("ingest", s.get("status"), s.get("row_count"))
    if s.get("status") in ("succeeded", "ready", "failed"):
        break
    time.sleep(10)

if not state.get(rkey):
    while True:
        try:
            run = c.autoscientist.create(
                dataset_id=state[fkey], model=MODEL, training_method="instruction",
                max_iterations=1, target_win_rate=0.85, idempotency_key=f"gst-saathi-{TAG}",
                hyperparams={"training_type": "lora", "n_epochs": 2, "learning_rate": 2e-4, "batch_size": 8,
                             "lora_r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "lr_scheduler_type": "cosine",
                             "warmup_ratio": 0.03, "train_on_inputs": False})
            break
        except Exception as e:  # launch rate limit: wait as told, then retry
            m = re.search(r"Retry after (\d+)", str(e))
            if not m:
                log("launch failed:", str(e)[:400])
                sys.exit(1)
            wait = int(m.group(1)) + 10
            log("launch refused, retry in", wait, "s")
            time.sleep(wait)
    state[rkey] = run.id
    save()
    log(f"AutoScientist {TAG} started:", json.dumps(run.model_dump(), default=str)[:600])

while True:
    r = c.autoscientist.get(state[rkey]).model_dump()
    log(TAG, r.get("status"), "iterations", r.get("iterations_completed"), "win rate", r.get("best_win_rate"))
    if r.get("status") in ("succeeded", "failed", "cancelled"):
        (ROOT / f"data/run_result_{TAG}.json").write_text(json.dumps(r, default=str, indent=1))
        break
    time.sleep(60)
