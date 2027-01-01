"""F: the guide's own sections ("How the industry works"): the money-flow map (any to any), the lanes of the value chain, how each part
earns (the primer's steps and products), the numbers that matter (the lens of the theme's dominant family by revenue, C6), costs, drivers,
the rules in force on the document's day, the industry in figures, questions and the glossary. The primer's words are AI words (N1 applies:
none states a figure); every figure is the model's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, by_revenue, count_spans, raw, shown_layers, size_why, sized_layers, usable, with_cap
from .figures import economics
from .overview import _insight_item, kpi_tiles

LARGEST = 3
MEANS_MAX = 12        # design round 2: cards on the page of what each measure means
MEANS_NAMED = 9       # lens174: the cards when the lens reads more measures than that (the others named in a line under them)
QUESTIONS_MAX, GLOSSARY_MAX = 5, 15   # guide201: five questions, each with what good looks like; up to fifteen words to know, a page of their own
EARNS_PAGE = 4        # guide201: more parts than this: the picture's own title is left off, so they fit one page
WHY_MAX = 5           # guide201: the drivers on the page of why the industry behaves as it does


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


# ---------- guide201: the beginner's explainer (owner, 19 Dec: "a proper explanatory thing wherein someone with no knowledge about the sector
# understands"; "Drawn icons and simple illustrations of the steps"). Every word is the primer's (AI words, no figure: N1); every figure
# the model's. A list the primer does not hold (asked for twice: guide_primer.ask_missing) leaves its page out, said in the omitted list,
# never filled with words that would fit any industry.

# guide201: an item the primer names no icon for (a primer kept before icons were asked for) is drawn with its kind's (a driver's) or the
# list's own; a key the primer names that the library does not draw is a neutral dot, counted by the gate (D21)
KIND_ICON = {"demand": "chart", "prices": "tag", "input costs": "flame", "regulation": "gavel", "cycle": "chart", "seasonality": "calendar",
             "competition": "people", "technology": "chip", "funding": "coins"}


def _icon(x: dict, default: str) -> str:
    return str(x.get("icon") or KIND_ICON.get(str(x.get("kind") or ""), "") or default)


def _drawn_items(xs: list[dict], sub=None, default: str = "dot") -> list[dict]:
    return [{"key": f"i{i}", "icon": _icon(x, default), "title": S.text_cell(x["title"], ai=True), "text": S.text_cell(x.get("text") or "", ai=True),
             **({"sub": sub(x)} if sub and sub(x) else {})} for i, x in enumerate(xs)]


def _cols(n: int, wide: bool = True) -> int:
    return 1 if not wide else n if n <= 3 else 2 if n == 4 else 3 if n <= 9 else 4 if n <= 12 else 5


def _names(xs: list[dict], most: int = 3) -> str:
    """fix200: the primer's items in a sentence keep their own capitals, a plain common phrase's first letter in lower case
    (narrative/text.in_sentence: "Ordinary Portland Cement, Portland Pozzolana Cement and white cement")."""
    from ...narrative.text import in_sentence, join_and
    return join_and(in_sentence([x["title"] for x in xs[:most]]))


# int199: the lens families that sell a service, not a made product: their step flow's title says how they serve their customers
SERVICE_FAMILIES = {"airlines", "asset_managers", "banks", "capital_markets", "cinemas", "hospitals", "hotels", "insurance", "it_services",
                    "logistics", "nbfc", "payments", "ports", "real_estate", "reits", "retail", "software", "telecom"}


def making_headline(ctx: Ctx, n: int) -> list[dict]:
    """int199: the step flow's title says what is made and counts its steps in words, as a sentence: "How grey cement is made and reaches
    its buyers, in seven steps" (the primer's first product); a service names whom it serves: "How private banks serve households and
    small businesses, in five steps" (the primer's first two buyers). Never "step by step, starting with: <the first step>"."""
    import re
    from ...narrative.text import in_sentence, join_and, number_word, plural, theme_in_sentence
    p = ctx.primer or {}
    steps = f", in {number_word(n)} steps" if 2 <= n <= 12 else ""
    theme = re.sub(r"\s*\([^)]*\)", "", ctx.model.header.name or "").strip() or "the industry"
    # fix200: a product's or a buyer's own capitals kept (a name: "Ordinary Portland Cement"), a plain phrase in lower case
    made = in_sentence([x["title"] for x in p.get("makes") or [] if x.get("title")])[:1]
    buyers = in_sentence([x["title"] for x in p.get("buyers") or [] if x.get("title")])[:2]
    if str(ctx.model.lens.family or "") in SERVICE_FAMILIES:
        pl = plural(theme)
        if buyers:
            return [{"text": f"How {theme_in_sentence(theme)} {'serve' if pl else 'serves'} "}, {"text": join_and(buyers), "ai": True},
                    {"text": steps}]
        return [{"text": f"How {theme_in_sentence(theme)} {'serve their' if pl else 'serves its'} customers{steps}"}]
    subject = made[0] if made else theme_in_sentence(theme)
    pl = plural(subject)
    return [{"text": "How "}, {"text": subject, **({"ai": True} if made else {})},
            {"text": f" {'are made and reach their' if pl else 'is made and reaches its'} buyers{steps}"}]


def makes(ctx: Ctx) -> DocSection | None:
    """1. What the industry makes and who buys it: each product a card led by its drawn icon, the buyers beside them."""
    p = ctx.primer or {}
    xs, buyers = p.get("makes") or [], p.get("buyers") or []
    if not xs:
        _no_primer(ctx, "makes", "what the industry makes")
        return None
    blocks = [S.visual("icons", "makes", "What it makes", {"items": _drawn_items(xs), "drawn": True,
                                                         "cols": _cols(len(xs)) if not buyers else min(2, len(xs))},
                       "Each card is one of the industry's main products or services: its drawing, its name and what it is used for.",
                       span=8 if buyers else 12, min_h=3.0)]
    if buyers:
        blocks.append(S.visual("icons", "buyers", "Who buys it", {"items": _drawn_items(buyers), "drawn": True, "cols": 1},
                               "Each card is one kind of buyer and what it buys for.", span=4, priority=1, min_h=3.0))
    head = [{"text": "The industry makes "}, {"text": _names(xs), "ai": True}]
    if buyers:
        head += [{"text": ", bought by "}, {"text": _names(buyers), "ai": True}]
    return S.section("makes", "makes", "What it makes and who buys it", head, blocks)


def making(ctx: Ctx) -> DocSection | None:
    """2. How it is made and reaches its buyer: the primer's steps (four to seven) as an illustrated flow, an icon a step."""
    xs = (ctx.primer or {}).get("making") or []
    if not xs:
        _no_primer(ctx, "making", "how the product is made")
        return None
    steps = [{"key": f"s{i}", "icon": x.get("icon") or "dot", "title": S.text_cell(x["title"], ai=True),
              "text": S.text_cell(x.get("text") or "", ai=True)} for i, x in enumerate(xs)]
    blocks = [S.visual("nodes", "making", "Step by step, to the buyer", {"steps": steps},
                       "Read the steps in order, left to right and row by row: each circle is one step, with its name and what happens there.",
                       min_h=3.6)]
    head = making_headline(ctx, len(steps))
    return S.section("making", "making", "How it is made and delivered", head, blocks)


def types(ctx: Ctx) -> DocSection | None:
    """3. Its product types and what sets each apart (no share is drawn: StratLab stores no split of the industry by type)."""
    xs = (ctx.primer or {}).get("types") or []
    if not xs:
        _no_primer(ctx, "types", "the product types")
        return None
    blocks = [S.visual("icons", "types", "The main types", {"items": _drawn_items(xs), "drawn": True, "cols": _cols(len(xs))},
                       "Each card is one product type and what sets it apart from the others.", min_h=3.0)]
    head = [{"text": "Its main types: "}, {"text": _names(xs, 4), "ai": True}]
    return S.section("types", "types", "Its product types", head, blocks)


def why(ctx: Ctx) -> DocSection | None:
    """5. Why the industry behaves as it does: the primer's drivers, the first five (it lists the ones that matter most first)."""
    xs = ((ctx.primer or {}).get("drivers") or [])[:WHY_MAX]
    if not xs:
        _no_primer(ctx, "why", "what moves the industry")
        return None
    blocks = [S.visual("icons", "why", "What moves it", {"items": _drawn_items(xs, default="chart"), "drawn": True, "cols": 3 if len(xs) >= 5 else _cols(len(xs))},
                       "Each card is one thing that moves the whole industry, in general: not a statement about any one company.", min_h=3.0)]
    return S.section("why", "why", "Why it behaves the way it does", primer_headline("What moves it most: ", xs[0]["title"]), blocks)


def words(ctx: Ctx) -> DocSection | None:
    """7. The words to know: the primer's glossary (ten to fifteen words), each a card, with a drawn icon where one fits."""
    gs = ((ctx.primer or {}).get("glossary") or [])[:GLOSSARY_MAX]
    if not gs:
        _no_primer(ctx, "glossary", "a glossary")
        return None
    items = [{"key": f"g{i}", "icon": g.get("icon") or "book", "title": S.text_cell(g["term"], ai=True), "text": S.text_cell(g["means"], ai=True)}
             for i, g in enumerate(gs)]
    blocks = [S.visual("icons", "glossary", "The words to know", {"items": items, "drawn": True, "cols": _cols(len(items))},
                       "Each card is one of the industry's own words and what it means.", min_h=3.4)]
    return S.section("glossary", "glossary", "The words to know", primer_headline("The words to know, starting with ", gs[0]["term"]),
                     blocks)


def money_flow(ctx: Ctx) -> DocSection | None:
    mf = (ctx.primer or {}).get("money_flow")
    if not mf:
        _no_primer(ctx, "money_flow", "a money flow")
        return None
    from .depth import money_cells
    if mf.get("actors"):
        items, flows, head = money_cells(mf)
    else:
        items, flows, head = [], [], H.for_section("money_flow", ctx.model)
    blocks = [S.visual("money_flow", "money_flow", "Who pays whom", {"items": items, "flows": flows, "any_to_any": mf.get("any_to_any", False)},
                       "Each arrow is money paid, from the payer to the one paid, and what it pays for; the first box is the industry's own "
                       "companies.", min_h=3.6)]
    return S.section("money_flow", "money_flow", "How the money moves", head, blocks)


def money_said(ctx: Ctx) -> None:
    """fix200 (the live Cement guide's page 12 of 20: "Cement makers" in a box with dealers, builders, government, fuel suppliers,
    transporters and equipment makers round it, and "Also, from ..." lines under it): in the explainer's order the money map is left out,
    said in the omitted list. The primer's money flow is 4-7 actors and 4-9 flows, most to or from the industry, each 1-4 words of what
    the money is for, and no icon: its payers are the buyers and dealers of pages one and two (who buys it, how it reaches them), its
    payees the costs of "where each rupee goes" (fuel, freight, parts) and the rules' taxes, so the page said again what the explainer had
    drawn. A guide with no explainer (a primer kept before it) still draws the map, as the picture of who pays whom (PLAIN_SECTIONS)."""
    if (ctx.primer or {}).get("money_flow"):
        ctx.omit("money_flow", "who pays whom is drawn by the explainer's pages: who buys it, how it reaches its buyers and where each unit "
                               "of revenue goes")
    return None


def lanes(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    from .chain import OWN_MAX
    lanes_ = []
    counted_ = [x for x in shown_layers(ctx) if x.members]
    most = OWN_MAX if len(counted_) <= OWN_MAX else OWN_MAX - 1          # the last lane names the smaller parts
    big = {x.def_.id for x in sized_layers(ctx)[:most]}
    rest = [x for x in counted_ if x.def_.id not in big]
    ranked = {"revenue": False, "cap": False}
    for x in [x for x in counted_ if x.def_.id in big]:     # design round 1: the largest parts with a company counted (the others a line)
        # ov r28 (Semiconductors: Applied Materials, Lam Research and KLA beside the revenue bar of the part that page 1 names ASML the largest of, which had no
        # market value stored): the names are ranked by what the bar beside them measures, as the value chain's are; by market value where no revenue is
        every = x.members or x.adjacent
        known = [s for s in every if usable(ctx, f"co:{s}:revenue")]
        top = (by_revenue(ctx, known) if known else with_cap(ctx, every))[:LARGEST]
        ranked["revenue" if known else "cap"] = True
        rref = f"layer:{x.def_.id}:revenue:sum"
        lanes_.append({"key": x.def_.id, "name": x.def_.name, "text": S.text_cell(ctx.layer_text.get(x.def_.id, "")),
                       "items": [S.name_cell(m, s) for s in top],
                       "sub": count_spans(ctx, f"layer:{x.def_.id}:members:count", "company counted", "companies counted"),
                       # ui197: the part's revenue, drawn as a bar beside its name (a picture of how big each part is)
                       **({"revenue": S.ref_cell(m, rref)} if usable(ctx, rref) else {"why": S.text_cell(size_why(ctx, x.def_.id))})})
    if rest:                # the smaller parts as one last lane: each named, with its count
        lanes_.append({"key": "rest", "name": "The smaller parts", "text": S.text_cell(""),
                       "items": [[S.layer_cell(m, x.def_.id), {"text": " ("}] + count_spans(ctx, f"layer:{x.def_.id}:members:count", "company", "companies") + [{"text": ")"}] for x in rest],
                       # Release 246: the lane said "no revenue total" beside parts that each have one
                       "why": S.text_cell("each smaller than the parts above"),
                       "sub": []})
    if not lanes_:
        ctx.omit("lanes", "the model has no layer with a member")
        return None
    words_ = " by revenue" if not ranked["cap"] else "" if ranked["revenue"] else " by market value"
    blocks = [S.visual("lanes", "lanes", ("The revenue of each part's companies, and the largest of them" if any("revenue" in x for x in lanes_) else
                                               "The parts and their largest companies") + words_, {"lanes": lanes_},
                       "Each lane is one part of the industry: what it does, and its largest companies" +
                       (words_ or " by revenue, or by market value where no revenue is stored") + ".", min_h=3.0)]
    return S.section("lanes", "lanes", "The parts of the industry", H.for_section("lanes", m), blocks)


def _lower_first(t: str) -> str:
    """A phrase's first letter in lower case to go after a colon, unless its first word is an acronym or a name in capitals ("CAPEX")."""
    w = t.split(" ", 1)[0]
    return t if not t or len(w) > 1 and w[1:2].isupper() else t[:1].lower() + t[1:]


def earns(ctx: Ctx) -> DocSection | None:
    parts = (ctx.primer or {}).get("parts") or {}
    products = (ctx.primer or {}).get("products") or []
    nodes = []
    # guide201: a layer split by market value ("(larger)", "(smaller)") is one business: the primer's part is found by its name for
    # either half, and drawn once, under the name without the half's mark (the other half is neither repeated nor "not covered")
    from ....deckkit import primer as GP          # int199: rm199 moved guide_primer to deckkit.primer
    by_norm = {GP.norm(p.get("part")): p for p in parts.values() if isinstance(p, dict)}
    halves: set = set()
    for x in shown_layers(ctx):
        key = GP.norm(x.def_.name)
        if key in halves:
            continue
        p = parts.get(x.def_.id) or by_norm.get(key) or {}
        if GP._HALF_NAME.search(x.def_.name) and p.get("steps"):
            halves.add(key)
        steps = [{"title": S.text_cell(s["title"], ai=True), "text": S.text_cell(s["text"], ai=True)} for s in p.get("steps") or []]
        prods = [{"title": S.text_cell(q["product"], ai=True), "text": S.text_cell(q.get("line") or "", ai=True)} for q in products
                 if q["layer"] == x.def_.id]
        if steps or prods:
            nodes.append({"key": x.def_.id, "name": GP._HALF_NAME.sub("", x.def_.name).strip() if key in halves else x.def_.name, "what": S.text_cell(p.get("what") or ctx.layer_text.get(x.def_.id, ""),
                                                                                     ai=bool(p.get("what"))),
                          "steps": steps, "products": prods})
    if not nodes:
        _no_primer(ctx, "earns", "steps for any part")
        return None
    # guide201: a part the primer gave no steps of its own for (asked twice; generic or repeated steps are left out) is said to be not
    # covered, never given another part's chain
    covered = {GP.norm(n["name"]) for n in nodes if n["steps"]}
    left = [x.def_.name for x in shown_layers(ctx) if not any(n["key"] == x.def_.id and n["steps"] for n in nodes)
            and GP.norm(x.def_.name) not in covered]
    note = ("How these parts earn is not covered by the industry primer: " + ", ".join(left) + ".") if left else ""
    how = "Each row is one part: the steps by which it earns, in order, and what it sells."
    # guide201: many parts drawn on one page, the picture's own title left off (the page's title says it): a page of steps split in two
    # was a "continued" page (D2) or two pages of steps in a row (D3)
    blocks = [S.visual("nodes", "earns", "" if len(nodes) > EARNS_PAGE else "How each part earns", {"parts": nodes}, how, min_h=3.0,
                       excluded_note=note)]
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
    from .lens import any_company, kpi_rows, too_few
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
        rest_core = [k["name"] for k in rows if k["id"] not in ids and k.get("core", True) and secs and shown_(k)]
        rest_gone = [k for k in rows if k["id"] not in ids and k.get("core", True) and not (secs and shown_(k))]          # ov r1 (US REITs: "On the pages before this one: Debt / EBITDA", on none of them)
        rest_ext = [k for k in rows if k["id"] not in ids and not k.get("core", True) and not shown_(k)]
        rest_ext_shown = [k["name"] for k in rows if k["id"] not in ids and not k.get("core", True) and shown_(k)]
        line = " ".join(x for x in (
            # ov r1 (Public sector banks: "On the pages before this one: ..." with no measure's page before it): said only where the lens has its page
            ("On the pages before this one: " + ", ".join(rest_core) + ".") if rest_core else "",
            (f"Also read, and not stored for {any_company(m, rest_gone)}: " + ", ".join(k["name"] for k in rest_gone) + ".") if rest_gone else "",
            (f"Wider measures not stored for {any_company(m, rest_ext)}: " + ", ".join(k["name"] for k in rest_ext) + ".") if rest_ext else "",
            ("Wider measures disclosed, with no room for a card here: " + ", ".join(rest_ext_shown) + ".") if rest_ext_shown else "") if x)
        items = []
        for k in cards:
            ok = k["status"] == "populated" and usable(ctx, k["ref"])
            items.append({"key": k["id"], "title": S.text_cell(k["name"]), "text": S.text_cell(k["definition"]),
                          "sub": [{"text": "Median "}, S.ref_cell(m, k["ref"])] if ok else
                          [{"text": "Found for too few companies to compare" if too_few(m, k) else f"Not found for {any_company(m, [k])}"}]})
        secs.append(S.section("numbers_means", "numbers", "The numbers that matter",
                              H.headline("lens_means_main" if rest else "lens_means", m),
                              [S.visual("icons", "numbers_means", "What each measure means", {"items": items, "cols": 3 if len(items) <= 9 else 4},
                                        "Each card is one measure the business is read by: what it is, and the median of the companies "
                                        "counted with a figure for it.",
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
# guide201: the model's margin bridge in plain words, for a reader who meets it first here
PLAIN_BRIDGE = {"Revenue": "Revenue", "Operating costs": "Running costs", "EBITDA": "Left after running costs",
                "Depreciation, interest, tax": "Wear of plant, interest and tax", "Net profit": "Profit kept"}


def _stored(ctx: Ctx, fig: str) -> list | None:
    """guide201: the median of a measure the primer names by its id (a cost line's share of revenue, a question's figure), as the model
    prints it: its lens row's ref when usable from three companies or more; None when StratLab stores no such median."""
    if not fig:
        return None
    from .lens import any_company, kpi_rows, too_few
    for k in kpi_rows(ctx):
        if str(k.get("id")) == fig and k.get("status") == "populated" and usable(ctx, k["ref"]) and not too_few(ctx.model, k):
            return [{"text": "Industry median "}, S.ref_cell(ctx.model, k["ref"])]
    return None


def costs(ctx: Ctx) -> DocSection | None:
    """guide201: 4. where each rupee (dollar) of revenue goes: the model's margin bridge (the companies counted together, each step a share of revenue,
    so a share of each ₹100) in plain words, and beside it the industry's own cost lines inside the running costs, each with its drawn icon
    and its stored median where StratLab stores one as a share of revenue (else named without a number); the cost lines alone when the model
    has no bridge (a lenders' theme)."""
    from .depth import bridge_block, bridge_headline
    xs = (ctx.primer or {}).get("costs") or []
    unit = money_unit(ctx)
    # the bridge across the page (upright: the narrow form lies on its side), the cost lines in one row of cards under it
    fall = bridge_block(ctx, "costs_bridge", span=12)
    if fall is not None:
        steps = [{**st, "name": PLAIN_BRIDGE.get(st["name"], st["name"])} for st in fall.meta["steps"]]
        fall = fall.model_copy(update={"title": f"Of each {unit} of revenue, where it goes", "meta": {**fall.meta, "steps": steps},
                                       "how_to_read": f"The companies counted together, each weighted by its revenue: of each {unit} they take, "
                                                      "running costs leave what is left after running costs (EBITDA); the wear of plant "
                                                      "(depreciation), interest and tax leave the profit kept. Every step is a share of revenue."})
    from . import pictures as P
    drawn = P.note(ctx, unit) if fall is not None else None
    if drawn is not None:            # deck241: the bridge as a note of 100 cut in three, the same figures
        fall = drawn[1]
    cards = None
    if xs and fall is None:
        # no bridge (a lenders' theme): the cost lines drawn as the money's way out, an icon a line, the largest first (a flow, not a page
        # of cards after the types' cards)
        steps = [{"key": f"c{i}", "icon": _icon(x, "coins"), "title": S.text_cell(x["title"], ai=True),
                  "text": S.text_cell(x.get("text") or "", ai=True)} for i, x in enumerate(xs)]
        cards = S.visual("nodes", "costs", "Where the money goes, the largest cost first", {"steps": steps},
                         "Each circle is one of a typical company's main costs, the largest first; none is stored as a share of revenue "
                         "for the companies counted, so each is named without a number.", min_h=3.0)
    elif xs:
        items = _drawn_items(xs, sub=lambda x: _stored(ctx, x.get("figure") or ""), default="coins")
        bare = [x["title"] for x, it in zip(xs, items) if not it.get("sub")]
        note = ("Not stored as a share of revenue for the companies counted, so named without a number: " + ", ".join(bare) + "."
                if bare and len(bare) < len(xs) else
                "None of these is stored as a share of revenue for the companies counted, so each is named without a number." if bare else "")
        cards = S.visual("icons", "costs", "Inside the running costs, the largest first", {"items": items, "drawn": True,
                                                                                          "cols": len(items) if fall and len(items) <= 4 else _cols(len(items)),
                                                                                          # R217: a page of their own says its finding
                                                                                          "headline_spans": primer_headline(CARD_HEADS["costs"][0], _names(xs, 1), CARD_HEADS["costs"][1])},
                         "Each card is one of a typical company's main costs, the largest first, with its median share of revenue where "
                         "StratLab stores one.", span=12, priority=1 if fall is None else 2, min_h=1.2 if fall else 3.0, excluded_note=note)
    if fall is None and cards is None:
        _no_primer(ctx, "costs", "costs")
        return None
    lead, tail = CARD_HEADS["costs"]
    plain = {" goes on operating costs and ": " goes on running costs and ", " on depreciation, interest and tax": " on the wear of plant "
             "(depreciation), interest and tax"}
    head = ([{**x, "text": plain.get(x.get("text"), x.get("text"))} if "ref" not in x else x for x in bridge_headline(ctx)] if fall
            else primer_headline(lead, _names(xs, 1), tail))
    head = drawn[0] if drawn is not None else head
    return S.section("costs", "costs", f"Where each {unit} of revenue goes", head, [b for b in (fall, cards) if b is not None])


def money_unit(ctx: Ctx) -> str:
    """guide201: the money a share of revenue is said in ("each rupee", "each dollar"): the deck prints no figure without a model id (C1),
    so the owner's "₹100 of revenue" is said as each rupee, the bridge's steps its shares."""
    return "dollar" if ctx.model.header.region == "US" else "rupee"


def drivers(ctx: Ctx) -> DocSection | None:
    """design round 2: what moved the industry: the parts' five years of revenue (the same companies every year, the model's) with the rules
    in force under it. guide201: the drivers themselves are on the explainer's page of why the industry behaves as it does (why)."""
    from .depth import trend_revenue
    tr = trend_revenue(ctx.fresh())
    chart = tr.blocks[0].model_copy(update={"id": "drivers_trend", "span": 12, "priority": 1}) if tr else None
    if chart is None:
        ctx.omit("drivers", "fewer than two parts have five years of revenue (the drivers are on the page of why the industry behaves as it does)")
        return None
    xs = (ctx.primer or {}).get("rules") or []
    # guide201: the rules as cards led by a drawn icon (a page of their own when they do not fit under the chart, filled by its cards)
    rules = S.visual("icons", "rules", "Regulators and rules", {"items": _drawn_items([{**x, "icon": "gavel"} for x in xs]), "drawn": True,
                                                                "cols": _cols(len(xs))},
                     "Each card is a regulator, law or rule in force on the document's day.", priority=2) if xs else None
    if rules is not None:      # on a page of its own when it does not fit under the chart: that page's finding
        first = ((ctx.primer or {}).get("rules") or [{}])[0].get("title", "")          # a law's or regulator's own name
        rules = rules.model_copy(update={"meta": {**rules.meta, "headline_spans": primer_headline(CARD_HEADS["rules"][0], first)}})
    return S.section("drivers", "drivers", "What moved the industry", tr.headline_spans, [b for b in (chart, rules) if b is not None])


def rules(ctx: Ctx) -> DocSection | None:
    """The rules in force: under the revenue trend (drivers); a page of their own when the model has no five-year trend."""
    from .depth import trend_revenue
    if not (ctx.primer or {}).get("rules"):
        _no_primer(ctx, "rules", "rules")
        return None
    if trend_revenue(ctx.fresh()) is not None:
        return None
    xs = (ctx.primer or {}).get("rules") or []
    # guide201: on a page of their own, the rules are cards led by a drawn icon (a page of word cards follows the tailwinds and risks' list)
    b = S.visual("icons", "rules", "Regulators and rules", {"items": _drawn_items([{**x, "icon": "gavel"} for x in xs]), "drawn": True,
                                                            "cols": _cols(len(xs))},
                 "Each card is a regulator, law or rule in force on the document's day.") if xs else None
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
    ec = economics(ctx.fresh())
    from .figures import _span
    if ec:
        blocks += [b.model_copy(update={"id": "industry_" + b.id, "meta": {k: v for k, v in b.meta.items() if k != "table"}, "priority": 1,
                                        "span": _span(ctx)})
                   for b in ec.blocks if b.kind == "layer_bars"]
    if not blocks:
        # polish171: no part has a median margin of three companies or more (us-reits: one company's): the parts' revenue leads instead,
        # so the page still opens on a picture
        m = ctx.model
        items = [{"key": x.def_.id, "name": x.def_.name, "value": raw(ctx, f"layer:{x.def_.id}:revenue:sum"),
                  "cell": S.ref_cell(m, f"layer:{x.def_.id}:revenue:sum")} for x in sized_layers(ctx)
                 if usable(ctx, f"layer:{x.def_.id}:revenue:sum")]
        if items:
            blocks.append(S.visual("share_bars", "industry_revenue", "Revenue, part by part", {"items": items, "top_n": len(items)},
                                   "Each bar is the revenue of a part's companies in their latest year, counted whole.", priority=1))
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
    """guide201: 8. questions to ask about any company here, each with what a sound answer looks like (the primer's words) and, where the
    primer names a measure StratLab stores, its industry median (the model's); a primer with questions but no checks: the questions alone,
    with the figures' own questions after them."""
    p = ctx.primer or {}
    checks = p.get("checks") or []
    if checks:
        qs = [{"key": f"check:{i}", "title": S.text_cell(c["question"], ai=True),
               "text": [{"text": "What good looks like: "}, S.text_cell(c["good"], ai=True)],
               **({"sub": got} if (got := _stored(ctx, c.get("figure") or "")) else {})} for i, c in enumerate(checks[:QUESTIONS_MAX])]
    else:
        qs = [{"key": f"primer:{i}", "title": [S.text_cell(q, ai=True)]} for i, q in enumerate(p.get("questions") or [])]
        if qs:
            qs += [i for i in (_insight_item(ctx, x) for x in ctx.insights if x.question) if i]
    if not qs:          # design round 1: the figures' own questions are with the tailwinds and risks
        ctx.omit("questions", "the primer holds no question (the figures' questions are with the tailwinds and risks)")
        return None
    blocks = [S.visual("icons", "questions", "Questions to ask about any company here", {"items": qs[:QUESTIONS_MAX], "cols": 1, "asks": True},
                       "Questions that help read a company of this industry, each with what a sound answer looks like; a median is the "
                       "industry's, from the companies counted.")]
    first = checks[0]["question"] if checks else (p.get("questions") or [""])[0]
    head = primer_headline("The first question to ask of a company here: ", first)
    return S.section("questions", "questions", "Questions to ask", head, blocks)


def glossary(ctx: Ctx) -> DocSection | None:
    """guide201: the words to know are a page of their own (words); kept for the order's old name."""
    return None


__all__ = ["makes", "making", "types", "why", "words", "money_flow", "money_said", "lanes", "earns", "numbers", "costs", "drivers", "rules", "industry_figures",
           "questions", "glossary"]
