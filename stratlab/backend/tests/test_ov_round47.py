"""Release 265 (round 47): year ends that moved, in the last three places that took a growth rate by the column's number or order."""
from datetime import date

from app import year_ends
from app.company_engine.contracts import NotComparable, Statements, YearCol
from app.company_engine.figures import sector
from app.company_engine.model import ratios as R
from app.intel import grounding
from app.theme_engine.contracts import FigureValue, Period


def line(*xs):
    """[(label, last day, months, value)] as a statement line."""
    return [FigureValue(key="sales", value=v, period=Period(label=n, end=e, months=m)) for n, e, m, v in xs]


MOVED = line(("Sep 2020", "2020-09-30", 12, 100.0), ("Sep 2021", "2021-09-30", 12, 120.0), ("Dec 2022", "2022-12-31", 12, 150.0), ("Dec 2023", "2023-12-31", 12, 165.0))
SHORT = line(("Jun 2024", "2024-06-30", 12, 100.0), ("Mar 2025", "2025-03-31", 9, 80.0), ("Mar 2026", "2026-03-31", 12, 110.0))


def test_a_last_day_is_a_month_as_its_column_is():
    assert year_ends.month("2021-09-30") == year_ends.month("Sep 2021") and year_ends.month("2021") is None and year_ends.month("2021-13-01") is None
    assert year_ends.apart("2021-09-30", "2022-12-31") is False and year_ends.apart("2023-12-30", "2024-12-28") and year_ends.apart("2022-12-31", "2024-01-03")


def test_a_years_change_is_over_a_year_or_it_is_none():
    got = lambda xs, *a: [None if g is None else round(g, 1) for g, _ in R.yearly(xs, *a)]          # noqa: E731
    assert got(MOVED) == [20.0, None, 10.0] and got(SHORT) == [None, None]
    assert got(MOVED, {"Sep 2021"}) == [None, None, 10.0]          # a demerger's year


def test_a_measures_history_and_a_peers_hold_no_growth_over_a_moved_year_end():
    from types import SimpleNamespace as N
    key = next(k for k, v in sector.PAGE_SERIES.items() if v[0] == "growth")
    kpi = N(id="growth", unit="%", figure=(N(bucket="figures", key=key),))
    years = [YearCol(label=x.period.label, end=x.period.end, months=12) for x in MOVED]
    left = [NotComparable(year="Dec 2023", why="a demerger")]
    of = lambda nc: {p.period.label: round(p.value, 1) for p in sector.page_points(kpi, Statements(years=years, lines={sector.PAGE_SERIES[key][1]: MOVED}, not_comparable=nc), None, None, 12)}          # noqa: E731
    assert of([]) == {"Sep 2021": 20.0, "Dec 2023": 10.0} and of(left) == {"Sep 2021": 20.0}
    kpi.figure = (N(bucket="figures", key="sales_1y"),)
    peer = {"figures": N(history={sector.PEER_SERIES["sales_1y"]: MOVED})}
    assert sector.peer_history(kpi, peer) == {"2021-09": 20.0, "2023-12": 10.0}


def test_a_reads_growth_is_held_to_years_a_year_apart():
    rows = lambda *ys: [{"y": y, "v": v} for y, v in ys]          # noqa: E731
    f = grounding.PageFacts({"annual_trend": {"unit": "$ m", "revenue": rows(("Sep 2020", 100), ("Sep 2021", 120), ("Dec 2022", 150), ("Dec 2023", 165))}}, "US", date(2026, 1, 1))
    assert round(f.yoy("revenue", 2021)) == 20 and f.yoy("revenue", 2022) is None and round(f.yoy("revenue", 2023)) == 10
    assert f.cagr("revenue", 2020, 2023) is None and f.cagr("revenue", 2022, 2023) is not None
    plain = grounding.PageFacts({"annual_trend": {"unit": "$ m", "revenue": rows(("FY24", 100), ("FY25", 120))}}, "US", date(2026, 1, 1))
    assert round(plain.yoy("revenue", 2025)) == 20          # a column that names no month: nothing says otherwise


def test_a_documents_growth_is_worked_out_again_from_the_same_month_only():
    from app import adds_up
    cells = [{"text": str(v), "ref": f"st:sales@{y}", "value": float(v), "state": "ok"} for y, v in (("Sep 2020", 100), ("Sep 2021", 120), ("Dec 2022", 150), ("Dec 2023", 165))]
    doc = lambda xs: adds_up._worked(adds_up.Doc("company", {"header": {"symbol": "X"}}, {c["ref"]: c for c in xs}))          # noqa: E731
    assert doc(cells)["co:X:sales_cagr_3y"][0] is None          # Sep 2020 is three columns back and 39 months
    cells[0]["ref"] = "st:sales@Dec 2020"
    assert round(doc(cells)["co:X:sales_cagr_3y"][0], 1) == 18.2
