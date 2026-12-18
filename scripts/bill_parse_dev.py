"""The reading parser, old (columns by count) against new (columns by content), on the 21 bills made from entries
OUTSIDE the test set (data/bills_dev): one reading per bill with READ_PROMPT, both parsers on the same text.

  .venv/bin/python -I scripts/bill_parse_dev.py [OLD_BILLCHECK_PY]
Writes eval/bills/parse_dev.json (and the readings, eval/bills/parse_dev_reads.jsonl).
"""
import importlib.util
import json
import os
import sys
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("VISION", "1"); os.environ.setdefault("LOAD_8BIT", "1")
os.environ.setdefault("MODEL_ID", str(ROOT / "models/Qwen3.5-2B")); os.environ.setdefault("ADAPTER_ID", str(ROOT / "models/adapter_v5"))
from app import billcheck as bc  # noqa: E402

OUTR = ROOT / "eval/bills/parse_dev_reads.jsonl"
bills = [json.loads(p.read_text()) for p in sorted((ROOT / "data/bills_dev").glob("bill_*.json"))]
if not OUTR.exists():
    from PIL import Image
    from app.model import Model
    m = Model(); m.load(); assert m.ready, m.error
    with OUTR.open("w") as f:
        for b in bills:
            bill, raw, secs = bc.read_bill(m, Image.open(ROOT / "data/bills_dev" / f"{b['id']}.jpg"))
            f.write(json.dumps({"id": b["id"], "raw": raw}, ensure_ascii=False) + "\n")
            print(b["id"], f"{secs:.0f}s", flush=True)
raws = {r["id"]: r["raw"] for r in map(json.loads, OUTR.open())}
spec = importlib.util.spec_from_file_location("app.billcheck_old", sys.argv[1] if len(sys.argv) > 1 else ROOT / "app/billcheck.py",
                                              submodule_search_locations=None)
old = importlib.util.module_from_spec(spec); old.__package__ = "app"; spec.loader.exec_module(old)


def score(mod):
    s = {"lines": 0, "found": 0, "rate": 0, "taxable": 0, "hsn": 0}
    for b in bills:
        read = mod.normalise(mod.parse_reply(raws[b["id"]].split("\nGST TYPE:")[0]))["lines"]
        for g in b["lines"]:
            s["lines"] += 1
            r = max(read, key=lambda x: SequenceMatcher(None, x["description"].lower(), g["description"].lower()).ratio(), default=None)
            if not r:
                continue
            s["found"] += 1
            s["rate"] += r["rate"] is not None and abs(r["rate"] - g["charged_rate"]) < 0.01
            s["taxable"] += r["taxable"] is not None and abs(r["taxable"] - g["taxable"]) <= 0.5
            s["hsn"] += (r.get("hsn") or "").replace(" ", "") == (g.get("hsn") or "").replace(" ", "")
    return s


res = {"columns by count (old)": score(old), "columns by content (new)": score(bc)}
for k, v in res.items():
    print(k, v)
(ROOT / "eval/bills/parse_dev.json").write_text(json.dumps({"bills": len(bills), "results": res}, indent=1))
