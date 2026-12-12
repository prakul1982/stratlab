"""F: the analysis deck's DocSpec (plan release 2: cover, how to read, findings, value chain, each layer, sector lens, economics, size and
valuation, quarter, balance sheet, price, ownership, tailwinds and risks, events, appendix). Pure in the model and the stored words handed
in; layout is builder A's (layout/paginate), mapping is builder C's."""
from __future__ import annotations

from ..contracts import DocSpec, ThemeModel
from .sections import appendix, chain, figures, lens, overview, stories
from .sections.base import Ctx, assemble, ctx_for

SECTIONS = (overview.cover, overview.how_to_read, overview.findings, chain.value_chain, chain.layers, lens.sector_lens, figures.economics,
            figures.size_valuation, lens.quarter, figures.balance, figures.price, figures.ownership, stories.claims, stories.events,
            appendix.appendix)


def build(model: ThemeModel, about: dict | None = None, ai_blurbs: dict | None = None, ctx: Ctx | None = None) -> DocSpec:
    ctx = ctx or ctx_for(model, "analysis", about, ai_blurbs)
    ctx.kind = "analysis"
    return assemble(ctx, SECTIONS)
