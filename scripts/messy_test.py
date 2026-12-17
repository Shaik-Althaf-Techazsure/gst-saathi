"""WhatsApp-style questions from Adaptive Data: the same questions, typed the way shopkeepers type them on WhatsApp
(romanized Hinglish, typos, shorthand). Gold answers always come from the official table (entry_id), never from
Adaption's rewritten answer.

  test   the 211 held-out questions -> data/processed/test_messy.csv (the third test set)
  train  English training questions for goods NOT in the test set -> data/processed/train_messy.csv (v6 data)

  .venv/bin/python -I scripts/messy_test.py launch [test|train]   # upload, quote, adapt (waits out the rate limit)
  .venv/bin/python -I scripts/messy_test.py fetch [test|train]    # poll, download, parse
  .venv/bin/python -I scripts/messy_test.py parse [test|train]    # re-parse the downloaded file only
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
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
PROC = ROOT / "data/processed"
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
CMD = sys.argv[1]
SPLIT = sys.argv[2] if len(sys.argv) > 2 else "test"
TRAIN_ROWS = 2000
CFG = {
    "test": dict(src_key="messy_src_id", id_key="messy_id", name="gst-saathi-test-messy-src", rows=211,
                 idem="gst-saathi-messy-test-v1", raw=ROOT / "data/adaption/test_messy_adapted.csv",
                 src=PROC / "test_messy_src.csv", out=PROC / "test_messy.csv"),
    "train": dict(src_key="messy_train_src_id", id_key="messy_train_id", name="gst-saathi-train-messy-src",
                  rows=TRAIN_ROWS, idem="gst-saathi-messy-train-v1", raw=ROOT / "data/adaption/train_messy_adapted.csv",
                  src=PROC / "train_messy_src.csv", out=PROC / "train_messy.csv"),
    # the 300 questions in 12 Indian scripts that the benchmark scores (25 per language), typed WhatsApp-style
    "native": dict(src_key="messy_native_src_id", id_key="messy_native_id", name="gst-saathi-test-messy-native-src",
                   rows=300, idem="gst-saathi-messy-native-v1", raw=ROOT / "data/adaption/test_messy_native_adapted.csv",
                   src=PROC / "test_messy_native_src.csv", out=PROC / "test_messy_native.csv"),
}[SPLIT]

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


BLUEPRINT_NATIVE = """You rewrite questions about India's GST rates the way people in India actually type them on WhatsApp in their
own language. The question is in an Indian language and script (Hindi, Bengali, Marathi, Telugu, Tamil, Gujarati,
Kannada, Malayalam, Punjabi, Odia, Assamese or Urdu).
Rules for the question:
1. Keep the SAME language and the SAME script as the original question. Do not translate it and do not romanize it.
2. Keep exactly the same product, specific enough to identify it (keep its material, type, size or use when the
   original gives them).
3. Write it like a real message: short, informal, little punctuation. Mix styles across rows: everyday words instead
   of formal ones, common English words as people use them ("GST", "rate", "bill", "percent", written in the
   script or in Latin letters), shortened forms, and an occasional spelling slip in an everyday word.
4. Never include the answer, the rate, the HSN code or the notification in the question.
Rules for the answer:
5. Keep the reference answer's facts exactly: every rate, HSN code, serial number, notification number and date."""


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def save():
    state_p.write_text(json.dumps(state, indent=2))


def source() -> pd.DataFrame:
    """prompt (question), completion (verified table answer), entry_id."""
    if SPLIT == "test":
        return pd.read_csv(PROC / "test.csv")[["prompt", "completion", "entry_id"]]
    if SPLIT == "native":  # same rows and sample as scripts/eval_v3.py (25 per language, random_state 0)
        test = pd.read_csv(PROC / "test.csv")
        nat = pd.read_csv(ROOT / "data/adaption/test_native.csv")
        orig = nat[nat.target_language_code == "original"].set_index("translation_join_id").original_prompt
        nat = nat[nat.target_language_code != "original"].copy()
        nat["en"] = nat.translation_join_id.map(orig)
        nat = nat.merge(test[["prompt", "completion", "entry_id", "gst_rate", "hsn"]], left_on="en", right_on="prompt",
                        how="inner", suffixes=("_n", ""))
        nat = nat.rename(columns={"original_prompt": "q", "target_language_code": "lang"})
        nat = nat.groupby("lang").sample(n=min(25, nat.groupby("lang").size().min()), random_state=0)
        return nat.rename(columns={"prompt": "english_question", "q": "prompt"})[
            ["prompt", "completion", "entry_id", "lang", "gst_rate", "hsn", "english_question"]]
    tr = pd.read_csv(PROC / "final_train_v2b.csv")
    test_ids = set(pd.read_csv(PROC / "test.csv").entry_id)
    seed = tr[(tr.src == "seed") & (tr.lang == "en") & ~tr.entry_id.isin(test_ids)]
    seed = seed.sample(frac=1, random_state=21)
    first = seed.drop_duplicates("entry_id")                     # every non-test entry once, then a second question
    rest = seed.drop(first.index).drop_duplicates("entry_id")
    return pd.concat([first, rest]).head(TRAIN_ROWS)[["prompt", "completion", "entry_id"]]


def _nums(text, pct=False):
    """Numbers in a text, with Indian-script digits read as digits; pct=True: only those followed by %."""
    import unicodedata
    t = "".join(str(unicodedata.digit(ch)) if ch.isdigit() else ch for ch in str(text))
    return set(re.findall(r"(\d+(?:\.\d+)?)\s*%" if pct else r"\d+(?:\.\d+)?", t))


def leaks(question, original):
    """True when the rewrite added a number (a rate, HSN or notification the user never typed) or kept only some
    of the original's rate options ("5% or 18%?" -> "GST is 5%")."""
    if _nums(question) - _nums(original):
        return True
    p = _nums(question, True)
    return bool(p) and p != _nums(original, True)


def messy_q(row):
    """The rewritten question from Adaption's output: it sits before the answer in enhanced_completion."""
    p = row.get("enhanced_prompt")
    text = p if isinstance(p, str) and p.strip() else str(row.get("enhanced_completion", "") or "")
    head = re.split(r"\n\s*\n|\n(?=\s*(?:A:|Answer:|GST:))", text.strip())[0].strip()
    head = re.sub(r"^\s*(?:Q|Question)\s*:\s*", "", head).strip()
    if not head or head.startswith("GST:") or len(head) > 400:
        return None
    if re.search(r"\bGST:\s", head):  # an answer line leaked into the question
        return None
    if SPLIT == "native":
        from app.rag import non_latin
        if not non_latin(head):  # romanized or translated to English: not this set
            return None
        if "\n" in head or leaks(head, row.get("prompt", "")):
            return None
    return head


if CMD == "launch":
    from adaption import Adaption
    c = Adaption()
    if not state.get(CFG["src_key"]):
        source().to_csv(CFG["src"], index=False)
        r = c.datasets.upload_file(CFG["src"], name=CFG["name"])
        state[CFG["src_key"]] = r.dataset_id
        save()
        log("uploaded", r.dataset_id, len(pd.read_csv(CFG["src"])), "rows")
    ds = state[CFG["src_key"]]
    while c.datasets.get_status(ds).model_dump().get("status") not in ("ready", "succeeded", "awaiting_input"):
        time.sleep(15)
    kw = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
              brand_controls={"blueprint": BLUEPRINT_NATIVE if SPLIT == "native" else BLUEPRINT, "length": "concise"},
              training_type="instruction_dataset",
              job_specification={"max_rows": CFG["rows"], "idempotency_key": CFG["idem"]})
    est = c.datasets.adapt(ds, estimate=True, **kw)
    log("estimate:", json.dumps(est.model_dump(), default=str)[:600])
    for attempt in range(8):
        try:
            r = c.datasets.adapt(ds, **kw)
            log("launched:", json.dumps(r.model_dump(), default=str)[:600])
            state[CFG["id_key"]] = r.dataset_id or ds
            save()
            break
        except Exception as e:
            msg = str(e)
            log("launch failed:", msg[:300])
            m = re.search(r"Retry after (\d+) seconds", msg)
            if not m:
                sys.exit(1)
            time.sleep(int(m.group(1)) + 30)

if CMD == "fetch":
    from adaption import Adaption
    c = Adaption()
    ds = state.get(CFG["id_key"]) or state[CFG["src_key"]]
    while True:
        s = c.datasets.get_status(ds).model_dump()
        log("status", s.get("status"), "progress", s.get("progress"))
        if s.get("status") in ("ready", "succeeded", "failed", "cancelled"):
            break
        time.sleep(60)
    resp = c.datasets.download(ds, file_format="csv")
    data = resp.read() if hasattr(resp, "read") else resp.content
    CFG["raw"].parent.mkdir(parents=True, exist_ok=True)
    CFG["raw"].write_bytes(data)
    log(f"downloaded {len(pd.read_csv(io.BytesIO(data)))} rows")

if CMD in ("fetch", "parse"):
    df = pd.read_csv(CFG["raw"])
    df = df.drop(columns=[c for c in ("lang", "gst_rate", "hsn", "english_question") if c in df])  # gold comes from src
    src = source() if SPLIT == "native" or not CFG["src"].exists() else pd.read_csv(CFG["src"])
    df["messy"] = df.apply(messy_q, axis=1)
    df = df.dropna(subset=["messy"]).merge(src[["prompt", "completion", "entry_id"]].rename(columns={"completion": "answer"}),
                                          on=["prompt", "entry_id"])
    df = df[df.messy.str.strip().str.lower() != df.prompt.str.strip().str.lower()].drop_duplicates(["messy"])
    if SPLIT == "native":
        gold = src[["prompt", "entry_id", "lang", "gst_rate", "hsn"]]
        out = df.merge(gold, on=["prompt", "entry_id"]).rename(columns={"prompt": "original_question", "messy": "prompt"})[
            ["prompt", "original_question", "lang", "entry_id", "gst_rate", "hsn"]]
    elif SPLIT == "test":
        gold = pd.read_csv(PROC / "test.csv")[["prompt", "entry_id", "gst_rate", "hsn"]]
        out = df.merge(gold, on=["prompt", "entry_id"]).rename(columns={"prompt": "original_question", "messy": "prompt"})[
            ["prompt", "original_question", "entry_id", "gst_rate", "hsn"]]
    else:
        out = df.rename(columns={"prompt": "original_question", "messy": "prompt"})[
            ["prompt", "original_question", "answer", "entry_id"]]
    out.to_csv(CFG["out"], index=False)
    log(f"{len(out)} WhatsApp-style questions -> {CFG['out']}")
    print(out.sample(min(6, len(out)), random_state=1)[["prompt", "original_question"]].to_string()[:2000])
