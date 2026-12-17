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

## v3: questions in 12 Indian scripts (`eval/v3/`)

The 211 test questions translated into Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia,
Punjabi, Tamil, Telugu and Urdu with Adaption's translate (`data/adaption/test_native.csv`, 2,529 questions;
released as `test_multilingual.csv`). Each run scores the same 25 questions per language (300, `random_state=0`),
and runs marked "+ English" also the 211 English/Hinglish questions. 8-bit, greedy, `max_new_tokens=110`.

| Tag | Setup | Native rate | Native HSN | Right entry found | English rate |
|---|---|---|---|---|---|
| `frontier_gemma-4-31b-it` | Gemma 4 31B hosted by Adaption, closed-book | 42.7% | 61.0% | – | 50.7% |
| `frontier_qwen3.5-397b` | Qwen 3.5 397B hosted by Adaption, closed-book | 45.0% | 77.2% | – | 51.2% |
| `app_v2_8bit` | app before v3: v2 + search on the question as typed | 46.0% | 31.3% | 28.7% | – |
| `base_v3pipe_8bit` | base 2B, rewrite → search → answer | 77.0% | 41.7% | 64.3% | – |
| `v3_8bit` | GST Saathi v3 (released), rewrite → search → answer (+ English) | 88.0% | 75.7% | 74.7% | 98.6% |
| `v31_8bit` | v3.1 (native answers generated from templates), not released | 84.7% | 74.1% | 73.7% | 98.1% |

With the app's spelling-tolerant search (`app/rates.py`, `RateTable.fuzzy`; English top-5 search unchanged at 100%):

| Tag | Setup | Native rate | Native HSN | Right entry found | English rate |
|---|---|---|---|---|---|
| `base_v3pipe_f_8bit` | base 2B, rewrite → search → answer | 81.0% | 45.9% | 70.3% | – |
| `v3f_8bit` | GST Saathi v3 (previous release; `v3` branch of the model repo) | 88.7% | 77.2% | 79.0% | 99.1% |
| `v4_8bit` | v4 (+11,999 Adaption-translated questions, fewer English rows), not released | 89.7% | 81.5% | 82.3% | 97.6% |
| `v5_8bit` | **GST Saathi v5 (released, as the app runs it)**: v4's translations + every English row | **90.7%** | **83.4%** | **86.0%** | 98.6% |

## WhatsApp-style questions (`data/processed/test_messy.csv`)

The 211 English test questions rewritten by Adaption's Adaptive Data the way shopkeepers type on WhatsApp
(romanized Hinglish, typos, shorthand; `scripts/messy_test.py`); 205 kept the product. Gold answers come from
the table. Same search, 8-bit, greedy.

| Tag | Setup | Rate | HSN | Right entry found |
|---|---|---|---|---|
| `frontier_gemma-4-31b-it_messy` | Gemma 4 31B hosted by Adaption, closed-book | 49.8% | 55.6% | – |
| `frontier_qwen3.5-397b_messy` | Qwen 3.5 397B hosted by Adaption, closed-book | 46.8% | 73.9% | – |
| `base_messy_8bit` | base 2B, rewrite → search → answer | 94.1% | 66.7% | 97.1% |
| `v3f_messy_8bit` | GST Saathi v3 | 93.7% | 94.4% | 97.1% |
| `v5_messy_8bit` | **GST Saathi v5 (released)** | **94.1%** | 93.3% | 97.1% |

## Rerun on Kaggle

[`kaggle/notebook`](../kaggle/notebook) reruns the base model and the released adapter on the 300 + 211
questions from the released files on Kaggle's T4 GPUs.

| Run on Kaggle T4 | 12 Indian scripts: rate | HSN | right entry found | English/Hinglish: rate | Laptop (card) |
|---|---|---|---|---|---|
| v5 (model version 8, notebook version 3) | 91.0% | 82.6% | 84.3% | 98.6% | 90.7% / 98.6% |
| v3 (model version 7, notebook version 2) | 86.7% | – | 79.0% | 99.5% | 88.7% / 99.1% |
| Base Qwen3.5-2B, same pipeline | 80.7% | 45.2% | 69.7% | 99.1% | 81.0% / – |

8-bit kernels and batching differ between GPUs, so single questions can flip; the totals agree within about
2 points.

Commands: `scripts/eval_v3.py {app_v2|v3pipe} MODEL [ADAPTER] --tag TAG [--english] [--csv FILE]` and
`scripts/eval_frontier.py MODEL`. `script_ok` = the rate line and closing note are in the question's script.
