"""Write the model card (README.md) and dataset card from eval results and run state.

  .venv/bin/python -I scripts/make_card.py OUT_DIR
"""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.rag import SYSTEM_RAG  # noqa: E402

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
state = json.loads((ROOT / "data/state.json").read_text())
run1 = json.loads((ROOT / "data/run_result_v1.json").read_text())
run2 = json.loads((ROOT / "data/run_result_v2.json").read_text())
table = pd.read_csv(ROOT / "data/processed/rate_table.csv", dtype=str)
train = pd.read_csv(ROOT / "data/processed/final_train_v2b.csv")
test = pd.read_csv(ROOT / "data/processed/test.csv", dtype={"hsn": str})
HF_USER = "TechAZsure"
MODEL_REPO = f"{HF_USER}/gst-saathi-qwen3.5-2b"
DATA_REPO = f"{HF_USER}/gst-rates-india-2026"
GITHUB = "https://github.com/Shaik-Althaf-Techazsure/gst-saathi"
SETUPS = [("Qwen3.5-2B (base), answering alone", "base_2b_8bit"),
          ("GST Saathi, answering alone", "tuned_v2_8bit"),
          ("Qwen3.5-2B (base) + 5 official entries", "base_2b_rag_8bit"),
          ("**GST Saathi + 5 official entries (how the app uses it)**", "tuned_v2_rag_8bit")]


def score(tag):
    pr = pd.read_json(ROOT / f"eval/{tag}_predictions.jsonl", lines=True)
    pr = pr.merge(test[["prompt", "hsn"]], on="prompt", how="left")
    has_hsn = pr.hsn.notna() & (pr.hsn.astype(str).str.strip() != "")
    return dict(rate=pr.correct.mean(), changed=pr[pr.changed].correct.mean(), hsn=pr[has_hsn].hsn_ok.mean(),
                n_hsn=int(has_hsn.sum()))


def p(x):
    return f"{100 * x:.1f}%"


S = {tag: score(tag) for _, tag in SETUPS}
rows = "\n".join(f"| {name} | {p(S[t]['rate'])} | {p(S[t]['changed'])} | {p(S[t]['hsn'])} |" for name, t in SETUPS)
b, t, bg, tg = (S[tag] for _, tag in SETUPS)
langs = train.lang.value_counts().to_dict()
n_adapt = int((train.src == "adaption").sum())
n_seed = int((train.src == "seed").sum())
lang_names = {"en": "English/Hinglish", "hi": "Hindi", "ta": "Tamil", "bn": "Bengali", "mr": "Marathi",
              "te": "Telugu", "gu": "Gujarati"}
lang_txt = ", ".join(f"{lang_names.get(k, k)} {v:,}" for k, v in langs.items())
vis = ROOT / "docs/visualize"
vis_line = ("4. **Visualize** was used to inspect the rate distribution and the 2026 changes (screenshots in "
            "`visualize/`).\n" if vis.exists() and any(vis.iterdir()) else "")
n = 5 if vis_line else 4

card = f"""---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual, rag, adaption, autoscientist, lora]
datasets: [{DATA_REPO}]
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

Held-out test set: {len(test)} questions phrased differently from every training question, covering every GST
rate and every entry changed in 2026. All four setups use the same 8-bit base weights and greedy decoding.
"5 official entries" means the prompt contains the 5 entries the app's search (BM25 over the
{len(table):,}-entry table, `app/rag.py`) finds for the question.

| Setup | Correct GST rate | Rate on items changed in 2026 | Correct HSN heading |
|---|---|---|---|
{rows}

- **A 2B model can't memorise {len(table):,} rates.** Answering alone, adaptation moves rate accuracy only from
  {p(b['rate'])} to {p(t['rate'])}; neither model is fit to answer alone.
- **Grounded in the official entries, it is right {p(tg['rate'])} of the time**, against {p(b['rate'])} for the
  base model answering alone.
- **What adaptation adds on top of the entries:** the right HSN heading is given {p(tg['hsn'])} of the time vs
  {p(bg['hsn'])} for the base model, because GST Saathi always answers in the full format (rate split, HSN,
  entry, notification) it was trained on, while the base model often leaves the HSN out.
- AutoScientist win rate vs the base model on its own evaluation: **{p(run2['best_win_rate'])}** (v1: {p(run1['best_win_rate'])}).

HSN heading = the first 4 digits of the entry's HSN appear in the answer, over the {b['n_hsn']} test items whose entry has an HSN code ({int(test.changed.sum())} items changed in 2026). Every prediction is in `eval/`.

## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 (Schedules I to VI) and the exemptions of
   Notification 10/2025 were parsed into a {len(table):,}-entry table, then amended by Notifications 19/2025,
   01/2026, 02/2026 and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data.** Every seed answer is generated from that table, not by a model, so each label traces to a
   notification entry ({n_seed:,} rows, up to 6 phrasings per entry, English and Hinglish).
3. **Adaptive Data.** 2,000 seed rows were adapted with a **Blueprint** (exact answer format, never change a
   rate, HSN or notification number, shopkeeper-style questions, no tax-evasion help) and 316 rows each were
   **translated** into Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati. Every adapted answer was then checked
   against the table: it was kept only if its rate, HSN and the notification numbers it cites all match, and
   otherwise replaced by the table answer (most English rewrites cited the pre-2025 Notification 1/2017 and were
   replaced; their rewritten questions were kept). {n_adapt:,} Adaption rows are in the training set.
{vis_line}{n}. **AutoScientist** trained the LoRA adapter on Qwen/Qwen3.5-2B (instruction SFT, LoRA r=16 on all
   attention and MLP projections, 3 epochs, lr 2e-4). Run id: `{state.get('run_v2b_id', 'n/a')}`.

Training rows: {len(train):,} ({lang_txt}).

Versions: **v1** trained on 4,008 seed rows (win rate {p(run1['best_win_rate'])}); **v2** (this release) on
{len(train):,} rows including the Adaption data (win rate {p(run2['best_win_rate'])}).

## Use

```python
import pandas as pd, torch
from huggingface_hub import hf_hub_download
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = AutoModelForCausalLM.from_pretrained("Qwen/Qwen3.5-2B", dtype=torch.bfloat16, device_map="auto")
model = PeftModel.from_pretrained(model, "{MODEL_REPO}")

# The app finds the 5 closest entries with BM25 (app/rag.py in the GitHub repo); here one entry by hand.
t = pd.read_csv(hf_hub_download("{DATA_REPO}", "rate_table.csv", repo_type="dataset"), dtype=str)
e = t[t.entry_id == "02/2026/I/272A"].iloc[0]
entries = (f"Official entries:\\n[1] {{e.description}} | HSN: {{e.hsn}} | GST: {{float(e.gst_rate):g}}% | "
           f"Schedule {{e.schedule}}, S. No. {{e.sno}}, Notification No. {{e.source}}, in force from {{e.effective_from}}")
system = {SYSTEM_RAG!r}
msgs = [{{"role": "system", "content": system}},
        {{"role": "user", "content": entries + "\\n\\nQuestion: Retreaded tractor tyres pe GST kitna hai?"}}]
enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True,
                              enable_thinking=False).to(model.device)
out = model.generate(**enc, max_new_tokens=160, do_sample=False)
print(tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True))
```

The companion app (FastAPI + web UI, voice input in 7 languages) does the search, asks the model, then
**verifies** the answer against the table, showing **Verified**, **Official table says X%** (the model is
overruled) or **Could not verify**. Code, Dockerfile and tests: {GITHUB}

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
"""
(out / "README.md").write_text(card)

data_card = f"""---
license: cc-by-4.0
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual]
size_categories: [10K<n<100K]
---

# GST rates in force in India (17 Dec 2026) + GST Saathi training data

- `rate_table.csv`: {len(table):,} goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes. Built from Notifications 9/2025 and 10/2025
  as amended by 19/2025, 01/2026, 02/2026 and 03/2026.
- `train.csv`: {len(train):,} question/answer rows ({lang_txt}). Columns: `prompt`, `completion`, `entry_id`
  (the table entry the answer comes from), `src` (`seed` = generated from the table, `adaption` = rewritten or
  translated with Adaption Adaptive Data) and `lang`. Every answer was checked against the table: its rate,
  HSN and cited notification numbers match the entry.
- `test.csv`: {len(test)} held-out questions with gold rate, HSN and entry, phrased differently from training.

Rate mix of the table: {", ".join(f"{('Nil' if float(k) == 0 else f'{float(k):g}%')} {v}" for k, v in table.gst_rate.astype(float).value_counts().sort_index().items())}.

Model: [{MODEL_REPO}](https://huggingface.co/{MODEL_REPO}) · Code: {GITHUB}. Not tax advice.
"""
(out / "DATASET_README.md").write_text(data_card)
print("wrote", out / "README.md", "and", out / "DATASET_README.md")
print({tag: {k: round(v, 4) for k, v in s.items()} for tag, s in S.items()})
