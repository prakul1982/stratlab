"""F: the guide's own sections ("How the industry works"): the money-flow map (any to any), the lanes of the value chain, how each part
earns (the primer's steps and products), the numbers that matter (the lens of the theme's dominant family by revenue, C6), costs, drivers,
the rules in force on the document's day, the industry in figures, questions and the glossary. The primer's words are AI words (N1 applies:
none states a figure); every figure is the model's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, by_cap, count_spans, raw, shown_layers, usable
from .figures import economics
from .lens import family_name, kpi_table, seasonality_items, segment_blocks, tiles_block
from .overview import _insight_item, kpi_tiles  # noqa: F401

LARGEST = 3


def primer_headline(lead: str, words: str, tail: str = "") -> list[dict]:
    """A guide page's finding from the primer's own words (design round 1: a title says something, not "Costs"): `lead`, the primer's
    words (AI words: N1 applies, no figure), `tail`."""
    out = [{"text": lead}] if lead else []
    out.append({"text": str(words).strip().rstrip("."), "ai": True})
    if tail:
        out.append({"text": tail})
    return out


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
    a = mf["actors"]
    head = (primer_headline("Money flows to ", a[0]["name"], ", from those it serves, and on to those that serve it") if a
            else H.for_section("money_flow", ctx.model))
    return S.section("money_flow", "money_flow", "How the money moves", head, blocks)


def lanes(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    from .chain import OWN_MAX
    lanes_ = []
    counted_ = [x for x in shown_layers(ctx) if x.members]
    most = OWN_MAX if len(counted_) <= OWN_MAX else OWN_MAX - 1          # the last lane names the smaller parts
    big = {x.def_.id for x in sorted(counted_, key=lambda x: -(raw(ctx, f"layer:{x.def_.id}:revenue:sum") or 0.0))[:most]}
    rest = [x for x in counted_ if x.def_.id not in big]
    for x in [x for x in counted_ if x.def_.id in big]:     # design round 1: the largest parts with a company counted (the others a line)
        top = by_cap(ctx, x.members or x.adjacent)[:LARGEST]
        lanes_.append({"key": x.def_.id, "name": x.def_.name, "text": S.text_cell(ctx.layer_text.get(x.def_.id, "")),
                       "items": [S.name_cell(m, s) for s in top],
                       "sub": count_spans(ctx, f"layer:{x.def_.id}:members:count", "company counted", "companies counted")})
    if rest:                # the smaller parts as one last lane: each named, with its count
        lanes_.append({"key": "rest", "name": "The smaller parts", "text": S.text_cell(""),
                       "items": [[S.layer_cell(m, x.def_.id), {"text": " ("}] + count_spans(ctx, f"layer:{x.def_.id}:members:count", "company",
                                                                                            "companies") + [{"text": ")"}] for x in rest],
                       "sub": []})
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
    first = nodes[0]
    step = (first["steps"] or [{}])[0].get("title") if first["steps"] else None
    head = ([S.layer_cell(ctx.model, first["key"]), {"text": " earns first by "}] + [dict(step, ai=True) if isinstance(step, dict) else
                                                                                    {"text": str(step), "ai": True}]
            if step else H.for_section("earns", ctx.model))
    return S.section("earns", "earns", "How each part earns", head, blocks)


def numbers(ctx: Ctx) -> list[DocSection] | None:
    """The numbers that matter: the dominant family's lens (by revenue, C6), the same pages as the sector lens of the deck and the page
    (design round 1: one message a page, no "continued"): its measures, its segment mix and who sells what, its seasons; then the primer's
    own measures and segments (words only) on a page of their own when the primer has them."""
    from .lens import NUMBERS_IDS, sector_lens
    m = ctx.model
    secs = sector_lens(ctx, NUMBERS_IDS, "The numbers that matter") or []
    from .lens import kpi_rows
    rows = kpi_rows(ctx)
    if rows:                 # design round 1: what each measure means, with its median or "not disclosed" (it ran to the appendix)
        items = []
        for k in rows:
            ok = k["status"] == "populated" and usable(ctx, k["ref"])
            items.append({"key": k["id"], "title": S.text_cell(k["name"]), "text": S.text_cell(k["definition"]),
                          "sub": [{"text": "Median "}, S.ref_cell(m, k["ref"])] if ok else [{"text": "Not disclosed by any company counted"}]})
        secs.append(S.section("numbers_means", "numbers", "The numbers that matter", H.headline("lens_means", m),
                              [S.visual("icons", "numbers_means", "What each measure means", {"items": items, "cols": 3},
                                        "Each card is one measure the business is read by: what it is, and the median of the companies "
                                        "counted that disclose it.")]))
    kpis = (ctx.primer or {}).get("kpis") or []
    segs = (ctx.primer or {}).get("segments") or []
    if kpis:
        items = [{"title": S.text_cell(k["name"], ai=True), "text": S.text_cell(k["means"], ai=True),
                  **({"how": S.text_cell(k["how"], ai=True)} if k.get("how") else {})} for k in kpis]
        blocks = [S.visual("icons", "numbers_kpis", "The industry's own measures", {"items": items, "cols": 2},
                           "Each card is a measure the industry is read by, in words.")]
        if segs:
            blocks.append(S.table("segments", "The industry's usual segments", [S.col("name", "Segment"), S.col("means", "What it is")],
                                  [S.row(f"seg:{i}", {"name": S.text_cell(x["name"], ai=True), "means": S.text_cell(x["means"], ai=True)})
                                   for i, x in enumerate(segs)], priority=4))
        secs.append(S.section("numbers_words", "numbers", "The numbers that matter", H.for_section("numbers", m), blocks))
    if not secs:
        ctx.omit("numbers", "neither the model nor the primer holds the business's own measures")
        return None
    return secs


def _cards(ctx: Ctx, kind: str, title: str, key: str, how: str) -> DocSection | None:
    xs = (ctx.primer or {}).get(key) or []
    if not xs:
        _no_primer(ctx, kind, key)
        return None
    items = [{"title": S.text_cell(x["title"], ai=True), "text": S.text_cell(x["text"], ai=True),
              **({"badge": x["kind"][:1].upper()} if x.get("kind") else {})} for x in xs]
    blocks = [S.visual("icons", kind, title, {"items": items, "cols": 2 if len(items) <= 4 else 3}, how)]
    lead, tail = CARD_HEADS.get(kind, ("", ""))
    head = primer_headline(lead, xs[0]["title"], tail) if lead or tail else H.for_section(kind, ctx.model)
    return S.section(kind, kind, title, head, blocks)


CARD_HEADS = {"costs": ("A typical company's largest cost is ", ", of the costs listed here"),
              "drivers": ("What moves the industry most: ", ""),
              "rules": ("The first rule a company of this industry answers to: ", "")}


def costs(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "costs", "Where the money goes", "costs", "Each card is one of a typical company's main costs, the largest first.")


def drivers(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "drivers", "What moves the industry", "drivers", "Each card is one thing that moves the industry, in general.")


def rules(ctx: Ctx) -> DocSection | None:
    return _cards(ctx, "rules", "Regulators and rules", "rules", "Each card is a regulator, law or rule in force on the document's day.")


def industry_figures(ctx: Ctx) -> DocSection | None:
    # design round 1: the cover's tiles are not repeated here; the parts' margins lead, with each part's size under them
    if not kpi_tiles(ctx):
        ctx.omit("industry_figures", "the model has no counted member")
        return None
    blocks = []
    ec = economics(Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, []))
    from .figures import _span
    if ec:
        blocks += [b.model_copy(update={"id": "industry_" + b.id, "meta": {k: v for k, v in b.meta.items() if k != "table"}, "priority": 1,
                                        "span": _span(ctx)})
                   for b in ec.blocks if b.kind == "layer_bars"]
    from .chain import chain_table
    if (t := chain_table(ctx, compact=_span(ctx) == 6)) is not None:
        blocks.append(t.model_copy(update={"priority": 2, "span": _span(ctx)}))
    if not blocks:
        ctx.omit("industry_figures", "no part has a median margin or a size")
        return None
    return S.section("industry_figures", "industry_figures", "The industry in figures", H.for_section("industry_figures", ctx.model), blocks)


def questions(ctx: Ctx) -> DocSection | None:
    qs = [{"key": f"primer:{i}", "badge": "?", "text": [S.text_cell(q, ai=True)]} for i, q in enumerate((ctx.primer or {}).get("questions") or [])]
    if not qs:          # design round 1: the figures' own questions are with the tailwinds and risks
        ctx.omit("questions", "the primer holds no question (the figures' questions are with the tailwinds and risks)")
        return None
    qs += [i for i in (_insight_item(ctx, x) for x in ctx.insights if x.question) if i]
    blocks = [S.visual("icons", "questions", "Questions to ask", {"items": qs[:8], "cols": 2},
                       "Questions that help read a company of this industry; those from the figures name the figure that raises them.")]
    first = (ctx.primer or {}).get("questions") or []
    head = primer_headline("The first question to ask of a company here: ", first[0]) if first else H.for_section("questions", ctx.model)
    return S.section("questions", "questions", "Questions to ask", head, blocks)


def glossary(ctx: Ctx) -> DocSection | None:
    gs = (ctx.primer or {}).get("glossary") or []
    if not gs:
        _no_primer(ctx, "glossary", "a glossary")
        return None
    items = [{"title": S.text_cell(g["term"], ai=True), "text": S.text_cell(g["means"], ai=True)} for g in gs]
    blocks = [S.visual("icons", "glossary", "The industry's own words", {"items": items, "cols": 3}, "Each card is one word and what it means.")]
    head = primer_headline("The industry's own words, ", gs[0]["term"], " first") if gs else H.for_section("glossary", ctx.model)
    return S.section("glossary", "glossary", "Glossary", head, blocks)


__all__ = ["money_flow", "lanes", "earns", "numbers", "costs", "drivers", "rules", "industry_figures", "questions", "glossary"]
