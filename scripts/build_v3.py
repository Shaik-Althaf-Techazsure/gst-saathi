"""Build the v3 training set: GST Saathi trained the way the app uses it, for questions in 13 languages.

Two tasks, both single user turns (prompts in app/rag.py, used verbatim by the app):
  rewrite   question in any language -> the goods as a short English search query
  grounded  the 5 entries the search finds + question -> the verified answer, in the language of the question
Grounded rows shuffle the entries (so the model reads them instead of trusting rank 1), always contain the
right entry, except a few "none of these matches" rows that teach the model to say so.

  .venv/bin/python -I scripts/build_v3.py [--dry-run]
"""
import json
import os
import random
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag import REWRITE_V3, non_latin, prompt_v3, search_v3  # noqa: E402
from app.rates import table  # noqa: E402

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


tr = pd.read_csv(PROC / "final_train_v2b.csv")
test = pd.read_csv(PROC / "test.csv")
tr = tr[~tr.prompt.isin(set(test.prompt))]
en = tr[tr.lang == "en"].sample(frac=1, random_state=5).groupby("entry_id").head(3)
native = tr[tr.lang != "en"][["prompt", "completion", "entry_id", "lang"]]
hosted_p = ROOT / "data/adaption/train_native_hosted.jsonl"
hosted = pd.DataFrame([json.loads(x) for x in hosted_p.read_text().splitlines() if x.strip()]) if hosted_p.exists() else pd.DataFrame()
if len(hosted):
    hosted = hosted[hosted.ok].drop_duplicates(["prompt"])[["prompt", "completion", "entry_id", "lang"]]
native = pd.concat([native, hosted], ignore_index=True)

# v3.1 (OUT=v31): every native answer generated from the table's own English answer for the entry: the rate split and
# the note in the question's script (data/processed/answer_templates.json); HSN, entry text and notification exact.
OUT = os.getenv("OUT", "v3")
if OUT != "v3":
    TPL = json.loads((PROC / "answer_templates.json").read_text())
    seed = tr[(tr.src == "seed") & (tr.lang == "en")].drop_duplicates("entry_id").set_index("entry_id").completion

    def native_answer(en_ans: str, lang: str) -> str:
        t = TPL[lang]
        lines = en_ans.split("\n")
        m = re.match(r"GST: ([\d.]+)% \(CGST ([\d.]+)% \+ SGST", lines[0])
        lines[0] = f"GST: {m.group(1)}% ({t['split'].format(c=m.group(2), g=m.group(1))})" if m else f"GST: Nil (exempt) ({t['nil']})"
        return "\n".join(f"Note: {t['note']}" if x.startswith("Note:") else x for x in lines)

    before = len(native)
    native = native[native.entry_id.isin(seed.index)].copy()
    native["completion"] = [native_answer(seed[e], lang) for e, lang in zip(native.entry_id, native.lang)]
    print(f"v3.1 native answers from the table: {len(native)} of {before} rows")

# ceiling check: does the ideal rewrite let keyword search find the entry?
hit = [eid in [h["entry_id"] for h in search_v3(q, phrase(T.get(eid)), 5)] for q, eid in zip(native.prompt, native.entry_id)]
print(f"native rows {len(native)}: entry in top 5 with the ideal rewrite {sum(hit) / len(hit):.1%}; "
      f"without it {sum(eid in [h['entry_id'] for h in T.search(q, 5)] for q, eid in zip(native.prompt, native.entry_id)) / len(native):.1%}")

rows = []
for r in en.itertuples():
    rows.append({**grounded(r.prompt, r.completion, r.entry_id, none=rng.random() < 0.04), "task": "grounded", "lang": "en"})
for r in native.itertuples():
    rows.append({**grounded(r.prompt, r.completion, r.entry_id), "task": "grounded", "lang": r.lang})
    rows.append({"prompt": REWRITE_V3.format(q=r.prompt), "completion": phrase(T.get(r.entry_id)),
                 "task": "rewrite", "lang": r.lang})
for r in en.drop_duplicates("entry_id").sample(500, random_state=9).itertuples():
    rows.append({"prompt": REWRITE_V3.format(q=r.prompt), "completion": phrase(T.get(r.entry_id)),
                 "task": "rewrite", "lang": "en"})

final = pd.DataFrame(rows).drop_duplicates(["prompt", "completion"]).sample(frac=1, random_state=4).reset_index(drop=True)
final.to_csv(PROC / f"final_train_{OUT}.csv", index=False)
with (PROC / f"final_upload_{OUT}.jsonl").open("w") as f:  # JSONL: the entries contain "|", which CSV sniffing takes for a delimiter
    for r in final.itertuples():
        f.write(json.dumps({"prompt": r.prompt, "completion": r.completion}, ensure_ascii=False) + "\n")
print("rows", len(final), "| by task:", final.task.value_counts().to_dict())
print("languages:", final.lang.value_counts().to_dict())
print("avg prompt chars:", int(final.prompt.str.len().mean()), "| examples:")
for t in ("rewrite", "grounded"):
    x = final[(final.task == t) & (final.lang == "hi")].iloc[0]
    print("-----", t, "\n", x.prompt[-400:], "\n=>", x.completion[:200])
