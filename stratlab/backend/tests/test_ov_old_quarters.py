"""ov252: quarters years older than the newest filed year are not "the latest quarter" of a company, anywhere it is shown (app/old_quarters.py)."""
import pytest

from app import old_quarters as OQ
from app.company_engine.figures import quarters as Q
from app.intel import theme_data

YEARS = [{"year": f"Dec {y}", "sales": 100.0 + y - 2020, "profit": 10.0} for y in range(2021, 2026)]


def _facts(quarter, of, years=YEARS):
    return {"name": "A miner", "years": years, "quarters": [{"quarter": quarter, "sales": 438.0, "profit": 40.0, "sales_yoy": 30.1}],
            "q": {"of": of, "sales": 30.1, "profit": 5.0}, "latest_yoy": {"basis": "quarter", "of": of, "sales": 30.1, "profit": 5.0}, "market_cap": 900.0}


OLD, NEW, THIRD = _facts("Jun 2014", "Jun 2014 vs Jun 2013"), _facts("Sep 2026", "Sep 2026 vs Sep 2025"), _facts("Sep 2025", "Sep 2025 vs Sep 2024")


def test_a_pages_old_quarters_are_not_its_latest():
    got = OQ.facts(OLD)
    assert got["quarters"] == [] and got["q"] is None and got["latest_yoy"] is None and got["years"] == YEARS and OLD["quarters"]
    for f in (NEW, THIRD):                       # newer than the year, or the third quarter of the year just filed: its fourth is in the yearly report
        assert OQ.facts(f) is f
    assert OQ.facts(None) is None and OQ.facts({}) == {}


@pytest.mark.parametrize("cols, years, old", [(["Jun 2013", "Jun 2014"], ["Dec 2024", "Dec 2025", "TTM"], True), (["Jun 2025", "Sep 2025"], ["Dec 2025"], False),
                                              (["Jun 2026"], ["Mar 2026", "TTM"], False), ([], ["Dec 2025"], False), (["Jun 2025"], [], False),
                                              (["Jun 2025"], ["Dec 2025"], True)])
def test_the_tables_of_a_company_too(cols, years, old):
    p = {"pl": {"cols": years, "rows": {}}, "quarters": {"cols": cols, "rows": {"Sales": [1.0] * len(cols)}}, "eps_quarters": [1.0] * len(cols)}
    got = OQ.tables(p)
    assert (got["quarters"] == {"cols": [], "rows": {"Sales": []}} and got["eps_quarters"] == []) if old else got is p


def test_a_deck_and_a_theme_say_nothing_of_them():
    for f, n in ((OLD, 0), (NEW, 1), (THIRD, 1)):
        got, gaps = Q.quarterly({"region": "US", "symbol": "AEM", "page_facts": f}, False, 12)
        assert len(got.quarters) == n
        assert n or "Jun 2014" in gaps[0].what
        row = theme_data.company_row("US", "AEM", f)
        assert bool(row["quarter"]) == bool(n)
