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
