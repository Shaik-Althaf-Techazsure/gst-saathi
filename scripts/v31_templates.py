"""v3.1: translate the two fixed parts of a GST Saathi answer into 12 languages (hosted Gemma 4 31B on Adaption),
so native-script answers can be generated from the table like the English ones.

  .venv/bin/python -I scripts/v31_templates.py   -> data/processed/answer_templates.json
"""
import json
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
from adaption import Adaption, RateLimitError  # noqa: E402


NAMES = {"hi": "Hindi", "bn": "Bengali", "mr": "Marathi", "te": "Telugu", "ta": "Tamil", "gu": "Gujarati",
         "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi (Gurmukhi script)", "or": "Odia",
         "as": "Assamese", "ur": "Urdu"}
SRC = {
    "split": "CGST {c}% + SGST {c}% within a state; IGST {g}% for inter-state supply",
    "nil": "exempt, no GST is charged",
    "note": "The rate depends on the exact description and HSN classification of your goods; "
            "check borderline cases with a GST practitioner.",
}
BLOCK = {"hi": (0x900, 0x97F), "mr": (0x900, 0x97F), "bn": (0x980, 0x9FF), "as": (0x980, 0x9FF), "pa": (0xA00, 0xA7F),
         "gu": (0xA80, 0xAFF), "or": (0xB00, 0xB7F), "ta": (0xB80, 0xBFF), "te": (0xC00, 0xC7F), "kn": (0xC80, 0xCFF),
         "ml": (0xD00, 0xD7F), "ur": (0x600, 0x6FF)}
KEEP = re.compile(r"CGST|SGST|IGST|GST|HSN|\{c\}|\{g\}")


def in_script(text, code):
    """Every letter outside the kept tokens is in the language's own Unicode block."""
    lo, hi = BLOCK[code]
    letters = [ch for ch in KEEP.sub("", text) if ch.isalpha()]
    return bool(letters) and all(lo <= ord(ch) <= hi or ord(ch) in (0x200C, 0x200D) for ch in letters)


PROMPT = """Translate these three strings into {lang}, written in its own script, for Indian shopkeepers.
Keep these tokens exactly as they are: CGST, SGST, IGST, GST, HSN, {{c}}, {{g}}, %.
Use no English words other than those tokens{extra}. Return only JSON with the keys "split", "nil", "note".

{src}"""

c = Adaption()
out_p = ROOT / "data/processed/answer_templates.json"
out = json.loads(out_p.read_text()) if out_p.exists() else {}
for code, lang in NAMES.items():
    if code in out and all(in_script(out[code][k], code) for k in ("split", "nil", "note")):
        continue
    out.pop(code, None)
    for attempt in range(6):
        try:
            r = c.chat.completions.create(model="gemma-4-31b-it", temperature=0, max_tokens=600, messages=[
                {"role": "user", "content": PROMPT.format(lang=lang, src=json.dumps(SRC, indent=1),
                                                               extra=" (Urdu must be in the Perso-Arabic Nastaliq script, not Devanagari)" if code == "ur" else "")}])
            txt = r.choices[0].message.content
            t = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            ok = (t["split"].count("{c}") == 2 and t["split"].count("{g}") == 1
                  and all(k in t["split"] for k in ("CGST", "SGST", "IGST"))
                  and "HSN" in t["note"] and all(in_script(t[k], code) for k in ("split", "nil", "note")))
            if ok:
                out[code] = t
                break
            print(code, "rejected:", t, flush=True)
        except RateLimitError:
            time.sleep(60)
        except Exception as e:  # noqa: BLE001
            print(code, "error:", str(e)[:200], flush=True)
            time.sleep(5)
    print(code, out.get(code), flush=True)
    out_p.write_text(json.dumps(out, ensure_ascii=False, indent=1))
print("languages:", len(out))
