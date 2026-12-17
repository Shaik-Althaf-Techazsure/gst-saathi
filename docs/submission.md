# HackCulture submission: GST Saathi

## Title
GST Saathi: a 2B model that knows India's GST rates as they are today

## Idea description (paste into the form)

Today's AI is static: India overhauled GST on 22 September 2025 and has changed rates again since (tobacco
and biris on 1 Feb 2026, drinks tariff codes on 1 May 2026, retreaded tractor tyres, seaweed fertilisers and
psyllium seeds on 1 Nov 2026). General models frozen before those dates give shopkeepers wrong answers. The
base Qwen3.5-2B gets only {BASE_ACC} of GST rates right on our held-out test and {BASE_5}% of 5%-slab items,
because it answers "18%" for almost everything.

GST Saathi is a Qwen3.5-2B model adapted on Adaption to the rates in force on 17 Dec 2026. We parsed the
official rate notifications (9/2025, 10/2025 and the four 2026 amendments) into a 1,541-entry table, generated
every training answer from that table so each label traces to a notification, then used Adaptive Data with a
Blueprint (exact answer format, never alter a rate or HSN, shopkeeper-style Hinglish questions, no evasion
help) and translation into Hindi, Tamil, Bengali, Marathi, Telugu and Gujarati. We explored the data with
Visualize and trained with AutoScientist. On 211 held-out questions the adapted model's rate accuracy rose
from {BASE_ACC} to {TUNED_ACC} ({TUNED_CHANGED} on 2026 changes). AutoScientist win rate: {WIN}.

It is small enough to run on a laptop, and the companion app double-checks every answer against the official
table before showing it. When the GST Council changes rates again, the model is re-adapted in an afternoon.

## Links
- Hugging Face model: https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b
- Hugging Face dataset: https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026
- Kaggle model: https://www.kaggle.com/models/techazsure/gst-saathi
- Kaggle dataset: https://www.kaggle.com/datasets/techazsure/gst-rates-india-2026
- GitHub (code, app, reproduction steps): https://github.com/Shaik-Althaf-Techazsure/gst-saathi
- LinkedIn post (optional): {LINKEDIN}
