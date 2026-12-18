"""Kaggle dataset page: file and column descriptions, keywords, provenance, update frequency and a cover image.

  .venv/bin/python -I scripts/kaggle_dataset_meta.py          # writes release/kaggle_meta/, prints a summary
  .venv/bin/python -I scripts/kaggle_dataset_meta.py update   # ... and updates the live dataset page
Files that are not in release/dataset are left out, so run it after the dataset files are published.
"""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "release/dataset"
OUT = ROOT / "release/kaggle_meta"
SLUG = "techazsure/gst-rates-india-2026"

RATE = {"entry_id": "Stable id: notification/year/schedule/serial number", "schedule": "Schedule of the notification (I-VI, EXEMPT, EXEMPT_LIST1/2)",
        "sno": "Serial number within the schedule", "hsn": "HSN code(s) or heading as printed in the notification",
        "description": "Description of goods as printed in the notification", "gst_rate": "GST rate in force on 17 Dec 2026, % (0 = exempt)",
        "cgst_rate": "Central tax rate, % (half of GST)", "sgst_rate": "State/UT tax rate, % (half of GST)",
        "igst_rate": "Integrated tax rate for inter-state supply, % (equals GST)", "source": "Notification that sets the rate",
        "effective_from": "Date the current rate took effect (ISO)", "amended_by": "Notification that last amended the entry, if any",
        "previous_gst_rate": "Rate before the last 2026 change, % (empty if unchanged)", "change_note": "What the 2026 amendment changed"}
QA = {"prompt": "Question (training/test) or the model's full prompt (train_v3/v5/v6)", "completion": "Reference answer generated from the official entry",
      "entry_id": "Official entry the answer comes from (rate_table.csv)", "gst_rate": "Correct GST rate, %", "hsn": "HSN code of the entry",
      "changed": "True if the entry was amended in 2026", "split": "train or test", "src": "seed (generated from the table) or adaption (rewritten by Adaptive Data)",
      "lang": "Language code (en, hi, ta, ... or messy)", "task": "rewrite (Indian-script question -> English search query) or grounded (answer from 5 retrieved entries)",
      "question": "Question in an Indian script, translated by Adaption", "answer": "Reference answer (from the official entry)",
      "english_question": "The English test question it was translated from",
      "original_question": "The test question Adaptive Data rewrote (English in test_messy, Indian script in test_messy_native)"}
FILES = {
    "rate_table.csv": ("The 1,541 goods entries in force on 17 Dec 2026: Notifications 9/2025 and 10/2025-Central Tax (Rate) as amended up to "
                       "Notification 03/2026 (1 Nov 2026). One row per entry with its GST, CGST, SGST and IGST rates, HSN, source and 2026 changes.", RATE),
    "test.csv": ("211 held-out English/Hinglish questions (different templates from training) with the correct rate, HSN and entry.", QA),
    "test_multilingual.csv": ("2,529 held-out questions in 12 Indian scripts (as, bn, gu, hi, kn, ml, mr, or, pa, ta, te, ur), translated from test.csv "
                              "with Adaption; every translated answer was checked against the official entry.", QA),
    "test_messy.csv": ("205 WhatsApp-style questions (Hinglish, abbreviations, typos) that Adaption's Adaptive Data wrote from test.csv; the product "
                       "stays the same, answers come from the official entry.", QA),
    "test_messy_native.csv": ("266 of the test_multilingual.csv questions scored by the benchmark, rewritten by Adaption's Adaptive Data the way "
                              "people type on WhatsApp in their own language and script; rewrites that added a number or dropped rate "
                              "options were removed. Answers come from the official entry.", QA),
    "bill_item_names.csv": ("Item names as suppliers print them on bills, written by Adaption's Adaptive Data from the official descriptions "
                            "of 138 held-out entries and read by hand (4 dropped: the product changed); used in bills_printed/.",
                            {"entry_id": "Official entry (rate_table.csv)", "short_name": "Short form of the official description (bills/)",
                             "bill_name": "The item line as printed on a bill, by Adaptive Data"}),
    "bill_item_names_dev.csv": ("The same kind of supplier item names for 150 entries outside the test set (149 kept), used only to "
                                "choose how the bill check asks about a line (eval/bills/names_dev.json in the model repository).",
                                {"entry_id": "Official entry (rate_table.csv)", "short_name": "Short form of the official description",
                                 "bill_name": "The item line as printed on a bill, by Adaptive Data"}),
    "bill_item_names_train.csv": ("The same kind of supplier item names for 879 more entries outside the test set (863 kept), the source "
                                  "of GST Saathi v7's bill-line training rows.",
                                  {"entry_id": "Official entry (rate_table.csv)", "short_name": "Short form of the official description",
                                   "bill_name": "The item line as printed on a bill, by Adaptive Data"}),
    "train.csv": ("Seed and Adaptive Data training questions in English and Hinglish (v1/v2), each tied to an official entry.", QA),
    "train_v3.csv": ("Training rows of GST Saathi v3 in the model's own format: rewrite rows and grounded rows.", QA),
    "train_v5.csv": ("Training rows of GST Saathi v5 (v3 + v4's translations + all English rows).", QA),
    "train_v7.csv": ("Training rows of GST Saathi v7, the released model: v5 + 1,457 bill-line questions (supplier item names written by Adaptive Data for goods outside the test set, answered from the official entry).", QA),
    "train_v6.csv": ("Training rows of GST Saathi v6 (tried, not released: no clear gain over v5): v5 + 1,973 WhatsApp-style questions written by Adaptive Data for goods outside the test set.", QA),
}


def cover(path: Path):
    W, H, s = 1120, 560, 2
    im = Image.new("RGB", (W * s, H * s), (47, 84, 235))
    d = ImageDraw.Draw(im)
    bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    d.text((80 * s, 70 * s), "₹", font=ImageFont.truetype(bold, 150 * s), fill="white")
    d.text((80 * s, 270 * s), "GST rates in India, goods", font=ImageFont.truetype(bold, 56 * s), fill="white")
    d.text((80 * s, 345 * s), "1,541 official entries in force on 17 Dec 2026", font=ImageFont.truetype(reg, 32 * s), fill=(225, 232, 255))
    d.text((80 * s, 395 * s), "+ test questions in English, 12 Indian scripts and WhatsApp style", font=ImageFont.truetype(reg, 26 * s), fill=(200, 212, 255))
    im.resize((W, H), Image.LANCZOS).save(path)


OUT.mkdir(parents=True, exist_ok=True)
data = []
for name, (desc, cols) in FILES.items():
    f = DS / name
    if not f.exists():
        continue
    header = f.open(encoding="utf-8").readline().strip().split(",")
    missing = [c for c in header if c not in cols]
    assert not missing, (name, missing)
    data.append({"name": name, "description": desc, "columns": [{"name": c, "description": cols[c]} for c in header]})
readme = (DS / "README.md").read_text()
body = readme.split("---", 2)[-1].strip() if readme.startswith("---") else readme
meta = {"id": SLUG, "title": "GST rates in India (goods), in force 17 Dec 2026",
        "subtitle": "1,541 official entries from CBIC notifications, plus Q&A training data",
        "description": body, "licenses": [{"name": "Attribution 4.0 International (CC BY 4.0)"}],
        "keywords": ["india", "finance", "nlp", "multilingual", "government"],
        "expectedUpdateFrequency": "never",
        "userSpecifiedSources": "Central Board of Indirect Taxes and Customs (cbic-gst.gov.in): Notifications 9/2025 and 10/2025-Central Tax (Rate) "
                                "and their amendments up to 03/2026. Questions translated and rewritten with Adaption (adaptionlabs.ai).",
        "data": data, "image": "dataset-cover.png"}
cover(OUT / "dataset-cover.png")
(OUT / "dataset-metadata.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
print(f"{len(data)} files described:", ", ".join(d["name"] for d in data))
if len(sys.argv) > 1 and sys.argv[1] == "update":
    r = subprocess.run([sys.executable, "-I", "-m", "kaggle.cli", "datasets", "metadata", "--update", SLUG, "-p", str(OUT)],
                       capture_output=True, text=True)
    print(r.stdout[-800:], r.stderr[-800:])
