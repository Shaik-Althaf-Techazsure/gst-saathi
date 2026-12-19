"""What the app's new search ranking (v2, 19 Dec 2026) changes on the text benchmark, same model before and after.

  .venv/bin/python -I scripts/eval_search_rank.py NAME MODEL [ADAPTER] --tags v7_8bit v7_messy_8bit v7_messynat_8bit
Starts from saved v1 runs (eval/v3/TAG.jsonl, including the model's English rewrites) and answers again only the
questions whose five entries changed: the others get the same prompt, so the same answer. 48 of those are answered again
as a control. Each answer stops after its HSN line: on the 982 saved v7 answers that changes no score.
Writes eval/v3/TAG_rank2.jsonl and eval/search_rank_NAME.json.
"""
import argparse
import json
import random
import re
import sys
import time
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.model import parse_hsn, parse_rate  # noqa: E402
from app.rag import prompt_v3  # noqa: E402
from app.rates import RateTable  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("name"); ap.add_argument("model"); ap.add_argument("adapter", nargs="?")
ap.add_argument("--tags", nargs="+", required=True)
ap.add_argument("--batch", type=int, default=8)
ap.add_argument("--answers", help="jsonl of {tag, q, new} answers from an earlier run of this script's method; no model is loaded")
a = ap.parse_args()
T1, T2 = (RateTable(ROOT / "data/processed/rate_table.csv", v) for v in ("v1", "v2"))
HSN_LINE = re.compile(r"^\s*HSN[^\n]*\d[^\n]*\n", re.M)

jobs = []
for tag in a.tags:
    for line in (ROOT / f"eval/v3/{tag}.jsonl").open():
        r = json.loads(line)
        q = f"{r['rewrite']} {r['q']}" if r["rewrite"] else r["q"]
        old, hits = [h["entry_id"] for h in T1.search(q, 5)], T2.search(q, 5)
        new = [h["entry_id"] for h in hits]
        jobs.append({"tag": tag, "r": r, "changed": old != new, "retrieved": r["entry_id"] in new, "prompt": prompt_v3(r["q"], hits)})
changed = [j for j in jobs if j["changed"]]
same = [j for j in jobs if not j["changed"]]
control = random.Random(0).sample(same, min(48, len(same)))
print(f"{len(jobs)} questions, {len(changed)} with other entries", flush=True)


def generate(prompts):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, StoppingCriteria, StoppingCriteriaList
    tok = AutoTokenizer.from_pretrained(a.model, padding_side="left")
    model = AutoModelForCausalLM.from_pretrained(a.model, dtype=torch.bfloat16, device_map={"": 0},
                                                 quantization_config=BitsAndBytesConfig(load_in_8bit=True))
    if a.adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, a.adapter)
        if not any(bool(p.detach().abs().sum() > 0) for n, p in model.named_parameters() if "lora_B" in n):
            sys.exit("the adapter's weights did not load")
    model.eval()
    texts = [tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True,
                                     enable_thinking=False) for p in prompts]
    order, out, t0 = sorted(range(len(texts)), key=lambda i: len(texts[i])), [None] * len(texts), time.time()
    for s in range(0, len(order), a.batch):
        ix = order[s:s + a.batch]
        enc = tok([texts[i] for i in ix], return_tensors="pt", padding=True).to(model.device)
        n = enc.input_ids.shape[1]

        class AfterHsn(StoppingCriteria):
            def __call__(self, ids, scores, **kw):
                return torch.tensor([bool(HSN_LINE.search(tok.decode(x[n:], skip_special_tokens=True))) for x in ids], device=ids.device)
        with torch.no_grad():
            g = model.generate(**enc, max_new_tokens=110, do_sample=False, pad_token_id=tok.pad_token_id or tok.eos_token_id,
                               stopping_criteria=StoppingCriteriaList([AfterHsn()]))
        for i, x in zip(ix, g):
            out[i] = re.sub(r"<think>.*?</think>", "", tok.decode(x[n:], skip_special_tokens=True), flags=re.S).strip()
        if (s // a.batch) % 10 == 0:
            print(f"{s + len(ix)}/{len(order)} {time.time() - t0:.0f}s", flush=True)
    return out


if a.answers:
    done = {(x["tag"], x["q"]): x["new"] for x in map(json.loads, open(a.answers)) if "new" in x}
    answers = [done[(j["tag"], j["r"]["q"])] for j in control + changed]
else:
    answers = generate([j["prompt"] for j in control + changed])
for j, ans in zip(control + changed, answers):
    j["answer"] = ans


def score(r, ans):
    rate, hsn, gold = parse_rate(ans), parse_hsn(ans) or "", r["hsn_ok"]
    return rate is not None and abs(rate - r["gold_rate"]) < 1e-9, None if gold is None else hsn[:4] == T1.get(r["entry_id"])["hsn"].replace(" ", "")[:4]


same_again = sum(score(j["r"], j["answer"])[0] == j["r"]["rate_ok"] for j in control)
report, F, B = {"name": a.name, "control_same": f"{same_again}/{len(control)}", "reanswered": len(changed), "sets": {}}, 0, 0
for tag in a.tags:
    js = [j for j in jobs if j["tag"] == tag]
    with (ROOT / f"eval/v3/{tag}_rank2.jsonl").open("w") as f:
        for j in js:
            j["ok"], j["hsn"] = score(j["r"], j["answer"]) if j["changed"] else (j["r"]["rate_ok"], j["r"]["hsn_ok"])
            f.write(json.dumps({**j["r"], "answer": j["answer"] if j["changed"] else j["r"]["answer"], "entries_changed": j["changed"],
                                "retrieved": j["retrieved"], "rate_ok": j["ok"], "hsn_ok": j["hsn"],
                                "rate": parse_rate(j["answer"]) if j["changed"] else j["r"]["rate"]}, ensure_ascii=False) + "\n")
    for part, sel in (("", [j for j in js if j["r"]["lang"] != "en"]), ("_english", [j for j in js if j["r"]["lang"] == "en"])):
        if not sel:
            continue
        pc = lambda xs: round(100 * sum(xs) / len(xs), 1)
        f_, b_ = sum(j["ok"] and not j["r"]["rate_ok"] for j in sel), sum(j["r"]["rate_ok"] and not j["ok"] for j in sel)
        F, B, h = F + f_, B + b_, [j for j in sel if j["r"]["hsn_ok"] is not None]
        report["sets"][tag + part] = {"n": len(sel), "rate": [pc([j["r"]["rate_ok"] for j in sel]), pc([j["ok"] for j in sel])],
                                      "hsn": [pc([j["r"]["hsn_ok"] for j in h]), pc([j["hsn"] for j in h])],
                                      "retrieved": [pc([j["r"]["retrieved"] for j in sel]), pc([j["retrieved"] for j in sel])],
                                      "fixes": f_, "breaks": b_}
n = F + B
report.update(fixes=F, breaks=B, p=round(min(1.0, 2 * sum(comb(n, i) for i in range(min(F, B) + 1)) / 2 ** n), 3) if n else 1.0)
(ROOT / f"eval/search_rank_{a.name}.json").write_text(json.dumps(report, indent=1) + "\n")
print(json.dumps(report, indent=1))
