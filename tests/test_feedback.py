"""Answer reports: stored, listed, and exported as training rows whose answers come from the official table."""
import json

import pytest
from fastapi.testclient import TestClient

from app.feedback import phrase, table_answer
from app.main import app
from app.rates import table


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def clean(client):
    for f in client.get("/api/feedback", params={"limit": 500}).json()["items"]:
        client.delete(f"/api/feedback/{f['id']}")


def entry(q):
    return table().search(q, 1)[0]


def test_report_flow_and_export(client):
    tyre, ghee = entry("tractor tyre"), entry("ghee")
    assert client.post("/api/feedback", json={"question": "ghee pe gst?", "verdict": "correct",
                                              "shown_entry_id": ghee["entry_id"]}).status_code == 201
    r = client.post("/api/feedback", json={"question": "டிராக்டர் டயருக்கு ஜிஎஸ்டி எவ்வளவு?", "verdict": "wrong",
                                           "shown_entry_id": ghee["entry_id"], "correct_entry_id": tyre["entry_id"],
                                           "comment": "it is a tractor tyre"})
    assert r.status_code == 201
    assert client.post("/api/feedback", json={"question": "something odd", "verdict": "wrong"}).status_code == 201
    d = client.get("/api/feedback").json()
    assert d["counts"] == {"n": 3, "correct": 1, "wrong": 2, "trainable": 2}
    assert d["items"][1]["correct_entry"]["entry_id"] == tyre["entry_id"]
    rows = [json.loads(x) for x in client.get("/api/feedback/export").text.splitlines()]
    assert [r["task"] for r in rows] == ["grounded", "grounded", "rewrite"]      # Tamil question also trains the rewrite
    tamil = rows[1]
    assert tamil["completion"] == table_answer(tyre) and tamil["completion"].startswith("GST: 5%")
    assert tyre["description"] in tamil["prompt"] and tamil["prompt"].endswith("டிராக்டர் டயருக்கு ஜிஎஸ்டி எவ்வளவு?")
    assert rows[2]["completion"] == phrase(tyre) and "tyre" in phrase(tyre).lower()


def test_bad_reports_rejected(client):
    assert client.post("/api/feedback", json={"question": "x y", "verdict": "wrong", "correct_entry_id": "nope"}).status_code == 422
    assert client.post("/api/feedback", json={"question": "x y", "verdict": "correct"}).status_code == 422
    assert client.post("/api/feedback", json={"question": "x y", "verdict": "maybe"}).status_code == 422
