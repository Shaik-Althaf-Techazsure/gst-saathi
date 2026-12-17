"""Messy-input test set: Adaptive Data rewrites the 211 held-out questions the way shopkeepers type them on
WhatsApp (romanized Hinglish, typos, shorthand). The gold answer stays the official entry (entry_id).

  .venv/bin/python -I scripts/messy_test.py launch     # upload, quote, adapt (waits out the launch rate limit)
  .venv/bin/python -I scripts/messy_test.py fetch      # poll, download, write data/processed/test_messy.csv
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

c = Adaption()
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
RAW = ROOT / "data/adaption/test_messy_adapted.csv"
OUT = ROOT / "data/processed/test_messy.csv"

BLUEPRINT = """You rewrite questions about India's GST rates the way small shopkeepers and traders actually type them on WhatsApp.
Rules for the question:
1. Keep exactly the same product, specific enough to identify it (keep its material, type, size or use when the original gives them).
2. Write it like a real message: short, informal, mostly lowercase, little punctuation. Mix styles across rows:
   romanized Hindi/Hinglish ("bhai", "kitna", "lagega", "pe", "h", "kya"), plain broken English, common
   abbreviations ("pls", "rate?", "gst kitna"), and an occasional spelling mistake in an everyday word or product name.
3. Use the everyday or trade name of the product when one exists, but do not change what the product is.
4. Never include the answer, the rate, the HSN code or the notification in the question.
Rules for the answer:
5. Keep the reference answer's facts exactly: every rate, HSN code, serial number, notification number and date.
6. The first line stays "GST: <rate>% (CGST <x>% + SGST <x>% within a state; IGST <rate>% for inter-state supply)" or "GST: Nil (exempt)"."""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def save():
    state_p.write_text(json.dumps(state, indent=2))


if sys.argv[1] == "launch":
    if not state.get("messy_src_id"):
        test = pd.read_csv(ROOT / "data/processed/test.csv")
        up = ROOT / "data/processed/test_messy_src.csv"
        test[["prompt", "completion", "entry_id"]].to_csv(up, index=False)
        r = c.datasets.upload_file(up, name="gst-saathi-test-messy-src")
        state["messy_src_id"] = r.dataset_id
        save()
        log("uploaded", state["messy_src_id"])
    ds = state["messy_src_id"]
    while c.datasets.get_status(ds).model_dump().get("status") not in ("ready", "succeeded", "awaiting_input"):
        time.sleep(15)
    kw = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
              brand_controls={"blueprint": BLUEPRINT, "length": "concise"}, training_type="instruction_dataset",
              job_specification={"max_rows": 211, "idempotency_key": "gst-saathi-messy-test-v1"})
    est = c.datasets.adapt(ds, estimate=True, **kw)
    log("estimate:", json.dumps(est.model_dump(), default=str)[:600])
    for attempt in range(6):
        try:
            r = c.datasets.adapt(ds, **kw)
            log("launched:", json.dumps(r.model_dump(), default=str)[:600])
            state["messy_launched"] = True
            state["messy_id"] = r.dataset_id or ds
            save()
            break
        except Exception as e:
            msg = str(e)
            log("launch failed:", msg[:300])
            m = re.search(r"Retry after (\d+) seconds", msg)
            if not m:
                sys.exit(1)
            time.sleep(int(m.group(1)) + 30)

elif sys.argv[1] == "fetch":
    ds = state.get("messy_id") or state["messy_src_id"]
    while True:
        s = c.datasets.get_status(ds).model_dump()
        log("status", s.get("status"), "progress", s.get("progress"))
        if s.get("status") in ("ready", "succeeded", "failed", "cancelled"):
            break
        time.sleep(60)
    resp = c.datasets.download(ds, file_format="csv")
    data = resp.read() if hasattr(resp, "read") else resp.content
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_bytes(data)
    df = pd.read_csv(io.BytesIO(data))
    log(f"downloaded {len(df)} rows; columns {list(df.columns)}")

    def messy_q(row):
        p = row.get("enhanced_prompt")
        if isinstance(p, str) and p.strip():
            return p.strip()
        ec = str(row.get("enhanced_completion", "") or "").strip()
        head = re.split(r"\n\s*\n|\n(?=GST:)", ec)[0].strip()  # the rewritten question comes before the answer
        head = re.sub(r"^\s*Question:\s*", "", head).strip()
        return head if head and not head.startswith("GST:") and len(head) <= 400 else None

    test = pd.read_csv(ROOT / "data/processed/test.csv")
    df["messy"] = df.apply(messy_q, axis=1)
    df = df.dropna(subset=["messy"]).merge(test[["prompt", "entry_id", "gst_rate", "hsn"]], on=["prompt", "entry_id"])
    df = df[df.messy.str.strip().str.lower() != df.prompt.str.strip().str.lower()]
    out = df.rename(columns={"prompt": "original_question", "messy": "prompt"})[
        ["prompt", "original_question", "entry_id", "gst_rate", "hsn"]]
    out.to_csv(OUT, index=False)
    log(f"{len(out)} messy questions -> {OUT}")
    print(out.sample(min(8, len(out)), random_state=1)[["prompt", "original_question"]].to_string()[:3000])
