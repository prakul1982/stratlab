"""ov round 31: borrowings filed a thousand times too large by the later reports (Solitron Devices), and what was worked out on them."""
from app import figure_scale as FS
from app.intel import sec

YEARS = ["Feb 2022", "Feb 2023", "Feb 2024", "Feb 2025", "Feb 2026"]


def _facts(rows, name="LongTermDebt"):
    return {"us-gaap": {name: {"units": {"USD": [
        {"end": end, "val": val, "accn": accn, "filed": filed, "form": form, **({"start": start} if start else {})} for start, end, val, accn, filed, form in rows]}}}}


def _kept(rows):
    return [(f["end"], f["val"]) for f in sec.drop_scale_slips(_facts(rows))["us-gaap"]["LongTermDebt"]["units"]["USD"]]


SOLITRON = [(None, "2025-02-28", 3_917_000, "a", "2025-05-23", "10-K"), (None, "2025-02-28", 3_917_000, "b", "2025-07-11", "10-Q"),
            (None, "2025-05-31", 3_880_000, "b", "2025-07-11", "10-Q"), (None, "2025-02-28", 3_917_000, "c", "2025-10-10", "10-Q"),
            (None, "2025-08-31", 3_841_000, "c", "2025-10-10", "10-Q"), (None, "2026-02-28", 3_765_000, "d", "2026-05-28", "10-K"),
            (None, "2026-02-28", 3_765_000_000, "e", "2026-07-13", "10-Q"), (None, "2026-05-31", 3_723_000_000, "e", "2026-07-13", "10-Q"),
            (None, "2026-02-28", 3_765_000_000, "f", "2026-10-13", "10-Q"), (None, "2026-08-31", 3_684_000_000, "f", "2026-10-13", "10-Q")]


def test_later_reports_that_repeat_a_slip_are_no_majority_and_their_own_quarters_go_too():
    assert _kept(SOLITRON) == [(end, val) for _, end, val, *_ in SOLITRON[:6]]


def test_a_concept_filed_at_the_wrong_scale_from_one_year_on_loses_those_years():
    """Syndax: depreciation of $43,000 for 2021, filed as $43,000,000 by each yearly report since."""
    rows, small = [], {2016: 89_000, 2017: 76_000, 2018: 78_000, 2019: 92_000, 2020: 90_000, 2021: 43_000}
    for y in range(2016, 2022):
        rows += [(f"{k}-01-01", f"{k}-12-31", small[k], str(y), f"{y + 1}-03-01", "10-K") for k in (y - 1, y) if k in small]
    big = {2021: 43_000_000, 2022: 33_000_000, 2023: 12_000_000, 2024: 8_000_000, 2025: 6_000_000}
    for y in range(2022, 2026):
        rows += [(f"{k}-01-01", f"{k}-12-31", big[k], str(y), f"{y + 1}-03-01", "10-K") for k in (y - 1, y)]
    assert set(_kept(rows)) == {(f"{k}-12-31", v) for k, v in small.items()}


def test_one_early_slip_is_still_settled_by_the_count_of_filings():
    rows = [(None, "2024-12-31", 5_000_000_000, "a", "2025-02-01", "10-K")] + [(None, "2024-12-31", 5_000_000, k, f"2025-0{i}-01", "10-Q") for i, k in ((5, "b"), (8, "c"))]
    assert _kept(rows) == [("2024-12-31", 5_000_000)] * 2


def test_a_period_first_filed_at_the_wrong_scale_is_settled_by_the_scale_of_the_others():
    """PEDEVCO: sales of $8,736 for March 2025 in that quarter's report, $8,736,000 a year later."""
    rows = [(f"{y}-01-01", f"{y}-03-31", v, f"{at}", f"{at}-05-15", "10-Q") for y, v in ((2022, 7_090_000), (2023, 8_164_000), (2024, 8_116_000)) for at in (y, y + 1) if at < 2025]
    rows += [("2023-01-01", "2023-12-31", 30_784_000, "k23", "2024-03-18", "10-K"), ("2024-01-01", "2024-12-31", 39_553_000, "k24", "2025-03-31", "10-K")]
    slip = [("2025-01-01", "2025-03-31", 8_736, "2025", "2025-05-15", "10-Q")]
    after = [("2025-01-01", "2025-03-31", 8_736_000, "2026", "2026-05-14", "10-Q"), ("2026-01-01", "2026-03-31", 40_222_000, "2026", "2026-05-14", "10-Q")]
    assert _kept(rows + slip + after) == [(end, val) for _, end, val, *_ in rows + after]


def test_borrowings_that_really_grew_are_kept():
    rows = [(None, f"{y}-12-31", v, str(y), f"{y + 1}-02-01", "10-K") for y, v in ((2021, 2_000_000), (2022, 3_000_000), (2023, 4_000_000), (2024, 2_900_000_000))]
    assert len(_kept(rows)) == 4


def _page(debt=3765.0, **more):
    ys = [dict(year=y, sales=s, op=o, profit=p, worth=w, debt=d) for y, s, o, p, w, d in zip(
        YEARS, (12.3, 6.4, 12.8, 14.1, 17.0), (2.6, -0.3, 1.5, 1.8, 2.4), (-3.5, 0.8, 5.8, 0.8, 0.8), (6.9, 11.3, 17.1, 17.9, 19.8), (2.8, 2.7, 2.7, 3.9, debt))]
    return {"years": ys, "roce": 0.0, "roe": 4.3, "opm": 14.2, "debt": debt, "debt_equity": 190.2, "market_cap": 60.0, "growth": {}, **more}


def test_a_page_leaves_out_such_borrowings_with_the_roce_and_is_built_again():
    got = FS.facts_checked(_page())
    assert got["years"][-1]["debt"] is None and [y["debt"] for y in got["years"][:-1]] == [2.8, 2.7, 2.7, 3.9]
    assert got["roce"] is None and got["debt"] is None and got["debt_equity"] is None and got["roe"] == 4.3 and got["opm"] == 14.2
    assert FS.page_due({**_page(), "scale_rule": 1}) and not FS.page_due({**_page(), "scale_rule": FS.RULE}) and not FS.page_due(_page(3.8))


def test_the_newest_balance_sheets_borrowings_are_judged_against_the_years():
    f = {**_page(3.8), "debt": 3684.0}
    got = FS.facts_checked(f)
    assert got["debt"] is None and got["roce"] is None and got["years"] == f["years"] and FS.page_due(f)


def test_a_large_real_loan_stays():
    f = _page(3765.0, market_cap=9000.0)                     # a company worth as much as it owes
    assert FS.facts_checked(f) is f
    g = _page(900.0)                                         # a first project's loan: 330 times nearly nothing, no thousand
    assert FS.facts_checked(g) is g


def test_an_equity_raised_in_one_year_is_not_judged():
    """mF International sold shares to buy coins: 340 times its equity of the year before."""
    f = _page(3.8)
    f["years"][-1]["worth"] = 6100.0
    assert FS.facts_checked(f) is f


def test_a_companys_tables_lose_the_borrowings_and_the_ratio_worked_out_on_them():
    p = {"region": "US", "pl": {"cols": YEARS, "rows": {"Sales": [12.3, 6.4, 12.8, 14.1, 17.0]}},
         "balance": {"cols": YEARS, "rows": {"Equity": [6.9, 11.3, 17.1, 17.9, 19.8], "Borrowings": [2.8, 2.7, 2.7, 3.9, 3765.0]}},
         "ratios_table": {"cols": YEARS, "rows": {"ROCE %": [30.0, 0.0, 9.0, 8.0, 0.0], "Debtor Days": [40.0, 41.0, 42.0, 43.0, 44.0]}}, "ratios": {"Market Cap": 60.0}}
    got = FS.tables_checked(p)
    assert got["balance"]["rows"]["Borrowings"] == [2.8, 2.7, 2.7, 3.9, None] and got["balance"]["rows"]["Equity"] == p["balance"]["rows"]["Equity"]
    assert got["ratios_table"]["rows"] == {"ROCE %": [30.0, 0.0, 9.0, 8.0, None], "Debtor Days": [40.0, 41.0, 42.0, 43.0, 44.0]}
