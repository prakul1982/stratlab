"""ov252: figures filed at the wrong scale are left out in one place (app/figure_scale.py), for a company's page, its deck and its Excel, India and US."""
import copy
import gzip
import json
import pathlib

import pytest

from app import figure_scale as FS, stock_pages
from app.company_engine import identity
from app.company_engine.figures import keep, us_lines, us_long, us_returns
from app.intel import screener, sec

HERE = pathlib.Path(__file__).parent / "fixtures"
YEARS = ["Sep 2021", "Sep 2022", "Sep 2023", "Sep 2024", "Sep 2025"]


def _company(scale=1000.0, **more):
    """A small maker of medicines in the deep dive's shape, its latest year `scale` times too large (Universe Pharmaceuticals' own page, 30 Dec 2026)."""
    k = scale
    return {"region": "US", "currency": "USD", "name": "A small maker", "year_end": "2025-09-30", "shares": 1.0e6,
            "pl": {"cols": list(YEARS), "rows": {"Sales": [48.0, 40.0, 32.0, 23.0, 17.859 * k], "Operating Profit": [15.0, -5.0, -4.0, -7.0, -3.1 * k],
                                                 "OPM %": [31.0, -12.0, -12.0, -30.0, -17.4], "Net Profit": [11.0, -8.0, -6.6, -9.0, -3.672 * k]}},
            "balance": {"cols": list(YEARS), "rows": {"Equity": [50.0, 44.0, 37.0, 30.0, 26.0 * k], "Borrowings": [4.0, 4.0, 5.0, 6.0, 9.257 * k]}},
            "cashflow": {"cols": list(YEARS), "rows": {"Cash from Operating Activity": [9.0, -3.0, -5.0, -6.0, -2.0 * k]}},
            "more": {"pl": {"Interest": [0.2, 0.2, 0.3, 0.3, 0.4 * k]}}, "quarters": {"cols": [], "rows": {}}, **more}


def test_a_year_filed_a_thousand_times_too_large_is_left_out_of_every_table_and_named():
    p = _company()
    got = sec.price_ratios(p, 1.0)                                   # a market value of $1 million beside sales of $17,859 million
    for t in ("pl", "balance", "cashflow"):
        assert got[t]["cols"] == YEARS[:-1] and all(len(v) == 4 for v in got[t]["rows"].values())
    assert got["more"]["pl"]["Interest"] == [0.2, 0.2, 0.3, 0.3] and got["year_end"] == "2024-09-30"
    assert got["scale_left_out"] == ["Sep 2025"] and "Sep 2025" in got["scale_note"] and "unit" in got["scale_note"]
    assert got["ratios"] == sec.ratios({**_company(1), "pl": got["pl"], "balance": got["balance"], "cashflow": got["cashflow"], "year_end": "2024-09-30"}, 1.0)
    assert p["pl"]["cols"] == YEARS                                  # what was given is not changed


def test_the_same_rule_for_an_indian_company():
    p = {**_company(), "region": "IN", "currency": None, "ratios": {"Market Cap": 60.0}}
    assert FS.tables_checked(p)["scale_left_out"] == ["Sep 2025"]
    # an earlier year: the next year back at the old size says it did not happen, with no market value to set it against
    q = _company(1)
    for t in ("pl", "balance", "cashflow"):
        for label, v in q[t]["rows"].items():
            if "%" not in label:
                v[2] *= 1000
    assert FS.tables_checked({**q, "region": "IN"})["scale_left_out"] == ["Sep 2023"]


@pytest.mark.parametrize("why, p", [
    ("a year in line", {**_company(1), "ratios": {"Market Cap": 1.0}}),
    ("a business handed over in a demerger: as large as its market value says", {**_company(), "ratios": {"Market Cap": 60000.0}}),
    ("no market value and no later year: nothing says it did not happen", _company()),
    ("sales alone jump: a start-up's first contract", {**_company(1), "ratios": {"Market Cap": 1.0}, "pl": {"cols": YEARS, "rows": {
        "Sales": [0.05, 0.04, 0.05, 0.06, 90.0], "Net Profit": [-8.0, -9.0, -9.0, -12.0, -20.0]}}}),
])
def test_what_really_happened_is_not_left_out(why, p):
    assert FS.tables_checked(p) is p, why


def test_one_amount_at_the_wrong_scale_goes_and_its_year_stays():
    p = _company(1)
    p["pl"]["rows"]["Net Profit"][2] = -6581.0                       # the page's other fault: a loss of $6,581 million on sales of $32 million
    got = FS.tables_checked(p)
    assert got["pl"]["cols"] == YEARS and got["pl"]["rows"]["Net Profit"] == [11.0, -8.0, None, -9.0, -3.672]
    assert not got["scale_left_out"] and "scale_note" not in got


def _facts(with_later=True):
    """Company facts of three annual reports, each with its year before too; the last is tagged a thousand times too large."""
    f = {}
    lines = {"Revenues": [48.0, 40.0, 32.0, 23.0], "NetIncomeLoss": [11.0, -8.0, -6.6, -9.0], "GrossProfit": [20.0, 14.0, 11.0, 7.0],
             "IncomeTaxExpenseBenefit": [3.0, 1.0, 1.0, 0.5], "NetCashProvidedByUsedInOperatingActivities": [9.0, -3.0, -5.0, -6.0]}
    reports = [("a-22", 2022, 1), ("a-23", 2023, 1), ("a-24", 2024, 1000)] if with_later else [("a-22", 2022, 1), ("a-23", 2023, 1)]
    for name, vals in lines.items():
        rows = []
        for acc, year, k in reports:
            for y in (year - 1, year):
                rows.append({"start": f"{y - 1}-10-01", "end": f"{y}-09-30", "val": vals[y - 2021] * 1e6 * k, "accn": acc, "fy": year, "fp": "FY", "form": "10-K",
                             "filed": f"{year}-12-20"})
        f[name] = {"units": {"USD": rows}}
    f["WeightedAverageNumberOfDilutedSharesOutstanding"] = {"units": {"shares": [{"start": "2023-10-01", "end": "2024-09-30", "val": 2.0e6, "accn": "a-24", "form": "10-K",
                                                                                  "filed": "2024-12-20", "fy": 2024, "fp": "FY"}]}}
    return {"facts": {"us-gaap": f}, "entityName": "A small maker", "cik": 1}


def test_a_filing_whose_earlier_years_are_at_another_scale_is_left_out_whole():
    raw = _facts()
    got = sec.drop_scale_slips(raw["facts"])["us-gaap"]
    assert {r["accn"] for r in got["Revenues"]["units"]["USD"]} == {"a-22", "a-23"}
    assert got["WeightedAverageNumberOfDilutedSharesOutstanding"]["units"]["shares"]                  # a count of shares has no such unit
    p = sec.build(raw)
    assert p["pl"]["cols"] == ["Sep 2021", "Sep 2022", "Sep 2023"] and p["pl"]["rows"]["Sales"] == [48.0, 40.0, 32.0]
    assert p["scale_left_out"] == ["Sep 2024"] and "Sep 2024" in p["scale_note"]
    # the deck's own readers of the same facts: the filed lines and the cash returned
    assert all(d["q"].get("revenue", 0) < 1000 for d in us_lines.docs_from(raw).values())
    assert us_returns.years_from(raw) == []
    # and the ten-year piece kept for the deck and its Excel says so
    page = us_long.page_of(p)
    assert keep.piece_of(page, "US", "SML")["scale_left_out"] == ["Sep 2024"]


def test_two_reports_that_differ_with_nothing_to_tell_them_apart_are_both_left():
    raw = _facts()
    for body in raw["facts"]["us-gaap"].values():
        for u, rows in body["units"].items():
            body["units"][u] = [r for r in rows if r["accn"] != "a-22"]
    assert sec.wrong_filings(raw["facts"]) == set()


def test_the_page_says_it_and_a_page_stored_before_the_rule_shows_none_of_it():
    ys = [{"year": y, "sales": s, "profit": pr, "debt": d, "worth": w, "opm": 1.0} for y, s, pr, d, w in
          zip(YEARS, (48, 40, 32, 23, 17859), (11, -8, -6581, -9, -3672), (4, 4, 5, 6, 9257), (50, 44, 37, 30, 26000))]
    old = {"region": "US", "years": ys, "market_cap": 0.8, "growth": {"sales_cagr_3y": 663.4}, "net_margin": -20.6, "debt": 9257, "name": "A small maker"}
    keepf = copy.deepcopy(old)
    got = FS.facts_checked(old)
    assert [y["year"] for y in got["years"]] == YEARS[:-1] and got["years"][2]["profit"] is None and got["growth"] == {}
    assert got["debt"] is None and got["net_margin"] is None and "Sep 2025" in got["currency_note"] and old == keepf
    assert FS.page_due(old) and not FS.page_due({**old, "scale_rule": FS.RULE}) and not FS.page_due({**old, "years": ys[:2]})
    now = 1_800_000_000
    assert not stock_pages.fresh({"ts": now - 7200, "facts": {**old, "v": stock_pages.FACTS_VERSION}}, "US", now)


def test_stored_pages_are_read_through_the_rule(monkeypatch):
    f = {"region": "US", "name": "A small maker", "market_cap": 0.8, "growth": {"sales_cagr_3y": 663.4}, "v": stock_pages.FACTS_VERSION,
         "years": [{"year": y, "sales": s, "profit": p, "debt": d} for y, s, p, d in zip(YEARS, (48, 40, 32, 23, 17859), (11, -8, -7, -9, -3672), (4, 4, 5, 6, 9257))]}
    monkeypatch.setattr(stock_pages, "_setting", lambda key: {"ts": 0, "facts": f})
    monkeypatch.setattr(stock_pages, "reporting_name", lambda *a: None)
    pages = stock_pages.Pages(lambda *a: None, per_minute=0)
    assert pages.peek("US", "SML")["years"][-1]["year"] == "Sep 2024"
    assert pages.get("US", "SML", {})["years"][-1]["year"] == "Sep 2024"


def test_the_deck_says_a_year_is_left_out_and_prints_no_figure_there():
    assert not any(c.isdigit() for c in FS.PLAIN)
    h, _ = identity.header({"region": "US", "symbol": "SML", "page_facts": {"name": "A", "scale_left_out": ["Sep 2025"]}}, identity.FamilyPick(family="general"),
                           identity.Statements(), identity.Quarterly())
    assert FS.PLAIN in h.basis_note


REAL = sorted([*HERE.glob("sec_r*/*-companyfacts.json"), *(p for p in HERE.glob("sec_live/*.json.gz") if "ads_texts" not in p.name)])


@pytest.mark.parametrize("path", REAL, ids=lambda p: p.name.split(".")[0])
def test_real_companies_keep_every_figure(path):
    d = json.loads(gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_text())
    subs = d.get("subs")
    d = d["facts"] if subs else d
    assert not sec.wrong_filings(d["facts"])
    if path.name.startswith("xom_holdings"):
        return                                   # a new listed parent with no annual report of its own yet
    p = sec.build(d, subs)
    assert "scale_left_out" not in p and "scale_note" not in p


def test_a_real_indian_page_keeps_every_figure():
    p = screener.parse(((HERE / "screener_reliance.html").read_text()))
    assert p["pl"]["cols"] and FS.tables_checked(p) is p
