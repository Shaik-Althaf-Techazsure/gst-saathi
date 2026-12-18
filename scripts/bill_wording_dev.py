"""Bill-line question wording, chosen on lines made from entries OUTSIDE the held-out test set.

  N=150 LOAD_8BIT=1 MODEL_ID=models/Qwen3.5-2B ADAPTER_ID=models/adapter_v5_text .venv/bin/python -I scripts/bill_wording_dev.py
Writes eval/bills/wording_dev.json; the log is data/dev_wording.log.
"""
import os, sys, json, random, re, time
sys.path.insert(0, os.getcwd()); sys.path.insert(0, "scripts")
import pandas as pd
from app.model import Model, verify
from app.rates import table
import make_bills as mb
T = table()
t = pd.read_csv("data/processed/rate_table.csv", dtype=str).set_index("entry_id")
test_ids = set(pd.read_csv("data/processed/test.csv").entry_id)
train_ids = sorted(set(t.index) - test_ids)  # every entry outside the held-out test set
rows = []
for i in train_ids:
    if i not in t.index:
        continue
    e = t.loc[i]
    name = mb.short_name(e.description)
    m = re.search(r"\d{4}(?:\s?\d{2}){0,2}", str(e.hsn))
    if not m or len(name) < 4 or name.lower().startswith(("other", "all goods", "goods", "any ", "the following")) or str(e.gst_rate) in ("0.25", "1.5", "3.0"):
        continue
    rows.append((i, name, m.group(0).replace(" ", "")[:8], float(e.gst_rate)))
random.Random(7).shuffle(rows)
rows = rows[:int(os.getenv("N", "150"))]
W = {"A": lambda d, h: f"What is the GST rate on {d} (HSN {h})?",
     "B": lambda d, h: f"What is the GST rate on {d}? HSN {h}.",
     "C": lambda d, h: f"What is the GST rate on {d}?",
     "D": lambda d, h: f"GST rate for {d}, HSN code {h}?"}
m = Model(); m.load(); assert m.ready, m.error
res = {k: [] for k in W}
for n, (eid, d, h, rate) in enumerate(rows):
    for k, f in W.items():
        q = f(d, h)
        a, s, qu = m.generate(q, short=True)
        v = verify(T, q, a, qu)
        ent = v.get("verified_entry")
        res[k].append({"eid": eid, "abst": a.startswith("None of the official"), "rate_ok": ent is not None and float(ent["gst_rate"]) == rate,
                       "entry_ok": ent is not None and ent["entry_id"] == eid})
    if n % 25 == 24:
        print(n + 1, {k: (sum(x["abst"] for x in v), sum(x["rate_ok"] for x in v)) for k, v in res.items()}, flush=True)
json.dump(res, open("eval/bills/wording_dev.json", "w"))
for k, v in res.items():
    print(k, W[k]("X", "1234"), f"abstain {sum(x['abst'] for x in v)}/{len(v)}  rate right {sum(x['rate_ok'] for x in v)}  entry right {sum(x['entry_ok'] for x in v)}")
# retry: A, then C when A abstains
retry = [b if a["abst"] else a for a, b in zip(res["A"], res["C"])]
print("A then C on abstain:", f"rate right {sum(x['rate_ok'] for x in retry)}, abstain {sum(x['abst'] for x in retry)}")
