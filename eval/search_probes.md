# Search changes tried and kept off (18 Dec 2026)

v5's 31 wrong answers on the 511 test questions: 21 were search misses (the right official entry was not among
the 5 the model read), mostly Indian-script questions whose English search query lost the product. Two fixes
were measured before changing the app.

## Multilingual embedding search (`scripts/probes/dense_probe.py`)

Right entry among the 5 retrieved, on v5's own search queries:

| Search | 12 Indian scripts (300) | English/Hinglish (211) | WhatsApp-style (205) |
|---|---|---|---|
| Keyword search on the model's English query (the app) | 86.0% | 100% | 97.1% |
| multilingual-e5-small, embeddings alone | 46.0% | 95.7% | 78.0% |
| multilingual-e5-small fused with keyword search (reciprocal rank) | 86.7% | 99.5% | 96.6% |
| multilingual-e5-base, embeddings alone | 40.7% | 94.8% | 83.9% |
| multilingual-e5-base fused with keyword search | 85.0% | – | – |

Official entry texts are long legal descriptions; short questions in Indian scripts do not land near them.
Fusion gains 0.7 points on Indian scripts and loses on the other two sets, so the app keeps keyword search.

## Three English queries per Indian-script question (`scripts/probes/nbest_probe.py`, `REWRITE_BEAMS`)

The model writes 3 queries by beam search; each is searched and the lists are merged by reciprocal rank.
The retrieval probe was promising (right entry in the merged top 5: 89.3% vs 86.0% greedy), but end to end
(`eval/v3/v5b3_8bit`, same 300 questions) it found the right entry 86.7% of the time and gave the right
rate for 90.0%, against 86.0% and 90.7% with one query, at about 3 times the rewrite cost. Kept off
(`REWRITE_BEAMS=1`); the code stays for later models.
