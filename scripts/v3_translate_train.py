"""Translate training question/answer pairs into six more Indian languages with a model hosted by Adaption
(Gemma 4 31B), for the v3 training set. A pair is kept only if the translated answer keeps every rate, the
HSN code and the notification numbers of the original. Several pairs go in one request, a few requests at a
time, waiting when the inference rate limit says so; results are appended as they arrive.

  .venv/bin/python -I scripts/v3_translate_train.py [PER_LANG] [BATCH] [WORKERS]
"""
import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
from adaption import Adaption, RateLimitError  # noqa: E402

LANGS = {"kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi (Gurmukhi script)", "or": "Odia",
         "as": "Assamese", "ur": "Urdu"}
PER = int(sys.argv[1]) if len(sys.argv) > 1 else 200
BATCH = int(sys.argv[2]) if len(sys.argv) > 2 else 4
WORKERS = int(sys.argv[3]) if len(sys.argv) > 3 else 3
OUT = ROOT / "data/adaption/train_native_hosted.jsonl"
c = Adaption()
lock = threading.Lock()

PROMPT = """Translate each question and answer about Indian GST below into {lang}. Write each question the way a \
shopkeeper would ask it in {lang}. Keep every number, percentage, HSN code, "CGST", "SGST", "IGST", "GST", "HSN" \
and every notification number such as 9/2025 or 02/2026 exactly as written, and keep "GST: Nil (exempt)" as is. \
Reply with a JSON list only, one object per item, in order: [{{"question": "...", "answer": "..."}}, ...]

{items}"""


def numbers(text: str) -> set[str]:
    t = str(text)
    keep = set(re.findall(r"\d+(?:\.\d+)?\s*%", t)) | set(re.findall(r"\b\d{1,2}/20\d\d\b", t))
    keep |= set(re.findall(r"HSN[^0-9\n]{0,15}(\d{4})", t))
    return {re.sub(r"\s", "", x) for x in keep}


def run(rows, code):
    items = "\n\n".join(f"Item {i + 1}\nQuestion: {r.prompt}\nAnswer:\n{r.completion}" for i, r in enumerate(rows))
    for attempt in range(6):
        try:
            r = c.chat.completions.create(
                model="gemma-4-31b-it", temperature=0, max_tokens=700 * len(rows),
                messages=[{"role": "user", "content": PROMPT.format(lang=LANGS[code], items=items)}])
            txt = r.choices[0].message.content or ""
            out = json.loads(re.search(r"\[.*\]", txt, re.S).group(0))
            res = []
            for src, d in zip(rows, out):
                q, a = str(d.get("question", "")).strip(), str(d.get("answer", "")).strip()
                ok = bool(q and a) and numbers(src.completion) <= numbers(a)
                res.append(dict(prompt=q, completion=a, entry_id=src.entry_id, lang=code, ok=ok, en=src.prompt))
            with lock, OUT.open("a") as f:
                for x in res:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            return
        except RateLimitError as e:
            m = re.search(r"retry after (\d+)", str(e))
            time.sleep(int(m.group(1)) + 2 if m else 60)
        except Exception:  # noqa: BLE001  bad JSON or a transient error: try again
            time.sleep(5)


tr = pd.read_csv(ROOT / "data/processed/final_train_v2b.csv")
test = pd.read_csv(ROOT / "data/processed/test.csv")
en = tr[(tr.lang == "en") & ~tr.prompt.isin(set(test.prompt))].sample(frac=1, random_state=11)
en = en.drop_duplicates("entry_id").reset_index(drop=True)
done = set()
if OUT.exists():
    done = {(json.loads(x)["en"], json.loads(x)["lang"]) for x in OUT.read_text().splitlines() if x.strip()}
jobs = []
for round_ in range(0, PER, BATCH):  # interleave languages so every language gets rows early
    for i, code in enumerate(LANGS):
        start = (i * PER + round_) % len(en)
        rows = [r for r in en.iloc[start:start + BATCH].itertuples() if (r.prompt, code) not in done]
        if rows:
            jobs.append((rows, code))
print(time.strftime("%H:%M:%S"), "requests:", len(jobs), flush=True)
t0 = time.time()
with ThreadPoolExecutor(WORKERS) as ex:
    for n, _ in enumerate(ex.map(lambda j: run(*j), jobs), 1):
        if n % 10 == 0:
            lines = OUT.read_text().splitlines() if OUT.exists() else []
            ok = sum(json.loads(x)["ok"] for x in lines)
            print(time.strftime("%H:%M:%S"), f"{n}/{len(jobs)} requests, {len(lines)} rows, {ok} kept, "
                  f"{int(time.time() - t0)}s", flush=True)
print("finished", flush=True)
