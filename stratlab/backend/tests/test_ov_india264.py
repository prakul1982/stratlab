"""Release 264: India's figures against what the companies filed with the exchange; the rules are shared with the US."""
import pytest

from app import data_rules, deepdive
from app.company_engine.model import ratios as R
from app.intel import screener


def page(sales, profit=None, cols=None, table="quarters"):
    cols = cols or ["Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026"]
    rows = {"Sales": sales, "Net Profit": profit or [1.0] * len(sales)}
    other = {"cols": ["Mar 2025", "Mar 2026"], "rows": {"Sales": [142.0, 25.0], "Net Profit": [-15.0, -34.0]}}
    return {"ratios": {}, "pl": other, "quarters": other, "balance": None, **{table: {"cols": cols, "rows": rows}}}


def test_sales_below_nil_have_no_growth_either_way():
    """Lasa Supergenerics' quarter to Mar 2026, -0.13 as filed, was "-100.3%" on a year before; and the quarter a year after one below nil had a growth too."""
    assert data_rules.sales_change(-0.13, 39.14) is None and data_rules.sales_change(10, -5) is None and data_rules.sales_change(10, 0) is None
    assert data_rules.sales_change(0, 10) == -100 and data_rules.sales_change(11, 10) == pytest.approx(10)
    q = deepdive.numbers(page([39.14, 20.01, 3.06, 2.2, -0.13]))["quarters"]
    assert q[-1]["sales"] == -0.13 and q[-1]["sales_yoy"] is None
    q = deepdive.numbers(page([-5.0, 20.01, 3.06, 2.2, 10.0]))["quarters"]
    assert q[-1]["sales_yoy"] is None
    got = screener.summary(page([39.14, 20.01, 3.06, 2.2, -0.13]))
    assert got["latest_yoy"]["sales"] is None
    assert screener.summary(page([10.0, -2.0], [1.0, -4.0], ["Mar 2025", "Mar 2026"], "pl"))["net_margin"] is None          # never a margin of 200%


def test_sales_below_nil_are_said_to_be_the_companys_own():
    said = data_rules.below_nil_note(page([39.14, 20.01, 3.06, 2.2, -0.13]))
    assert said == "Revenue below nil for the Mar 2026 quarter is as the company filed it: more was taken back or lost than was earned."
    assert data_rules.below_nil_note(page([39.14, 20.01, 3.06, 2.2, 0.0])) == ""
    assert "Mar 2025" in data_rules.below_nil_note(page([-1.0, 3.0], None, ["Mar 2025", "Mar 2026"], "pl"))


def _page(years, sales, quarters=(), q_sales=()):
    return {"pl": {"cols": list(years), "rows": {"Sales": list(sales), "Net Profit": [x / 10 for x in sales], "OPM %": [20.0] * len(years)}},
            "quarters": {"cols": list(quarters), "rows": {"Sales": list(q_sales), "Net Profit": [x / 10 for x in q_sales]}}, "ratios": {}}


def test_a_nine_month_year_is_named_and_nothing_grows_from_it():
    """Gillette India: years to June, then nine months to March 2025, which the source leaves plain."""
    from app import company_tables, year_ends
    from app.intel import screener
    q = ["Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026"]
    p = year_ends.with_short_years(_page(["Jun 2023", "Jun 2024", "Mar 2025", "Mar 2026", "TTM"], [2477.0, 2633.0, 2235.0, 3100.0, 3211.0],
                                         q, [645.0, 782.0, 686.0, 767.0, 707.0, 811.0, 790.0, 792.0]))
    assert p["pl"]["cols"] == ["Jun 2023", "Jun 2024", "Mar 2025 9m", "Mar 2026", "TTM"]
    s = screener.summary(p)
    assert s["sales_yoy"] is None and s["profit_yoy"] is None and s["sales_cr"] == 3211.0
    assert company_tables._growth([2633.0, 2235.0, 3100.0], p["pl"]["cols"][1:4]) is None
    # a company whose column after the move holds all four quarters is a whole year; one the source names is left; and plain years are left
    whole = _page(["Jun 2024", "Mar 2025"], [2633.0, 2880.0], q[:4], [645.0, 782.0, 686.0, 767.0])
    assert year_ends.with_short_years(whole) is whole
    named = _page(["Dec 2021", "Mar 2023 15m", "Mar 2024"], [16152.0, 22210.0, 19959.0])
    assert year_ends.with_short_years(named) is named
    assert company_tables._growth([16152.0, 22210.0, 19959.0], named["pl"]["cols"]) is None            # ACC: a year over fifteen months is no growth
    assert company_tables._growth([100.0, 110.0], ["Mar 2025", "Mar 2026"]) == [None, 10.0]


def test_four_quarters_that_are_not_their_year_are_said():
    from app import data_rules
    q = ["Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026"]
    star = _page(["Mar 2025", "Mar 2026", "TTM"], [16101.0, 17825.0, 20056.0], q, [4880.0, 4561.0, 4566.0, 4648.0, 5500.0])
    assert data_rules.quarters_apart_note(star).startswith("The four quarters to Mar 2026 add up to 5% more than the year's own revenue")
    assert data_rules.quarters_apart_note(_page(["Mar 2026"], [18600.0], q, [4880.0, 4561.0, 4566.0, 4648.0, 5500.0])) == ""
    assert data_rules.quarters_apart_note(_page(["Mar 2026"], [60.0], q[:4], [88.0, 44.0, 20.0, 30.0])).count("more than twice") == 1
    assert data_rules.quarters_apart_note(_page(["Mar 2026"], [18600.0])) == ""


def test_the_statements_say_how_their_earnings_per_share_are_counted():
    from app import company_tables
    p = _page(["Mar 2025", "Mar 2026"], [100.0, 120.0])
    p["pl"]["rows"]["EPS in Rs"] = [46.26, 49.5]
    see = {"full": True, "export": True}
    at = lambda region, **more: company_tables.statements_view({**p, "quarters": None, **more}, region, "X", see, ["consolidated"])["said"]      # noqa: E731
    assert at("IN", restated_note="The four quarters to Mar 2026 add up to 5% more.") == [company_tables.EPS_NOTE, "The four quarters to Mar 2026 add up to 5% more."]
    assert company_tables.EPS_NOTE not in at("US") and at("US", sales_note="Said.") == ["Said."]


def test_sales_net_of_excise_duty_are_said_on_the_industries_that_pay_it():
    from app import data_rules
    assert data_rules.excise_note({"industry_path": ["Petroleum Products", "Refineries & Marketing"]}) == data_rules.EXCISE_SAID
    assert data_rules.excise_note({"industry_path": ["IT - Software", "Computers - Software & Consulting"]}) == "" == data_rules.excise_note({})


def test_no_standing_of_a_check_reads_as_cut_short():
    """LHX's page "What most investors miss" was left out: "... tenth, not the side this check looks at" ends as a cut sentence does, and the gate can't tell them apart."""
    from types import SimpleNamespace as NS

    from app.company_engine.docs.sections import flags as FL
    from app.company_engine.flags import wording as W
    from app.theme_engine.narrative.text import placeholder
    import unittest.mock as mock
    for standing in W.STANDING_WORDS:
        for tail in (True, False):
            for fired in (True, False):
                with mock.patch.object(FL.RL, "stands_out", lambda f: False), mock.patch.object(FL.RL, "in_tail", lambda *a: tail), \
                        mock.patch.object(FL.RL, "fired", lambda f: fired), mock.patch.object(FL.RL, "absolute_fired", lambda f: False), \
                        mock.patch.object(FL.RL, "rule", lambda *a: {"bad": "high"}, create=True):
                    said = FL._standing_text(NS(id="accruals", standing=standing, facts=[], state="shown", measure=None))
                assert placeholder(said) is None, said
    assert placeholder("Above the family's top tenth, not the side this check looks at")            # a cut sentence is still caught


def test_figures_left_out_for_a_reason_are_an_answer_not_a_fault(monkeypatch):
    from fastapi import HTTPException

    from app import company_tables
    from app.intel import net, routes, sec
    assert sec.NoNumbers is net.NoNumbers
    want = [(net.NotFound("S", "no such"), (404, "not_found")), (net.NoNumbers("S", "why"), (404, "no_figures")),
            (net.SourceError("S", "busy", busy=True), (503, "source_error")), (net.SourceError("S", "down"), (502, "source_error"))]
    for e, said in want:
        assert net.answered(e) == said

        def fail(*a, e=e, **k):
            raise e
        monkeypatch.setattr(company_tables, "_source", lambda name, fail=fail: type("Src", (), {"company": staticmethod(fail)})())
        for call in (lambda: company_tables.us_pages("HOS"), lambda: company_tables.india_pages("HOS"), lambda: routes.source_call(fail)):
            try:
                call()
            except HTTPException as x:
                assert x.status_code == said[0] and said[1] in str(x.detail)
            else:
                raise AssertionError("no error")


def test_another_business_years_are_on_no_page_of_the_company(monkeypatch):
    from app.intel import routes, sec
    c = {"symbol": "HOS", "market_cap": 5e8, "margins": {"gross": 20.0, "net": 3.0}, "trend": {"revenue": [1]}, "earnings": [{"actual": 1}],
         "metrics": [{"title": "Valuation", "items": [{"label": "P/S", "value": 2}]}, {"title": "Returns", "items": [{"label": "Beta", "value": 1.2}, {"label": "EPS TTM", "value": 3}]}]}
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"no_numbers": f"Since its report of 9 Nov 2026 {sec.ANOTHERS_YEARS}"})
    out = routes.without_other_accounts("US", c)
    assert out["market_cap"] is None and out["trend"] is None and out["earnings"] == [] and set(out["margins"].values()) == {None}
    assert [[i["label"] for i in g["items"]] for g in out["metrics"]] == [["Beta"]]
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"no_numbers": sec.NO_RESULTS["home"]})      # a foreign filer's ratios are its own
    assert routes.without_other_accounts("US", c) is c


def test_no_deck_of_the_business_it_was_before_is_served(monkeypatch):
    from app.company_engine import serve
    from app.intel import routes, sec
    monkeypatch.setattr(routes, "public_facts", lambda r, s: {"no_numbers": f"Since its report of 9 Nov 2026 {sec.ANOTHERS_YEARS}"} if s == "HOS" else {"years": []})
    for last_good in (False, True):
        got = serve._pick("US", "HOS", "Hornbeck", object(), None, 0, None, last_good)
        assert (got.status, got.code) == (404, "no_figures") and "another company's" in got.message
    assert serve.others_years("US", "AAPL") == "" == serve.others_years("IN", "HOS")


def test_a_year_of_another_length_has_its_balance_sheet():
    from app import company_tables
    t = {"cols": ["Dec 2021", "Mar 2023", "Mar 2024"], "rows": {"Borrowings": [1.0, 2.0, 3.0]}}
    assert company_tables.aligned(t, ["Dec 2021", "Mar 2023 15m", "Mar 2024", "Mar 2025"])[0]["values"] == [1.0, 2.0, 3.0, None]
    # two reports that end in the same month keep their own columns
    both = {"cols": ["Mar 2024 3m", "Mar 2024"], "rows": {"Sales": [5.0, 20.0]}}
    assert company_tables.aligned(both, ["Mar 2024 3m", "Mar 2024"])[0]["values"] == [5.0, 20.0]
