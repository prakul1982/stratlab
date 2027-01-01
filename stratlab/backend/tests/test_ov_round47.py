"""Release 265 (round 47): year ends that moved, in the last three places that took a growth rate by the column's number or order."""
from datetime import date

from app import year_ends
from app.company_engine.contracts import NotComparable, Statements, YearCol
from app.company_engine.figures import sector
from app.company_engine.model import ratios as R
from app.intel import grounding, sec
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


def report(day, accn, form="10-K", **lines):
    """Facts of one report: {concept: [(start, end, $ m)]} as rows for year()-style facts."""
    return {c: [{"start": a, "end": e, "val": round(v * 1e6), "form": form, "filed": day, "accn": accn} for a, e, v in rows] for c, rows in lines.items()}


def filed(*reports, unit="USD"):
    got = {}
    for r in reports:
        for c, rows in r.items():
            got.setdefault(c, []).extend(rows)
    return {"us-gaap": {c: {"units": {unit: rows}} for c, rows in got.items()}}


Y = {y: (f"{y}-01-01", f"{y}-12-31") for y in range(2021, 2027)}


def test_a_net_line_proved_in_one_year_stands_in_the_next():
    """Borealis Foods: 30.1 of 2025 after its discounts is its result and its costs; 2024's 27.7 comes to its gross profit and cost alone, and stood as the 29.1 before them."""
    f = filed(report("2026-06-02", "b", Revenues=[(*Y[2024], 29.1), (*Y[2025], 31.476)], RevenuesNetOfInterestExpense=[(*Y[2024], 27.669), (*Y[2025], 30.08)],
                     GrossProfit=[(*Y[2024], 2.19), (*Y[2025], 3.512)], CostOfGoodsAndServicesSold=[(*Y[2024], 25.479), (*Y[2025], 26.568)],
                     OperatingIncomeLoss=[(*Y[2025], -11.036)], CostsAndExpenses=[(*Y[2025], 41.116)]))
    got = sec.revenue(f, "annual")
    assert {e[:4]: round(v / 1e6, 2) for e, v in got.items()} == {"2024": 27.67, "2025": 30.08}
    del f["us-gaap"]["CostsAndExpenses"]
    assert round(sec.revenue(f, "annual")["2024-12-31"] / 1e6, 1) == 29.1          # a gross profit alone may be of a part of the sales


def test_sales_of_accounts_since_replaced_dont_stand_beside_the_new_loss():
    """CONCORD: its amended report takes the hospitals out of 2024 and 2025, and gives no sales for 2025."""
    first = report("2026-04-29", "a", "20-F", Revenues=[(*Y[2023], 537.4), (*Y[2024], 384.0), (*Y[2025], 460.5)], NetIncomeLoss=[(*Y[2023], -297.7), (*Y[2024], -308.2), (*Y[2025], -92.8)])
    amended = report("2026-12-23", "b", "20-F/A", Revenues=[(*Y[2023], 537.4), (*Y[2024], 6.3)], NetIncomeLoss=[(*Y[2023], -297.7), (*Y[2024], 3640.5), (*Y[2025], -1532.6)])
    rev = {Y[y][1]: 1e6 for y in (2023, 2024, 2025)}
    assert sec.sales_superseded(filed(first, amended), "USD", rev) == {"2025-12-31"}
    assert sec.sales_superseded(filed(first), "USD", rev) == set()
    same = report("2026-12-23", "b", "20-F/A", Revenues=[(*Y[2024], 384.0)], NetIncomeLoss=[(*Y[2025], -93.1)])
    assert sec.sales_superseded(filed(first, same), "USD", rev) == set()          # the loss as it was: the sales are of the same accounts
    assert "another basis" in sec.superseded_note(["Dec 2025"]) and sec.superseded_note([]) == ""


def test_interest_earned_is_no_cost_when_its_line_has_a_minus():
    """Finance of America's 2024: -16.7 as interest cost outside its operations and 16.7 as net interest income are one figure."""
    of = lambda net: filed(report("2026-03-13", "b", InterestExpenseNonoperating=[(*Y[2024], -16.7), (*Y[2025], 57.6)], InterestIncomeExpenseNonoperatingNet=[(*Y[2024], net), (*Y[2025], -57.6)],          # noqa: E731
                                  InterestExpenseDebt=[(*Y[2024], 41.4), (*Y[2025], 57.5)], InterestExpenseOperating=[(*Y[2024], 1637.0), (*Y[2025], 1659.0)]))
    assert {e[:4]: round(v / 1e6, 1) for e, v in sec.interest_cost(of(16.7), "annual").items()} == {"2024": 41.4, "2025": 57.6}
    assert round(sec.interest_cost(of(-16.7), "annual")["2024-12-31"] / 1e6, 1) == 16.7          # a cost by its other line: only the minus is one too many


def test_a_shells_years_go_when_the_company_it_took_in_reports():
    """Citius Oncology went public by a shell: its year to Sep 2023 (-12.7) is its own, those to Dec 2022 and 2023 (0.4, 2.4) are the shell's."""
    shell = report("2024-04-16", "a", NetIncomeLoss=[(*Y[2022], 0.4), (*Y[2023], 2.4)])
    own = report("2024-12-27", "b", NetIncomeLoss=[("2022-10-01", "2023-09-30", -12.7), ("2023-10-01", "2024-09-30", -21.2)])
    def left(*reports, rev=None):
        f = filed(*reports)
        ni, op = sec.flows(f, ("NetIncomeLoss",), "annual", "USD"), {"2022-12-31": 1.0, "2023-09-30": 1.0}
        sec._another_companys_years(f, "USD", [rev or {}, ni, op])
        assert set(op) <= set(ni)
        return sorted(ni)
    assert left(shell, own) == ["2023-09-30", "2024-09-30"]
    near = report("2024-12-27", "b", NetIncomeLoss=[("2022-10-01", "2023-09-30", 1.9), ("2023-10-01", "2024-09-30", -21.2)])
    assert len(left(shell, near)) == 4          # a year end moved: its own year, and near in size
    assert len(left(shell, own, rev={"2023-12-31": 5e6})) == 4          # (two with sales: one_calendar's)


def test_a_shareholders_loss_is_asked_of_their_other_lines():
    end = "2025-12-31"
    f = filed(report("2026-03-01", "b", ComprehensiveIncomeNetOfTax=[(*Y[2025], -3.5)]))
    said = sec.lost_by(f, "USD", lambda cs: sec.flows(f, cs, "annual", "USD"), (340, 380))
    assert said(end, -3.9e6) and not said(end, -30e6) and not said("2024-12-31", -3.9e6)
    f = {"us-gaap": {"RetainedEarningsAccumulatedDeficit": {"units": {"USD": [{"end": e, "val": v, "form": "10-K", "filed": "2026-03-01"} for e, v in (("2024-12-31", -20e6), (end, -24e6))]}}}}
    said = sec.lost_by(f, "USD", lambda cs: {}, (340, 380))
    assert said(end, -3.95e6) and not said(end, -2e6)
    assert sec.either_note(["Dec 2025"]).startswith("Net profit isn't shown for Dec 2025") and sec.either_note([]) == ""
