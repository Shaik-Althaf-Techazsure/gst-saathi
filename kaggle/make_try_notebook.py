"""Build the "try it" Kaggle notebook: ask GST Saathi in any language, and check a photographed supplier bill.

  .venv/bin/python -I kaggle/make_try_notebook.py [MODEL_VERSION]
Writes kaggle/notebook_try/gst-saathi-try-it.ipynb and kernel-metadata.json. Push it with
  .venv/bin/python -I -m kaggle.cli kernels push -p kaggle/notebook_try --accelerator NvidiaTeslaT4
It runs the app's own code (app/model.py, app/billcheck.py) from the GitHub repository, with the released adapter.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "10"
SLUG = "gst-saathi-try-it-ask-and-check-a-bill"
OUT = HERE / "notebook_try"
REPO = "https://github.com/Shaik-Althaf-Techazsure/gst-saathi"
HF_MODEL = "https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b"

cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n")})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": text.strip("\n")})


md(f"""
# GST Saathi: try it (ask in any language, check a supplier's bill)

**GST Saathi** is Qwen3.5-2B adapted with **Adaption** (data built with Adaptive Data, training by AutoScientist) to
answer "what's the GST on this?" for goods sold in India, in English, Hinglish and 12 Indian languages, from the rate
notifications in force on 17 Dec 2026. Every answer is checked against the official 1,541-entry table.

The same 2-billion-parameter model also **reads photos of supplier bills** with its own vision encoder (the adapter is
switched off while it reads: it was trained on text, and the base model follows the reading format). GST Saathi then
checks every line against the rate in force on the bill's date and drafts the credit-note request to send the supplier.

This notebook runs the app's own code from the [GitHub repository]({REPO}) with the released adapter
([Kaggle model](https://www.kaggle.com/models/techazsure/gst-saathi), [Hugging Face]({HF_MODEL})), on one T4:

1. **Ask**: questions in Hindi, Tamil, Bengali, Hinglish and English.
2. **Check a bill**: three demo bills (fictional sellers), photo to credit-note request.
3. **The bill benchmark**: 60 bills photographed like phone pictures, with item names written the way suppliers
   print them by Adaption's Adaptive Data (267 lines from held-out test entries, 78 charged a wrong rate), scored
   line by line. About two and a half hours on a T4 (the vision encoder runs in bf16, which the T4 emulates; 32
   minutes on the 4 GB laptop GPU the model card reports).

To check your own bill: add the photo to this notebook as a dataset input and set `MY_BILL` in the last cell.
""")

code("""
!pip install -q "transformers==5.27.1" "peft==0.22.0" "bitsandbytes>=0.45" "accelerate>=1.10" 2>&1 | grep -v -i "warning\\|notice" | tail -3
!nvidia-smi --query-gpu=index,name,memory.total --format=csv
""")

code(f"""
import glob, json, os, subprocess, sys, time
from pathlib import Path
from huggingface_hub import snapshot_download

REPO = Path("/kaggle/working/gst-saathi")
if not REPO.exists():
    subprocess.run(["git", "clone", "--depth", "1", "{REPO}", str(REPO)], check=True)
ADAPTER = next(Path(p).parent for p in sorted(glob.glob("/kaggle/input/**/adapter_config.json", recursive=True))
               if "multimodal_keys" not in p)
assert (ADAPTER / "multimodal_keys/adapter_config.json").exists(), "the release's multimodal_keys/ adapter is needed for photos"
BASE = snapshot_download("Qwen/Qwen3.5-2B")
os.environ.update(MODEL_ID=BASE, ADAPTER_ID=str(ADAPTER), VISION="1", LOAD_8BIT="1", MAX_NEW_TOKENS="140",
                  DATA_DIR="/kaggle/working/appdata", PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True")
os.chdir(REPO); sys.path.insert(0, str(REPO))
print("code:", subprocess.run(["git", "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
print("adapter:", ADAPTER)

from app.model import Model, verify, ground_answer
from app.rates import table
from app import billcheck as bc
MODEL = Model()
t0 = time.time(); MODEL.load()
assert MODEL.ready and MODEL.can_read, MODEL.error
print(f"loaded in {{time.time() - t0:.0f}} s: text and vision in one 8-bit model, adapter from {{MODEL._adapter_source()}}")
""")

md("""
## 1. Ask in any language

For a question in an Indian script, the model first writes a short English search query; the app searches the
official table with it, the model answers from the entries found, and the answer is verified against the table.
"Verified" means the rate matches the official entry the answer relied on; each line names that entry, so a match to
the wrong product (a bicycle pump for a bicycle, say) is visible. On the 300-question benchmark the rate is right 88.7%
of the time, so check the entry.
""")

code("""
def ask(q):
    answer, secs, query = MODEL.generate(q)
    v = verify(table(), q, answer, query)
    e = v.get("verified_entry") or v.get("suggested_entry")
    print(f"Q: {q}" + (f"\\n   (searched: {query})" if query else ""))
    print("   " + ground_answer(answer, v.get("verified_entry")).replace("\\n", "\\n   "))
    print(f"   -> {v['status']}" + (f": official entry {e['entry_id']} ({e['description'][:70]}), {e['rate_label']}" if e else "") + f"  [{secs:.1f} s]\\n")

for q in ["घी पर अब कितना जीएसटी है?",                       # Hindi: ghee
          "டிராக்டர் டயர் மறுசீரமைப்புக்கு ஜிஎஸ்டி எவ்வளவு?",   # Tamil: retreaded tractor tyres
          "সাইকেলে জিএসটি কত?",                               # Bengali: bicycles
          "bhai cement ki bori pe kitna gst lagta hai ab",   # Hinglish
          "GST on exercise notebooks?"]:
    ask(q)
""")

md("""
## 2. Check a supplier's bill

Three demo bills from the app (fictional sellers). The model reads each photo into lines; each line goes through the
same pipeline as a question and is compared with the rate in force on the bill's date.
""")

code("""
from PIL import Image
from IPython.display import display, Markdown

pct = lambda x: "—" if x is None else f"{x:g}%"

def check_bill(path, show=True):
    img = Image.open(path)
    bill, raw, secs = bc.read_bill(MODEL, img)
    results = [bc.check_line(MODEL, ln, bill["date"]) for ln in bill["lines"]]
    if show:
        display(img.resize((img.width * 700 // img.width, img.height * 700 // img.width)))
        rows = "\\n".join(f"| {ln['description']} | {ln['hsn'] or '—'} | {pct(ln['rate'])} | "
                         f"{r['law_rate_label'] or '—'} | {r['verdict']}{' ₹%.2f' % r['difference'] if r['difference'] else ''} | "
                         f"{(r['entry'] or {}).get('entry_id', '—')} |" for ln, r in zip(bill["lines"], results))
        warn = "".join(f"\\n\\n**Warning:** {w['text']}" for w in bc.bill_warnings(bill))
        display(Markdown(f"Read in {secs:.0f} s: **{bill['seller']}**, GSTIN {bill['seller_gstin']}, invoice {bill['invoice_no']}, "
                         f"{bill['date']}, {bill['tax_type']}\\n\\n| Item | HSN | Charged | Law on the bill date | Verdict | Official entry |\\n"
                         f"|---|---|---|---|---|---|\\n{rows}{warn}"))
        note = bc.credit_note_text(bill, results)
        if note:
            print(note)
    return bill, results

for k in ("a4", "thermal", "plain"):
    check_bill(REPO / f"app/static/samples/bill_{k}.jpg")
""")

md("""
## 3. The bill benchmark (60 bills, item names as suppliers print them)

[`scripts/eval_bills.py`](https://github.com/Shaik-Althaf-Techazsure/gst-saathi/blob/main/scripts/eval_bills.py) on
`data/bills` (made by `scripts/make_bills.py`: every line is a held-out test entry; wrong rates are the abolished 12%
and 28% slabs, rates from before a 2026 change, or another slab; 5 seller GSTINs carry a typo; three layouts, rotated,
blurred and JPEG-compressed like phone photos). The answer key is each bill's JSON. This runs `data/bills_printed`,
where the item names are the ones suppliers print ("CONDENSED MILK 400G TIN"), written by Adaption's Adaptive Data;
drop `--bills data/bills_printed` to run the set with the official names.
Then the same readings are checked by keyword search alone, without the model, as the baseline.
""")

code("""
del MODEL; import gc, torch; gc.collect(); torch.cuda.empty_cache()
OUT = REPO / "eval/bills"
t0 = time.time()
B = ["--bills", "data/bills_printed"]
for tag, extra in (("kaggle_saathi", B), ("kaggle_table", B + ["--read-from", "kaggle_saathi", "--check", "table", "--no-load"])):
    p = subprocess.run([sys.executable, "-I", "scripts/eval_bills.py", tag, *extra], capture_output=True, text=True,
                       env=dict(os.environ, SEARCH_RANK="v2"))  # the search the app uses
    print(tag, "exit", p.returncode, f"{(time.time() - t0) / 60:.0f} min"); print(p.stdout[-600:] if p.returncode == 0 else p.stderr[-3000:])
""")

code("""
import pandas as pd
card = json.loads((REPO / "eval/bills/v7_rank2_printed/summary.json").read_text())
got = {t: json.loads((OUT / t / "summary.json").read_text()) for t in ("kaggle_saathi", "kaggle_table")}
rows = {"GST Saathi (adapted), this run": got["kaggle_saathi"], "Keyword search, same readings": got["kaggle_table"],
        "GST Saathi, same run on a 4 GB laptop GPU": card}
pd.DataFrame({name: {"lines read %": s["read"]["lines_found"], "rate read right %": s["read"]["rate_read"],
                     "law rate right %": s["lookup"]["law_rate_right"], "line verdict right %": s["verdicts"]["line_verdict_right"],
                     "wrong rates caught %": s["verdicts"]["wrong_rates_caught"], "false alarms %": s["verdicts"]["false_alarms"],
                     "GSTIN typos caught": s["gstin"]["typos_caught"], "excess GST found ₹": s["verdicts"]["overcharge_found"],
                     "excess GST on the bills ₹": s["verdicts"]["overcharge_gold"]} for name, s in rows.items()}).T
""")

md("""
## Your own bill

Add a photo of a bill to this notebook (Add input, then upload it as a dataset) and set its path below.
A flat, well-lit photo of the whole bill reads best.
""")

code("""
MY_BILL = None  # e.g. "/kaggle/input/my-bill/bill.jpg"
if MY_BILL:
    MODEL = Model(); MODEL.load()
    check_bill(MY_BILL)
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
OUT.mkdir(exist_ok=True)
(OUT / "gst-saathi-try-it.ipynb").write_text(json.dumps(nb, indent=1, ensure_ascii=False))
(OUT / "kernel-metadata.json").write_text(json.dumps({
    "id": f"techazsure/{SLUG}", "title": "GST Saathi: try it - ask and check a bill", "code_file": "gst-saathi-try-it.ipynb",
    "language": "python", "kernel_type": "notebook", "is_private": False, "enable_gpu": True, "enable_internet": True,
    "dataset_sources": [], "competition_sources": [], "kernel_sources": [],
    "enable_tpu": False, "model_sources": [f"techazsure/gst-saathi/transformers/qwen3.5-2b-lora/{VERSION}"]}, indent=1))
print("wrote", OUT)
