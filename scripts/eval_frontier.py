"""Closed-book baseline: large general models hosted by Adaption answer the same held-out questions
(12 Indian languages + English), told today's date, without the official entries.

  .venv/bin/python -I scripts/eval_frontier.py MODEL [--per-lang 25]
Writes eval/v3/frontier_MODEL.jsonl and _summary.json.
"""
import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
from adaption import Adaption, RateLimitError  # noqa: E402
from app.model import parse_hsn, parse_rate  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("--per-lang", type=int, default=25)
ap.add_argument("--batch", type=int, default=8)
ap.add_argument("--csv", help="evaluate these questions instead (columns prompt, entry_id, gst_rate, hsn); tag gets _messy")
ap.add_argument("--suffix", default="_messy", help="tag suffix for --csv runs")
a = ap.parse_args()
c = Adaption()
EXTRA = {"reasoning_effort": "none"} if a.model.startswith(("qwen3.5", "deepseek")) else {}
SYSTEM = ("Today is 17 December 2026. You answer questions about the GST rate currently in force on goods in India. "
          "For each numbered question, reply with exactly one numbered line: '<n>. GST: <rate>% | HSN: <code>' "
          "(or '<n>. GST: Nil | HSN: <code>' for exempt goods). No other text.")

test = pd.read_csv(ROOT / "data/processed/test.csv")
nat = pd.read_csv(ROOT / "data/adaption/test_native.csv")
orig = nat[nat.target_language_code == "original"].set_index("translation_join_id").original_prompt
nat = nat[nat.target_language_code != "original"].copy()
nat["en"] = nat.translation_join_id.map(orig)
nat = nat.merge(test[["prompt", "entry_id", "gst_rate", "hsn"]], left_on="en", right_on="prompt", how="inner")
nat = nat.rename(columns={"original_prompt": "q", "target_language_code": "lang"})
nat = nat.groupby("lang").sample(n=min(a.per_lang, nat.groupby("lang").size().min()), random_state=0)
items = pd.concat([nat[["q", "lang", "entry_id", "gst_rate", "hsn"]],
                   test.rename(columns={"prompt": "q"}).assign(lang="en")[["q", "lang", "entry_id", "gst_rate", "hsn"]]],
                  ignore_index=True)
if a.csv:
    items = (lambda d: d if "lang" in d else d.assign(lang="messy"))(pd.read_csv(a.csv).rename(columns={"prompt": "q"}))[["q", "lang", "entry_id", "gst_rate", "hsn"]]


def ask(chunk):
    body = "\n".join(f"{i + 1}. {q}" for i, q in enumerate(chunk))
    for attempt in range(8):
        try:
            r = c.chat.completions.create(model=a.model, temperature=0, max_tokens=60 * len(chunk) + 50, **EXTRA,
                                          messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}])
            lines = {int(m.group(1)): m.group(2) for m in re.finditer(r"^\s*(\d+)[.)]\s*(.+)$", r.choices[0].message.content or "", re.M)}
            return [lines.get(i + 1, "") for i in range(len(chunk))]
        except RateLimitError as e:
            m = re.search(r"retry after (\d+)", str(e))
            time.sleep(int(m.group(1)) + 2 if m else 60)
        except Exception:  # noqa: BLE001
            time.sleep(5)
    return [""] * len(chunk)


qs = items.q.tolist()
chunks = [qs[i:i + a.batch] for i in range(0, len(qs), a.batch)]
t0 = time.time()
with ThreadPoolExecutor(3) as ex:
    answers = [x for part in ex.map(ask, chunks) for x in part]
recs = []
for it, ans in zip(items.itertuples(), answers):
    r = parse_rate(ans) if ans else None
    gold_hsn = re.sub(r"\D", "", str(it.hsn))[:4]
    hsn = parse_hsn(ans) or ""
    recs.append(dict(q=it.q, lang=it.lang, entry_id=it.entry_id, gold_rate=float(it.gst_rate), answer=ans, rate=r,
                     rate_ok=r is not None and abs(r - float(it.gst_rate)) < 1e-9,
                     hsn_ok=(hsn[:4] == gold_hsn) if len(gold_hsn) == 4 else None))
df = pd.DataFrame(recs)
out = ROOT / "eval/v3"
out.mkdir(parents=True, exist_ok=True)
tag = "frontier_" + re.sub(r"[^a-z0-9.]+", "-", a.model.lower()) + (a.suffix if a.csv else "")
with (out / f"{tag}.jsonl").open("w") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


def summ(d):
    hs = d.hsn_ok.dropna()
    return {"n": len(d), "rate": round(d.rate_ok.mean() * 100, 1), "hsn": round(hs.astype(bool).mean() * 100, 1)}


sub = lambda d: summ(d) if len(d) else None  # noqa: E731
summary = {"tag": tag, "model": a.model, "closed_book": True, "native": sub(df[~df.lang.isin(["en", "messy"])]),
           "english": sub(df[df.lang == "en"]), "messy": sub(df[df.lang == "messy"]), "by_lang": {k: summ(g) for k, g in df.groupby("lang")},
           "unanswered": int((df.answer == "").sum()), "seconds": round(time.time() - t0)}
(out / f"{tag}_summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps({k: summary[k] for k in ("tag", "native", "english", "messy", "unanswered")}))
