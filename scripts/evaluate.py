"""Score a model on the held-out GST test set.

  .venv/bin/python -I scripts/evaluate.py BASE_MODEL_ID [ADAPTER_DIR] [--4bit|--8bit] [--cpu] [--rag] [--limit N] [--tag NAME]

Metrics: rate accuracy (first line's GST rate equals the notification rate),
accuracy on entries changed in 2026, HSN accuracy, and format compliance.
"""
import argparse
import json
import re
import time
from pathlib import Path

import pandas as pd
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("model")
ap.add_argument("adapter", nargs="?")
ap.add_argument("--4bit", dest="four", action="store_true")
ap.add_argument("--8bit", dest="eight", action="store_true")
ap.add_argument("--limit", type=int)
ap.add_argument("--tag", default=None)
ap.add_argument("--batch", type=int, default=8)
ap.add_argument("--cpu", action="store_true")
ap.add_argument("--max-new-tokens", type=int, default=160)
ap.add_argument("--rag", action="store_true", help="give the model the top-5 official entries")
a = ap.parse_args()

SYSTEM = ("You answer questions about the GST rate currently in force on goods in India. "
          "Start your answer with one line in the form 'GST: <rate>%' (or 'GST: Nil (exempt)'), "
          "then give the HSN code and a short explanation.")

test = pd.read_csv(ROOT / "data/processed/test.csv", dtype={"hsn": str})
if a.limit:
    test = test.head(a.limit)

tok = AutoTokenizer.from_pretrained(a.model)
tok.padding_side = "left"
if tok.pad_token is None:
    tok.pad_token = tok.eos_token
kw = dict(dtype=torch.bfloat16, device_map="cpu" if a.cpu or not torch.cuda.is_available() else {"": 0})
if a.four:
    kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16,
                                                   bnb_4bit_quant_type="nf4")
if a.eight:
    kw["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True)
model = AutoModelForCausalLM.from_pretrained(a.model, **kw)
if a.adapter:
    from peft import PeftModel
    model = PeftModel.from_pretrained(model, a.adapter)
model.eval()


if a.rag:
    import sys
    sys.path.insert(0, str(ROOT))
    from app.rag import SYSTEM_RAG, user_message


def chat(p):
    msgs = ([{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": user_message(p)}] if a.rag
            else [{"role": "system", "content": SYSTEM}, {"role": "user", "content": p}])
    try:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)


def parse_rate(text):
    head = text.strip().split("\n")[0] if text.strip() else ""
    zone = head if "GST" in head else text[:200]
    if re.search(r"\bnil\b|exempt", zone, re.I):
        return 0.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", zone)
    return float(m.group(1)) if m else None


outs = []
t0 = time.time()
for i in range(0, len(test), a.batch):
    chunk = test.iloc[i:i + a.batch]
    enc = tok([chat(p) for p in chunk.prompt], return_tensors="pt", padding=True).to(model.device)
    with torch.no_grad():
        gen = model.generate(**enc, max_new_tokens=a.max_new_tokens, do_sample=False, pad_token_id=tok.pad_token_id)
    for (_, r), g in zip(chunk.iterrows(), gen):
        text = tok.decode(g[enc.input_ids.shape[1]:], skip_special_tokens=True)
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        pred = parse_rate(text)
        hsn_ok = bool(r.hsn) and str(r.hsn).split(",")[0].replace(" ", "")[:4] in text.replace(" ", "")
        outs.append(dict(prompt=r.prompt, gold=float(r.gst_rate), pred=pred, correct=pred == float(r.gst_rate),
                         hsn_ok=hsn_ok, format_ok=text.strip().startswith("GST:"), changed=bool(r.changed),
                         entry_id=r.entry_id, output=text))
    print(f"{min(i + a.batch, len(test))}/{len(test)}  {time.time() - t0:.0f}s", flush=True)

res = pd.DataFrame(outs)
summary = dict(
    model=a.model, adapter=a.adapter, rag=a.rag, n=len(res),
    rate_accuracy=round(res.correct.mean(), 4),
    rate_accuracy_changed_2026=round(res[res.changed].correct.mean(), 4) if res.changed.any() else None,
    hsn_accuracy=round(res[res.hsn_ok | res.correct].hsn_ok.mean(), 4),
    format_compliance=round(res.format_ok.mean(), 4),
    by_rate={str(k): round(v, 4) for k, v in res.groupby("gold").correct.mean().items()},
    seconds=round(time.time() - t0),
)
tag = a.tag or ("tuned" if a.adapter else "base")
outdir = ROOT / "eval"
outdir.mkdir(exist_ok=True)
res.to_json(outdir / f"{tag}_predictions.jsonl", orient="records", lines=True, force_ascii=False)
(outdir / f"{tag}_summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
