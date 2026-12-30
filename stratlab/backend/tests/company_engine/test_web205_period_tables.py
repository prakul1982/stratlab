"""web205 (owner, the live HDFCBANK page): a lender page's table "by period" had its columns out of time's order (Dec 2025, Jun 2026,
Mar 2026, Sep 2026), lost the chart's oldest period (Sep 2025) and gave "Quarter to Sep 2026" and "half year to Sep 2026, annualised"
columns of their own beside Sep 2026, so the table was mostly dashes.

- a column a period end, oldest first, whatever the stored ends say (a value stored with no end date, or with a wrong one, sorts by the
  month and year its label names);
- one column a period end: a figure read over a quarter or a half year ending there sits in that end's column, and its row's name says the
  span ("Capital adequacy (CRAR), quarter");
- the chart's periods are all the table's (the last TABLE_PERIODS of them);
- the family median column stays last;
- the note under the table says only what the table holds; the price grid says it is a heatmap and names its axes."""
from __future__ import annotations

from app.company_engine import contracts as K
from app.company_engine.docs import deck
from app.company_engine.docs.sections import lenders as LD
from tests.company_engine import fake_company as F

ENDS = ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]


def _bank() -> K.CompanyModel:
    cet1 = F.kpi("cet1", "CET1 ratio", "%", [19.96, 19.87, 19.71, 19.57, 18.87], ENDS, median=15.8)
    # the live page's stored ends: the oldest with none, Jun 2026 before Mar 2026 (the old sort by end put them out of order)
    vals = list(cet1.values)
    vals[0] = vals[0].model_copy(update={"period": K.Period(label="Sep 2025", end=None, months=3)})
    vals[3] = vals[3].model_copy(update={"period": K.Period(label="Jun 2026", end="2026-01-31", months=3)})
    cet1 = cet1.model_copy(update={"values": vals})
    crar = K.LensKpi(id="crar", name="Capital adequacy (CRAR)", unit="%", status="populated", values=[K.FigureValue(
        key="crar", value=18.9, unit="%", period=K.Period(label="Quarter to Sep 2026", end="2026-09-30", months=3), source=F.SRC)])
    roa = F.kpi("roa", "ROA", "%", [1.7, 1.8], ["Mar 2026", "Sep 2026"])
    m = F.bank()
    return m.model_copy(update={"lens": K.CompanyLens(family="banks", valuation_basis="pb", kpis=[cet1, crar, roa])})


def _table(spec):
    sec = next(s for s in spec.sections if s.id == "lenders_capital")
    return sec, next(b for b in sec.blocks if b.id == "lenders_capital_table")


def test_the_period_columns_run_oldest_first_one_a_period_end_with_the_chart_s_periods():
    spec = deck.build(_bank())
    sec, t = _table(spec)
    labels = [c["label"] for c in t.columns]
    assert labels == ["Measure", *ENDS, "Family median"]
    chart = next(b for b in sec.blocks if b.kind == "small_multiples")
    drawn = [p["label"] for g in chart.meta["groups"] for p in g["points"]]
    assert set(drawn) <= set(labels)


def test_a_figure_read_over_a_span_sits_in_its_end_s_column_and_its_row_says_the_span():
    spec = deck.build(_bank())
    _sec, t = _table(spec)
    crar = next(r for r in t.rows if r["key"] == "crar")
    i = [c["label"] for c in t.columns].index("Sep 2026")
    col = t.columns[i]["id"]
    assert crar["cells"][col]["ref"] == "kpi:crar@Quarter to Sep 2026"
    assert crar["cells"]["m"]["text"] == "Capital adequacy (CRAR), quarter"
    roa = next(r for r in t.rows if r["key"] == "roa")
    assert roa["cells"]["m"]["text"] == "ROA"                       # a figure at the period's end says no span
    dashes = sum(1 for r in t.rows for k, c in r["cells"].items() if k.startswith("p") and c.get("text") == "–")
    assert dashes <= 7                                           # 15 period cells, 8 filled: no column of dashes alone


def test_period_end_reads_the_label_s_month_and_year():
    ctx = None
    assert LD.period_end(ctx, "Quarter to Sep 2026") == ("Sep 2026", (2026, 9))
    assert LD.period_end(ctx, "6 months to Sep 2026, annualised") == ("Sep 2026", (2026, 9))
    assert LD.period_end(ctx, "Dec 2025")[1] < LD.period_end(ctx, "Mar 2026")[1] < LD.period_end(ctx, "Jun 2026")[1]
    assert LD.basis_words("6 months to Sep 2026, annualised") == "six months, annualised"
    assert LD.basis_words("Quarter to Sep 2026") == "quarter"
    assert LD.basis_words("Sep 2026") == ""
