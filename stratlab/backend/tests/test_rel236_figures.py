"""Release 236: one EBITDA for every US filer (all its depreciation and amortisation, once), and capex that is the filed purchase of fixed assets or
none: never the growth of a balance sheet, which also counts companies bought, goodwill and leases."""
import inspect
import json
import re
from pathlib import Path

import httpx
import pytest

from app import data_rules, dcf_inputs, deepdive, latest_figures, main, stock_pages
from app.company_engine.figures import keep, us_lines
from app.intel import sec, theme_routes
from app.intel.screener import Screener
from tests.test_review_r8v import mem, us  # noqa: F401  (the settings table in memory, and a page built today)

APP = Path(main.__file__).parent
YEARS = (2023, 2024, 2025)


# ---------- US: depreciation and amortisation ----------
def facts(cash: dict | None = None, note: dict | None = None, sales: float = 10_000e6) -> dict:
    """Company facts of three annual reports. A line of the cash flow statement (`cash`) is given again by the next two reports, a note's (`note`)
    by none but its own year's."""
    out = {}

    def add(tag, by_year, again):
        rows = []
        for y, v in by_year.items():
            for r in range(y, min(y + again, YEARS[-1]) + 1):
                rows.append({"start": f"{y}-01-01", "end": f"{y}-12-31", "val": v, "form": "10-K", "fy": r, "fp": "FY", "filed": f"{r + 1}-02-10", "accn": f"a{r}"})
        out[tag] = {"units": {"USD": rows}}
    each = lambda v: v if isinstance(v, dict) else dict.fromkeys(YEARS, v)  # noqa: E731
    add("Revenues", each(sales), 2)
    for tag, v in (cash or {}).items():
        add(tag, each(v), 2)
    for tag, v in (note or {}).items():
        add(tag, each(v), 0)
    return {"us-gaap": out}


def da(f, y=2025):
    made, why, _ = sec.da_lines(f)
    e = f"{y}-12-31"
    return (made[e][0] / 1e6 if e in made else None), why.get(e)


@pytest.mark.parametrize("cash,note,want", [
    ({"Depreciation": 590e6, "AmortizationOfIntangibleAssets": 8_130e6}, None, 8_720),                                            # two lines (Broadcom)
    ({"DepreciationDepletionAndAmortization": 1_950e6}, {"Depreciation": 1_500e6, "AmortizationOfIntangibleAssets": 450e6}, 1_950),    # a whole total (Boeing)
    ({"DepreciationDepletionAndAmortization": 2_840e6, "AmortizationOfIntangibleAssets": 0.0}, None, 2_840),                        # one line, nothing else
    ({"OtherDepreciationAndAmortization": 750e6, "AmortizationOfIntangibleAssets": 2_250e6}, None, 3_000),                       # the rest beside it (AMD)
    ({"DepreciationDepletionAndAmortization": 188e6, "AmortizationOfIntangibleAssets": 190e6}, {"Depreciation": 188e6}, 378),       # called a total, is not (Entegris)
    ({"Depreciation": 500e6}, None, 500),                                                                                        # no intangibles at all
])
def test_every_filers_whole_depreciation_and_amortisation_once(cash, note, want):
    got, why = da(facts(cash, note))
    assert got == pytest.approx(want) and why is None


def test_lines_that_dont_settle_it_give_none_and_say_so():
    half = facts({"DepreciationDepletionAndAmortization": 1_600e6, "Depreciation": 900e6, "AmortizationOfIntangibleAssets": 1_500e6})      # (Fiserv)
    got, why = da(half)
    assert got is None and "some of the amortisation" in why
    lone = facts({"Depreciation": 500e6})
    lone["us-gaap"]["FiniteLivedIntangibleAssetsNet"] = {"units": {"USD": [{"end": f"{y}-12-31", "val": 6_000e6, "form": "10-K", "filed": f"{y + 1}-02-10", "accn": f"a{y}"} for y in YEARS]}}
    got, why = da(lone)
    assert got is None and "is not" in why


@pytest.mark.parametrize("tag", ["AmortizationOfFinancingCosts", "AmortizationOfDebtDiscountPremium", "CapitalizedContractCostAmortization", "OperatingLeaseRightOfUseAssetAmortizationExpense",
                                 "AmortizationOfDeferredPolicyAcquisitionCosts"])
def test_other_amortisation_is_never_added(tag):
    assert da(facts({"Depreciation": 500e6, tag: 300e6}))[0] == 500


def test_the_last_twelve_months_run_to_the_newest_quarter():
    old = {"2019-03-31": 1.0, "2019-06-30": 1.0, "2019-09-30": 1.0, "2019-12-31": 1.0}
    assert sec._ttm(old) == 4.0 and sec._ttm(old, "2026-09-30") is None and sec._ttm(old, "2019-12-31") == 4.0


def test_a_quarter_with_no_depreciation_yet_is_left_out_and_never_breaks_the_page():
    """Release 237: a small company with none the year before (Concrete Leveling) had no page: the logarithm of a quarter's zero."""
    f = facts({"DepreciationDepletionAndAmortization": {2023: 0, 2024: 0, 2025: 4_000}})
    rows = f["us-gaap"]["DepreciationDepletionAndAmortization"]["units"]["USD"]
    for (a, b), v in {("01-01", "03-31"): 0, ("04-01", "06-30"): 1_000, ("07-01", "09-30"): 1_500}.items():
        rows.append({"start": f"2025-{a}", "end": f"2025-{b}", "val": v, "form": "10-Q", "fy": 2025, "fp": "Q1", "filed": f"2025-{b}", "accn": f"q{b}"})
    got = sec._da_quarters(f)
    assert got.get("2025-06-30") == 1_000 and "2025-03-31" not in got


def test_the_quarters_a_deck_keeps_read_the_same_rule():
    assert "sec._depreciation(" in inspect.getsource(us_lines) and "DepreciationDepletionAndAmortization" not in inspect.getsource(us_lines)


def test_a_missing_ebitda_is_said_on_the_page():
    p = {"region": "US", "pl": {"cols": ["Dec 2025"], "rows": {"Sales": [100]}}, "ebitda_note": "EBITDA and its margin aren't shown for Dec 2025: why."}
    assert p["ebitda_note"] in deepdive.numbers(p)["notes"]


# ---------- India: capex ----------
COLS = ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]
T = lambda rows, **k: {"cols": COLS, "rows": rows, **k}  # noqa: E731


def india(capex=None, dep=(100, 110, 120, 130), cfi=(-150, -160, -170, -180), **k):
    return {"name": "Any Ltd", "company_id": "9", "basis": "consolidated", "pl": T({"Sales": [1000, 1100, 1200, 1300], "Depreciation": list(dep), "Net Profit": [90, 95, 99, 105]}),
            "balance": T({"Fixed Assets": [500, 520, 540, 1900], "CWIP": [10, 10, 10, 10], "Investments": [40, 50, 60, 70], "Borrowings": [5, 5, 5, 5], "Cash Equivalents": [8, 8, 8, 9]}),
            "cashflow": T({"Cash from Operating Activity": [200, 210, 220, 230], "Cash from Investing Activity": list(cfi), **({"Capex": capex} if capex else {})}, **k)}


def test_a_company_bought_is_never_capex():
    """TCS's Mar 2026: fixed assets up with a company bought, goodwill and leases; ₹14,969 crore worked out against ₹4,146 crore filed."""
    n = deepdive.numbers(india([-90, -95, -99, -120]))
    assert [y["capex"] for y in n["years"]] == [90, 95, 99, 120] and n["years"][-1]["fcf"] == 110 and "capex_note" not in n
    n = deepdive.numbers(india())
    assert all(y["capex"] is None and y["fcf"] is None for y in n["years"]) and "companies bought, goodwill and leases" in n["capex_note"]


def test_a_years_line_far_from_the_companys_own_is_a_misread_and_a_steady_low_one_is_not():
    f = data_rules.capex_misread
    assert f([-160, -170, -150, -165], [1000] * 4, [-1] * 4) == [False] * 4                   # leased planes, bought goodwill: low every year (IndiGo, Broadcom)
    assert f([-900, -1000, -5, -950], [1000] * 4, [-1000] * 4) == [False, False, True, False]     # a unit slip
    assert f([-163, -250, -450, -546, -636], [170, 400, 4_174, 3_453, 3_000], [-1] * 5) == [False] * 5       # its depreciation grew with a company bought (AMD)
    assert f([-900, -1000, 0, 0], [1000] * 4, [-1000, -1000, -4000, -4100]) == [False, False, True, True]    # nil bought, much spent (Tata Power)
    n = deepdive.numbers(india([-90, -95, 0, 0], cfi=(-150, -160, -900, -950)))
    assert [y["capex"] for y in n["years"]] == [90, 95, None, None] and "out of line with its other years" in n["capex_note"]


def test_a_year_the_breakdown_doesnt_cover_is_unknown_not_nil():
    n = deepdive.numbers(india([-90, -95, None, None], cfi=(-150, -160, -20, -180), capex_uncovered=["Mar 2026"]))
    assert [y["capex"] for y in n["years"]] == [90, 95, 0, None]


def test_every_builder_completes_a_company_one_way():
    for p in APP.rglob("*.py"):
        if p.name != "screener.py":
            assert not re.search(r"\.with_(?:cash|capex)\(", p.read_text()), p
    assert inspect.getsource(main).count("india_lines(") >= 4            # its own line, the analysis, the stock page and theme facts, the watchlist
    assert not re.search(r"estimat\w+ (?:from the balance|capex)|capex_estimated", "".join(p.read_text() for p in APP.rglob("*.py")), re.I)


def test_the_lines_are_read_once_and_a_busy_source_falls_back_on_the_kept_ones(monkeypatch):
    asked = []

    def handler(r):
        asked.append(r.url.params["parent"])
        return httpx.Response(200, json={"Fixed assets purchased": dict(zip(COLS, ("-90", "-95", "-99", "-120")))} if "Investing" in asked[-1] else {})
    s = Screener(transport=httpx.MockTransport(handler))
    page = {**india(), "fetched_at": "2026-12-20T10:00"}
    assert s.with_lines(page)["cashflow"]["rows"]["Capex"] == [-90, -95, -99, -120] and s.with_lines(page)["cashflow"]["rows"]["Capex"][-1] == -120
    assert sum("Investing" in a for a in asked) == 1
    down = Screener(transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    got = down.with_lines(page)
    assert got["capex_unread"] and "couldn't be read just now" in deepdive.numbers(got)["capex_note"]

    class Store:
        def get(self, region, sym):
            return {"basis": "consolidated", "tables": {"cashflow": {"cols": COLS[:3], "rows": {"Capex": [-90, -95, -99]}}}}
    kept = keep.with_kept_capex("IN", "ANY", got, Store())
    assert [y["capex"] for y in deepdive.numbers(kept)["years"]] == [90, 95, 99, None] and "capex_unread" not in kept
    lender = {**india(), "bank": True}
    asked.clear()
    assert "capex_unread" not in s.with_lines(lender) and not any("Investing" in a for a in asked)


# ---------- stored pages and themes ----------
def test_a_stored_page_from_before_is_built_again_once_the_larger_first():
    f = {"region": "IN", "years": [{"year": "Mar 2026"}], "market_cap": 9_000}
    assert stock_pages.figure_rule_due(f) and not stock_pages.figure_rule_due({**f, "fig_rule": data_rules.FIGURE_RULE})
    assert not stock_pages.figure_rule_due({**f, "market_cap": 900}) and not stock_pages.figure_rule_due({**f, "bank": True})
    src = inspect.getsource(theme_routes)
    assert "figure_rule_due" in src


def test_a_theme_works_a_row_out_again_when_its_pages_margin_moved(monkeypatch):
    monkeypatch.setattr(theme_routes, "_index_sales", lambda region: {})
    monkeypatch.setattr(theme_routes, "_index_margins", lambda region: {"A": (59.5, "Dec 2025"), "B": (30.4, "Dec 2025"), "C": (50.0, "Dec 2024")})
    dive = {"layers": [{"companies": [{"symbol": s, "ebitda": e, "year": "Dec 2025"} for s, e in (("A", 52.0), ("B", 30.0), ("C", 20.0))]}]}
    assert theme_routes.pages_restated("US", dive) == ["A"]


# ---------- the calculators ----------
def test_the_dcf_names_the_investments_it_leaves_out_in_both_markets():
    now = latest_figures.balance_now({**india(), "region": "IN"})
    assert now["other_investments"] == 70 and now["cash"] == 9
    rows = lambda v: {"units": {"USD": [{"end": "2025-12-31", "val": v, "form": "10-K", "filed": "2026-02-10", "accn": "a"}]}}  # noqa: E731
    e = "2025-12-31"
    us = sec.newest_balance({"us-gaap": {"MarketableSecuritiesCurrent": rows(5e6), "MarketableSecuritiesNoncurrent": rows(77e6)}}, "USD", {e: 30e6}, {e: 20e6}, {e: 100e6})
    assert us["other_investments"] == 77 and us["cash"] == 20 and us["short_term_investments"] == 5
    assert "other_investments" in inspect.getsource(dcf_inputs)


def test_a_page_from_before_waits_behind_the_stale_ones_and_a_new_build_is_never_queued(mem, monkeypatch):
    from app import screens
    mem.update({f"stocks:page:US:{s}": json.dumps({"ts": 1, "facts": f}) for s, f in (
        ("NEW", us(symbol="NEW")), ("BEFORE", us(symbol="BEFORE", fig_rule=None)), ("SMALL", us(symbol="SMALL", fig_rule=None, market_cap=900.0)))})
    monkeypatch.setattr(screens, "with_us_red", lambda rows: rows)
    old = screens.build_index("US", store=False)["_old"]
    assert set(old) == {"BEFORE"} and old["BEFORE"] < screens.BEHIND_FIRST
    now = 1_793_165_403.0
    page = {"ts": now - 60, "price_ts": now}
    assert stock_pages.fresh({**page, "facts": us()}, "US", now=now) and not stock_pages.fresh({**page, "facts": us(fig_rule=None)}, "US", now=now)
