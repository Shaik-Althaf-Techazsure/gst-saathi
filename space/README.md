---
title: GST Saathi
emoji: 🧾
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: true
license: apache-2.0
short_description: India's GST rates in 13 languages, checked against the law
---

# GST Saathi

A GST workspace for small traders in India. Ask the GST rate on any goods in English, Hinglish or 12 Indian
languages; import your item list and see which items carry the wrong rate today; make invoices taxed at the rate in
force on the invoice date. Every rate comes from, or is checked against, the official rate notifications in force on
17 Dec 2026 (1,541 entries).

The model is Qwen3.5-2B with a LoRA adapter trained by [Adaption](https://adaptionlabs.ai)'s AutoScientist on data
built with Adaptive Data. On held-out questions it gets 99.1% of rates right in English/Hinglish and 88.7% in 12
Indian scripts (Gemma 4 31B and Qwen 3.5 397B answering alone: 42.7% and 45.0%).

**This Space runs on a free 2-core CPU**, so an answer takes about 20–60 seconds (2–3 s on a GPU). The model writes
the rate and the HSN code; the source line comes from the official entry. While the model loads after a restart,
Ask Saathi answers from the official table alone. The workspace holds a shared fictional demo business; reset it in
Settings.

| | |
|---|---|
| Model and card | [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) |
| Rate table, 13-language benchmark, training data | [TechAZsure/gst-rates-india-2026](https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026) |
| Benchmark rerun on Kaggle GPUs | [Kaggle notebook](https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark) |
| Code | [GitHub](https://github.com/Shaik-Althaf-Techazsure/gst-saathi) |

Not tax advice.
