"""funds211: three more fund houses' monthly portfolios (Motilal Oswal, Mirae Asset, Invesco), each read from the list its own page loads;
fixtures are trimmed real copies of their October and November 2026 files (rows dropped, no figure edited)."""
import json
from pathlib import Path
from urllib.parse import unquote

import pytest

from app import db, mf_portfolio as P, mf_schemes as M

FIX = Path(__file__).parent / "fixtures" / "mf207"


def text(name):
    return (FIX / name).read_text()


def test_motilal_lists_the_month_end_workbook_not_the_fortnightly_ones():
    got = P._links_motilal(text("motilal_listing.json"), "")
    assert sorted(got) == ["2026-10-31", "2026-11-30"] and all(len(v) == 1 for v in got.values())
    assert unquote(got["2026-11-30"][0]).endswith("/2026/dec/Scheme Portfolio Details November 2026.xlsx") and " " not in got["2026-11-30"][0]


def test_mirae_lists_each_scheme_that_holds_shares():
    got = P._links_mirae(text("mirae_listing.json"), "")
    assert sorted(got) == ["2026-10-31", "2026-11-30"]
    assert [len(v) for v in got.values()] == [2, 2]                      # the liquid fund's file isn't asked for
    assert not P.NO_SHARES.search("Invesco India PSU Equity Fund") and P.NO_SHARES.search("Mirae Asset PSU Bond Fund")


def test_invesco_lists_a_file_a_scheme_and_month():
    got = P._links_invesco(text("invesco_listing.json"), "")
    assert sorted(got) == ["2026-09-30", "2026-10-31", "2026-11-30"]      # December's address is still empty
    assert all(u.startswith("https://www.invescomutualfund.com/docs/") for v in got.values() for u in v)


def test_invesco_asks_for_last_year_too_in_january(monkeypatch):
    class Jan(P.date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 12)
    monkeypatch.setattr(P, "date", Jan)
    assert [u[-26:] for u, _ in P._list_invesco()] == ["2027&classification=equity", "2027&classification=hybrid",
                                                       "2026&classification=equity", "2026&classification=hybrid"]


def test_each_workbook_names_its_fund_not_the_house():
    mo = P.read_workbook((FIX / "motilal_2026-11-30.xlsx").read_bytes(), "2026-11-30")
    assert [s["title"] for s in mo["schemes"]] == ["Motilal Oswal Nifty 50 ETF", "Motilal Oswal Midcap Fund"] or \
        sorted(s["title"] for s in mo["schemes"]) == ["Motilal Oswal Midcap Fund", "Motilal Oswal Nifty 50 ETF"]
    etf = next(s for s in mo["schemes"] if s["title"].endswith("ETF"))
    assert etf["rows"]["INE040A01034"] == [132154.0, 11.09, 1155.42]
    mi = P.read_workbook((FIX / "mirae_man50etf_nov2026.xlsx").read_bytes(), "2026-11-30")["schemes"][0]
    assert mi["title"] == "Mirae Asset Nifty 50 ETF" and mi["rows"]["INE040A01034"][:2] == [7734413.0, 11.0902]
    inv = P.read_workbook((FIX / "invesco_contra_2026-11-30.xlsx").read_bytes(), "2026-11-30")
    assert inv["schemes"][0]["title"] == "Invesco India Contra Fund" and inv["schemes"][0]["rows"]["INE090A01021"][:2] == [9315177.0, 7.27]
    assert inv["skipped"] == []                                          # its second sheet is about the same fund, not one that failed


@pytest.fixture
def store(monkeypatch):
    kept: dict[str, str] = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(P, "PAUSE", 0)
    amc = {"motilal": "Motilal Oswal Mutual Fund", "mirae": "Mirae Asset Mutual Fund", "invesco": "Invesco Mutual Fund"}
    names = [("motilal", "Motilal Oswal Midcap Fund", "Equity Scheme - Mid Cap Fund"), ("motilal", "Motilal Oswal Nifty 50 ETF", "Other Scheme - Other  ETFs"),
             ("mirae", "Mirae Asset Nifty 50 ETF", "Other Scheme - Other  ETFs"), ("mirae", "Mirae Asset Large Cap Fund", "Equity Scheme - Large Cap Fund"),
             ("invesco", "Invesco India Contra Fund", "Equity Scheme - Contra Fund")]
    by_id = {str(i): {"key": M.fund_key(n), "name": n, "amc": amc[s], "category": c} for i, (s, n, c) in enumerate(names)}
    monkeypatch.setattr(M, "funds", lambda: {"by_id": by_id, "by_key": {f["key"]: i for i, f in by_id.items()}})
    asked = []

    def fetch(url, payload=None):
        asked.append((url, payload))
        u = unquote(url)
        if "search-documents.json" in u:
            return text("motilal_listing.json").encode()
        if "GetDownloadsData" in u:
            return text("mirae_listing.json").encode() if payload else b""
        if "CompleteMonthlyHoldings" in u:
            return text("invesco_listing.json").encode() if "equity" in u else b"[]"
        if "/motilal-mf/" in u:
            return (FIX / ("motilal_2026-11-30.xlsx" if "November" in u else "motilal_2026-10-31.xlsx")).read_bytes()
        name = FIX / ("mirae_" + u.rsplit("/", 1)[1])
        if name.exists():
            return name.read_bytes()
        if "contra-fund_nov_2026" in u:
            return (FIX / "invesco_contra_2026-11-30.xlsx").read_bytes()
        raise OSError(u)
    monkeypatch.setattr(P, "fetch", fetch)
    P.forget()
    yield asked
    P.forget()


def test_the_three_houses_end_to_end(store):
    assert {s: P.refresh_source(s) for s in ("motilal", "mirae", "invesco")} == {"motilal": 2, "mirae": 1, "invesco": 1}
    assert ("https://www.miraeassetmf.co.in/AjaxService/GetDownloadsData", {"request": {"modulename": "portfolio_tab1", "pgno": 1, "pgsize": 200}}) in store
    h = P.fund_holdings(M.fund_key("Motilal Oswal Midcap Fund"))
    assert (h["house"], h["month"], h["prev_month"]) == ("Motilal Oswal", "2026-11-30", "2026-10-31")
    # HDFC Bank: held by index funds here and by funds a manager picks for; the two are counted apart and the index funds come last
    v = P.stock_view("INE040A01034")
    flags = [r["by_rule"] for r in v["rows"]]
    assert flags == sorted(flags) and v["by_rule_held"] == 2 and v["held"] == sum(1 for r in v["rows"] if not r["by_rule"] and r["qty"])
    assert sum(v["counts"].values()) == flags.count(False)


def test_index_and_arbitrage_funds_are_told_from_the_rest():
    assert P.by_rule("Motilal Oswal Nifty 50 ETF", "") and P.by_rule("X Nifty Bank Index Fund", "") and P.by_rule("X Fund", "Hybrid Scheme - Arbitrage Fund")
    assert not P.by_rule("DSP Flexi Cap Fund", "Equity Scheme - Flexi Cap Fund") and not P.by_rule("Quant Active Fund", "")
