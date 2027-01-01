"""ov r1, round 22 (31 Dec 2026): what the twenty-second reading found: a total that lacks some of a part's companies is said as those companies', a margin
made by one-offs is no finding of a comparison, and a doubtful figure drawn on a line is listed as one."""
import re
from types import SimpleNamespace as N

import pytest

from app.theme_engine.docs import refs
from tests.theme_engine import r2b_fixtures as F



def _model(n, of):
    return N(aggregates={"layer:a:revenue:sum": N(n=n, of=of)})


def test_a_total_that_lacks_some_companies_says_how_many_it_holds():
    assert refs.short_of_revenue(_model(2, 7), "a") == 2 and refs.short_of_revenue(_model(7, 7), "a") == 0
    assert refs.short_of_revenue(_model(7, None), "a") == 0 and refs.short_of_revenue(_model(2, 7), "b") == 0


@pytest.fixture(scope="module")
def short():
    """A golden theme's largest part with one company's revenue taken out of its total's count."""
    from app.theme_engine.docs.sections.base import Ctx
    model, _about = F.golden("cement")
    x = max((x for x in model.layers if f"layer:{x.def_.id}:revenue:sum" in model.aggregates), key=lambda x: len(x.members))
    aid = f"layer:{x.def_.id}:revenue:sum"
    a = model.aggregates[aid]
    cut = lambda n: model.model_copy(update={"aggregates": {**model.aggregates, aid: a.model_copy(update={"n": n, "of": a.n + 2})}})          # noqa: E731
    return lambda n=None: (Ctx(cut(n or a.n), "analysis"), x)


def test_a_share_is_of_the_companies_with_a_figure_on_the_parts_page(short):
    """Real estate: "Property Share Investment Trust has 50.5% of the sales of Rent-yielding commercial property trusts", two of seven with a figure."""
    from app.theme_engine.docs.sections import pictures as P
    ctx, x = short()
    sec = P.part(ctx, x)
    assert re.match(r"Of the \d+ companies with a revenue figure, .+ has [\d.]+% of the sales, counted whole$", sec.headline), sec.headline
    assert sec.blocks[0].meta["short"] is True
    ctx, x = short(1)
    assert " is the one company with a revenue figure in " in P.part(ctx, x).headline
    whole = F.golden("cement")[0]
    from app.theme_engine.docs.sections.base import Ctx
    assert P.part(Ctx(whole, "analysis"), x).headline.endswith(f" of the sales of the companies in {x.def_.name}, counted whole")


def test_a_rows_share_is_of_the_total_printed_when_companies_are_missing():
    from app.theme_engine import files
    from app.theme_engine.viz import bold
    row = lambda i: {"name": f"Company {'ABC'[i]}", "sales": {"value": 30.0 - i, "display": f"₹{30 - i} cr"}, "share": "50.5%", "cells": {}}          # noqa: E731
    whole = {"value": 87.0, "display": "₹87 cr"}
    said = lambda short: " ".join(files.page_text(bold.part_share([row(0), row(1), row(2)], w=11.0, h=5.0, whole=whole, short=short)).split())          # noqa: E731
    assert "50.5% of the ₹87 cr" in said(True) and "of the part's" not in said(True)
    assert "50.5% of the companies' together" in said(False)


def test_the_finding_about_the_largest_names_whose_total_it_is(short):
    from app import adds_up
    from app.theme_engine.lens import insights as I
    ctx, x = short()
    got = {i.id: i.text for i in I.insights(ctx.model)}
    lid = x.def_.id
    assert f"is the largest by revenue of the {{agg:layer:{lid}:revenue:sum#n}} companies with a figure in {{layer:{lid}}}" in got[f"largest:{lid}"]
    assert "of the part's revenue" not in got[f"largest:{lid}"]
    pat = next(p for p, fn in adds_up.CLAIMS if fn is adds_up._largest_company)
    assert pat.search("{ACC} is the largest by revenue of the <0> companies with a figure in {layer:a}, <1>, <2> of theirs")


def test_the_doubtful_figure_drawn_on_a_line_is_listed_as_one():
    """DLF: a net margin of 53.9% over an EBITDA margin of 17.7% ended its line, and no page said the figure is held back."""
    from app.theme_engine.docs.sections import base
    fv = N(value=53.9, state="check", flags=["not_reconciled"], mark="check")
    keep = base.refs, base.S
    cell = "co:DLF:hist:net:Mar 2026"
    old = "co:DLF:hist:net:Mar 2025"
    try:
        base.refs = N(display=lambda m, r: "53.9%" if r in (cell, "co:DLF:net") else "40.0%", company_figure=lambda m, s, k: fv)
        base.S = N(_walk=lambda xs, w: [("", "", r) for r in xs[0]])
        sec = lambda *rs: N(blocks=[N(rows=list(rs), meta={}, id="b", kind="small_multiples")])          # noqa: E731
        assert base.marked_cells(None, sec(old, cell)) == [("DLF", "net")]
        assert base.marked_cells(None, sec(old)) == []
    finally:
        base.refs, base.S = keep


def test_a_margin_made_by_one_offs_is_no_finding_of_a_comparison(monkeypatch):
    """Tata Steel, JSW Steel and Jindal Steel: "JSW Steel kept the largest share of its sales as profit", 63% of its profit before tax from one-offs."""
    from app.company_engine.compare import doc
    from app.company_engine.docs import per100
    from app.theme_engine.docs import spec as S
    from app.company_engine.compare import refs as R
    from tests.company_engine import compare_fixtures as CF
    cs = CF.compare_set(*CF.CEMENT_PAIR)
    first = next(s for s in cs.order if cs.members[s].header.name.startswith("Cemx"))          # the one with the higher net margin
    page = lambda: next(s for s in doc.build(cs, audience="").sections if s.id == "margins")          # noqa: E731
    notes = lambda s: " ".join(b.excluded_note or "" for b in s.blocks)          # noqa: E731
    assert "Not from the business alone" not in notes(page())
    monkeypatch.setattr(per100, "outside", lambda m, y: "other_most" if m.header.symbol != first else "")
    assert "net margin" in page().headline and "(half or more of the profit before tax" in notes(page())          # the lower one's: said, and the title stands
    monkeypatch.setattr(per100, "outside", lambda m, y: "other_most" if m.header.symbol == first else "")
    sec = page()
    assert "Net margin" not in sec.headline and "as profit" not in sec.headline and "EBITDA margin" in sec.headline
    assert next(b for b in sec.blocks if b.visual).id == "ebitda_margin_now"          # the bars are of the title's margin
    assert "(half or more of the profit before tax came from other income and one-offs)" in notes(sec)
    back = next(s for s in doc.build(cs, audience="").sections if s.id == "returns")          # the same for the return on equity, made of the same profit
    assert back.headline.startswith("Return on equity") and "the return on equity of Cemx" in notes(back)
    spec = doc.build(cs, audience="")
    assert [f for f in doc.check(spec, cs) if f.severity == "P0"] == [] and S.c1(spec, cs, R) == []


def test_one_line_alone_keeps_its_companys_colour():
    """JSW Steel, the one company of three with years stored: its line was Tata Steel's blue, under bars where it is green."""
    from app.theme_engine.layout import tokens as tk
    from app.theme_engine.viz import lines
    pts = [{"label": f"Mar 202{i}", "value": 10.0 + i, "display": f"{10 + i}%"} for i in range(4, 7)]
    used = lambda sc: {str(v) for e in sc.items for v in vars(e).values() if isinstance(v, str)}          # noqa: E731
    mine = used(lines.time_lines([{"name": "JSW Steel", "ci": 1, "points": pts}], w=5.0, h=2.6))
    assert tk.category(1) in mine and tk.category(0) not in mine
    assert tk.category(0) in used(lines.time_lines([{"name": "Median", "points": pts}], w=5.0, h=2.6))
