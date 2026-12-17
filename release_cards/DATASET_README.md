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
- `train_v5.csv`: 24,834 v5 training rows (the released model; same columns as `train_v3.csv`).
- `train_v6.csv`: v6 training rows (v5 + WhatsApp-style questions written by Adaptive Data; tried and not released, see the model card).
- `train_v3.csv`: 11,264 v3 training rows (`task` = `rewrite` or `grounded`, `lang`).
- `train.csv`: the v2 training rows (`src` = `seed` or `adaption`).

Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) · Every benchmark answer: [results explorer](https://huggingface.co/spaces/TechAZsure/gst-saathi) · Code: https://github.com/Shaik-Althaf-Techazsure/gst-saathi. Not tax advice.
