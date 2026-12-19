"""F: the opening sections: cover (KPI tiles and the value-chain flow), how to read, findings (insights, and the questions they raise)."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from ...narrative import text as T
from .. import spec as S
from .base import Ctx, count_spans, shown_layers, theme_margin_key, usable


def _tile(ctx: Ctx, ref: str, lab: str, sub: list[dict] | None = None, series_id: str = "") -> dict | None:
    if not usable(ctx, ref):
        return None
    s = ctx.model.series.get(series_id) if series_id else None
    return {"label": lab, "value": S.ref_cell(ctx.model, ref), "sub": sub or [],
            "series": [p.value for p in (s.points if s else []) if p.value is not None]}


def kpi_tiles(ctx: Ctx, scope: str = "theme") -> list[dict]:
    m = "theme" if scope == "theme" else scope
    lender = f"{m}:nii_assets:median" in ctx.model.aggregates and not usable(ctx, f"{m}:ebitda:median")
    if scope == "theme":           # round 4: the cover's margin is the one the parts are charted on (private banks' cover printed the
        lender = theme_margin_key(ctx) == "roa"      # EBITDA margin of the one bank that files one, 34.5%, as the theme's median)
    tiles = [
        _tile(ctx, f"{m}:members:count", "Companies counted"),
        _tile(ctx, f"{m}:revenue:sum", "Revenue, latest year", count_spans(ctx, f"{m}:revenue:sum#n", "company", "companies")
              if usable(ctx, f"{m}:revenue:sum") else None),
        _tile(ctx, f"{m}:cap:sum", "Market value", count_spans(ctx, f"{m}:cap:sum#n", "company", "companies")
              if usable(ctx, f"{m}:cap:sum") else None),
        (_tile(ctx, f"{m}:roa:median", "Median return on assets") if lender else
         _tile(ctx, f"{m}:ebitda:median", "Median EBITDA margin", None, f"{m}:ebitda:series")),
        _tile(ctx, f"{m}:pe:median", "Median P/E"),
    ]
    return [t for t in tiles if t]


def stages(ctx: Ctx) -> list[dict]:
    """The value chain's stages: each layer shown, its words (layer text) and its count."""
    out = []
    for x in shown_layers(ctx):
        lid = x.def_.id
        sub = count_spans(ctx, f"layer:{lid}:members:count", "company counted", "companies counted")
        if x.adjacent:
            sub += [{"text": ", "}] + count_spans(ctx, f"model:listed:{lid}", "listed", "listed")
        out.append({"key": lid, "name": x.def_.name, "text": S.text_cell(ctx.layer_text.get(lid, "")), "sub": sub})
    return out


SPARK_MIN = 2            # points a tile's series needs for its line to be drawn (viz/tiles.py)


def tiles_caption(ctx: Ctx, tiles: list[dict]) -> str:
    """polish171 (live private banks: "the line under a margin..." under tiles with no line): the cover tiles' caption says only what is
    drawn: the line under a margin only when a tile has one."""
    words = "Each tile is one figure of the companies counted"
    if any(len([v for v in t.get("series") or [] if v is not None]) >= SPARK_MIN for t in tiles):
        words += "; the line under a margin is the same companies' margin over the years"
    return words + "."


def findings_caption(ctx: Ctx) -> str:
    """The findings' caption; polish171: when some parts named with the theme have no company counted, it says where they are (the cover's
    headline counts only the parts with companies, so the others are said here, never in the headline)."""
    from .. import refs
    words = "Each finding compares like with like: companies within one part, or parts of one line of business."
    if refs.value(ctx.model, "model:layers") != refs.value(ctx.model, "model:layers:counted"):
        words += " Parts with no company counted are on the value chain's page."
    return words


def cover(ctx: Ctx) -> DocSection | None:
    """The opening page (design round 1): the theme in figures and what the figures show, under the theme's headline. The value chain has
    its own page (it was drawn here and again on that page); the dates are in every page's source line."""
    m = ctx.model
    tiles = kpi_tiles(ctx)
    if not tiles:
        ctx.omit("cover", "the model has no counted member")
        return None
    blocks = [S.visual("kpi_tiles", "cover_tiles", "The theme in figures", {"tiles": tiles}, tiles_caption(ctx, tiles), min_h=1.6)]
    facts = finding_items(ctx)
    if facts:
        blocks.append(S.visual("icons", "findings", "What the figures show", {"items": facts, "cols": 2, "fallback": True},
                               findings_caption(ctx), priority=2, min_h=2.0))
    # the dates are said at the foot of every page, in the source line (gates/layout.source_line), from the document header's cells
    return S.section("cover", "cover", m.header.name, H.for_section("cover", m), blocks)


def _legend() -> list[tuple[str, str]]:
    """The marks used in this document: who is counted, the states printed for a value and figures/marks' marks (one table, f4 round 2)."""
    from ...figures import marks
    return ([("Counted", "A confirmed member of the theme at high or medium confidence: in every total, median and series."),
             ("Listed", "A company named with a part but not counted: adjacent, a supplier, under review, or under the size floor.")]
            + [(t, S.sentence(m)) for t, m in marks.STATES] + [(g, S.sentence(m)) for g, m in marks.MARKS.values()])


LEGEND = _legend()


def how_to_read(ctx: Ctx) -> DocSection:
    items = [{"badge": b, "title": S.text_cell(b), "text": S.text_cell(t)} for b, t in LEGEND]
    blocks = [S.visual("icons", "legend", "Marks used in this document", {"items": items, "cols": 4},
                       "Each mark beside a figure says what kind of figure it is.", min_h=2.0)]
    blocks.append(S.words("how_counted", [{"text": "Every total, median and count is worked out once, from the companies counted, and printed the "
                                                   "same way on the page, in the deck and in the guide."}]))
    return S.section("how_to_read", "how_to_read", "How to read this document", H.for_section("how_to_read", ctx.model), blocks)


def _insight_item(ctx: Ctx, ins) -> dict | None:
    spans = T.fill(ins.text, ctx.model)
    if not spans:
        return None
    from ...narrative.headlines import thin
    if thin(ctx.model, spans):           # design round 3 (D8): a finding never generalises from a few of the companies
        return None
    # design round 1: no decorative mark; a question keeps its "?" (it says what the line is)
    return {"key": ins.id, "badge": "?" if ins.question else "", "kind": ins.kind, "family": ins.family, "text": spans}


FINDINGS = 6
QUESTIONS = 1        # the first question the figures raise, under the tailwinds and risks (more ran past the page)


def finding_items(ctx: Ctx) -> list[dict]:
    return [i for i in (_insight_item(ctx, x) for x in ctx.insights if not x.question) if i][:FINDINGS]


def question_items(ctx: Ctx) -> list[dict]:
    return [i for i in (_insight_item(ctx, x) for x in ctx.insights if x.question) if i][:QUESTIONS]


def findings(ctx: Ctx) -> DocSection | None:
    """(design round 1: the findings are on the cover and the questions with the tailwinds and risks; kept for a document that wants them
    as a page of their own)"""
    facts, asks = finding_items(ctx), question_items(ctx)
    if not facts and not asks:
        ctx.omit("findings", "the figures give no ranking or question")
        return None
    blocks = []
    if facts:
        blocks.append(S.visual("icons", "findings", "What the figures show", {"items": facts, "cols": 2, "fallback": True},
                               "Each finding compares like with like: companies within one part, or parts of one line of business.", min_h=2.4))
    if asks:
        blocks.append(S.visual("icons", "questions_raised", "Questions the figures raise", {"items": asks, "cols": 2},
                               "Each question comes from a figure that stands out; the figures do not answer it.", priority=2, min_h=1.6))
    return S.section("findings", "findings", "Findings", H.for_section("findings", ctx.model), blocks)
