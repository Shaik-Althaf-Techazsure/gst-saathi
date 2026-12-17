"""v6 training data: v5 + WhatsApp-style questions answered from the entries the app's search finds.

v5 refused WhatsApp-style questions it could have answered ("None of the official entries given matches") for
5 of its 12 misses on the WhatsApp-style test set: it had never seen slangy questions next to the entries.
Adaptive Data rewrote 2,000 English training questions the way shopkeepers type them (scripts/messy_test.py
launch train), only for goods that are NOT in the test set. Each becomes a `grounded` row: the entries the app's
search returns for that question (the right one always among them) -> the verified table answer (never Adaption's
rewritten answer).

  .venv/bin/python -I scripts/build_v6.py
"""
import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag import prompt_v3  # noqa: E402
from app.rates import table  # noqa: E402

PROC = ROOT / "data/processed"
T = table()
rng = random.Random(6)
MAX_VARIANTS = 2


def grounded(q: str, answer: str, eid: str) -> str:
    e = T.get(eid)
    others = [h for h in T.search(q, 8) if h["entry_id"] != eid][:4]
    others.insert(rng.randrange(len(others) + 1), e)
    if rng.random() < 0.7:
        rng.shuffle(others)
    return prompt_v3(q, others)


v5 = pd.read_csv(PROC / "final_train_v5.csv")
m = pd.read_csv(PROC / "train_messy.csv")
test_ids = set(pd.read_csv(PROC / "test.csv").entry_id)
assert not set(m.entry_id) & test_ids, "WhatsApp-style training questions must not share goods with the test set"
rows, seen = [], set()
for r in m.itertuples():
    variants = [v.strip() for v in str(r.prompt).split("\n") if 8 <= len(v.strip()) <= 300][:MAX_VARIANTS]
    for v in variants:
        if v.lower() in seen:
            continue
        seen.add(v.lower())
        rows.append({"prompt": grounded(v, r.answer, r.entry_id), "completion": r.answer, "task": "grounded", "lang": "messy"})
hit = sum(r["completion"].split("\n")[0] and True for r in rows)
print(f"WhatsApp-style grounded rows: {len(rows)} from {len(m)} questions")
final = pd.concat([v5, pd.DataFrame(rows)]).drop_duplicates(["prompt", "completion"]).sample(frac=1, random_state=6)
final = final.reset_index(drop=True)
final.to_csv(PROC / "final_train_v6.csv", index=False)
with (PROC / "final_upload_v6.jsonl").open("w") as f:
    for r in final.itertuples():
        f.write(json.dumps({"prompt": r.prompt, "completion": r.completion}, ensure_ascii=False) + "\n")
print("rows", len(final), "| by task:", final.task.value_counts().to_dict(), "| messy", (final.lang == "messy").sum())
