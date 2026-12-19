"""F: the guide's own sections ("How the industry works"): the money-flow map (any to any), the lanes of the value chain, how each part
earns (the primer's steps and products), the numbers that matter (the lens of the theme's dominant family by revenue, C6), costs, drivers,
the rules in force on the document's day, the industry in figures, questions and the glossary. The primer's words are AI words (N1 applies:
none states a figure); every figure is the model's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, by_cap, count_spans, raw, shown_layers, size_why, usable
from .figures import economics
from .overview import _insight_item, kpi_tiles

LARGEST = 3
MEANS_MAX = 12        # design round 2: cards on the page of what each measure means
MEANS_NAMED = 9       # lens174: the cards when the lens reads more measures than that (the others named in a line under them)
BESIDE_MAX = 4        # design round 2: up to this many cards stand beside a chart, more go under it
QUESTIONS_MAX, GLOSSARY_MAX = 5, 6    # design round 2: the questions and the words on one page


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
        rref = f"layer:{x.def_.id}:revenue:sum"
        lanes_.append({"key": x.def_.id, "name": x.def_.name, "text": S.text_cell(ctx.layer_text.get(x.def_.id, "")),
                       "items": [S.name_cell(m, s) for s in top],
                       "sub": count_spans(ctx, f"layer:{x.def_.id}:members:count", "company counted", "companies counted"),
                       # ui197: the part's revenue, drawn as a bar beside its name (a picture of how big each part is)
                       **({"revenue": S.ref_cell(m, rref)} if usable(ctx, rref) else {"why": S.text_cell(size_why(ctx, x.def_.id))})})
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


def _lower_first(t: str) -> str:
    """A phrase's first letter in lower case to go after a colon, unless its first word is an acronym or a name in capitals ("CAPEX")."""
    w = t.split(" ", 1)[0]
    return t if not t or len(w) > 1 and w[1:2].isupper() else t[:1].lower() + t[1:]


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
    first = next((x for x in nodes if x["steps"]), nodes[0])
    step = first["steps"][0].get("title") if first["steps"] else None
    # ui197 (the live Cement guide: "Pan-India integrated producers earns first by Quarry limestone"): the step is the primer's own words,
    # a verb phrase, said after a colon with its first letter in lower case (an acronym kept): "The first step for Pan-India integrated
    # producers: quarry limestone"
    if isinstance(step, dict):
        step = dict(step, text=_lower_first(str(step.get("text") or "")), ai=True)
    head = ([{"text": "The first step for "}, S.layer_cell(ctx.model, first["key"]), {"text": ": "},
             step if isinstance(step, dict) else {"text": _lower_first(str(step)), "ai": True}]
            if step else H.for_section("earns", ctx.model))
    return S.section("earns", "earns", "How each part earns", head, blocks)


def numbers(ctx: Ctx) -> list[DocSection] | None:
    """The numbers that matter: the dominant family's lens (by revenue, C6), the same pages as the sector lens of the deck and the page
    (design round 1: one message a page, no "continued"): its measures, its segment mix and who sells what, its seasons; then the primer's
    own measures and segments (words only) on a page of their own when the primer has them."""
    from .lens import NUMBERS_IDS, sector_lens
    m = ctx.model
    secs = sector_lens(ctx, NUMBERS_IDS, "The numbers that matter") or []
    from .lens import kpi_rows, too_few
    rows = kpi_rows(ctx)
    if rows:                 # design round 1: what each measure means, with its median or "not disclosed" (it ran to the appendix)
        # lens174 (owner, 16 Dec): the lens page shows the core measures; the guide's cards carry the extended ones: every extended
        # measure disclosed has its card (its median), then the core ones disclosed (a median of three companies first), then the core
        # ones not disclosed; at most MEANS_MAX cards (MEANS_NAMED when the lens reads more), the others named in a line under them
        def shown_(k):
            return k["status"] == "populated" and (usable(ctx, k["ref"]) or too_few(m, k))
        pick = (sorted([k for k in rows if shown_(k)], key=lambda k: (k.get("core", True), not usable(ctx, k["ref"])))
                + [k for k in rows if not shown_(k) and k.get("core", True)])
        pick = pick[:MEANS_MAX if len(rows) <= MEANS_MAX else MEANS_NAMED]
        ids = {k["id"] for k in pick}
        cards = [k for k in rows if k["id"] in ids]
        rest = [k["name"] for k in rows if k["id"] not in ids]
        rest_core = [k["name"] for k in rows if k["id"] not in ids and k.get("core", True)]
        rest_ext = [k["name"] for k in rows if k["id"] not in ids and not k.get("core", True) and not shown_(k)]
        rest_ext_shown = [k["name"] for k in rows if k["id"] not in ids and not k.get("core", True) and shown_(k)]
        line = " ".join(x for x in (
            ("Also read, on the previous pages: " + ", ".join(rest_core) + ".") if rest_core else "",
            ("Wider measures not stored for any company counted: " + ", ".join(rest_ext) + ".") if rest_ext else "",
            ("Wider measures disclosed, with no room for a card here: " + ", ".join(rest_ext_shown) + ".") if rest_ext_shown else "") if x)
        items = []
        for k in cards:
            ok = k["status"] == "populated" and usable(ctx, k["ref"])
            items.append({"key": k["id"], "title": S.text_cell(k["name"]), "text": S.text_cell(k["definition"]),
                          "sub": [{"text": "Median "}, S.ref_cell(m, k["ref"])] if ok else
                          [{"text": "Disclosed by too few companies to compare" if too_few(m, k) else "Not disclosed by any company counted"}]})
        secs.append(S.section("numbers_means", "numbers", "The numbers that matter",
                              H.headline("lens_means_main" if rest else "lens_means", m),
                              [S.visual("icons", "numbers_means", "What each measure means", {"items": items, "cols": 3 if len(items) <= 9 else 4},
                                        "Each card is one measure the business is read by: what it is, and the median of the companies "
                                        "counted that disclose it.",
                                        excluded_note=line)]))
    kpis = (ctx.primer or {}).get("kpis") or []
    segs = (ctx.primer or {}).get("segments") or []
    if kpis and rows and secs and secs[-1].id == "numbers_means":
        # design round 2: with the lens's measures on this page, the industry's own measures it does not already read join them as cards
        # (up to MEANS_MAX cards on the page), not a page of word cards of their own
        seen = {str(k["name"]).lower() for k in rows} | {str(k["id"]).lower() for k in rows}
        extra = [k for k in kpis if str(k.get("name") or "").lower() not in seen and str(k.get("figure") or "").lower() not in seen]
        blk = secs[-1].blocks[0]
        items = list(blk.meta["items"]) + [{"key": f"primer:{i}", "title": S.text_cell(k["name"], ai=True), "text": S.text_cell(k["means"], ai=True),
                                            "sub": [{"text": "In the industry's words"}]} for i, k in enumerate(extra)]
        cap = MEANS_NAMED if blk.excluded_note else MEANS_MAX            # lens174: with the line naming the rest, fewer cards
        blk = blk.model_copy(update={"meta": {**blk.meta, "items": items[:cap], "cols": 3 if len(items[:cap]) <= 9 else 4}})
        secs[-1] = secs[-1].model_copy(update={"blocks": [blk] + list(secs[-1].blocks[1:])})
        kpis = []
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


CARD_HEADS = {"costs": ("A typical company's largest cost is ", ", of the costs listed here"),
              "drivers": ("What moves the industry most: ", ""),
              "rules": ("The first rule a company of this industry answers to: ", "")}


def _card_block(ctx: Ctx, kind: str, title: str, key: str, how: str, span: int = 12, cols: int | None = None, priority: int = 1):
    xs = (ctx.primer or {}).get(key) or []
    if not xs:
        return None
    items = [{"title": S.text_cell(x["title"], ai=True), "text": S.text_cell(x["text"], ai=True),
              **({"badge": x["kind"][:1].upper()} if x.get("kind") else {})} for x in xs]
    return S.visual("icons", kind, title, {"items": items, "cols": cols or (2 if len(items) <= 4 else 3)}, how, span=span, priority=priority)


def costs(ctx: Ctx) -> DocSection | None:
    """design round 2: where the money goes leads with the model's margin bridge (a waterfall: of revenue, operating costs, EBITDA,
    depreciation, interest and tax, net profit), the primer's costs as cards beside it; the cards alone when the model has no bridge."""
    from .depth import bridge_block, bridge_headline
    n = len((ctx.primer or {}).get("costs") or [])
    beside = n <= BESIDE_MAX
    fall = bridge_block(ctx, "costs_bridge", span=8 if beside else 12)
    cards = _card_block(ctx, "costs", "The main costs, in words", "costs", "Each card is one of a typical company's main costs, the largest "
                        "first.", span=4 if fall and beside else 12, cols=1 if fall and beside else (3 if fall else None),
                        priority=2 if fall else 1)
    if fall is None and cards is None:
        _no_primer(ctx, "costs", "costs")
        return None
    lead, tail = CARD_HEADS["costs"]
    head = bridge_headline(ctx) if fall else primer_headline(lead, ((ctx.primer or {}).get("costs") or [{}])[0].get("title", ""), tail)
    return S.section("costs", "costs", "Where the money goes", head, [b for b in (fall, cards) if b is not None])


def drivers(ctx: Ctx) -> DocSection | None:
    """design round 2: what moves the industry leads with the parts' five years of revenue (the same companies every year, the model's),
    the primer's drivers beside it and the rules in force under them (one page, not three of word cards)."""
    from .depth import trend_revenue
    tr = trend_revenue(Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, [], ctx.lines))
    beside = len((ctx.primer or {}).get("drivers") or []) <= BESIDE_MAX
    chart = tr.blocks[0].model_copy(update={"id": "drivers_trend", "span": 8 if beside else 12, "priority": 1}) if tr else None
    cards = _card_block(ctx, "drivers", "What moves it", "drivers", "Each card is one thing that moves the industry, in general.",
                        span=4 if chart and beside else 12, cols=1 if chart and beside else 4, priority=2 if chart else 1)
    # vet round 2: with no chart (fewer than two parts with five years of figures), the cards still take four columns, so the rules share
    # their page (they had run onto a page of their own: two pages of cards in a row, D3)
    if cards is not None and chart is not None and not beside:   # under the chart, on a page of its own if it does not fit: its finding
        first = ((ctx.primer or {}).get("drivers") or [{}])[0].get("title", "")
        cards = cards.model_copy(update={"meta": {**cards.meta, "headline_spans": primer_headline(CARD_HEADS["drivers"][0], first)}})
    rules = _card_block(ctx, "rules", "Regulators and rules", "rules", "Each card is a regulator, law or rule in force on the document's day.",
                        cols=4, priority=2)
    if rules is not None:      # on a page of its own when it does not fit under the chart: that page's finding
        first = ((ctx.primer or {}).get("rules") or [{}])[0].get("title", "")
        rules = rules.model_copy(update={"meta": {**rules.meta, "headline_spans": primer_headline(CARD_HEADS["rules"][0], first)}})
    blocks = [b for b in (chart, cards, rules) if b is not None]
    if not blocks:
        _no_primer(ctx, "drivers", "drivers")
        return None
    xs = (ctx.primer or {}).get("drivers") or []
    head = primer_headline(CARD_HEADS["drivers"][0], xs[0]["title"]) if xs and (beside or chart is None) else tr.headline_spans
    return S.section("drivers", "drivers", "What moves the industry", head, blocks)


def rules(ctx: Ctx) -> DocSection | None:
    """design round 2: the rules are on the drivers' page; a page of their own only when the primer has rules and no drivers."""
    if (ctx.primer or {}).get("drivers"):
        return None
    b = _card_block(ctx, "rules", "Regulators and rules", "rules", "Each card is a regulator, law or rule in force on the document's day.")
    if b is None:
        _no_primer(ctx, "rules", "rules")
        return None
    xs = (ctx.primer or {}).get("rules") or []
    return S.section("rules", "rules", "Regulators and rules", primer_headline(CARD_HEADS["rules"][0], xs[0]["title"]), [b])


def industry_figures(ctx: Ctx) -> DocSection | None:
    # design round 1: the cover's tiles are not repeated here; the parts' margins lead, with each part's size under them
    if not kpi_tiles(ctx):
        ctx.omit("industry_figures", "the model has no counted member")
        return None
    blocks = []
    ec = economics(Ctx(ctx.model, ctx.kind, ctx.blurbs, ctx.layer_text, ctx.insights, ctx.primer, [], ctx.lines))
    from .figures import _span
    if ec:
        blocks += [b.model_copy(update={"id": "industry_" + b.id, "meta": {k: v for k, v in b.meta.items() if k != "table"}, "priority": 1,
                                        "span": _span(ctx)})
                   for b in ec.blocks if b.kind == "layer_bars"]
    if not blocks:
        # polish171: no part has a median margin of three companies or more (us-reits: one company's): the parts' revenue leads instead,
        # so the page still opens on a picture
        from .base import counted_layers
        m = ctx.model
        items = [{"key": x.def_.id, "name": x.def_.name, "value": raw(ctx, f"layer:{x.def_.id}:revenue:sum"),
                  "cell": S.ref_cell(m, f"layer:{x.def_.id}:revenue:sum")} for x in counted_layers(ctx)
                 if usable(ctx, f"layer:{x.def_.id}:revenue:sum")]
        if items:
            blocks.append(S.visual("share_bars", "industry_revenue", "Revenue, part by part", {"items": items, "top_n": len(items)},
                                   "Each bar is a part's revenue in its latest year, its companies counted only.", priority=1))
    from .chain import chain_table
    if (t := chain_table(ctx, compact=True)) is not None:
        # design round 2: the parts' table beside their margins, compact, at any number of parts (under them it ran to a page half empty)
        blocks = [b.model_copy(update={"span": 6}) for b in blocks]
        blocks.append(t.model_copy(update={"priority": 2, "span": 6}))
    if not blocks:
        ctx.omit("industry_figures", "no part has a median margin or a size")
        return None
    return S.section("industry_figures", "industry_figures", "The industry in figures", H.for_section("industry_figures", ctx.model), blocks)


def questions(ctx: Ctx) -> DocSection | None:
    """design round 2: the questions to ask and the industry's own words on one page, side by side."""
    qs = [{"key": f"primer:{i}", "badge": "?", "text": [S.text_cell(q, ai=True)]} for i, q in enumerate((ctx.primer or {}).get("questions") or [])]
    gs = (ctx.primer or {}).get("glossary") or []
    if not qs and not gs:          # design round 1: the figures' own questions are with the tailwinds and risks
        ctx.omit("questions", "the primer holds no question or glossary (the figures' questions are with the tailwinds and risks)")
        return None
    blocks = []
    if qs:
        qs += [i for i in (_insight_item(ctx, x) for x in ctx.insights if x.question) if i]
        blocks.append(S.visual("icons", "questions", "Questions to ask", {"items": qs[:QUESTIONS_MAX], "cols": 1},
                               "Questions that help read a company of this industry; those from the figures name the figure that raises them.",
                               span=6 if gs else 12))
    if gs:
        items = [{"title": S.text_cell(g["term"], ai=True), "text": S.text_cell(g["means"], ai=True)} for g in gs[:GLOSSARY_MAX]]
        blocks.append(S.visual("icons", "glossary", "The industry's own words", {"items": items, "cols": 2 if qs else 3},
                               "Each card is one word and what it means.", span=6 if qs else 12, priority=1 if not qs else 2))
    first = (ctx.primer or {}).get("questions") or []
    head = (primer_headline("The first question to ask of a company here: ", first[0]) if first
            else primer_headline("The industry's own words, ", gs[0]["term"], " first"))
    return S.section("questions", "questions", "Questions to ask, and the words to know", head, blocks)


def glossary(ctx: Ctx) -> DocSection | None:
    """design round 2: the glossary is on the questions' page; without one, it is said to be left out."""
    if not (ctx.primer or {}).get("glossary"):
        _no_primer(ctx, "glossary", "a glossary")
    return None


__all__ = ["money_flow", "lanes", "earns", "numbers", "costs", "drivers", "rules", "industry_figures", "questions", "glossary"]
