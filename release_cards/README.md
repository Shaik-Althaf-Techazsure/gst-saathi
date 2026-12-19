---
license: apache-2.0
base_model: Qwen/Qwen3.5-2B
library_name: peft
language: [en, hi, bn, mr, te, ta, gu, kn, ml, pa, or, as, ur]
tags: [gst, india, tax, finance, multilingual, indic, rag, adaption, autoscientist, lora]
datasets: [TechAZsure/gst-rates-india-2026]
pipeline_tag: text-generation
---

# GST Saathi v7: India's current GST rates, asked in 13 languages, on a 2B model

**GST Saathi** answers "what is the GST on X?" the way Indian shopkeepers, traders and accountants ask it, in
English, Hinglish and **12 Indian languages in their own scripts** (Hindi, Bengali, Marathi, Telugu, Tamil,
Gujarati, Kannada, Malayalam, Punjabi, Odia, Assamese, Urdu), using the rates **in force on 17 December 2026**,
with the CGST/SGST/IGST split, HSN code and the notification it comes from.

India's GST was overhauled on **22 September 2025** (Notification 9/2025-Central Tax (Rate)) and has kept
changing: tobacco and biris on 1 Feb 2026, drinks tariff codes on 1 May 2026, retreaded tractor tyres,
seaweed fertilisers and psyllium seeds on **1 Nov 2026**. General models answer from memory and get roughly
half of the current rates wrong, even at 31B or 397B parameters (below). GST Saathi answers from the official
entries instead, and was adapted for that with [Adaption](https://adaptionlabs.ai)'s Adaptive Data and
AutoScientist.

**New in v7:** a **Check a bill** page (photo → every line checked against the rate in force on the bill's date →
credit-note request), with a new 120-bill benchmark, and training questions about bill lines whose item names
Adaptive Data wrote the way suppliers print them. On those names v7 finds the rate in force on 94.0% of lines
(v5: 87.6%); details and the release rule under *Results*.


**Try and check it:** [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi) (every benchmark answer
next to the base model and two large models, plus the official table, in your browser) ·
[try it on a free Kaggle GPU: ask, and check a bill](https://www.kaggle.com/code/techazsure/gst-saathi-try-it-ask-and-check-a-bill) ·
[rerun the benchmark on Kaggle GPUs](https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark) ·
[app and code](https://github.com/Shaik-Althaf-Techazsure/gst-saathi) · [dataset](https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026)

![A Tamil question about retreaded tractor tyres: verified 5% from Notification 02/2026, with the rate line in Tamil](screenshots/ask_tamil.png)

| Check a supplier's bill from a photo | Invoice audit after a rate change |
|---|---|
| ![A supplier bill read from a photo, each line checked against the rate in force](screenshots/bills.png) | ![Invoice audit](screenshots/invoices_6.png) |

### What the app does with it

The model runs inside a GST workspace for small traders ([code](https://github.com/Shaik-Althaf-Techazsure/gst-saathi)), on a 4 GB laptop GPU:

- **Ask Saathi** in 13 languages, typed or spoken. Every rate is checked against the official entry before it
  is shown. A **Wrong?** button lets the user pick the right entry; each report becomes training rows in this
  model's format, ready to send back to Adaptive Data and AutoScientist (`scripts/feedback_to_adaption.py`).
- **Check a bill** from a photo: the same model reads the supplier's bill, every line is checked against the
  rate in force on the bill's date, and the credit-note request is drafted (results below).
- **Item import** from Tally or Excel: each product is matched to its entry and flagged when it carries a rate
  that is no longer in force.
- **Invoices** taxed at the rate in force on the invoice date, with an audit that catches over- and
  under-charging after a rate change.
- **GSTR-1** for a month, built from the invoices: B2B, B2CL, B2CS, the HSN summary split B2B/B2C, and the
  documents table, as GST-portal JSON and CSV, with warnings for invoices that need a credit or debit note.
- Runs as one Docker container: optional password sign-in, one-click SQLite backup, installable on a phone,
  security headers, tests in CI.

## What v3 fixes

The official rate table is in English. A question typed or spoken in Devanagari, Tamil, Bengali or any other
Indian script shares almost no words with it, so keyword search finds the right entry only
**28.7%** of the time and the model is left answering from memory. v3 teaches the 2B model a
first step: **write the goods as a short English search query**, then answer from the entries that query finds,
**in the language of the question**.

The app's search also tolerates spelling variants of Indian product names (agarwati / agarbatti, nadavaram /
nadaswaram, shankarjang / sankarjang): a word the table does not contain is matched to the closest table words
after normalising common transliteration differences. And whatever language the model answers in, the app shows
the verified rate in the user's own language (12 languages; the numbers come from the official entry, never from
the model).

## Results: 2,529 held-out questions in 12 Indian languages (new benchmark)

![Correct GST rate on 300 questions in 12 Indian scripts](results.png)

The 211 held-out test questions were translated into 12 languages with Adaption's translate
(2,529 questions, released in the dataset). Scored on 25 per language (300 questions, same
sample for every setup), 8-bit, greedy. "Right entry found" = the correct entry is among the 5 the model sees.
"Answer in the user's script" = the rate line and the closing note are written in the script of the question
(the HSN code, the official entry text and the notification stay exactly as published). The two hosted models
answer closed-book, asked for one fixed line ("GST: x% | HSN: code") per question; they cannot see the entries.

| Setup | Correct GST rate | Correct HSN heading | Right entry found | Answer in the user's script |
|---|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | 42.7% | 61.0% | – | – (fixed English format) |
| Qwen 3.5 397B (hosted by Adaption), alone | 45.0% | 77.2% | – | – (fixed English format) |
| App before v3: GST Saathi v2 + search on the question as typed | 46.0% | 31.3% | 28.7% | 0.3% |
| Qwen3.5-2B (base) + v3 pipeline (its own rewrite, search, answer) | 81.0% | 45.9% | 70.3% | 0.7% |
| GST Saathi v5 + v3 pipeline (previous release) | 90.7% | 83.4% | 86.0% | 34.0% |
| **GST Saathi v7 + v3 pipeline, spelling-tolerant search (the app)** | 88.7% | 82.6% | 83.7% | 38.7% |

- **v7 vs the app before it: 46.0% → 88.7% correct rates** on questions in Indian scripts,
  because the right entry is now found 83.7% of the time instead of 28.7%.
- **v7 vs the base model running the same pipeline: 81.0% → 88.7%.** The base model's
  own rewrites find the right entry 70.3% of the time; adaptation is what makes the pipeline work.
- **v7 vs v5, the previous release: 90.7% → 88.7% correct rates, HSN heading
  83.4% → 82.6%, right entry found 86.0% → 83.7%.** v7 adds training questions about
  bill lines, item names written the way suppliers print them; on this set it fixes 10 of v5's answers and breaks 16,
  and it is ahead on the other three sets and on the bills (below).
- Large general models answering alone stay near half: Gemma 4 31B 42.7%,
  Qwen 3.5 397B 45.0%.

Correct rate by language (25 questions each):

| Language | App before v3 | GST Saathi v5 (previous release) | GST Saathi v7 (the app) |
|---|---|---|---|
| Assamese | 32.0% | 80.0% | 80.0% |
| Bengali | 48.0% | 96.0% | 96.0% |
| Gujarati | 48.0% | 100.0% | 92.0% |
| Hindi | 60.0% | 96.0% | 92.0% |
| Kannada | 64.0% | 84.0% | 84.0% |
| Malayalam | 52.0% | 88.0% | 88.0% |
| Marathi | 44.0% | 96.0% | 96.0% |
| Odia | 32.0% | 84.0% | 88.0% |
| Punjabi | 32.0% | 96.0% | 92.0% |
| Tamil | 36.0% | 84.0% | 84.0% |
| Telugu | 56.0% | 84.0% | 80.0% |
| Urdu | 48.0% | 100.0% | 92.0% |

## Results: 211 held-out questions in English and Hinglish

| Setup | Correct GST rate | Rate on items changed in 2026 | Correct HSN heading |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | 50.7% | 25.0% | 62.2% |
| Qwen 3.5 397B (hosted by Adaption), alone | 51.2% | 25.0% | 86.5% |
| Qwen3.5-2B (base), alone | 37.0% | 20.8% | 16.8% |
| GST Saathi v2, alone | 40.3% | 8.3% | 21.6% |
| Qwen3.5-2B (base) + 5 official entries | 99.1% | 100.0% | 78.9% |
| GST Saathi v2 + 5 official entries | 99.5% | 100.0% | 96.8% |
| GST Saathi v5 + 5 official entries (previous release) | 98.6% | 100.0% | 98.4% |
| **GST Saathi v7 + 5 official entries (the app)** | 99.5% | 100.0% | 98.4% |

On English and Hinglish, v7 gets 99.5% of rates right (the same as v2's
99.5%) and the HSN heading 98.4% of the time (v2: 96.8%), while adding the 12 languages. HSN heading = the first 4 digits of the entry's
HSN appear in the answer, over test items that have an HSN code. Every prediction is in `eval/`.

AutoScientist win rate vs the base model on its own held-out evaluation: v7 **74.6%**
(v5 78.1%, v3 78.2%, v2 90.5%, v1 80.8%).

**Why v7 replaced v5.** The rule was written down before v7's results: v7 is released only if, over all 982
held-out text questions, it fixes at least as many of v5's answers as it breaks, and on the 120 test bills it finds
the rate in force more often without more false flags. Text: v7 fixes 28 and breaks 24 (sign test p = 0.68, so
on text the two are level). Bills: the rate in force on 502 of 534 lines against 489, with 18 false
flags against 18. The gain is on item names as suppliers print them (below). AutoScientist run
`4e9c2291-f6a7-4f33-a079-c4f345903b40`, win rate 74.6%. On every test question (3,211, the full-benchmark Kaggle notebook) v7 is right on 2,901 (90.3%) and v5 on 2,918 (90.9%): on text the two are within a point.

Tried and not released: **v3.1** generated every native-script answer from the table with per-language templates
(rate line and note in the user's script). Answers in the user's script rose from 32.7% to 43.0%, but
correct rates fell to 84.7% (English 98.1%), so v3 stayed the released model (predictions in `eval/v3/v31_8bit.jsonl`).
AutoScientist run `8bb74eb5-4270-45aa-846b-610cb581c7c8`.

Tried and not released: **v4** added 11,999 more training questions in the 12 languages, translated with
Adaption's translate (120 credits), and cut v3's English answer rows from 5,084 to 2,000 to keep training time.
On the 12-language test it found the right entry 82.3% of the time (v3: 79.0%), got 89.7% of
rates (v3: 88.7%) and 81.5% of HSN headings (v3: 77.2%); on English it fell to 97.6%
(v3: 99.1%). Over all 511 questions the two tied, so v3 stayed released; v5 then kept every English row.
Predictions in `eval/v3/v4_8bit.jsonl`, AutoScientist run `4abde6d0-8c84-4ecd-b16c-9d2326510b7d`.

Tried and not released: **v6** added 516 WhatsApp-style training rows: Adaptive Data rewrote 2,000
English training questions (goods outside the test set) with the same Blueprint as the WhatsApp-style test, and each
rewrite was answered from its official entry (AutoScientist run `22ebe781-c92b-461d-8092-bd0163ec021a`, win rate
76.5%). On the held-out sets it got 12 Indian scripts 91.3% (v5 90.7%), English
99.5% (v5 98.6%), WhatsApp-style in Hinglish 97.1% (v5 94.6%) and WhatsApp-style in Indian scripts
87.2% (v5 88.7%). Over all 982 questions v6 fixes 23 of v5's answers and breaks 18 (sign test
p = 0.53): no clear difference, and weaker on the Indian-script WhatsApp-style questions, so v5 stayed released.
Predictions in `eval/v3/v6_*.jsonl`, data in `train_v6.csv`.

A Qwen3.5-4B run on the v3 data had a win rate of only 36.1% against its own (stronger) base model, and the 4B model does not fit the 4 GB laptop GPU the app targets, so it is not released.

## Results: 205 WhatsApp-style questions written with Adaptive Data

Real questions arrive as WhatsApp messages, not textbook English. Adaption's Adaptive Data rewrote the
211 held-out English questions under a Blueprint describing how Indian shopkeepers type: romanized Hinglish,
typos, shorthand, no punctuation ("bhai wood pulp jo mechanical n chemical mix karke banta h uspe gst kitna lagega? bill me kya rate dalu pls batao"). 205 rewrites
kept the product and became a third test set; the correct answer still comes from the official table
(`test_messy.csv` in the dataset).

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | 48.8% | 55.6% | – |
| Qwen 3.5 397B (hosted by Adaption), alone | 45.9% | 75.0% | – |
| Qwen3.5-2B base, same pipeline | 94.1% | 67.2% | 97.1% |
| GST Saathi v5 (previous release) | 94.6% | 93.9% | 97.1% |
| **GST Saathi v7** | **96.1%** | **96.7%** | 97.1% |

The spelling-tolerant search finds the right entry for nearly all of them, so the base model reading the same
entries gets the rate too; adaptation adds the HSN code (67.2% → 96.7%). The large models,
answering from memory, stay below half.

### WhatsApp-style in Indian scripts: 266 questions

The same Blueprint, written for the 12 languages ("keep the language and the script, write it like a real
message"), rewrote the 300 Indian-script questions scored above. A rewrite was dropped when it was no longer in an
Indian script, or when it added any number the original did not have or kept only some of its rate options
(Adaptive Data sometimes answered the question instead of rewriting it). 266 remain, 19–24 per language
(`test_messy_native.csv` in the dataset).

| Setup | Correct GST rate | Correct HSN heading | Right entry found |
|---|---|---|---|
| Gemma 4 31B (hosted by Adaption), alone | 44.4% | 51.8% | – |
| Qwen 3.5 397B (hosted by Adaption), alone | 47.7% | 68.4% | – |
| Qwen3.5-2B base, same pipeline | 80.1% | 45.6% | 67.3% |
| GST Saathi v5 (previous release) | 88.7% | 76.3% | 78.2% |
| **GST Saathi v7** | **90.6%** | **76.8%** | 79.7% |

## Results: checking supplier bills from a photo

The app's **Check a bill** page takes a photo of a supplier's bill. The same Qwen3.5-2B reads it with its own vision
encoder (the adapter is switched off for reading: it was trained on text, and with it on the model stops following
the reading format), the person corrects anything misread, and every line goes through this adapter's pipeline and is
compared with the rate in force **on the bill's date**. Wrong rates come back with the rupees over- or undercharged
and a credit-note request for the supplier; a seller GSTIN that fails its check digit is flagged.

Benchmark (new, in the dataset): 120 synthetic bills made by `scripts/make_bills.py`, 534 lines, every item a
held-out test entry; 174 lines charged a wrong rate (the abolished 12% or 28% slab, the rate before a 2026 change,
or another slab); three layouts (printed A4 invoice, thermal receipt, billing-app table), rotated, blurred and
JPEG-compressed like phone photos; fictional sellers. In the second set the items carry the names suppliers print
("CONDENSED MILK 400G TIN", "SS WIRE 1MM 5KG COIL"), written by **Adaptive Data** from the official descriptions
(`scripts/bill_names.py`) and read by hand against them (4 of 138 dropped: the product had changed).
Each line is asked about without its pack size and in normal case; when this adapter's answer matches no official
entry, the same model picks one of the three closest entries or none, and the app marks that line for a second look.
These steps were chosen on bills and Adaptive Data item names made from entries **outside** the test set (149
supplier-style names, measured with v5: rates in force right 33 as printed, 78 cleaned up, 136 with the pick; see
`eval/README.md`).
All systems below check the same readings; a line counts as found when the reading has it.

| 60 bills each, 4 GB laptop GPU | Rate in force found | Line verdict right | Right when it gives one | Wrong rates caught | Flags that are real | Not sure |
|---|---|---|---|---|---|---|
| Official names: **GST Saathi v7** | 94.0% | 95.1% | 95.8% | 97.9% | 95 of 104 | 0.7% |
| Official names: GST Saathi v5 (previous release) | 95.5% | 95.1% | 97.7% | 96.9% | 94 of 99 | 2.6% |
| Official names: base Qwen3.5-2B, same pipeline | 91.8% | 93.3% | 93.3% | 96.9% | 94 of 109 | 0.0% |
| Official names: keyword search, no model | 88.4% | 91.4% | 91.4% | 94.8% | 93 of 111 | 0.0% |
| Supplier-printed names: **GST Saathi v7** | 94.0% | 92.5% | 96.1% | 96.2% | 76 of 85 | 3.7% |
| Supplier-printed names: GST Saathi v5 (previous release) | 87.6% | 85.8% | 93.9% | 88.5% | 71 of 84 | 8.6% |
| Supplier-printed names: base Qwen3.5-2B, same pipeline | 93.6% | 92.1% | 92.1% | 94.9% | 78 of 95 | 0.0% |
| Supplier-printed names: keyword search, no model | 88.0% | 87.6% | 87.6% | 92.3% | 77 of 104 | 0.0% |
| Official names, lines typed in: **GST Saathi v7** | 94.0% | 95.9% | 96.6% | 99.0% | 95 of 103 | 0.7% |
| Official names, lines typed in: GST Saathi v5 (previous release) | 95.5% | 95.9% | 98.5% | 97.9% | 94 of 98 | 2.6% |
| Official names, lines typed in: base Qwen3.5-2B, same pipeline | 92.5% | 94.8% | 94.8% | 99.0% | 95 of 108 | 0.0% |
| Official names, lines typed in: keyword search, no model | 89.1% | 92.9% | 92.9% | 96.9% | 94 of 110 | 0.0% |

- Reading: 99.3% of the lines read carry the right GST %, 98.3% the right HSN; the seller GSTIN is read exactly on 98.3% of bills, the date on 100.0%; about 31 s a bill.
- Seller GSTIN typos caught on both sets: 11/11 (false flags 2/109); excess GST found on the overcharged lines of both sets ₹1,83,638 of ₹1,85,786 (claimed on lines wrongly called overcharged: ₹1,880).
- *Flags that are real*: of the lines a system calls over- or undercharged, how many are; each wrong flag would be a wrong complaint to the supplier. *Not sure*: no entry matched and the model picked none of the three closest; the app shows those entries with their rates for the person to choose.
- Lines charged an abolished slab (12% or 28%) are wrong whatever the item, so every system catches most of them; the differences are in **false alarms** (a right rate flagged as wrong, which would send the supplier a wrong complaint) and in finding the **rate in force**, which sets the amount of the credit note.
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


### Adaption's own grade of the data it adapted

Adaption grades its Adaptive Data jobs on a sample of 100 rows, before and after (out of 10):

| Job | Grade before → after | Score before → after |
|---|---|---|
| Seed questions → Adaptive Data (v1/v2 training) | D → C | 4.0 → 5.3 |
| English test questions → WhatsApp-style test set | D → C | 3.0 → 6.2 |
| English training questions → WhatsApp-style training rows (v6) | D → C | 3.0 → 6.6 |
| Indian-script test questions → WhatsApp-style in the same script | D → D | 4.0 → 4.5 |
| Official descriptions → item names as suppliers print them (bill test set) | D → B | 3.0 → 7.7 |
| Official descriptions → supplier item names (v7 training, 879 entries) | D → B | 3.0 → 8.0 |

The score rates the rows as a whole, the rewritten answers included. GST Saathi keeps only the rewritten
questions and regenerates each answer from the official entry, because a rate has to come from the notification.

### Search changes tried and kept off

21 of v5's 31 wrong answers on the 511 test questions were search misses. Two fixes were measured first
(details in [`eval/search_probes.md`](https://github.com/Shaik-Althaf-Techazsure/gst-saathi/blob/main/eval/search_probes.md)):
multilingual-e5 embedding search (alone it finds the right entry for 46% of Indian-script questions; fused with
keyword search 86.7% against 86.0%, but lower on English and WhatsApp-style), and three English queries per
question by beam search (right entry 86.7% against 86.0%, right rate 90.0% against 90.7%). Neither paid for
itself, so the app keeps one query and keyword search.

## How it was built

1. **Ground truth.** The goods rate schedules of Notification 9/2025 and the exemptions of Notification
   10/2025 were parsed into a 1,541-entry table and amended by Notifications 19/2025, 01/2026, 02/2026
   and 03/2026. Every entry keeps its schedule, serial number, notification and start date.
2. **Seed data** generated from the table (each label traces to a notification entry).
3. **Adaptive Data (v2).** 2,000 seed rows adapted with a Blueprint (answer format, never change a rate, HSN or
   notification; shopkeeper-style questions) and 316 rows each translated into Hindi, Tamil, Bengali, Marathi,
   Telugu and Gujarati. Every adapted answer was checked against the table and replaced if any rate, HSN or
   cited notification differed.
4. **Adaptive Data (v3).** The held-out test set was translated into 12 languages with Adaption's translate
   (the multilingual benchmark above). 1,200 more training pairs in Kannada, Malayalam, Punjabi, Odia,
   Assamese and Urdu were translated with Gemma 4 31B hosted by Adaption; a pair was kept only if every rate,
   the HSN and the notification numbers survived translation (all 1,200 did).
5. **Two tasks, trained the way the app runs them.** `rewrite`: question in any language → the goods as an
   English search query (the query is the entry's own description, which finds the right entry for 99.7% of
   the training questions). `grounded`: the 5 entries the search finds (always including the right one,
   shuffled so the model reads them instead of trusting rank 1; 4% with no matching entry, where the answer
   says so) + question → the verified answer in the question's language.
   26,291 rows (rewrite 15,364, grounded 10,927; English/Hinglish 5,084, Bengali 1,767, Tamil 1,764, Telugu 1,760, Gujarati 1,757, Marathi 1,754, Hindi 1,741, Odia 1,542, Kannada 1,540, Urdu 1,536, Malayalam 1,536, Assamese 1,527, Punjabi 1,526, bill 1,457).
   **v5:** v3's data plus the 11,999 more training questions in the 12 languages that Adaption's translate produced
   for v4 (1,000 more questions, each into all 12 languages). Each became a `rewrite` row, and 150 per language
   also a `grounded` row; Adaption's translated answer was kept when its rate, HSN and notification numbers still
   matched the table, otherwise the table's answer was used. Unlike v4, every one of v3's English rows was kept.
   **v7:** v5's data plus 1,457 bill-line rows. Adaptive Data rewrote the official descriptions of 879
   entries outside the test set (and outside the 150 used to tune the bill check) the way suppliers print them on
   bills; 863 kept the product (`bill_item_names_train.csv`). Each name became the question the bill check asks
   (cleaned up, with the HSN; some also without the HSN or as printed) and a `grounded` row with the 8 entries the
   app's search finds, the right one always among them, answered from the official entry. About 8% leave the right
   entry out and teach the answer "none of the entries matches".
6. **AutoScientist** trained the LoRA on Qwen/Qwen3.5-2B (instruction SFT, r=16, 2 epochs, lr 2e-4).
   Run id: `4e9c2291-f6a7-4f33-a079-c4f345903b40`.
   The same data on Qwen3.5-4B: run `1e6aa440-aeda-487e-8276-02df1157abf0`.

## Use

The app (https://github.com/Shaik-Althaf-Techazsure/gst-saathi) runs the full pipeline: rewrite (for Indian scripts) → search → answer → verify against
the table. Both prompts are in `app/rag.py`; the model expects them as a single user turn:

```python
REWRITE = 'Write the goods this GST question is about as a short English search query for the official rate table: the product name only, in English.\nQuestion: {q}'
PROMPT = "You answer questions about the GST rate currently in force on goods in India. You are given the closest entries from the official rate notifications. Pick the entry that matches the goods in the question and answer only from it. Start your answer with one line in the form 'GST: <rate>% (CGST <x>% + SGST <x>% within a state; IGST <rate>% for inter-state supply)' or 'GST: Nil (exempt)', then give the HSN code, the entry and its source. If none of the entries matches, say so. Answer in the language of the question." + "\n\n" + entries + "\n\nQuestion: " + question
# entries: "Official entries:\n[1] <description> | HSN: <hsn> | GST: <rate> | Schedule <s>, S. No. <n>,
#          Notification No. <source>, in force from <date>\n[2] ..."   (5 lines, see app/rag.py format_entries)
```

```python
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
tok = AutoTokenizer.from_pretrained("Qwen/Qwen3.5-2B")
model = PeftModel.from_pretrained(AutoModelForCausalLM.from_pretrained(
    "Qwen/Qwen3.5-2B", dtype=torch.bfloat16, device_map="auto"), "TechAZsure/gst-saathi-qwen3.5-2b")
msgs = [{"role": "user", "content": REWRITE.format(q="रीट्रेडेड ट्रैक्टर टायर पर अभी कितना GST है?")}]
enc = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt", return_dict=True,
                              enable_thinking=False).to(model.device)
out = model.generate(**enc, max_new_tokens=24, do_sample=False)
print(tok.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True))  # English search query
```

The adapter at the repo root is for `AutoModelForCausalLM` (text-only Qwen3.5); `multimodal_keys/` holds
AutoScientist's original adapter for `Qwen3_5ForConditionalGeneration`. Runs in bf16 or 8-bit (about 3 GB of
GPU memory). Earlier releases: **v5** on the `v5` branch, **v3** on the `v3` branch and **v2** on the `v2` branch of this repo.

## Limitations

- Use it **with the official entries** (as the app does); answering alone it is wrong more often than right.
- v7: answers come in the user's script for Gujarati, Hindi, Marathi, Odia, Tamil, Telugu; for Assamese, Bengali, Kannada, Malayalam, Punjabi, Urdu they come in English, because those languages' training answers were in English.
- Goods only (not services), central notifications as of 17 Dec 2026.
- Multilingual results are on Adaption's machine translations of the test questions, 25 per language, and the
  WhatsApp-style Indian-script set on Adaptive Data's rewrites of those, about 22 per language: per-language
  numbers are rough.
- Generic entries ("other goods of chapter X") are hard to match from a product name; check borderline cases
  with a GST practitioner. Not tax advice.

## Sources

Notifications 9/2025, 10/2025, 19/2025-Central Tax (Rate) and 01/2026, 02/2026, 03/2026-Central Tax (Rate),
Ministry of Finance, Government of India.
