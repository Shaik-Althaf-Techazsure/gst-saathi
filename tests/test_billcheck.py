"""Bill check: parsing the model's reading, the per-line verdicts, bill warnings, the API (table-only: no model)."""
import base64
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import billcheck as bc
from app.crm import _demo_gstin
from app.main import app

GOOD = _demo_gstin("33", "AAACM1234K")
TYPO = GOOD[:-1] + ("A" if GOOD[-1] != "A" else "B")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_parse_json_tolerates_fences_and_trailing_commas():
    raw = '```json\n{"seller": "A", "lines": [{"description": "Ghee", "gst_rate": 12,},],}\n```'
    assert bc.parse_json(raw) == {"seller": "A", "lines": [{"description": "Ghee", "gst_rate": 12}]}
    assert bc.parse_json('Here it is: {"a": {"b": 1}} done') == {"a": {"b": 1}}
    assert bc.parse_json("no json") is None and bc.parse_json(None) is None


def test_parse_reply_reads_the_line_format():
    raw = """SELLER: Sri Balaji Agencies
SELLER GSTIN: 36TEKPE9858D1ZK
BUYER GSTIN: -
INVOICE NO: INV/25-2411
DATE: 07-12-2026
TAX: CGST+SGST
ITEMS:
| Item description | HSN | Taxable value | GST % | GST amount |
|---|---|---|---|---|
| Moulding boxes for metal foundry | 8480 | 817.40 | 28% | 228.87 |
Rice bran | 2302 | 2,759.50 | 5% | -
"""
    b = bc.normalise(bc.parse_reply(raw))
    assert (b["seller"], b["seller_gstin"], b["buyer_gstin"], b["date"], b["tax_type"]) == \
        ("Sri Balaji Agencies", "36TEKPE9858D1ZK", None, "2026-12-07", "CGST+SGST")
    assert [(ln["description"], ln["hsn"], ln["taxable"], ln["rate"], ln["tax"]) for ln in b["lines"]] == [
        ("Moulding boxes for metal foundry", "8480", 817.4, 28.0, 228.87), ("Rice bran", "2302", 2759.5, 5.0, None)]
    assert bc.normalise(bc.parse_reply('{"lines": [{"description": "Ghee", "gst_rate": 12}]}'))["lines"][0]["rate"] == 12.0
    assert bc.parse_reply("") is None


@pytest.mark.parametrize("x,want", [("1,23,456.50", 123456.5), ("₹ 450", 450.0), ("18%", 18.0), (5, 5.0), ("Rs. 99", 99.0),
                                    ("abc", None), (None, None), (True, None)])
def test_num(x, want):
    assert bc.num(x) == want


@pytest.mark.parametrize("x,want", [("2026-12-07", "2026-12-07"), ("07-12-2026", "2026-12-07"), ("07/12/26", "2026-12-07"),
                                    ("7 Dec 2026", "2026-12-07"), ("28 Nov, 2026", "2026-11-28"), ("31-02-2026", None), ("", None)])
def test_iso_date(x, want):
    assert bc.iso_date(x) == want


def test_line_rate_cross_checks_the_tax_amount():
    assert bc.line_rate({"gst_rate": 18, "taxable": 1000, "tax": 180}) == (18.0, None)
    assert bc.line_rate({"gst_rate": 18, "taxable": 1000, "tax": 280}) == (28.0, "from the tax amount on the line")  # misread digit
    assert bc.line_rate({"gst_rate": 18, "taxable": 1000, "tax": 90}) == (18.0, None)    # CGST alone was read
    assert bc.line_rate({"gst_rate": 3, "taxable": 1000, "tax": 15}) == (3.0, None)      # half of 3% is not the 1.5% slab
    assert bc.line_rate({"gst_rate": None, "taxable": 1000, "tax": 50}) == (5.0, "from the tax amount on the line")
    assert bc.line_rate({"gst_rate": None}) == (None, None)


def test_normalise():
    b = bc.normalise({"seller": " Sri Balaji ", "seller_gstin": "33 aaacm-1234k1z", "date": "04/12/2026", "tax_type": "cgst + sgst",
                      "lines": [{"description": "Ghee 1 L", "hsn": "0405 10", "taxable": "14,352.00", "gst_rate": "12%"},
                                {"description": ""}, "junk"]})
    assert b["seller"] == "Sri Balaji" and b["seller_gstin"] == "33AAACM1234K1Z" and b["date"] == "2026-12-04"
    assert b["tax_type"] == "CGST+SGST" and len(b["lines"]) == 1
    assert b["lines"][0] == {"description": "Ghee 1 L", "hsn": "040510", "qty": None, "price": None, "taxable": 14352.0, "tax": None,
                             "rate": 12.0, "rate_note": None}
    assert bc.normalise(None)["lines"] == []


def test_judge():
    assert bc.judge(12.0, 5.0, 1000, "2026-12-01") == {"verdict": "over", "difference": 70.0,
                                                       "note": "The 12% slab was removed on 22 Sep 2025 (GST 2.0)."}
    assert bc.judge(5.0, 18.0, 200, "2026-12-01")["verdict"] == "under"
    assert bc.judge(18.0, 18.0, 200, None)["verdict"] == "ok"
    assert bc.judge(None, 18.0, 200, None)["verdict"] == "unknown"


def test_bill_warnings():
    kinds = lambda b, own=None: [w["kind"] for w in bc.bill_warnings(b, own)]  # noqa: E731
    assert kinds({"seller_gstin": GOOD}) == []
    assert kinds({"seller_gstin": TYPO}) == ["gstin"]
    assert kinds({"seller_gstin": None}) == ["gstin"]
    same = _demo_gstin("33", "AAKFK2222L")
    assert kinds({"seller_gstin": GOOD, "buyer_gstin": same, "tax_type": "IGST"}) == ["tax_type"]
    other = _demo_gstin("27", "AAKFK2222L")
    assert kinds({"seller_gstin": GOOD, "buyer_gstin": other, "tax_type": "CGST+SGST"}) == ["tax_type"]
    assert kinds({"seller_gstin": GOOD, "buyer_gstin": other, "tax_type": "IGST"}, other) == []
    assert kinds({"seller_gstin": GOOD, "buyer_gstin": other}, same) == ["buyer"]
    assert kinds({"seller_gstin": GOOD, "date": "2999-01-01"}) == ["date"]


def test_check_api_table_only(client):
    body = {"seller": "Vinayaka Distributors", "seller_gstin": TYPO, "invoice_no": "TI/26-2290", "date": "2026-11-27",
            "lines": [{"description": "Exercise notebook 172 pages", "hsn": "4820", "taxable": 7600, "rate": 12},
                      {"description": "Split AC 1.5 ton", "hsn": "8415", "taxable": 67800, "rate": 28},
                      {"description": "Aluminium pressure cooker 5 L", "hsn": "7615", "taxable": 8700, "rate": 5}]}
    d = client.post("/api/bills/check", json=body).json()
    assert d["model"] is False and d["as_of"] == "2026-11-27"
    assert [r["verdict"] for r in d["lines"]] == ["over", "over", "ok"]
    assert [r["law_rate"] for r in d["lines"]] == [0.0, 18.0, 5.0]
    assert d["lines"][1]["difference"] == 6780.0 and d["summary"]["overcharged"] == 912.0 + 6780.0
    assert d["lines"][1]["entry"]["entry_id"] == "9/2025/II/404"
    assert any(w["kind"] == "gstin" for w in d["warnings"])
    assert "credit note for the excess GST of ₹7,692.00" in d["credit_note"] and "TI/26-2290 dated 27-11-2026" in d["credit_note"]


def test_check_api_uses_the_rate_on_the_bill_date(client):
    """Retreaded tractor tyres: 18% until 31 Oct 2026, 5% from 1 Nov 2026 (Notification 02/2026)."""
    line = {"description": "Retreaded tractor tyres", "hsn": "4012", "taxable": 10000, "rate": 18}
    before = client.post("/api/bills/check", json={"date": "2026-10-20", "lines": [line]}).json()["lines"][0]
    after = client.post("/api/bills/check", json={"date": "2026-11-20", "lines": [line]}).json()["lines"][0]
    assert (before["verdict"], before["law_rate"]) == ("ok", 18.0)
    assert (after["verdict"], after["law_rate"], after["difference"]) == ("over", 5.0, 1300.0)


def test_check_api_validates(client):
    assert client.post("/api/bills/check", json={"lines": []}).status_code == 422
    assert client.post("/api/bills/check", json={"date": "27-11-2026", "lines": [{"description": "Ghee"}]}).status_code == 422
    assert client.post("/api/bills/check", json={"lines": [{"description": "Ghee", "rate": 140}]}).status_code == 422


def test_read_api_needs_the_vision_model(client):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, "PNG")
    r = client.post("/api/bills/read", json={"image": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()})
    assert r.status_code == 503 and "VISION=1" in r.json()["detail"]
    assert client.get("/health").json()["vision"] is False


def test_sample_bills_and_page_are_served(client):
    for k in ("a4", "thermal", "plain"):
        r = client.get(f"/static/samples/bill_{k}.jpg")
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert client.get("/static/js/pages/bills.js").status_code == 200


@pytest.mark.parametrize("folder", ["data/bills", "data/bills_printed"])
def test_benchmark_answer_key_is_consistent(folder):
    """Every line's tax and every bill's totals add up; wrong lines really differ from the law; items are held out."""
    import pandas as pd
    from app.crm import rate_on
    from app.rates import table
    bills = [json.loads(p.read_text()) for p in sorted(Path(folder).glob("bill_*.json"))]
    assert len(bills) == 60 and sum(len(b["lines"]) for b in bills) == 267
    held_out = set(pd.read_csv("data/processed/test.csv").entry_id)
    assert all(ln["entry_id"] in held_out for b in bills for ln in b["lines"])
    for b in bills:
        assert abs(sum(ln["taxable"] for ln in b["lines"]) - b["taxable"]) < 0.02
        for ln in b["lines"]:
            assert abs(ln["taxable"] * ln["charged_rate"] / 100 - ln["tax"]) < 0.011
            law, known = rate_on(table().get(ln["entry_id"]), b["date"])
            assert known and (abs(law - ln["charged_rate"]) > 0.01) == ln["wrong"]


def test_verify_uses_the_one_found_entry_with_the_stated_rate_and_hsn():
    """3104 has fertilisers at 5% and 'clearly not to be used as fertilisers' at 18%; the search ranks the 18% entry
    first, so only the model's rate + HSN can tell which entry it answered from."""
    from app.model import verify
    from app.rates import table
    q = "What is the GST rate on Mineral or chemical fertilisers (HSN 3104)?"
    v = verify(table(), q, "GST: 5% (CGST 2.5% + SGST 2.5% within a state; IGST 5% for inter-state supply)\nHSN: 3104")
    assert v["status"] == "verified" and v["verified_entry"]["entry_id"] == "9/2025/I/240"
    v = verify(table(), q, "GST: 40% (CGST 20% + SGST 20% within a state; IGST 40% for inter-state supply)\nHSN: 3104")
    assert v["status"] == "unverified"


def test_read_bill_asks_the_tax_kind_when_the_reading_gives_an_amount():
    class Fake:
        def __init__(self):
            self.prompts = []

        def read_image(self, image, prompt, max_new_tokens=900):
            self.prompts.append(prompt)
            if prompt == bc.TAX_PROMPT:
                return "IGST", 1.0
            return "SELLER: A\nDATE: 04/12/2026\nTAX: 23,430.33\nITEMS:\nRice bran | 2302 | 2,759.50 | 5% | 137.98", 20.0

    f = Fake()
    bill, raw, secs = bc.read_bill(f, None)
    assert bill["tax_type"] == "IGST" and bill["date"] == "2026-12-04" and len(bill["lines"]) == 1
    assert f.prompts == [bc.READ_PROMPT, bc.TAX_PROMPT] and secs == 21.0 and raw.endswith("GST TYPE: IGST")


def test_unit_price_copied_as_taxable_is_corrected():
    raw = "ITEMS:\nSUNFLOWER SEEDS | 1206 | 4 | 2,334.64 | 2,334.64 | 5% | 116.73\nMS PIPES | 7307 | 10 | 2,780.33 | 2,780.33 | 18% | 5,004.59\nBURNER | 8416 | 3 | 1,338.12 | 4,014.36 | 18% | 722.58"
    a, b, c = bc.normalise(bc.parse_reply(raw))["lines"]
    assert (a["taxable"], a["tax"], a["rate"]) == (9338.56, 466.92, 5.0)   # unit price and GST of one unit copied
    assert (b["taxable"], b["tax"], b["rate"]) == (27803.3, 5004.59, 18.0)  # unit price copied, line GST right
    assert (c["taxable"], c["rate"], c["rate_note"]) == (4014.36, 18.0, None)


def test_not_sure_lines_offer_the_closest_entries():
    class Abstain:
        ready = True

        def generate(self, q, short=False):
            return "None of the official entries given matches these goods, so I can't state the rate from them.", 1.0, None

        def _chat(self, msgs, max_new_tokens, adapter=True):
            self.asked = msgs[0]["content"]
            return self.pick

    m = Abstain()
    line = {"description": "Motorcycle up to 350 cc", "hsn": "8711", "rate": 28, "taxable": 90000}
    m.pick = "0"  # none of them
    r = bc.check_line(m, line, "2026-12-10")
    assert r["verdict"] == "unknown" and r["law_rate"] is None
    assert {("9/2025/III/8", 40.0), ("9/2025/II/546", 18.0)} <= {(c["entry_id"], c["law_rate"]) for c in r["candidates"]}
    assert '"Motorcycle up to 350 cc" (HSN 8711)' in m.asked and "\n1. " in m.asked and "\n3. " in m.asked
    # the model picks one of the closest entries: checked at that entry's rate, marked as picked
    k = 1 + [c["entry_id"] for c in r["candidates"]].index("9/2025/II/546")
    m.pick = f"{k}"
    r = bc.check_line(m, line, "2026-12-10")
    assert r["status"] == "chosen" and r["entry"]["entry_id"] == "9/2025/II/546" and r["law_rate"] == 18.0
    assert r["verdict"] == "over"


def test_line_question_normal_case_without_pack_size():
    from app import billcheck as bc
    assert bc.line_question("NAVIGATIONAL COMPASS 1 NOS", "9014") == "What is the GST rate on Navigational compass (HSN 9014)?"
    assert bc.plain_case(bc.drop_pack("SS WIRE 1MM 5KG COIL")) == "SS wire"
    # kept: a word that is not only a unit, engine sizes, names already in normal case
    for d in ("Unwrought tin", "Motorcycle up to 350 cc", "Glass of heading 7003, 7004", "Wheat flour, packed & labelled"):
        assert bc.plain_case(bc.drop_pack(d)) == d


def test_item_rows_with_a_column_left_out_or_swapped():
    from app import billcheck as bc
    raw = """ITEMS:
COW GHEE 1 LTR | 0405 | 4 | 600.00 | 2,400.00 | 5%
FURNACE BURNER 1 NOS | - | 3 | 1,338.12 | 4,014.36 | 18%
HOSPITAL BED 1 NOS | 442.86 | 25 | 11,071.50 | 18% | 1,992.87
Tyre cord fabric | HSN 5902 | 50 x 20.75 | 1,037.50 | 28% | 290.50
Nonwovens | 5603 | 2 | 250.64 | 501.28 | 5 | 25.06
Tyre | 4011 | 26,000 | 18% | 4,680"""
    got = [(l["hsn"], l["qty"], l["price"], l["taxable"], l["rate"]) for l in bc.normalise(bc.parse_reply(raw))["lines"]]
    assert got == [("0405", 4, 600, 2400, 5), ("", 3, 1338.12, 4014.36, 18), ("", 25, 442.86, 11071.5, 18),
                   ("5902", 50, 20.75, 1037.5, 28), ("5603", 2, 250.64, 501.28, 5), ("4011", None, None, 26000, 18)]


def test_totals_block_is_not_read_as_items():
    from app import billcheck as bc
    raw = "ITEMS:\nCOW GHEE 1 LTR | 0405 | 4 | 600.00 | 2,400.00 | 5% | 120.00\nTAXABLE | - | - | - | 2,400.00 | - | -\n" \
          "CGST @ 2.5% | - | - | - | - | - | 60.00\nSGST | 60.00\nTOTAL | - | - | - | 2,520.00 | - | -"
    assert [l["description"] for l in bc.normalise(bc.parse_reply(raw))["lines"]] == ["COW GHEE 1 LTR"]


def test_rewrite_returns_the_whole_query_with_one_beam(monkeypatch):
    """_chat returns a str for one beam; rewrite once iterated it and searched on the first letter only."""
    from app.model import Model
    m = Model.__new__(Model)
    m.pipeline = "v3"
    monkeypatch.delenv("REWRITE_BEAMS", raising=False)
    monkeypatch.setattr(m, "_chat", lambda msgs, n, n_best=0, **kw: "Ghee\nsomething else", raising=False)
    assert m.rewrite("घी पर अब कितना जीएसटी है?") == ["Ghee"]
    monkeypatch.setattr(m, "_chat", lambda msgs, n, n_best=0, **kw: ["Ghee", "Clarified butter", "Ghee"], raising=False)
    monkeypatch.setenv("REWRITE_BEAMS", "3")
    assert m.rewrite("घी पर अब कितना जीएसटी है?") == ["Ghee", "Clarified butter"]
    assert m.rewrite("GST on ghee?") == []
