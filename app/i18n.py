"""The verified rate, written in the language of the question (templates translated once per language and
checked to be in that language's script; see scripts/v31_templates.py). Deterministic: the numbers come from the
official entry, never from the model."""
import json
from functools import lru_cache
from pathlib import Path

BLOCKS = [("ur", 0x600, 0x6FF), ("hi", 0x900, 0x97F), ("bn", 0x980, 0x9FF), ("pa", 0xA00, 0xA7F),
          ("gu", 0xA80, 0xAFF), ("or", 0xB00, 0xB7F), ("ta", 0xB80, 0xBFF), ("te", 0xC00, 0xC7F),
          ("kn", 0xC80, 0xCFF), ("ml", 0xD00, 0xD7F)]
MARATHI = ("आहे", "किती", "काय", "ळ", "च्या")
ASSAMESE = ("ৰ", "ৱ")


@lru_cache
def templates() -> dict:
    return json.loads((Path(__file__).with_name("answer_templates.json")).read_text())


def detect_lang(text: str) -> str | None:
    """Language of a question written in an Indian script (None for Latin script)."""
    counts: dict[str, int] = {}
    for ch in str(text):
        o = ord(ch)
        for code, lo, hi in BLOCKS:
            if lo <= o <= hi:
                counts[code] = counts.get(code, 0) + 1
    if not counts:
        return None
    code = max(counts, key=counts.get)
    if code == "hi" and any(m in text for m in MARATHI):
        return "mr"
    if code == "bn" and any(m in text for m in ASSAMESE):
        return "as"
    return code


def localize(entry: dict | None, question: str) -> dict | None:
    """{'lang', 'rate_line', 'note'} for the entry's rate in the question's language, or None."""
    lang = detect_lang(question)
    t = templates().get(lang or "")
    if not t or not entry:
        return None
    g, c = float(entry["gst_rate"]), float(entry["cgst_rate"])
    line = (f"GST: Nil (exempt) ({t['nil']})" if g == 0 else
            f"GST: {g:g}% ({t['split'].format(c=f'{c:g}', g=f'{g:g}')})")
    return {"lang": lang, "rate_line": line, "note": t["note"]}
