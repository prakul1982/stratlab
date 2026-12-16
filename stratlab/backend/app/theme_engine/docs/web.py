"""F: the web page's DocSpec: the analysis sections (plan release 2: "Web: the analysis sections"), from the same builders, so every
shared id prints the same string on the page as in the deck (P1). Live prices and news stay live blocks of the page (builder C), labelled
as such; nothing here is live."""
from __future__ import annotations

from ..contracts import DocSpec, ThemeModel
from . import analysis
from .sections.base import Ctx, assemble, ctx_for


def build(model: ThemeModel, about: dict | None = None, ai_blurbs: dict | None = None, ctx: Ctx | None = None) -> DocSpec:
    ctx = ctx or ctx_for(model, "web", about, ai_blurbs)
    ctx.kind = "web"
    ctx.profile_n = analysis.profile_count(ctx)
    return assemble(ctx, analysis.SECTIONS)


def all_three(model: ThemeModel, about: dict | None = None, ai_blurbs: dict | None = None, primer: dict | None = None) -> dict[str, DocSpec]:
    """{"analysis", "guide", "web"} from one model and one set of narrative inputs (stages D and E run once)."""
    from . import guide
    base = ctx_for(model, "analysis", about, ai_blurbs, primer)

    def fresh(kind):
        return Ctx(model, kind, base.blurbs, base.layer_text, base.insights, base.primer, [], base.lines)
    return {"analysis": analysis.build(model, ctx=fresh("analysis")), "guide": guide.build(model, ctx=fresh("guide")),
            "web": build(model, ctx=fresh("web"))}
