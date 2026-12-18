---
title: GST Saathi results explorer
emoji: 🧾
colorFrom: blue
colorTo: indigo
sdk: static
app_file: index.html
pinned: true
license: apache-2.0
short_description: Every benchmark answer, 120 checked bills, the GST rate table
---

# GST Saathi · results explorer

GST Saathi answers "what's the GST on this?" for goods sold in India, in English, Hinglish and 12 Indian languages,
and checks every answer against the official rate notifications in force on 17 Dec 2026. It is Qwen3.5-2B adapted
with [Adaption](https://adaptionlabs.ai) (Adaptive Data + AutoScientist).

This page shows every held-out benchmark question with the official answer and what GST Saathi, the base model and
two large models (Gemma 4 31B, Qwen 3.5 397B) said, and lets you search the 1,541-entry official rate table. It also
shows the 120 test bills of the bill check: each photo, what the model read from it, and every line's verdict next to
the base model and a keyword search. It runs entirely in your browser.

Model: [TechAZsure/gst-saathi-qwen3.5-2b](https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b) ·
Data: [TechAZsure/gst-rates-india-2026](https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026) ·
Rerun on Kaggle: [notebook](https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark) ·
App: [GitHub](https://github.com/Shaik-Althaf-Techazsure/gst-saathi). Not tax advice.
