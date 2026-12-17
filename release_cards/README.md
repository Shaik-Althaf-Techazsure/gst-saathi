---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual, adaption, autoscientist, lora]
datasets: [TechAZsure/gst-rates-india-2026]
pipeline_tag: text-generation
---

# GST Saathi: Qwen3.5-2B adapted to India's current GST rates

**GST Saathi** answers "what is the GST on X?" the way Indian shopkeepers, traders and accountants actually
ask it (English, Hinglish and six Indian languages), using the rates **in force on 17 December 2026**.

India's GST was overhauled on **22 September 2025** (Notification 9/2025-Central Tax (Rate)) and has kept
changing since: tobacco and biris were restructured on 1 Feb 2026, drinks tariff codes on 1 May 2026, and
retreaded tractor tyres, seaweed-based fertilisers and psyllium seeds on **1 Nov 2026**. A general model
frozen before those dates cannot know them. This model was adapted to them with
[Adaption](https://adaptionlabs.ai)'s Adaptive Data and AutoScientist, and can be re-adapted in an
afternoon when the GST Council changes rates again.

## Results

Held-out test set: 211 questions phrased differently from every training question, covering all GST rates
and every entry changed in 2026. Greedy decoding, same system prompt for both models.

| Measure | Qwen3.5-2B (base) | GST Saathi (this model) | Change |
|---|---|---|---|
| Correct GST rate (all 211 questions) | 29.4% | 46.0% | +16.6 pts |
| Correct rate on items changed in 2026 | 16.7% | 20.8% | +4.2 pts |
| Correct HSN code | 39.7% | 30.4% | -9.4 pts |
| Answer starts with the GST line | 100.0% | 100.0% | +0.0 pts |

AutoScientist win rate vs the base model on its own held-out evaluation: **80.8%**.

Accuracy by GST rate:

| GST rate | Base | GST Saathi |
|---|---|---|
| 0.0% | 11.6% | 34.9% |
| 0.25% | 0.0% | 0.0% |
| 1.5% | 0.0% | 0.0% |
| 3.0% | 0.0% | 0.0% |
| 5.0% | 0.0% | 15.6% |
| 18.0% | 71.2% | 90.0% |
| 40.0% | 0.0% | 0.0% |

## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 (Schedules I to VI) and exemptions of
   Notification 10/2025 were parsed into a 1,541-entry table, then amended by Notifications 19/2025,
   01/2026, 02/2026 and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data.** Each training answer is generated from that table, not by a model, so every label traces to
   a notification entry.
3. **Adaptive Data.** This version (v1) was trained on the verified seed set uploaded to Adaption as a raw dataset; the Blueprint-adapted, translated set is used from v2 onward.
4. **Visualize** was used to inspect the rate distribution and 2026 changes (see `visualize/`).
5. **AutoScientist** trained a LoRA adapter on Qwen/Qwen3.5-2B (instruction SFT). Run id: `10b46b35-f985-4f33-9f83-b98afa69684b`.

Training rows: 4,008 (en: 4008).

## Use

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3.5-2B", dtype="auto", device_map="auto")
model = PeftModel.from_pretrained(model, "TechAZsure/gst-saathi-qwen3.5-2b")

system = ("You answer questions about the GST rate currently in force on goods in India. "
          "Start your answer with one line in the form 'GST: <rate>%' (or 'GST: Nil (exempt)'), "
          "then give the HSN code and a short explanation.")
msgs = [{"role": "system", "content": system}, {"role": "user", "content": "Retreaded tractor tyres pe GST kitna hai?"}]
ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", enable_thinking=False).to(model.device)
print(tok.decode(model.generate(ids, max_new_tokens=200)[0][ids.shape[1]:], skip_special_tokens=True))
```

The companion app (FastAPI + web UI) answers with the model and then **verifies** the rate against the
official table, showing "Verified against Notification ..." or "Check this". Code: see the GitHub repo.

## Reproduce

```bash
python scripts/build_table.py data/raw/taxguru data/processed   # official table
python scripts/build_dataset.py data/processed                   # seed train + held-out test
python scripts/pipeline.py upload && python scripts/adapt_job.py HH:MM 2000 0.15  # Adaptive Data
python scripts/pipeline.py verify && python scripts/pipeline.py train Qwen/Qwen3.5-2B 2  # AutoScientist
python scripts/evaluate.py Qwen/Qwen3.5-2B --4bit --tag base
python scripts/evaluate.py Qwen/Qwen3.5-2B ./adapter --4bit --tag tuned
```

## Limitations

- Covers **goods** only (not services), central notifications as of 17 Dec 2026.
- The right rate depends on exact description and HSN classification; generic entries ("other goods of
  chapter X") are hard to match from a product name. Check borderline cases with a GST practitioner.
- The test questions are new phrasings of items that are in the table, so the score measures recall of the
  current schedule, not classification of goods the table does not list.
- Not tax advice.

## Sources

Notifications 9/2025, 10/2025, 19/2025-Central Tax (Rate) and 01/2026, 02/2026, 03/2026-Central Tax (Rate),
Ministry of Finance, Government of India (text as published).
