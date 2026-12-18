"""Two adapters on the same held-out questions: rate right per set, and the answers one fixes and breaks (sign test).

  .venv/bin/python -I scripts/compare_runs.py v5 v7
Uses eval/v3/{A,B}_8bit.jsonl (12 Indian scripts + English), *_messy_8bit and *_messynat_8bit when both exist.
"""
import json
import sys
from math import comb
from pathlib import Path

import pandas as pd

EV = Path(__file__).resolve().parents[1] / "eval/v3"
A, B = sys.argv[1], sys.argv[2]


def load(tag):
    return pd.DataFrame([json.loads(x) for x in (EV / f"{tag}.jsonl").read_text().splitlines() if x.strip()])


fix = brk = total = 0
for sfx in ("_8bit", "_messy_8bit", "_messynat_8bit"):
    if not ((EV / f"{A}{sfx}.jsonl").exists() and (EV / f"{B}{sfx}.jsonl").exists()):
        print(f"{sfx}: not run yet")
        continue
    m = load(A + sfx).merge(load(B + sfx), on=["q", "lang"], suffixes=("_a", "_b"))
    parts = (("12 Indian scripts", m[m.lang != "en"]), ("English/Hinglish", m[m.lang == "en"])) if sfx == "_8bit" else ((sfx.strip("_"), m),)
    for name, sub in parts:
        f, b = int((~sub.rate_ok_a & sub.rate_ok_b).sum()), int((sub.rate_ok_a & ~sub.rate_ok_b).sum())
        fix += f; brk += b; total += len(sub)
        print(f"{name:20s} n={len(sub):4d}  {A} {100 * sub.rate_ok_a.mean():5.1f}%  {B} {100 * sub.rate_ok_b.mean():5.1f}%  fixes {f}, breaks {b}")
n, k = fix + brk, min(fix, brk)
pv = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0
print(f"all {total}: {B} fixes {fix} of {A}'s answers, breaks {brk} (sign test p = {pv:.2f})")
