"""Item names printed in CAPITALS with pack sizes ("NAVIGATIONAL COMPASS 1 NOS"), on lines made from entries OUTSIDE
the held-out test set: as printed, in normal case, and in normal case without the pack size.

  N=60 LOAD_8BIT=1 MODEL_ID=models/Qwen3.5-2B ADAPTER_ID=models/adapter_v5_text .venv/bin/python -I scripts/bill_case_dev.py
Writes eval/bills/case_dev.json.
"""
import json, os, random, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402

import make_bills as mb  # noqa: E402
from app import billcheck as bc  # noqa: E402
from app.model import Model, verify  # noqa: E402
from app.rates import table  # noqa: E402

T = table()
rng = random.Random(11)
items = mb.pool(dev=True)
rng.shuffle(items)
items = items[:int(os.getenv("N", "60"))]
PACK = [" 5 KG", " 1 NOS", " 10 PCS", " PKT", " 500G", " 1 LTR", " 25KG BAG", " 12 NOS"]
m = Model(); m.load(); assert m.ready, m.error
res = {k: {"declined": 0, "rate_right": 0} for k in ("as printed", "normal case", "normal case, no pack size")}
for n, it in enumerate(items):
    printed = it["name"].upper() + rng.choice(PACK)
    for k, desc in (("as printed", printed), ("normal case", bc.plain_case(printed)),
                    ("normal case, no pack size", bc.plain_case(bc.drop_pack(printed)))):
        q = f"What is the GST rate on {desc} (HSN {it['hsn']})?"
        a, s, qu = m.generate(q, short=True)
        v = verify(T, q, a, qu)
        e = v.get("verified_entry")
        res[k]["declined"] += a.startswith("None of the official")
        res[k]["rate_right"] += e is not None and float(e["gst_rate"]) == it["rate"]
    if n % 10 == 9:
        print(n + 1, res, flush=True)
for k, r in res.items():
    print(f"{k}: declined {r['declined']}/{len(items)}, rate right {r['rate_right']}/{len(items)}")
(ROOT / "eval/bills/case_dev.json").write_text(json.dumps({"lines": len(items), "results": res}, indent=1))
