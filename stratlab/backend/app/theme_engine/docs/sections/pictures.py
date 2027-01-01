"""deck241: the analysis deck's and the guide's large pictures (viz/bold.py) as blocks, each in the place of the block that was there: the
section's builder asks for its picture first and draws what it drew before when the answer is None (too few figures, a value the picture
cannot draw, or a picture that does not fit its page). Decks only: the web page keeps its own blocks (`on`).

The owner's rule: no figure the deck printed may go. A picture's section carries every figure the old blocks printed: on the picture, in the
words under it, or in a table on the page right behind it (`tables_behind`), the lists of every company at the back of the deck."""
from __future__ import annotations

from ...contracts import DocSection, DocSpec
from ...narrative import blurbs as BL
from ...narrative import headlines as H
from ...narrative import layer_text as LT
from .. import derived as D
from .. import refs
from .. import spec as S
from .base import Ctx, by_cap, by_revenue, count_spans, counted_members, groups_apart, is_lender_layer, label, layer_name, mostly_lenders, of_part, raw, size_why, theme_margin_key, usable

DECKS = ("analysis", "guide")
MAP_MIN = 3              # companies with a market value the map needs
POOL_MIN = 2             # parts with an operating profit the profit picture needs
YEAR_MIN = 5             # companies with a past year the bubbles need
FLOW_PARTS = (2, 11)     # parts the flow draws (more, and the arrows are drawn in rows)
SHARE_ROWS = 7           # the companies a part's page lists at most
SHARE_MUST = 5           # and at least, when it has them (the old table's five)
CLOSES_MAX = 100         # companies in the table of prices at the back
CLOSES_PAGE = (18, 8)    # the largest companies on the page of prices right behind the bubbles: as many as fill it, from most to least
YEARS_PAGE = 3           # companies to a page of filed years
BODY_MOST = 29           # body pages the tables behind the pictures may bring a deck to (gates/design.BODY_PAGES allows one more)


def on(ctx: Ctx, *kinds: str) -> bool:
    return ctx.kind in (kinds or DECKS)


def t(text: str) -> dict:
    return {"text": text}


def commas(cells: list[dict]) -> list[dict]:
    """Names with commas between them, each a cell of its own (a name may hold a digit: "3M India", "360 ONE WAM")."""
    out: list[dict] = []
    for c in cells:
        out += ([t(", ")] if out else []) + [c]
    return out


def fits(block, w: float | None = None, h: float | None = None) -> bool:
    """Whether the picture draws whole on a page of its own (nothing cut, no text on text): the check the paginator makes, made first."""
    try:
        from ...bridge import any_block
        from ...contracts import to_json
        from ...layout import blocks as LB
        from ...layout import tokens as tk
        from ...layout.checks import check_scene
        sc = LB.visual_builder(any_block(to_json(block)))(w=w or tk.CONTENT_W, h=h or tk.CONTENT_H - 0.02)
    except Exception as e:
        print("deck picture not drawn:", block.id, type(e).__name__, str(e)[:120])
        return False
    return not [f for f in check_scene(sc) if f.code in ("L1", "L5")]


def noun(lender: bool) -> str:
    """What a company takes in over a year, in words: a lender's is its income, never "sales"."""
    return "income" if lender else "sales"


def cap_cell(ctx: Ctx, sym: str) -> dict:
    return S.ref_cell(ctx.model, f"co:{sym}:cap")


def by_business(ctx: Ctx, syms: list[str], verb: str, verbs: str) -> list[dict]:
    """Which of the companies drawn are there by one of their businesses, said where their size is set against their part's: [] when all are whole."""
    some = [s for s in syms if refs.own_part(ctx.model, s)]
    return [t(" "), *commas([S.name_cell(ctx.model, s) for s in some]), t((verb if len(some) == 1 else verbs) + (
        f"its {refs.own_part(ctx.model, some[0])} business alone." if len(some) == 1 else "one of their businesses alone (which, is at the back)."))] if some else []


# ---------- 26 and 27: the city, the map ----------
def streets(ctx: Ctx) -> list[dict]:
    """Every part with its companies that have a market value, the largest first: the cover's streets and the map's groups."""
    m = ctx.model
    out = []
    for x in m.layers:
        worth = {s: v for s in by_cap(ctx, x.members) if isinstance(v := refs.value(m, refs.in_part(m, s, "cap")), int | float) and v > 0}
        syms = sorted(worth, key=lambda s: -worth[s])
        if syms:
            share = f"pic:capshare:{x.def_.id}"
            out.append({"key": x.def_.id, "name": x.def_.name, **({"share": S.ref_cell(m, share)} if refs.usable(m, share) else {}),
                        "items": [{"key": s, "name": S.name_cell(m, s)["text"], "cell": S.ref_cell(m, refs.in_part(m, s, "cap")),
                                   **({"own": own} if (own := refs.own_part(m, s)) else {})} for s in syms]})
    return out


def value_map(ctx: Ctx, tiles: list[dict]) -> tuple[list[dict], object] | None:
    """(the page's headline, the map): where the market value sits; the cover's tiles go with it, for the dark cover (files.cover_facts)."""
    if not on(ctx, "analysis"):
        return None
    m = ctx.model
    groups = streets(ctx)
    if sum(len(g["items"]) for g in groups) < MAP_MIN:
        return None
    lead = [t("All "), S.ref_cell(m, "pic:capn"), t(" companies with a market value")]
    if usable(ctx, "theme:cap:sum"):
        lead += [t(", "), S.ref_cell(m, "theme:cap:sum"), t(" together")]
    lead += [t(". A bigger box is worth more; the boxes are grouped by part" + (", with each part's share." if any(g.get("share") for g in groups) else "."))]
    lead += by_business(ctx, [i["key"] for g in groups for i in g["items"]], " is drawn as large as ", " are drawn as large as ")
    b = S.visual("value_map", "value_map", "Where the value sits", {"groups": groups, "lead": lead, "tiles": tiles},
                 "Each box is a company, as large as its market value, inside the box of its part.", min_h=3.6)
    head = H.headline("value_map", m)
    return (head, b) if fits(b) else None


# ---------- the findings, beside what they are about ----------
def finding_home(iid: str, has: set[str]) -> str:
    """The section a finding goes to, by what it is about: a part's to its own page, a comparison of the parts' margins to the economics,
    the largest part to the value chain, the largest company to the valuations; "" (the back of the deck) when that page is not there."""
    what, _, rest = iid.partition(":")
    lid = rest.split(":", 1)[0]
    order = {"largest": (f"layer:{lid}", "value_chain"), "leader": (f"layer:{lid}", "economics"), "family": ("economics", "scorecard"),
             "largest_part": ("value_chain",), "largest_company": ("size_valuation", "price")}.get(what, ("economics", "size_valuation"))
    return next((s for s in (*order, "value_chain", "size_valuation", "economics") if s in has), "")


def refs_first(spans: list[dict]) -> str:
    """The first words a list of spans prints."""
    return next((str(s.get("text")) for s in spans if str(s.get("text") or "").strip()), "").lstrip()


def place_findings(ctx: Ctx, sections: list) -> list:
    """The findings the opening page used to list, each as words on the page it is about (the owner's cmp: "the sentences move beside the
    slides they belong to")."""
    items = getattr(ctx, "findings_moved", None) or []
    if not items:
        return sections
    ids = {s.id for s in sections}
    by: dict[str, list[dict]] = {}
    for it in items:
        by.setdefault(finding_home(str(it.get("key") or ""), ids) or next(iter(s.id for s in sections)), []).append(it)
    out = []
    for s in sections:
        got = by.get(s.id)
        if got:
            spans: list[dict] = [t("What the figures show: ")]
            for i, it in enumerate(got):
                # ov r1 ("...the lowest, 5.7%; Of the four parts compared"): each finding is a sentence of its own
                opens = str(refs_first(it["text"]))
                spans += ([t(". " if opens[:1].isupper() or opens[:1].isdigit() else "; ")] if i else []) + list(it["text"])
            spans.append(t("."))
            s = s.model_copy(update={"blocks": list(s.blocks) + [S.words(f"finding:{s.id}", spans, priority=3)]})
        out.append(s)
    return out


# ---------- the tables right behind the pictures ----------
def _behind(b, head: list[dict], kicker: str = ""):
    """A table to stand on the page right behind its section's picture, titled `head` (tables_behind says whether it can)."""
    more = {"kicker": kicker} if kicker else {}
    return b.model_copy(update={"priority": 2, "meta": {**{k: v for k, v in b.meta.items() if k != "appendix"}, "behind": True, "headline_spans": head, **more}})


def _own(b):
    return b.model_copy(update={"splittable": False, "meta": {**{k: v for k, v in b.meta.items() if k != "behind"}, "own_page": True}})


def _fills(blocks: list) -> bool:
    """Whether the blocks fill a page together, by the paginator's own measure: one page, at least as full as a page must be, nothing over."""
    try:
        from types import SimpleNamespace

        from ...bridge import any_block
        from ...contracts import to_json
        from ...layout import blocks as LB
        from ...layout import tokens as tk
        from ...layout.paginate import paginate
        pg = paginate([LB.to_section(SimpleNamespace(id="s", title="S", headline="S.", blocks=[any_block(to_json(b)) for b in blocks]))])
    except Exception as e:
        print("deck table page not laid out:", blocks[0].id, type(e).__name__, str(e)[:120])
        return False
    return len(pg.pages) == 1 and pg.pages[0].kind != "appendix" and pg.pages[0].fill() >= tk.TARGET_FILL and not pg.problems


def tables_behind(ctx: Ctx, sections: list) -> list:
    """Each picture's table on the page right behind it, when it fills that page (with the section's own smaller picture under it when it
    fills it only so) and the deck has room for the page; else at the back, as every full list is."""
    from ..analysis import body_estimate
    room = BODY_MOST - body_estimate(DocSpec(kind="analysis", theme_id=ctx.model.header.theme_id, sections=sections))
    out = []
    for s in sections:
        flagged = [b for b in s.blocks if b.meta.get("behind")]
        if not flagged:
            out.append(s)
            continue
        table = flagged[0]
        own, more = _own(table), [b for b in s.blocks if b.visual and b is not s.blocks[0]]
        dense = own.model_copy(update={"meta": {**own.meta, "dense": True}})          # its rows as close as the lists at the back
        page = next((p for p in ([own, *more], [own], [dense]) if room > 0 and _fills(p)), None)
        if page is None and room > 0 and table.meta.get("least"):          # a list of the largest companies: as many as fit
            for n in range(len(table.rows) - 1, table.meta["least"] - 1, -1):
                if _fills([got := own.model_copy(update={"rows": table.rows[:n]})]):
                    page = [got]
                    break
        rest = [b for b in s.blocks if b is not table]
        if page is None:
            back = [] if table.meta.get("least") else [table.model_copy(update={"priority": 3, "meta": {
                **{k: v for k, v in table.meta.items() if k not in ("behind", "headline_spans")}, "appendix": True}})]
            out.append(s.model_copy(update={"blocks": rest + back}))
            continue
        room -= 1
        moved = page[1:]
        whole = {r["key"] for r in page[0].rows}
        rest = [b for b in rest if not any(b is x for x in moved)          # and no second copy at the back of a list the page has whole
                and not (table.meta.get("least") and b.meta.get("appendix") and {r["key"] for r in b.rows} <= whole)]
        out.append(s.model_copy(update={"blocks": [b for b in rest if not b.meta.get("appendix")] + page + [b for b in rest if b.meta.get("appendix")]}))
    return out


# ---------- 28: who makes the profit ----------
def profit_pool(ctx: Ctx) -> tuple[list[dict], object] | None:
    m = ctx.model
    if not on(ctx, "analysis") or theme_margin_key(ctx) != "ebitda":
        return None
    got = D.pools(m)
    made = {lid: p for lid, p in got.items() if p[1] > 0}
    if len(made) < POOL_MIN or any(is_lender_layer(ctx, lid) for lid in made):
        return None
    order = sorted(made, key=lambda lid: -made[lid][1])
    order += sorted((lid for lid in got if lid not in made), key=lambda lid: got[lid][1])

    def cells(lid):
        return {"sales": S.ref_cell(m, f"pic:opsales:{lid}"), "margin": S.ref_cell(m, f"pic:opmargin:{lid}"), "profit": S.ref_cell(m, f"pic:op:{lid}"),
                **({"share": S.ref_cell(m, f"pic:opshare:{lid}")} if lid in made else {})}
    parts = [{"key": lid, "name": D.layer_of(m, lid).def_.name, "cells": cells(lid)} for lid in order]
    n, of = refs.value(m, "pic:opn"), refs.value(m, "pic:opof")
    lead = [t("The wider a block, the more its companies sell; the taller, the more of each sale they keep; its area is their operating profit "
              "(EBITDA)."), *([t(" Drawn from the "), S.ref_cell(m, "pic:opn"), t(" of "), S.ref_cell(m, "pic:opof"),
                               t(" companies that file both figures.")] if n != of else []), *groups_apart(ctx)]
    none = [S.layer_cell(m, x.def_.id) for x in m.layers if x.members and x.def_.id not in got]
    foot = [t("Not drawn, no company with both figures: "), *commas(none), t(".")] if none else []
    b = S.visual("profit_pool", "profit_pool", "Who makes the operating profit", {"parts": parts, "lead": lead, "foot": foot},
                 "Each block is a part: its width the sales of the companies in it, counted whole; its height the share of them kept as operating profit.", min_h=3.8)
    a, z = order[0], order[1]
    if len(made) > 2:
        head = [S.ref_cell(m, "pic:optop2"), t(" of the operating profit comes from "), S.layer_cell(m, a), t(" and "), S.layer_cell(m, z)]
    else:
        head = [S.layer_cell(m, a), t(" makes "), S.ref_cell(m, f"pic:opshare:{a}"), t(" of the operating profit")]
    return (head, b) if fits(b) else None


def economics_table(ctx: Ctx, table):
    """The margins and returns at the back: the old table with each part's lowest, highest and number of companies (the old chart's), and
    the medians of all the companies counted."""
    m = ctx.model
    k = theme_margin_key(ctx)
    rows = []
    for r in table.rows:
        a = f"layer:{r['key']}:{k}:median"
        cells = dict(r["cells"])
        for c, sfx in (("lo", "#min"), ("hi", "#max"), ("n", "#n")):
            cells[c] = S.ref_cell(m, a + sfx) if usable(ctx, a) and refs.usable(m, a + sfx) else S.text_cell("–")
        rows.append({**r, "cells": cells})
    ids = [c["id"] for c in table.columns]
    whole = {"part": S.text_cell("All the companies counted")}
    for c in ids[1:]:
        ref = f"theme:{'ebitda' if c == 'weighted' else c}:{'weighted' if c == 'weighted' else 'median'}"
        whole[c] = S.safe_cell(m, ref)
    a = f"theme:{k}:median"
    for c, sfx in (("lo", "#min"), ("hi", "#max"), ("n", "#n")):
        whole[c] = S.ref_cell(m, a + sfx) if usable(ctx, a) and refs.usable(m, a + sfx) else S.text_cell("–")
    rows.append(S.row("theme", whole))
    cols = list(table.columns)
    at = next((i for i, c in enumerate(cols) if c["id"] == k), 0) + 1
    cols[at:at] = [S.col("lo", "Lowest", True), S.col("hi", "Highest", True), S.col("n", "Companies", True)]
    cols = [c for c in cols if c["id"] == "part" or any(_has(r["cells"].get(c["id"])) for r in rows)]
    words = f"Medians of each part's companies; lowest, highest and how many companies are of its {label(k)}; Together is its companies' EBITDA over their revenue."
    from .figures import small_parts
    mixed = {x.def_.id for x in m.layers if x.def_.no_business()}
    if few := [layer_name(ctx, x) for x in small_parts(ctx) if x not in mixed]:
        words += " Not shown, with too few companies for a median: " + (", ".join(few[:-1]) + " and " + few[-1] if len(few) > 1 else few[0]) + "."
    words += "".join(f" {layer_name(ctx, x.def_.id)} holds several businesses and has no median." for x in m.layers if x.def_.id in mixed and x.members)
    words += "".join(z["text"] for z in groups_apart(ctx))
    return _behind(table.model_copy(update={"columns": cols, "rows": rows, "span": 12, "how_to_read": words, "excluded_note": words}),
                   H.for_section("economics", m))


def _has(c) -> bool:
    return isinstance(c, dict) and str(c.get("text") or "") not in S.EMPTY_CELLS


# ---------- 29: the past year ----------
def year(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    if not on(ctx, "analysis") or not refs.usable(m, "mkt:bench:ret"):
        return None
    ret = D.returns(m)
    counted = [s for s in by_cap(ctx, sorted(set(counted_members(ctx)))) if (D.fig(m, s, "cap") or 0) > 0]
    have = [s for s in counted if s in ret]
    if len(have) < YEAR_MIN:
        return None
    items = [{"key": s, "name": S.name_cell(m, s)["text"], "value": ret[s], "cell": S.ref_cell(m, f"mkt:ret:{s}"), "size": D.fig(m, s, "cap")} for s in have]
    gone = [s for s in counted if s not in ret]
    to = [t(" to "), S.ref_cell(m, "mkt:day")] if refs.usable(m, "mkt:day") else []
    lead = [t("Of those with a year of prices"), *to, t(", the middle one returned "), S.ref_cell(m, "mkt:median"), t("; the "), S.ref_cell(m, "mkt:bench:name"), t(" returned "),
            S.ref_cell(m, "mkt:bench:ret"), t(". A bigger circle is worth more; blue did better than the index. "
                                              + ("Each company's figure is" if len(counted) <= CLOSES_MAX else "The largest companies' figures are") + " in the tables behind.")]
    if gone:
        lead += [t(" Without a year of prices: "), *commas([S.name_cell(m, s) for s in gone[:6]]), t(" and others." if len(gone) > 6 else ".")]
    b = S.visual("year_bubbles", "year_bubbles", "The past year, company by company",
                 {"dots": items, "bench": S.ref_cell(m, "mkt:bench:ret"), "bench_name": S.ref_cell(m, "mkt:bench:name"), "lead": lead},
                 "Each circle is a company: further right its share price rose more over the past year; the dashed line is the index.", min_h=3.6)
    if not fits(b):
        return None
    cols = [S.col("name", "Company"), S.col("close", "Close", True), S.col("on", "On", True), S.col("ret", "Past year", True), S.col("pe", "P/E", True)]
    listed = [s for s in by_cap(ctx, sorted(set(counted_members(ctx)))) if refs.usable(m, f"co:{s}:close") or s in ret][:CLOSES_MAX]
    rows = [S.row(s, {"name": S.name_cell(m, s), "close": S.safe_cell(m, f"co:{s}:close"), "on": S.safe_cell(m, f"co:{s}:close_date"),
                      "ret": S.safe_cell(m, f"mkt:ret:{s}"), "pe": S.safe_cell(m, f"co:{s}:pe")}) for s in listed]
    table = S.table("closes", "Prices, the past year and P/E" + (", the largest by market value" if len(listed) == CLOSES_MAX else ""), cols, rows,
                    "The close and the P/E are at each company's latest close; the past year is the change of its share price over a year.",
                    priority=3, appendix=True)
    head = [S.ref_cell(m, "mkt:beat"), t(" of "), S.ref_cell(m, "mkt:n"), t(" companies beat the "), S.ref_cell(m, "mkt:bench:name"), t(" over the past year")]
    most, least = CLOSES_PAGE
    top = _behind(table.model_copy(update={"id": "closes_top", "title": "Prices, the past year and P/E, the largest by market value", "rows": rows[:most]}),
                  H.for_section("price", m))
    top = top.model_copy(update={"meta": {**top.meta, "least": min(least, len(rows))}})
    return S.section("price", "price", "The past year", head, [b, top, table])


# ---------- 30: one part ----------
BAR_KEYS = ("net", "roe")           # what a part's bars show when no company of it files the usual one


def part_keys(ctx: Ctx, syms: list[str], lender: bool) -> tuple[str, ...]:
    """The figures beside a part's companies: the usual ones, less any that none of them has (ov252, step 5: US banks and insurers, a column of
    "n.a." and one of dashes under "EBITDA margin" and "ROCE", and a foot that explained them), the next ones in their place."""
    have = lambda k: any(D.fig(ctx.model, s, k) is not None for s in syms)          # noqa: E731
    base = ("roa", "gnpa", "pb") if lender else ("ebitda", "roce", "pe")
    # ov r1 (consumer lenders: a bar for one company of five and "No figure" four times, with the net margin of all five on file): the bars are of the
    # first measure that half of them have
    half = lambda k: 2 * sum(1 for s in syms if D.fig(ctx.model, s, k) is not None) >= len(syms)          # noqa: E731
    first = next((k for k in (base[0], *BAR_KEYS) if half(k)), None) or next((k for k in (base[0], *BAR_KEYS) if have(k)), None)
    if first is None:
        return (*base, "cap")
    rest = [k for k in dict.fromkeys((*base, *((*BAR_KEYS, "pb", "pe") if first != base[0] or lender else ()))) if k != first and have(k)]
    # ov r1 (US hotel REITs: an "EBITDA margin" column of four dashes and one figure): a column that most of them have goes before one that few have
    rest = [k for k in rest if half(k)] or rest[:1 if len(syms) < 3 else 0]
    return (first, *rest[:2], "cap")


def part(ctx: Ctx, x) -> DocSection | None:
    """A part's page: how much of its sales its largest company makes, and its companies' figures beside it."""
    from .chain import LARGEST, TOP_N, _scatter, credit, does_line
    m = ctx.model
    lid = x.def_.id
    if not on(ctx, "analysis") or not usable(ctx, f"layer:{lid}:revenue:sum"):
        return None
    ordered = sorted(by_revenue(ctx, x.members), key=lambda s: -(refs.value(m, refs.in_part(m, s, "revenue")) or 0))
    top = ordered[0]
    share = f"co:{top}:share:{lid}"
    if not (D.fig(m, top, "revenue") or 0) > 0 or not refs.usable(m, share):
        return None
    lender = is_lender_layer(ctx, lid)
    keys = part_keys(ctx, ordered[:SHARE_ROWS], lender)
    vals = [v for s in ordered[:SHARE_ROWS] if (v := D.fig(m, s, keys[0])) is not None]
    most = max(vals, default=0.0)
    full = 5.0 if keys[0] == "roa" else 50.0
    while most > full:
        full *= 2
    cols = [{"id": k, "label": label(k)} for k in keys]
    cols[0]["max"] = full
    rows, said = [], []
    for s in ordered[:SHARE_ROWS]:
        line = does_line(ctx, s, entry=True)
        line = "" if line and BL.weak(line, m.companies[s].company.name) else line
        said.append((s, line))
        rows.append({"key": s, "name": S.name_cell(m, s), "sales": S.ref_cell(m, refs.in_part(m, s, "revenue")),
                     **({"share": S.ref_cell(m, own)} if refs.usable(m, own := f"co:{s}:share:{lid}") else {}),
                     "cells": {k: S.ref_cell(m, f"co:{s}:{k}") for k in keys}, **({"does": S.blurb_cell(m, s, line)} if line else {}), **({"theirs": True} if credit(ctx, [(s, line)]) else {})})
    med = f"layer:{lid}:{keys[0]}:median"
    does = ("has an income of", "have an income of") if lender else ("sells", "sell")                 # a lender has income, not sales
    short = _with_revenue(ctx, f"layer:{lid}:revenue:sum")
    lead = [t("Its "), *count_spans(ctx, f"layer:{lid}:members:count", f"company {does[0]}", f"companies {does[1]}"), t(" "),
            S.ref_cell(m, f"layer:{lid}:revenue:sum"), t(" in a year")] if not short else \
        [t("Of its "), short[1], t(" companies, "), short[0], t(f" {'has' if short[0]['value'] == 1 else 'have'} a revenue figure: "), S.ref_cell(m, f"layer:{lid}:revenue:sum"), t(" in a year")]
    if usable(ctx, med):
        lead += [t("; the median return on assets is " if keys[0] == "roa" else f"; the median {label(keys[0]) if label(keys[0])[1:2].isupper() else label(keys[0]).lower()} is "), S.ref_cell(m, med)]
    lead.append(t("."))
    lead += by_business(ctx, ordered[:SHARE_ROWS], " is in it by ", " are in it by ")
    if own := sum(1 for s in ordered[:SHARE_ROWS] if refs.own_part(m, s)):          # (₹36,279 cr of cigarettes beside the margin and the value of all of ITC)
        lead.append(t(" Its other figures here are the whole group's." if own == 1 else " Their other figures here are the whole groups'."))
    others = refs.value(m, f"pic:others:{lid}")
    ring = [t("Light ring: the other "), S.ref_cell(m, f"pic:others:{lid}"), t(" company" if others == 1 else " companies")] if others and others > 1 else \
        [t("Light ring: the other company")] if others == 1 else []
    foot = {"ebitda": f"{label('ebitda')}: what is left of each sale after running costs.", "roa": "Return on assets: the profit of a year on every unit of assets.",
            "net": f"Net margin: the profit left of each unit of {noun(lender)}."}.get(keys[0], f"{label(keys[0])}: a year's profit on the shareholders' own money.") + \
        " Market value is at the latest close."
    if by := credit(ctx, said):
        foot += " " + "".join(z["text"] for z in by)
    if len(ordered) > SHARE_MUST:
        foot += " Every company of the part is in the table at the back."
    # the two measures the old page set against one another, when they are not among the columns (a US part's net margin and ROE): two columns
    # more where the page has the width, else a line of words under the picture
    pair = (_scatter(ctx, lid, ordered[:TOP_N], lender) or {}).get("keys") or ()
    extra = [k for k in pair if k not in keys]
    wide = {"cols": [*cols[:-1], *[{"id": k, "label": label(k)} for k in extra], cols[-1]],
            "rows": [{**r, "cells": {**r["cells"], **{k: S.ref_cell(m, f"co:{r['key']}:{k}") for k in extra}}} for r in rows]}
    b = S.visual("part_share", f"part:{lid}", "Its largest company, and the others",
                 {**wide, "whole": S.ref_cell(m, f"layer:{lid}:revenue:sum"), "others": ring, "lead": lead, "foot": foot, "noun": noun(lender), "short": bool(short),
                  "must": min(SHARE_MUST, len(rows))},
                 "The blue circle is the largest company's sales, the light ring those of the others in the part, each counted whole; a row a company beside it.", min_h=3.8)
    beside: list[dict] = []
    if not fits(b):
        b = b.model_copy(update={"meta": {**b.meta, "cols": cols, "rows": rows}})
        if not extra or not fits(b):
            return None
        beside = [t(f"{label(extra[0])}{' and ' + label(extra[1]) if len(extra) > 1 else ''}, company by company: ")]
        for i, s in enumerate(ordered[:TOP_N]):
            beside += [t("; " if i else ""), S.name_cell(m, s), t(" ")]
            for j, k in enumerate(extra):
                beside += ([t(" and ")] if j else []) + [S.ref_cell(m, f"co:{s}:{k}")]
        beside.append(t(". "))
    blocks = [b]
    what = [w for w in (LT.what(m, lid), LT.scope(m, lid), LT.role_line(m, lid)) if w]
    spans = beside + ([t(" ".join(what))] if what else [])
    if x.adjacent:
        spans.append(t((" " if spans else "") + "Listed with it but not counted: "))
        for i, s_ in enumerate(by_revenue(ctx, x.adjacent)[:LARGEST]):
            spans += ([t(", ")] if i else []) + [S.name_cell(m, s_)]
        spans.append(t((" and others" if len(x.adjacent) > LARGEST else "") + " (why is in the lists at the back)."))
    if spans:
        blocks.append(S.words(f"what:{lid}", spans, priority=3))
    head = [S.name_cell(m, top), t(" is the one company with a revenue figure in "), S.layer_cell(m, lid), t(", "), S.ref_cell(m, f"co:{top}:revenue")] \
        if short and short[0]["value"] == 1 else [t("Of the "), short[0], t(" companies with a revenue figure, "), S.name_cell(m, top), t(" has "), S.ref_cell(m, share), *of_part(ctx, lid, noun(lender), named=False, sym=top)] if short else \
        [S.name_cell(m, top), t(" has "), S.ref_cell(m, share), *of_part(ctx, lid, noun(lender), sym=top)]
    return S.section(f"layer:{lid}", "layer", x.def_.name, head, blocks)


# ---------- 31: one company ----------
YEAR_KEYS = ("sales", "ebitda", "net", "profit", "roa", "gnpa", "cfo", "debt")
YEAR_LABELS = {"sales": "Revenue", "ebitda": "EBITDA margin", "net": "Net margin", "profit": "Net profit", "roa": "Return on assets", "gnpa": "Gross NPA",
               "cfo": "Cash from operations", "debt": "Debt"}


def company(ctx: Ctx, sym: str) -> DocSection | None:
    """One of the largest companies: its share price over its net profit, on the same years."""
    m = ctx.model
    if not on(ctx, "analysis"):
        return None
    line = D.shown_closes(m, sym)
    years = D.profit_years(m, sym)
    priced = len(line) >= 12
    if len(years) < 3 or not (priced or D.market(m).get("px")):
        return None
    mc = m.companies[sym]
    lid = mc.decision.layer_id
    bars = [{"label": y.period.label, "end": D.year_end(y.period.label), "value": y.value, "cell": S.ref_cell(m, f"co:{sym}:hist:profit:{y.period.label}")}
            for y in years]
    foot: list[dict] = []

    def say(key: str, before: str, after: str = "") -> None:
        if refs.usable(m, f"co:{sym}:{key}"):
            foot.extend([t(("  " if foot else "") + before), S.ref_cell(m, f"co:{sym}:{key}"), t(after + ".")])
    say("cap", "Worth ")
    if is_lender_layer(ctx, lid):
        say("roa", "Earns ", " on its assets")
        say("nii_assets", "Interest income, net, is ", " of its assets")
        say("gnpa", "Gross bad loans ")
        say("pb", "P/B ")
    else:
        say("ebitda", "Keeps ", " of each sale before interest, tax and wear (EBITDA margin)")
        say("roce", "Earns ", " on the capital it uses (ROCE)")
    say("pe", "P/E ")
    say("roe", "Return on shareholders' money ")
    share = f"co:{sym}:share:{lid}"
    whole = [h for h in (mc.figures.history or {}).get("sales") or [] if h.value is not None and h.period is not None and D.year_end(h.period.label)][-5:]
    if len(whole) < 2 or refs.display(m, f"co:{sym}:revenue") != refs.display(m, f"co:{sym}:hist:sales:{whole[-1].period.label}"):
        say("revenue", "Revenue in the latest year ")
    if len(whole) >= 2:
        a, z = whole[0].period.label, whole[-1].period.label
        foot += [t("  Revenue went from "), S.ref_cell(m, f"co:{sym}:hist:sales:{a}"), t(f" in {a} to "), S.ref_cell(m, f"co:{sym}:hist:sales:{z}"), t(f" in {z}.")]
    if refs.usable(m, share):
        some = _with_revenue(ctx, f"layer:{lid}:revenue:sum")
        foot += [t("  It has "), S.ref_cell(m, share), *of_part(ctx, lid, "revenue", some=some[0] if some else None, sym=sym), t(".")]
    does = ctx.blurbs.get(sym) or ""
    if not priced:                                # the others have theirs drawn; with nobody's closes kept the pages stay as they were
        return _company_years(ctx, sym, whole, years, foot, does)
    meta = {"line": [{"date": d, "value": v} for d, v in line], "bars": bars, "last": S.ref_cell(m, f"mkt:last:{sym}"), "last_on": S.ref_cell(m, f"mkt:last_on:{sym}"),
            "high": S.ref_cell(m, f"mkt:high:{sym}"), "high_on": max(line, key=lambda p: (p[1], p[0]))[0], "foot": foot,
            "lead": [S.blurb_cell(m, sym, does)] if does else [t("Its share price, over the net profit it filed for each year.")]}
    b = S.visual("price_profit", f"price_profit:{sym}", "Share price over net profit", meta,
                 "The line is the share price; under it, a bar a year, the net profit filed for the year that ends there.", min_h=4.0)
    if not fits(b):
        return None
    name = S.name_cell(m, sym)
    if refs.usable(m, f"mkt:np_x:{sym}") and refs.usable(m, f"mkt:px_x:{sym}"):
        head = [name, t(": since "), S.ref_cell(m, f"mkt:from:{sym}"), t(" profit is "), S.ref_cell(m, f"mkt:np_x:{sym}"), t(" times as large, the share price "),
                S.ref_cell(m, f"mkt:px_x:{sym}"), t(" times")]
    elif refs.usable(m, f"mkt:px_x:{sym}"):
        head = [name, t(": the share price is "), S.ref_cell(m, f"mkt:px_x:{sym}"), t(" times what it was in "), S.ref_cell(m, f"mkt:from:{sym}"),
                t("; the latest year's net profit is "), bars[-1]["cell"]]
    else:
        head = [name, t(": a net profit of "), bars[-1]["cell"], t(f" in {bars[-1]['label']}")]
    return S.section(f"profile:{sym}", "profile", name["text"], head, [b])


def _company_years(ctx: Ctx, sym: str, sales: list, years: list, foot: list[dict], does: str) -> DocSection | None:
    """rel247 (the owner's Private banks deck: IndusInd Bank and IDFC First Bank on old small charts): a company with too few closes stored for its price's
    line: the same page as its neighbours, with a stair of its
    filed revenue where their price is, the profit or the loss of each year under it; its profit alone where fewer than two years of revenue are."""
    m = ctx.model
    at = {h.period.label: h for h in sales if h.value > 0}
    kept = [y for y in years if y.period.label in at]
    tall = kept if len(kept) >= 2 else []
    if not tall and any(y.value <= 0 for y in years):
        return None
    cells = {y.period.label: S.ref_cell(m, f"co:{sym}:hist:profit:{y.period.label}") for y in years}
    rows = [{"label": y.period.label, "top": S.ref_cell(m, f"co:{sym}:hist:sales:{y.period.label}"), "low": cells[y.period.label]} for y in tall] or \
        [{"label": y.period.label, "top": cells[y.period.label], "low": None} for y in years]
    b = S.visual("price_profit", f"years_profit:{sym}", "Revenue over net profit", {
        "years": rows, "names": ["Revenue", "", "Net profit"] if tall else ["Net profit", "", ""], "style": "steps", "foot": foot,
        "lead": [S.blurb_cell(m, sym, does)] if does else [t("What it filed for each year.")]},
        "A step is a year's revenue; under it, the year's net profit on a ground line of its own, a loss below it." if tall else "A step is a year's net profit.", min_h=4.0)
    if not fits(b):
        return None
    name, z = S.name_cell(m, sym), (tall or years)[-1]
    when = t(f" in {z.period.label}")
    head = [name, t(": a net loss"), when] if z.value < 0 else [name, t(": a net profit of "), cells[z.period.label], when]
    return S.section(f"profile:{sym}", "profile", name["text"], head, [b])


MONTHS_SAID = ("", "one month", "two months", "three months", "four months", "five months", "six months", "seven months", "eight months", "nine months",
               "ten months", "eleven months", "twelve months", "thirteen months", "fourteen months", "fifteen months", "sixteen months",
               "seventeen months", "eighteen months")


def _year_words(lb: str) -> str:
    """A period's label in words: "Mar 2023 15m" (a longer or shorter year) as "Mar 2023, fifteen months"."""
    base, _, tail = lb.rpartition(" ")
    n = int(tail[:-1]) if base and tail.endswith("m") and tail[:-1].isdigit() else 0
    return lb if not n else f"{base}, {MONTHS_SAID[n]}" if n < len(MONTHS_SAID) else f"{base}, a longer period"


def years_behind(ctx: Ctx, sections: list) -> list:
    """The pictured companies' filed years, YEARS_PAGE companies to a table, each table behind the last of its companies' pages."""
    drawn = [i for i, s in enumerate(sections) if s.blocks[0].id.startswith(("price_profit:", "years_profit:"))]
    n = max(1, -(-len(drawn) // YEARS_PAGE))
    cuts = [round(k * len(drawn) / n) for k in range(n + 1)]
    out = list(sections)
    for k, (a, e) in enumerate(zip(cuts, cuts[1:])):
        syms = [sections[i].id.split(":", 1)[1] for i in drawn[a:e]]
        t_ = company_years(ctx, syms) if syms else None
        if t_ is None:
            continue
        names = [S.name_cell(ctx.model, s) for s in syms]
        head = (commas(names[:-1]) + [t(" and ")] if len(names) > 1 else []) + names[-1:] + [t(": the filed years behind the pictures" if len(names) > 1
                                                                                              else ": the filed years behind the picture")]
        t_ = _behind(t_.model_copy(update={"id": f"company_years:{k}" if k else "company_years"}), head, "The largest companies, filed years")
        at = drawn[e - 1]
        out[at] = out[at].model_copy(update={"blocks": [*out[at].blocks, t_]})
    return out


def company_years(ctx: Ctx, syms: list[str], priority: int = 3):
    """The pictured companies' filed years, a row a year under each one's name: every year of every measure the old small charts drew."""
    m = ctx.model
    rows, used = [], []
    for s in syms:
        mc = m.companies[s]
        lender = is_lender_layer(ctx, mc.decision.layer_id)
        hist = mc.figures.history or {}
        keys = [k for k in YEAR_KEYS if not (lender and k in ("cfo", "debt", "ebitda"))]          # a lender's cash is its deposits' and loans' (D19)
        labels: list[str] = []
        got: dict[str, dict] = {}
        for k in keys:
            for h in [h for h in hist.get(k) or [] if h.value is not None and h.period is not None][-5:]:
                got.setdefault(h.period.label, {})[k] = S.ref_cell(m, f"co:{s}:hist:{k}:{h.period.label}")
                if h.period.label not in labels:
                    labels.append(h.period.label)
                if k not in used:
                    used.append(k)
        labels.sort(key=lambda lb: (D.year_end(lb.rsplit(" ", 1)[0] if lb.count(" ") > 1 else lb) or "", lb))
        if labels:
            rows.append(S.row(f"band:{s}", {"year": S.name_cell(m, s)}, band=True))
            rows += [S.row(f"{s}:{lb}", {"year": S.text_cell(_year_words(lb)), **got[lb]}) for lb in labels]
    if not rows:
        return None
    cols = [S.col("year", "Year to")] + [S.col(k, YEAR_LABELS[k], True) for k in YEAR_KEYS if k in used]
    return S.table("company_years", "The largest companies, their filed years", cols, rows, "Each company's own filed figures for the year ending in the month named.",
                   priority=priority)


# ---------- 32: the parts as one flow ----------
def flow(ctx: Ctx, stages: list[dict]) -> object | None:
    from .chain import LARGEST
    m = ctx.model
    if not on(ctx, "analysis") or not usable(ctx, "theme:revenue:sum") or not FLOW_PARTS[0] <= len(stages) <= FLOW_PARTS[1]:
        return None
    if any((raw(ctx, f"layer:{s['key']}:revenue:sum") or 0) < 0 for s in stages):
        return None
    parts = []
    for s in stages:
        ref = f"layer:{s['key']}:revenue:sum"
        n = count_spans(ctx, f"layer:{s['key']}:members:count", "company", "companies")
        top = [S.name_cell(m, c) for c in by_revenue(ctx, [c for c in D.layer_of(m, s["key"]).members if usable(ctx, f"co:{c}:revenue")])[:LARGEST]]
        one = raw(ctx, f"layer:{s['key']}:members:count") == 1
        start = "Its " if one else "Largest of " if top else "With "
        if some := _with_revenue(ctx, ref) if top else None:
            # ov r1 (Real estate: "Largest of 7 companies: Property Share Platina, Property Share Titania", the large office trusts with no figure stored)
            start = "The one of " if some[0]["value"] == 1 else "Largest of the "
            n = [*([] if some[0]["value"] == 1 else [some[0], t(" of ")]), n[0] if n[0]["value"] == some[1]["value"] else some[1], t(" companies with a figure")]
        text = [t(start), *n, *([t(": "), *commas(top)] if top else []), t("." if usable(ctx, ref) or not (why := size_why(ctx, s["key"])) else f". {why[0].upper()}{why[1:]}.")]
        parts.append({"key": s["key"], "name": s["name"], "words": text, "cell": S.ref_cell(m, ref) if usable(ctx, ref) else t("No revenue figure")})
    lender = theme_margin_key(ctx) == "roa" or mostly_lenders(ctx, [s["key"] for s in stages])
    short = _with_revenue(ctx, "theme:revenue:sum")
    lead = [*([t("Together the "), short[0], t(" of "), short[1], t(" companies with a revenue figure ")] if short else [t("Together the companies ")]),
            t("have an income of " if lender else "sell "), S.ref_cell(m, "theme:revenue:sum"),
            t(f" in a year. The thicker the band, the more its companies {'take in' if lender else 'sell'}, counted whole.")]          # ov r1: an insurer's income is its investments' too
    b = S.visual("parts_flow", "chain", "What the companies of each part sell", {"parts": parts, "total": S.ref_cell(m, "theme:revenue:sum"),
                                                                "count": [short[0], t(" companies")] if short else count_spans(ctx, "theme:members:count", "company", "companies"), "lead": lead, "noun": noun(lender)},
                 "Each band is a part of the theme, as thick as the sales of the companies in it, counted whole, in the latest year; beside it, the largest of them.", min_h=3.8)
    return b if fits(b) else None


def _with_revenue(ctx: Ctx, ref: str) -> tuple[dict, dict] | None:
    """(how many have the figure, of how many) when a total lacks some of the companies counted, else None: "its 45 companies sell $80 m" was said of
    a part where most have no revenue at all (Gold miners' explorers)."""
    a = ctx.model.aggregates.get(ref)
    return (S.ref_cell(ctx.model, f"{ref}#n"), S.ref_cell(ctx.model, f"{ref}#of")) if a is not None and a.of and a.n < a.of else None


# ---------- 38: the note ----------
def note(ctx: Ctx, unit: str) -> tuple[list[dict], object] | None:
    """The margin bridge as a note of 100 cut in three (the guide's "where each rupee goes")."""
    m = ctx.model
    steps = ("bridge_costs", "bridge_below", "bridge_net")
    vals = [raw(ctx, f"pic:of100:{k}") for k in steps]
    if not on(ctx, "guide") or any(v is None or v < 0 for v in vals) or abs(sum(vals) - 100.0) > 1.0:
        return None
    names = ("Materials, wages and other running costs", "Wear of plant, interest and tax", "Profit kept")
    cuts = [{"key": k, "name": n, "cell": S.ref_cell(m, f"pic:of100:{k}")} for k, n in zip(steps, names)]
    lead = [t("The "), S.ref_cell(m, "theme:bridge_net:weighted#n"), t(" companies that file every figure, together, in the latest year: with revenue as "), S.ref_cell(m, "theme:bridge_revenue:weighted"),
            t(", "), S.ref_cell(m, "theme:bridge_costs:weighted"), t(" goes on running costs and "), S.ref_cell(m, "theme:bridge_below:weighted"),
            t(" on the wear of plant (depreciation), interest and tax; "), S.ref_cell(m, "theme:bridge_net:weighted"), t(" is kept as net profit.")]
    left = [t("So before wear, interest and tax, "), S.ref_cell(m, "pic:of100:bridge_ebitda"), t(" is left. That is the EBITDA margin, "),
            S.ref_cell(m, "theme:bridge_ebitda:weighted"), t(".")]
    foot: list[dict] = []
    if usable(ctx, "theme:ebitda:median"):
        med, all_ = raw(ctx, "theme:ebitda:median"), raw(ctx, "theme:bridge_ebitda:weighted")
        foot = [t("The middle company alone has an EBITDA margin of "), S.ref_cell(m, "theme:ebitda:median"), t(".")]
        if abs(all_ - med) >= 0.5:
            foot.append(t(" Weighted by what they sell, the companies together keep " + ("more." if all_ > med else "less.")))
    b = S.visual("hundred_note", "costs_bridge", f"Of each {unit} of revenue, where it goes",
                 {"cuts": cuts, "whole": S.ref_cell(m, "pic:hundred"), "lead": lead, "left": left, "foot": foot},
                 "The whole note is the companies' revenue; each cut is as wide as its share of it.", min_h=2.9)
    if not fits(b):
        return None
    head = [t("Of a "), S.ref_cell(m, "pic:hundred"), t(" note paid to the companies, "), S.ref_cell(m, "pic:of100:bridge_net"), t(" is kept as profit; "),
            S.ref_cell(m, "pic:of100:bridge_costs"), t(" goes on running costs")]
    return head, b


# ---------- 39: the year ----------
def apart(quarters: list[dict]) -> str:
    """ov r1 (Real estate: 26.9%, 22.7%, 22.8% and 23.5% of a year are 95.9% of it): each quarter's share is of its own middle company; said where the four
    printed don't come to a hundred."""
    return "" if abs(sum(q.get("value") or 0 for q in quarters) - 100) < 0.15 else " Each share is the middle company's for that quarter, so the four don't add up to a full year."


def dial(ctx: Ctx, bid: str, quarters: list[dict], priority: int = 1):
    m = ctx.model
    if not on(ctx) or len(quarters) != 4 or any((q.get("value") or 0) <= 0 for q in quarters):
        return None
    qs = [{**q, "name": H.QUARTER_MONTHS[f"Q{q['q']}"]} for q in quarters]
    lead = [t("The share of a year's sales that each three months bring, for the median of "), S.ref_cell(m, "lens:seasonality:n"),
            t(" company." if refs.value(m, "lens:seasonality:n") == 1 else " companies.")]
    foot = [t("Dashed ring: "), S.ref_cell(m, "pic:level"), t(", what every quarter would bring in a perfectly level year.")]
    b = S.visual("year_dial", bid, "The share of a year's revenue that each three months bring", {"quarters": qs, "level": S.ref_cell(m, "pic:level"),
                                                                                              "lead": lead, "foot": foot},
                 "Each quarter of the dial is three months; the further out it reaches, the more of the year's sales they bring." + apart(quarters),
                 priority=priority, min_h=3.6)
    return b if fits(b) else None


__all__ = ["on", "fits", "streets", "value_map", "place_findings", "profit_pool", "economics_table", "year", "part", "company", "company_years", "flow",
           "note", "dial"]
