"""Item names as suppliers print them on bills, written by Adaption's Adaptive Data, for the second bill benchmark.

Official entry descriptions ("Butter and other fats and oils derived from milk, including ghee") are not what a bill
says ("COW GHEE 1LTR TIN"). Adaptive Data rewrites a short name of each held-out test entry used in data/bills into
the item line a small Indian supplier would print: shortened words, pack sizes, capitals. Gold rates still come from
the official table (entry_id); a rewrite that names a rate, an HSN code or a brand-like word list is dropped.

  .venv/bin/python -I scripts/bill_names.py launch   # upload the 144 entries, adapt (waits out the rate limit)
  .venv/bin/python -I scripts/bill_names.py fetch    # poll, download, parse -> data/processed/bill_item_names.csv
Then: .venv/bin/python -I scripts/make_bills.py 60 data/bills_printed 2027 --names data/processed/bill_item_names.csv

With --dev, the same for 150 entries OUTSIDE the test set (data/processed/bill_item_names_dev.csv): the item names
the bill check's choices are made on (scripts/bill_names_dev.py), so the test bills are never used for that.
With --train, the same for every other entry outside the test set (879: not the test entries, not those 150), the
item names in v7's training rows (scripts/build_v7.py).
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
sys.path.insert(0, str(ROOT / "scripts"))
load_dotenv(ROOT / ".env")
PROC = ROOT / "data/processed"
DEV = "--dev" in sys.argv
TRAIN = "--train" in sys.argv
SFX = "_dev" if DEV else "_train" if TRAIN else ""
SRC = PROC / f"bill_names{SFX}_src.csv"
RAW = ROOT / f"data/adaption/bill_names{SFX}_adapted.csv"
OUT = PROC / f"bill_item_names{SFX}.csv"
K_SRC, K_ID = f"bill_names{SFX}_src_id", f"bill_names{SFX}_id"
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
CMD = sys.argv[1]

BLUEPRINT = """Each row is one product from India's official GST rate table. The prompt gives its official description; the
completion is a short name for it. Rewrite the completion as the item line a small Indian supplier prints on a bill or
a shop receipt for this product.
Rules:
1. Keep exactly the same product, specific enough to identify it.
2. Write it like a real bill line: 2 to 6 words, shortened words (pcs, pkt, ltr, kg, mtr, nos), a typical pack size,
   quantity or grade, sometimes in CAPITALS, little punctuation. Mix styles across rows.
3. Never include a GST rate, a percentage, an HSN code, a price or a notification.
4. No brand names or company names.
5. Reply with the item line only."""


# Read by hand against the official descriptions: these rewrites name a different product, so the entry's rate would
# not be the right answer for them.
REVIEW_DROP = {
    "2404 11 00": "E-LIQUID FOR VAPE: nicotine e-liquid is not a product containing tobacco",
    "2404 19 00": "VAPE JUICE: not clearly a tobacco or nicotine-substitute product",
    "2524": "ASBESTOS SHEETS: asbestos-cement sheets are another heading; the entry is raw asbestos",
    "9404 coir": "COIR MATS: coir floor mats are another heading; the entry is coir bedding products",
}


def dropped(entry_id, bill_name, t) -> bool:
    hsn, desc = str(t.loc[entry_id, "hsn"]), str(t.loc[entry_id, "description"])
    return (hsn.startswith(("2404 11 00", "2404 19 00")) or hsn == "2524"
            or (desc.startswith("Coir products") and "MAT" in bill_name.upper()))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def source() -> pd.DataFrame:
    import make_bills as mb
    t = pd.read_csv(PROC / "rate_table.csv", dtype=str).set_index("entry_id")
    rows = []
    items = mb.pool(dev=DEV or TRAIN)
    if TRAIN:  # every non-test entry except the 150 the dev names were written for
        dev_ids = set(pd.read_csv(PROC / "bill_names_dev_src.csv").entry_id)
        items = [it for it in items if it["entry_id"] not in dev_ids]
    if DEV:
        import random
        random.Random(5).shuffle(items)
        items = items[:150]
    for it in items:
        desc = t.loc[it["entry_id"], "description"]
        rows.append({"prompt": f"Official description: {desc}", "completion": it["name"], "entry_id": it["entry_id"]})
    return pd.DataFrame(rows)


def bill_name(row):
    """The rewritten item line from Adaptive Data's output, or None when it is unusable."""
    text = row.get("enhanced_completion")
    if not isinstance(text, str) or not text.strip():
        return None
    line = text.strip().split("\n")[0].strip().strip('"').strip()
    line = re.sub(r"^(?:item(?: line)?|bill line|completion)\s*:\s*", "", line, flags=re.I).strip()
    if not 3 <= len(line) <= 40 or re.search(r"%|\bGST\b|\bHSN\b|₹|\bRs\.?\b|notification", line, re.I):
        return None
    return line


if CMD == "launch":
    from adaption import Adaption
    c = Adaption()
    if not state.get(K_SRC):
        source().to_csv(SRC, index=False)
        r = c.datasets.upload_file(SRC, name=f"gst-saathi-bill-item-names{SFX}-src")
        state[K_SRC] = r.dataset_id
        state_p.write_text(json.dumps(state, indent=2))
        log("uploaded", r.dataset_id, len(pd.read_csv(SRC)), "rows")
    ds = state[K_SRC]
    while c.datasets.get_status(ds).model_dump().get("status") not in ("ready", "succeeded", "awaiting_input"):
        time.sleep(15)
    kw = dict(column_mapping={"prompt": "prompt", "completion": "completion"},
              brand_controls={"blueprint": BLUEPRINT, "length": "concise"}, training_type="instruction_dataset",
              job_specification={"max_rows": len(pd.read_csv(SRC)), "idempotency_key": f"gst-saathi-bill-names{SFX}-v1"})
    est = c.datasets.adapt(ds, estimate=True, **kw)
    log("estimate:", json.dumps(est.model_dump(), default=str)[:600])
    for attempt in range(8):
        try:
            r = c.datasets.adapt(ds, **kw)
            log("launched:", json.dumps(r.model_dump(), default=str)[:600])
            state[K_ID] = r.dataset_id or ds
            state_p.write_text(json.dumps(state, indent=2))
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
    ds = state.get(K_ID) or state[K_SRC]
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
    log(f"downloaded {len(pd.read_csv(io.BytesIO(data)))} rows")

if CMD in ("fetch", "parse"):
    df = pd.read_csv(RAW)
    df["bill_name"] = df.apply(bill_name, axis=1)
    src = pd.read_csv(SRC)
    out = df.dropna(subset=["bill_name"]).merge(src.rename(columns={"completion": "short_name"})[["entry_id", "short_name"]],
                                                on="entry_id")[["entry_id", "short_name", "bill_name"]].drop_duplicates("entry_id")
    t = pd.read_csv(PROC / "rate_table.csv", dtype=str).set_index("entry_id")
    gone = out.apply(lambda x: dropped(x.entry_id, x.bill_name, t), axis=1) if len(out) else out.entry_id.isna()
    log("dropped after review:", out[gone].bill_name.tolist())
    out = out[~gone]
    out.to_csv(OUT, index=False)
    log(f"{len(out)} of {len(src)} item names kept -> {OUT}")
    print(out.sample(min(15, len(out)), random_state=1).to_string()[:2500])
