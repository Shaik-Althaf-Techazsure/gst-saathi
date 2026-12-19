"""The search ranking: the entry that names the thing asked about comes before one that only mentions it."""
from app.rates import ROOT, RateTable, head_words, singular

TABLE = ROOT / "data/processed/rate_table.csv"


def test_singular():
    assert [singular(w) for w in ("bicycles", "batteries", "brushes", "glass", "apparatus", "gas", "pens")] == \
        ["bicycle", "battery", "brush", "glass", "apparatus", "gas", "pen"]


def test_head_words_are_the_things_named():
    assert head_words("Bicycles pumps") == {"pump"}
    assert "bicycle" in head_words("Bicycles and other cycles (including delivery tricycles), not motorised")
    assert head_words("Portland cement, aluminous cement, slag cement") == {"cement"}
    assert head_words("Articles of asbestos-cement, of cellulose fibre-cement or the like") == set()


def test_cement_finds_cement_before_articles_of_cement():
    assert RateTable(TABLE, "v2").search("bhai cement ki bori pe kitna gst lagta hai ab", 1)[0]["hsn"] == "2523"
    assert RateTable(TABLE, "v1").search("bhai cement ki bori pe kitna gst lagta hai ab", 1)[0]["hsn"] == "6811"


def test_singular_and_plural_find_the_same_entries():
    T = RateTable(TABLE, "v2")
    ids = [[h["entry_id"] for h in T.search(q, 5)] for q in ("bicycle", "bicycles")]
    assert ids[0] == ids[1] and "9/2025/I/456" in ids[0]
