"""Optional sign-in for a hosted workspace.

Off by default (a shop computer or phone on the owner's own network). Set one of these to turn it on:
  SAATHI_PASSWORD_HASH  pbkdf2_sha256$<iterations>$<salt>$<hash>, from  python -m app.auth "<password>"
  SAATHI_PASSWORD       the password itself (for a quick private deployment)
Then every /api route except sign-in needs the session cookie: HttpOnly, SameSite=Lax, Secure over HTTPS,
signed with SECRET_KEY (or a random key kept in DATA_DIR/secret.key), valid SESSION_DAYS (default 14).
Changing the password signs every session out. Failed sign-ins are limited to 5 per IP per 5 minutes.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

COOKIE = "saathi_session"
OPEN = {"/api/session", "/api/login", "/api/logout"}
router = APIRouter(prefix="/api", tags=["auth"])
_fails: dict[str, deque] = defaultdict(deque)
_key: bytes | None = None


def hash_password(pw: str, iterations: int = 310_000) -> str:
    salt = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt}${h}"


def _stored() -> str | None:
    return os.getenv("SAATHI_PASSWORD_HASH") or (f"plain${os.environ['SAATHI_PASSWORD']}" if os.getenv("SAATHI_PASSWORD") else None)


def enabled() -> bool:
    return _stored() is not None


def check_password(pw: str) -> bool:
    s = _stored()
    if not s:
        return False
    if s.startswith("plain$"):
        return hmac.compare_digest(pw.encode(), s[6:].encode())
    try:
        algo, it, salt, h = s.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    return hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), int(it)).hex(), h)


def _secret() -> bytes:
    global _key
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"].encode()
    if _key is None:
        p = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[1] / "data/app")) / "secret.key"
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(secrets.token_hex(32))
            p.chmod(0o600)
        _key = p.read_text().strip().encode()
    return _key


def _sign(exp: int) -> str:
    # the stored password is part of the signed message, so changing it ends every session
    msg = f"{exp}|{hashlib.sha256((_stored() or '').encode()).hexdigest()}".encode()
    return hmac.new(_secret(), msg, hashlib.sha256).hexdigest()


def make_token(days: float | None = None) -> str:
    exp = int(time.time() + 86400 * (days if days is not None else float(os.getenv("SESSION_DAYS", "14"))))
    return f"{exp}.{_sign(exp)}"


def valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    exp, sig = token.split(".", 1)
    return exp.isdigit() and int(exp) > time.time() and hmac.compare_digest(sig, _sign(int(exp)))


def allowed(request: Request) -> bool:
    p = request.url.path
    return not enabled() or not p.startswith("/api/") or p in OPEN or valid(request.cookies.get(COOKIE))


class LoginIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=200)


@router.get("/session")
def session(request: Request):
    return {"auth_required": enabled(), "signed_in": not enabled() or valid(request.cookies.get(COOKIE))}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    if not enabled():
        return {"ok": True}
    ip = request.client.host if request.client else "anon"
    q, now = _fails[ip], time.time()
    while q and now - q[0] > 300:
        q.popleft()
    if len(q) >= 5:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    if not check_password(body.password):
        q.append(now)
        raise HTTPException(401, "Wrong password")
    q.clear()
    https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(COOKIE, make_token(), max_age=86400 * int(os.getenv("SESSION_DAYS", "14")), httponly=True,
                        samesite="lax", secure=https, path="/")
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit('usage: python -m app.auth "<password>"   (prints SAATHI_PASSWORD_HASH)')
    print(hash_password(sys.argv[1]))
