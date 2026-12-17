# HackCulture submission: GST Saathi

## Title
GST Saathi: India's GST rates as they are today, asked in your language, checked against the law

## Idea description (paste into the form)

Today's AI is static. India overhauled GST on 22 Sep 2025 and has changed rates again since (tobacco and
biris on 1 Feb 2026, drinks tariff codes on 1 May 2026, retreaded tractor tyres, seaweed fertilisers and
psyllium seeds on 1 Nov 2026). General models frozen before those dates give shopkeepers wrong answers:
on our 211 held-out questions, Qwen3.5-2B gets 37% of rates right and 21% of the 2026 changes.

GST Saathi fixes that. We parsed the official notifications (9/2025, 10/2025 and the four amendments up to
03/2026) into a 1,541-entry rate table and generated every seed answer from it, so each label traces to a
notification. With Adaption's Adaptive Data we rewrote questions shopkeeper-style under a Blueprint (exact
answer format, never alter a rate, HSN or notification, no evasion help) and translated them into Hindi,
Tamil, Bengali, Marathi, Telugu and Gujarati. We then checked every adapted answer against the table: most
English rewrites cited the pre-2025 notification 1/2017, so those answers were replaced with the official
answer while Adaption's questions were kept. AutoScientist trained a LoRA on 11,925 verified rows (2,799 from
Adaption), with a 90.5% win rate over the base model. [VISUALIZE: one line on what you saw in Visualize]

We measured honestly. A 2B model can't memorise 1,541 rates: answering alone, adaptation lifts accuracy only
from 37.0% to 40.3%. So the app gives the model the 5 closest official entries. Grounded, GST Saathi is right
on 99.5% of rates and 100% of the 2026 changes, and gives the right HSN 96.8% of the time against 78.9% for
the grounded base model, because adaptation taught it the full answer format. The app verifies every answer
against the table and overrules the model when it disagrees.

v3 opens it to the shopkeepers who don't type English. The official table is in English, so a question in
Devanagari or Tamil script finds its entry only 29% of the time. We used Adaption's translate to build a new
benchmark, our 211 test questions in 12 Indian languages (2,529 questions, released), and trained the 2B
model with AutoScientist to first write the goods as an English search query, then answer from the entries
found; the app's search also tolerates spelling variants of Indian product names. On 300 of those questions,
correct rates go from 46.0% (the app before v3) to 88.7%; the base model running the same pipeline gets 81.0%,
and Gemma 4 31B and Qwen 3.5 397B (hosted by Adaption) answering alone get 42.7% and 45.0%. English stays at
99.1%. The verified rate is shown in the user's own language, with numbers taken from the official entry.

GST Saathi is built as a GST workspace for small traders, not just a chatbot. Products are linked to official
entries, so when a notification changes a rate the dashboard flags the stale catalog price; GST invoices take each
line's rate as in force on the invoice date (CGST + SGST or IGST from the customer's GSTIN state); issued
invoices are audited, so a trader who kept charging 18% on retreaded tractor tyres after 1 Nov 2026 sees the
overcharge and the notification that caused it. Ask Saathi (typed or spoken in 13 languages, showing the English search it ran) adds items to the catalog in
one click. It runs on a laptop GPU, and when the GST Council changes rates again, re-adapting takes an afternoon.

## Links
- Hugging Face model: https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b
- Hugging Face dataset: https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026
- Kaggle model: https://www.kaggle.com/models/techazsure/gst-saathi
- Kaggle dataset: https://www.kaggle.com/datasets/techazsure/gst-rates-india-2026
- GitHub (code, app, evaluation, reproduction steps): https://github.com/Shaik-Althaf-Techazsure/gst-saathi
- LinkedIn post (optional): {LINKEDIN}
