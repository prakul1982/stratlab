"""rel216: a US theme never reads an Indian company's stored document read by a shared symbol (IEX: IDEX in the US, the Indian Energy Exchange
in India)."""
from app import deepdive, golden_inputs
from app.intel import must_consider
from app.intel import theme_routes as TR

READ = {"at": "2026-12-01", "name": "Indian Energy Exchange Ltd",
        "business": {"summary": "Runs India's largest power exchange.", "segments": [{"name": "Power exchange", "share_pct": 100.0}]}}


def _stored(monkeypatch):
    monkeypatch.setattr(deepdive, "stored", lambda sym: READ if sym == "IEX" else None)
    monkeypatch.setattr(TR, "own_filings", lambda region, sym: [])


def test_the_placement_reads_no_indian_company_for_a_us_symbol(monkeypatch):
    _stored(monkeypatch)
    TR.EVIDENCE_CACHE.clear()
    us, india = TR._facts_reader("US")("IEX"), TR._facts_reader("IN")("IEX")
    assert us["segments"] == [] and not us["business"]
    assert india["segments"] == ["Power exchange"] and "power exchange" in india["business"].lower()


def test_a_us_theme_is_offered_no_company_on_an_indian_ones_segments(monkeypatch):
    import json

    from app import db
    _stored(monkeypatch)
    monkeypatch.setattr(db, "get_settings", lambda keys: {k: json.dumps(READ) for k in keys})
    assert [s for s, _n, _g in must_consider.stored_pool("IN", ["IEX"])] == ["IEX"]
    assert list(must_consider.stored_pool("US", ["IEX"])) == []


def test_the_capture_reads_as_production_does(monkeypatch):
    _stored(monkeypatch)
    assert golden_inputs._segments("US", "IEX") is None and golden_inputs._segments("IN", "IEX") == READ["business"]["segments"]
