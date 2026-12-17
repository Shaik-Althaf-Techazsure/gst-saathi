"""Turn answer reports from the app into the next Adaption round.

  .venv/bin/python -I scripts/feedback_to_adaption.py export   # workspace reports -> data/processed/feedback_rows.jsonl
  .venv/bin/python -I scripts/feedback_to_adaption.py upload   # ... and upload them to Adaption as a dataset
  .venv/bin/python -I scripts/feedback_to_adaption.py adapt    # ... and have Adaptive Data write 3 more phrasings of
                                                                #     each reported question (same goods, same answer)

Reads the workspace at DATA_DIR (default data/app). Only reports where someone picked the right official entry
are used, and every answer is generated from that entry (app/feedback.py), so a report can never put a wrong
rate into training. The rows are in the model's own prompt format, ready to concatenate with the training set
of the next build (as scripts/build_v6.py does with the WhatsApp-style rows); `adapt` multiplies them first.
"""
import json
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
from app.feedback import training_rows  # noqa: E402

PROC = ROOT / "data/processed"
OUT = PROC / "feedback_rows.jsonl"
state_p = ROOT / "data/state.json"
BLUEPRINT = """Write the same question about India's GST rate the way other traders would ask it: keep exactly the same
goods (material, type, size, use), vary the wording, language mix (English, Hinglish, the question's own script)
and formality. Never put the rate, HSN code or notification in the question. Keep the reference answer exactly."""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


rows = training_rows()
cmd = sys.argv[1] if len(sys.argv) > 1 else "export"
with OUT.open("w") as f:
    for r in rows:
        f.write(json.dumps({"prompt": r["prompt"], "completion": r["completion"]}, ensure_ascii=False) + "\n")
log(f"{len(rows)} training rows from {len({r['feedback_id'] for r in rows})} reports -> {OUT.relative_to(ROOT)}")
if cmd == "export" or not rows:
    sys.exit(0)

from adaption import Adaption  # noqa: E402

c = Adaption()
state = json.loads(state_p.read_text())
stamp = time.strftime("%Y%m%d-%H%M")
r = c.datasets.upload_file(OUT, name=f"gst-saathi-feedback-{stamp}")
state.setdefault("feedback_datasets", []).append({"id": r.dataset_id, "rows": len(rows), "at": stamp})
state_p.write_text(json.dumps(state, indent=2))
log("uploaded", r.dataset_id)
if cmd != "adapt":
    sys.exit(0)

# Adaptive Data on the question -> answer pairs (not the long grounded prompts)
qa = pd.DataFrame([{"prompt": r["prompt"].rsplit("Question: ", 1)[-1], "completion": r["completion"]}
                   for r in rows if r["task"] == "grounded"]).drop_duplicates()
src = PROC / "feedback_qa.csv"
qa.to_csv(src, index=False)
ds = c.datasets.upload_file(src, name=f"gst-saathi-feedback-qa-{stamp}").dataset_id
while c.datasets.get_status(ds).model_dump().get("status") not in ("ready", "succeeded", "awaiting_input"):
    time.sleep(10)
job = c.datasets.adapt(ds, column_mapping={"prompt": "prompt", "completion": "completion"},
                       brand_controls={"blueprint": BLUEPRINT, "length": "concise"}, training_type="instruction_dataset",
                       job_specification={"max_rows": len(qa) * 3, "idempotency_key": f"gst-saathi-feedback-{stamp}"})
state["feedback_datasets"][-1]["adapt_id"] = job.dataset_id or ds
state_p.write_text(json.dumps(state, indent=2))
log("Adaptive Data launched:", job.dataset_id or ds, "- fetch it with scripts/messy_test.py's parser once it succeeds")
