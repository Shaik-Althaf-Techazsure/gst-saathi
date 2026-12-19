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
| `v5_8bit` | GST Saathi v5 (previous release; `v5` branch): v4's translations + every English row | 90.7% | 83.4% | 86.0% | 98.6% |
| `v6_8bit` | v6 (v5 + 1,973 WhatsApp-style rows by Adaptive Data), not released | 91.3% | 84.6% | 87.0% | 99.5% |
| `v7_8bit` | **GST Saathi v7 (released, as the app runs it)**: v5 + 1,457 bill-line rows (supplier item names by Adaptive Data) | **88.7%** | **82.6%** | **83.7%** | **99.5%** |

## WhatsApp-style questions (`data/processed/test_messy.csv`)

The 211 English test questions rewritten by Adaption's Adaptive Data the way shopkeepers type on WhatsApp
(romanized Hinglish, typos, shorthand; `scripts/messy_test.py`); 205 kept the product. Gold answers come from
the table. Same search, 8-bit, greedy. On 18 Dec one rewrite was found to contain its own answer ("Q: … | A: GST:
28% …"); the parser now drops anything after the question, that question was replaced by its clean rewrite, and
every system was re-run (the earlier numbers were up to 1 point higher for the two large models).

| Tag | Setup | Rate | HSN | Right entry found |
|---|---|---|---|---|
| `frontier_gemma-4-31b-it_messy` | Gemma 4 31B hosted by Adaption, closed-book | 48.8% | 55.6% | – |
| `frontier_qwen3.5-397b_messy` | Qwen 3.5 397B hosted by Adaption, closed-book | 45.9% | 75.0% | – |
| `base_messy_8bit` | base 2B, rewrite → search → answer | 94.1% | 67.2% | 97.1% |
| `v3f_messy_8bit` | GST Saathi v3 | 94.1% | 95.0% | 97.1% |
| `v5_messy_8bit` | GST Saathi v5 (previous release) | 94.6% | 93.9% | 97.1% |
| `v6_messy_8bit` | v6, not released | 97.1% | 96.7% | 97.1% |
| `v7_messy_8bit` | **GST Saathi v7 (released)** | **96.1%** | **96.7%** | 97.1% |

## WhatsApp-style questions in Indian scripts (`data/processed/test_messy_native.csv`)

The 300 Indian-script questions above, rewritten by Adaptive Data with a Blueprint that keeps each question's
language and script (`scripts/messy_test.py launch native`). A rewrite was dropped when it was no longer in an
Indian script, added any number the original did not have (digits in Indian scripts included), or kept only some
of the original's rate options: Adaptive Data sometimes answered the question ("… GST 5% आहे.") instead of
rewriting it. 266 of 300 remain, 19–24 per language.

| Tag | Setup | Rate | HSN | Right entry found |
|---|---|---|---|---|
| `frontier_gemma-4-31b-it_messynat` | Gemma 4 31B hosted by Adaption, closed-book | 44.4% | 51.8% | – |
| `frontier_qwen3.5-397b_messynat` | Qwen 3.5 397B hosted by Adaption, closed-book | 47.7% | 68.4% | – |
| `base_messynat_8bit` | base 2B, rewrite → search → answer | 80.1% | 45.6% | 67.3% |
| `v5_messynat_8bit` | GST Saathi v5 (previous release) | 88.7% | 76.3% | 78.2% |
| `v6_messynat_8bit` | v6, not released | 87.2% | 75.4% | 76.7% |
| `v7_messynat_8bit` | **GST Saathi v7 (released)** | **90.6%** | **76.8%** | **79.7%** |

Against v5 over the four sets (982 questions; `scripts/compare_runs.py v5 v6`, `v5 v7`): v6 fixes 23 answers and
breaks 18 (exact sign test p = 0.53); v7 fixes 28 and breaks 24 (p = 0.68). v7 was released under a rule written
down before its results: at least as many fixes as breaks here, and on the 120 test bills the rate in force found
more often without more false flags (below: 502 of 534 lines against 489, 18 false flags against 18).

## Checking supplier bills from a photo (`eval/bills/`)

`scripts/eval_bills.py TAG` runs the app's own code on every bill photo in `data/bills` (or `--bills
data/bills_printed`): `app/billcheck.py read_bill` reads it (the reading prompt, then IGST or CGST + SGST as a short
second question; the adapter is switched off while reading), the lines read are matched to the answer key, and each
line goes through `check_line` (the line as a question, `verify`, the rate in force on the bill's date from
`crm.rate_on`).

- *Lines read*: answer-key lines found in the reading (description similarity at least 0.5).
- *Rate in force found*: the rate the check ends with equals the law on the bill's date.
- *Line verdict right*: right rate / overcharged / undercharged agrees with the answer key; *not sure* and lines
  not read count as wrong.
- *Wrong rates caught*: lines charged a wrong rate that were called over- or undercharged. *False alarms*: lines
  charged the right rate that were called wrong (a wrong complaint to the supplier).
- *Not sure*: no official entry could be confirmed for the line; the app shows it for the person to look up.

The app answers questions and checks bill lines with the same multimodal load (`VISION=1`) it uses to read photos,
while the text benchmark above loads the text-only class. Run with the multimodal load on the 211 English questions
(`eval/v3/v7_vision_8bit.jsonl`), v7 gives the same answer text on 206 and the right rate on 211 (text load: 210),
so the text results hold for the bill check.

`--read-from TAG` reuses another run's readings, so every system checks the same readings; `--oracle` uses the
answer key's lines (no reading); `--check table` checks with keyword search alone (the search's top entry, no
model). Each run writes `reads.jsonl` (the model's raw reading), `lines.jsonl` (every line with its answer and
verdict), `bills.jsonl` and `summary.json`; `scripts/bill_report.py` prints the tables below.

Chosen on data outside the test set, never on the test bills:

- The question for a line ("What is the GST rate on {item} (HSN {code})?") and asking once more without the HSN
  when no entry matched: 150 lines made from entries outside the test set (`scripts/bill_wording_dev.py`,
  `wording_dev.json`). Wordings with the HSN code got 136 of 150 rates right, the same question without it 133;
  asking again without it when no entry matched, 137 and no line left unanswered.
- `verify` also accepts the one entry among those the search found that has the rate and HSN the model stated
  (3104 has fertilisers at 5% and "not to be used as fertilisers" at 18%, and the search ranks the 18% entry
  first). On the 511 recorded text-benchmark answers of v5 this confirms 26 answers that were left unconfirmed, 23
  of them right.
- The reading prompt: 21 bills made from entries outside the test set (`data/bills_dev`, `scripts/bill_prompt_dev.py`,
  `prompt_dev.json`). Without quantity and unit price the model sometimes copied the unit price as the line's taxable
  value (and the GST of one unit with it): taxable value right on 79 of 93 lines; with them, and quantity x
  price as a cross-check, 92 of 93 (GST % right 92 vs 91, HSN 86 vs 89, all lines found by both;
  29 vs 35 s a bill). Asked in the same pass, IGST or CGST + SGST came back as the tax amount, so it is asked
  separately (21 of 21 right).
- Item names as suppliers print them: 60 lines from entries outside the test set, in capitals with a pack size
  ("NAVIGATIONAL COMPASS 1 NOS"; `scripts/bill_case_dev.py`, `case_dev.json`). Asked as printed, the adapted model
  said no entry matched on 43 and got 16 rates right; in normal case with the pack size still on, 46 and 14; in
  normal case without the pack size, 2 and 56. So the app asks about the item without the trailing pack size and,
  when the name is all capitals, in normal case (abbreviations of up to three letters such as SS or PVC stay). On
  the first test set (official names) this changes none of the questions.
- Item names written the way suppliers print them, for 150 entries outside the test set, by Adaptive Data with the
  same instructions as the test names (`scripts/bill_names.py --dev`, 149 kept; `scripts/bill_names_dev.py`,
  `names_dev.json`), each through the app's whole line check on 10 Dec 2026. As printed, the adapted model got 33
  rates in force right and was not sure on 115; with the clean-up above, 78 and 64 (7 wrong). Most of its "none of
  these entries" answers came with the right entry among those it was given, so when the answer matches no entry
  the app now asks the same model which of the three closest entries the item is, or none ("+ pick"): 136 right,
  5 not sure, 8 wrong. Asked with the adapter off, 139, 0 and 10; the adapter stays on (fewer wrong flags). A line
  matched this way is marked in the app ("picked from the three closest entries: check it").
- A parser bug, found by looking at wrong lines in a test run (not a tuning choice): when the model left out a column
  it had nothing for (the GST amount on a receipt that prints none, or the HSN) or wrote "50 x 20.75" in one cell,
  the reading was mapped by column count, so the quantity became the taxable value and the unit price the rate.
  Rows are now mapped by content (the cell with % is the rate, quantity x price = taxable value decides the numbers;
  `billcheck.item_row`). On the 21 dev bills both parsers give the same result (`parse_dev.json`: the model never
  left a column out there); on the saved readings of the first test set it changes 7 of 279 lines, each from an
  impossible rate (1,037.5%) to the one printed. On receipts the model also copied the totals block (TAXABLE, CGST,
  SGST, TOTAL) as item rows; rows named like that are dropped (dev bills: 105 rows read for 93 lines before, 93
  after; first test set: 279 before, 267 after). Neither changes a score, since only the answer key's lines are
  scored, but in the app those rows showed as lines. Every bill run below was made again with both.

Results (`REL=v7 scripts/bill_report.py`; the same readings for every system on each set):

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

Reading (GST Saathi's model, adapter off while reading):

| Bills | Lines read | GST % read right | HSN read right | Taxable value right | Seller GSTIN exact | Date exact | IGST or CGST+SGST | Seconds a bill |
|---|---|---|---|---|---|---|---|---|
| Official item names | 100.0% | 99.3% | 98.3% | 99.3% | 98.3% | 100.0% | 100.0% | 31 |
| Supplier-printed names (Adaptive Data) | 100.0% | 98.1% | 93.3% | 98.9% | 98.3% | 100.0% | 100.0% | 32 |

Lines typed in instead of read (no reading errors):

| System | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |
|---|---|---|---|---|---|---|
| **GST Saathi v7** | 94.0% | 95.9% | 96.6% | 99.0% | 95 of 103 | 0.7% |
| GST Saathi v5 (previous release) | 95.5% | 95.9% | 98.5% | 97.9% | 94 of 98 | 2.6% |
| Base Qwen3.5-2B, same pipeline | 92.5% | 94.8% | 94.8% | 99.0% | 95 of 108 | 0.0% |
| Keyword search, no model | 89.1% | 92.9% | 92.9% | 96.9% | 94 of 110 | 0.0% |

Official item names: 60 bills, 267 lines, 96 charged a wrong rate; bills with a wrong rate caught 98.0%, clean bills passed 80.0%; excess GST found on overcharged lines ₹59,602 of ₹61,732 (claimed on lines wrongly flagged: ₹271); GSTIN typos caught 5/5, false flags 1/55; 5.1 s a line; by layout a4 94.4%, plain 94.5%, thermal 96.5%

Supplier-printed names (Adaptive Data): 60 bills, 267 lines, 78 charged a wrong rate; bills with a wrong rate caught 95.9%, clean bills passed 100.0%; excess GST found on overcharged lines ₹1,24,036 of ₹1,24,054 (claimed on lines wrongly flagged: ₹1,609); GSTIN typos caught 6/6, false flags 1/54; 4.7 s a line; by layout a4 94.6%, plain 91.1%, thermal 91.8%

Official item names, read: GST Saathi not sure on 2 lines; the right entry is among the three it shows on 0
Official item names, typed in: GST Saathi not sure on 2 lines; the right entry is among the three it shows on 0
Supplier-printed names, read: GST Saathi not sure on 10 lines; the right entry is among the three it shows on 1
Official item names, read: 0 lines matched by GST Saathi's pick among the three closest entries; rate in force right on 0, line verdict right on 0
Supplier-printed names (Adaptive Data), read: 5 lines matched by GST Saathi's pick among the three closest entries; rate in force right on 4, line verdict right on 4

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

## Rerun on Kaggle

[`kaggle/notebook`](../kaggle/notebook) reruns the base model and the released adapter on the 300 + 211
questions from the released files on Kaggle's T4 GPUs. [`kaggle/notebook_full`](../kaggle/notebook_full)
([on Kaggle](https://www.kaggle.com/code/techazsure/gst-saathi-full-benchmark-every-question)) runs every test
question: all 2,529 in Indian scripts, the 211 English ones and both WhatsApp-style sets (3,211).

| Run on Kaggle T4 | 12 Indian scripts: rate | HSN | right entry found | English/Hinglish: rate | Laptop (card) |
|---|---|---|---|---|---|
| v7 (model version 10, notebook version 4) | 88.7% | 80.3% | 83.3% | 100.0% | 88.7% / 99.5% |
| v5 (model version 8, notebook version 3) | 91.0% | 82.6% | 84.3% | 98.6% | 90.7% / 98.6% |
| v3 (model version 7, notebook version 2) | 86.7% | – | 79.0% | 99.5% | 88.7% / 99.1% |
| Base Qwen3.5-2B, same pipeline | 80.7% | 45.2% | 69.7% | 99.1% | 81.0% / – |

8-bit kernels and batching differ between GPUs, so single questions can flip; the totals agree within about
2 points.

Every test question, v7 (full-benchmark notebook version 2, model version 10; summaries in [`kaggle_full_v7/`](kaggle_full_v7)):

| Set (Kaggle T4, v7) | Questions | Adapted: rate | HSN | right entry found | Base, same pipeline: rate | HSN |
|---|---|---|---|---|---|---|
| 12 Indian scripts, every question | 2,529 | **89.2%** | 83.0% | 85.3% | 77.6% | 45.9% |
| English / Hinglish | 211 | 99.5% | 98.4% | 100% | 99.5% | 53.0% |
| WhatsApp-style, Hinglish | 205 | **96.1%** | 97.2% | 97.1% | 94.1% | 75.0% |
| WhatsApp-style, Indian scripts | 266 | **89.5%** | 78.9% | 80.5% | 81.6% | 45.6% |

Over all 3,211 questions v7 is right on 2,901 (90.3%) and v5 on 2,918 (90.9%): on text the two are within a
point (v7 lower on the 2,529 Indian-script questions, higher on WhatsApp-style Hinglish). v7 was released for the bill
check (above), not for text.

Every test question, v5 (full-benchmark notebook, model version 9 = v5; summaries in [`kaggle_full/`](kaggle_full)):

| Set (Kaggle T4, v5) | Questions | Adapted: rate | HSN | right entry found | Base, same pipeline: rate | HSN |
|---|---|---|---|---|---|---|
| 12 Indian scripts, every question | 2,529 | **90.0%** | 83.5% | 85.1% | 77.6% | 45.9% |
| English / Hinglish | 211 | 99.1% | 98.4% | 100% | 99.5% | 53.0% |
| WhatsApp-style, Hinglish | 205 | 94.6% | 94.4% | 97.1% | 94.1% | 75.0% |
| WhatsApp-style, Indian scripts | 266 | **89.8%** | 77.6% | 79.3% | 81.6% | 45.6% |

On all 2,529 Indian-script questions the adapted model is right on 12.4 points more than the base model with the
same search and prompts, and gives the right HSN code almost twice as often. The 25-per-language sample in the
card (90.7%) is within a point of the full set (90.0%). In English the base model already gets the rate from the
entries in its prompt (99.5% vs 99.1%, one question apart) but cites the right HSN code half as often.

Bill check on Kaggle's T4 ([try-it notebook](https://www.kaggle.com/code/techazsure/gst-saathi-try-it-ask-and-check-a-bill),
model version 10 = v7, the 60 bills with supplier-printed names), two runs: rate in force found 94.4% and 93.6%
(laptop 94.0%), line verdict right 93.3% and 92.1% (92.5%), wrong rates caught 96.2% both times (96.2%), false alarms
5.3% and 5.8% (4.8%), GSTIN typos caught 6/6 with 0 of 54 false flags (1 of 54); reading takes 113 s a bill on the T4
against 32 s on the laptop GPU. The second run (notebook version 2) came after the Indian-script search fix, which no
bill line goes through (none is written in an Indian script): the two runs differ by GPU run-to-run variation alone.
In that run the Ask section searches "Ghee" for the Hindi question (5%, right entry) and "Tractor tyre re-working" for
the Tamil one (5%); the Bengali bicycle question lands on bicycle pumps (18%, wrong: bicycles are 5%), which the
notebook shows by naming the entry each answer relied on.

Third run (notebook version 3, the search of 19 Dec, `SEARCH_RANK=v2`), same 60 bills, 267 lines: rate in force found
97.4% (laptop 97.0%), line verdict right 95.9% (95.1%), wrong rates caught 97.4% (96.2%), 8 false flags (7), not sure
on 1 line (4), GSTIN typos caught 6/6 with 0 of 54 false flags (1 of 54). Keyword search on the same readings: 92.1%
(92.1%) and 18 false flags (19). In the Ask section the cement question now answers from the Portland cement entry and
the Tamil question from "Retreaded tractor tyres"; the Bengali bicycle question still lands on bicycle pumps (18%,
wrong: bicycles are 5%).

Commands: `scripts/eval_v3.py {app_v2|v3pipe} MODEL [ADAPTER] --tag TAG [--english] [--csv FILE]` and
`scripts/eval_frontier.py MODEL`. `script_ok` = the rate line and closing note are in the question's script.
