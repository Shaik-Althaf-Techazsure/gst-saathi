"""Choices for the bill check on item names as suppliers print them, made on entries OUTSIDE the test set.

150 non-test entries, item lines written by Adaptive Data (scripts/bill_names.py launch|fetch --dev ->
data/processed/bill_item_names_dev.csv). Every line goes through the app's own check (billcheck.check_line, date
10 Dec 2026, the HSN as make_bills prints it) and is scored on the rate in force:
  as printed        the name exactly as written (no clean-up)
  cleaned           the app's question (pack size, repeated HSN and sizes dropped; capitals to normal case)
  + choose          cleaned, and when no entry matched, the model picks one of the three closest entries (or none),
                    with the adapter on, and with it off (the base model)

  LOAD_8BIT=1 MODEL_ID=models/Qwen3.5-2B ADAPTER_ID=models/adapter_v5_text .venv/bin/python -I scripts/bill_names_dev.py
Writes eval/bills/names_dev.json.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "scripts"))
import pandas as pd  # noqa: E402

import make_bills as mb  # noqa: E402
from app import billcheck as bc  # noqa: E402
from app import crm  # noqa: E402
from app.model import Model  # noqa: E402
from app.rates import table  # noqa: E402

WHEN = "2026-12-10"
T = table()
rows = pd.read_csv(ROOT / "data/processed/bill_item_names_dev.csv")
hsn_of = {it["entry_id"]: it["hsn"] for it in mb.pool(dev=True)}
by_id = {e["entry_id"]: e for e in (T.record(i, 0) for i in range(T.n))}
m = Model(); m.load(); assert m.ready, m.error


def law(e):
    return crm.rate_on(e, WHEN)[0] if e else None


def run(desc, hsn, clean=True):
    if not clean:
        keep = bc.plain_case, bc.drop_pack
        bc.plain_case = bc.drop_pack = lambda d: d
    try:
        return bc.check_line(m, {"description": desc, "hsn": hsn, "rate": 18, "taxable": 1000}, WHEN)
    finally:
        if not clean:
            bc.plain_case, bc.drop_pack = keep


res = {k: {"rate_right": 0, "not_sure": 0, "wrong": 0} for k in ("as printed", "cleaned", "+ choose, adapter on", "+ choose, adapter off")}
detail = []
for n, r in enumerate(rows.itertuples()):
    gold = law(by_id[r.entry_id])
    hsn = hsn_of.get(r.entry_id)
    out = {}
    c = run(r.bill_name, hsn)
    out["cleaned"] = c
    q_changed = bc.line_question(r.bill_name, hsn) != f"What is the GST rate on {r.bill_name}" + (f" (HSN {hsn})" if hsn else "") + "?"
    out["as printed"] = run(r.bill_name, hsn, clean=False) if q_changed else c
    rec = {"entry_id": r.entry_id, "bill_name": r.bill_name, "gold": gold}
    for k in ("as printed", "cleaned"):
        x = out[k]
        unsure = x["verdict"] == "unknown"
        right = not unsure and x["law_rate"] == gold
        res[k]["not_sure"] += unsure; res[k]["rate_right"] += right; res[k]["wrong"] += not unsure and not right
        rec[k] = None if unsure else x["law_rate"]
    for k, ad in (("+ choose, adapter on", True), ("+ choose, adapter off", False)):
        if c["verdict"] != "unknown":
            v = rec["cleaned"]
        else:
            cands = [by_id[x["entry_id"]] for x in c.get("candidates") or []]
            e = bc.choose_entry(m, bc.plain_case(bc.drop_pack(r.bill_name)), hsn, cands, adapter=ad)
            v = law(e) if e else None
        res[k]["not_sure"] += v is None; res[k]["rate_right"] += v is not None and v == gold; res[k]["wrong"] += v is not None and v != gold
        rec[k] = v
    detail.append(rec)
    if n % 25 == 24:
        print(n + 1, json.dumps(res), flush=True)
for k, x in res.items():
    print(f"{k}: rate right {x['rate_right']}/{len(rows)}, not sure {x['not_sure']}, wrong {x['wrong']}")
(ROOT / "eval/bills/names_dev.json").write_text(json.dumps({"lines": len(rows), "date": WHEN, "results": res, "lines_detail": detail}, indent=1))
