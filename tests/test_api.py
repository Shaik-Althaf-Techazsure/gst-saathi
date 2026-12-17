"""API tests (table-only mode: no model is loaded)."""
import os

os.environ.pop("MODEL_ID", None)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.calc import calculate  # noqa: E402
from app.main import app  # noqa: E402
from app.model import parse_hsn, parse_rate, verify  # noqa: E402
from app.rates import table  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    d = client.get("/health").json()
    assert d["ok"] and d["entries"] == 1541 and d["model_loaded"] is False


def test_meta_counts(client):
    d = client.get("/api/meta").json()
    by = {x["label"]: x["count"] for x in d["by_rate"]}
    assert sum(by.values()) == 1541 and by["5%"] == 517 and by["18%"] == 641 and by["40%"] == 19


@pytest.mark.parametrize("q,rate,hsn", [
    ("Retreaded tractor tyres ka GST?", 5.0, "4012"),        # 02/2026, from 1 Nov 2026
    ("Isabgol ke beej pe GST?", 0.0, "1211 90 13"),            # 03/2026, exempt from 1 Nov 2026
    ("Biris par ab kitna GST hai?", 18.0, "2403 19 21, 2403 19 29"),  # 19/2025, from 1 Feb 2026
    ("GST on vacuum cleaners", 18.0, "8508"),
    ("HSN 8508 GST rate", 18.0, "8508"),
])
def test_table_answers(client, q, rate, hsn):
    d = client.post("/api/ask", json={"question": q}).json()
    assert d["status"] == "table_only"
    assert d["suggested_entry"]["gst_rate"] == rate and d["suggested_entry"]["hsn"] == hsn


def test_ask_validation(client):
    assert client.post("/api/ask", json={"question": ""}).status_code == 422


def test_browse_filters(client):
    d = client.get("/api/rates", params={"rate": 40, "limit": 100}).json()
    assert d["total"] == 19 and all(x["gst_rate"] == 40 for x in d["items"])
    d = client.get("/api/rates", params={"changed": "true", "limit": 100}).json()
    assert d["total"] == 15
    d = client.get("/api/rates", params={"q": "vacuum cleaners"}).json()
    assert d["items"][0]["hsn"] == "8508"


def test_entry_lookup(client):
    e = client.get("/api/rates/02/2026/I/272A").json()
    assert e["description"] == "Retreaded tractor tyres" and e["gst_rate"] == 5.0
    assert client.get("/api/rates/nope").status_code == 404


def test_changes_timeline(client):
    g = client.get("/api/changes").json()
    assert [x["effective_label"] for x in g] == ["1 Nov 2026", "1 Nov 2026", "1 May 2026", "1 Feb 2026", "22 Sep 2025"]
    assert g[-1]["overhaul"] and "5%" in g[-1]["counts"]


def test_calc_intra_and_inter(client):
    d = client.post("/api/calc", json={"amount": 1000, "rate": 18}).json()
    assert (d["cgst"], d["sgst"], d["igst"], d["invoice_total"]) == (90.0, 90.0, 0.0, 1180.0)
    d = client.post("/api/calc", json={"amount": 1050, "rate": 5, "inclusive": True, "supply": "inter"}).json()
    assert (d["taxable_value"], d["igst"]) == (1000.0, 50.0)
    assert calculate(100, 0)["total_tax"] == 0.0


def test_parsers():
    assert parse_rate("GST: 18% (CGST 9% + SGST 9%)") == 18.0
    assert parse_rate("GST: Nil (exempt)\nHSN: 0401") == 0.0
    assert parse_hsn("GST: 5%\nHSN: 4012\nEntry: ...") == "4012"


def test_verify_states():
    t = table()
    ok = verify(t, "Retreaded tractor tyres ka GST?", "GST: 5% (CGST 2.5% + SGST 2.5%)\nHSN: 4012")
    assert ok["status"] == "verified" and ok["verified_entry"]["description"] == "Retreaded tractor tyres"
    bad = verify(t, "GST on vacuum cleaners", "GST: 28%\nHSN: 8508")
    assert bad["status"] == "mismatch" and bad["suggested_entry"]["gst_rate"] == 18.0


def test_shared_hsn_does_not_verify_wrong_rate():
    # HSN 4012 covers retreaded tractor tyres (5% from 1 Nov 2026) and other retreaded tyres (18%)
    r = verify(table(), "Retreaded tractor tyres ka GST?", "GST: 18%\nHSN: 4012")
    assert r["status"] == "mismatch" and r["suggested_entry"]["gst_rate"] == 5.0


def test_ground_answer_replaces_wrong_source():
    from app.model import ground_answer
    from app.rates import table
    e = table().get("02/2026/I/272A")
    ans = "GST: 5% (CGST 2.5% + SGST 2.5% within a state; IGST 5% for inter-state supply)\nHSN: 4012\nSource: Notification No. 9/2025-Central Tax (Rate), in force from 22 Sep 2025."
    out = ground_answer(ans, e)
    assert "02/2026-Central Tax (Rate)" in out and "9/2025" not in out and out.startswith("GST: 5%")


def test_v3_native_script_search():
    """A question in an Indian script finds nothing useful by itself; the English rewrite finds the entry."""
    from app.rag import non_latin, search_v3
    q = "रीट्रेडेड ट्रैक्टर टायर पर अभी कितना GST है?"
    assert non_latin(q) and not non_latin("Retreaded tractor tyres ka GST?")
    hits = search_v3(q, "Retreaded tractor tyres", 5)
    assert "02/2026/I/272A" in [h["entry_id"] for h in hits]


def test_verify_uses_search_query():
    q = "ரீட்ரெட் செய்யப்பட்ட டிராக்டர் டயர்களுக்கு இப்போது GST எவ்வளவு?"
    r = verify(table(), q, "GST: 5% (CGST 2.5% + SGST 2.5%)\nHSN: 4012", "Retreaded tractor tyres")
    assert r["status"] == "verified"


def test_localized_rate_line():
    from app.i18n import detect_lang, localize
    e = table().get("02/2026/I/272A")
    assert detect_lang("ट्रॅक्टर टायरवर किती GST आहे?") == "mr" and detect_lang("GST on tyres") is None
    loc = localize(e, "ரீட்ரெட் டயர்களுக்கு GST எவ்வளவு?")
    assert loc["lang"] == "ta" and loc["rate_line"].startswith("GST: 5% (") and "CGST 2.5%" in loc["rate_line"]
