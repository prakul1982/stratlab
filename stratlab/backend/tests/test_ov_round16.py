"""ov r1, round 16: what the read decks and the recomputing of every printed figure (app/adds_up.py) showed; a rule each."""
from types import SimpleNamespace as NS

import pytest


def _lines(monkeypatch, **lines):
    from app.company_engine.docs import per100 as P
    monkeypatch.setattr(P, "_line", lambda m, k, y: lines.get(k))
    monkeypatch.setattr(P, "_fin", lambda m: False)
    return P


def test_a_profit_mostly_from_outside_is_not_said_to_be_kept_from_sales(monkeypatch):
    """TajGVK: "Of every ₹100 it bills, it keeps ₹80.71": ₹291 cr of its ₹427 cr before tax was other income and one-offs."""
    m, year = NS(header=NS(region="IN", family=""), lens=NS(family="")), "Mar 2026"
    P = _lines(monkeypatch, sales=508.0, profit=300.0, ebitda=400.0, pbt=427.0, other_income=291.0)
    assert P.outside(m, year) == "other_most"
    limit = P.MOST_OUTSIDE * 427.0
    P = _lines(monkeypatch, sales=508.0, profit=300.0, ebitda=400.0, pbt=427.0, other_income=limit - 0.5)
    assert P.outside(m, year) == ""
    P = _lines(monkeypatch, sales=508.0, profit=300.0, ebitda=400.0, pbt=427.0, other_income=430.0)
    assert P.outside(m, year) == "other_income"


def test_every_cash_flow_that_shows_in_the_total_has_its_band(monkeypatch):
    """ITC: ₹18,464 cr from operations beside "Cash that came in ₹18,468 cr": the ₹4 cr drawn from its cash had no band."""
    from app.company_engine.docs import year_cash as Y
    m = NS(header=NS(unit="₹ crore", region="IN"))
    monkeypatch.setattr(Y, "_line", lambda m, k, y: {"cfo": 18464.0, "cfi": -2321.0, "cff": -16147.0}.get(k))
    ps = Y.parts(m, "Mar 2026")
    assert [(p["key"], Y.value(m, p["ref"][3:].split("@")[0], "Mar 2026")) for p in ps if p["side"] == "in"] == [("operations", 18464.0), ("held", 4.0)]
    monkeypatch.setattr(Y, "_line", lambda m, k, y: {"cfo": 1846000.0, "cfi": -232000.0, "cff": -1614100.0}.get(k))          # ₹18.46 lakh cr with it or without
    assert [p["key"] for p in Y.parts(m, "Mar 2026") if p["side"] == "in"] == ["operations"]


@pytest.mark.parametrize("text,want", [
    ("Borrowings less cash and liquid investments at the period's end (negative: net cash)", "Borrowings less cash and liquid investments"),
    ("Dividends paid and shares bought back over cash from operations, the last four quarters", "Dividends paid and shares bought back over cash from operations"),
    ("Average revenue per user against the same period a year earlier", "Average revenue per user against the same period a year earlier"),
    ("Accounts or users active at the quarter's end or in the quarter", "Accounts or users active at the quarter's end or in the quarter"),
    ("Claims and running costs over premiums earned: under a hundred, the insurance itself makes money", "Claims and running costs over premiums earned")])
def test_a_definition_loses_its_asides_and_no_half_of_a_thought(text, want):
    from app.company_engine.docs.sections import lens as L
    assert L._short(text, L.TABLE_DEF_WORDS) == want


def test_five_yearly_points_are_four_years_of_growth():
    from app.theme_engine.docs.sections import depth as D
    line = lambda *v: {"name": "x", "points": [{"label": f"Mar {2022 + i}", "value": x} for i, x in enumerate(v)]}          # noqa: E731
    best = line(1, 2, 3, 4, 5)
    assert D._span(best) == 4 and D._grew([best, line(1, 1, 1, 1, 2)], best, "") == " grew faster over four years, "


def test_the_four_quarters_medians_say_why_they_miss_a_hundred():
    from app.theme_engine.docs.sections import pictures as P
    q = lambda *v: [{"value": x} for x in v]          # noqa: E731
    assert "the four don't add up to a full year" in P.apart(q(26.9, 22.7, 22.8, 23.5))
    assert P.apart(q(25.0, 25.0, 25.0, 25.0)) == ""


def test_a_revenue_filed_under_two_names_stands_in_a_part_s_shares_once():
    """US Restaurants: "McDonald's leads with 41.4% of the part's $55.5 bn", of which it has 48.5%. ov r28: the second name is one company with the first in
    every measure, listed with the part with the reason, and no row of the appendix is in a total once."""
    from app.theme_engine import files
    from app.theme_engine.docs.sections.appendix import counted_once
    from app.theme_engine.figures import consolidation as C
    from tests.theme_engine import r2b_fixtures as F
    m, about = F.golden("us-reits")
    twice = [s for s, c in m.companies.items() if any(str(r).startswith(C.SAME_SAYS) for r in c.decision.reasons)]
    assert twice and not any(s in x.members for x in m.layers for s in twice)
    for a in m.aggregates.values():
        assert not set(twice) & set(a.members), a.id
    for lid, rows in m.lens.peer_shares.items():
        total = m.aggregates[f"layer:{lid}:revenue:sum"].value
        for r in rows:
            assert abs(r["share"] - m.companies[r["symbol"]].figures.figures["revenue"].value / total * 100) < 0.06
    assert not [r for r in counted_once(m) if r["key"].startswith("once:revenue")]
    assert "the same accounts as another company here, counted once" in str(files.document(m, "analysis", about, None))


def test_a_company_that_moved_its_year_end_still_has_its_four_years():
    """Cement: Ambuja's line is of Dec 2021 to Mar 2026: four years and a quarter for its rate, four in the title."""
    from app.theme_engine.docs.sections import depth as D
    line = lambda a, *v: {"name": a, "points": [{"label": x, "value": y} for x, y in v]}          # noqa: E731
    a, b = line("Ambuja", ("Dec 2021", 100), ("Mar 2023 15m", 0), ("Mar 2026", 146)), line("JK", ("Mar 2022", 100), ("Mar 2026", 145))
    assert (D._span(a), D._span(b)) == (4.25, 4.0) and D._fastest([a, b]) is b
    assert D._grew([a, b], b, "") == " grew faster over four years, "


@pytest.mark.parametrize("slug", ["telecom", "real-estate"])
def test_the_workbook_leaves_unsaid_what_the_deck_does(slug):
    """Each checked cell of a theme's file against the deck's print: a median of a few companies that are a small part of their group is "few", and a part's
    market value without its largest companies has no total (31 of 14,463 cells gave a figure where the deck says none)."""
    from datetime import date

    from app import xlsx_book as X
    from app.theme_engine.docs import refs as R
    from app.theme_engine.docs import workbook as W
    from tests.theme_engine.r2b_fixtures import golden
    m = golden(slug)[0]
    b = W._Builder(m, date(2026, 12, 30))
    got = X.evaluate(b.build())
    unsaid = {ref: got[at] for ref, at in b.checks.items() if not R.usable(m, ref)}
    want = {"telecom": "layer:network-equipment-makers:pe:median", "real-estate": "layer:rent-yielding-commercial-property-trusts:cap:sum"}[slug]
    assert want in unsaid
    assert set(unsaid.values()) <= {"few", "–", "n.a."}
