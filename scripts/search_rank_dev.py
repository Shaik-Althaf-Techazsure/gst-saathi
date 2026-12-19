"""How the search ranking (app/rates.py) was chosen: training and dev item names only, no test question is read.

  .venv/bin/python -I scripts/search_rank_dev.py
v1 = exact words (every result before 19 Dec 2026). v2 = singular/plural match, plus HEAD_BONUS for an entry that names
the thing asked about ("Bicycles and other cycles") over one that only mentions it ("Bicycles pumps"). The bonus was
picked on the training names; the dev names confirm it. Writes eval/search_rank_dev.json.
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import rates  # noqa: E402

P = ROOT / "data/processed"
TABLE = P / "rate_table.csv"
train, dev = pd.read_csv(P / "bill_item_names_train.csv"), pd.read_csv(P / "bill_item_names_dev.csv")
messy = pd.read_csv(P / "train_messy_src.csv").sample(600, random_state=0)
SETS = {"train: official short name": train[["short_name", "entry_id"]], "train: supplier name": train[["bill_name", "entry_id"]],
        "train: WhatsApp-style question": messy[["prompt", "entry_id"]],
        "dev: official short name": dev[["short_name", "entry_id"]], "dev: supplier name": dev[["bill_name", "entry_id"]]}
v1, v2 = rates.RateTable(TABLE, "v1"), rates.RateTable(TABLE, "v2")
out = []
for name, bonus in [("v1", None)] + [("v2", b) for b in (0, 0.5, 1, 1.5, 2, 3)]:
    T = v1 if name == "v1" else v2
    if bonus is not None:
        rates.HEAD_BONUS = bonus
    for label, d in SETS.items():
        hits = [[h["entry_id"] for h in T.search(str(q), 5)] for q in d.iloc[:, 0]]
        out.append({"ranking": name, "bonus": bonus, "set": label, "n": len(d),
                    "first": round(100 * sum(h[:1] == [e] for h, e in zip(hits, d.entry_id)) / len(d), 1),
                    "in_five": round(100 * sum(e in h for h, e in zip(hits, d.entry_id)) / len(d), 1)})
(ROOT / "eval/search_rank_dev.json").write_text(json.dumps(out, indent=1) + "\n")
t = pd.DataFrame(out).assign(bonus=lambda d: d.bonus.astype(str).replace("nan", "-"))
for m in ("first", "in_five"):
    print(f"\nright entry {m} (%)\n" + t.pivot_table(index=["ranking", "bonus"], columns="set", values=m, sort=False).to_string())
