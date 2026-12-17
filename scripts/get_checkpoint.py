"""Download an AutoScientist run's best checkpoint (a Zstandard tar), unpack it safely and remap the adapter
for the text-only model.

  .venv/bin/python -I scripts/get_checkpoint.py TAG [BASE_MODEL_ID]
  -> models/download_TAG/, models/adapter_TAG (original keys), models/adapter_TAG_text (remapped)
"""
import json
import subprocess
import sys
import tarfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption  # noqa: E402

tag = sys.argv[1]
base = sys.argv[2] if len(sys.argv) > 2 else "Qwen/Qwen3.5-2B"
run_id = json.loads((ROOT / "data/state.json").read_text())[f"run_{tag}_id"]
dl = ROOT / f"models/download_{tag}"
dl.mkdir(parents=True, exist_ok=True)
zst, tar = dl / "best-checkpoint.tar.zst", dl / "best-checkpoint.tar"
with Adaption().autoscientist.with_streaming_response.download(run_id) as r:
    r.stream_to_file(zst)
print("downloaded", zst.stat().st_size // 2**20, "MB")
subprocess.run(["zstd", "-d", "-f", str(zst), "-o", str(tar)], check=True)
dst = ROOT / f"models/adapter_{tag}"
dst.mkdir(parents=True, exist_ok=True)
with tarfile.open(tar) as t:
    for m in t.getmembers():  # refuse absolute paths and ".." before extracting
        if m.name.startswith("/") or ".." in Path(m.name).parts:
            raise SystemExit(f"unsafe path in archive: {m.name}")
    t.extractall(dst, filter="data")
print(sorted(p.name for p in dst.iterdir()))
subprocess.run([sys.executable, "-I", str(ROOT / "scripts/remap_adapter.py"), str(dst), str(ROOT / f"models/adapter_{tag}_text"), base],
               check=True)
