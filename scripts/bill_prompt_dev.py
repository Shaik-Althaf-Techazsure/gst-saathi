"""Compare bill-reading prompts on DEV bills (entries outside the test set; data/bills_dev, make_bills.py --dev).

  VISION=1 LOAD_8BIT=1 MODEL_ID=models/Qwen3.5-2B ADAPTER_ID=models/adapter_v5 .venv/bin/python -I scripts/bill_prompt_dev.py
Writes eval/bills/prompt_dev.json.
"""
import difflib, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

from app import billcheck as bc  # noqa: E402
from app.model import Model  # noqa: E402

PROMPTS = {"line format": bc.READ_PROMPT_LINE, "with quantity and unit price": bc.READ_PROMPT}
bills = [json.loads(p.read_text()) for p in sorted((ROOT / "data/bills_dev").glob("bill_*.json"))]
m = Model(); m.load(); assert m.ready and m.can_read, m.error
res = {k: {"lines": 0, "found": 0, "rate": 0, "taxable": 0, "hsn": 0, "tax_type": 0, "seconds": 0.0} for k in PROMPTS}
for b in bills:
    img = Image.open(ROOT / "data/bills_dev" / f"{b['id']}.jpg")
    for k, prompt in PROMPTS.items():
        bill, raw, secs = bc.read_bill(m, img, prompt)
        r = res[k]; r["seconds"] += secs; r["lines"] += len(b["lines"])
        r["tax_type"] += bill["tax_type"] == ("IGST" if b["inter_state"] else "CGST+SGST")
        left = list(bill["lines"])
        for g in b["lines"]:
            best = max(left, key=lambda x: difflib.SequenceMatcher(None, x["description"].lower(), g["description"].lower()).ratio(), default=None)
            if best is None or difflib.SequenceMatcher(None, best["description"].lower(), g["description"].lower()).ratio() < 0.5:
                continue
            left.remove(best); r["found"] += 1
            r["rate"] += best["rate"] is not None and abs(best["rate"] - g["charged_rate"]) < 0.01
            r["taxable"] += best["taxable"] is not None and abs(best["taxable"] - g["taxable"]) < 0.015
            r["hsn"] += best["hsn"] == g["hsn"]
    print(b["id"], b["layout"], {k: (v["found"], v["taxable"]) for k, v in res.items()}, flush=True)
for k, r in res.items():
    print(f"{k}: lines found {r['found']}/{r['lines']}, GST % right {r['rate']}, taxable right {r['taxable']}, HSN right {r['hsn']}, "
          f"IGST/CGST+SGST right {r['tax_type']}/{len(bills)}, {r['seconds'] / len(bills):.0f} s a bill")
(ROOT / "eval/bills").mkdir(parents=True, exist_ok=True)
(ROOT / "eval/bills/prompt_dev.json").write_text(json.dumps({"bills": len(bills), "results": res}, indent=1))
