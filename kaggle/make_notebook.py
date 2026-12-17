"""Build the Kaggle notebook that reruns the GST Saathi benchmark on Kaggle's GPUs.

  .venv/bin/python -I kaggle/make_notebook.py [MODEL_VERSION] [TAG] [full]
  full: a second notebook (gst-saathi-full-benchmark) that runs every test question instead of 25 per language
Writes kaggle/notebook/gst-saathi-reproduce.ipynb and kernel-metadata.json. Push it with
  .venv/bin/python -I -m kaggle.cli kernels push -p kaggle/notebook --accelerator NvidiaTeslaT4
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION = sys.argv[1] if len(sys.argv) > 1 else "7"
TAG = sys.argv[2] if len(sys.argv) > 2 else "v3f_8bit"   # eval tag of the released adapter in its eval/v3
FULL = len(sys.argv) > 3 and sys.argv[3] == "full"
SLUG = "gst-saathi-full-benchmark-every-question" if FULL else "gst-saathi-reproduce-the-benchmark"
OUT = HERE / ("notebook_full" if FULL else "notebook")
REPO = "https://github.com/Shaik-Althaf-Techazsure/gst-saathi"
HF_MODEL = "https://huggingface.co/TechAZsure/gst-saathi-qwen3.5-2b"
HF_DATA = "https://huggingface.co/datasets/TechAZsure/gst-rates-india-2026"

cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").replace("__TAG__", TAG)})


def code(text):
    cells.append({"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": text.strip("\n").replace("__TAG__", TAG)})


QSET = ("all 2,529 held-out questions in 12 Indian scripts (translated with Adaption), the 211 English/Hinglish ones, "
        "and the WhatsApp-style questions written by Adaption's Adaptive Data (205 in Hinglish, 266 in Indian scripts)" if FULL else
        "300 held-out questions in 12 Indian scripts (25 per language, translated with Adaption) and 211 in English/Hinglish")
RUNS_TEXT = ("""Six runs share the two T4 GPUs:

* **Adapted** and **Base** on the 2,740 questions in 12 Indian scripts and English/Hinglish.
* **Adapted** and **Base** on the 205 WhatsApp-style questions in Hinglish.
* **Adapted** and **Base** on the 266 WhatsApp-style questions in Indian scripts.

Base is the same Qwen3.5-2B with the same search pipeline, without the adapter.""" if FULL else """Two runs go side by side, one per T4 GPU:

* **Adapted**: the released adapter.
* **Base**: the same Qwen3.5-2B and the same search pipeline, without the adapter.""")

md(f"""
# GST Saathi: {"the full benchmark, every test question" if FULL else "reproduce the benchmark"}

**GST Saathi** answers "what's the GST on this?" for goods sold in India, in English, Hinglish and 12 Indian languages,
from the rate notifications in force on 17 Dec 2026, and checks every answer against the official table.
It is Qwen3.5-2B with a LoRA adapter trained by **Adaption's AutoScientist** on data built with **Adaption's Adaptive Data**.

{"The model card reports a sample of 25 questions per language. This notebook runs every test question instead, on Kaggle's GPUs, from the released files only:" if FULL else "This notebook reruns the evaluation reported in the model card, on Kaggle's GPUs, from the released files only:"}

| Input | Source |
|---|---|
| Adapter | this Kaggle model, [also on Hugging Face]({HF_MODEL}) |
| Questions | the [GST rates dataset](https://www.kaggle.com/datasets/techazsure/gst-rates-india-2026) ([Hugging Face]({HF_DATA})): {QSET} |
| Code | [`scripts/eval_v3.py`]({REPO}/blob/main/scripts/eval_v3.py) from the [GitHub repository]({REPO}), unchanged |

{RUNS_TEXT}

For a question in an Indian script, the model first writes a short English search query; the app searches the
1,541-entry official table with it and the model answers from the entries found. A rate counts as correct only if it
equals the rate in force for that product. Both runs load the model in 8-bit, as in the card.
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
DATA = Path(glob.glob("/kaggle/input/**/test_multilingual.csv", recursive=True)[0]).parent
ADAPTER = next(Path(p).parent for p in sorted(glob.glob("/kaggle/input/**/adapter_config.json", recursive=True))
               if "multimodal_keys" not in p)
BASE = snapshot_download("Qwen/Qwen3.5-2B")
print("data:   ", DATA, sorted(os.listdir(DATA)))
print("adapter:", ADAPTER)
print("code:   ", subprocess.run(["git", "-C", str(REPO), "log", "--oneline", "-1"], capture_output=True, text=True).stdout.strip())
""")

md(f"""
## Run the evaluations

Each run writes every prediction (`kaggle_adapted.jsonl`, `kaggle_base.jsonl`{", and `_messy` / `_messynat` for the WhatsApp-style sets" if FULL else ""}) and a summary to `/kaggle/working/eval`.
This takes about {"three hours" if FULL else "half an hour"}.
""")

code("""
OUT = Path("/kaggle/working/eval"); OUT.mkdir(exist_ok=True)
n_gpu = len(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip().splitlines())
runs = {"adapted": ["v3pipe", BASE, str(ADAPTER)], "base": ["v3pipe", BASE]}
FULL = __FULL__
# WhatsApp-style sets in the dataset: suffix -> (file, the summary part its scores land in)
EXTRA = {sfx: (f, part) for sfx, name, part in (("_messy", "test_messy.csv", "messy"), ("_messynat", "test_messy_native.csv", "native"))
         if (f := next(iter(glob.glob(f"/kaggle/input/**/{name}", recursive=True)), None))}
extra_of = lambda tag: next((x for x in EXTRA if tag.endswith(x)), None)
if FULL:
    for sfx in EXTRA:
        runs.update({f"adapted{sfx}": runs["adapted"], f"base{sfx}": runs["base"]})
procs, tries, t0 = {}, {}, time.time()

def start(i, tag):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(i % max(n_gpu, 1)), PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True",
               TOKENIZERS_PARALLELISM="false")
    which = ["--csv", EXTRA[extra_of(tag)][0]] if extra_of(tag) else ["--english", "--data", str(DATA)] + (["--per-lang", "0"] if FULL else [])
    cmd = [sys.executable, "-I", str(REPO / "scripts/eval_v3.py"), *runs[tag], "--tag", f"kaggle_{tag}", *which, "--out", str(OUT)]
    tries[tag] = tries.get(tag, 0) + 1
    procs[tag] = subprocess.Popen(cmd, stdout=open(OUT / f"{tag}.log", "a"), stderr=subprocess.STDOUT, env=env)

def last_line(tag):
    lines = [l for l in (OUT / f"{tag}.log").read_text().splitlines() if l.strip() and "%|" not in l]
    return lines[-1][:150] if lines else ""

for i, tag in enumerate(runs):
    start(i, tag)
    if n_gpu < 2 and not FULL:
        procs[tag].wait()
    else:
        time.sleep(90)  # let one run load before the next starts (8-bit 2B runs fit two to a T4)
while any(p.poll() is None for p in procs.values()) or any(p.returncode and tries[t] < 2 for t, p in procs.items()):
    for i, (tag, p) in enumerate(list(procs.items())):
        if p.poll() is not None and p.returncode and tries[tag] < 2:
            print(f"{tag} stopped ({last_line(tag)}); starting it again", flush=True)
            start(i, tag)
    time.sleep(120)
    print(f"{(time.time() - t0) / 60:4.0f} min |", " | ".join(f"{t}: {last_line(t)}" for t in procs), flush=True)
for tag, p in procs.items():
    print(tag, "exit code", p.returncode)
    if p.returncode:
        print((OUT / f"{tag}.log").read_text()[-3000:])
runs = {t: a for t, a in runs.items() if (OUT / f"kaggle_{t}_summary.json").exists()}  # report what finished
extra = {(t[:-len(extra_of(t))], extra_of(t)): json.loads((OUT / f"kaggle_{t}_summary.json").read_text()) for t in runs if extra_of(t)}
runs = {t: a for t, a in runs.items() if not extra_of(t)}
""")

md("""
## Results, next to the numbers in the model card

The card's numbers were measured on a 4 GB laptop GPU. Small differences between GPUs are expected
(8-bit kernels and batching are not bit-identical).
""")

code("""
import pandas as pd
card = {"adapted": json.loads((ADAPTER / "eval/v3/__TAG___summary.json").read_text()),
        "base": json.loads((ADAPTER / "eval/v3/base_v3pipe_f_8bit_summary.json").read_text())}
got = {t: json.loads((OUT / f"kaggle_{t}_summary.json").read_text()) for t in runs}

def pick(s, part, key):
    return s[part][key] if s.get(part) else None

rows = []
for t in runs:
    rows.append({"model": "GST Saathi (adapted)" if t == "adapted" else "Base Qwen3.5-2B, same pipeline",
                 "12 languages: rate correct %": pick(got[t], "native", "rate"),
                 "questions": pick(got[t], "native", "n"),
                 "(card, 25 per language)" if FULL else "(card)": pick(card[t], "native", "rate"),
                 "12 languages: HSN %": pick(got[t], "native", "hsn"),
                 "right entry found %": pick(got[t], "native", "retrieved"),
                 "English/Hinglish: rate %": pick(got[t], "english", "rate"),
                 "(card) ": pick(card[t], "english", "rate"),
                 **({"WhatsApp-style: rate %": pick(extra[t, "_messy"], "messy", "rate"),
                     "WhatsApp-style: HSN %": pick(extra[t, "_messy"], "messy", "hsn")} if (t, "_messy") in extra else {}),
                 **({"WhatsApp-style, Indian scripts: rate %": pick(extra[t, "_messynat"], "native", "rate")}
                    if (t, "_messynat") in extra else {}),
                 "minutes": round(got[t]["seconds"] / 60)})
pd.DataFrame(rows).set_index("model").fillna("–")
""")

code("""
NAMES = {"as": "Assamese", "bn": "Bengali", "gu": "Gujarati", "hi": "Hindi", "kn": "Kannada", "ml": "Malayalam",
         "mr": "Marathi", "or": "Odia", "pa": "Punjabi", "ta": "Tamil", "te": "Telugu", "ur": "Urdu", "en": "English/Hinglish"}
by = pd.DataFrame({t: {NAMES.get(k, k): v["rate"] for k, v in got[t]["by_lang"].items()} for t in runs})
by = by.rename(columns={"adapted": "adapted %", "base": "base %"})
for col in ("adapted %", "base %"):
    by[col] = by[col] if col in by else float("nan")
by["gain"] = (by["adapted %"] - by["base %"]).round(1)
by.sort_values("adapted %")
""")

code("""
import matplotlib.pyplot as plt
FULL = __FULL__
langs = by.drop(index="English/Hinglish", errors="ignore").sort_values("adapted %")
fig, ax = plt.subplots(figsize=(8, 6.2))
y = range(len(langs))
ax.barh([i + 0.2 for i in y], langs["base %"], height=0.38, color="#b9c3d0", label="Base Qwen3.5-2B, same pipeline")
ax.barh([i - 0.2 for i in y], langs["adapted %"], height=0.38, color="#257de0", label="GST Saathi (adapted with Adaption)")
for i, (b, a) in enumerate(zip(langs["base %"], langs["adapted %"])):
    ax.text(a + 1, i - 0.2, f"{a:.0f}%", va="center", fontsize=9)
ax.set_yticks(list(y), langs.index)
ax.set_xlim(0, 108)
ax.set_xlabel(f"Correct GST rate, % of {'about 211' if FULL else '25'} questions per language")
ax.set_title("Questions in Indian scripts: correct GST rate (rerun on Kaggle)", loc="left", fontsize=12)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.grid(axis="x", color="#e5e9ef"); ax.set_axisbelow(True)
ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.09), ncol=2, frameon=False)
plt.tight_layout(); plt.savefig("/kaggle/working/results_by_language.png", dpi=150); plt.show()
""")

md("""
## A few answers from the adapted model

`rewrite` is the English search query the model wrote for the question; `retrieved` says whether the right official
entry was among those found.
""")

code("""
pred = pd.read_json(OUT / "kaggle_adapted.jsonl", lines=True)
pd.set_option("display.max_colwidth", 400)
show = pd.concat([pred[pred.lang == l].head(1) for l in ("ta", "hi", "bn", "ur", "en")])
show[["lang", "q", "rewrite", "retrieved", "gold_rate", "rate", "rate_ok", "answer"]]
""")

md(f"""
## Notes

* {"The 25-per-language sample in the model card is a subset of these questions (random_state 0). " if FULL else ""}The rate table, the 2,529 translated test questions and the training data are in the dataset. Every training answer
  was generated from the official table, and every answer Adaption rewrote or translated was checked against it.
* The card also compares Gemma 4 31B and Qwen 3.5 397B answering without the table (42.7% and 45.0% on the 12-language
  set). Those runs call Adaption's hosted models and need an API key, so they are not rerun here; their predictions are
  in the adapter's `eval/v3` folder.
* Code, app and build steps: [GitHub]({REPO}). Model card: [Hugging Face]({HF_MODEL}). Not tax advice.
""")

nb = {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                                   "language_info": {"name": "python"}},
      "nbformat": 4, "nbformat_minor": 5}
OUT.mkdir(exist_ok=True)
(OUT / "gst-saathi-reproduce.ipynb").write_text(json.dumps(nb, indent=1, ensure_ascii=False))
meta = {"id": f"techazsure/{SLUG}", "title": "GST Saathi - full benchmark, every question" if FULL else "GST Saathi - reproduce the benchmark",
        "code_file": "gst-saathi-reproduce.ipynb", "language": "python", "kernel_type": "notebook",
        "is_private": False, "enable_gpu": True, "enable_tpu": False, "enable_internet": True,
        "dataset_sources": ["techazsure/gst-rates-india-2026"], "competition_sources": [], "kernel_sources": [],
        "model_sources": [f"techazsure/gst-saathi/transformers/qwen3.5-2b-lora/{VERSION}"]}
(OUT / "kernel-metadata.json").write_text(json.dumps(meta, indent=1))
for c in cells:
    c["source"] = c["source"].replace("__FULL__", str(FULL))
(OUT / "gst-saathi-reproduce.ipynb").write_text(json.dumps(nb, indent=1, ensure_ascii=False))
print("wrote", OUT)
