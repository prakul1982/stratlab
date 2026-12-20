"""F: the guide's DocSpec ("How the industry works": money-flow map, lanes, how each part earns, numbers that matter (the lens of the
dominant family by revenue, C6), costs, drivers, rules in force, the industry in figures, tailwinds and risks, questions, glossary). The
same model, counts and claims as the analysis deck and the page."""
from __future__ import annotations

from ..contracts import DocSpec, ThemeModel
from .sections import guide as G
from .sections import overview, stories
from .sections.base import Ctx, assemble, ctx_for

# guide201 (owner, 19 Dec: "a proper explanatory thing wherein someone with no knowledge about the sector understands"): the explainer first
# (what it makes and who buys it, how it is made, its types, where ₹100 of revenue goes, why it behaves as it does, how each part earns, the
# words to know, the questions to ask), then the numbers pages (the parts and their largest companies, the industry in figures, the
# measures, the tailwinds and risks, what moved it and the rules). fix200: who pays whom is left out of this order (G.money_said: the
# explainer's pages draw its payers and payees), said in the omitted list. The theme in figures (the cover section) opens the numbers
# pages; the dark cover still reads its tiles (files.cover_page finds the section by its id)
SECTIONS = (G.makes, G.making, G.types, G.costs, G.why, G.earns, G.words, G.questions, overview.cover, G.money_said, G.lanes,
            G.numbers, G.industry_figures, stories.claims, G.drivers, G.rules)


# a guide whose primer holds none of the explainer (kept before PRIMER_VERSION 4, or none at all): the numbers lead, as before guide201
PLAIN_SECTIONS = (overview.cover, G.money_flow, G.lanes, G.earns, G.numbers, G.costs, stories.claims, G.drivers, G.rules, G.industry_figures,
                  G.questions, G.words)


def explains(ctx: Ctx) -> bool:
    p = ctx.primer or {}
    return bool(p.get("makes") or p.get("making") or p.get("types"))


def build(model: ThemeModel, primer: dict | None = None, about: dict | None = None, ctx: Ctx | None = None) -> DocSpec:
    """`primer`: the stored primer (v1's kept shape or a v2 answer), checked here (narrative/primer.validate)."""
    ctx = ctx or ctx_for(model, "guide", about, None, primer)
    ctx.kind = "guide"
    return assemble(ctx, SECTIONS if explains(ctx) else PLAIN_SECTIONS)
