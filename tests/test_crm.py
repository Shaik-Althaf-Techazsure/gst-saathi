"""Workspace (CRM) API tests on the demo business: catalog compliance, GST invoices and the rate audit."""
import pytest
from fastapi.testclient import TestClient

from app.crm import gstin_checksum, valid_gstin
from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def demo(client):
    assert client.post("/api/demo/reset").json() == {"ok": True}


def product(client, word):
    return next(p for p in client.get("/api/products", params={"search": word}).json())


def customer(client, word):
    return next(c for c in client.get("/api/customers", params={"search": word}).json())


def test_gstin_checksum():
    g = "27ABCDE1234F1Z" + gstin_checksum("27ABCDE1234F1Z")
    assert valid_gstin(g)
    bad = g[:-1] + ("A" if g[-1] != "A" else "B")
    assert not valid_gstin(bad) and not valid_gstin("27ABCDE1234F1Z")


def test_gstin_endpoint_and_customer_validation(client):
    g = customer(client, "Narmada")["gstin"]
    d = client.get(f"/api/gstin/{g}").json()
    assert d["valid"] and d["state_code"] == "24" and d["state"] == "Gujarat"
    r = client.post("/api/customers", json={"name": "Bad GSTIN Co", "gstin": g[:-1] + "0" if g[-1] != "0" else g[:-1] + "1"})
    assert r.status_code == 422


def test_dashboard_compliance(client):
    d = client.get("/api/dashboard").json()
    assert [a["name"] for a in d["catalog_alerts"]] == ["Retreaded tractor tyre 13.6-28"]
    assert d["catalog_alerts"][0]["saved_rate"] == 18 and d["catalog_alerts"][0]["current_rate"] == 5
    flags = sorted(f["number"].rsplit("/", 1)[1] for f in d["invoice_flags"])
    assert flags == ["0006", "0008"]
    assert all(f["charged"] == 18 and f["should_be"] == 5 and f["tax_difference"] > 0 for f in d["invoice_flags"])
    assert [u["name"] for u in d["unmapped"]] == ["Hand-made jute bags"]
    assert d["kpis"]["issues"] == 4 and d["kpis"]["products"] == 13
    assert len(d["series"]) == 6 and any(g["affects"] for g in d["law_updates"])


def test_rate_follows_invoice_date(client):
    tyre, cust = product(client, "tyre"), customer(client, "Kaveri")
    body = {"customer_id": cust["id"], "status": "draft", "items": [{"product_id": tyre["id"], "qty": 1, "price": 1000}]}
    before = client.post("/api/invoices/preview", json={**body, "date": "2026-10-15"}).json()
    after = client.post("/api/invoices/preview", json={**body, "date": "2026-11-15"}).json()
    assert before["lines"][0]["rate"] == 18 and after["lines"][0]["rate"] == 5
    assert after["supply"] == "intra" and after["cgst"] == 25 and after["sgst"] == 25 and after["total"] == 1050


def test_inter_state_uses_igst(client):
    tyre, cust = product(client, "tyre"), customer(client, "Narmada")
    d = client.post("/api/invoices/preview", json={"customer_id": cust["id"], "date": "2026-12-17",
                                                   "items": [{"product_id": tyre["id"], "qty": 2, "price": 9800}]}).json()
    assert d["supply"] == "inter" and d["igst"] == 980 and d["cgst"] == 0 and d["total"] == 20580


def test_invoice_lifecycle(client):
    ghee, cust = product(client, "ghee"), customer(client, "Godavari")
    r = client.post("/api/invoices", json={"customer_id": cust["id"], "date": "2026-12-17", "status": "draft",
                                           "items": [{"product_id": ghee["id"], "qty": 3, "price": 640}]})
    assert r.status_code == 201
    inv = r.json()
    assert inv["number"].startswith("ST/2026-27/") and inv["status"] == "draft" and inv["total"] == 2016
    assert inv["hsn_summary"][0]["hsn"] == "0405" and not inv["flags"]
    assert client.patch(f"/api/invoices/{inv['id']}", json={"status": "issued"}).json()["status"] == "issued"
    assert client.put(f"/api/invoices/{inv['id']}", json={"customer_id": cust["id"], "date": "2026-12-17",
                                                         "items": [{"product_id": ghee["id"], "qty": 1, "price": 1}]}).status_code == 409
    assert client.delete(f"/api/invoices/{inv['id']}").status_code == 409
    assert client.delete(f"/api/customers/{cust['id']}").status_code == 409


def test_manual_wrong_rate_is_flagged(client):
    soap, cust = product(client, "soap"), customer(client, "Kaveri")
    inv = client.post("/api/invoices", json={"customer_id": cust["id"], "date": "2026-12-17",
                                             "items": [{"product_id": soap["id"], "qty": 10, "price": 100, "rate": 18}]}).json()
    assert inv["flags"] and inv["flags"][0]["should_be"] == 5 and inv["flags"][0]["tax_difference"] == 130


def test_sync_and_map_products(client):
    tyre = product(client, "tyre")
    assert tyre["compliance"] == "rate_changed"
    assert client.post(f"/api/products/{tyre['id']}/sync").json()["compliance"] == "ok"
    jute = product(client, "jute")
    entry = client.get("/api/rates", params={"q": "hand bags shopping bags jute", "limit": 1}).json()["items"][0]
    p = client.put(f"/api/products/{jute['id']}", json={"name": jute["name"], "price": 120, "entry_id": entry["entry_id"]}).json()
    assert p["compliance"] == "ok" and p["current_rate"] == entry["gst_rate"]
    assert client.get("/api/dashboard").json()["kpis"]["issues"] == 2  # the two flagged invoices remain


def test_search_and_activity(client):
    d = client.get("/api/search", params={"q": "ghee"}).json()
    assert d["products"] and d["entries"]
    client.post("/api/ask", json={"question": "Isabgol ke beej pe GST?"})
    a = client.get("/api/activity", params={"limit": 1}).json()[0]
    assert a["question"] == "Isabgol ke beej pe GST?" and a["rate"] == 0


@pytest.mark.parametrize("name,hsn,entry_hsn,rate", [
    ("Retreaded tractor tyre 13.6-28", "4012", "4012", 5.0),     # 02/2026 from 1 Nov 2026
    ("Split AC 1.5 ton", "8415", "8415", 18.0),                  # HSN decides over the word "split"
    ("Paneer 200g", "0406", "0406", 0.0),                        # not "Cheese, other than chena or paneer"
    ("Bicycle 26 inch", "8712", "8712", 5.0),                    # sizes are not read as HSN codes
    ("Kaju 250g", None, "0801", 5.0),                            # trade name
    ("Agarbati", None, "3307 41 00", 5.0),                       # misspelt
])
def test_import_matching(client, name, hsn, entry_hsn, rate):
    r = client.post("/api/products/import/check", json={"rows": [{"name": name, "hsn": hsn}]}).json()["rows"][0]
    e = r["candidates"][0]
    assert e["hsn"] == entry_hsn and e["gst_rate"] == rate


def test_import_check_and_commit(client):
    rows = [{"name": "Cigarettes pack of 20", "hsn": "2402", "rate": 28, "price": 340},   # law: 40% (undercharging)
            {"name": "Toothpaste 150g", "hsn": "3306", "rate": 18, "price": 105},         # law: 5%
            {"name": "Basmati rice 25kg bag", "hsn": "1006", "rate": 5},                  # matches
            {"name": "Retreaded tractor tyre 13.6-28", "hsn": "4012", "rate": 18}]        # already in the demo catalog
    d = client.post("/api/products/import/check", json={"rows": rows}).json()
    st = [r["status"] for r in d["rows"]]
    assert st == ["rate_wrong", "rate_wrong", "ok", "rate_wrong"] and d["rows"][3]["exists"]
    before = len(client.get("/api/products").json())
    body = {"rows": [{"name": r["name"], "entry_id": r["candidates"][0]["entry_id"], "price": r["price"] or 0}
                     for r in d["rows"]]}
    out = client.post("/api/products/import", json=body).json()
    assert out["added"] == 3 and out["skipped"] == ["Retreaded tractor tyre 13.6-28"]
    assert len(client.get("/api/products").json()) == before + 3
    cig = product(client, "Cigarettes")
    assert cig["current_rate"] == 40.0 and cig["compliance"] == "ok"
