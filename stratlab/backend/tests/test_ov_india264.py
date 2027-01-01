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
