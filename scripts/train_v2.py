"""Build the v2 training set and start AutoScientist on it.

v2 = up to 6 verified seed rows per entry (all 1,541 entries) + Adaption's adapted and translated rows.
Every adapted answer is checked against the official table (stated rate, HSN and the exact notification numbers it cites); answers that drifted are
replaced by the table answer, so no label can disagree with the notifications.

Adaption's output shape (adapt + translate):
  target_language_code == "original": the improved question is inside enhanced_completion as
      "Question: <q>\\n\\n<answer>"; enhanced_prompt is empty.
  other codes (hi, ta, ...): prompt/completion hold the translation; enhanced_completion is not used.

  .venv/bin/python -I scripts/train_v2.py DEADLINE_HH:MM [TAG] [--dry-run]
Waits for data/adaption/adapted.csv until the deadline, then trains with or without it.
"""
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

PROC, ADAPTED = ROOT / "data/processed", ROOT / "data/adaption/adapted.csv"
TAG = sys.argv[2] if len(sys.argv) > 2 else "v2"
DRY = "--dry-run" in sys.argv
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def stated_rate(text):
    first = text.strip().splitlines()[0] if text.strip() else ""
    m = re.match(r"\**GST\**:?\**\s*(Nil|\d+(?:\.\d+)?)\s*%?", first)
    return None if not m else (0.0 if m.group(1) == "Nil" else float(m.group(1)))


def hsn_ok(text, hsn):
    if not isinstance(hsn, str) or not hsn.strip():
        return True
    m = re.search(r"HSN:?\**\s*([^\n]+)", text)
    return bool(m) and re.sub(r"\D", "", hsn)[:4] in re.sub(r"\D", "", m.group(1))


def notifs(text):
    return set(re.findall(r"\b\d{1,2}/20\d\d\b", text))


deadline = datetime.combine(datetime.now().date(), datetime.strptime(sys.argv[1], "%H:%M").time())
while not ADAPTED.exists() and datetime.now() < deadline:
    time.sleep(30)

table = pd.read_csv(PROC / "rate_table.csv", dtype=str).set_index("entry_id")
seed_v1 = pd.read_csv(PROC / "seed_train.csv")
answer_of = seed_v1.drop_duplicates("entry_id").set_index("entry_id").completion.to_dict()

parts = []
v2 = pd.read_csv(PROC / "seed_train_v2.csv").sample(frac=1, random_state=21)
v2 = v2.groupby("entry_id", group_keys=False).head(6)
parts.append(v2.assign(src="seed", lang="en")[["prompt", "completion", "entry_id", "src", "lang"]])
log("seed rows:", len(v2))

if ADAPTED.exists():
    a = pd.read_csv(ADAPTED)
    log("adapted file:", len(a), "rows; languages:", a.target_language_code.value_counts().to_dict())
    stats, rows = Counter(), []
    for _, r in a.iterrows():
        eid = r.entry_id
        if eid not in table.index or eid not in answer_of:
            stats["unknown entry"] += 1
            continue
        g, hsn = float(table.at[eid, "gst_rate"]), table.at[eid, "hsn"]
        lang = r.target_language_code
        if lang == "original":
            lang = "en"
            ec = str(r.enhanced_completion).strip()
            m = re.match(r"\**Question:?\**:?\s*(.+?)\n\s*\n(.*)", ec, re.S)
            q, comp = (m.group(1).strip(), m.group(2).strip()) if m else (str(r.prompt).strip(), ec)
        else:
            q, comp = str(r.prompt).strip(), str(r.completion).strip()
        if not q or q == "nan":
            stats["no question"] += 1
            continue
        if stated_rate(comp) == g and hsn_ok(comp, hsn) and notifs(comp) == notifs(answer_of[eid]):
            stats[f"kept {lang}"] += 1
        else:
            comp = answer_of[eid]
            stats[f"restored {lang}"] += 1
        rows.append(dict(prompt=q, completion=comp, entry_id=eid, src="adaption", lang=lang))
    parts.append(pd.DataFrame(rows))
    log("adapted rows:", dict(sorted(stats.items())))
else:
    log("no adapted file by deadline; training on seed only")

final = pd.concat(parts, ignore_index=True).drop_duplicates(["prompt", "completion"])
test = pd.read_csv(PROC / "test.csv")
final = final[~final.prompt.isin(set(test.prompt))].sample(frac=1, random_state=4).reset_index(drop=True)
final.to_csv(PROC / f"final_train_{TAG}.csv", index=False)
log(f"final {TAG} rows:", len(final), "| by src/lang:", final.groupby(["src", "lang"]).size().to_dict())
if DRY:
    sys.exit(0)

c = Adaption()
up = PROC / f"final_upload_{TAG}.csv"
final[["prompt", "completion"]].to_csv(up, index=False)
fkey, rkey = f"final_{TAG}_id", f"run_{TAG}_id"
if not state.get(fkey):
    r = c.datasets.upload_file(up, name=f"gst-saathi-final-{TAG}", processing_mode="raw",
                               column_mapping={"prompt": "prompt", "completion": "completion"})
    state[fkey] = r.dataset_id
    state_p.write_text(json.dumps(state, indent=2))
while True:
    s = c.datasets.get_status(state[fkey]).model_dump()
    log("ingest", s.get("status"))
    if s.get("status") in ("succeeded", "ready", "failed"):
        break
    time.sleep(15)

if not state.get(rkey):
    while True:
        try:
            run = c.autoscientist.create(
                dataset_id=state[fkey], model="Qwen/Qwen3.5-2B", training_method="instruction",
                max_iterations=1, target_win_rate=0.85, idempotency_key=f"gst-saathi-{TAG}",
                hyperparams={"training_type": "lora", "n_epochs": 3, "learning_rate": 2e-4, "batch_size": 8,
                             "lora_r": 16, "lora_alpha": 32, "lora_dropout": 0.05, "lr_scheduler_type": "cosine",
                             "warmup_ratio": 0.03, "train_on_inputs": False})
            break
        except Exception as e:  # launch rate limit: wait as told, then retry
            m = re.search(r"(\d+)\s*s", str(e))
            wait = int(m.group(1)) + 30 if m else 300
            log("launch refused:", str(e)[:200], "| retry in", wait, "s")
            time.sleep(wait)
    state[rkey] = run.id
    state_p.write_text(json.dumps(state, indent=2))
    log(f"AutoScientist {TAG} started:", json.dumps(run.model_dump(), default=str)[:400])
print(state[rkey])
