"""Bill-check benchmark: does GST Saathi catch the wrong GST on supplier bills photographed with a phone?

  MODEL_ID=models/Qwen3.5-2B ADAPTER_ID=models/adapter_v5 .venv/bin/python -I scripts/eval_bills.py v5
  ... eval_bills.py v5_oracle --oracle            # lines typed in by hand (the answer key): the lookup alone
  ... eval_bills.py table --read-from v5 --check table   # same reading, rate by keyword search with no model
  ADAPTER_ID= ... eval_bills.py base               # the base model, no adapter, reads and checks

Runs the app's own code (app.model.Model with VISION=1, app.billcheck) on data/bills (scripts/make_bills.py: 60 bills,
267 lines from held-out test entries, 96 charged a wrong rate, 5 seller GSTINs with a typo). The answer key is each
bill's JSON; the rate in force is taken on the bill's date (crm.rate_on). Writes eval/bills/TAG/{reads,lines}.jsonl
and summary.json.
"""
import argparse
import json
import os
import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

ap = argparse.ArgumentParser()
ap.add_argument("tag")
ap.add_argument("--bills", default=str(ROOT / "data/bills"))
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--oracle", action="store_true", help="use the answer key's lines instead of reading the photo")
ap.add_argument("--read-from", help="reuse the readings of an earlier run (its tag)")
ap.add_argument("--check", choices=["model", "table"], default="model",
                help="model: the adapted model's pipeline per line (default); table: keyword search, no model")
ap.add_argument("--reuse", help="with SEARCH_RANK=v2: copy a line's check from this earlier v1 run when both rankings give "
                "the model the same five entries (same prompt, same answer); every other line is checked")
ap.add_argument("--no-load", action="store_true", help="do not load a model (only with --oracle/--read-from and --check table)")
a = ap.parse_args()

os.environ.setdefault("VISION", "1")
# The published tables use the ranking of their day. SEARCH_RANK=v2 is what the app uses since 19 Dec 2026.
os.environ.setdefault("SEARCH_RANK", "v1")
os.environ.setdefault("LOAD_8BIT", "1")
os.environ.setdefault("MODEL_ID", str(ROOT / "models/Qwen3.5-2B"))
os.environ.setdefault("ADAPTER_ID", str(ROOT / "models/adapter_v5"))
os.environ.setdefault("MAX_NEW_TOKENS", "140")
if os.environ.get("ADAPTER_ID", "") == "":
    os.environ.pop("ADAPTER_ID")

from app import billcheck as bc, crm  # noqa: E402
from app.model import Model  # noqa: E402
from app.rates import RateTable, table  # noqa: E402

T = table()
OUT = ROOT / "eval/bills" / a.tag
OUT.mkdir(parents=True, exist_ok=True)
bills = [json.loads(p.read_text()) for p in sorted(Path(a.bills).glob("bill_*.json"))]
if a.limit:
    bills = bills[: a.limit]

model = Model()
if not a.no_load and (not (a.oracle or a.read_from) or a.check == "model"):
    t0 = time.time()
    model.load()
    if not model.ready:
        sys.exit(f"model failed to load: {model.error}")
    print(f"model loaded in {time.time() - t0:.0f}s (adapter {model.adapter_id})", flush=True)
prior = {}
if a.read_from:
    prior = {r["id"]: r for r in map(json.loads, (ROOT / "eval/bills" / a.read_from / "reads.jsonl").open())}


def gold_bill(b):
    return {"seller": b["seller"], "seller_gstin": b["seller_gstin"], "buyer_gstin": b["buyer_gstin"],
            "invoice_no": b["invoice_no"], "date": b["date"], "tax_type": "IGST" if b["inter_state"] else "CGST+SGST",
            "lines": [{"description": ln["description"], "hsn": ln["hsn"], "qty": ln["qty"], "taxable": ln["taxable"],
                       "tax": ln["tax"], "rate": ln["charged_rate"], "rate_note": None} for ln in b["lines"]],
            "total": b["total"]}


saved = {}
if a.reuse:
    if T.v1:
        sys.exit("--reuse needs SEARCH_RANK=v2")
    T1 = RateTable(ROOT / "data/processed/rate_table.csv", "v1")
    for r in map(json.loads, (ROOT / "eval/bills" / a.reuse / "lines.jsonl").open()):
        saved.setdefault(r["bill"], []).append(r)


def same_entries(line):
    """Both rankings give the same five entries in the same order, for the question with and without the HSN code."""
    qs = {bc.line_question(line["description"], h) for h in (line.get("hsn"), None)}
    return all([h["entry_id"] for h in T.search(q, 5)] == [h["entry_id"] for h in T1.search(q, 5)] for q in qs)


def sim(x, y):
    return SequenceMatcher(None, x.lower(), y.lower()).ratio()


def match(gold, pred):
    """Pairs (gold index, pred index), greedy on description similarity >= 0.5."""
    pairs = sorted(((sim(g["description"], p["description"]), i, j) for i, g in enumerate(gold) for j, p in enumerate(pred)),
                   reverse=True)
    used_g, used_p, out = set(), set(), {}
    for s, i, j in pairs:
        if s < 0.5 or i in used_g or j in used_p:
            continue
        used_g.add(i), used_p.add(j)
        out[i] = j
    return out


def verdict(charged, law):
    return "ok" if abs(charged - law) < 0.01 else ("over" if charged > law else "under")


reads, rows, bill_rows = [], [], []
t_start = time.time()
partial = (OUT / "lines.partial.jsonl").open("w")  # per bill, to follow a long run
for k, b in enumerate(bills):
    if a.oracle:
        bill, raw, secs = gold_bill(b), None, 0.0
    elif a.read_from:
        r = prior[b["id"]]
        # parsed again from the model's text, so a later parser applies to a saved reading
        bill, raw, secs = (bc.bill_from_raw(r["raw"]) if r["raw"] else r["bill"]), r["raw"], r["seconds"]
    else:
        from PIL import Image
        bill, raw, secs = bc.read_bill(model, Image.open(Path(a.bills) / f"{b['id']}.jpg"))
    reads.append({"id": b["id"], "raw": raw, "bill": bill, "seconds": round(secs, 2)})
    warns = bc.bill_warnings(bill)
    m = match(b["lines"], bill["lines"])
    t1 = time.time()
    copy = {i: saved[b["id"]][i] for i, j in m.items()
            if a.reuse and saved[b["id"]][i]["read_desc"] == bill["lines"][j]["description"] and same_entries(bill["lines"][j])}
    checked = {j: bc.check_line(model if a.check == "model" else None, bill["lines"][j], bill["date"] or b["date"])
               for i, j in m.items() if i not in copy}
    check_secs = time.time() - t1
    for i, ln in enumerate(b["lines"]):
        if i in copy:
            rows.append(copy[i])
            continue
        e = T.get(ln["entry_id"])
        law, _ = crm.rate_on(e, b["date"])
        gv = verdict(ln["charged_rate"], law)
        j = m.get(i)
        p = bill["lines"][j] if j is not None else None
        c = checked.get(j) if j is not None else None
        rows.append({"bill": b["id"], "layout": b["layout"], "entry_id": ln["entry_id"], "description": ln["description"],
                     "gold_rate": ln["charged_rate"], "gold_law": law, "gold_verdict": gv, "kind": ln["kind"],
                     "gold_over": round(ln["taxable"] * (ln["charged_rate"] - law) / 100, 2) if gv == "over" else 0.0,
                     "read": p is not None, "read_desc": p and p["description"],
                     "rate_read_ok": p is not None and p["rate"] is not None and abs(p["rate"] - ln["charged_rate"]) < 0.01,
                     "hsn_read_ok": (p["hsn"] == ln["hsn"]) if p is not None and ln["hsn"] else None,
                     "taxable_ok": p is not None and p["taxable"] is not None and abs(p["taxable"] - ln["taxable"]) < 0.015,
                     "law": c and c["law_rate"], "law_ok": c is not None and c["law_rate"] is not None and abs(c["law_rate"] - law) < 0.01,
                     "entry_ok": c is not None and c["entry"] is not None and c["entry"]["entry_id"] == ln["entry_id"],
                     "status": c and c["status"], "verdict": c["verdict"] if c else "missed", "difference": c and c["difference"],
                     "answer": c and c["answer"], "query": c and c["search_query"]})
    gst_typo = b["gstin_typo"]
    flagged_gstin = any(w["kind"] == "gstin" for w in warns)
    bill_rows.append({"id": b["id"], "layout": b["layout"], "lines": len(b["lines"]), "read_lines": len(bill["lines"]),
                      "extra_lines": len(bill["lines"]) - len(m), "gstin_exact": bill["seller_gstin"] == b["seller_gstin"],
                      "buyer_gstin_exact": bill["buyer_gstin"] == b["buyer_gstin"], "date_exact": bill["date"] == b["date"],
                      "invoice_exact": (bill["invoice_no"] or "").replace(" ", "") == b["invoice_no"],
                      "tax_type_ok": bill["tax_type"] == ("IGST" if b["inter_state"] else "CGST+SGST"),
                      "gstin_typo": gst_typo, "gstin_flagged": flagged_gstin,
                      "other_warnings": [w["text"] for w in warns if w["kind"] != "gstin"],
                      "read_seconds": round(secs, 2), "check_seconds": round(check_secs, 2)})
    done = rows[-len(b["lines"]):]
    for r in done:
        partial.write(json.dumps(r, ensure_ascii=False) + "\n")
    partial.flush()
    print(f"{k + 1}/{len(bills)} {b['id']} {b['layout']}: read {len(bill['lines'])}/{len(b['lines'])} lines in {secs:.0f}s, "
          f"verdicts {sum(r['verdict'] == r['gold_verdict'] for r in done)}/{len(done)} right, check {check_secs:.0f}s",
          flush=True)

partial.close()
(OUT / "lines.partial.jsonl").unlink()
with (OUT / "reads.jsonl").open("w") as f:
    for r in reads:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with (OUT / "lines.jsonl").open("w") as f:
    for r in rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with (OUT / "bills.jsonl").open("w") as f:
    for r in bill_rows:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


def pct(n, d):
    return round(100 * n / d, 1) if d else None


wrong = [r for r in rows if r["gold_verdict"] != "ok"]
clean = [r for r in rows if r["gold_verdict"] == "ok"]
read = [r for r in rows if r["read"]]
hsn_rows = [r for r in read if r["hsn_read_ok"] is not None]
bad_bills = {r["bill"] for r in wrong}
caught_bills = {r["bill"] for r in wrong if r["verdict"] == r["gold_verdict"]}
alarm_bills = {r["bill"] for r in clean if r["verdict"] in ("over", "under")}
clean_bills = {b["id"] for b in bills} - bad_bills
typo = [b for b in bill_rows if b["gstin_typo"]]
good_gstin = [b for b in bill_rows if not b["gstin_typo"]]
gold_over = sum(r["gold_over"] for r in wrong)
found_over = sum(r["difference"] or 0 for r in wrong if r["verdict"] == "over" and r["gold_verdict"] == "over")
summary = {
    "tag": a.tag, "adapter": model.adapter_id if model.ready else None, "oracle": a.oracle, "read_from": a.read_from,
    "search_rank": "v1" if T.v1 else "v2", "reused_from": a.reuse,
    "check": a.check, "bills": len(bills), "lines": len(rows), "wrong_lines": len(wrong),
    "read": {"lines_found": pct(len(read), len(rows)), "extra_lines": sum(b["extra_lines"] for b in bill_rows),
             "rate_read": pct(sum(r["rate_read_ok"] for r in read), len(read)),
             "hsn_read": pct(sum(r["hsn_read_ok"] for r in hsn_rows), len(hsn_rows)),
             "taxable_read": pct(sum(r["taxable_ok"] for r in read), len(read)),
             "seller_gstin_exact": pct(sum(b["gstin_exact"] for b in bill_rows), len(bill_rows)),
             "date_exact": pct(sum(b["date_exact"] for b in bill_rows), len(bill_rows)),
             "invoice_no_exact": pct(sum(b["invoice_exact"] for b in bill_rows), len(bill_rows)),
             "tax_type": pct(sum(b["tax_type_ok"] for b in bill_rows), len(bill_rows)),
             "seconds_per_bill": round(sum(b["read_seconds"] for b in bill_rows) / len(bill_rows), 1)},
    "lookup": {"law_rate_right": pct(sum(r["law_ok"] for r in read), len(read)),
               "official_entry_right": pct(sum(r["entry_ok"] for r in read), len(read))},
    "verdicts": {"line_verdict_right": pct(sum(r["verdict"] == r["gold_verdict"] for r in rows), len(rows)),
                 "wrong_rates_caught": pct(sum(r["verdict"] == r["gold_verdict"] for r in wrong), len(wrong)),
                 "false_alarms": pct(sum(r["verdict"] in ("over", "under") for r in clean), len(clean)),
                 "unknown": pct(sum(r["verdict"] == "unknown" for r in rows), len(rows)),
                 "bills_with_a_wrong_rate_caught": pct(len(caught_bills), len(bad_bills)),
                 "clean_bills_passed": pct(len(clean_bills - alarm_bills), len(clean_bills)),
                 "overcharge_gold": round(gold_over, 2), "overcharge_found": round(found_over, 2),
                 "seconds_per_line": round(sum(b["check_seconds"] for b in bill_rows) / max(1, len(read)), 2)},
    "gstin": {"typos_caught": f"{sum(b['gstin_flagged'] for b in typo)}/{len(typo)}",
              "false_flags": f"{sum(b['gstin_flagged'] for b in good_gstin)}/{len(good_gstin)}"},
    "other_warnings": sum(len(b["other_warnings"]) for b in bill_rows),
    "by_layout": {lay: {"lines_found": pct(sum(r["read"] for r in rows if r["layout"] == lay), sum(r["layout"] == lay for r in rows)),
                        "line_verdict_right": pct(sum(r["verdict"] == r["gold_verdict"] for r in rows if r["layout"] == lay),
                                                  sum(r["layout"] == lay for r in rows))}
                  for lay in sorted({b["layout"] for b in bills})},
    "minutes": round((time.time() - t_start) / 60, 1),
}
(OUT / "summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
