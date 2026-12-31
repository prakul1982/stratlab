"""Overhaul of the deck engine, round 35 of reading (31 December 2026): a rule each, for both markets."""
from app.company_engine.contracts import CompanyQuarter
from app.company_engine.docs import refs as R
from app.company_engine.model import ratios as RT
from app.company_engine.narrative import findings as F
from app.company_engine.narrative import headlines as H
from tests.company_engine import compare_fixtures as CF


def _with(m, was, now, profit=(5.0, 6.0)):
    qs = [CompanyQuarter(period_end="2025-09-30", label="Sep 2025", sales=was, profit=profit[0]),
          CompanyQuarter(period_end="2026-09-30", label="Sep 2026", sales=now, profit=profit[1])]
    return m.model_copy(update={"quarterly": m.quarterly.model_copy(update={"quarters": RT.quarter_changes(qs)})})


def _said(cells):
    return "".join(c.get("text", "") for c in cells)


def test_a_change_from_next_to_nothing_is_not_meaningful_and_the_title_gives_the_two_amounts(monkeypatch):
    """Avidbank: "Revenue in the Sep 2026 quarter was $30 m, +60,640.0% on a year before", from a quarter of $0.05 m. The public pages stop at 1,000%."""
    m = _with(CF.golden("tcs"), 0.05, 30.37)
    assert R.display(m, "q:sales_yoy@Sep 2026") == "n.m."
    said = _said(H.quarters(m, m.header.symbol, "Sep 2026"))
    assert "%" not in said and "against " in said and said.endswith(" a year before")
    monkeypatch.setattr(F, "MOST", 20)
    assert ["against " in _said(f["text"]) for f in F.items(m) if f["key"] == "quarter"] == [True]
    m = _with(CF.golden("tcs"), 10.0, 30.0)
    assert R.display(m, "q:sales_yoy@Sep 2026") == "+200.0%" and _said(H.quarters(m, m.header.symbol, "Sep 2026")).endswith("+200.0% on a year before")


def test_a_change_from_a_loss_is_not_meaningful_and_one_not_stored_is_a_dash():
    m = _with(CF.golden("tcs"), 10.0, 30.0, (-5.0, 6.0))
    assert R.display(m, "q:profit_yoy@Sep 2026") == "n.m." and R.display(m, "q:profit_yoy@Sep 2025") == "–"
    m = _with(CF.golden("tcs"), 10.0, 30.0, (None, 6.0))
    assert R.display(m, "q:profit_yoy@Sep 2026") == "–"


def test_the_company_page_says_the_same():
    from app import stock_pages
    from app.intel import company as C
    assert C.NOT_MEANINGFUL == stock_pages.NOT_MEANINGFUL
    snap = {"latest_yoy": {"sales": 60640.0, "profit": 12.0, "basis": "quarter", "of": "Sep 2026 vs Sep 2025"}}
    it = C._latest_yoy(snap, "sales")
    assert it["value"] is None and it["text"] == "n/m" and "next to nothing" in it["note"]
    assert C._latest_yoy(snap, "profit")["value"] == 12.0


def test_a_part_too_small_for_a_median_is_one_the_title_does_not_speak_for(monkeypatch):
    """Paper: "Packaging converters leads the parts on ROCE, a median of 11.0%", with both specialty paper makers (a part of two) above 18%."""
    from app.theme_engine.docs.sections import depth as D
    from app.theme_engine.docs.sections.base import Ctx, sized_layers
    from tests.theme_engine import r2b_fixtures as TF
    ctx = Ctx(model=TF.golden(TF.golden_slugs()[0])[0], kind="analysis")
    parts = sized_layers(ctx)
    title = lambda f: _said(getattr(D, f)(ctx).headline_spans)          # noqa: E731
    assert " leads the parts on " in title("scorecard") and title("trend_margin").count("parts drawn") == 0
    monkeypatch.setattr(D, "sized_layers", lambda c: [*parts, parts[0]])
    said = title("scorecard")
    assert said.startswith("Of the ") and " parts shown, " in said and " leads on " in said
    assert " parts drawn, " in title("trend_revenue") and " parts drawn, " in title("trend_margin")
