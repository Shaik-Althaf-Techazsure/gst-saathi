"""Poll an Adaption translate job and download it as CSV.  .venv/bin/python -I scripts/wait_translate.py STATE_KEY OUT.csv"""
import io, json, sys, time
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402
c = Adaption()
ds = json.loads((ROOT / "data/state.json").read_text())[sys.argv[1]]
while True:
    try:
        s = c.datasets.get_status(ds).model_dump()
    except Exception as e:  # noqa: BLE001
        print(time.strftime("%H:%M:%S"), "poll error", str(e)[:200], flush=True); time.sleep(30); continue
    print(time.strftime("%H:%M:%S"), s.get("status"), s.get("progress"), flush=True)
    if s.get("status") in ("ready", "succeeded", "failed", "cancelled"):
        break
    time.sleep(30)
r = c.datasets.download(ds, file_format="csv")
data = r.read() if hasattr(r, "read") else r.content
Path(sys.argv[2]).write_bytes(data)
print(time.strftime("%H:%M:%S"), "downloaded", len(pd.read_csv(io.BytesIO(data))), "rows", flush=True)
