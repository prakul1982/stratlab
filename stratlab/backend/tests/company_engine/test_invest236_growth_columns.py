"""invest236 (a customer: HDFC Bank's deposit growth +18.8% and loan growth +16.4% stood in the Sep 2025 column, the tiles above said Sep
2026): a change's label names its own period and, after "on", the one it is measured from. It sits in its own period's column, and its row's
name says what it is measured from (docs/sections/lenders.own_period). For every lender and insurer, India and US."""
from __future__ import annotations

from app.company_engine import contracts as K
from app.company_engine.docs import deck
from app.company_engine.docs.sections import lenders as LD
from tests.company_engine import fake_company as F


def _change(kid, name, value, label, end):
    return K.LensKpi(id=kid, name=name, unit="%", status="populated", values=[K.FigureValue(
        key=kid, value=value, unit="%", period=K.Period(label=label, end=end, months=3), source=F.SRC)])


def test_a_change_belongs_to_its_own_period():
    assert LD.own_period("Sep 2026 on Sep 2025") == ("Sep 2026", "Sep 2025")
    assert LD.period_end(None, "Sep 2026 on Sep 2025") == ("Sep 2026", (2026, 9))
    assert LD.period_end(None, "Quarter to Sep 2026 on Sep 2025") == ("Sep 2026", (2026, 9))
    assert LD.period_end(None, "Quarter to Sep 2026 on quarter to Jun 2026") == ("Sep 2026", (2026, 9))
    assert LD.basis_words("Sep 2026 on Sep 2025") == "on a year before"
    assert LD.basis_words("Quarter to Sep 2026 on Sep 2025") == "quarter, on a year before"
    assert LD.basis_words("Quarter to Sep 2026 on Jun 2026") == "quarter, on the quarter before"
    # what is no change is read as it was
    assert LD.period_end(None, "Sep 2025, over the fiscal year to Dec 2025") == ("Dec 2025", (2025, 12))
    assert LD.own_period("6 months to Sep 2026, annualised") == ("6 months to Sep 2026, annualised", "")


def test_the_growth_figures_stand_in_the_column_the_tiles_name():
    ends = ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
    casa = F.kpi("casa", "CASA ratio", "%", [34.0, 34.0, 34.0, 32.0, 32.0], ends, median=37.2)
    m = F.bank().model_copy(update={"lens": K.CompanyLens(family="banks", valuation_basis="pb", kpis=[
        casa, _change("deposit_growth", "Deposit growth", 18.8, "Sep 2026 on Sep 2025", "2026-09-30"),
        _change("advances_growth", "Loan growth", 16.4, "Sep 2026 on Sep 2025", "2026-09-30")])})
    spec = deck.build(m)
    t = next(b for s in spec.sections for b in s.blocks if b.id == "lenders_funding_table")
    head = {c["label"]: c["id"] for c in t.columns}
    for kid, name in (("deposit_growth", "Deposit growth, on a year before"), ("advances_growth", "Loan growth, on a year before")):
        r = next(r for r in t.rows if r["key"] == kid)
        assert r["cells"][head["Sep 2026"]].get("ref") and r["cells"][head["Sep 2025"]]["text"] == "–"
        assert r["cells"]["m"]["text"] == name


def test_a_comparison_reads_the_same_period_from_the_same_words():
    from app.company_engine.compare import doc
    for lab in ("Sep 2026 on Sep 2025", "Quarter to Sep 2026 on Sep 2025"):
        assert doc._end(lab, None).isoformat()[:7] == "2026-09"
