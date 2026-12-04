"""acc113: company-data accuracy rules from the LIVE20 reviewer A report (each test fails on Release 103)."""
import pytest

from app import main  # noqa: F401, I001
from app import company_tables, stock_pages
from app.intel import sec


def _inst(eps_dims: bool):
    ctx = {"c": {"start": "2025-01-01", "end": "2025-12-31", "dims": {}},
           "a": {"start": None, "end": "2026-02-20", "dims": {"StatementClassOfStockAxis": "CommonStockMember"}},
           "b": {"start": None, "end": "2026-02-20", "dims": {"StatementClassOfStockAxis": "CommonClassAMember"}}}
    facts = [("dei", "TradingSymbol", "a", None, "HEI"), ("dei", "TradingSymbol", "b", None, "HEI.A"),
             ("dei", "EntityCommonStockSharesOutstanding", "a", "shares", "55,000,000"),
             ("dei", "EntityCommonStockSharesOutstanding", "b", "shares", "82,000,000"),
             ("us-gaap", "EarningsPerShareBasic", "c", "USD/shares", "3.5")]
    return {"contexts": ctx, "units": {}, "facts": facts}


def test_two_classes_with_one_eps_are_summed_equally():      # LIVE20-004: HEI's $19.4B was the common stock alone
    got = sec.class_shares(_inst(False))
    assert got["HEI"] == 137_000_000 and got["HEI-A"] == 137_000_000


def test_sec_state_marks_with_backslashes_and_capitals_are_tidied():      # LIVE20-033
    assert stock_pages.strip_registration("US BANCORP \\DE\\") == "US BANCORP"
    row = company_tables.peer_row({"symbol": "USB", "name": "US BANCORP \\DE\\"}, True)
    assert row["name"] == "US Bancorp"
    assert company_tables.peer_row({"symbol": "JPM", "name": "JPMORGAN CHASE & CO"}, True)["name"] == "JPMorgan Chase & Co"


def test_a_server_error_still_carries_the_cors_headers():      # LIVE20-028
    from fastapi.testclient import TestClient
    from app.main import app
    from app.config import settings

    @app.get("/__acc113_boom")
    def boom():
        raise RuntimeError("boom")
    origin = settings.FRONTEND_ORIGINS[0]
    r = TestClient(app, raise_server_exceptions=False).get("/__acc113_boom", headers={"Origin": origin})
    assert r.status_code == 500
    assert r.headers.get("access-control-allow-origin") == origin
    assert r.json()["detail"]["code"] == "server_error"


def _page(**kw):
    f = {"region": "US", "symbol": "ACME", "price": 100.0, "price_at": "2026-12-01", "market_cap": 50_000.0, "market_cap_unit": "$ million",
         "unit": "$ million", "pe": 20.0, "bank": False, "years": [{"year": "Dec 2025", "sales": 20_000.0, "profit": 2_500.0}], "v": 99}
    return {**f, **kw}


def test_a_price_that_has_not_traded_or_an_impossible_book_value_leaves_the_value_out():      # LIVE20-005
    assert stock_pages.cap_problem(_page()) is None
    assert stock_pages.cap_problem(_page(price_flat=5)) == "price has not traded"
    assert stock_pages.shown_cap(_page(price_flat=7)) is None
    assert stock_pages.cap_problem(_page(bank=True, pb=11.7)) == "price to book out of range"      # WBHC
    assert stock_pages.cap_problem(_page(bank=True, pb=7.9)) is None
    assert stock_pages.cap_problem(_page(pb=49.7)) == "price to book out of range"                 # IDream
    assert stock_pages.cap_problem(_page(pb=29.0)) is None


def test_flat_sessions_count_the_trailing_sessions_with_no_trade():
    flat = {"o": 6.83, "h": 6.83, "l": 6.83, "c": 6.83}
    assert stock_pages.flat_sessions([{"o": 1, "h": 2, "l": 1, "c": 2}] + [flat] * 6) == 6
    assert stock_pages.flat_sessions([flat, {"o": 1, "h": 2, "l": 1, "c": 2}]) == 0
    bars = [{"t": f"2026-11-{d:02d}", **flat} for d in range(2, 9)]
    assert stock_pages.price_facts(bars)["price_flat"] == 7


def test_a_theme_row_names_why_a_value_was_left_out_and_holds_one_far_from_the_page():      # LIVE20-005
    from app.intel import theme_data
    f = _page(price_flat=6)
    r = theme_data.validate_row({"symbol": "ACME", "cap": 6830.0, "profit": 1.0, "net": 1.0, "revenue": 10.0}, f, None)
    assert "has not traded" in r["cap_excluded"]
    r = theme_data.validate_row({"symbol": "ACME", "cap": 6830.0}, _page(page_cap=2500.0), None)
    assert r["cap"] is None and "10%" in r["cap_excluded"]
    r = theme_data.validate_row({"symbol": "ACME", "cap": 2600.0}, _page(page_cap=2500.0), None)
    assert r["cap"] == 2600.0 and "cap_excluded" not in r


def test_a_p_e_that_does_not_fit_the_full_year_is_flagged_and_left_out():      # LIVE20-019
    loss = _page(years=[{"year": "Mar 2026", "sales": 100.0, "profit": -5.0}])
    assert stock_pages.pe_problem(loss) == "full-year loss" and stock_pages.shown_pe(loss) is None
    gain = _page(pe=4.3, market_cap=1_000.0, years=[{"year": "Dec 2025", "sales": 500.0, "profit": 40.0}])      # cap/profit 25
    assert stock_pages.pe_problem(gain) and stock_pages.shown_pe(gain) is None
    assert stock_pages.shown_pe(_page()) == 20.0
    assert stock_pages.shown_pe(_page(pe=24.0)) == 24.0          # 20x on the year, 24x on four quarters: a fit


def test_no_p_e_is_made_across_a_demerger():      # LIVE20-007
    f = _page(pe_basis="year", pe_end="2025-12-31", demerger_on="2026-04-01")
    assert stock_pages.pe_problem(f) == "earnings from before a demerger or spin-off"
    assert stock_pages.shown_pe(f) is None
    assert stock_pages.pe_problem(_page(pe_basis="ttm", pe_end="2027-06-30", demerger_on="2026-04-01")) is None
    assert stock_pages.pe_problem(_page(pe_basis="year", pe_end="2025-12-31")) is None


def test_a_gnpa_from_over_two_quarters_ago_is_stale():      # LIVE20-008
    from app.intel import company
    scr = {"quarters": {"cols": ["Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025"],
                        "rows": {"Gross NPA %": [2.9, None, None, None, None], "Net NPA %": [0.7, 0.6, 0.5, 0.4, 0.3]}}}
    got = {i["label"]: i for i in company.bank_metrics(scr)}
    assert got["Gross NPA"].get("stale") == "Sep 2024" and "Stale" in got["Gross NPA"]["note"]
    assert "stale" not in got["Net NPA"]
    from app.data_rules import stale_quarter
    assert stale_quarter(["a", "b", "c"], 0) and not stale_quarter(["a", "b", "c"], 1)
    q = {"cols": ["Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025"], "rows": {"Gross NPA %": [2.9, None, None, None]}}
    assert "gnpa" not in (stock_pages.lender_figures({"quarters": q, "pl": {}, "balance": {}}) or {})


def test_capex_far_below_depreciation_is_suppressed():      # LIVE20-023
    from app import deepdive
    from app.data_rules import capex_plausible
    assert not capex_plausible(4000.0, 20000.0) and not capex_plausible(7864.0, 20000.0, floor=0.5) and capex_plausible(30000.0, 20000.0) and capex_plausible(0.0, 5.0)
    p = {"region": "IN", "pl": {"cols": ["Mar 2018", "Mar 2019"], "rows": {"Sales": [400000.0, 600000.0], "Depreciation": [18000.0, 20000.0],
                                                                         "Net Profit": [30000.0, 40000.0]}},
         "balance": {"cols": ["Mar 2018", "Mar 2019"], "rows": {}},
         "cashflow": {"cols": ["Mar 2018", "Mar 2019"], "rows": {"Capex": [-40000.0, -4000.0], "Cash from Operating Activity": [50000.0, 60000.0]}}}
    years = deepdive.numbers(p)["years"]
    assert years[0]["capex"] == 40000.0 and years[1]["capex"] is None and years[1]["capex_cut"] is True and years[1]["fcf"] is None


def test_the_own_row_of_the_peers_table_reads_the_headers_figures_and_a_high_p_e_is_flagged():      # LIVE20-027, 004
    row = {"symbol": "NVDA", "name": "NVIDIA", "own": True, "market_cap": 3_660_000.0, "sales_growth": 12.3, "pe": 19.2}
    got = company_tables.header_figures(row, _page(market_cap=3_780_000.0, pe=19.8, years=[{"year": "Dec 2025", "sales": 1e6, "profit": 190_909.0}], growth={"sales_cagr_3y": 3.4}))
    assert got["market_cap"] == 3_780_000.0 and got["pe"] == 19.8 and got["sales_growth"] == 3.4
    med = {"pe": 11.6, "pe_n": 7}
    assert "pe_check" in company_tables.pe_check({"pe": 24.0}, med) and "pe_check" not in company_tables.pe_check({"pe": 23.0}, med)


def test_a_large_companys_revenue_growth_beyond_50_percent_needs_the_annual_figures():      # LIVE20-006
    from app.intel import routes
    c = {"symbol": "JPM", "market_cap": 8.6e11, "metrics": [{"title": "Growth", "items": [
        {"label": "Revenue YoY", "value": 109.0, "unit": "%±"}, {"label": "Revenue 3Y", "value": 12.3, "unit": "%±"}]}]}
    old = routes.public_facts
    try:
        routes.public_facts = lambda r, s: {"years": [{"year": "Dec 2024", "sales": 160_000.0}, {"year": "Dec 2025", "sales": 180_000.0}]}
        out = routes.yoy_confirmed("US", c)
        assert routes._metric(out, "Revenue YoY") is None and routes._metric(out, "Revenue 3Y")
        routes.public_facts = lambda r, s: {"years": [{"year": "Dec 2024", "sales": 100_000.0}, {"year": "Dec 2025", "sales": 190_000.0}]}
        assert routes._metric(routes.yoy_confirmed("US", c), "Revenue YoY")             # the annual figures confirm it
        small = {**c, "market_cap": 2e9}
        assert routes._metric(routes.yoy_confirmed("US", small), "Revenue YoY")         # not a large company: as it is
    finally:
        routes.public_facts = old


def test_stored_closes_are_checked_against_the_official_close_and_mismatches_alert():      # LIVE20-038
    from app import admin_jobs, official_close
    official = {"ICICIBANK": 1349.0, "TCS": 2076.0, "INFY": 1500.0, "A": 10.0, "B": 10.0, "C": 10.0, "D": 10.0}
    stored = {"ICICIBANK": 1650.0, "TCS": 2077.0, "INFY": 1500.0, "A": 11.0, "B": 9.0, "C": 12.0, "D": 8.0}
    got = official_close.compare_closes("2026-12-01", stored, official)
    assert got["checked"] == 7 and got["mismatched"] == 5 and got["alert"] is True and got["worst"][0]["symbol"] == "ICICIBANK"
    assert official_close.compare_closes("2026-12-01", {"TCS": 2077.0}, official)["mismatched"] == 0       # 0.05%: the official close's own basis
    pending = official_close.compare_closes("2026-12-01", stored, None)
    assert pending["pending"] and not pending["alert"]
    wide = {f"S{i}": 100.0 for i in range(2000)}
    one_off = official_close.compare_closes("2026-12-01", {**wide, "S1": 150.0}, wide)
    assert one_off["mismatched"] == 1 and one_off["alert"] is False                                           # one in two thousand is not an alert


def test_the_breadth_job_row_says_when_closes_differ_from_the_official_file():
    from app import admin_jobs
    from types import SimpleNamespace
    st = {"IN": {"ran_at": "2026-12-01T13:00:00+00:00", "as_of": "2026-12-01", "loaded": 10, "close_check": {
        "day": "2026-12-01", "checked": 100, "mismatched": 9, "alert": True, "pending": False,
        "worst": [{"symbol": "ICICIBANK", "stored": 1650.0, "official": 1349.0, "pct": 22.3}]}}}
    m = SimpleNamespace(breadth=SimpleNamespace(status=lambda: st, due_label=lambda r: "4:35 PM ET"),
                        breadth_runner=SimpleNamespace(running=None, started_at=None))
    import app.admin_jobs as aj
    old = aj._m
    try:
        aj._m = lambda: m
        row = next(r for r in aj.rows() if r["id"] == "breadth")
    finally:
        aj._m = old
    assert row["state"] == "warn" and "ICICIBANK 1,650.00 against 1,349.00" in row["error"]


def test_floats_leave_the_api_rounded():      # LIVE20-032
    from app.responses import safe
    got = safe({"a": 0.1 + 0.2, "b": [19439028404.616165, 1.08123], "c": float("nan"), "d": {"e": 3.1999999999999997}, "n": 5, "px": 2077.0})
    assert got == {"a": 0.3, "b": [19439028404.6, 1.08123], "c": None, "d": {"e": 3.2}, "n": 5, "px": 2077.0}


def test_a_company_worth_100_billion_or_more_may_trade_above_30_times_book():
    # (rel105 merging acc113) Apple, Nvidia, Eli Lilly: a real P/B above 30; the limit is for smaller companies
    assert stock_pages.cap_problem(_page(market_cap=2_700_000.0, pb=36.7)) is None
    assert stock_pages.cap_problem(_page(market_cap=2_700_000.0, pb=36.7, bank=True)) == "price to book out of range"
    assert stock_pages.cap_problem(_page(market_cap=50_000.0, pb=36.7)) == "price to book out of range"


def test_a_gain_driven_or_negative_book_p_e_is_flagged_acc123():      # LIVE21 N-05 (Vodafone Idea)
    yr = {"year": "Mar 2026", "sales": 1000.0, "profit": 600.0, "other_income": 700.0, "pbt": 650.0}
    f = _page(pe=3.5, market_cap=2100.0, years=[yr])
    assert "gain-driven" in stock_pages.pe_problem(f) and stock_pages.shown_pe(f) is None
    assert stock_pages.pe_problem(_page(pe=3.5, market_cap=2100.0, years=[{**yr, "other_income": 100.0}])) is None
    assert stock_pages.pe_problem(_page(book_value=-4.09, years=[{"year": "Mar 2026", "sales": 100.0, "profit": 5.0}])) == "negative book value"
    assert stock_pages.shown_pe(_page(pb=-2.0)) is None
