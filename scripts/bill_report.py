"""Markdown tables of the bill-check results, straight from eval/bills/*/summary.json (for the README and eval/README).

  .venv/bin/python -I scripts/bill_report.py
"""
import json
from pathlib import Path

EV = Path(__file__).resolve().parents[1] / "eval/bills"
SETS = [("Official item names", ""), ("Supplier-printed names (Adaptive Data)", "_printed")]
import os
REL = os.getenv("REL", "v5")  # the released adapter: bold; the other one is listed as tried or as the earlier release
_OTHER = "v7" if REL == "v5" else "v5"
SYSTEMS = [(f"**GST Saathi {REL}**", REL), (f"GST Saathi {_OTHER} ({'tried' if REL == 'v5' else 'previous release'})", _OTHER),
           ("Base Qwen3.5-2B, same pipeline", "base"), ("Keyword search, no model", "table")]


def load(tag):
    f = EV / tag / "summary.json"
    return json.loads(f.read_text()) if f.exists() else None


def flags(tag):
    """(right when a verdict is given, flags that are real, flags) from lines.jsonl."""
    f = EV / tag / "lines.jsonl"
    if not f.exists():
        return None, 0, 0
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    given = [x for x in rows if x["verdict"] not in ("unknown", "missed")]
    fl = [x for x in rows if x["verdict"] in ("over", "under")]
    right = 100 * sum(x["verdict"] == x["gold_verdict"] for x in given) / len(given) if given else None
    return right, sum(x["gold_verdict"] != "ok" for x in fl), len(fl)


def p(x):
    return "–" if x is None else f"{x:.1f}%"


def inr(x):
    s = f"{x:,.0f}".replace(",", "")
    head, tail = s[:-3], s[-3:]
    return "₹" + (",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]) + "," if head else "") + tail


print("| Bills | System | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |")
print("|---|---|---|---|---|---|---|---|")
for set_label, sfx in SETS:
    for i, (label, tag) in enumerate(SYSTEMS):
        s = load(tag + sfx)
        if not s:
            continue
        v = s["verdicts"]
        rg, real, nf = flags(tag + sfx)
        print(f"| {set_label if i == 0 else ''} | {label} | {p(s['lookup']['law_rate_right'])} | {p(v['line_verdict_right'])} | "
              f"{p(rg)} | {p(v['wrong_rates_caught'])} | {real} of {nf} | {p(v['unknown'])} |")

print("\nReading (GST Saathi's model, adapter off while reading):\n")
print("| Bills | Lines read | GST % read right | HSN read right | Taxable value right | Seller GSTIN exact | Date exact | IGST or CGST+SGST | Seconds a bill |")
print("|---|---|---|---|---|---|---|---|---|")
for set_label, sfx in SETS:
    s = load(REL + sfx)
    if s:
        r = s["read"]
        print(f"| {set_label} | {p(r['lines_found'])} | {p(r['rate_read'])} | {p(r['hsn_read'])} | {p(r['taxable_read'])} | "
              f"{p(r['seller_gstin_exact'])} | {p(r['date_exact'])} | {p(r['tax_type'])} | {r['seconds_per_bill']:.0f} |")

print("\nLines typed in instead of read (no reading errors):\n")
print("| System | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |")
print("|---|---|---|---|---|---|---|")
for label, tag in SYSTEMS:
    s = load(tag + "_oracle")
    if s:
        v = s["verdicts"]
        rg, real, nf = flags(tag + "_oracle")
        print(f"| {label} | {p(s['lookup']['law_rate_right'])} | {p(v['line_verdict_right'])} | {p(rg)} | {p(v['wrong_rates_caught'])} | "
              f"{real} of {nf} | {p(v['unknown'])} |")

def excess(tag):
    """(excess GST found on lines really overcharged, capped at the real excess; real excess; excess claimed on lines
    wrongly called overcharged). summary.json's overcharge_found adds the last to the first."""
    f = EV / tag / "lines.jsonl"
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []
    over = lambda r: max(r["difference"] or 0, 0)  # noqa: E731
    return (sum(min(over(r), r["gold_over"]) for r in rows if r["verdict"] == "over" and r["gold_verdict"] == "over"),
            sum(r["gold_over"] for r in rows if r["gold_verdict"] == "over"),
            sum(over(r) for r in rows if r["verdict"] == "over" and r["gold_verdict"] != "over"))


for set_label, sfx in SETS:
    s = load(REL + sfx)
    if s:
        v, g = s["verdicts"], s["gstin"]
        xt, xg, xf = excess(REL + sfx)
        print(f"\n{set_label}: {s['bills']} bills, {s['lines']} lines, {s['wrong_lines']} charged a wrong rate; "
              f"bills with a wrong rate caught {p(v['bills_with_a_wrong_rate_caught'])}, clean bills passed {p(v['clean_bills_passed'])}; "
              f"excess GST found on overcharged lines {inr(xt)} of {inr(xg)} (claimed on lines wrongly flagged: {inr(xf)}); GSTIN typos caught {g['typos_caught']}, "
              f"false flags {g['false_flags']}; {v['seconds_per_line']:.1f} s a line; by layout "
              + ", ".join(f"{k} {p(x['line_verdict_right'])}" for k, x in s["by_layout"].items()))


def shown(tag, bills_dir):
    """Lines GST Saathi was not sure of, and on how many the right entry is among the three closest the app shows
    (the same search the app runs on the same reading, question and answer)."""
    import sys
    sys.path.insert(0, str(EV.parents[1]))
    from app import billcheck as bc
    from app.model import verify
    from app.rates import table
    f = EV / tag / "lines.jsonl"
    if not f.exists():
        return None
    rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    reads = {}
    rf = EV / tag / "reads.jsonl"
    if rf.exists():
        for x in rf.read_text().splitlines():
            r = json.loads(x)
            reads[r["id"]] = bc.normalise(bc.parse_reply(r["raw"]))["lines"]
    unsure = hit = 0
    for r in rows:
        if r["verdict"] != "unknown":
            continue
        gold = next(x for x in json.loads((bills_dir / f"{r['bill']}.json").read_text())["lines"] if x["entry_id"] == r["entry_id"])
        read = next((x for x in reads.get(r["bill"], []) if x["description"] == r["read_desc"]), None)
        hsn = (read or gold).get("hsn")
        q = bc.line_question(r["read_desc"] or gold["description"], hsn)
        ids = [e["entry_id"] for e in (verify(table(), q, r["answer"], r["query"]).get("matches") or [])[:3]]
        unsure += 1
        hit += r["entry_id"] in ids
    return unsure, hit


print()
for set_label, sfx, d in (("Official item names", "", "data/bills"), ("Supplier-printed names", "_printed", "data/bills_printed")):
    for kind, t in (("read", REL + sfx), ("typed in", REL + "_oracle" + sfx)):
        x = shown(t, EV.parents[1] / d)
        if x:
            print(f"{set_label}, {kind}: GST Saathi not sure on {x[0]} lines; the right entry is among the three it shows on {x[1]}")

for set_label, sfx in SETS:
    f = EV / (REL + sfx) / "lines.jsonl"
    if f.exists():
        rows = [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
        pk = [x for x in rows if x.get("status") == "chosen"]
        print(f"{set_label}, read: {len(pk)} lines matched by GST Saathi's pick among the three closest entries; "
              f"rate in force right on {sum(bool(x['law_ok']) for x in pk)}, line verdict right on {sum(x['verdict'] == x['gold_verdict'] for x in pk)}")
