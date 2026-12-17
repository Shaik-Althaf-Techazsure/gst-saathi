"""Build the v2 training set and start AutoScientist v2.

v2 = up to 6 verified seed rows per entry (all 1,541 entries) + every Adaption-adapted/translated
row whose answer still matches the official table (answers that drifted are restored from the table).

  .venv/bin/python -I scripts/train_v2.py DEADLINE_HH:MM
Waits for data/adaption/adapted.csv until the deadline, then trains with or without it.
"""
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

PROC, ADAPTED = ROOT / "data/processed", ROOT / "data/adaption/adapted.csv"
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
c = Adaption()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


deadline = datetime.combine(datetime.now().date(), datetime.strptime(sys.argv[1], "%H:%M").time())
while not ADAPTED.exists() and datetime.now() < deadline:
    time.sleep(30)

seed_v1 = pd.read_csv(PROC / "seed_train.csv")
rate_of = seed_v1.drop_duplicates("entry_id").set_index("entry_id").gst_rate.to_dict()
answer_of = seed_v1.drop_duplicates("entry_id").set_index("entry_id").completion.to_dict()
entry_by_completion = seed_v1.drop_duplicates("completion").set_index("completion").entry_id.to_dict()

parts = []
v2 = pd.read_csv(PROC / "seed_train_v2.csv").sample(frac=1, random_state=21)
v2 = v2.groupby("entry_id", group_keys=False).head(6)
parts.append(v2.assign(src="seed", lang="en")[["prompt", "completion", "entry_id", "src", "lang"]])
log("seed rows:", len(v2))

if ADAPTED.exists():
    a = pd.read_csv(ADAPTED)
    log("adapted file:", len(a), "rows; columns:", list(a.columns))
    pcol = next(c_ for c_ in ["enhanced_prompt", "prompt"] if c_ in a.columns)
    ccol = next(c_ for c_ in ["enhanced_completion", "completion"] if c_ in a.columns)
    ocol = "completion" if ccol != "completion" and "completion" in a.columns else None
    lcol = next((c_ for c_ in ["target_language_code", "target_language", "language"] if c_ in a.columns), None)
    kept = fixed = skipped = 0
    rows = []
    for _, r in a.iterrows():
        eid = r.get("entry_id") if "entry_id" in a.columns else None
        if (eid is None or pd.isna(eid)) and ocol:
            eid = entry_by_completion.get(r[ocol])
        if eid not in rate_of or pd.isna(r[pcol]) or pd.isna(r[ccol]):
            skipped += 1
            continue
        g = float(rate_of[eid])
        comp = str(r[ccol]).strip()
        first = comp.splitlines()[0] if comp else ""
        m = re.match(r"GST:\s*(Nil|\d+(?:\.\d+)?)\s*%?", first)
        stated = None if not m else (0.0 if m.group(1) == "Nil" else float(m.group(1)))
        if stated is not None and stated == g:
            kept += 1
        else:
            comp = answer_of[eid]
            fixed += 1
        lang = str(r[lcol]) if lcol and not pd.isna(r[lcol]) else "en"
        rows.append(dict(prompt=str(r[pcol]).strip(), completion=comp, entry_id=eid, src="adaption", lang=lang))
    ad = pd.DataFrame(rows)
    parts.append(ad)
    log(f"adapted rows kept as-is {kept}, answers restored from table {fixed}, skipped {skipped}")
else:
    log("no adapted file by deadline; training on seed only")

final = pd.concat(parts, ignore_index=True).drop_duplicates(["prompt", "completion"])
test = pd.read_csv(PROC / "test.csv")
final = final[~final.prompt.isin(set(test.prompt))].sample(frac=1, random_state=4).reset_index(drop=True)
final.to_csv(PROC / "final_train_v2.csv", index=False)
log("final v2 rows:", len(final), "| by src/lang:", final.groupby(["src", "lang"]).size().to_dict())

up = PROC / "final_upload_v2.csv"
final[["prompt", "completion"]].to_csv(up, index=False)
if not state.get("final_v2_id"):
    r = c.datasets.upload_file(up, name="gst-saathi-final-v2", processing_mode="raw",
                               column_mapping={"prompt": "prompt", "completion": "completion"})
    state["final_v2_id"] = r.dataset_id
    state_p.write_text(json.dumps(state, indent=2))
while True:
    s = c.datasets.get_status(state["final_v2_id"]).model_dump()
    log("ingest", s.get("status"))
    if s.get("status") in ("succeeded", "ready", "failed"):
        break
    time.sleep(15)

if not state.get("run_v2_id"):
    run = c.autoscientist.create(
        dataset_id=state["final_v2_id"], model="Qwen/Qwen3.5-2B", training_method="instruction",
        max_iterations=1, target_win_rate=0.85, idempotency_key="gst-saathi-v2",
        hyperparams={"training_type": "lora", "n_epochs": 3, "learning_rate": 2e-4, "batch_size": 8,
                     "lora_r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "lr_scheduler_type": "cosine",
                     "warmup_ratio": 0.03, "train_on_inputs": False})
    state["run_v2_id"] = run.id
    state_p.write_text(json.dumps(state, indent=2))
    log("AutoScientist v2 started:", json.dumps(run.model_dump(), default=str)[:600])
