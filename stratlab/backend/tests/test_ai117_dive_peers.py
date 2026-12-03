"""ai117 (022, 024): a deep-dive read is made again once newer results are filed, labels gross and net revenue and fills the segment shares;
a company's peers number at least five where its sub-industry or segment peers can be had."""
import time

from app import deepdive


def _read(day):
    return {"at": f"{day}T10:00:00+00:00", "ts": time.time()}


def test_read_is_stale_once_newer_results_are_filed():
    docs = [{"kind": "presentation", "at": "2025-07-20T10:00", "title": "Q1 deck", "url": "u"},
            {"kind": "transcript", "at": "2025-10-30T10:00", "title": "Q2 call", "url": "u2"},
            {"kind": "annual_report", "at": "2025-11-20T10:00", "title": "AR", "url": "u3"}]
    old = _read("2025-10-08")
    assert deepdive.newer_results(old, docs) == "2025-10-30"
    assert not deepdive.current(old, docs) and deepdive.fresh(old)
    assert deepdive.newer_results(_read("2025-10-30"), docs) is None and deepdive.current(_read("2025-10-30"), docs)
    assert deepdive.newer_results(None, docs) is None
    assert deepdive.newer_results(old, [{"kind": "annual_report", "at": "2025-11-20T10:00"}]) is None     # an annual report is not new results


def test_segment_shares_are_filled_or_stay_empty():
    d = {"summary": "s", "revenue_basis": "gross", "segments": [{"name": "Oil to chemicals", "revenue": "600", "what": "x"},
                                                                {"name": "Retail", "revenue": 300, "what": "y"}, {"name": "Digital", "revenue": 100, "what": "z"}]}
    b = deepdive.clean_business(d)
    assert [s["share_pct"] for s in b["segments"]] == [60.0, 30.0, 10.0] and all(s["share_of"] == "listed segments" for s in b["segments"])
    assert b["revenue_basis"] == "gross" and "gross" in b["revenue_basis_note"]
    given = deepdive.clean_business({"segments": [{"name": "A", "share_pct": 70, "revenue": 5}, {"name": "B", "share_pct": 30, "revenue": 2}]})
    assert [s["share_pct"] for s in given["segments"]] == [70.0, 30.0] and "share_of" not in given["segments"][0]
    part = deepdive.clean_business({"segments": [{"name": "A", "revenue": 5}, {"name": "B"}]})
    assert [s["share_pct"] for s in part["segments"]] == [None, None]
    assert deepdive.clean_business({"summary": "s", "revenue_basis": "whatever"})["revenue_basis"] is None
