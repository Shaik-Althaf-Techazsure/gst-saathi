"""Does writing 3 English search queries (beam search) and merging their keyword results find more entries?"""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
import pandas as pd, torch
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from peft import PeftModel
from app.rag import REWRITE_V3
from app.rates import table
T = table()
tok = AutoTokenizer.from_pretrained(ROOT / "models/Qwen3.5-2B")
m = AutoModelForCausalLM.from_pretrained(ROOT / "models/Qwen3.5-2B", quantization_config=BitsAndBytesConfig(load_in_8bit=True), device_map="cuda")
m = PeftModel.from_pretrained(m, ROOT / "models/adapter_v5_text").eval()
d = pd.read_json(ROOT / "eval/v3/v5_8bit.jsonl", lines=True); d = d[d.lang != "en"]
N = 3
hit = {k: 0 for k in ("greedy@5", "beam1@5", "union_rrf@5", "union@8")}
rows = []
for r in d.itertuples():
    enc = tok.apply_chat_template([{"role": "user", "content": REWRITE_V3.format(q=r.q)}], add_generation_prompt=True,
                                  return_tensors="pt", return_dict=True, enable_thinking=False).to("cuda")
    with torch.no_grad():
        out = m.generate(**enc, max_new_tokens=24, num_beams=N, num_return_sequences=N, do_sample=False)
    rws = [tok.decode(o[enc["input_ids"].shape[1]:], skip_special_tokens=True).strip().split("\n")[0] for o in out]
    lists = [[h["entry_id"] for h in T.search(f"{rw} {r.q}", 20)] for rw in rws]
    greedy = [h["entry_id"] for h in T.search(f"{r.rewrite} {r.q}", 20)]
    sc = {}
    for lst in [greedy] + lists:
        for rank, e in enumerate(lst[:10]): sc[e] = sc.get(e, 0) + 1 / (10 + rank)
    fused = sorted(sc, key=lambda e: -sc[e])
    union8 = list(dict.fromkeys([e for i in range(8) for lst in [greedy] + lists for e in lst[i:i + 1]]))[:8]
    hit["greedy@5"] += r.entry_id in greedy[:5]; hit["beam1@5"] += r.entry_id in lists[0][:5]
    hit["union_rrf@5"] += r.entry_id in fused[:5]; hit["union@8"] += r.entry_id in union8
    if r.entry_id not in greedy[:5]: rows.append((r.lang, r.rewrite, rws, r.entry_id in fused[:5]))
print({k: f"{v / len(d):.1%}" for k, v in hit.items()})
for x in rows[:25]: print(x)
