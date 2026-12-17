# GST Saathi

**India's GST rates on goods, as in force on 17 Dec 2026, asked in your language and verified against the
official notifications.** Built for the Adaption *Adaptive Intelligence Challenge*.

India overhauled GST on 22 Sep 2025 (GST 2.0) and has kept changing it: tobacco and biris on 1 Feb 2026,
drinks tariff codes on 1 May 2026, retreaded tractor tyres, seaweed fertilisers and psyllium seeds on
1 Nov 2026. General models frozen before those dates answer with old rates. GST Saathi is a Qwen3.5-2B
adapted to the current schedule with Adaption's Adaptive Data and AutoScientist, wrapped in an app that
double-checks every answer against the official table.

## What's in the app

| Tab | What it does |
|---|---|
| **Ask** | Type or speak (7 Indian languages) a question like "Amul ghee pe GST kitna hai?". The model answers; the app verifies the rate against the official entry and shows **Verified**, **Official table says X%** (the model was overruled) or **Could not verify**. Copy or share on WhatsApp. |
| **Browse rates** | Search all 1,541 official entries by product or HSN, filter by rate or "changed in 2026". |
| **What changed** | Timeline of every rate change since GST 2.0, by notification and date. |
| **Calculator** | Taxable value, CGST/SGST or IGST and invoice total, before or including GST. |

## Run it

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
# with the adapted model on a GPU (4-bit fits in 4 GB)
MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b LOAD_4BIT=1 \
  .venv/bin/python -m uvicorn app.main:app --port 8000
# table-only mode (no model): omit MODEL_ID
```

Docker (CPU): `docker build -t gst-saathi . && docker run -p 7860:7860 gst-saathi`

API: `POST /api/ask {"question"}`, `GET /api/rates?q=&rate=&changed=`, `GET /api/rates/{entry_id}`,
`GET /api/changes`, `POST /api/calc {"amount","rate","inclusive","supply"}`, `GET /api/meta`, `GET /health`.
Interactive docs at `/docs`. Tests: `.venv/bin/python -m pytest tests`.

## How the model was built

1. `scripts/build_table.py`: parses Notifications 9/2025 (rate schedules) and 10/2025 (exemptions) and
   applies 19/2025, 01/2026, 02/2026 and 03/2026 into `data/processed/rate_table.csv` (1,541 entries, each
   with schedule, serial number, notification and start date).
2. `scripts/build_dataset.py`: generates every training answer from the table (so each label traces to a
   notification) and a 211-question held-out test set phrased with different templates.
3. `scripts/pipeline.py` / `scripts/adapt_job.py`: Adaption **Adaptive Data** with a **Blueprint** (answer
   format, never change a rate/HSN/notification, shopkeeper-style Hinglish questions, no evasion help) and
   translation into Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati; every adapted answer is re-checked
   against the table. **Visualize** was used to explore the rate distribution.
4. **AutoScientist** trains a LoRA on Qwen/Qwen3.5-2B (`pipeline.py train`).
5. `scripts/evaluate.py`: base vs adapted on the held-out set (rate accuracy, 2026-change accuracy, HSN).
6. `scripts/make_card.py` + `scripts/publish.py`: model card and release to Hugging Face and Kaggle.

## Limits

Goods only, central notifications as of 17 Dec 2026. The right rate depends on exact description and HSN
classification; check borderline cases with a GST practitioner. Not tax advice.
