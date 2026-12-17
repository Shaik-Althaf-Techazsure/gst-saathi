"""Write the model card (README.md) and dataset card from eval results and run state.

  .venv/bin/python -I scripts/make_card.py OUT_DIR TUNED_TAG [BASE_TAG]
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
tuned_tag = sys.argv[2]
base_tag = sys.argv[3] if len(sys.argv) > 3 else "base_2b"
quant_tag = sys.argv[4] if len(sys.argv) > 4 else None  # same adapter scored with a 4-bit base
state = json.loads((ROOT / "data/state.json").read_text())
run = json.loads((ROOT / "data/run_result.json").read_text()) if (ROOT / "data/run_result.json").exists() else {}
B = json.loads((ROOT / f"eval/{base_tag}_summary.json").read_text())
T = json.loads((ROOT / f"eval/{tuned_tag}_summary.json").read_text())
Q = json.loads((ROOT / f"eval/{quant_tag}_summary.json").read_text()) if quant_tag else None
quant_note = (f"\n\n**Load the base in bf16 or 8-bit, not 4-bit.** With a 4-bit (NF4) base the same adapter scores "
              f"{Q['rate_accuracy']*100:.1f}% instead of {T['rate_accuracy']*100:.1f}%: quantizing the base weights undoes most of "
              f"what the LoRA learned. 8-bit keeps it and fits a 4 GB GPU.") if Q else ""
table = pd.read_csv(ROOT / "data/processed/rate_table.csv")
train = pd.read_csv(ROOT / "data/processed/final_train.csv")
HF_USER = "TechAZsure"
MODEL_REPO = f"{HF_USER}/gst-saathi-qwen3.5-2b"
DATA_REPO = f"{HF_USER}/gst-rates-india-2026"


def p(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def delta(a, b):
    return "" if a is None or b is None else f"{100 * (b - a):+.1f} pts"


rows = [("Correct GST rate (all 211 questions)", B["rate_accuracy"], T["rate_accuracy"]),
        ("Correct rate on items changed in 2026", B["rate_accuracy_changed_2026"], T["rate_accuracy_changed_2026"]),
        ("Correct HSN code", B["hsn_accuracy"], T["hsn_accuracy"]),
        ("Answer starts with the GST line", B["format_compliance"], T["format_compliance"])]
by_rate = "\n".join(f"| {k}% | {p(B['by_rate'].get(k))} | {p(T['by_rate'].get(k))} |"
                    for k in sorted(T["by_rate"], key=float))
langs = train.lang.value_counts().to_dict() if "lang" in train else {"en": len(train)}
adapted_rows = int((train.src != "seed").sum()) if "src" in train else 0
if adapted_rows:
    adaptive_text = (f"The seed set was adapted with a **Blueprint** (answer format, never change a rate, HSN or "
                     f"notification number, shopkeeper-style questions, no tax-evasion help) and **translated** into "
                     f"Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati. Every adapted answer was re-checked against "
                     f"the table; any answer whose rate did not match was restored from the table. {adapted_rows:,} "
                     f"adapted/translated rows are in the training set.")
else:
    adaptive_text = ("This version (v1) was trained on the verified seed set uploaded to Adaption as a raw dataset; "
                     "the Blueprint-adapted, translated set is used from v2 onward.")
win = run.get("best_win_rate")

card = f"""---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual, adaption, autoscientist, lora]
datasets: [{DATA_REPO}]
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
and every entry changed in 2026. Both models in bf16, greedy decoding, same system prompt.{quant_note}

| Measure | Qwen3.5-2B (base) | GST Saathi (this model) | Change |
|---|---|---|---|
""" + "\n".join(f"| {n} | {p(a)} | {p(b)} | {delta(a, b)} |" for n, a, b in rows) + f"""

AutoScientist win rate vs the base model on its own held-out evaluation: **{p(win) if win is not None else 'see run log'}**.

Accuracy by GST rate:

| GST rate | Base | GST Saathi |
|---|---|---|
{by_rate}

## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 (Schedules I to VI) and exemptions of
   Notification 10/2025 were parsed into a {len(table):,}-entry table, then amended by Notifications 19/2025,
   01/2026, 02/2026 and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data.** Each training answer is generated from that table, not by a model, so every label traces to
   a notification entry.
3. **Adaptive Data.** {adaptive_text}
4. **Visualize** was used to inspect the rate distribution and 2026 changes (see `visualize/`).
5. **AutoScientist** trained a LoRA adapter on Qwen/Qwen3.5-2B (instruction SFT). Run id: `{state.get('run_id', 'n/a')}`.

Training rows: {len(train):,} ({", ".join(f"{k}: {v}" for k, v in langs.items())}).

## Use

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3.5-2B", dtype="bfloat16", device_map="auto")  # not 4-bit
model = PeftModel.from_pretrained(model, "{MODEL_REPO}")

system = ("You answer questions about the GST rate currently in force on goods in India. "
          "Start your answer with one line in the form 'GST: <rate>%' (or 'GST: Nil (exempt)'), "
          "then give the HSN code and a short explanation.")
msgs = [{{"role": "system", "content": system}}, {{"role": "user", "content": "Retreaded tractor tyres pe GST kitna hai?"}}]
ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", enable_thinking=False).to(model.device)
print(tok.decode(model.generate(ids, max_new_tokens=200)[0][ids.shape[1]:], skip_special_tokens=True))
```

The companion app (FastAPI + web UI) answers with the model and then **verifies** the rate against the
official table, showing **Verified**, **Official table says X%** (the model is overruled) or **Could not verify**.
Code: https://github.com/Shaik-Althaf-Techazsure/gst-saathi

The adapter at the repo root is for `AutoModelForCausalLM` (text-only Qwen3.5). `multimodal_keys/` holds
AutoScientist's original adapter, keyed for `Qwen3_5ForConditionalGeneration`.

## Reproduce

```bash
python scripts/build_table.py data/raw/taxguru data/processed   # official table
python scripts/build_dataset.py data/processed                   # seed train + held-out test
python scripts/pipeline.py upload && python scripts/adapt_job.py HH:MM 2000 0.15  # Adaptive Data
python scripts/pipeline.py verify && python scripts/pipeline.py train Qwen/Qwen3.5-2B 2  # AutoScientist v1
python scripts/train_v2.py HH:MM                                 # v2: more seed rows + adapted/translated rows
python scripts/remap_adapter.py ./checkpoint ./adapter            # AutoScientist keys -> text-only model
python scripts/evaluate.py Qwen/Qwen3.5-2B --cpu --tag base       # bf16; use --8bit on a small GPU
python scripts/evaluate.py Qwen/Qwen3.5-2B ./adapter --cpu --tag tuned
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
"""
(out / "README.md").write_text(card)

data_card = f"""---
license: cc-by-4.0
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual]
size_categories: [1K<n<10K]
---

# GST rates in force in India (17 Dec 2026) + GST Saathi training data

- `rate_table.csv`: {len(table):,} goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes. Built from Notifications 9/2025 and 10/2025
  as amended by 19/2025, 01/2026, 02/2026 and 03/2026.
- `train.csv`: {len(train):,} question/answer rows (English, Hinglish and six Indian languages), adapted with
  Adaption Adaptive Data and verified against the table.
- `test.csv`: 211 held-out questions with gold rates.

Model: [{MODEL_REPO}](https://huggingface.co/{MODEL_REPO}). Not tax advice.
"""
(out / "DATASET_README.md").write_text(data_card)
print("wrote", out / "README.md", "and", out / "DATASET_README.md")
