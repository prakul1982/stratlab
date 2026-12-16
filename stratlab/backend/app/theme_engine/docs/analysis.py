"""F: the analysis deck's DocSpec (plan release 2: cover, how to read, findings, value chain, each layer, sector lens, economics, size and
valuation, quarter, balance sheet, price, ownership, tailwinds and risks, events, appendix). Pure in the model and the stored words handed
in; layout is builder A's (layout/paginate), mapping is builder C's."""
from __future__ import annotations

from ..contracts import DocSpec, ThemeModel
from .sections import appendix, chain, depth, figures, lens, overview, rollup, stories
from .sections.base import Ctx, assemble, ctx_for

# design round 1: the findings open the deck on the cover (the how-to-read legend is in the appendix, the questions with the tailwinds and
# risks); the pages are ordered so that no two in a row lead with the same kind of picture (bars, dots, bars, a line, events, dots, ...).
# Round 2: depth pages (how the money moves, five years of revenue and margin, the parts side by side, who grows and who earns, and the
# largest companies a page each, as many as bring the body to about TARGET_BODY pages).
TARGET_BODY = 24


def _profiles(ctx: Ctx):
    return depth.profiles(ctx, getattr(ctx, "profile_n", depth.PROFILE_MIN))


SECTIONS = (overview.cover, chain.value_chain, depth.money, chain.layers, depth.trend_revenue, depth.scorecard, figures.economics, depth.bridge,
            depth.trend_margin, depth.growth_margin, lens.sector_lens, depth.family_kpis, figures.size_valuation, figures.balance, lens.quarter, stories.events,
            figures.price, figures.ownership, _profiles, rollup.carriers, rollup.member_trends, stories.claims, appendix.appendix)
# cdeck4a (company plan 5.4, additive): rollup.carriers and rollup.member_trends draw only in the admin variant (model/rollup.documents,
# COMPANY_FLAGS_AUDIENCE); for every document as served they return None and say nothing, so the served decks are as before


def body_estimate(spec: DocSpec) -> int:
    """About how many body pages a document's sections take: a page a section, the sector lens a page a picture that opens one."""
    n = 0
    for s in spec.sections:
        if s.kind == "appendix":
            continue
        n += 1 + sum(1 for b in s.blocks[1:] if b.visual and b.meta.get("headline_spans"))
    return n


def profile_count(ctx: Ctx) -> int:
    """The largest companies a page each: as many as bring the body to TARGET_BODY pages, from PROFILE_MIN to PROFILE_MAX."""
    probe = Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, [], ctx.lines)
    probe.profile_n = 0
    est = body_estimate(assemble(probe, SECTIONS))
    return max(depth.PROFILE_MIN, min(depth.PROFILE_MAX, TARGET_BODY - est))


def build(model: ThemeModel, about: dict | None = None, ai_blurbs: dict | None = None, ctx: Ctx | None = None) -> DocSpec:
    ctx = ctx or ctx_for(model, "analysis", about, ai_blurbs)
    ctx.kind = "analysis"
    ctx.profile_n = profile_count(ctx)
    return assemble(ctx, SECTIONS)
