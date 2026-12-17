"""Adaption pipeline for GST Saathi. Each step is a subcommand; ids are kept in
data/state.json so steps can be re-run or resumed.

  .venv/bin/python -I scripts/pipeline.py models
  .venv/bin/python -I scripts/pipeline.py upload
  .venv/bin/python -I scripts/pipeline.py estimate
  .venv/bin/python -I scripts/pipeline.py adapt          # waits, then downloads
  .venv/bin/python -I scripts/pipeline.py translate      # waits, then downloads
  .venv/bin/python -I scripts/pipeline.py verify         # builds data/processed/final_train.csv
  .venv/bin/python -I scripts/pipeline.py train MODEL_ID # uploads final set raw, starts AutoScientist
  .venv/bin/python -I scripts/pipeline.py status
"""
import io
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

DATA = ROOT / "data"
PROC = DATA / "processed"
OUT = DATA / "adaption"
OUT.mkdir(parents=True, exist_ok=True)
STATE = DATA / "state.json"
state = json.loads(STATE.read_text()) if STATE.exists() else {}
client = Adaption()

LANGS = ["hi", "ta", "bn", "mr", "te", "gu"]
TRANSLATE_RATE = 0.12

BLUEPRINT = """You are GST Saathi, an assistant for Indian shopkeepers, traders and accountants that answers questions about the GST rate currently in force on goods in India.
Rules:
1. The first line of every answer must be exactly in the form "GST: <rate>% (CGST <x>% + SGST <x>% within a state; IGST <rate>% for inter-state supply)" or "GST: Nil (exempt)".
2. Never change any rate, HSN code, serial number, notification number or date in the reference answer. Copy them exactly.
3. Keep the lines HSN, Entry, Source, Change (when present) and Note, in that order.
4. Rewrite questions the way real shopkeepers, traders and accountants ask them: everyday product names, Hinglish, short or chatty phrasing, typos are fine.
5. Reply in the language of the question, but keep the labels GST, HSN, Entry, Source, Change and Note, all numbers and notification numbers in English.
6. Never help evade tax. For borderline classification, advise checking with a GST practitioner."""

BRAND = {"blueprint": BLUEPRINT, "length": "concise"}
MAP = {"prompt": "prompt", "completion": "completion"}


def save():
    STATE.write_text(json.dumps(state, indent=2))


def dump(obj):
    d = obj.model_dump() if hasattr(obj, "model_dump") else obj
    return json.dumps(d, indent=2, default=str)[:3000]


def wait(ds_id, label):
    t0 = time.time()
    while True:
        s = client.datasets.get_status(ds_id)
        st = getattr(s, "status", None) or s.model_dump().get("status")
        print(f"[{label}] {int(time.time()-t0)}s status={st}", flush=True)
        if st in ("ready", "succeeded", "completed", "failed", "cancelled"):
            return st, s
        time.sleep(20)


def download(ds_id, path):
    r = client.datasets.download(ds_id, file_format="csv")
    data = r.read() if hasattr(r, "read") else r.content
    path.write_bytes(data)
    df = pd.read_csv(io.BytesIO(data))
    print(f"downloaded {len(df)} rows -> {path} | columns: {list(df.columns)}")
    return df


cmd = sys.argv[1]

if cmd == "models":
    print(dump(client.autoscientist.list_models()))

elif cmd == "upload":
    src = PROC / "seed_train.csv"
    df = pd.read_csv(src)[["prompt", "completion", "entry_id"]]
    up = PROC / "seed_upload.csv"
    df.to_csv(up, index=False)
    r = client.datasets.upload_file(up, name="gst-saathi-seed")
    print(dump(r))
    state["seed_id"] = r.dataset_id
    save()

elif cmd == "estimate":
    ds = state["seed_id"]
    e1 = client.datasets.adapt(ds, column_mapping=MAP, brand_controls=BRAND,
                               training_type="instruction_dataset", estimate=True)
    print("ADAPT estimate:\n", dump(e1))
    try:
        e2 = client.datasets.translate(ds, languages=LANGS, sample_rate=TRANSLATE_RATE, estimate=True)
        print("TRANSLATE estimate:\n", dump(e2))
    except Exception as ex:  # translate may require an adapted dataset first
        print("translate estimate not available yet:", ex)
    print(dump(client.datasets.get_preprocessing_credits(ds)) if hasattr(client.datasets, "get_preprocessing_credits") else "")

elif cmd == "adapt":
    ds = state["seed_id"]
    if not state.get("adapt_started"):
        r = client.datasets.adapt(ds, column_mapping=MAP, brand_controls=BRAND,
                                  training_type="instruction_dataset")
        print(dump(r))
        state["adapt_started"] = True
        save()
    st, s = wait(ds, "adapt")
    print(dump(s))
    download(ds, OUT / "adapted.csv")

elif cmd == "translate":
    ds = state["seed_id"]
    if not state.get("translated_id"):
        r = client.datasets.translate(ds, languages=LANGS, sample_rate=TRANSLATE_RATE)
        print(dump(r))
        state["translated_id"] = getattr(r, "dataset_id", None) or r.model_dump().get("dataset_id") or r.model_dump().get("id")
        save()
    st, s = wait(state["translated_id"], "translate")
    print(dump(s))
    download(state["translated_id"], OUT / "translated.csv")

elif cmd == "verify":
    seed = pd.read_csv(PROC / "seed_train.csv")
    truth = seed.drop_duplicates("completion").set_index("completion")
    frames = []
    for name in ["translated.csv", "adapted.csv"]:
        p = OUT / name
        if p.exists():
            frames.append(pd.read_csv(p).assign(_src=name))
    raw = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    print("downloaded rows:", len(raw), "| columns:", list(raw.columns))
    pcol = next(c for c in ["enhanced_prompt", "prompt"] if c in raw.columns)
    ccol = next(c for c in ["enhanced_completion", "completion"] if c in raw.columns)
    ocol = "completion" if "completion" in raw.columns and ccol != "completion" else None
    rates = seed.set_index("entry_id").gst_rate.to_dict() if "entry_id" in seed else {}
    rows, fixed, kept = [], 0, 0
    for _, r in raw.iterrows():
        prompt, comp = str(r[pcol]), str(r[ccol])
        eid = r.get("entry_id")
        orig = str(r[ocol]) if ocol else None
        if (pd.isna(eid) or eid not in rates) and orig in truth.index:
            eid = truth.loc[orig, "entry_id"]
        if eid not in rates:
            continue
        g = float(rates[eid])
        want = "Nil" if g == 0 else f"{g:g}%"
        first = comp.strip().splitlines()[0] if comp.strip() else ""
        ok = first.startswith("GST:") and want in first
        if not ok:
            # keep the improved question, restore the verified answer
            comp = seed[seed.entry_id == eid].completion.iloc[0]
            fixed += 1
        else:
            kept += 1
        rows.append(dict(prompt=prompt, completion=comp, entry_id=eid, src=r["_src"],
                         lang=r.get("target_language_code", "en") if "target_language_code" in raw else "en"))
    final = pd.DataFrame(rows).drop_duplicates(["prompt", "completion"])
    # always include the verified seed rows too
    final = pd.concat([final, seed[["prompt", "completion", "entry_id"]].assign(src="seed", lang="en")],
                      ignore_index=True).drop_duplicates(["prompt", "completion"])
    final = final.sample(frac=1, random_state=5).reset_index(drop=True)
    final.to_csv(PROC / "final_train.csv", index=False)
    print(f"verified: kept {kept} adapted answers, restored {fixed} answers from the table")
    print("final rows:", len(final), "\n", final.groupby(["src", "lang"]).size().to_string())

elif cmd == "train":
    model = sys.argv[2]
    iters = float(sys.argv[3]) if len(sys.argv) > 3 else 2
    p = PROC / "final_train.csv"
    pd.read_csv(p)[["prompt", "completion"]].to_csv(PROC / "final_upload.csv", index=False)
    if not state.get("final_id"):
        r = client.datasets.upload_file(PROC / "final_upload.csv", name="gst-saathi-final",
                                        processing_mode="raw", column_mapping=MAP)
        print(dump(r))
        state["final_id"] = r.dataset_id
        save()
    st, s = wait(state["final_id"], "ingest")
    run = client.autoscientist.create(dataset_id=state["final_id"], model=model,
                                      training_method="instruction", max_iterations=iters)
    print(dump(run))
    state["run_id"] = run.id
    save()

elif cmd == "status":
    print(json.dumps(state, indent=2))
    if state.get("run_id"):
        print(dump(client.autoscientist.get(state["run_id"])))
