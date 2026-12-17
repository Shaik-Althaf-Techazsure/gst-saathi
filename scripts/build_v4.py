"""Build the v4 training set: v3's rows plus ~12,000 questions in 12 Indian scripts that Adaption's translate wrote
for 1,000 table entries (data/adaption/train_native_v4.csv).

  rewrite   every new native question -> the entry's English search query (the step v3 gets wrong most often)
  grounded  up to GROUNDED_PER_LANG new native questions per language -> the verified answer. Adaption's translated
            answer is kept only if its rate, HSN and cited notification numbers still match the table; otherwise
            the table's own answer is used, as in v2.

  .venv/bin/python -I scripts/build_v4.py   -> data/processed/final_train_v4.csv, final_upload_v4.jsonl
"""
import json
import os
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import random  # noqa: E402

from app.model import parse_hsn, parse_rate  # noqa: E402
from app.rag import REWRITE_V3, non_latin, prompt_v3, search_v3  # noqa: E402
from app.rates import table  # noqa: E402

# the same helpers as scripts/build_v3.py (that script builds on import, so they are repeated here)
PROC = ROOT / "data/processed"
T = table()
rng = random.Random(3)
NONE = ("None of the official entries given matches these goods, so I can't state the rate from them. "
        "Search the rate table by the product's HSN code or describe the goods more exactly.")
STOP = {"and", "or", "of", "the", "for", "with", "in", "other", "including", "whether", "not", "than", "a", "an"}


def phrase(e: dict) -> str:
    """The goods of an entry as a short English search query (what the rewrite step should produce)."""
    d = " ".join(str(e["description"]).split())
    d = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", d)
    d = re.split(r";|:| other than | excluding | except | but not | whether or not | of a kind ", d)[0]
    words = [w.strip(",.") for w in d.split() if w.strip(",.")]
    words = words[:9]
    while words and words[-1].lower() in STOP:
        words.pop()
    return " ".join(words) or str(e["description"])[:60]


def grounded(q: str, answer: str, eid: str, none: bool = False) -> dict:
    e = T.get(eid)
    hits = search_v3(q, phrase(e), 8) if non_latin(q) else T.search(q, 8)
    others = [h for h in hits if h["entry_id"] != eid]
    if none:
        ctx = others[:5]
    else:
        ctx = others[:4]
        ctx.insert(rng.randrange(len(ctx) + 1), e)
    if rng.random() < 0.7:
        rng.shuffle(ctx)
    return {"prompt": prompt_v3(q, ctx), "completion": NONE if none else answer}

OUTV = os.getenv("OUTV", "v4")
GROUNDED_PER_LANG = int(os.getenv("GROUNDED_PER_LANG", "150"))
v3 = pd.read_csv(PROC / "final_train_v3.csv")
src = pd.read_csv(PROC / "train_native_src.csv")
tr = pd.read_csv(ROOT / "data/adaption/train_native_v4.csv")
test = pd.read_csv(PROC / "test.csv")
orig = tr[tr.target_language_code == "original"].set_index("translation_join_id").original_prompt
nat = tr[tr.target_language_code != "original"].copy()
nat["en"] = nat.translation_join_id.map(orig)
nat = nat.merge(src[["prompt", "completion", "entry_id"]].rename(columns={"prompt": "en", "completion": "en_answer"}), on="en")
nat = nat.rename(columns={"original_prompt": "q", "original_completion": "a", "target_language_code": "lang"})
nat = nat[nat.q.notna() & (nat.q.astype(str).str.len() > 5) & ~nat.q.isin(set(test.prompt))]
print("translated questions:", len(nat), nat.lang.value_counts().to_dict())


def notif(s):
    return set(re.findall(r"\b\d{1,2}/20\d\d\b", str(s)))


def keep(a, en_a):
    """Adaption's translated answer, if rate, HSN and notification numbers survived; else the table answer."""
    ok = (parse_rate(str(a)) == parse_rate(en_a) and (parse_hsn(str(a)) or "")[:4] == (parse_hsn(en_a) or "")[:4]
          and notif(a) == notif(en_a) and str(a).startswith("GST:"))
    return (str(a), True) if ok else (en_a, False)


# English answering is already solved (98.6%): keep EN_GROUNDED of v3's English answer rows to leave training time
# for the 12,000 new rewrite rows, the step v3 gets wrong most often.
EN_GROUNDED = int(os.getenv("EN_GROUNDED", "2000"))
v3 = v3[["prompt", "completion", "task", "lang"]]
en_g = v3[(v3.lang == "en") & (v3.task == "grounded")].sample(frac=1, random_state=12).head(EN_GROUNDED)
v3 = pd.concat([v3[~((v3.lang == "en") & (v3.task == "grounded"))], en_g])
rows = v3.to_dict("records")
for r in nat.itertuples():
    rows.append({"prompt": REWRITE_V3.format(q=r.q), "completion": phrase(T.get(r.entry_id)), "task": "rewrite", "lang": r.lang})
kept = 0
g = nat.sample(frac=1, random_state=11).groupby("lang").head(GROUNDED_PER_LANG)
for r in g.itertuples():
    ans, ok = keep(r.a, r.en_answer)
    kept += ok
    rows.append({**grounded(r.q, ans, r.entry_id), "task": "grounded", "lang": r.lang})
print(f"grounded native rows {len(g)}: Adaption answer kept {kept} ({kept / max(len(g), 1):.0%}), table answer for the rest")

final = pd.DataFrame(rows).drop_duplicates(["prompt", "completion"]).sample(frac=1, random_state=4).reset_index(drop=True)
final.to_csv(PROC / f"final_train_{OUTV}.csv", index=False)
with (PROC / f"final_upload_{OUTV}.jsonl").open("w") as f:
    for r in final.itertuples():
        f.write(json.dumps({"prompt": r.prompt, "completion": r.completion}, ensure_ascii=False) + "\n")
print("rows", len(final), "| by task:", final.task.value_counts().to_dict())
print("chars", int((final.prompt.str.len() + final.completion.str.len()).sum()),
      "vs v3", int((v3.prompt.str.len() + v3.completion.str.len()).sum()))
