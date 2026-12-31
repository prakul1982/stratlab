"""ov, round 29: a credit names only the lines a picture has room for; a comparison's page is not left out for long names under it; a company with neither figure
of the peers' circles is shown beside them by one it has."""
from __future__ import annotations

from app.company_engine.compare import doc
from app.theme_engine.viz import bold
from app.what_it_does import credit_words


def _rows(n, theirs):
    does = "This company is an American corporation engaged in hydrocarbon exploration and production over many states of the country, and sells what it finds."
    return [{"name": f"Company {'ABCDEFGH'[i]}", "sales": {"value": 90.0 - 10 * i, "display": f"${90 - 10 * i} bn"}, "does": does, "theirs": i in theirs,
             "cells": {"ebitda": {"value": 20.0, "display": "20.0%"}, "cap": {"value": 5.0, "display": "$5 bn"}}} for i in range(n)]


def _drawn(rows, h):
    foot = "EBITDA margin: what is left of each sale. " + credit_words([r["name"] for r in rows if r["theirs"]]) + " Every company of the part is in the table at the back."
    sc = bold.part_share(rows, w=9.7, h=h, cols=[{"id": "ebitda", "label": "EBITDA margin", "max": 50.0}, {"id": "cap", "label": "Market value"}],
                         whole={"value": 500.0, "display": "$500 bn"}, foot=foot)
    by = {}
    for t in sc.items:
        by.setdefault(getattr(t, "role", ""), []).append(" ".join(getattr(t, "lines", None) or []))
    return by["named"], by["note"][-1]


def test_the_credit_under_a_part_names_only_the_companies_drawn():
    """Oil and gas: "The lines on ConocoPhillips, Occidental Petroleum and Expand Energy are from Wikipedia" under five rows without Expand Energy's."""
    rows = _rows(7, {0, 6})
    names, foot = _drawn(rows, 4.0)
    assert "Company G" not in names and "The line on Company A is from Wikipedia, CC BY-SA. Every company" in foot, (names, foot)
    names, foot = _drawn(rows, 7.5)
    assert "Company G" in names and "The lines on Company A and Company G are from Wikipedia, CC BY-SA." in foot, (names, foot)
    assert "Wikipedia" not in _drawn(_rows(7, {6}), 4.0)[1]              # none of the lines drawn is the encyclopedia's
    assert credit_words([]) == ""


def test_the_periods_under_a_comparison_are_said_once_where_they_are_one():
    """HDFC, Nippon Life India and UTI Asset Management: each named with "Mar 2026", a line too long, and the page left out."""
    class Of:
        syms = ["A", "B", "C"]

        def short(self, s):
            return {"A": "HDFC Asset Management", "B": "Nippon Life India Asset Management", "C": "UTI Asset Management"}[s]
    assert doc.said_periods(Of(), {"A": "Mar 2026", "B": "Mar 2026", "C": "Mar 2026"}) == "Mar 2026"
    assert doc.said_periods(Of(), {"A": "Mar 2026", "B": "Mar 2026"}) == "HDFC Asset Management, Mar 2026; Nippon Life India Asset Management, Mar 2026"
    assert "UTI Asset Management, Sep 2026" in doc.said_periods(Of(), {"A": "Mar 2026", "B": "Mar 2026", "C": "Sep 2026"})
    assert doc.fits_caption("A row a company, a column a measure.") and not doc.fits_caption("A row a company, a column a measure. " * 12)


def test_a_company_with_neither_figure_of_the_circles_is_shown_by_one_it_has(monkeypatch):
    """Ryerson: no P/E and no ROCE; five peers' circles of the two under "Its EBITDA margin was 1.1%"."""
    from app.company_engine.docs.sections import market as MK
    from app.company_engine.docs.sections.base import Ctx
    from tests.company_engine import deck241_fixtures as D
    from tests.company_engine.compare_fixtures import golden
    keys = (("cap", "₹ crore"), ("net_margin", "%"), ("pe", "x"), ("roce", "%"))
    m = D.with_peers(golden("tcs"), {"INFY": (440000.0, 16.0, 22.0, 30.0), "WIPRO": (181000.0, 13.0, 18.0, 18.0), "HCLTECH": (378000.0, 12.0, 24.0, 25.0),
                                     "LTIM": (150000.0, 11.0, 28.0, 27.0)}, keys=keys)
    assert "peer_scatter" in [b.id for b in MK.peers(Ctx(m)).blocks]
    real = MK.usable
    monkeypatch.setattr(MK, "usable", lambda ctx, r: False if r in {f"co:TCS:{k}" for k in ("pe", "pb", "ev_ebitda", "roce", "roe")} else real(ctx, r))
    ids = [b.id for b in MK.peers(Ctx(m)).blocks]
    assert "peer_bars" in ids and "peer_scatter" not in ids
