"""live206: what the live HDFCBANK and ICICIBANK pages got wrong after Release 206 (dates, the CET1 line, a loan split called revenue)."""
from datetime import date

import pytest

from app.company_engine.figures import segments as SEG
from app.intel import kpi_collect, sector_metrics as SM
from app.theme_engine.figures import measures as M

SEP, MAR = date(2026, 9, 30), date(2026, 3, 31)


@pytest.mark.parametrize("text,end,span", [
    ("Sep 30, 2026", SEP, "point"), ("September 30 2026", SEP, "point"), ("September 30th, 2026", SEP, "point"), ("Sep-30-2026", SEP, "point"),
    ("30 Sep 2026", SEP, "point"), ("30.09.2026", SEP, "point"), ("Mar 31, 2026", MAR, "point"), ("Sep-26", SEP, "point"),
    ("half year ended Sep 30, 2026", SEP, "half"), ("nine months ended Dec 31, 2025", date(2025, 12, 31), "nine_months"),
    ("year ended Mar 31, 2026", MAR, "year"), ("Q2 FY27", SEP, "quarter"), ("FY26", MAR, "year"), ("market share 26%", None, "point")])
def test_a_period_is_dated_by_its_year_never_by_its_day(text, end, span):
    assert M._doc_period(text) == (end, span)


def test_the_collector_reads_a_half_year_as_six_months():
    assert kpi_collect.period_of("half year ended September 30, 2026") == (SEP, "half")
    assert kpi_collect.period_of("Half-year ended Sep 30, 2026") == (SEP, "half")
    assert kpi_collect.period_of("year ended March 31, 2026") == (MAR, "year")


def _biz(period, at="2026-10-17T15:15", name="Capital adequacy ratio", value="18.9%"):
    return {"measures": [{"name": name, "value": value, "period": period, "quote": f"{name} at {value}", "source": {"at": at, "url": "https://x/p.pdf"}}]}


@pytest.mark.parametrize("period", ["Sep 30", "Sep 2030", "FY28"])
def test_a_period_after_its_document_is_no_period(period):
    assert M.from_document(_biz(period))[0].end is None


def test_a_period_is_kept_when_its_document_says_no_date_or_the_same_month():
    assert M.from_document(_biz("Sep 2030", at=""))[0].end == date(2030, 9, 30)
    assert M.from_document(_biz("Sep 2026", at="2026-09-12"))[0].end == SEP


def _piece(v=18.87):
    return {"family": "bank", "end": "2026-09-30", "metrics": {"cet1": {"v": v, "period": "Sep 2026"}, "gnpa_f": {"v": 1.1, "period": "Sep 2026"}},
            "history": [{"end": "2026-06-30", "metrics": {"cet1": {"v": 19.6}, "nnpa_f": {"v": 0.4}}}]}


def test_a_total_ratio_filed_as_cet1_is_left_out_with_its_history():
    p = _piece()
    got = SM.without_total_as_cet1(p, SM.stated_crar(None, _biz("Q2 FY27")))
    assert "cet1" not in got["metrics"] and got["metrics"]["gnpa_f"]["v"] == 1.1
    assert got["history"] == [{"end": "2026-06-30", "metrics": {"nnpa_f": {"v": 0.4}}}]
    assert p["metrics"]["cet1"]["v"] == 18.87, "the kept piece is as filed"


@pytest.mark.parametrize("stated", [
    [], SM.stated_crar(None, _biz("Q2 FY27", value="21.9%")),                           # Kotak: 21.45 of CET1, 21.9 in all
    SM.stated_crar(None, _biz("Q1 FY27")),                                              # another quarter's
    SM.stated_crar(None, _biz("Q2 FY27", name="Capital adequacy, tier 1"))])            # a part of it, not the total
def test_a_cet1_its_documents_do_not_contradict_is_kept(stated):
    assert SM.without_total_as_cet1(_piece(), stated) == _piece()


def test_the_collectors_ratio_is_read_too():
    kc = {"measures": [{"key": "crar", "end": "2026-09-30", "v": 18.87}], "series": {"crar": [{"end": "2026-06-30", "v": 19.6}]}}
    assert [x[0] for x in SM.stated_crar(kc, None)] == ["2026-06", "2026-09"]
    assert "cet1" not in SM.without_total_as_cet1(_piece(), SM.stated_crar(kc, None))["metrics"]


def test_every_page_reads_the_checked_piece_and_a_new_read_the_kept_one(monkeypatch):
    from app import deepdive
    monkeypatch.setattr(SM, "as_read", lambda r, s: _piece())
    monkeypatch.setattr(kpi_collect, "stored", lambda s: None)
    monkeypatch.setattr(deepdive, "stored", lambda s: {"business": _biz("Q2 FY27")})
    assert "cet1" not in SM.stored("IN", "HDFCBANK")["metrics"]
    monkeypatch.setattr(deepdive, "stored", lambda s: (_ for _ in ()).throw(RuntimeError("down")))
    assert SM.stored("IN", "HDFCBANK")["metrics"]["cet1"]["v"] == 18.87


HDFC = [{"name": "Retail loans", "share_pct": 53.0, "what": "Mortgages and retail assets; share is of AUM mix, revenue is the loan book"},
        {"name": "Small and mid-market", "share_pct": 21.0, "what": "Business banking and transportation loans (loan book)"},
        {"name": "Corporate & other wholesale", "share_pct": 26.0, "what": "Loans to large corporates"}]


@pytest.mark.parametrize("segs,family,of", [
    (HDFC, "banks", "loans"),
    ([{"name": "Treasury", "what": ""}, {"name": "Other", "what": ""}], "banks", "mix"),
    ([{"name": "Treasury", "what": "treasury income"}, {"name": "Fees", "what": "fee income"}], "nbfc", "revenue"),
    ([{"name": "Equity", "what": "share is of AUM"}, {"name": "Debt", "what": ""}], "asset_managers", "aum"),
    ([{"name": "Roads", "what": "Highways; share of the order book"}, {"name": "Rail", "what": ""}], "capital_goods", "order_book"),
    ([{"name": "Grey cement", "what": "sells cement by volume"}, {"name": "White cement", "what": ""}], "cement", "revenue")])
def test_a_stated_split_says_what_its_shares_are_of(segs, family, of):
    assert SEG.share_of(segs, family) == of
    if of != "revenue":
        s, _gaps = SEG.segments({"segments": [{"share_pct": 50.0, **x} for x in segs]}, family)
        assert s.periods[0].share_of == of
