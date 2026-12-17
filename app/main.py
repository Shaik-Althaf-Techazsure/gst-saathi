"""GST Saathi: API + web app.

The adapted model answers in plain language (English, Hinglish, Indian languages);
every answer is checked against the official rate table before it is shown.

Run:  MODEL_ID=Qwen/Qwen3.5-2B ADAPTER_ID=TechAZsure/gst-saathi-qwen3.5-2b LOAD_4BIT=1 \
        uvicorn app.main:app --port 8000
      Without MODEL_ID the app runs in table-only mode.
"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import auth, crm, feedback, gstr1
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
app.include_router(auth.router)
app.include_router(crm.router)
app.include_router(gstr1.router)
app.include_router(feedback.router)


CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'self'; form-action 'self'; "
       "frame-ancestors 'self' https://huggingface.co https://*.hf.space")


@app.middleware("http")
async def _guard(request: Request, call_next):
    """Sign-in (when a password is set), security headers, and revalidated UI files (a new release shows up
    without a hard refresh)."""
    if not auth.allowed(request):
        return JSONResponse(status_code=401, content={"detail": "Sign in to use this workspace"})
    resp = await call_next(request)
    path = request.url.path
    h = resp.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "same-origin")
    h.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
    if not path.startswith(("/docs", "/redoc")):  # Swagger UI loads its own scripts
        h.setdefault("Content-Security-Policy", CSP)
    if path.startswith("/static/"):
        h["Cache-Control"] = "no-cache"
    elif path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")  # business data never sits in a shared cache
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


@app.get("/api/backup")
def backup():
    """A consistent copy of the workspace database (SQLite online backup), to keep or move to another machine."""
    with tempfile.TemporaryDirectory() as d:
        dest = Path(d) / "saathi.db"
        with sqlite3.connect(dest) as out:
            crm.db().backup(out)
        data = dest.read_bytes()
    name = f"gst-saathi-backup-{time.strftime('%Y%m%d-%H%M')}.db"
    return Response(data, media_type="application/vnd.sqlite3", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/sw.js")
def service_worker():
    return FileResponse(STATIC / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})


@app.exception_handler(Exception)
async def _err(_req: Request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal error", "type": type(exc).__name__})
