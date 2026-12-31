"""ov r32: a small Indian company files its results twice a year (about 230 of 2,730). Every page that names a period says a half-year of it, adds up two of them for twelve
months, and sets none beside a quarter; a page of a company that files every quarter reads as it did."""
import copy
import re

import pytest

from app import checklist, company_subpages, company_tables, deepdive, follow_mail, half_years, old_quarters, report_card, screens, stock_pages as sp
from app.intel import ai, company, screener

HALVES = ["Mar 2024", "Sep 2024", "Mar 2025", "Sep 2025", "Mar 2026", "Sep 2026"]
YEARS = ["Mar 2024", "Mar 2025", "Mar 2026", "TTM"]


def table(cols=HALVES, sales=(9, 10, 13, 12, 18, 22), profit=(1, 1, 2, 1, -4, -2), **rows):
    return {"cols": list(cols), "rows": {"Sales": list(sales), "Net Profit": list(profit), "OPM %": [10] * len(cols), **rows}}


def page(**over):
    return {"name": "Naturewings Holidays Ltd", "basis": "standalone", "quarters": table(), "bank": False,
            "pl": {"cols": YEARS, "rows": {"Sales": [19, 23, 30, 40], "Net Profit": [2, 3, -3, -6], "OPM %": [10, 10, 10, 10], "EPS in Rs": [1, 2, 3, 4]}}, **over}


def quarterly():
    cols = ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
    return page(quarters=table(cols, (10, 11, 12, 13, 14), (1, 1, 1, 1, 1)))


def facts(nums, p, **over):
    snap = screener.summary(p)
    return {"region": "IN", "name": p["name"], "unit": "₹ crore", "basis": p["basis"], "price_at": "2026-12-30", "bank": False,
            "years": [{"year": y["year"], "sales": y["sales"], "profit": y["profit"]} for y in nums["years"]],
            "quarters": [{k: q.get(k) for k in sp.QUARTER_KEYS} for q in nums["quarters"]], "q": sp.quarter_yoy(snap), "latest_yoy": snap["latest_yoy"], **over}


def test_a_companys_tables_say_they_are_halves_and_a_quarterly_ones_are_left_alone():
    p, q = page(), quarterly()
    got = old_quarters.tables(p)
    assert got["quarters"]["months"] == 6 and got["quarters"]["cols"] == HALVES and half_years.per(got) == half_years.per(got["quarters"]) == 6
    assert old_quarters.tables(q) is q and half_years.per(q) == 3
    us = {**page(), "region": "US"}
    assert old_quarters.tables(us) is us
    assert old_quarters.tables(got) == got                                     # read twice, the same


def test_a_half_is_left_out_beside_quarters_and_so_is_every_change_on_it():
    """A company that moved to the main list: Sep 2025's column was six months, Sep 2026's three."""
    cols = ["Mar 2025", "Sep 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
    p = page(quarters=table(cols, (13, 12, 18, 11, 12), (1, 1, 1, 1, 1)))
    p["pl"]["rows"]["Sales"] = [19, 25, 30, 45]
    got = old_quarters.tables(p)
    assert got["quarters"]["cols"] == ["Jun 2026", "Sep 2026"] and "months" not in got["quarters"]
    ly = screener.summary(got)["latest_yoy"]
    assert ly["basis"] == "year"                                                # no quarter a year before to set Sep 2026 against
    f = {"region": "IN", "years": [{"year": "Mar 2025", "sales": 25}, {"year": "Mar 2026", "sales": 30}],
         "quarters": [{"quarter": c, "sales": s, "sales_yoy": 0.0 if c == "Sep 2026" else None} for c, s in zip(cols, (13, 12, 18, 11, 12))],
         "q": {"of": "Sep 2026 vs Sep 2025", "sales": 0.0, "profit": 0.0}, "latest_yoy": {"basis": "quarter", "of": "Sep 2026 vs Sep 2025", "sales": 0.0}}
    was = copy.deepcopy(f)
    got = old_quarters.facts(f)
    assert [x["quarter"] for x in got["quarters"]] == ["Jun 2026", "Sep 2026"] and got["q"] is None and got["latest_yoy"] is None
    assert all(x["sales_yoy"] is None for x in got["quarters"]) and f == was      # and the stored page is not touched


def test_the_app_s_company_page_names_the_half_year_and_adds_up_two():
    p = old_quarters.tables(page())
    s = screener.summary(p)
    assert s["latest_yoy"]["basis"] == "half" and round(s["latest_yoy"]["sales"], 1) == 83.3
    it = company._latest_yoy(s, "sales")
    assert it["period"] == it["note"] == "Half-year to Sep 2026 vs Sep 2025"
    assert screener.gain_driven_profit(p, 2) == "the last two reported half-years together are a loss"
    assert screener.gain_driven_profit(quarterly(), 2) is None
    lift = old_quarters.tables(page(quarters=table(**{"Other Income": [1, 1, 1, 1, 30, 1], "Profit before tax": [2, 2, 2, 2, 31, 2]})))
    hit = company.base_effects(lift)
    assert "in the other half-years shown" in hit[0]["text"] and "is against a half-year moved by them" in hit[0]["text"]
    assert company.pe_one_off_note(hit, lift)
    old = old_quarters.tables(page(quarters=table(**{"Other Income": [1, 1, 30, 1, 1, 1], "Profit before tax": [2, 2, 31, 2, 2, 2]})))
    assert company.pe_one_off_note(company.base_effects(old), old) is None        # Mar 2025 is not in the last twelve months, though it is one of the last four columns
    c = {"region": "IN", "quarters": {"months": 6, "cols": HALVES, "sales": [1] * 6, "profit": [1] * 6}}
    assert ai.results_status(c, __import__("datetime").date(2026, 12, 31))["latest_quarter"] == "the half-year to Sep 2026"


def test_the_public_page_and_its_results_page_never_say_quarter(monkeypatch):
    p = old_quarters.tables(page())
    nums = deepdive.numbers(p)
    f = old_quarters.facts(facts(nums, p))
    assert nums["quarter_months"] == f["quarter_months"] == 6 and f["q"]["basis"] == "half"
    monkeypatch.setattr(company_subpages, "results_dates", lambda s: {"next": None, "past": []})
    monkeypatch.setattr(company_subpages, "_frame", lambda *a: " ".join(str(x) for x in a if not isinstance(x, dict)))
    said = [sp._quarters(f), sp.quarter_bars_html(f), sp.quarter_said(f), company_subpages.results_page("NATUREWING", {}, f, [])]
    assert said[2].startswith("In the half-year to Sep 2026, revenue rose 83.3%") and said[2].endswith("against the half-year to Sep 2025.")
    for t in said:
        words = re.sub(r"<[^>]*>", " ", t)
        assert not re.search(r"quarter", words, re.I), words[:400]
    q = quarterly()
    g = facts(deepdive.numbers(q), q)
    assert old_quarters.facts(g) is g
    assert "<h2>Last quarters</h2>" in sp._quarters(g) and sp.quarter_said(g).startswith("In the quarter to Sep 2026")


def test_statements_checks_promises_mails_and_screens():
    p = old_quarters.tables(page())
    nums = deepdive.numbers(p)
    sheets = company_tables.statement_sheets({"unit": "₹ crore", "basis": "standalone", "cols": [], "sections": [], "quarters": {"months": 6, "cols": ["Sep 2026"], "rows": []}})
    assert sheets[0][0] == "Half-years" and sheets[0][1][0][0] == "Half-years (₹ crore, standalone)"
    plain = company_tables.statement_sheets({"unit": "₹ crore", "basis": "standalone", "cols": [], "sections": [], "quarters": {"cols": ["Sep 2026"], "rows": []}})
    assert plain[0][0] == "Quarters"
    per = {"kind": "Q", "fy": 2027, "q": 2}
    assert report_card._actual("revenue", per, {**nums, "fye": 3}) is None        # a promise for a quarter is not settled by six months
    f = old_quarters.facts(facts(nums, p))
    assert follow_mail.year_before_lines(f, "2026-11-14")[0].startswith("Revenue: ₹22") and "in the half-year to Sep 2026, against" in follow_mail.year_before_lines(f, "2026-11-14")[0]
    assert screens.row("IN", "NATUREWING", f).get("q_sales") is None and screens.row("IN", "NATUREWING", {**f, "quarter_months": 3})["q_sales"] is not None      # nor ranked beside quarters
    m = deepdive.against_filed([{"name": "Revenue", "period": "Q2 FY27", "value": "₹12 cr", "change": "+19% YoY"}], nums)
    assert "filed_note" not in m[0]


@pytest.mark.parametrize("months,word,year", [(3, "quarter", "last four reported quarters"), (6, "half-year", "last two reported half-years")])
def test_the_words(months, word, year):
    assert half_years.word(months) == word and half_years.last_year(months) == year
