"""F: the guide's own sections ("How the industry works"): the money-flow map (any to any), the lanes of the value chain, how each part
earns (the primer's steps and products), the numbers that matter (the lens of the theme's dominant family by revenue, C6), costs, drivers,
the rules in force on the document's day, the industry in figures, questions and the glossary. The primer's words are AI words (N1 applies:
none states a figure); every figure is the model's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, by_cap, count_spans, shown_layers
from .chain import value_chain
from .figures import economics
from .lens import family_name, lens_tiles, seasonality_items
from .overview import _insight_item, kpi_tiles

LARGEST = 3


def _no_primer(ctx: Ctx, kind: str, what: str) -> None:
    ctx.omit(kind, f"no industry primer is stored with {what}" if ctx.primer else "no industry primer is stored for this theme")


def money_flow(ctx: Ctx) -> DocSection | None:
    mf = (ctx.primer or {}).get("money_flow")
    if not mf:
        _no_primer(ctx, "money_flow", "a money flow")
        return None
    items = [{"title": S.text_cell(a["name"], ai=True), "text": S.text_cell(a.get("role") or "", ai=True)} for a in mf["actors"]]
    flows = [{"a": f["from"], "b": f["to"], "text": S.text_cell(f["for"], ai=True)} for f in mf["flows"]]
    blocks = [S.visual("money_flow", "money_flow", "Who pays whom", {"items": items, "flows": flows, "any_to_any": mf.get("any_to_any", False)},
                       "Each arrow is money paid, from the payer to the one paid, and what it pays for; the first box is the industry's own "
                       "companies.", min_h=3.6)]
    return S.section("money_flow", "money_flow", "How the money moves", H.for_section("money_flow", ctx.model), blocks)


def lanes(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    lanes_ = []
    for x in shown_layers(ctx):
        top = by_cap(ctx, x.members or x.adjacent)[:LARGEST]
        lanes_.append({"key": x.def_.id, "name": x.def_.name, "text": S.text_cell(ctx.layer_text.get(x.def_.id, "")),
                       "items": [S.name_cell(m, s) for s in top],
                       "sub": count_spans(ctx, f"layer:{x.def_.id}:members:count", "company counted", "companies counted")})
    if not lanes_:
        ctx.omit("lanes", "the model has no layer with a member")
        return None
    blocks = [S.visual("lanes", "lanes", "The parts and their largest companies", {"lanes": lanes_},
                       "Each lane is one part of the industry: what it does, and its largest companies by market value.", min_h=3.0)]
    return S.section("lanes", "lanes", "The parts of the industry", H.for_section("lanes", m), blocks)


def earns(ctx: Ctx) -> DocSection | None:
    parts = (ctx.primer or {}).get("parts") or {}
    products = (ctx.primer or {}).get("products") or []
    nodes = []
    for x in shown_layers(ctx):
        p = parts.get(x.def_.id) or {}
        steps = [{"title": S.text_cell(s["title"], ai=True), "text": S.text_cell(s["text"], ai=True)} for s in p.get("steps") or []]
        prods = [{"title": S.text_cell(q["product"], ai=True), "text": S.text_cell(q.get("line") or "", ai=True)} for q in products
                 if q["layer"] == x.def_.id]
        if steps or prods:
            nodes.append({"key": x.def_.id, "name": x.def_.name, "what": S.text_cell(p.get("what") or ctx.layer_text.get(x.def_.id, ""),
                                                                                     ai=bool(p.get("what"))),
                          "steps": steps, "products": prods})
    if not nodes:
        _no_primer(ctx, "earns", "steps for any part")
        return None
    blocks = [S.visual("nodes", "earns", "How each part earns", {"parts": nodes},
                       "Each row is one part: the steps by which it earns, in order, and what it sells.", min_h=3.0)]
    return S.section("earns", "earns", "How each part earns", H.for_section("earns", ctx.model), blocks)


def numbers(ctx: Ctx) -> DocSection | None:
    """The numbers that matter: the dominant family's measures (by revenue, C6), its seasonality, and the primer's own measures (words
    only; a measure that is a stored figure says so)."""
    m = ctx.model
    tiles = lens_tiles(ctx)
    season = seasonality_items(ctx)
    kpis = (ctx.primer or {}).get("kpis") or []
    if not tiles and not season and not kpis:
        ctx.omit("numbers", "neither the model nor the primer holds the business's own measures")
        return None
    blocks = []
    fam = family_name(m.lens.family)
    if tiles:
        blocks.append(S.visual("kpi_tiles", "numbers_tiles", f"{fam or 'The business'}: the measures that matter", {"tiles": tiles,
                                                                                                                  "family": m.lens.family},
                               "Each tile is a median of the companies counted, or the share the largest hold.", span=6 if season else 12))
    if season:
        blocks.append(S.visual("seasonality", "numbers_season", "The year's seasons", {"quarters": season,
                                                                                     "n": S.ref_cell(m, "lens:seasonality:n")},
                               "Each column is a calendar quarter's share of a year's revenue, the median company.", span=6 if tiles else 12,
                               priority=1 if not tiles else 2))
    if kpis:
        items = [{"title": S.text_cell(k["name"], ai=True), "text": S.text_cell(k["means"], ai=True),
                  **({"how": S.text_cell(k["how"], ai=True)} if k.get("how") else {})} for k in kpis]
        if not blocks:
            blocks.append(S.visual("icons", "numbers_kpis", "The industry's own measures", {"items": items, "cols": 2},
                                   "Each card is a measure the industry is read by, in words."))
        else:
            blocks.append(S.visual("icons", "numbers_kpis", "The industry's own measures", {"items": items, "cols": 2},
                                   "Each card is a measure the industry is read by, in words.", priority=3))
    segs = (ctx.primer or {}).get("segments") or []
    if segs:
        blocks.append(S.table("segments", "The industry's usual segments", [S.col("name", "Segment"), S.col("means", "What it is")],
                              [S.row(f"seg:{i}", {"name": S.text_cell(s["name"], ai=True), "means": S.text_cell(s["means"], ai=True)})
                               for i, s in enumerate(segs)], priority=4))
    sec = S.section("numbers", "numbers", "The numbers that matter", H.for_section("numbers", m), blocks)
    return sec


def _cards(ctx: Ctx, kind: str, title: str, key: str, how: str) -> DocSection | None:
    xs = (ctx.primer or {}).get(key) or []
    if not xs:
        _no_primer(ctx, kind, key)
        return None
    items = [{"title": S.text_cell(x["title"], ai=True), "text": S.text_cell(x["text"], ai=True),
              **({"badge": x["kind"][:1].upper()} if x.get("kind") else {})} for x in xs]
    blocks = [S.visual("icons", kind, title, {"items": items, "cols": 2 if len(items) <= 4 else 3}, how)]
    return S.section(kind, kind, title, H.for_section(kind, ctx.model), blocks)


def costs(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "costs", "Where the money goes", "costs", "Each card is one of a typical company's main costs, the largest first.")


def drivers(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "drivers", "What moves the industry", "drivers", "Each card is one thing that moves the industry, in general.")


def rules(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "rules", "Regulators and rules", "rules", "Each card is a regulator, law or rule in force on the document's day.")


def industry_figures(ctx: Ctx) -> DocSection | None:
    tiles = kpi_tiles(ctx)
    if not tiles:
        ctx.omit("industry_figures", "the model has no counted member")
        return None
    blocks = [S.visual("kpi_tiles", "industry_tiles", "The industry in figures", {"tiles": tiles},
                       "Each tile is one figure of the companies counted.", min_h=1.6)]
    vc = value_chain(Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, []))
    if vc:
        blocks += [b.model_copy(update={"priority": b.priority + 1}) for b in vc.blocks if b.kind == "table"]
    ec = economics(Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, []))
    if ec:
        blocks += [b.model_copy(update={"id": "industry_" + b.id, "meta": {**b.meta, "table": "industry_" + b.meta["table"]} if b.meta.get("table")
                                        else b.meta, "priority": b.priority + 1})
                   for b in ec.blocks if b.kind in ("layer_bars", "table")]
    return S.section("industry_figures", "industry_figures", "The industry in figures", H.for_section("industry_figures", ctx.model), blocks)


def questions(ctx: Ctx) -> DocSection | None:
    qs = [{"key": f"primer:{i}", "badge": "?", "text": [S.text_cell(q, ai=True)]} for i, q in enumerate((ctx.primer or {}).get("questions") or [])]
    qs += [i for i in (_insight_item(ctx, x) for x in ctx.insights if x.question) if i]
    if not qs:
        ctx.omit("questions", "neither the primer nor the figures raise a question")
        return None
    blocks = [S.visual("icons", "questions", "Questions to ask", {"items": qs[:8], "cols": 2},
                       "Questions that help read a company of this industry; those from the figures name the figure that raises them.")]
    return S.section("questions", "questions", "Questions to ask", H.for_section("questions", ctx.model), blocks)


def glossary(ctx: Ctx) -> DocSection | None:
    gs = (ctx.primer or {}).get("glossary") or []
    if not gs:
        _no_primer(ctx, "glossary", "a glossary")
        return None
    items = [{"title": S.text_cell(g["term"], ai=True), "text": S.text_cell(g["means"], ai=True)} for g in gs]
    blocks = [S.visual("icons", "glossary", "The industry's own words", {"items": items, "cols": 3}, "Each card is one word and what it means.")]
    return S.section("glossary", "glossary", "Glossary", H.for_section("glossary", ctx.model), blocks)


__all__ = ["money_flow", "lanes", "earns", "numbers", "costs", "drivers", "rules", "industry_figures", "questions", "glossary"]
