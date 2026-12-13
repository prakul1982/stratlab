"""F: the guide's DocSpec ("How the industry works": money-flow map, lanes, how each part earns, numbers that matter (the lens of the
dominant family by revenue, C6), costs, drivers, rules in force, the industry in figures, tailwinds and risks, questions, glossary). The
same model, counts and claims as the analysis deck and the page."""
from __future__ import annotations

from ..contracts import DocSpec, ThemeModel
from .sections import guide as G
from .sections import overview, stories
from .sections.base import Ctx, assemble, ctx_for

# design round 2: the tailwinds and risks follow the costs, so no two pages of cards stand in a row (D3 reads word cards too)
SECTIONS = (overview.cover, G.money_flow, G.lanes, G.earns, G.numbers, G.costs, stories.claims, G.drivers, G.rules, G.industry_figures,
            G.questions, G.glossary)


def build(model: ThemeModel, primer: dict | None = None, about: dict | None = None, ctx: Ctx | None = None) -> DocSpec:
    """`primer`: the stored primer (v1's kept shape or a v2 answer), checked here (narrative/primer.validate)."""
    ctx = ctx or ctx_for(model, "guide", about, None, primer)
    ctx.kind = "guide"
    return assemble(ctx, SECTIONS)
