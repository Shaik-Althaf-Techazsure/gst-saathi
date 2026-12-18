"""Adaption's own quality grade of every Adaptive Data job in data/state.json (before -> after, on its scored sample).

  .venv/bin/python -I scripts/adaption_quality.py      # writes data/adaption_quality.json (used by the model card)
"""
import json
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

c = Adaption()
state = json.loads((ROOT / "data/state.json").read_text())
out = {}
for k, v in state.items():
    if not (isinstance(v, str) and len(v) == 36) or k.startswith("run_"):
        continue
    try:
        r = c.datasets.get_evaluation(v).model_dump()
    except Exception as e:  # uploads without an adapt job have no evaluation
        print(k, type(e).__name__, str(e)[:100])
        continue
    q = r.get("quality")
    if not q:
        print(k, "no evaluation", r.get("status"))
        continue
    g = (r.get("raw_results") or {}).get("gains") or {}
    rows = ((r.get("raw_results") or {}).get("metrics") or {}).get("row_counts")
    out[k] = {"id": v, **q, "completion_gain_pct": g.get("completion_quality_percentage_gain"),
              "prompt_gain_pct": g.get("message_quality_percentage_gain"), "rows_scored": rows}
    print(k, q["grade_before"], "->", q["grade_after"], q["score_before"], "->", q["score_after"], rows)
(ROOT / "data/adaption_quality.json").write_text(json.dumps(out, indent=1))
