"""Evaluate the multilingual pipeline on held-out questions in 12 Indian languages (+ English).

Setups:
  app_v2   today's app: keyword search on the question as typed, then the model answers from those entries
  v3pipe   rewrite non-Latin questions into an English search query with the model, search, answer
           (run it with the base model for the baseline and with the v3 adapter)

  .venv/bin/python -I scripts/eval_v3.py SETUP MODEL [ADAPTER] --tag TAG [--per-lang 25] [--english] [--4bit]
Writes eval/v3/TAG.jsonl and eval/v3/TAG_summary.json.

With --data DIR it reads the released test files (DIR/test.csv and DIR/test_multilingual.csv from the
Hugging Face or Kaggle dataset) instead of the local Adaption download; the 300 sampled questions are the same.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import os  # noqa: E402
# The published tables use the ranking of their day; scripts/eval_search_rank.py measures the app's current one (v2).
os.environ.setdefault("SEARCH_RANK", "v1")
from app.model import parse_hsn, parse_rate  # noqa: E402
from app.rag import REWRITE_V3, SYSTEM_RAG, format_entries, non_latin, prompt_v3, search_multi, search_v3  # noqa: E402
from app.rates import table  # noqa: E402

def script_ok(ans, q):
    """The parts written for the user (the rate line and the closing note) are in the question's script."""
    lines = [x for x in str(ans).strip().split("\n") if x.strip()]
    return bool(lines) and non_latin(lines[0] + " " + lines[-1]) == non_latin(q)


ap = argparse.ArgumentParser()
ap.add_argument("setup", choices=["app_v2", "v3pipe"])
ap.add_argument("model")
ap.add_argument("adapter", nargs="?")
ap.add_argument("--tag", required=True)
ap.add_argument("--per-lang", type=int, default=25, help="questions per Indian language (0 = all 2,529)")
ap.add_argument("--english", action="store_true", help="also the 211 English/Hinglish test questions")
ap.add_argument("--only-english", action="store_true")
ap.add_argument("--4bit", dest="four", action="store_true")
ap.add_argument("--batch", type=int, default=6)
ap.add_argument("--beams", type=int, default=1, help="English search queries per Indian-script question (beam search), merged")
ap.add_argument("--max-new-tokens", type=int, default=110)
ap.add_argument("--data", help="folder with the released test.csv and test_multilingual.csv")
ap.add_argument("--out", help="output folder (default eval/v3)")
ap.add_argument("--vision", action="store_true",
                help="load the multimodal class (Qwen3_5ForConditionalGeneration, vision tower in bf16) as the app does "
                     "with VISION=1; give the adapter with multimodal keys (multimodal_keys/ in the release)")
ap.add_argument("--list-only", action="store_true", help="print the sampled questions and exit")
ap.add_argument("--csv", help="evaluate these questions instead (columns prompt, entry_id, gst_rate, hsn), e.g. the messy set")
a = ap.parse_args()
T = table()


def test_items() -> pd.DataFrame:
    if a.csv:
        return (lambda d: d if "lang" in d else d.assign(lang="messy"))(pd.read_csv(a.csv).rename(columns={"prompt": "q"}))[["q", "lang", "entry_id", "gst_rate", "hsn"]]
    if a.data:  # the released files: same rows, same order as the join below
        test = pd.read_csv(Path(a.data) / "test.csv")
        nat = pd.read_csv(Path(a.data) / "test_multilingual.csv").rename(columns={"question": "q"})
    else:
        test = pd.read_csv(ROOT / "data/processed/test.csv")
        nat = pd.read_csv(ROOT / "data/adaption/test_native.csv")
        orig = nat[nat.target_language_code == "original"].set_index("translation_join_id").original_prompt
        nat = nat[nat.target_language_code != "original"].copy()
        nat["en"] = nat.translation_join_id.map(orig)
        nat = nat.merge(test[["prompt", "entry_id", "gst_rate", "hsn"]], left_on="en", right_on="prompt", how="inner")
        nat = nat.rename(columns={"original_prompt": "q", "target_language_code": "lang"})
    if a.per_lang > 0:  # 0 = every question
        nat = nat.groupby("lang").sample(n=min(a.per_lang, nat.groupby("lang").size().min()), random_state=0)
    items = [] if a.only_english else [nat[["q", "lang", "entry_id", "gst_rate", "hsn"]]]
    if a.english or a.only_english:
        items.append(test.rename(columns={"prompt": "q"}).assign(lang="en")[["q", "lang", "entry_id", "gst_rate", "hsn"]])
    return pd.concat(items, ignore_index=True)


items = test_items()
print(f"{len(items)} questions:", items.lang.value_counts().to_dict(), flush=True)
if a.list_only:
    items.to_csv(sys.stdout, index=False)
    sys.exit(0)

import torch  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig  # noqa: E402

q = (BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_quant_type="nf4")
     if a.four else BitsAndBytesConfig(load_in_8bit=True))
tok = AutoTokenizer.from_pretrained(a.model)
tok.padding_side = "left"
if a.vision:
    from transformers import Qwen3_5ForConditionalGeneration  # noqa: E402
    if not a.four:
        q = BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=["visual", "lm_head"])
    model = Qwen3_5ForConditionalGeneration.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0}, quantization_config=q)
else:
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0}, quantization_config=q)
if a.adapter:
    from peft import PeftModel
    model = PeftModel.from_pretrained(model, a.adapter)
    if not any(bool(p.detach().abs().sum() > 0) for name, p in model.named_parameters() if "lora_B" in name):
        sys.exit("the adapter's weights did not load: its keys do not fit this model class "
                 "(the text keys go with the default class, multimodal_keys/ with --vision)")
model.eval()


def render(msgs):
    try:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)


def generate(convs, max_new, n=1):
    """Greedy outputs, or with n > 1 a list of the n best beams per conversation."""
    out = []
    for i in range(0, len(convs), a.batch):
        enc = tok([render(m) for m in convs[i:i + a.batch]], return_tensors="pt", padding=True).to(model.device)
        kw = dict(num_beams=n, num_return_sequences=n) if n > 1 else {}
        with torch.no_grad():
            g = model.generate(**enc, max_new_tokens=max_new, do_sample=False, pad_token_id=tok.pad_token_id, **kw)
        txts = [re.sub(r"<think>.*?</think>", "", tok.decode(row[enc.input_ids.shape[1]:], skip_special_tokens=True),
                       flags=re.S).strip() for row in g]
        out += [txts[j:j + n] for j in range(0, len(txts), n)] if n > 1 else txts
    return out


t0 = time.time()
qs = items.q.tolist()
rewrites = [None] * len(qs)
if a.setup == "v3pipe":
    idx = [i for i, x in enumerate(qs) if non_latin(x)]
    rw = generate([[{"role": "user", "content": REWRITE_V3.format(q=qs[i])}] for i in idx], 24, a.beams)
    for i, r in zip(idx, rw):
        rewrites[i] = [x for x in dict.fromkeys(y.split("\n")[0].strip() for y in (r if a.beams > 1 else [r])) if x]
    print(f"rewrites done {time.time() - t0:.0f}s", flush=True)
hits = [search_multi(x, r, 5) if a.setup == "v3pipe" else T.search(x, 5) for x, r in zip(qs, rewrites)]
if a.setup == "v3pipe":
    convs = [[{"role": "user", "content": prompt_v3(x, h)}] for x, h in zip(qs, hits)]
else:
    convs = [[{"role": "system", "content": SYSTEM_RAG},
              {"role": "user", "content": f"{format_entries(h)}\n\nQuestion: {x}"}] for x, h in zip(qs, hits)]
answers = []
for i in range(0, len(convs), 60):
    answers += generate(convs[i:i + 60], a.max_new_tokens)
    print(f"{len(answers)}/{len(convs)} answers {time.time() - t0:.0f}s", flush=True)

out_dir = Path(a.out) if a.out else ROOT / "eval/v3"
out_dir.mkdir(parents=True, exist_ok=True)
recs = []
for it, rw, h, ans in zip(items.itertuples(), rewrites, hits, answers):
    gold_hsn = re.sub(r"\D", "", str(it.hsn))[:4]
    hsn = parse_hsn(ans) or ""
    r = parse_rate(ans)
    recs.append(dict(q=it.q, lang=it.lang, entry_id=it.entry_id, gold_rate=float(it.gst_rate), rewrite=rw[0] if rw else None,
                     rewrites=rw if rw and len(rw) > 1 else None,
                     retrieved=it.entry_id in [x["entry_id"] for x in h], answer=ans, rate=r,
                     rate_ok=r is not None and abs(r - float(it.gst_rate)) < 1e-9,
                     hsn_ok=(hsn[:4] == gold_hsn) if len(gold_hsn) == 4 else None,
                     script_ok=script_ok(ans, it.q)
                     if it.lang != "en" else None))
df = pd.DataFrame(recs)
with (out_dir / f"{a.tag}.jsonl").open("w") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


def summ(d):
    hs = d.hsn_ok.dropna()
    return {"n": len(d), "rate": round(d.rate_ok.mean() * 100, 1), "hsn": round(hs.astype(bool).mean() * 100, 1) if len(hs) else None,
            "retrieved": round(d.retrieved.mean() * 100, 1)}


nat = df[~df.lang.isin(["en", "messy"])]
summary = {"tag": a.tag, "setup": a.setup, "model": a.model, "adapter": a.adapter, "quant": "4bit" if a.four else "8bit",
           "native": summ(nat) if len(nat) else None, "english": summ(df[df.lang == "en"]) if (df.lang == "en").any() else None,
           "messy": summ(df[df.lang == "messy"]) if (df.lang == "messy").any() else None,
           "by_lang": {k: summ(g) for k, g in df.groupby("lang")}, "seconds": round(time.time() - t0)}
(out_dir / f"{a.tag}_summary.json").write_text(json.dumps(summary, indent=1))
print(json.dumps({k: summary[k] for k in ("tag", "native", "english", "messy")}), flush=True)
