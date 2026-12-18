---
license: cc-by-4.0
language: [en, hi, bn, mr, te, ta, gu, kn, ml, pa, or, as, ur]
tags: [gst, india, tax, finance, multilingual, indic, benchmark]
size_categories: [10K<n<100K]
---

# GST rates in force in India (17 Dec 2026), a 13-language GST benchmark, and GST Saathi training data

- `rate_table.csv`: 1,541 goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes (Notifications 9/2025 and 10/2025 as amended
  by 19/2025, 01/2026, 02/2026 and 03/2026).
- `test.csv`: 211 held-out questions with gold rate, HSN and entry.
- `test_multilingual.csv`: the same questions translated into 12 Indian languages with Adaption's translate
  (2,529 rows): `question`, `lang`, `entry_id`, gold `gst_rate` and `hsn`, `english_question`, and
  `answer` (Adaption's translation of the reference answer; score against the gold columns).
- `test_messy.csv`: 205 of the English test questions rewritten by Adaption's Adaptive Data the way shopkeepers
  type them on WhatsApp (romanized Hinglish, typos, shorthand): `prompt`, `original_question`, `entry_id`, gold
  `gst_rate` and `hsn`.
- `test_messy_native.csv`: 266 of the Indian-script questions the benchmark scores, rewritten by Adaptive Data the way people type on WhatsApp in their own script: `prompt`, `original_question`, `lang`, `entry_id`, gold `gst_rate` and `hsn`.
- `train_v7.csv`: 26,291 v7 training rows (the released model; same columns as `train_v3.csv`).
- `train_v5.csv`: the v5 training rows.
- `train_v6.csv`: v6 training rows (v5 + WhatsApp-style questions written by Adaptive Data; tried and not released, see the model card).
- `bills/` and `bills_printed/`: the bill-check benchmark, 60 photographed supplier bills each (`bill_NNN.jpg`) with their answer keys (`bill_NNN.json`: seller and buyer GSTIN, date, IGST or CGST+SGST, and every line with its `entry_id`, HSN, taxable value, the GST % charged, the rate in force and whether it is wrong). Every item is a held-out test entry; fictional sellers; made by `scripts/make_bills.py`. `bills_printed/` uses the item names in `bill_item_names.csv`. `bills_dev/`: 21 bills from entries outside the test set, used only to choose the reading prompt.
- `bill_item_names.csv`: item names as suppliers print them, written by Adaptive Data from the official descriptions and read by hand (`entry_id`, `short_name`, `bill_name`). `bill_item_names_dev.csv`: the same for 150 entries outside the test set (149 kept, not reviewed), used only to choose how the bill check asks about a line. `bill_item_names_train.csv`: the same for 879 more entries outside the test set (863 kept, not reviewed), the source of v7's bill-line training rows (`train_v7.csv`).
- `train_v3.csv`: 11,264 v3 training rows (`task` = `rewrite` or `grounded`, `lang`).
- `train.csv`: the v2 training rows (`src` = `seed` or `adaption`).

Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) · Every benchmark answer: [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi) · Code: https://github.com/Shaik-Althaf-Techazsure/gst-saathi. Not tax advice.
