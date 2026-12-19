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
| GST Saathi v2, answering alone | 40.3% | 8.3% | 21.6% |
| Qwen3.5-2B + entries | 99.1% | 100% | 78.9% |
| GST Saathi v2 + entries | 99.5% | 100% | 96.8% |
| **GST Saathi v7 + entries (the app)** | **99.5%** | **100%** | **98.4%** |

A 2B model can't memorise 1,541 rates, so the app never asks it to: grounding fixes the rate, and the
adaptation makes it answer in the full format with the right HSN (98.4% vs 78.9%). Predictions are in `eval/`.

**Questions in Indian scripts (v3, v5, v7).** The table is in English, so a question typed in Devanagari, Tamil,
Bengali and so on finds its entry only 29% of the time. Since v3 the model writes an English search query first,
then answers from what it finds; v5 adds 11,999 more training questions translated into the 12 languages with
Adaption, and v7 adds questions about bill lines. On 300 held-out questions in 12 languages (translated with Adaption, 25 per language):

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), answering alone | 42.7% | 61.0% | – |
| Qwen 3.5 397B (hosted by Adaption), answering alone | 45.0% | 77.2% | – |
| App before v3 (v2, search on the question as typed) | 46.0% | 31.3% | 28.7% |
| Qwen3.5-2B base, same rewrite → search → answer pipeline | 81.0% | 45.9% | 70.3% |
| GST Saathi v3 | 88.7% | 77.2% | 79.0% |
| GST Saathi v5 (previous release) | 90.7% | 83.4% | 86.0% |
| **GST Saathi v7 (the app)** | **88.7%** | **82.6%** | **83.7%** |

On this set v7 is 2 points below v5 (it fixes 10 of v5's answers and breaks 16); on the English questions it gets
99.5% of rates (v5: 98.6%) and 98.4% of HSN headings. The 2B rows use the app's spelling-tolerant search. Details in `eval/README.md`.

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
| GST Saathi v5 | 94.6% | 93.9% | 97.1% |
| **GST Saathi v7** | **96.1%** | **96.7%** | **97.1%** |

The spelling-tolerant search finds the right entry for 97% of these, so the base model reading the entries gets
the rate too; the adaptation adds the HSN code (96.7% vs 67.2%). The large models, answering from memory, stay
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
| GST Saathi v5 | 88.7% | 76.3% | 78.2% |
| **GST Saathi v7** | **90.6%** | **76.8%** | **79.7%** |

**Checking supplier bills from a photo.** The *Check a bill* page reads a photo of a supplier's bill with the same
Qwen3.5-2B (its own vision encoder; the adapter is switched off while reading, since it was trained on text and with
it on the model stops following the reading format) and checks every line against the rate in force on the bill's
date. We made 120 test bills for this (`scripts/make_bills.py`): every item is a held-out test entry, about a third of
the lines charge a wrong rate (the abolished 12% or 28% slab, the rate before a 2026 change, or another slab), a few
seller GSTINs carry a typo, and the layouts are printed A4 invoices, thermal receipts and billing-app tables, rotated,
blurred and JPEG-compressed like phone photos. In the second set the item names are the ones suppliers print
("CONDENSED MILK 400G TIN", "SS WIRE 1MM 5KG COIL"), written by Adaptive Data from the official descriptions
(`scripts/bill_names.py`) and read by hand against them. Each line is asked about without its pack size and in
normal case; when the adapted model's answer matches no official entry, the same model picks one of the three
closest entries or none, and the app marks that line for a second look. These steps, the questions and the reading
prompt were chosen on bills and item names made from entries outside the test set ([eval/README.md](eval/README.md)).
All systems check the same readings:

| Bills | System | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |
|---|---|---|---|---|---|---|---|
| Official item names | **GST Saathi v7** | 94.0% | 95.1% | 95.8% | 97.9% | 95 of 104 | 0.7% |
|  | GST Saathi v5 (previous release) | 95.5% | 95.1% | 97.7% | 96.9% | 94 of 99 | 2.6% |
|  | Base Qwen3.5-2B, same pipeline | 91.8% | 93.3% | 93.3% | 96.9% | 94 of 109 | 0.0% |
|  | Keyword search, no model | 88.4% | 91.4% | 91.4% | 94.8% | 93 of 111 | 0.0% |
| Supplier-printed names (Adaptive Data) | **GST Saathi v7** | 94.0% | 92.5% | 96.1% | 96.2% | 76 of 85 | 3.7% |
|  | GST Saathi v5 (previous release) | 87.6% | 85.8% | 93.9% | 88.5% | 71 of 84 | 8.6% |
|  | Base Qwen3.5-2B, same pipeline | 93.6% | 92.1% | 92.1% | 94.9% | 78 of 95 | 0.0% |
|  | Keyword search, no model | 88.0% | 87.6% | 87.6% | 92.3% | 77 of 104 | 0.0% |

Over both sets, v7 finds the rate in force on 94.0% of lines against 92.7% for the base model in the same
pipeline and 88.2% for keyword search alone, and raises 18 false flags against 32 and 45. v5, trained before
the bill check, found 91.6%: v7's bill-line training lifts names as suppliers print them from 87.6% to 94.0%, while
on official names v5 was 1.5 points higher (95.5% vs 94.0%).

Reading (the same model, adapter off): every line found on both sets; the GST % read right on 99.3% and 98.1% of
lines, the seller GSTIN exactly on 98.3% of bills, about 31 s a bill on a 4 GB laptop GPU. *Flags that are real*: of
the lines a system calls over- or undercharged, how many are (each wrong flag would be a wrong complaint to the
supplier). Every reading, line and verdict is in `eval/bills/` and in the [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi).

<!-- search update: scripts/search_rank_report.py -->
### Search update, 19 Dec 2026 (same model, better ranking)

The tables above use the earlier search, for every system. Since 19 Dec the app ranks an entry that names the thing asked about ("Portland cement") above one that only mentions it ("Articles of asbestos-cement"), and matches singular with plural. Tuned on training item names only; on 149 separate dev names as suppliers print them, the right entry comes first for 75.8% (was 69.1%) and is among the five the model sees for 91.9% (was 87.2%). The rule for using it, set before any test result: fix at least as many text answers as it breaks, and on the 120 test bills find the rate in force at least as often with no more false flags.

| 120 test bills, 534 lines | Rate in force found | Line verdict right | Wrong rates caught | False flags | Not sure |
|---|---|---|---|---|---|
| **GST Saathi v7** | 94.0% → 95.9% | 93.8% → 95.3% | 97.1% → 97.1% | 18 → 17 | 12 → 4 |
| Base Qwen3.5-2B, same pipeline | 92.7% → 94.8% | 92.7% → 94.6% | 96.0% → 97.1% | 32 → 24 | 0 → 0 |
| Keyword search, no model | 88.2% → 90.8% | 89.5% → 91.6% | 93.7% → 95.4% | 45 → 37 | 0 → 0 |

Better search helps every system, so this is a gain for the app, not evidence for the adapted model: v7 stays ahead of the base model, but by less (false flags 17 against 24, before 18 against 32; rate in force 95.9% against 94.8%, before 94.0% against 92.7%).

| Text questions, rate right | Questions | GST Saathi v7 | Base, same pipeline |
|---|---|---|---|
| 12 Indian scripts | 300 | 88.7% → 89.0% | 81.0% → 81.3% |
| English / Hinglish | 211 | 99.5% → 100.0% | not rerun |
| WhatsApp-style, Hinglish | 205 | 96.1% → 97.1% | 94.1% → 96.1% |
| WhatsApp-style, Indian scripts | 266 | 90.6% → 91.7% | 80.1% → 80.1% |

Over the 982 text questions the new search fixes 15 of v7's answers and breaks 8 (sign test p = 0.21: a small gain that could be chance). The gain is clearest on bills, where names are short. It is not all gains: "Fennel, cumin seeds" is now matched to the wrong entry, and bicycle pumps still rank above bicycles: asked in English the app now answers 5% from the right entry, asked in Bengali it still answers 18% from the pumps. `SEARCH_RANK=v1` restores the earlier search; the benchmark scripts use it by default, so every table above still reproduces.
<!-- /search update -->

**Tried: v6.** v6 added 1,973 WhatsApp-style training rows written by Adaptive Data for goods outside the test
set. Against v5 it got 91.3% vs 90.7% (12 Indian scripts), 99.5% vs 98.6% (English), 97.1% vs
94.6% (WhatsApp-style Hinglish) and 87.2% vs 88.7% (WhatsApp-style in Indian scripts): over all four sets it fixes
23 of v5's answers and breaks 18 (sign test p = 0.53), so v5 stayed released.

**Released: v7.** v7 adds 1,457 training questions about bill lines: Adaptive Data wrote the item names suppliers
print for 879 entries outside the test set (`scripts/bill_names.py --train`), and each became the question the bill
check asks, answered from its official entry (`scripts/build_v7.py`). The rule was written down before its results:
v7 replaces v5 only if, over all 982 text test questions, it fixes at least as many of v5's answers as it breaks,
and on the 120 test bills it finds the rate in force more often without more false flags. Text: it fixes 28 and
breaks 24 (sign test p = 0.68, level). Bills: the rate in force on 502 of 534 lines against 489, with 18 false
flags against 18; the gain is on the supplier-printed names (87.6% → 94.0%). So v7 is the released model; v5 stays
on the `v5` branch of the model repository.

## What's in the app

![Check a bill: a supplier bill read from a photo, three lines overcharged against the rate in force, ₹1,757 to recover by credit note](docs/screenshots/bills.png)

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
| **Check a bill** | Photograph a supplier's bill (or pick a demo bill). The same Qwen3.5-2B reads it with its own vision encoder: seller, GSTIN, invoice number, date, IGST or CGST + SGST, and every item with its HSN, taxable value and GST rate (a printed rate that does not fit the line's tax amount is flagged). You correct anything misread, then every line goes through the adapted model's pipeline and is compared with the rate in force **on the bill's date**: right rate, overcharged or undercharged (with the rupees), rates from the abolished 12% and 28% slabs, a seller GSTIN that fails its check digit, IGST charged within one state, a bill made out to another GSTIN. It drafts the credit-note request to send the supplier (copy, share or WhatsApp; nothing is sent by the app). Results on 120 test bills under *Bill check* above. |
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
# + reading bill photos with the same model: VISION=1 (multimodal class, vision tower in bf16, about 3.2 GB;
#   uses the adapter's multimodal_keys/ folder)
# table-only mode (no model): omit MODEL_ID. GROUNDED=0 makes the model answer without the entries.
# CPU: DEVICE=cpu MERGE_LORA=1 ANSWER_MODE=short (float32, adapter merged, generation stops after the HSN line;
# about 20-40 s an answer on 2 cores; the source line comes from the official entry)
```

Docker (CPU): `docker build -t gst-saathi . && docker run -p 7860:7860 -v saathi-data:/app/data/app gst-saathi`

API: `POST /api/ask {"question"}`, `POST /api/bills/read {"image"}` (a data URL; needs `VISION=1`),
`POST /api/bills/check {"date","seller_gstin","tax_type","lines":[{"description","hsn","taxable","rate"}]}`, `GET /api/rates?q=&rate=&changed=`, `GET /api/rates/{entry_id}`,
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
15. **v7** (released): `scripts/bill_names.py launch --train` / `fetch --train` (Adaptive Data, supplier item names
    for 879 entries outside the test set, 9 credits), `scripts/build_v7.py` (v5 + 1,457 bill-line `grounded` rows,
    26,291 rows), AutoScientist run `4e9c2291-f6a7-4f33-a079-c4f345903b40`; `scripts/compare_runs.py v5 v7` and
    `scripts/bill_report.py` for the release rule.
16. **Search ranking v2** (no retraining): `scripts/search_rank_dev.py` (chosen on training and dev item names),
    `scripts/eval_search_rank.py` (text) and `SEARCH_RANK=v2 scripts/eval_bills.py` (bills). To rebuild the training
    files of steps 1-15 exactly, set `SEARCH_RANK=v1`.

## Limits

Goods only, central notifications as of 17 Dec 2026. Questions in Indian scripts are searched through the
model's English rewrite, so an unusual product name can still miss its entry ("Could not verify"). The right rate depends on exact description and HSN
classification; check borderline cases with a GST practitioner. Not tax advice.

Bill check: the 120 test bills are rendered and then made to look photographed (rotation, blur, JPEG), with printed
text; real phone photos of crumpled, handwritten or carbon-copy bills are harder and were not measured. The reading
is done by the base model (adapter off), so review it before checking. On lines whose official entries differ only
by a condition (packed or loose, up to 350 cc or above), the entry is often picked from the closest ones, and the
app asks the person to check it; when it is still not sure, it shows those entries to choose from. The app drafts
the request to the supplier; nothing is sent from it.
