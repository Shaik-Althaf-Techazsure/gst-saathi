---
license: cc-by-4.0
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual]
size_categories: [10K<n<100K]
---

# GST rates in force in India (17 Dec 2026) + GST Saathi training data

- `rate_table.csv`: 1,541 goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes. Built from Notifications 9/2025 and 10/2025
  as amended by 19/2025, 01/2026, 02/2026 and 03/2026.
- `train.csv`: 11,925 question/answer rows (English/Hinglish 10,035, Gujarati 316, Marathi 316, Tamil 316, Telugu 315, Bengali 314, Hindi 313). Columns: `prompt`, `completion`, `entry_id`
  (the table entry the answer comes from), `src` (`seed` = generated from the table, `adaption` = rewritten or
  translated with Adaption Adaptive Data) and `lang`. Every answer was checked against the table: its rate,
  HSN and cited notification numbers match the entry.
- `test.csv`: 211 held-out questions with gold rate, HSN and entry, phrased differently from training.

Rate mix of the table: Nil 344, 0.25% 3, 1.5% 2, 3% 15, 5% 517, 18% 641, 40% 19.

Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) · Code: https://github.com/Shaik-Althaf-Techazsure/gst-saathi. Not tax advice.
