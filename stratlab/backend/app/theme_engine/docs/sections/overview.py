"""F: the opening sections: cover (KPI tiles and the value-chain flow), how to read, findings (insights, and the questions they raise)."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from ...narrative import text as T
from .. import refs
from .. import spec as S
from .base import Ctx, count_spans, theme_margin_key, usable


def _tile(ctx: Ctx, ref: str, lab: str, sub: list[dict] | None = None, series_id: str = "") -> dict | None:
    if not usable(ctx, ref):
        return None
    s = ctx.model.series.get(series_id) if series_id else None
    return {"label": lab, "value": S.ref_cell(ctx.model, ref), "sub": sub or [],
            "series": [p.value for p in (s.points if s else []) if p.value is not None]}


def of_spans(ctx: Ctx, ref: str, whole: str) -> list[dict]:
    """rel225 (the live Biotech page: "Median EBITDA margin 9.5%", of 141 of its 526 companies, the loss-makers left out with nothing said): under a
    median, how many companies it is of, "141 of 526 companies", whenever it is not of every company counted."""
    n, of = refs.value(ctx.model, f"{ref}#n"), refs.value(ctx.model, whole) if whole in ctx.model.aggregates else None
    if not isinstance(n, (int, float)) or not isinstance(of, (int, float)) or n >= of:
        return []
    return [S.ref_cell(ctx.model, f"{ref}#n"), {"text": " of "}, S.ref_cell(ctx.model, whole), {"text": " companies"}]


def abroad_spans(ctx: Ctx) -> list[dict]:
    """How many of the companies counted file with the SEC as foreign companies, under their count ("14 foreign filers"); [] when none does. ov r26 (US
    Railroads: "2 based abroad" with Canadian Pacific Kansas City and Canadian National among the counted): the form a company files is what is known, never
    where it is based: a company of Calgary or Dublin can file as an American one does."""
    n = len(refs.abroad_counted(ctx.model))
    return [S.ref_cell(ctx.model, "model:abroad"), {"text": " foreign filers" if n > 1 else " foreign filer"}] if n else []


def kpi_tiles(ctx: Ctx, scope: str = "theme") -> list[dict]:
    m = "theme" if scope == "theme" else scope
    lender = f"{m}:nii_assets:median" in ctx.model.aggregates and not usable(ctx, f"{m}:ebitda:median")
    if scope == "theme":           # round 4: the cover's margin is the one the parts are charted on (private banks' cover printed the
        lender = theme_margin_key(ctx) == "roa"      # EBITDA margin of the one bank that files one, 34.5%, as the theme's median)
    of = lambda k: of_spans(ctx, f"{m}:{k}:median", f"{m}:members:count") if usable(ctx, f"{m}:{k}:median") else None      # noqa: E731
    tiles = [
        _tile(ctx, f"{m}:members:count", "Companies counted", abroad_spans(ctx) if scope == "theme" else None),
        _tile(ctx, f"{m}:revenue:sum", "Revenue, latest year", count_spans(ctx, f"{m}:revenue:sum#n", "company", "companies")
              if usable(ctx, f"{m}:revenue:sum") else None),
        _tile(ctx, f"{m}:cap:sum", "Market value", count_spans(ctx, f"{m}:cap:sum#n", "company", "companies")
              if usable(ctx, f"{m}:cap:sum") else None),
        (_tile(ctx, f"{m}:roa:median", "Median return on assets", of("roa")) if lender else
         # ov r1 (Renewable energy: a line falling to 33.5% under "Median EBITDA margin 31.7%"): the stored line is the companies' margin
         # together, another measure than the median, so no line stands under the median
         _tile(ctx, f"{m}:ebitda:median", "Median EBITDA margin", of("ebitda"))),
        _tile(ctx, f"{m}:pe:median", "Median P/E", of("pe")),
    ]
    return [t for t in tiles if t]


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
    words = "Each finding compares like with like: companies within one part, or parts of one line of business."
    if refs.value(ctx.model, "model:layers") != refs.value(ctx.model, "model:layers:counted"):
        words += " Parts with no company counted are on the value chain's page."
    return words


NOT_COUNTED_NAMES = 5           # the largest companies of each reason named on the first screen; the rest by number, all by name in the appendix
ABROAD, PART = "listed in the US but based abroad", "part of the theme by one of its"


def left_out_kind(d) -> str:
    """Why an adjacent company is listed and not counted, as one of the kinds a reader is told of: ABROAD, PART or ""."""
    return next((k for r in d.reasons for k in (ABROAD, PART) if str(r).startswith(k)), "")


def not_counted(ctx: Ctx) -> list[dict]:
    """rel225 (the first screen of the live Semiconductors page never said that TSMC, ASML and Arm are in no total; the Paper page never named ITC,
    whose paperboards are one of its four segments): the largest companies named with the theme and not counted, with the reason, largest first by
    market value: those based abroad that file nothing with the SEC (the others are counted), then those with a part of their business in it. [] when there are none."""
    from .base import by_cap
    m = ctx.model
    kinds: dict[str, list[str]] = {}
    for x in m.layers:
        for s in x.adjacent:
            k = left_out_kind(m.companies[s].decision)
            if k and s not in kinds.get(k, []):
                kinds.setdefault(k, []).append(s)
    spans: list[dict] = []
    for k in (ABROAD, PART):
        syms = by_cap(ctx, kinds.get(k) or [])
        if not syms:
            continue
        shown = syms[:NOT_COUNTED_NAMES]
        spans.append({"text": (" " if spans else "") + ("Based abroad, with no annual report at the SEC" if k == ABROAD else "With only a part of the business in this theme")
                      + ", so in no total, median or chart here: "})
        for i, s in enumerate(shown):
            spans += ([{"text": " and " if i == len(shown) - 1 and len(syms) == len(shown) else ", "}] if i else []) + [S.name_cell(m, s)]
            if k == PART:
                seg = next(str(r).split("“", 1)[1].split("”", 1)[0] for r in m.companies[s].decision.reasons if str(r).startswith(PART))
                spans.append({"text": f" (its segment “{seg}”)"})
        spans.append({"text": " and others." if len(syms) > len(shown) else "."})
    return spans


def cover(ctx: Ctx) -> DocSection | None:
    """The opening page (design round 1): the theme in figures and what the figures show, under the theme's headline. The value chain has
    its own page (it was drawn here and again on that page); the dates are in every page's source line."""
    m = ctx.model
    tiles = kpi_tiles(ctx)
    if not tiles:
        ctx.omit("cover", "the model has no counted member")
        return None
    from . import pictures as P
    if (got := P.value_map(ctx, tiles)) is not None:
        # deck241: the map of who is worth what; the figures of the old tiles are the dark cover's, and each finding goes beside the page
        # it is about (pictures.place_findings, once the sections are known)
        ctx.findings_moved, ctx.mapped = finding_items(ctx), True
        return S.section("cover", "cover", "Where the value sits", got[0], [got[1]])
    meta = {"tiles": tiles, **({"groups": g} if ctx.kind != "web" and (g := P.streets(ctx)) else {})}         # the dark cover's city (viz/bold.skyline)
    blocks = [S.visual("kpi_tiles", "cover_tiles", "The theme in figures", meta, tiles_caption(ctx, tiles), min_h=1.6)]
    facts = finding_items(ctx)
    if facts:
        blocks.append(S.visual("icons", "findings", "What the figures show", {"items": facts, "cols": 2, "fallback": True},
                               findings_caption(ctx), priority=2, min_h=2.0))
    if ctx.kind == "web" and (left := not_counted(ctx)):
        blocks.append(S.words("not_counted", left, title="Named with the theme, not counted", priority=2))
    # the dates are said at the foot of every page, in the source line (gates/layout.source_line), from the document header's cells
    return S.section("cover", "cover", m.header.name, H.for_section("cover", m), blocks)


def _legend() -> list[tuple[str, str]]:
    """The marks used in this document: who is counted, the states printed for a value and figures/marks' marks (one table, f4 round 2)."""
    from ...figures import marks
    return ([("Counted", "A confirmed member of the theme at high or medium confidence: in every total, median and series."),
             ("Listed", "A company named with a part but not counted: adjacent, a supplier, under review, or under the size floor.")]
            + [(t, S.sentence(m)) for t, m in marks.STATES] + [(g, S.sentence(m)) for g, m in marks.MARKS.values()])


LEGEND = _legend()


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
