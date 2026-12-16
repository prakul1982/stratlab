"""cdeck1a (company plan 3.3 "Ratios", gate K4): model/ratios.py, the one writer of a ratio or a growth rate, on hand-worked numbers."""
from datetime import date

import pytest

from app.company_engine.contracts import CompanyQuarter, NotComparable, Statements, YearCol
from app.company_engine.model import ratios as R
from app.theme_engine.contracts import FigureValue, Period, SourceRef


def years(labels, months=None):
    out = []
    for i, lab in enumerate(labels):
        end = {"Mar": "03-31", "Jun": "06-30", "Sep": "09-30", "Dec": "12-31"}[lab[:3]]
        out.append(YearCol(label=lab, end=f"{lab[4:]}-{end}", months=(months or {}).get(lab, 12)))
    return out


def st(labels, lines, months=None, nc=()):
    ys = years(labels, months)
    src = SourceRef(kind="test", ref="t", hash="sha256:t")

    def fv(k, v, y):
        if v is None:
            return FigureValue(key=k, state="unavailable", period=Period(label=y.label, end=y.end, months=y.months), source=src)
        return FigureValue(key=k, value=float(v), period=Period(label=y.label, end=y.end, months=y.months), source=src)
    return Statements(years=ys, lines={k: [fv(k, v, y) for v, y in zip(vals, ys)] for k, vals in lines.items()}, source=src,
                      not_comparable=[NotComparable(year=y, why="test") for y in nc])


FOUR = ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]


# ---------- the arithmetic ----------
def test_compound_growth_ratio_and_change_by_hand():
    assert R.cagr(200, 100, 3) == 25.9921          # 2 ** (1/3) = 1.259921...
    assert R.cagr(121, 100, 2) == 10.0
    assert R.cagr(100, 0, 3) is None and R.cagr(-5, 100, 3) is None and R.cagr(100, -5, 3) is None
    assert R.ratio(25, 200) == 12.5 and R.ratio(3, 4, 1.0) == 0.75 and R.ratio(1, 0) is None and R.ratio(None, 4) is None
    assert R.yoy(110, 100) == 10.0 and R.yoy(90, 100) == -10.0 and R.yoy(5, -3) is None and R.yoy(5, 0) is None
    assert R.r(1 / 3) == 0.3333 and R.r(-0.00001) == 0.0 and str(R.r(-0.00001)) == "0.0"


# ---------- growth over the statements ----------
def test_sales_growth_over_three_years_and_too_few_years():
    rs = R.compute(st(FOUR, {"sales": [100, 120, 150, 200], "profit": [10, 12, 15, 20]}))
    g = rs.values["sales_cagr_3y"]
    assert g.state == "ok" and g.value == 25.9921 and g.period.label == "Mar 2023 to Mar 2026" and g.period.months == 36
    assert rs.values["profit_cagr_3y"].value == 25.9921
    five = rs.values["sales_cagr_5y"]
    assert five.state == "unavailable" and five.value is None and "4 years stored" in five.flags[-1]


def test_a_loss_at_either_end_and_a_tiny_base_are_not_meaningful():
    rs = R.compute(st(FOUR, {"sales": [100, 120, 150, 200], "profit": [-5, 2, 4, 8]}))
    assert rs.values["profit_cagr_3y"].state == "not_meaningful" and rs.values["profit_cagr_3y"].value is None
    # deepdive.tiny_base: 60 from 1 is 60 times, at 291% a year, and 1 is 1% of that year's sales of 100: n.m.
    rs = R.compute(st(FOUR, {"sales": [100, 120, 150, 200], "profit": [1, 5, 30, 60]}))
    assert rs.values["profit_cagr_3y"].state == "not_meaningful" and "tiny base" in rs.values["profit_cagr_3y"].flags[-1]


def test_a_part_year_is_kept_out_of_growth():
    s = st(FOUR, {"sales": [100, 120, 150, 200]}, months={"Mar 2026": 15}, nc=("Mar 2026",))
    g = R.compute(s).values["sales_cagr_3y"]
    assert g.state == "not_comparable" and g.value is None


def test_a_demerger_inside_the_window_breaks_the_growth_rate():
    g = R.compute(st(FOUR, {"sales": [100, 120, 150, 200]}), breaks=["2024-10-01"]).values["sales_cagr_3y"]
    assert g.state == "not_comparable" and "2024-10-01" in g.flags[-1]


# ---------- each year's ratios ----------
def test_each_years_ratios_by_hand():
    s = st(["Mar 2025", "Mar 2026"], {"sales": [200, 250], "ebitda": [40, 50], "profit": [20, 30], "net_worth": [100, 140],
                                      "borrowings": [50, 70], "interest": [10, 10], "pbt": [90, 40], "cfo": [16, 45], "capex": [12, 20],
                                      "dep": [6, 10], "cwip": [5, 30], "fixed_assets": [100, 120], "other_income": [9, 4],
                                      "tax_pct": [25, 26], "dividend_payout": [30, None]})
    rs = R.compute(s)
    v = {k: [x.value for x in fvs] for k, fvs in rs.series.items()}
    assert v["ebitda_margin"] == [20.0, 20.0] and v["net_margin"] == [10.0, 12.0]
    assert v["roe"] == [20.0, 25.0]                      # 20 / 100 (its own first year), 30 / ((100 + 140) / 2) = 25
    assert v["cfo_to_profit"] == [80.0, 150.0] and v["capex_to_dep"] == [2.0, 2.0]
    assert v["fcf_margin"] == [2.0, 10.0]                # (16 - 12) / 200, (45 - 20) / 250
    assert v["debt_equity"] == [0.5, 0.5] and v["debt_ebitda"] == [1.25, 1.4] and v["interest_cover"] == [10.0, 5.0]
    assert v["cwip_share"] == [5.0, 25.0] and v["other_income_share_of_pbt"] == [10.0, 10.0]
    assert v["effective_tax"] == [25.0, 26.0] and v["dividend_payout"] == [30.0, None]
    assert rs.series["dividend_payout"][1].state == "unavailable"
    assert all(fv.flags[0] == R.HOW[rid] for rid, fvs in rs.series.items() if rid in R.HOW for fv in fvs)


def test_nil_or_negative_denominators_are_not_meaningful_never_zero():
    s = st(["Mar 2026"], {"sales": [0], "ebitda": [5], "profit": [10], "net_worth": [-20], "borrowings": [50], "interest": [0], "pbt": [5]})
    rs = R.compute(s)
    assert rs.series["ebitda_margin"][0].state == "not_meaningful" and rs.series["ebitda_margin"][0].value is None
    assert rs.series["roe"][0].state == "not_meaningful" and rs.series["debt_equity"][0].state == "not_meaningful"
    assert rs.series["interest_cover"][0].state == "n.a."           # no interest paid
    assert rs.series["cfo_to_profit"][0].state == "unavailable"     # no CFO stated


def test_cash_conversion_over_five_and_ten_years_is_the_sums():
    labels = [f"Mar {y}" for y in range(2017, 2027)]
    s = st(labels, {"sales": [100] * 10, "profit": [10] * 10, "cfo": [8] * 5 + [12] * 5})
    rs = R.compute(s)
    assert rs.values["cfo_to_profit_5y"].value == 120.0              # 60 / 50
    assert rs.values["cfo_to_profit_10y"].value == 100.0             # 100 / 100
    assert rs.values["cfo_to_profit_5y"].period.label == "5 years to Mar 2026"


def test_a_lenders_non_lender_ratios_are_na_and_its_stated_roa_is_passed_through():
    s = st(FOUR, {"sales": [100, 120, 150, 200], "ebitda": [20, 20, 20, 20], "profit": [10, 12, 15, 20], "net_worth": [100] * 4,
                  "borrowings": [500] * 4})
    roa = FigureValue(key="roa", value=1.7, unit="%", period=Period(label="Mar 2026"), source=SourceRef(kind="page"))
    rs = R.compute(s, lender=True, stated={"roa": roa})
    for rid in R.LENDER_NA:
        if rid in rs.series:
            assert all(fv.state == "n.a." and fv.value is None for fv in rs.series[rid])
        if rid in rs.values:
            assert rs.values[rid].state == "n.a."
    assert rs.series["roa"][0].value == 1.7 and rs.series["roa"][0].flags[0] == R.HOW["roa"]
    assert rs.series["net_margin"][3].value == 10.0 and R.compute(s).series["roa"] == []


# ---------- quarters ----------
def q(label, sales, profit=None):
    from app.theme_engine.figures.rows import period_end
    end = period_end(label)
    return CompanyQuarter(period_end=end, label=date.fromisoformat(end).strftime("%b %Y"), sales=sales, profit=profit)


def test_a_quarters_change_on_the_year_is_matched_by_period_end_never_position():
    qs = [q("Jun 2025", 100, 10), q("Sep 2025", 80, 8), q("Jun 2026", 120, 9), q("Sep 2026", 100, 10)]
    got = {x.label: (x.sales_yoy, x.profit_yoy) for x in R.quarter_changes(qs)}
    assert got["Jun 2026"] == (20.0, -10.0) and got["Sep 2026"] == (25.0, 25.0) and got["Jun 2025"] == (None, None)


def test_seasonality_is_each_fiscal_quarters_share_over_whole_years():
    qs = [q("Jun 2025", 20), q("Sep 2025", 30), q("Dec 2025", 25), q("Mar 2026", 25), q("Jun 2026", 40)]
    s = R.seasonality(qs, fye_month=3)
    assert s.years == 1 and s.shares == {"Q1": 20.0, "Q2": 30.0, "Q3": 25.0, "Q4": 25.0}
    assert R.seasonality(qs[:3]).years == 0


@pytest.mark.parametrize("lender", [False, True])
def test_the_same_statements_give_the_same_ratios_byte_for_byte(lender):
    from app.theme_engine import hashing
    s = st(FOUR, {"sales": [100, 120, 150, 200], "profit": [10, 12, 15, 20], "net_worth": [100, 110, 120, 130]})
    assert hashing.content_hash(R.compute(s, lender)) == hashing.content_hash(R.compute(s.model_copy(deep=True), lender))
