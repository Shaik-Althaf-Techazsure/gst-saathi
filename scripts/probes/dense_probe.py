"""Recall@5 of keyword search on the model's rewrite vs multilingual dense search vs fusion."""
import sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(ROOT))
import numpy as np, pandas as pd, torch
from transformers import AutoModel, AutoTokenizer
from app.rates import table
torch.set_num_threads(8)
T = table()
ids = [T.record(i)["entry_id"] for i in range(T.n)]
passages = [f"passage: {T.record(i)['description']} (HSN {T.record(i)['hsn']})" for i in range(T.n)]

def embedder(name):
    tok = AutoTokenizer.from_pretrained(ROOT / f"models/{name}"); m = AutoModel.from_pretrained(ROOT / f"models/{name}").eval()
    def enc(texts, bs=64):
        out = []
        for i in range(0, len(texts), bs):
            b = tok(texts[i:i + bs], padding=True, truncation=True, max_length=256, return_tensors="pt")
            with torch.no_grad(): h = m(**b).last_hidden_state
            v = (h * b.attention_mask[..., None]).sum(1) / b.attention_mask.sum(1, keepdim=True)
            out.append(torch.nn.functional.normalize(v, dim=-1).numpy())
        return np.concatenate(out)
    return enc

sets = {}
for tag in ("v5_8bit", "v5_messy_8bit"):
    d = pd.read_json(ROOT / f"eval/v3/{tag}.jsonl", lines=True)
    if tag == "v5_8bit":
        sets["native"] = d[d.lang != "en"]; sets["english"] = d[d.lang == "en"]
    else:
        sets["messy"] = d

def kw_ids(q, rw, k=20):
    return [h["entry_id"] for h in T.search(f"{rw} {q}" if isinstance(rw, str) and rw else q, k)]

for name in ("multilingual-e5-small", "multilingual-e5-base"):
    enc = embedder(name); t = time.time(); P = enc(passages); print(name, f"passages embedded in {time.time()-t:.0f}s")
    for sname, d in sets.items():
        Q = enc([f"query: {q}" for q in d.q]); S = Q @ P.T
        r_kw = r_dn = r_f = r_kw8 = 0
        for j, r in enumerate(d.itertuples()):
            kw = kw_ids(r.q, r.rewrite)
            dn = [ids[i] for i in np.argsort(-S[j])[:20]]
            sc = {}
            for lst in (kw, dn):
                for rank, e in enumerate(lst): sc[e] = sc.get(e, 0) + 1 / (60 + rank)
            fu = sorted(sc, key=lambda e: -sc[e])[:5]
            r_kw += r.entry_id in kw[:5]; r_dn += r.entry_id in dn[:5]; r_f += r.entry_id in fu; r_kw8 += r.entry_id in kw[:8]
        n = len(d)
        print(f"  {sname:8s} n={n}  keyword@5 {r_kw/n:.1%}  dense@5 {r_dn/n:.1%}  fusion@5 {r_f/n:.1%}  keyword@8 {r_kw8/n:.1%}")
