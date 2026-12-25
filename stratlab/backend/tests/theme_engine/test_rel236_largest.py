"""rel236 (the live Defence theme, 25 Dec: the page called Electronics the largest part with 31,750 crore while the appendix held Hindustan
Aeronautics alone at 33,089 in a part of two companies, which had no total; and the largest company had no profile and no row in the price
table): what is said of the largest part or company looks at every part and every company counted, on every document, in both markets."""
from __future__ import annotations

import datetime
import json

import pytest

from app.theme_engine.docs import spec as S
from app.theme_engine.docs import web, workbook
from app.theme_engine.docs.sections.base import LEADERS, Ctx, counted_members, largest_companies, sized_layers
from app.theme_engine.narrative.headlines import largest_layer
from tests.theme_engine import r2b_fixtures as F

THEMES = ("defence", "cement", "us-semiconductors", "utilities")


def _co(model, s, key):
    a = model.aggregates.get(f"co:{s}:{key}")
    return getattr(a, "value", None)


@pytest.mark.parametrize("slug", THEMES)
def test_the_largest_part_and_companies_agree_with_the_themes_own_figures(slug):
    model, about = F.golden(slug)
    sums = {x.def_.id: model.aggregates[f"layer:{x.def_.id}:revenue:sum"].value for x in model.layers
            if f"layer:{x.def_.id}:revenue:sum" in model.aggregates}
    # every part with a company whose revenue is stored has a total, whatever its number of companies
    for x in model.layers:
        if any((f := model.companies[s].figures) is not None and "revenue" in f.figures and f.figures["revenue"].value for s in x.members):
            assert x.def_.id in sums, x.def_.id
    top = max(sums, key=lambda k: sums[k] or 0)
    ctx = Ctx(model, "analysis")
    assert largest_layer(model) == top == sized_layers(ctx)[0].def_.id
    docs = web.all_three(model, about)
    lead = largest_companies(ctx, LEADERS)
    assert set(lead) <= set(counted_members(ctx))
    for kind in ("analysis", "web"):
        by_id = {s.id: s for s in docs[kind].sections}
        said = json.dumps([b.model_dump(mode="json") for s in by_id.values() for b in s.blocks if b.id == "profile_none"], default=str)
        for s in lead:                                    # a page of its own, or named with why it has none
            assert f"profile:{s}" in by_id or s in said, (kind, s)
        price = json.dumps(by_id["price"].model_dump(mode="json"), default=str) if "price" in by_id else ""
        assert not price or all(s in price for s in lead), kind
        assert not S.c1(docs[kind], model)
    lanes = next(b for s in docs["guide"].sections for b in s.blocks if b.kind == "lanes")
    name = next(x.def_.name for x in model.layers if x.def_.id == top)
    assert name in json.dumps(lanes.model_dump(mode="json"), default=str)


def test_defence_names_its_largest_part_and_company_everywhere():
    model, about = F.golden("defence")
    top = "aircraft-and-helicopter-manufacturing"
    assert len(next(x for x in model.layers if x.def_.id == top).members) == 2 and largest_layer(model) == top
    docs = web.all_three(model, about)
    assert {"profile:HAL", f"layer:{top}"} <= {s.id for s in docs["analysis"].sections}
    assert "HAL" in json.dumps(docs["guide"].model_dump(mode="json"), default=str)
    from app.theme_engine.lens import insights
    assert any(i.id == "largest_company:HAL" for i in insights.insights(model))
    book = workbook.build(model, datetime.date(2026, 12, 25))
    by_part = next(sh for sh in book.sheets if sh.name == "Summary by part")
    row = next(r for (r, _c), cell in by_part.cells.items() if cell.value == "Aircraft and helicopter manufacturing")
    assert any(cell.formula or isinstance(cell.value, (int, float)) for (r, c), cell in by_part.cells.items() if r == row and c > 2)
    assert any(cell.value == "HAL" for cell in next(sh for sh in book.sheets if sh.name == "Companies").cells.values())


def test_a_large_company_whose_figures_cannot_fill_a_page_is_named_with_the_reason():
    model, about = F.golden("defence")
    mc = model.companies["HAL"]
    short = {k: v[-1:] for k, v in (mc.figures.history or {}).items()}
    bare = model.model_copy(update={"companies": {**model.companies, "HAL": mc.model_copy(update={"figures": mc.figures.model_copy(update={"history": short})})}})
    docs = web.all_three(bare, about)
    b = next(b for s in docs["analysis"].sections for b in s.blocks if b.id == "profile_none")
    said = json.dumps(b.model_dump(mode="json"), default=str)
    assert "HAL" in said and "three years of filed figures" in said


def test_no_document_picks_the_largest_from_the_parts_with_medians_only():
    """The one fault behind it: a list of companies built from counted_layers (the parts a median can be said of)."""
    import pathlib
    import re
    root = pathlib.Path(web.__file__).parent
    bad = [f"{p.name}: {ln.strip()}" for p in root.rglob("*.py") for ln in p.read_text().splitlines()
           if re.search(r"for x in counted_layers\(ctx\)[^\n]*for s in x\.members", ln)]
    assert not bad, bad
