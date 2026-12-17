"""GST Saathi: API + web app.

The adapted model answers in plain language (English, Hinglish, Indian languages);
every answer is checked against the official rate table before it is shown.

Run:  MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b LOAD_4BIT=1 \
        uvicorn app.main:app --port 8000
      Without MODEL_ID the app runs in table-only mode.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import crm
from .calc import calculate
from .i18n import localize
from .model import ground_answer, Model, verify
from .rates import table

STATIC = Path(__file__).parent / "static"
MODEL = Model()
ASK_LIMIT = int(os.getenv("ASK_LIMIT_PER_MIN", "20"))
_hits: dict[str, deque] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    table()  # load + index the rate table once
    crm.db()  # open the workspace database (seeds the demo business on first run)
    if os.getenv("LOAD_IN_BACKGROUND") == "1":  # serve the workspace and table answers while the model loads
        threading.Thread(target=MODEL.load, daemon=True).start()
    else:
        await run_in_threadpool(MODEL.load)
    yield


app = FastAPI(title="GST Saathi", version="1.0.0", lifespan=lifespan,
              description="GST rates on goods in force in India, answered by an adapted small model "
                          "and verified against the official notifications.")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(crm.router)


@app.middleware("http")
async def _revalidate_static(request: Request, call_next):
    """Browsers revalidate the UI files (cheap 304s), so a new release shows up without a hard refresh."""
    resp = await call_next(request)
    if request.url.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp


def _rate_limited(ip: str) -> bool:
    now, q = time.time(), _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= ASK_LIMIT:
        return True
    q.append(now)
    return False


class AskIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=500)


class CalcIn(BaseModel):
    amount: float = Field(..., gt=0, le=1e12)
    rate: float = Field(..., ge=0, le=100)
    inclusive: bool = False
    supply: Literal["intra", "inter"] = "intra"


@app.get("/health")
def health():
    return {"ok": True, "model_loaded": MODEL.ready, "model_loading": MODEL.loading, "version": os.getenv("MODEL_VERSION"),
            "model": MODEL.model_id, "adapter": MODEL.adapter_id,
            "grounded": MODEL.grounded, "pipeline": MODEL.pipeline, "model_error": MODEL.error, "entries": table().n}


@app.get("/api/meta")
def meta():
    return {**table().meta(), "model": {"loaded": MODEL.ready, "base": MODEL.model_id, "adapter": MODEL.adapter_id, "grounded": MODEL.grounded}}


@app.post("/api/ask")
async def ask(body: AskIn, request: Request):
    ip = request.client.host if request.client else "anon"
    if _rate_limited(ip):
        raise HTTPException(429, "Too many questions in a minute. Please wait a moment.")
    answer, secs, query = (None, 0.0, None)
    if MODEL.ready:
        answer, secs, query = await run_in_threadpool(MODEL.generate, body.question)
    out = verify(table(), body.question, answer, query)
    shown = ground_answer(answer, out.get("verified_entry")) if out.get("status") == "verified" else answer
    try:
        crm.log_activity(body.question, out, shown)
    except Exception:  # the answer matters more than the log
        pass
    # questions in an Indian script also get the official rate in their own language (numbers from the entry)
    official = out.get("verified_entry") or (out.get("suggested_entry") if out.get("status") in ("mismatch", "table_only") else None)
    return {"question": body.question, "answer": shown, "model_answer": answer, "seconds": round(secs, 2),
            "search_query": query, "localized": localize(official, body.question), **out}


@app.get("/api/rates")
def rates(q: str = "", rate: float | None = None, changed: bool = False,
          limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0)):
    return table().browse(q=q, rate=rate, changed=changed, limit=limit, offset=offset)


@app.get("/api/rates/{entry_id:path}")
def rate_entry(entry_id: str):
    e = table().get(entry_id)
    if not e:
        raise HTTPException(404, "No such entry")
    return e


@app.get("/api/changes")
def changes():
    return table().changes()


@app.post("/api/calc")
def calc(body: CalcIn):
    return calculate(body.amount, body.rate, body.inclusive, body.supply)


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(Exception)
async def _err(_req: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal error", "type": type(exc).__name__})
