"""rel217 (the owner, 24 Dec: "all sheets in it are empty"; ABB India's Excel model): which accounts a company is read by when its group's skip years, and
growth rates over calendar years."""
from app import deepdive
from app.company_engine.figures import keep
from app.intel import screener


def page(years, sales, profit):
    return {"pl": {"cols": [f"Dec {y}" for y in years] + ["TTM"], "rows": {"Sales": [*sales, 1.0], "Net Profit": [*profit, 1.0], "OPM %": [10] * (len(years) + 1)}}}


GROUP = page([2011, 2012, 2024, 2025], [7449, 7608, 12188, 13203], [185, 141, 1872, 1668])
ALONE = page(range(2016, 2026), [8000 + 500 * i for i in range(9)] + [13150], [400] * 9 + [1660])


def test_a_group_whose_years_skip_gives_way_to_the_company_that_is_nearly_all_of_it():
    got = screener._pick({"consolidated": GROUP, "standalone": ALONE})
    assert got["basis"] == "standalone" and "skip years" in got["basis_note"] and "100%" in got["basis_note"]


def test_a_group_with_a_whole_run_or_real_subsidiaries_keeps_its_own_accounts():
    small = page(range(2016, 2026), [4000] * 10, [100] * 10)                       # the company alone is a third of the group
    assert screener._pick({"consolidated": GROUP, "standalone": small})["basis"] == "consolidated"
    whole = page([2023, 2024, 2025], [11000, 12188, 13203], [1500, 1872, 1668])     # short, nothing skipped (Insolation Energy's rule stands)
    assert screener._pick({"consolidated": whole, "standalone": ALONE})["basis"] == "consolidated"


def test_a_change_of_basis_restates_nothing():
    a = {"basis": "consolidated", "tables": GROUP}
    assert keep.restated(a, {"basis": "standalone", "tables": ALONE}, "2026-12-24") == []


def test_growth_is_over_calendar_years():
    n = deepdive.numbers({**GROUP, "name": "x", "unit": "₹ crore"})
    assert n["growth"]["sales_cagr_3y"] is None and n["growth"]["sales_cagr_5y"] is None
    n = deepdive.numbers({**ALONE, "name": "x", "unit": "₹ crore"})
    assert round(n["growth"]["sales_cagr_3y"], 1) == round(((13150 / 11000) ** (1 / 3) - 1) * 100, 1)
