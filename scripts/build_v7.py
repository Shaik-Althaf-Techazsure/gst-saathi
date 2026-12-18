"""v7 training data: v5 + bill lines, the item named the way suppliers print it, answered from the entries the app's
search finds.

v5 says "None of the official entries given matches" for item names as suppliers print them, often with the right
entry among those it was given: on 149 supplier-style names outside the test set it got 78 rates in force right and
was not sure on 64 even after the app's clean-up (eval/bills/names_dev.json). Adaptive Data wrote such names for
every other entry outside the test set (scripts/bill_names.py launch|fetch --train: 879 entries, not the test
entries and not the 150 dev ones). Each name becomes the question the bill check asks (billcheck.line_question: with
the HSN as bills print it, sometimes without, sometimes as printed before the clean-up) and a `grounded` row: the
entries the app's search returns for that question, the right one always among them, -> the verified table answer
(the seed answer for the entry, never a model's). A few rows leave the right entry out and teach "none matches".

  .venv/bin/python -I scripts/build_v7.py
"""
import json
import random
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import make_bills as mb  # noqa: E402
from app import billcheck as bc  # noqa: E402
from app.rag import prompt_v3  # noqa: E402
from app.rates import table  # noqa: E402

PROC = ROOT / "data/processed"
T = table()
rng = random.Random(7)
NONE = ("None of the official entries given matches these goods, so I can't state the rate from them. "
        "Search the rate table by the product's HSN code or describe the goods more exactly.")


def grounded(q: str, eid: str, none: bool = False) -> str:
    e = T.get(eid)
    others = [h for h in T.search(q, 8) if h["entry_id"] != eid]
    if none:
        ctx = others[:5]
    else:
        ctx = others[:4]
        ctx.insert(rng.randrange(len(ctx) + 1), e)
    if rng.random() < 0.7:
        rng.shuffle(ctx)
    return prompt_v3(q, ctx)


names = pd.read_csv(PROC / "bill_item_names_train.csv")
test_ids = set(pd.read_csv(PROC / "test.csv").entry_id)
dev_ids = set(pd.read_csv(PROC / "bill_names_dev_src.csv").entry_id)
assert not set(names.entry_id) & (test_ids | dev_ids), "training names must not share goods with the test or dev sets"
v2b = pd.read_csv(PROC / "final_train_v2b.csv")
answer = v2b[(v2b.src == "seed") & (v2b.lang == "en")].drop_duplicates("entry_id").set_index("entry_id").completion
hsn_of = {it["entry_id"]: it["hsn"] for it in mb.pool(dev=True)}

rows, skipped = [], 0
for r in names.itertuples():
    if r.entry_id not in answer.index:
        skipped += 1
        continue
    hsn = hsn_of.get(r.entry_id)
    qs = [bc.line_question(r.bill_name, hsn)]  # as the app asks
    if rng.random() < 0.4:
        qs.append(bc.line_question(r.bill_name, None))  # the retry without the HSN
    if rng.random() < 0.25:  # as printed, before the clean-up
        qs.append(f"What is the GST rate on {r.bill_name}" + (f" (HSN {hsn})" if hsn else "") + "?")
    for q in dict.fromkeys(qs):
        none = rng.random() < 0.08
        rows.append({"prompt": grounded(q, r.entry_id, none), "completion": NONE if none else answer[r.entry_id],
                     "task": "grounded", "lang": "bill"})
print(f"bill-line grounded rows: {len(rows)} from {len(names)} names ({skipped} without a seed answer), "
      f"{sum(x['completion'] == NONE for x in rows)} 'none matches'")
v5 = pd.read_csv(PROC / "final_train_v5.csv")
final = pd.concat([v5, pd.DataFrame(rows)]).drop_duplicates(["prompt", "completion"]).sample(frac=1, random_state=7)
final = final.reset_index(drop=True)
final.to_csv(PROC / "final_train_v7.csv", index=False)
with (PROC / "final_upload_v7.jsonl").open("w") as f:
    for r in final.itertuples():
        f.write(json.dumps({"prompt": r.prompt, "completion": r.completion}, ensure_ascii=False) + "\n")
print("rows", len(final), "| by task:", final.task.value_counts().to_dict(), "| bill", (final.lang == "bill").sum())
