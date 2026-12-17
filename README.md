# GST Saathi

[![tests](https://github.com/Shaik-Althaf-Techazsure/gst-saathi/actions/workflows/ci.yml/badge.svg)](https://github.com/Shaik-Althaf-Techazsure/gst-saathi/actions/workflows/ci.yml)

**India's GST rates on goods, as in force on 17 Dec 2026, asked in your language and verified against the
official notifications.** Built for the Adaption *Adaptive Intelligence Challenge*.

India overhauled GST on 22 Sep 2025 (GST 2.0) and has kept changing it: tobacco and biris on 1 Feb 2026,
drinks tariff codes on 1 May 2026, retreaded tractor tyres, seaweed fertilisers and psyllium seeds on
1 Nov 2026. General models frozen before those dates answer with old rates. GST Saathi finds the closest
entries in the official rate table, has a Qwen3.5-2B adapted with Adaption's Adaptive Data and AutoScientist
answer from them, then double-checks the answer against the table. Questions can be typed or spoken in English,
Hinglish or 12 Indian languages in their own scripts.

- Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) ·
  [Kaggle](https://www.kaggle.com/models/techazsure/gst-saathi)
- Data: [TechAZsure/gst-rates-india-2026](https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026) ·
  [Kaggle](https://www.kaggle.com/datasets/techazsure/gst-rates-india-2026)
- Every benchmark answer, next to the base model and two large models: [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi)
  (Hugging Face Space, runs in the browser)
- Rerun the benchmark on Kaggle's GPUs from the released files: [Kaggle notebook](https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark),
  or all 3,211 test questions: [full benchmark](https://www.kaggle.com/code/techazsure/gst-saathi-full-benchmark-every-question)

![A Tamil question about retreaded tractor tyres: verified 5% from Notification 02/2026, with the rate line in Tamil](docs/screenshots/ask_tamil.png)

## Results

211 held-out questions, phrased differently from training, covering every rate and every 2026 change
(8-bit, greedy). "+ entries" = the 5 official entries the app's search finds are in the prompt.

| Setup | Correct GST rate | Changed in 2026 | Correct HSN heading |
|---|---|---|---|
| Qwen3.5-2B, answering alone | 37.0% | 20.8% | 16.8% |
| GST Saathi, answering alone | 40.3% | 8.3% | 21.6% |
| Qwen3.5-2B + entries | 99.1% | 100% | 78.9% |
| **GST Saathi + entries (the app)** | **99.5%** | **100%** | **96.8%** |

A 2B model can't memorise 1,541 rates, so the app never asks it to: grounding fixes the rate, and the
adaptation makes it answer in the full format with the right HSN (96.8% vs 78.9%). Predictions are in `eval/`.

**Questions in Indian scripts (v3, v5).** The table is in English, so a question typed in Devanagari, Tamil,
Bengali and so on finds its entry only 29% of the time. Since v3 the model writes an English search query first,
then answers from what it finds; v5 adds 11,999 more training questions translated into the 12 languages with
Adaption. On 300 held-out questions in 12 languages (translated with Adaption, 25 per language):

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), answering alone | 42.7% | 61.0% | – |
| Qwen 3.5 397B (hosted by Adaption), answering alone | 45.0% | 77.2% | – |
| App before v3 (v2, search on the question as typed) | 46.0% | 31.3% | 28.7% |
| Qwen3.5-2B base, same rewrite → search → answer pipeline | 81.0% | 45.9% | 70.3% |
| GST Saathi v3 (previous release) | 88.7% | 77.2% | 79.0% |
| **GST Saathi v5 (the app)** | **90.7%** | **83.4%** | **86.0%** |

On the English questions v5 gets 98.6% of rates (v3: 99.1%, one question more) and 98.4% of HSN headings. Both 2B rows use the app's
spelling-tolerant search. Details in `eval/README.md`.

**WhatsApp-style questions.** Adaption's Adaptive Data rewrote the 211 held-out English questions the way
shopkeepers type them, under a Blueprint: romanized Hinglish, typos, shorthand ("bhai wood pulp jo
mechanical n chemical mix karke banta h uspe gst kitna lagega? bill me kya rate dalu pls batao"). 205 rewrites kept the product; the official answer is unchanged
(`data/processed/test_messy.csv`, `scripts/messy_test.py`):

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B, answering alone | 48.8% | 55.6% | – |
| Qwen 3.5 397B, answering alone | 45.9% | 75.0% | – |
| Qwen3.5-2B base, same pipeline | 94.1% | 67.2% | 97.1% |
| GST Saathi v3 | 94.1% | 95.0% | 97.1% |
| **GST Saathi v5** | **94.6%** | **93.9%** | **97.1%** |

The spelling-tolerant search finds the right entry for 97% of these, so the base model reading the entries gets
the rate too; the adaptation adds the HSN code (93.9% vs 67.2%). The large models, answering from memory, stay
below 50%.

**WhatsApp-style, in Indian scripts.** The same Blueprint, told to keep each question's language and script,
rewrote the 300 Indian-script questions above. Rewrites that left the script, added a number the original did not
have, or kept only some of its rate options were dropped (Adaptive Data sometimes answered instead of rewriting);
266 remain, 19–24 per language (`data/processed/test_messy_native.csv`):

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B, answering alone | 44.4% | 51.8% | – |
| Qwen 3.5 397B, answering alone | 47.7% | 68.4% | – |
| Qwen3.5-2B base, same pipeline | 80.1% | 45.6% | 67.3% |
| **GST Saathi v5** | **88.7%** | **76.3%** | **78.2%** |

**Tried: v6.** v6 added 1,973 WhatsApp-style training rows written by Adaptive Data for goods outside the test
set. Against v5 it got 91.3% vs 90.7% (12 Indian scripts), 99.5% vs 98.6% (English), 97.1% vs
94.6% (WhatsApp-style Hinglish) and 87.2% vs 88.7% (WhatsApp-style in Indian scripts): over all four sets it fixes
23 of v5's answers and breaks 18 (sign test p = 0.53), so v5 stays released.

## What's in the app

| Invoice audit after a rate change | Compliance dashboard |
|---|---|
| ![Rate audit on an invoice that charged 18% after the tyre rate fell to 5%](docs/screenshots/invoices_6.png) | ![Dashboard with sales, GST collected and the compliance center](docs/screenshots/dashboard.png) |
| **Products linked to official entries** | **What changed since GST 2.0** |
| ![Products page with in-sync and rate-changed statuses](docs/screenshots/products.png) | ![Timeline of 2026 notifications](docs/screenshots/changes.png) |

![Importing an item list: 16 items checked against the law, 12 carry the wrong rate today](docs/screenshots/import.png)

![GSTR-1 for November 2026 from the demo invoices: two tyre invoices flagged for charging 18% after the rate fell to 5%](docs/screenshots/returns.png)

GST Saathi is a GST workspace for a small trader: the adapted model answers questions, and every rate
in the catalog and on every invoice is tied to an entry of the official notifications. It opens on a
fictional demo business (Saathi Traders, Nashik) with customers, products and invoices; **Settings →
Reset** restores it, and the business profile can be replaced with your own.

| Page | What it does |
|---|---|
| **Dashboard** | Sales and GST collected this month (vs last month), outstanding receivables, a 6-month GST chart, sales by GST slab, and a **compliance center**: products whose saved rate no longer matches the law (one click to update), issued invoices that charged the wrong rate for their date (with the GST over- or undercharged), unlinked products, and the 2026 notifications that touch your catalog. |
| **Ask Saathi** | Chat in English, Hinglish or 12 Indian languages, typed or spoken. For a question in an Indian script the model first writes an English search query (shown under the answer). The search tolerates spelling variants of Indian product names (agarwati/agarbatti, nadavaram/nadaswaram), and the verified rate is also shown in the user's language (12 languages, numbers taken from the official entry). The app finds the 5 closest official entries, the model answers from them, and the app checks the rate against the matching entry: **Verified** (the source line is taken from the entry), **Corrected by the official table** or **Couldn't verify**. Add the item to your catalog, calculate, copy or share on WhatsApp. Mark an answer **Right**, or report it **Wrong** and pick the right official entry: those reports become training data for the next model (see *Answer reports* below). |
| **Invoices** | GST tax invoices: the rate of each line comes from the product's official entry *as in force on the invoice date* (tyres sold on 31 Oct 2026 are 18%, on 1 Nov 5%), intra-state CGST + SGST or inter-state IGST from the customer's state, live totals, financial-year numbering, HSN summary, amount in words, print/PDF and WhatsApp. Issued invoices are audited against the law. |
| **Customers** | GSTIN check (format and check digit) that fills in the state; billed and outstanding per customer. |
| **Products** | Each product linked to its official entry (search by name or HSN); status *In sync*, *Rate changed* or *Not mapped*. |
| **Import items** | Paste or upload the item list from Tally, Vyapar, Busy or Excel (CSV; columns recognised by name). Every item is linked to its official entry (the item's HSN decides the heading, the name the entry within it; sizes are ignored; entries that exclude the item, like "Cheese, other than paneer", are pushed down), and its current GST rate is compared with the law: wrong rates are flagged with the GST over- or undercharged per unit. Import the checked items in one click. |
| **GST returns** | GSTR-1 for any month from your issued and paid invoices: 4A B2B (per buyer and invoice), 5 B2C large (inter-state sales to unregistered buyers above ₹1 lakh), 7 B2C small (by place of supply and rate), 12 HSN summary (B2B and B2C, with UQC units) and 13 documents issued (cancelled invoices counted). Download the JSON in the GST offline tool's layout, or each table as a CSV with the Excel template's columns. Before you file, invoices whose rate differs from the law on the invoice date are flagged, along with invalid GSTINs, lines without an HSN code and drafts left out. |
| **Rate explorer, What changed, Calculator** | All 1,541 entries with filters; the timeline of every change since GST 2.0, with your catalog's items highlighted; CGST/SGST/IGST split. |

## Answer reports: the model learns from its users

Every answer on Ask Saathi can be marked right, or reported wrong with the right official entry picked from the
table. **Settings → Answer reports** lists them. A report with an entry becomes training rows in the model's own
format: the entries the app's search finds for that exact question, with the right one among them, and the answer
generated from the official entry. A report can never put a wrong rate into training, and the free-text comment is
never used as an answer. Reported questions in an Indian script also train the English search query.

```bash
.venv/bin/python -I scripts/feedback_to_adaption.py export   # data/processed/feedback_rows.jsonl
.venv/bin/python -I scripts/feedback_to_adaption.py upload   # ... uploaded to Adaption as a dataset
.venv/bin/python -I scripts/feedback_to_adaption.py adapt    # ... and Adaptive Data writes 3 more phrasings of each
```

The rows join the next build's training set, as `scripts/build_v6.py` does with the WhatsApp-style questions.

## Running it for a business

| | |
|---|---|
| **Sign-in** | Off on your own machine. For a hosted workspace set `SAATHI_PASSWORD_HASH` (print one with `python -m app.auth 'your password'`). Sessions are signed HttpOnly cookies (SameSite=Lax, Secure over HTTPS, `SESSION_DAYS`, default 14), ended for everyone when the password changes; 5 failed attempts per IP per 5 minutes. |
| **Your data** | One SQLite file at `$DATA_DIR/saathi.db`. **Settings → Download backup** saves a consistent copy (SQLite online backup); put it back in `DATA_DIR` to restore or move. In Docker keep it on a volume: `-v saathi-data:/app/data/app`. |
| **On a phone** | Open the app in Chrome or Safari and choose *Add to Home screen* (or *Install app*): it opens full screen with its own icon and shortcuts to Ask Saathi, New invoice and GST returns. Only the app's own files are kept on the phone; invoices, customers and answers always come from the server and are never cached. |
| **Security** | Content-Security-Policy with scripts from the app only, `nosniff`, same-origin referrers, `no-store` on every API response, rate limits on questions (`ASK_LIMIT_PER_MIN`) and sign-in. |
| **Checks** | GitHub Actions on every push: the tests (rates, invoices, rate audit, GSTR-1, answer reports, sign-in), the UI scripts, and the Docker build. `requirements-app.txt` pins the web app (enough for table-only mode); `requirements-model.txt` adds the model. |

## Run it

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
# adapted model on a small GPU (8-bit, about 3 GB)
MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b LOAD_8BIT=1 \
  .venv/bin/python -m uvicorn app.main:app --port 8000
# table-only mode (no model): omit MODEL_ID. GROUNDED=0 makes the model answer without the entries.
# CPU: DEVICE=cpu MERGE_LORA=1 ANSWER_MODE=short (float32, adapter merged, generation stops after the HSN line;
# about 20-40 s an answer on 2 cores; the source line comes from the official entry)
```

Docker (CPU): `docker build -t gst-saathi . && docker run -p 7860:7860 -v saathi-data:/app/data/app gst-saathi`

API: `POST /api/ask {"question"}`, `GET /api/rates?q=&rate=&changed=`, `GET /api/rates/{entry_id}`,
`GET /api/changes`, `POST /api/calc {"amount","rate","inclusive","supply"}`, `GET /api/meta`, `GET /health`;
workspace: `/api/dashboard`, `/api/business`, `/api/customers`, `/api/products` (+ `/{id}/sync`, `/import/check`, `/import`),
`/api/invoices` (+ `/preview`), `/api/gstin/{gstin}`, `/api/search`, `/api/activity`, `/api/demo/reset`;
returns: `GET /api/gstr1?period=YYYY-MM`, `/api/gstr1/periods`, `/api/gstr1/download?period=&fmt=json|b2b|b2cl|b2cs|hsn_b2b|hsn_b2c|docs`;
answer reports: `POST /api/feedback`, `GET /api/feedback`, `GET /api/feedback/export`; `GET /api/backup`;
sign-in: `GET /api/session`, `POST /api/login`, `POST /api/logout`.
The workspace is stored in SQLite at `$DATA_DIR/saathi.db` (default `data/app/`).
Interactive docs at `/docs`. Tests: `.venv/bin/python -m pytest tests`.

## How the model was built

1. `scripts/build_table.py`: parses Notifications 9/2025 (rate schedules) and 10/2025 (exemptions) and
   applies 19/2025, 01/2026, 02/2026 and 03/2026 into `data/processed/rate_table.csv` (1,541 entries, each
   with schedule, serial number, notification and start date).
2. `scripts/build_dataset.py`: generates every seed answer from the table (so each label traces to a
   notification) and a 211-question held-out test set phrased with different templates.
3. `scripts/pipeline.py upload` + `scripts/adapt_job.py`: Adaption **Adaptive Data** with a **Blueprint**
   (answer format, never change a rate/HSN/notification, shopkeeper-style Hinglish questions, no evasion help)
   and translation into Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati.
4. `scripts/train_v2.py`: keeps an adapted answer only if its rate, HSN and cited notification numbers match
   the table (otherwise the table answer is used with Adaption's question), then trains with
   **AutoScientist** (LoRA on Qwen/Qwen3.5-2B; 11,925 rows, 2,799 of them from Adaption; win rate 90.5%).
5. `scripts/remap_adapter.py`: AutoScientist trains Qwen3.5 as the multimodal model; this renames the LoRA
   keys for `AutoModelForCausalLM` (otherwise PEFT silently loads none of them).
6. `scripts/evaluate.py [--rag] [--8bit]`: base vs adapted, alone and with the entries.
7. `scripts/make_card.py` + `scripts/publish.py`: model and dataset cards, release to Hugging Face and Kaggle.

**v3: questions in 12 Indian scripts.** The official table is in English, so keyword search almost never finds
the right entry for a question typed in Devanagari, Tamil, Bengali and so on. v3 teaches the model to write
the goods as an English search query first, then answer from the entries found, in the user's language.

8. `scripts/v3_data.py`: Adaption **translate** turns the 211 test questions into 12 languages (2,529 questions),
   the multilingual benchmark. `scripts/v3_translate_train.py` adds 1,200 training pairs in Kannada,
   Malayalam, Punjabi, Odia, Assamese and Urdu through Gemma 4 31B hosted by Adaption, keeping a pair only if
   every rate, HSN and notification number survived.
9. `scripts/build_v3.py`: two tasks in the app's exact prompt format: `rewrite` (question → English search
   query, the entry's own description) and `grounded` (5 searched entries + question → verified answer in the
   question's language). 11,264 rows.
10. `scripts/train_v3.py`: **AutoScientist** LoRA on Qwen/Qwen3.5-2B. `scripts/get_checkpoint.py v3`
    downloads, unpacks and remaps it.
11. `scripts/eval_v3.py` (app before v3, base model and v3 on the same 300 multilingual + 211 English
    questions) and `scripts/eval_frontier.py` (Gemma 4 31B and Qwen 3.5 397B hosted by Adaption, closed-book).
12. **v5**: Adaption **translate** turned 1,000 more training questions into all 12 languages (11,999
    questions, 120 credits); `scripts/build_v4.py` (`OUTV=v5`) adds them to v3's data as `rewrite` rows and 150
    per language as `grounded` rows, keeping every English row (24,834 rows). AutoScientist run
    `c87cf72f-e596-44b1-a96f-8a2057513ce1`.
13. `scripts/messy_test.py`: Adaptive Data rewrites the English test questions WhatsApp-style (the third test
    set). `scripts/make_explorer.py` builds the [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi);
    `kaggle/make_notebook.py` the Kaggle notebook that reruns the benchmark. `scripts/messy_test.py launch native`
    does the same for the Indian-script questions (the fourth set).
14. Tried, not released: **v6**. `scripts/messy_test.py launch train` has Adaptive Data rewrite 2,000 English
    training questions (goods outside the test set) WhatsApp-style; `scripts/build_v6.py` adds each as a `grounded`
    row answered from the official entry (26,807 rows). AutoScientist run `22ebe781-c92b-461d-8092-bd0163ec021a`.

## Limits

Goods only, central notifications as of 17 Dec 2026. Questions in Indian scripts are searched through the
model's English rewrite, so an unusual product name can still miss its entry ("Could not verify"). The right rate depends on exact description and HSN
classification; check borderline cases with a GST practitioner. Not tax advice.
