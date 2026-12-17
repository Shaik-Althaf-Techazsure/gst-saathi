---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual, rag, adaption, autoscientist, lora]
datasets: [TechAZsure/gst-rates-india-2026]
pipeline_tag: text-generation
---

# GST Saathi: Qwen3.5-2B adapted to India's current GST rates

**GST Saathi** answers "what is the GST on X?" the way Indian shopkeepers, traders and accountants actually
ask it (English, Hinglish and six Indian languages), using the rates **in force on 17 December 2026**.

India's GST was overhauled on **22 September 2025** (Notification 9/2025-Central Tax (Rate)) and has kept
changing since: tobacco and biris were restructured on 1 Feb 2026, drinks tariff codes on 1 May 2026, and
retreaded tractor tyres, seaweed-based fertilisers and psyllium seeds on **1 Nov 2026**. A general model
frozen before those dates cannot know them. GST Saathi reads the closest entries of the official rate table
and answers from them, in the shopkeeper's words, with the rate split, HSN code and notification. It was
adapted with [Adaption](https://adaptionlabs.ai)'s Adaptive Data and AutoScientist.

## Results

Held-out test set: 211 questions phrased differently from every training question, covering every GST
rate and every entry changed in 2026. All four setups use the same 8-bit base weights and greedy decoding.
"5 official entries" means the prompt contains the 5 entries the app's search (BM25 over the
1,541-entry table, `app/rag.py`) finds for the question.

| Setup | Correct GST rate | Rate on items changed in 2026 | Correct HSN heading |
|---|---|---|---|
| Qwen3.5-2B (base), answering alone | 37.0% | 20.8% | 16.8% |
| GST Saathi, answering alone | 40.3% | 8.3% | 21.6% |
| Qwen3.5-2B (base) + 5 official entries | 99.1% | 100.0% | 78.9% |
| **GST Saathi + 5 official entries (how the app uses it)** | 99.5% | 100.0% | 96.8% |

- **A 2B model can't memorise 1,541 rates.** Answering alone, adaptation moves rate accuracy only from
  37.0% to 40.3%; neither model is fit to answer alone.
- **Grounded in the official entries, it is right 99.5% of the time**, against 37.0% for the
  base model answering alone.
- **What adaptation adds on top of the entries:** the right HSN heading is given 96.8% of the time vs
  78.9% for the base model, because GST Saathi always answers in the full format (rate split, HSN,
  entry, notification) it was trained on, while the base model often leaves the HSN out.
- AutoScientist win rate vs the base model on its own evaluation: **90.5%** (v1: 80.8%).

HSN heading = the first 4 digits of the entry's HSN appear in the answer, over the 190 test items whose entry has an HSN code (24 items changed in 2026). Every prediction is in `eval/`.

## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 (Schedules I to VI) and the exemptions of
   Notification 10/2025 were parsed into a 1,541-entry table, then amended by Notifications 19/2025,
   01/2026, 02/2026 and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data.** Every seed answer is generated from that table, not by a model, so each label traces to a
   notification entry (9,126 rows, up to 6 phrasings per entry, English and Hinglish).
3. **Adaptive Data.** 2,000 seed rows were adapted with a **Blueprint** (exact answer format, never change a
   rate, HSN or notification number, shopkeeper-style questions, no tax-evasion help) and 316 rows each were
   **translated** into Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati. Every adapted answer was then checked
   against the table: it was kept only if its rate, HSN and the notification numbers it cites all match, and
   otherwise replaced by the table answer (most English rewrites cited the pre-2025 Notification 1/2017 and were
   replaced; their rewritten questions were kept). 2,799 Adaption rows are in the training set.
4. **AutoScientist** trained the LoRA adapter on Qwen/Qwen3.5-2B (instruction SFT, LoRA r=16 on all
   attention and MLP projections, 3 epochs, lr 2e-4). Run id: `18345fba-e1a2-4dec-affa-db51ad4b405c`.

Training rows: 11,925 (English/Hinglish 10,035, Gujarati 316, Marathi 316, Tamil 316, Telugu 315, Bengali 314, Hindi 313).

Versions: **v1** trained on 4,008 seed rows (win rate 80.8%); **v2** (this release) on
11,925 rows including the Adaption data (win rate 90.5%).

## Use

```python
import pandas as pd, torch
from huggingface_hub import hf_hub_download
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3.5-2B", dtype=torch.bfloat16, device_map="auto")
model = PeftModel.from_pretrained(model, "TechAZsure/gst-saathi-qwen3.5-2b")

# The app finds the 5 closest entries with BM25 (app/rag.py in the GitHub repo); here one entry by hand.
t = pd.read_csv(hf_hub_download("TechAZsure/gst-rates-india-2026", "rate_table.csv", repo_type="dataset"), dtype=str)
e = t[t.entry_id == "02/2026/I/272A"].iloc[0]
entries = (f"Official entries:\n[1] {e.description} | HSN: {e.hsn} | GST: {float(e.gst_rate):g}% | "
           f"Schedule {e.schedule}, S. No. {e.sno}, Notification No. {e.source}, in force from {e.effective_from}")
system = "You answer questions about the GST rate currently in force on goods in India. You are given the closest entries from the official rate notifications. Pick the entry that matches the goods in the question and answer only from it. Start your answer with one line in the form 'GST: <rate>% (CGST <x>% + SGST <x>% within a state; IGST <rate>% for inter-state supply)' or 'GST: Nil (exempt)', then give the HSN code, the entry and its source. If none of the entries matches, say so."
msgs = [{"role": "system", "content": system},
        {"role": "user", "content": entries + "\n\nQuestion: Retreaded tractor tyres pe GST kitna hai?"}]
enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True,
                              enable_thinking=False).to(model.device)
out = model.generate(**enc, max_new_tokens=160, do_sample=False)
print(tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True))
```

The companion app (FastAPI + web UI, voice input in 7 languages) does the search, asks the model, then
**verifies** the answer against the table, showing **Verified**, **Official table says X%** (the model is
overruled) or **Could not verify**. Code, Dockerfile and tests: https://github.com/Shaik-Althaf-Techazsure/gst-saathi

The adapter at the repo root is for `AutoModelForCausalLM` (text-only Qwen3.5). `multimodal_keys/` holds
AutoScientist's original adapter, keyed for `Qwen3_5ForConditionalGeneration`. It runs in bf16 or 8-bit
(about 3 GB of GPU memory).

## Reproduce

```bash
python scripts/build_table.py data/raw/taxguru data/processed   # official table
python scripts/build_dataset.py data/processed                   # seed train + held-out test
python scripts/pipeline.py upload && python scripts/adapt_job.py HH:MM 2000 0.15  # Adaptive Data + translation
python scripts/train_v2.py HH:MM v2b                             # verify Adaption rows, train with AutoScientist
python scripts/remap_adapter.py ./checkpoint ./adapter            # AutoScientist keys -> text-only model
python scripts/evaluate.py Qwen/Qwen3.5-2B ./adapter --8bit --rag --tag tuned_rag   # drop ./adapter for base,
python scripts/evaluate.py Qwen/Qwen3.5-2B ./adapter --8bit --tag tuned              # drop --rag for "alone"
```

## Limitations

- Use it **with the official entries** (as the app does). Answering alone it is wrong more often than right.
- Covers **goods** only (not services), central notifications as of 17 Dec 2026.
- The app's search matches Latin-script text (English, Hinglish, Hindi words like isabgol or beej). Questions
  typed in Indian scripts get a model answer but the search may not find entries, so the app marks them
  "Could not verify".
- The test questions are new phrasings of items in the table, so they measure recall of the current schedule,
  not classification of goods the table does not list. Generic entries ("other goods of chapter X") are hard
  to match from a product name; check borderline cases with a GST practitioner.
- Not tax advice.

## Sources

Notifications 9/2025, 10/2025, 19/2025-Central Tax (Rate) and 01/2026, 02/2026, 03/2026-Central Tax (Rate),
Ministry of Finance, Government of India (text as published).
