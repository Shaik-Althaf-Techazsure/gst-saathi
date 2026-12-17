"""Answer reports: the user marks an answer right, or reports it wrong and picks the right official entry.

Each report with a known right entry exports as training rows in the model's own format (app/rag.py):
`grounded` (the entries the app's search finds for the question, the right one always among them -> the answer
generated from the table, never typed by a person) and, for a question in an Indian script, `rewrite`
(question -> the entry's goods as an English search query). scripts/feedback_to_adaption.py uploads them to
Adaption for the next Adaptive Data + AutoScientist round.
"""
from __future__ import annotations

import io
import json
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import crm
from .rag import REWRITE_V3, non_latin, prompt_v3, search_v3
from .rates import table

router = APIRouter(prefix="/api/feedback", tags=["feedback"])
SCHED_NAME = {"I": "Schedule I", "II": "Schedule II", "III": "Schedule III", "IV": "Schedule IV", "V": "Schedule V",
              "VI": "Schedule VI", "EXEMPT": "the Schedule", "EXEMPT_LIST1": "Annexure I (life-saving drugs)",
              "EXEMPT_LIST2": "Annexure II (handmade musical instruments)"}
DATE = {"2025-09-22": "22 Sep 2025", "2026-02-01": "1 Feb 2026", "2026-05-01": "1 May 2026", "2026-11-01": "1 Nov 2026"}
STOP = {"and", "or", "of", "the", "for", "with", "in", "other", "including", "whether", "not", "than", "a", "an"}


def _pct(x: float) -> str:
    return f"{float(x):g}%"


def table_answer(e: dict) -> str:
    """The answer for an official entry, in the training format (scripts/build_dataset.py answer())."""
    g = float(e["gst_rate"])
    lines = ["GST: Nil (exempt)" if g == 0 else
             f"GST: {_pct(g)} (CGST {_pct(e['cgst_rate'])} + SGST {_pct(e['cgst_rate'])} within a state; "
             f"IGST {_pct(g)} for inter-state supply)"]
    if e.get("hsn"):
        lines.append(f"HSN: {e['hsn']}")
    lines.append(f"Entry: {e['description']}")
    when = DATE.get(e.get("effective_from"), e.get("effective_from"))
    lines.append(f"Source: {SCHED_NAME.get(e['schedule'], e['schedule'])}, S. No. {e['sno']}, "
                 f"Notification No. {e['source']}, in force from {when}.")
    if e.get("change_note"):
        lines.append(f"Change: {e['change_note']} (Notification No. {e.get('amended_by') or e['source']}).")
    lines.append("Note: The rate depends on the exact description and HSN classification of your goods; "
                 "check borderline cases with a GST practitioner.")
    return "\n".join(lines)


def phrase(e: dict) -> str:
    """The goods of an entry as a short English search query (the rewrite target, as in training)."""
    d = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", " ".join(str(e["description"]).split()))
    d = re.split(r";|:| other than | excluding | except | but not | whether or not | of a kind ", d)[0]
    words = [w.strip(",.") for w in d.split() if w.strip(",.")][:9]
    while words and words[-1].lower() in STOP:
        words.pop()
    return " ".join(words) or str(e["description"])[:60]


class FeedbackIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)
    answer: str | None = Field(None, max_length=4000)
    status: str | None = Field(None, max_length=20)          # verified / mismatch / unverified / table_only
    shown_entry_id: str | None = None                        # the entry the answer was checked against
    verdict: Literal["correct", "wrong"]
    correct_entry_id: str | None = None                      # for "wrong": the entry that should have been used
    comment: str | None = Field(None, max_length=500)


def _entry(eid: str | None) -> dict | None:
    if not eid:
        return None
    e = table().get(eid)
    if not e:
        raise HTTPException(422, "Unknown official entry")
    return e


@router.post("", status_code=201)
def create(f: FeedbackIn):
    shown, right = _entry(f.shown_entry_id), _entry(f.correct_entry_id)
    if f.verdict == "correct" and not shown:
        raise HTTPException(422, "A correct answer needs the entry it was checked against")
    fid = crm.ex("INSERT INTO feedback (question, answer, status, shown_entry_id, verdict, correct_entry_id, comment, "
                 "created_at) VALUES (?,?,?,?,?,?,?,?)",
                 (f.question.strip(), f.answer, f.status, f.shown_entry_id, f.verdict,
                  (right or {}).get("entry_id") or (shown["entry_id"] if f.verdict == "correct" else None),
                  f.comment, crm._now()))
    return {"id": fid}


@router.get("")
def list_feedback(limit: int = Query(50, le=500)):
    rows = crm.q("SELECT * FROM feedback ORDER BY id DESC LIMIT ?", (limit,))
    for r in rows:
        for k in ("shown_entry_id", "correct_entry_id"):
            e = table().get(r[k]) if r[k] else None
            r[k.replace("_id", "")] = {"entry_id": e["entry_id"], "description": e["description"], "hsn": e["hsn"],
                                        "gst_rate": e["gst_rate"]} if e else None
    counts = crm.q1("SELECT COUNT(*) AS n, SUM(verdict = 'correct') AS correct, SUM(verdict = 'wrong') AS wrong, "
                    "SUM(correct_entry_id IS NOT NULL) AS trainable FROM feedback") or {}
    return {"items": rows, "counts": {k: int(v or 0) for k, v in counts.items()}}


@router.delete("/{fid}", status_code=204)
def delete(fid: int):
    crm.ex("DELETE FROM feedback WHERE id = ?", (fid,))


def training_rows() -> list[dict]:
    rows, seen = [], set()
    for r in crm.q("SELECT * FROM feedback WHERE correct_entry_id IS NOT NULL ORDER BY id"):
        e = table().get(r["correct_entry_id"])
        q = r["question"].strip()
        if not e or (q.lower(), e["entry_id"]) in seen:
            continue
        seen.add((q.lower(), e["entry_id"]))
        latin = not non_latin(q)
        hits = table().search(q, 8) if latin else search_v3(q, phrase(e), 8)
        ctx = [h for h in hits if h["entry_id"] != e["entry_id"]][:4]
        ctx.insert(len(rows) % (len(ctx) + 1), e)          # the right entry at varying positions
        meta = {"verdict": r["verdict"], "entry_id": e["entry_id"], "feedback_id": r["id"]}
        rows.append({"prompt": prompt_v3(q, ctx), "completion": table_answer(e), "task": "grounded", **meta})
        if not latin:
            rows.append({"prompt": REWRITE_V3.format(q=q), "completion": phrase(e), "task": "rewrite", **meta})
    return rows


@router.get("/export")
def export():
    buf = io.StringIO()
    for r in training_rows():
        buf.write(json.dumps(r, ensure_ascii=False) + "\n")
    return Response(buf.getvalue(), media_type="application/x-ndjson",
                    headers={"Content-Disposition": 'attachment; filename="gst_saathi_feedback_training.jsonl"'})
