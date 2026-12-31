"""ov r1, round 41 (30 Dec 2026): what a fresh reader found in the Textiles deck: a busiest quarter told for the median of two companies of 329, a page for the
revenue of those two, a net margin of 220% drawn as a line, a line that only adds to another, and a garbled one."""
from __future__ import annotations

import re

from app import one_sentence as OS
from app.theme_engine.docs import refs
from app.theme_engine.docs.sections import depth, lens
from app.theme_engine.docs.sections.base import Ctx
from app.theme_engine.narrative import blurbs
from app.theme_engine.narrative import headlines as H
from tests.theme_engine import r2b_fixtures as FX


def _with(n: int, few: bool = False):
    m = FX.golden("cement")[0].model_copy(deep=True)
    line = m.series["theme:quarter_sales:series"]
    size = lambda s: (m.companies[s].figures and m.companies[s].figures.figures["revenue"].value) or 0          # noqa: E731
    every = sorted((s for x in m.layers for s in x.members), key=size, reverse=True)
    m.lens.seasonality = {"Q1": 26.0, "Q2": 23.5, "Q3": 25.2, "Q4": 25.3, "n": n}
    m.series[line.id] = line.model_copy(update={"n": n, "members": every[-n:] if few else every})
    return m


def test_a_busiest_quarter_is_told_only_for_enough_companies():
    m = _with(3)
    assert H.busiest_quarter(m) == "Q1" and len(lens.seasonality_items(Ctx(m, "analysis"))) == 4
    assert "busiest quarter" in "".join(s["text"] for s in H.season_headline(m))
    # two companies: no median of them on any page, under any title
    m = _with(2)
    assert H.busiest_quarter(m) is None and lens.seasonality_items(Ctx(m, "analysis")) == []
    assert "busiest" not in "".join(s["text"] for s in H.for_section("sector_lens", m))
    # four that are a small part of a large theme speak for it no more than its other medians of them do
    assert H.busiest_quarter(_with(4, few=True)) is None


def test_the_line_of_quarters_says_how_many_companies_it_adds():
    ctx = Ctx(_with(31), "analysis")
    sec = lens.quarter(ctx)
    assert re.match(r"Revenue of the same 31 companies, of \d+ counted, was ₹", "".join(s["text"] for s in sec.headline_spans)), sec.headline
    n = next(s for s in sec.headline_spans if s.get("ref") == "theme:quarter_sales:series#n")
    assert refs.display(ctx.model, n["ref"]) == "31" == str(n["text"]).split()[0]
    ctx = Ctx(_with(2), "analysis")
    assert lens.quarter(ctx) is None and any("quarter" in x.values() for x in ctx.omitted)


def test_a_past_margin_beyond_its_revenue_is_no_point_of_a_line():
    """Indian Card Clothing: 220% of revenue in Mar 2025, beside a page that says such a margin is n.m."""
    m = FX.golden("cement")[0].model_copy(deep=True)
    sym = next(s for s, c in m.companies.items() if c.figures and len([h for h in c.figures.history.get("net") or [] if h.value is not None]) >= 4)
    net = m.companies[sym].figures.history["net"]
    drawn = lambda: [g["key"] for b in depth.profile(Ctx(m, "analysis"), sym, 0).blocks if b.kind == "small_multiples" for g in b.meta["groups"]]          # noqa: E731
    lab = net[-2].period.label
    assert "net" in drawn()
    net[-2].value = 220.0
    assert refs.display(m, f"co:{sym}:hist:net:{lab}") == "n.m." and not refs.usable(m, f"co:{sym}:hist:net:{lab}")
    assert "net" not in drawn()
    net[-2].value = -100.0
    assert refs.display(m, f"co:{sym}:hist:net:{lab}") == "−100.0%" and "net" in drawn()


def test_a_line_that_adds_to_another_never_stands_first():
    m = FX.golden("cement")[0]
    sym = next(iter(m.companies))
    name = m.companies[sym].company.name
    also = f"{name} also manufactures ready-mix concrete and paver blocks."
    makes = f"{name} manufactures grey cement and clinker."
    assert blurbs.candidates(m, about={sym: f"{also} {makes}"})[sym][0].endswith("manufactures grey cement and clinker.")
    assert blurbs.candidates(m, about={sym: also})[sym] == []


def test_a_company_is_not_engaged_in_a_company():
    assert OS.said("Acme Mill manufactures yarn, fabric and garments.", "Acme Mill Ltd")
    assert not OS.said("Acme Mill is engaged in one of the largest vertically integrated apparel manufacturing Companies in India.", "Acme Mill Ltd")
