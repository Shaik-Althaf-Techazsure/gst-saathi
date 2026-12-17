"""GSTR-1 from the demo workspace's invoices: table placement, totals, warnings and downloads."""
import json

import pytest
from fastapi.testclient import TestClient

from app.gstr1 import hsn_code, uqc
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


def test_hsn_and_uqc():
    assert hsn_code("1211 90 13") == "12119013" and hsn_code("1702 or 1704") == "1702" and hsn_code("0405") == "0405"
    assert hsn_code("Any chapter") is None and hsn_code("60") is None and hsn_code(None) is None
    assert uqc("pcs") == "PCS" and uqc("Kg") == "KGS" and uqc("pkt") == "PAC" and uqc("jar") == "OTH"


def test_month_totals_match_invoices(client):
    r = client.get("/api/gstr1", params={"period": "2026-11"}).json()
    invs = [i for i in client.get("/api/invoices").json() if i["date"].startswith("2026-11") and i["status"] in ("issued", "paid")]
    s = r["summary"]["total"]
    assert s["count"] == len(invs)
    assert s["taxable"] == pytest.approx(sum(i["taxable"] for i in invs))
    assert s["tax"] == pytest.approx(sum(i["cgst"] + i["sgst"] + i["igst"] for i in invs))
    assert r["fp"] == "112026" and r["json"]["gstin"] == "27ABCDE1234F1Z0"
    # the tyre invoices after the 1 Nov 2026 cut to 5% are flagged before filing
    assert sum(w["kind"] == "rate" for w in r["warnings"]) == 2
    hsn_tx = sum(x["txval"] for k in ("hsn_b2b", "hsn_b2c") for x in r["json"]["hsn"][k])
    assert hsn_tx == pytest.approx(s["taxable"])


def test_unregistered_inter_state_split_at_one_lakh(client):
    c = client.post("/api/customers", json={"name": "Walk-in buyer, Indore (demo)", "state_code": "23"}).json()
    ac = product(client, "Split")
    for qty in (1, 4):  # 1 x 36,500 stays in B2C small; 4 x 36,500 is above Rs 1 lakh -> B2C large
        assert client.post("/api/invoices", json={"customer_id": c["id"], "date": "2026-12-05", "status": "issued",
                                                   "items": [{"product_id": ac["id"], "qty": qty, "price": 36500}]}).status_code == 201
    r = client.get("/api/gstr1", params={"period": "2026-12"}).json()
    j = r["json"]
    assert [p["pos"] for p in j["b2cl"]] == ["23"] and j["b2cl"][0]["inv"][0]["val"] == 172280.0
    small = [x for x in j["b2cs"] if x["pos"] == "23"]
    assert small == [{"sply_ty": "INTER", "pos": "23", "typ": "OE", "rt": 18.0, "txval": 36500.0, "iamt": 6570.0,
                      "camt": 0.0, "samt": 0.0, "csamt": 0}]
    assert r["summary"]["b2cl"]["count"] == 1 and r["summary"]["b2cs"]["count"] >= 1


def test_drafts_left_out_and_cancelled_counted_in_documents(client):
    ghee = product(client, "ghee")
    cid = next(c for c in client.get("/api/customers").json() if c.get("gstin"))["id"]
    inv = client.post("/api/invoices", json={"customer_id": cid, "date": "2026-12-10", "status": "issued",
                                             "items": [{"product_id": ghee["id"], "qty": 1, "price": 640}]}).json()
    before = client.get("/api/gstr1", params={"period": "2026-12"}).json()
    client.patch(f"/api/invoices/{inv['id']}", json={"status": "cancelled"})
    after = client.get("/api/gstr1", params={"period": "2026-12"}).json()
    assert after["summary"]["total"]["count"] == before["summary"]["total"]["count"] - 1
    docs = after["json"]["doc_issue"]["doc_det"][0]["docs"][0]
    assert docs["cancel"] == 1 and docs["net_issue"] == docs["totnum"] - 1
    assert any(w["kind"] == "draft" for w in after["warnings"])  # the demo has a draft dated December


def test_downloads(client):
    j = client.get("/api/gstr1/download", params={"period": "2026-11", "fmt": "json"})
    assert j.status_code == 200 and "attachment" in j.headers["content-disposition"]
    assert set(json.loads(j.text)) == {"gstin", "fp", "b2b", "b2cl", "b2cs", "hsn", "doc_issue"}
    b2b = client.get("/api/gstr1/download", params={"period": "2026-11", "fmt": "b2b"}).text.splitlines()
    assert b2b[0].startswith("GSTIN/UIN of Recipient,Receiver Name,Invoice Number") and len(b2b) > 1
    assert client.get("/api/gstr1", params={"period": "2026-13"}).status_code == 422
    assert client.get("/api/gstr1/periods").json()[0] == "2026-12"
