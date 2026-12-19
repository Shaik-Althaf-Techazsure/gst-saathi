"""The "search update" section (19 Dec 2026), straight from the result files, for the model card, README and eval/README.

  .venv/bin/python -I scripts/search_rank_report.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "eval/bills"


def bills(tag):
    """Both sets together: lines, rate in force found, verdict right, false flags (on correctly charged lines), not sure."""
    rows = []
    for sfx in ("", "_printed"):
        f = EV / f"{tag}{sfx}" / "lines.jsonl"
        if not f.exists():
            return None
        rows += [json.loads(x) for x in f.read_text().splitlines() if x.strip()]
    return {"n": len(rows), "law": sum(r["law_ok"] for r in rows), "verdict": sum(r["verdict"] == r["gold_verdict"] for r in rows),
            "false": sum(r["gold_verdict"] == "ok" and r["verdict"] in ("over", "under") for r in rows),
            "caught": sum(r["gold_verdict"] != "ok" and r["verdict"] == r["gold_verdict"] for r in rows),
            "wrong": sum(r["gold_verdict"] != "ok" for r in rows), "unknown": sum(r["verdict"] == "unknown" for r in rows)}


def text(name):
    f = ROOT / f"eval/search_rank_{name}.json"
    return json.loads(f.read_text()) if f.exists() else None


def section(level="###"):
    v, dev = text("v7"), json.loads((ROOT / "eval/search_rank_dev.json").read_text())
    runs = [(lab, bills(t), bills(f"{t}_rank2")) for lab, t in (("**GST Saathi v7**", "v7"), ("Base Qwen3.5-2B, same pipeline", "base"), ("Keyword search, no model", "table"))]
    if not v or not (runs[0][1] and runs[0][2]):
        return ""
    d = {(x["ranking"], x["bonus"]): x for x in dev if x["set"] == "dev: supplier name"}
    o, n = d[("v1", None)], d[("v2", 1.5)]
    out = [f"{level} Search update, 19 Dec 2026 (same model, better ranking)", "",
           "The tables above use the earlier search, for every system. Since 19 Dec the app ranks an entry that names the thing asked "
           "about (\"Portland cement\") above one that only mentions it (\"Articles of asbestos-cement\"), and matches singular with plural. "
           f"Tuned on training item names only; on {n['n']} separate dev names as suppliers print them, the right entry comes first for "
           f"{n['first']}% (was {o['first']}%) and is among the five the model sees for {n['in_five']}% (was {o['in_five']}%). "
           "The rule for using it, set before any test result: fix at least as many text answers as it breaks, and on the 120 test bills "
           "find the rate in force at least as often with no more false flags.", "",
           "| 120 test bills, 534 lines | Rate in force found | Line verdict right | Wrong rates caught | False flags | Not sure |",
           "|---|---|---|---|---|---|"]
    pc = lambda a, b: f"{100 * a / b:.1f}%"
    for lab, a, b in runs:
        if a and b:
            out.append(f"| {lab} | {pc(a['law'], a['n'])} → {pc(b['law'], b['n'])} | {pc(a['verdict'], a['n'])} → {pc(b['verdict'], b['n'])} | "
                       f"{pc(a['caught'], a['wrong'])} → {pc(b['caught'], b['wrong'])} | {a['false']} → {b['false']} | {a['unknown']} → {b['unknown']} |")
    if runs[1][2]:
        (_, va, vb), (_, ba, bb), _ = runs
        out += ["", "Better search helps every system, so this is a gain for the app, not evidence for the adapted model: v7 stays ahead of the "
                f"base model, but by less (false flags {vb['false']} against {bb['false']}, before {va['false']} against {ba['false']}; rate in force "
                f"{pc(vb['law'], vb['n'])} against {pc(bb['law'], bb['n'])}, before {pc(va['law'], va['n'])} against {pc(ba['law'], ba['n'])})."]
    base = text("base")
    names = (("v7_8bit", "base_v3pipe_f_8bit", "12 Indian scripts"), ("v7_8bit_english", None, "English / Hinglish"),
             ("v7_messy_8bit", "base_messy_8bit", "WhatsApp-style, Hinglish"), ("v7_messynat_8bit", "base_messynat_8bit", "WhatsApp-style, Indian scripts"))
    out += ["", "| Text questions, rate right | Questions | GST Saathi v7 | Base, same pipeline |", "|---|---|---|---|"]
    for t, b, lab in names:
        s, bs = v["sets"][t], base["sets"].get(b) if base and b else None
        out.append(f"| {lab} | {s['n']} | {s['rate'][0]}% → {s['rate'][1]}% | " + (f"{bs['rate'][0]}% → {bs['rate'][1]}%" if bs else "not rerun") + " |")
    total = sum(s["n"] for s in v["sets"].values())
    out += ["", f"Over the {total} text questions the new search fixes {v['fixes']} of v7's answers and breaks {v['breaks']} (sign test p = {v['p']:.2f}: "
            "a small gain that could be chance). The gain is clearest on bills, where names are short. It is not all gains: \"Fennel, cumin seeds\" "
            "is now matched to the wrong entry, and bicycle pumps still rank above bicycles: asked in English the app now answers 5% from the "
            "right entry, asked in Bengali it still answers 18% from the pumps. "
            "`SEARCH_RANK=v1` restores the earlier search; the benchmark scripts use it by default, so every table above still reproduces."]
    return "\n".join(out)


if __name__ == "__main__":
    print(section())
