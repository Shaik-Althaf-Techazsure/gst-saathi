# HackCulture submission: GST Saathi (field by field, as on the form)

**Theme / Problem Statement:** Build, Customize & Release Your Model

**Project Title:**
GST Saathi: India's current GST rates, asked in 13 languages, checked against the law

**Briefly describe your idea:**

India overhauled GST on 22 Sep 2025 and keeps changing rates (tobacco 1 Feb 2026, drinks 1 May 2026, retreaded tractor tyres and psyllium seeds 1 Nov 2026). General models answer from stale memory: on our held-out questions, Gemma 4 31B and Qwen 3.5 397B get only about half of today's rates right.

GST Saathi adapts Qwen3.5-2B with Adaption. We parsed the official notifications into a 1,541-entry rate table and generated every seed answer from it. Adaptive Data rewrote questions shopkeeper-style under a Blueprint and translated them into Indian languages (six with Adaptive Data, six more with Gemma 4 31B hosted on Adaption); every adapted answer was checked against the table. AutoScientist trained the LoRA. The model writes an English search query for questions in Indian scripts, answers from the official entries found, and the app verifies every rate against the table.

Results on held-out questions: English/Hinglish 99.1% correct rates (base model alone 37.0%). On a new 12-language benchmark we built with Adaption's translate (2,529 questions, released), 88.7% correct, against 46.0% for our app before this version, 81.0% for the base model with the same pipeline, and 42.7% / 45.0% for Gemma 4 31B / Qwen 3.5 397B.

It ships as a GST workspace for small traders: products linked to official entries, invoices taxed at the rate in force on the invoice date, audits that catch overcharging after a rate change, and Ask Saathi by voice in 13 languages. It runs on a 4 GB laptop GPU.

**Project GitHub repository:** https://github.com/Shaik-Althaf-Techazsure/gst-saathi

**Social Media post link (LinkedIn):** (your post's URL; draft below)

**Kaggle Link:** https://www.kaggle.com/models/techazsure/gst-saathi

**Hugging Face Link:** https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b

**Additional URL:** https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026
(Kaggle dataset: https://www.kaggle.com/datasets/techazsure/gst-rates-india-2026)

---

## LinkedIn post (draft)

India's GST rates changed again on 1 Nov 2026. Ask a big general AI model and it gets about half of today's rates wrong.

For the Adaptive Intelligence Challenge by Adaption × HackCulture I built GST Saathi: a 2B model, adapted with Adaption's Adaptive Data and AutoScientist, that answers "what's the GST on this?" in English, Hinglish and 12 Indian languages, from the official notifications, and checks every answer against the law.

📊 99.1% correct rates on held-out English/Hinglish questions (base model alone: 37%)
🌏 88.7% on a new 12-language benchmark, vs 42.7% for Gemma 4 31B and 45.0% for Qwen 3.5 397B answering alone
🧾 Built into a GST workspace: invoices taxed at the rate in force on the invoice date, and audits that catch overcharging after a rate change
💻 Runs on a 4 GB laptop GPU

Open weights, data and code:
🤗 https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b
📦 https://www.kaggle.com/models/techazsure/gst-saathi
💻 https://github.com/Shaik-Althaf-Techazsure/gst-saathi

#AdaptiveIntelligence #Adaption #HackCulture #GST #IndicAI #OpenSource
