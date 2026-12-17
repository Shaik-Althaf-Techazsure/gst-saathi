"""Grounded prompting: give the model the closest official entries and let it pick and explain.

Shared by the app, the evaluator and the training-data builder so all three see the same prompt.
"""
from .rates import table

SYSTEM_RAG = ("You answer questions about the GST rate currently in force on goods in India. "
              "You are given the closest entries from the official rate notifications. Pick the entry that "
              "matches the goods in the question and answer only from it. Start your answer with one line in "
              "the form 'GST: <rate>% (CGST <x>% + SGST <x>% within a state; IGST <rate>% for inter-state supply)' "
              "or 'GST: Nil (exempt)', then give the HSN code, the entry and its source. If none of the entries "
              "matches, say so.")


def _short(text: str, n: int = 260) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def context(question: str, k: int = 5) -> tuple[str, list[dict]]:
    hits = table().search(question, k)
    return format_entries(hits), hits


def format_entries(hits: list[dict]) -> str:
    lines = []
    for i, e in enumerate(hits, 1):
        rate = "Nil (exempt)" if float(e["gst_rate"]) == 0 else f"{float(e['gst_rate']):g}%"
        lines.append(f"[{i}] {_short(e['description'])} | HSN: {e['hsn'] or '-'} | GST: {rate} | "
                     f"{e['schedule_label']}, S. No. {e['sno']}, Notification No. {e['source']}, "
                     f"in force from {e['effective_label']}")
    return "Official entries:\n" + "\n".join(lines)


def user_message(question: str, k: int = 5) -> str:
    ctx, _ = context(question, k)
    return f"{ctx}\n\nQuestion: {question}"


# ---- v3: questions in any Indian language -------------------------------------------------------
# The official entries are in English, so a question written in Devanagari, Tamil, Bengali... script finds
# few of them by keyword search. v3 first writes the goods as an English search query, then answers from the
# entries that query finds. Both prompts are single user turns, used verbatim in training and in the app.
SYSTEM_V3 = SYSTEM_RAG + " Answer in the language of the question."
REWRITE_V3 = ("Write the goods this GST question is about as a short English search query for the official "
              "rate table: the product name only, in English.\nQuestion: {q}")


def non_latin(text: str) -> bool:
    letters = [ch for ch in str(text) if ch.isalpha()]
    return bool(letters) and sum(ord(ch) > 0x24F for ch in letters) / len(letters) > 0.3


def search_v3(question: str, rewrite: str | None, k: int = 5) -> list[dict]:
    """Keyword search with the English rewrite added (the question keeps any HSN code or Latin words)."""
    return table().search(f"{rewrite} {question}" if rewrite else question, k)


def search_multi(question: str, rewrites: list[str] | None, k: int = 5) -> list[dict]:
    """Search once per English query the model wrote (beam search gives several) and merge the result lists by
    reciprocal rank. On 300 questions in 12 Indian scripts, 3 queries find the right entry 89.3% of the time
    vs 86.0% for one."""
    rewrites = [r for r in dict.fromkeys(rewrites or []) if r]
    if len(rewrites) <= 1:
        return search_v3(question, rewrites[0] if rewrites else None, k)
    score, hit = {}, {}
    for rw in rewrites:
        for rank, h in enumerate(search_v3(question, rw, 10)):
            score[h["entry_id"]] = score.get(h["entry_id"], 0.0) + 1 / (10 + rank)
            hit.setdefault(h["entry_id"], h)
    return [hit[e] for e in sorted(score, key=lambda e: -score[e])[:k]]


def prompt_v3(question: str, hits: list[dict]) -> str:
    return f"{SYSTEM_V3}\n\n{format_entries(hits)}\n\nQuestion: {question}"
