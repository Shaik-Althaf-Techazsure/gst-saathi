# HackCulture submission: GST Saathi (field by field, as on the form)

**Theme / Problem Statement:** Build, Customize & Release Your Model

**Project Title:**
GST Saathi: India's current GST rates, asked in 13 languages, checked against the law

**Briefly describe your idea:** (1,400 characters)

India overhauled GST on 22 Sep 2025 and keeps changing rates (tobacco 1 Feb 2026, drinks 1 May, tractor tyres 1 Nov). General models answer from stale memory: Gemma 4 31B and Qwen 3.5 397B get about half of today's rates wrong.

GST Saathi adapts Qwen3.5-2B with Adaption. We parsed the official notifications into a 1,541-entry rate table and built every answer from it. Adaptive Data rewrote questions the way shopkeepers type on WhatsApp, Adaption's translate turned over 14,000 questions into 12 Indian languages, and AutoScientist trained the LoRA. For a question in an Indian script the model writes an English search query, answers from the official entries found, and the app verifies every rate.

Held-out results (v5): English/Hinglish 98.6% correct rates (base model alone 37.0%). New 12-language benchmark (released): 90.7%, vs 81.0% for the base model in the same pipeline and 42.7% / 45.0% for Gemma 4 31B / Qwen 3.5 397B. WhatsApp-style questions written by Adaptive Data: 94.6% in Hinglish and 88.7% in Indian scripts (Gemma: 48.8% / 44.4%).

It ships as a GST workspace for small traders: import items from Tally or Excel and see which carry the wrong rate today, invoices taxed at the rate in force on their date, GSTR-1 for the GST portal, and Ask Saathi by voice in 13 languages, on a 4 GB laptop GPU. A wrong answer a user reports becomes training data for the next Adaption run.

**Project GitHub repository:** https://github.com/Shaik-Althaf-Techazsure/gst-saathi

**Social Media post link (LinkedIn):** (your post's URL; draft below)

**Social Media post link (X):** optional (the LinkedIn text, shortened, works)

**Kaggle Link:** https://www.kaggle.com/models/techazsure/gst-saathi
(notebooks that rerun the benchmark: https://www.kaggle.com/code/techazsure/gst-saathi-reproduce-the-benchmark, and every question:
https://www.kaggle.com/code/techazsure/gst-saathi-full-benchmark-every-question)

**Hugging Face Link:** https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b

**Additional URL:** https://huggingface.co/spaces/TechAZsure/gst-saathi
(results explorer: every benchmark answer next to the base model and two large models, plus the official rate
table. Dataset: https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026)

---

## LinkedIn post (draft)

India's GST rates changed again on 1 Nov 2026. Ask a big general AI model and it gets about half of today's rates wrong.

For the Adaptive Intelligence Challenge by Adaption × HackCulture I built GST Saathi: a 2B model, adapted with Adaption's Adaptive Data and AutoScientist, that answers "what's the GST on this?" in English, Hinglish and 12 Indian languages, from the official notifications, and checks every answer against the law.

📊 98.6% correct rates on held-out English/Hinglish questions (base model alone: 37%)
🌏 90.7% on a new 12-language benchmark, vs 42.7% for Gemma 4 31B and 45.0% for Qwen 3.5 397B answering alone
💬 94.6% on WhatsApp-style questions ("bhai ... gst kitna lagega?") and 88.7% on WhatsApp-style questions in Indian scripts, both written with Adaptive Data (large models: under 50%)
🧾 Built into a GST workspace: import your item list and see which items carry the wrong rate today; invoices taxed at the rate in force on the invoice date; GSTR-1 ready for the GST portal
💻 Runs on a 4 GB laptop GPU

Check every answer yourself: https://huggingface.co/spaces/TechAZsure/gst-saathi

Open weights, data and code:
🤗 https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b
📦 https://www.kaggle.com/models/techazsure/gst-saathi
💻 https://github.com/Shaik-Althaf-Techazsure/gst-saathi

#AdaptiveIntelligence #Adaption #HackCulture #GST #IndicAI #OpenSource
