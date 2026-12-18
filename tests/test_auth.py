"""Sign-in (off unless a password is set), security headers, backup, and the installable-app files."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_open_without_password(client, monkeypatch):
    monkeypatch.delenv("SAATHI_PASSWORD", raising=False)
    monkeypatch.delenv("SAATHI_PASSWORD_HASH", raising=False)
    assert client.get("/api/session").json() == {"auth_required": False, "signed_in": True}
    assert client.get("/api/products").status_code == 200


@pytest.mark.parametrize("kind", ["plain", "hash"])
def test_password_protects_api(client, monkeypatch, kind):
    monkeypatch.delenv("SAATHI_PASSWORD", raising=False)
    monkeypatch.delenv("SAATHI_PASSWORD_HASH", raising=False)
    if kind == "plain":
        monkeypatch.setenv("SAATHI_PASSWORD", "chai-at-4pm")
    else:
        monkeypatch.setenv("SAATHI_PASSWORD_HASH", auth.hash_password("chai-at-4pm", iterations=1000))
    assert client.get("/api/products").status_code == 401
    assert client.get("/health").status_code == 200 and client.get("/").status_code == 200   # shell + health stay open
    assert client.get("/api/session").json() == {"auth_required": True, "signed_in": False}
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    r = client.post("/api/login", json={"password": "chai-at-4pm"})
    assert r.status_code == 200 and "httponly" in r.headers["set-cookie"].lower() and "samesite=lax" in r.headers["set-cookie"].lower()
    assert client.get("/api/products").status_code == 200
    client.post("/api/logout")
    assert client.get("/api/products").status_code == 401


def test_sessions_end_when_password_changes_or_expire(monkeypatch):
    monkeypatch.setenv("SAATHI_PASSWORD", "one")
    tok = auth.make_token()
    tampered = tok[:-1] + ("1" if tok[-1] == "0" else "0")  # always a different last character
    assert auth.valid(tok) and not auth.valid(auth.make_token(days=-1)) and not auth.valid(tampered)
    monkeypatch.setenv("SAATHI_PASSWORD", "two")
    assert not auth.valid(tok)


def test_login_attempts_limited(client, monkeypatch):
    monkeypatch.setenv("SAATHI_PASSWORD", "secret-ish")
    auth._fails.clear()
    codes = [client.post("/api/login", json={"password": "nope"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    auth._fails.clear()


def test_headers_backup_and_pwa(client, monkeypatch, tmp_path):
    monkeypatch.delenv("SAATHI_PASSWORD", raising=False)
    monkeypatch.delenv("SAATHI_PASSWORD_HASH", raising=False)
    r = client.get("/")
    assert "script-src 'self'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/api/products").headers["cache-control"] == "no-store"
    b = client.get("/api/backup")
    assert b.status_code == 200 and b.content[:16] == b"SQLite format 3\x00"
    (tmp_path / "x.db").write_bytes(b.content)
    with sqlite3.connect(tmp_path / "x.db") as con:
        assert con.execute("SELECT COUNT(*) FROM invoices").fetchone()[0] > 0
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.headers["content-type"]
    m = client.get("/static/manifest.webmanifest").json()
    assert m["display"] == "standalone" and {i["purpose"] for i in m["icons"]} == {"any", "maskable"}
    for i in m["icons"]:
        assert client.get(i["src"]).status_code == 200
    shell = [l for l in client.get("/sw.js").text.splitlines() if l.startswith("const SHELL")]
    assert shell
