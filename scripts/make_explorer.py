"""Build the static results explorer (a free Hugging Face static Space): every benchmark question with each
system's answer, and the official rate table, searchable in the browser.

  .venv/bin/python -I scripts/make_explorer.py
Writes space_static/data/bench.json and space_static/data/entries.json (index.html is hand-written).
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rates import table  # noqa: E402

EV = ROOT / "eval/v3"
OUT = ROOT / "space_static/data"
OUT.mkdir(parents=True, exist_ok=True)
REL = __import__("os").getenv("REL_TAG", "v5")  # released adapter's eval tag

SYSTEMS = [  # key, label, eval tags: main benchmark (en + native), WhatsApp-style, WhatsApp-style in Indian scripts
    ("saathi", f"GST Saathi {'v3' if REL == 'v3f' else REL} (adapted with Adaption)",
     [f"{REL}_8bit", f"{REL}_messy_8bit", f"{REL}_messynat_8bit"]),
] + ([("prev", "GST Saathi v5 (previous release)", ["v5_8bit", "v5_messy_8bit", "v5_messynat_8bit"])] if REL == "v7" else []) + [
    ("base", "Base Qwen3.5-2B, same pipeline", ["base_v3pipe_f_8bit", "base_messy_8bit", "base_messynat_8bit"]),
    ("gemma", "Gemma 4 31B, answering alone",
     ["frontier_gemma-4-31b-it", "frontier_gemma-4-31b-it_messy", "frontier_gemma-4-31b-it_messynat"]),
    ("qwen", "Qwen 3.5 397B, answering alone",
     ["frontier_qwen3.5-397b", "frontier_qwen3.5-397b_messy", "frontier_qwen3.5-397b_messynat"]),
]
def SET_OF_TAG(i, lang):
    return "messy" if i == 1 else "messynat" if i == 2 else "en" if lang == "en" else "native"
NAMES = {"as": "Assamese", "bn": "Bengali", "gu": "Gujarati", "hi": "Hindi", "kn": "Kannada", "ml": "Malayalam",
         "mr": "Marathi", "or": "Odia", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu", "ur": "Urdu",
         "en": "English/Hinglish", "messy": "WhatsApp-style"}
T = table()


def load(tag):
    p = EV / f"{tag}.jsonl"
    return pd.read_json(p, lines=True) if p.exists() else None


qs = []
for i, tag in enumerate(SYSTEMS[0][2]):  # the questions come from the released model's runs
    d0 = load(tag)
    for r in ([] if d0 is None else d0.itertuples()):
        e = T.get(r.entry_id) or {}
        qs.append({"q": r.q, "lang": r.lang, "set": SET_OF_TAG(i, r.lang), "gold": float(r.gold_rate),
                   "entry": {k: e.get(k) for k in ("entry_id", "hsn", "description", "rate_label", "schedule_label",
                                                   "sno", "source")},
                   "a": {}})
index = {(x["q"], x["lang"], x["set"]): x for x in qs}
for key, _, tags in SYSTEMS:
    for i, tag in enumerate(tags):
        d = load(tag)
        if d is None:
            continue
        for r in d.itertuples():
            x = index.get((r.q, r.lang, SET_OF_TAG(i, r.lang)))
            if x is not None and key not in x["a"]:
                x["a"][key] = {"rate": None if pd.isna(r.rate) else float(r.rate), "ok": bool(r.rate_ok),
                               "text": str(r.answer)[:420], "rewrite": getattr(r, "rewrite", None) if isinstance(getattr(r, "rewrite", None), str) else None}

sets = [("en", "English / Hinglish", ""), ("native", "12 Indian scripts", "translated by Adaption"),
        ("messy", "WhatsApp-style", "written by Adaptive Data"),
        ("messynat", "WhatsApp-style, Indian scripts", "written by Adaptive Data")]
summary = []
for sk, sl, note in sets:
    sub = [x for x in qs if x["set"] == sk]
    if not sub:
        continue
    row = {"set": sk, "label": sl, "note": note, "n": len(sub), "systems": {}}
    for key, label, _ in SYSTEMS:
        got = [x["a"][key]["ok"] for x in sub if key in x["a"]]
        if len(got) == len(sub):
            row["systems"][key] = {"correct": sum(got), "n": len(got), "pct": round(100 * sum(got) / len(got), 1)}
    summary.append(row)
bench = {"systems": [{"key": k, "label": l} for k, l, _ in SYSTEMS], "sets": summary, "names": NAMES, "questions": qs}
(OUT / "bench.json").write_text(json.dumps(bench, ensure_ascii=False, separators=(",", ":")))
entries = [{k: T.record(i).get(k) for k in ("entry_id", "hsn", "description", "gst_rate", "rate_label", "schedule_label",
                                             "sno", "source", "effective_label", "change_note")} for i in range(T.n)]
(OUT / "entries.json").write_text(json.dumps(entries, ensure_ascii=False, separators=(",", ":")))
print(json.dumps(summary, indent=1))
print({p.name: p.stat().st_size for p in OUT.iterdir()})

# ---- bill check: every benchmark bill with its photo, what GST Saathi read, and each system's verdict per line ----
import shutil  # noqa: E402

BILL_SETS = [("bills", "Official item names", ""), ("bills_printed", "Item names as suppliers print them", "_printed")]
BILL_SYSTEMS = [("saathi", f"GST Saathi {REL if REL != 'v3f' else 'v3'}", REL if REL in ("v5", "v7") else "v5")] + (
    [("prev", "GST Saathi v5 (previous release)", "v5")] if REL == "v7" else []) + [("base", "Base Qwen3.5-2B, same pipeline", "base"),
                ("table", "Keyword search, no model", "table")]


def jl(p):
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else None


bill_out, bill_sum = [], []
for skey, slabel, sfx in BILL_SETS:
    runs = {k: jl(ROOT / f"eval/bills/{tag}{sfx}/lines.jsonl") for k, _, tag in BILL_SYSTEMS}
    reads = jl(ROOT / f"eval/bills/v5{sfx}/reads.jsonl")
    if not runs["saathi"] or not reads:
        continue
    img_dir = OUT / "bills" / skey
    img_dir.mkdir(parents=True, exist_ok=True)
    read_by = {r["id"]: r for r in reads}
    flags = {x["id"]: x for x in jl(ROOT / f"eval/bills/v5{sfx}/bills.jsonl") or []}
    per_sys = {}
    for k, label, tag in BILL_SYSTEMS:
        if runs[k]:
            s = json.loads((ROOT / f"eval/bills/{tag}{sfx}/summary.json").read_text())
            given = [x for x in runs[k] if x["verdict"] not in ("unknown", "missed")]
            fl = [x for x in runs[k] if x["verdict"] in ("over", "under")]
            per_sys[k] = {"verdict": s["verdicts"]["line_verdict_right"], "caught": s["verdicts"]["wrong_rates_caught"],
                          "false_alarms": s["verdicts"]["false_alarms"], "law": s["lookup"]["law_rate_right"],
                          "unknown": s["verdicts"]["unknown"],
                          "right_given": round(100 * sum(x["verdict"] == x["gold_verdict"] for x in given) / len(given), 1) if given else None,
                          "flags_real": sum(x["gold_verdict"] != "ok" for x in fl), "flags": len(fl)}
    bill_sum.append({"set": skey, "label": slabel, "systems": per_sys,
                     "read": json.loads((ROOT / f"eval/bills/v5{sfx}/summary.json").read_text())["read"]})
    for f in sorted((ROOT / "data" / skey).glob("bill_*.json")):
        b = json.loads(f.read_text())
        shutil.copy2(f.with_suffix(".jpg"), img_dir / f.with_suffix(".jpg").name)
        rd = read_by[b["id"]]["bill"]
        lines = []
        for i, ln in enumerate(b["lines"]):
            row = {"desc": ln["description"], "hsn": ln["hsn"], "taxable": ln["taxable"], "charged": ln["charged_rate"],
                   "entry_id": ln["entry_id"], "sys": {}}
            for k, _, _ in BILL_SYSTEMS:
                if not runs[k]:
                    continue
                r = [x for x in runs[k] if x["bill"] == b["id"]][i]
                row.setdefault("law", r["gold_law"]); row.setdefault("gold", r["gold_verdict"]); row.setdefault("kind", r["kind"])
                if k == "saathi":
                    row["read"] = r["read_desc"]; row["rate_read_ok"] = r["rate_read_ok"]
                row["sys"][k] = {"law": r["law"], "verdict": r["verdict"], "ok": r["verdict"] == r["gold_verdict"],
                                 **({"picked": True} if r.get("status") == "chosen" else {}),
                                 **({"answer": (r["answer"] or "")[:360]} if k != "table" else {})}
            lines.append(row)
        bill_out.append({"set": skey, "id": b["id"], "layout": b["layout"], "img": f"data/bills/{skey}/{b['id']}.jpg",
                         "date": b["date"], "seller": b["seller"], "seller_gstin": b["seller_gstin"], "typo": b["gstin_typo"],
                         "igst": b["inter_state"], "flagged": flags.get(b["id"], {}).get("gstin_flagged"), "read": {k: rd.get(k) for k in ("seller", "seller_gstin", "date", "tax_type")},
                         "read_lines": [[x["description"], x["hsn"], x["taxable"], x["rate"]] for x in rd["lines"]],
                         "lines": lines})
if bill_out:
    (OUT / "bills.json").write_text(json.dumps({"systems": [{"key": k, "label": l} for k, l, _ in BILL_SYSTEMS],
                                                "sets": bill_sum, "bills": bill_out}, ensure_ascii=False, separators=(",", ":")))
    print("bills:", len(bill_out), {s["set"]: s["systems"] for s in bill_sum})
