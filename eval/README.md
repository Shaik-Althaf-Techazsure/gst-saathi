# Evaluation runs (211 held-out questions, `data/processed/test.csv`)

Each run has `<tag>_summary.json` and `<tag>_predictions.jsonl` (every question, gold rate, model output).

| Tag | Model | Prompt | Precision | Rate accuracy |
|---|---|---|---|---|
| `base_2b_8bit` | Qwen3.5-2B | question only | 8-bit | 37.0% |
| `tuned_v2_8bit` | GST Saathi v2 | question only | 8-bit | 40.3% |
| `base_2b_rag_8bit` | Qwen3.5-2B | 5 official entries + question | 8-bit | 99.1% |
| `tuned_v2_rag_8bit` | GST Saathi v2 (released) | 5 official entries + question | 8-bit | 99.5% |
| `base_2b_bf16` / `tuned_v1_bf16` | base / v1 | question only | bf16 (CPU) | 35.6% / 37.9% |
| `base_2b` / `tuned_v1` / `tuned_v1_8bit` | base / v1 / v1 | question only | 4-bit / 4-bit / 8-bit | 29.4% / 46.0% / 38.9% |
| `base_0.8b` | Qwen3.5-0.8B | question only | bf16 | 28.4% |

Answering alone, the 2B models mostly guess a slab (18% or Nil), and quantization changes which; only the
grounded runs separate items reliably. Runs use `max_new_tokens=48`, enough for the GST and HSN lines.
