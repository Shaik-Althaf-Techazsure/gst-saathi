"""v3 data: translate held-out test questions and more training questions into twelve Indian languages
with Adaption Adaptive Data (translate), so the model can be trained and measured on questions asked
in the scripts of twelve Indian languages.

  .venv/bin/python -I scripts/v3_data.py upload      # upload the two source datasets
  .venv/bin/python -I scripts/v3_data.py estimate    # credit estimates, nothing is charged
  .venv/bin/python -I scripts/v3_data.py translate   # launch both translations (charges credits)
  .venv/bin/python -I scripts/v3_data.py wait        # poll, then download to data/adaption/
"""
import io
import json
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

PROC, OUT = ROOT / "data/processed", ROOT / "data/adaption"
LANGS = ["hi", "bn", "mr", "te", "ta", "gu", "kn", "ml", "pa", "or", "as", "ur"]
JOBS = {  # name: (source csv builder, sample_rate)
    "test_native": 1.0,    # every held-out question in every language: the multilingual test set
    "train_native": 0.5,   # half of 1,000 training questions per language: ~6,000 new training rows
}
state_p = ROOT / "data/state.json"
state = json.loads(state_p.read_text())
c = Adaption()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def save():
    state_p.write_text(json.dumps(state, indent=2))


def source(name: str) -> pd.DataFrame:
    if name == "test_native":
        return pd.read_csv(PROC / "test.csv")[["prompt", "completion", "entry_id"]]
    tr = pd.read_csv(PROC / "final_train_v2b.csv")
    test = pd.read_csv(PROC / "test.csv")
    done = set(tr[tr.lang != "en"].entry_id)  # entries Adaption already translated for v2
    en = tr[(tr.lang == "en") & ~tr.prompt.isin(set(test.prompt))]
    en = en.sample(frac=1, random_state=7).drop_duplicates("entry_id")
    en = pd.concat([en[~en.entry_id.isin(done)], en[en.entry_id.isin(done)]])
    return en.head(1000)[["prompt", "completion", "entry_id"]]


def dump(x):
    return json.dumps(x.model_dump() if hasattr(x, "model_dump") else x, default=str, indent=1)[:1500]


cmd = sys.argv[1]
if cmd == "upload":
    for name in JOBS:
        key = f"{name}_src_id"
        if state.get(key):
            continue
        p = PROC / f"{name}_src.csv"
        source(name).to_csv(p, index=False)
        r = c.datasets.upload_file(p, name=f"gst-saathi-{name}-src", processing_mode="raw",
                                   column_mapping={"prompt": "prompt", "completion": "completion"})
        state[key] = r.dataset_id
        save()
        log(name, "uploaded", r.dataset_id)
    for name in JOBS:
        while True:
            s = c.datasets.get_status(state[f"{name}_src_id"]).model_dump()
            log(name, "ingest", s.get("status"))
            if s.get("status") in ("succeeded", "ready", "failed"):
                break
            time.sleep(10)

elif cmd in ("estimate", "translate"):
    for name, rate in JOBS.items():
        if cmd == "translate" and state.get(f"{name}_id"):
            continue
        r = c.datasets.translate(state[f"{name}_src_id"], languages=LANGS, sample_rate=rate,
                                 estimate=cmd == "estimate", idempotency_key=f"gst-saathi-{name}-v3-12l")
        log(name, cmd, dump(r))
        if cmd == "translate":
            d = r.model_dump()
            state[f"{name}_id"] = d.get("dataset_id") or d.get("id")
            save()

elif cmd == "wait":
    pending = [n for n in JOBS if state.get(f"{n}_id")]
    while pending:
        for name in list(pending):
            s = c.datasets.get_status(state[f"{name}_id"]).model_dump()
            log(name, s.get("status"), s.get("progress"))
            if s.get("status") in ("ready", "succeeded", "failed", "cancelled"):
                r = c.datasets.download(state[f"{name}_id"], file_format="csv")
                data = r.read() if hasattr(r, "read") else r.content
                (OUT / f"{name}.csv").write_bytes(data)
                log(name, "downloaded", len(pd.read_csv(io.BytesIO(data))), "rows")
                pending.remove(name)
        if pending:
            time.sleep(30)
