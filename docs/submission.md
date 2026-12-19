# HackCulture submission: GST Saathi (field by field, as on the form)

**Theme / Problem Statement:** Build, Customize & Release Your Model

**Project Title:**
GST Saathi: India's current GST rates, asked in 13 languages, checked against the law

**Briefly describe your idea:** (1,400 characters)

India overhauled GST on 22 Sep 2025 and keeps changing rates (tobacco 1 Feb 2026, drinks 1 May, tractor tyres 1 Nov). General models answer from stale memory: Gemma 4 31B and Qwen 3.5 397B get about half of today's rates wrong.

GST Saathi adapts Qwen3.5-2B with Adaption. We parsed the official notifications into a 1,541-entry rate table and built every answer from it. Adaptive Data wrote WhatsApp-style questions and the item names suppliers print on bills, translate turned 14,000 questions into 12 Indian languages, and AutoScientist trained the LoRA.

Held-out results (v7): English/Hinglish 99.5% correct rates (base model alone 37.0%). New 12-language benchmark: 88.7% (base model, same pipeline 81.0%; answering alone, Gemma 4 31B 42.7%, Qwen 3.5 397B 45.0%). WhatsApp-style: 96.1% in Hinglish, 90.6% in Indian scripts.

New: Check a bill. Photograph a supplier's bill; the same 2B model reads it and checks every line against the rate in force on the bill date. On 120 test bills it finds that rate for 94.0% of lines (keyword search 88.2%), 171 of its 189 flags are real (keyword search 170 of 215), and it drafts the credit-note request.

It ships as a GST workspace for small traders: item audit, invoices at the rate in force, GSTR-1, voice in 13 languages, on a 4 GB laptop GPU.

**Project GitHub repository:** https://github.com/Shaik-Althaf-Techazsure/gst-saathi

**Social Media post link (LinkedIn):** (your post's URL; draft below)

**Social Media post link (X):** optional (the LinkedIn text, shortened, works)

**Kaggle Link:** https://www.kaggle.com/models/techazsure/gst-saathi
(try it on a free GPU, ask and check a bill: https://www.kaggle.com/code/techazsure/gst-saathi-try-it-ask-and-check-a-bill;
notebooks that rerun the benchmark: https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark, and every question:
https://www.kaggle.com/code/techazsure/gst-saathi-full-benchmark-every-question)

**Hugging Face Link:** https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b

**Additional URL:** https://huggingface.co/spaces/TechAZsure/gst-saathi
(results explorer: every benchmark answer next to the base model and two large models, plus the official rate
table. Dataset: https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026)

---

## LinkedIn post (draft)

India's GST rates changed again on 1 Nov 2026. Ask a big general AI model and it gets about half of today's rates wrong. And a shopkeeper has no easy way to see that a supplier's bill still charges an old rate.

For the Adaptive Intelligence Challenge by Adaption × HackCulture I built GST Saathi: a 2B model, adapted with Adaption's Adaptive Data and AutoScientist, that answers "what's the GST on this?" in English, Hinglish and 12 Indian languages from the official notifications, checks every answer against the law, and now checks supplier bills from a photo.

📊 99.5% correct rates on held-out English/Hinglish questions (base model alone: 37%)
🌏 88.7% on a new 12-language benchmark, vs 42.7% for Gemma 4 31B and 45.0% for Qwen 3.5 397B answering alone
💬 96.1% on WhatsApp-style questions ("bhai ... gst kitna lagega?") and 90.6% on WhatsApp-style questions in Indian scripts, both written with Adaptive Data
🧾 Check a bill: photograph it, and the same 2B model reads it and checks every line against the rate in force on the bill date. On 120 test bills it finds that rate for 94% of lines and drafts the credit-note request
💻 Runs on a 4 GB laptop GPU, inside a GST workspace (item audit, invoices, GSTR-1)

Check every answer and every bill yourself: https://huggingface.co/spaces/TechAZsure/gst-saathi

Open weights, data and code:
🤗 https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b
📦 https://www.kaggle.com/models/techazsure/gst-saathi
💻 https://github.com/Shaik-Althaf-Techazsure/gst-saathi

#AdaptiveIntelligence #Adaption #HackCulture #GST #IndicAI #OpenSource
