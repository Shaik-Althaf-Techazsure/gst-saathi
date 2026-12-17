---
license: cc-by-4.0
language: [en, hi, ta, bn, mr, te, gu]
tags: [gst, india, tax, finance, multilingual]
size_categories: [1K<n<10K]
---

# GST rates in force in India (17 Dec 2026) + GST Saathi training data

- `rate_table.csv`: 1,541 goods entries with GST/CGST/SGST/IGST rate, HSN, description, schedule,
  serial number, notification, start date and 2026 change notes. Built from Notifications 9/2025 and 10/2025
  as amended by 19/2025, 01/2026, 02/2026 and 03/2026.
- `train.csv`: 4,008 question/answer rows (English, Hinglish and six Indian languages), adapted with
  Adaption Adaptive Data and verified against the table.
- `test.csv`: 211 held-out questions with gold rates.

Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b). Not tax advice.
