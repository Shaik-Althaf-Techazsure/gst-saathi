"""Wait for the launch rate limit to clear, then make ONE adapt call that also
translates a sample into six Indian languages; poll until done and download.

  .venv/bin/python -I scripts/adapt_job.py HH:MM [MAX_ROWS] [SAMPLE_RATE]
"""
import io
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

c = Adaption()
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
ds = state["seed_id"]
src = (ROOT / "scripts/pipeline.py").read_text()
BLUEPRINT = src.split('BLUEPRINT = """')[1].split('"""')[0]
LANGS = ["hi", "ta", "bn", "mr", "te", "gu"]
start_at = sys.argv[1]
max_rows = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
rate = float(sys.argv[3]) if len(sys.argv) > 3 else 0.15


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


if not state.get("adapt_launched"):
    target = datetime.combine(datetime.now().date(), datetime.strptime(start_at, "%H:%M").time())
    wait = (target - datetime.now()).total_seconds()
    if wait > 0:
        log(f"sleeping {int(wait)}s until {start_at}")
        time.sleep(wait)
    for attempt in range(3):
        try:
            r = c.datasets.adapt(
                ds, column_mapping={"prompt": "prompt", "completion": "completion"},
                brand_controls={"blueprint": BLUEPRINT, "length": "concise"},
                training_type="instruction_dataset",
                job_specification={"max_rows": max_rows, "idempotency_key": "gst-saathi-adapt-v1"},
                translate={"languages": LANGS, "sample_rate": rate})
            log("launched:", json.dumps(r.model_dump(), default=str)[:800])
            state["adapt_launched"] = True
            state_p.write_text(json.dumps(state, indent=2))
            break
        except Exception as e:
            msg = str(e)
            log("launch failed:", msg[:300])
            m = re.search(r"Retry after (\d+) seconds", msg)
            if not m:
                sys.exit(1)
            time.sleep(int(m.group(1)) + 30)

while True:
    s = c.datasets.get_status(ds).model_dump()
    log("status", s.get("status"), "progress", s.get("progress"))
    if s.get("status") in ("ready", "succeeded", "failed", "cancelled"):
        break
    time.sleep(90)

resp = c.datasets.download(ds, file_format="csv")
data = resp.read() if hasattr(resp, "read") else resp.content
out = ROOT / "data/adaption/adapted.csv"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(data)
df = pd.read_csv(io.BytesIO(data))
log(f"downloaded {len(df)} rows -> {out}; columns {list(df.columns)}")
