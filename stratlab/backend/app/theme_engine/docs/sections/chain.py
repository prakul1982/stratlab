"""F: the value chain (every part with a company counted, its count, size and largest companies; the parts with none named in one line)
and one page for each large part (design round 1): its largest companies with their figures and what each does, beside a picture of them
(their revenue, or where they stand on margin and return, in turn from page to page), what the part does, and who is listed with it.
Every company of every part, with its figures, is in the appendix; a part with fewer than OWN_MIN companies counted, or past the OWN_MAX
largest, is read on the value chain's page and in the appendix (it had a half-empty page of its own), unless it is the largest part or holds
one of the theme's largest companies (rel236)."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from ...narrative import layer_text as LT
from .. import refs
from .. import spec as S
from .... import what_it_does as W
from ...narrative import blurbs as BL
from ...narrative.text import short_name
from .base import (LEADERS, Ctx, by_revenue, counted_layers, in_words, is_lender_layer, label, largest_companies, raw, shown_layers, size_why, sized_layers,
                   theme_margin_key, usable)

TOP_N = 5            # the largest companies a part's page shows (all of them are in the appendix)
OWN_MIN = 3          # a part has a page of its own from this many companies counted
FIGURES = ("ebitda", "net", "roce", "roa", "pe", "pb", "cap")        # besides revenue, what a part's page says of a company
OWN_MAX = 6          # at most this many parts have a page of their own, the largest by revenue
LARGEST = 3          # the largest companies the value chain names under each part
DOES = 3             # the largest companies whose own line a part's page prints
TABLE_PARTS = 6      # the value chain's page prints the parts' sizes in a table up to this many parts


def counted_shown(ctx: Ctx) -> list:
    """The parts with a company counted, in the chain's order."""
    return [x for x in shown_layers(ctx) if x.members]


DOES_CHARS = 150     # a card's line, at most (polish171: 130 left the largest companies' lines out)


def entry_line(ctx: Ctx, sym: str) -> str:
    """The encyclopedia's sentence of a company with no line of its own, where it fits a card and holds no figure: printed only with its address (`layer`)."""
    from ...narrative.text import figures_in, without_name
    mc, t = ctx.model.companies.get(sym), (ctx.entries.get(sym) or {}).get("text") or ""
    name = mc.company.name if mc else sym
    t = W.short_of_seat(t, name, sym) if t else ""
    return t if t and len(t) <= DOES_CHARS and not figures_in(without_name(t, name)) and not BL.weak(t, name) else ""


def credit(ctx: Ctx, lines: list[tuple[str, str]]) -> list[dict]:
    """The address of each encyclopedia sentence among a page's lines, and its licence; [] when every line is a company's own."""
    theirs = [s_ for s_, t in lines if t and s_ in ctx.entries and t == entry_line(ctx, s_)]
    names = [x_ for i, s_ in enumerate(theirs) for x_ in ([{"text": " and " if i == len(theirs) - 1 else ", "}] if i else []) + [{**S.name_cell(ctx.model, s_), "url": ctx.entries[s_]["url"]}]]
    return [{"text": "The line on " if len(names) == 1 else "The lines on "}, *names, {"text": " is from Wikipedia, CC BY-SA." if len(names) == 1 else " are from Wikipedia, CC BY-SA."}] if names else []


def does_line(ctx: Ctx, sym: str, entry: bool = False) -> str:
    """The company's line for "What the largest do": its first plain line that fits a card, else the first that fits once cut to a clause
    (blurbs.trimmed); with none, the largest businesses it reports, said as that
    (what_it_does.from_fields; its industry is left to its own deck: the part it stands in says more). rel236: a later line is taken for being shorter
    only when it is of the business its first line says (AMD's was its networking, not its processors)."""
    mc = ctx.model.companies.get(sym)
    name = mc.company.name if mc else sym
    cands = list(ctx.lines.get(sym) or []) or ([ctx.blurbs[sym]] if ctx.blurbs.get(sym) else [])
    cands = [c for c in cands if c]
    for c in cands:
        # ov r1 (Newmont in Gold miners: "is also engaged in the production of copper"): a line that adds to one not printed is never the card's
        if (t := BL.short(c, DOES_CHARS)) and (c is cands[0] or (" also " not in t and (BL.same_business(cands[0], t, name)
                                                                        or not BL.trimmed(cands[0], DOES_CHARS, name)))):
            return t
    for c in cands:
        # round 38 (Ternium: "also supports the development of its communities", its first line too long for the card): nor when it is cut
        if (c is cands[0] or " also " not in c) and (t := BL.trimmed(c, DOES_CHARS, name)) and W.fits(t, name, sym):          # a cut is printed only where what is left proves itself
            return t
    if mc is None:
        return ""
    if entry and (t := entry_line(ctx, sym)):
        return t
    parts = sorted((g for g in mc.company.segments if g.name and g.share_pct is not None), key=lambda g: -g.share_pct)
    for n in (len(parts), 1) if len(parts) > 1 else ():          # both of them where they fit the card
        t = W.from_fields(short_name(name), [], [g.name for g in parts[:n]], ctx.model.header.region)
        if t and len(t) <= DOES_CHARS:
            return t
    return ""


def own_page_layers(ctx: Ctx) -> list:
    """The parts with a page of their own: OWN_MIN or more companies counted that have figures to show, the OWN_MAX largest by revenue, in the chain's order; the largest
    part, and one that holds a company among the theme's LEADERS largest, from two companies on (rel236: Defence's largest part, Hindustan
    Aeronautics and one more, had none)."""
    sized, lead = sized_layers(ctx), set(largest_companies(ctx, LEADERS))
    # a page of a part is of its companies' figures: one whose companies have too few of them (the Gold miners deck's explorers, a page of names and
    # dashes) has no page, its companies are in the tables at the back
    told = {x.def_.id: sum(1 for s in x.members if usable(ctx, f"co:{s}:revenue") or sum(usable(ctx, f"co:{s}:{k}") for k in FIGURES) > 1) for x in sized}
    must = {x.def_.id for x in sized if told[x.def_.id] > 1 and (x is sized[0] or lead & set(x.members))}
    can = [x for x in sized if x.def_.id in must or (told[x.def_.id] >= OWN_MIN and x in counted_layers(ctx))]
    can.sort(key=lambda x: x.def_.id not in must)
    keep = {x.def_.id for x in can[:OWN_MAX]}
    return [x for x in ctx.model.layers if x.def_.id in keep]


def _names(ctx: Ctx, syms: list[str]) -> str:
    return ", ".join(S.name_cell(ctx.model, s)["text"] for s in syms)


def value_chain(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    shown = counted_shown(ctx)
    if not shown:
        ctx.omit("value_chain", "the model has no layer with a member counted")
        return None
    st = []
    for x in shown:
        lid = x.def_.id
        sub = S_count(ctx, f"layer:{lid}:members:count", "company counted", "companies counted")
        if usable(ctx, f"layer:{lid}:revenue:sum"):
            sub += [{"text": ", revenue "}, S.ref_cell(m, f"layer:{lid}:revenue:sum")]
        elif why := size_why(ctx, lid):
            sub += [{"text": f"; {why}"}]          # sweep198: a part with no total says why, never a silent blank
        # ov252: "Largest: American Integrity, Assurant, Allstate" was the alphabet's order: a part with no revenue figure names some, and says so
        known = [s for s in x.members if usable(ctx, f"co:{s}:revenue")]
        top = by_revenue(ctx, known or x.members)[:LARGEST]
        st.append({"key": lid, "name": x.def_.name, "text": S.text_cell(("Largest: " if known else "Among them: ") + _names(ctx, top) if top else ""), "sub": sub})
    # design round 1: the stages carry each part's count, revenue and largest companies; each part's market value is on the valuation
    # page and its margin on the economics page, so the table of the parts' sizes is not repeated here (the guide prints it: chain_table)
    from . import pictures as P
    drawn = P.flow(ctx, st)
    # ov r1 ("In the order goods and services move: Large hospital networks, then Regional hospital groups, then ... Diagnostic lab chains"): most themes' parts
    # stand side by side, and nothing the engine holds says that one sells to the next, so no page says it
    blocks = [drawn] if drawn is not None else [S.visual("value_chain", "chain", "The parts and their largest companies", {"stages": st, "members": [x["key"] for x in st]},
                       "Each arrow is one part of the theme; under it, its companies counted, their "
                       "revenue and the largest of them.", min_h=1.6)]
    if sum(not x.def_.no_business() for x in shown) <= TABLE_PARTS and (t := chain_table(ctx)) is not None:          # ov266: "Other companies" is a list, no seventh part
        blocks.append(t if drawn is None else t.model_copy(update={"priority": 3}))          # a few parts: their sizes in a table under the arrows (many parts: the arrows fill the page)
    empty = [x for x in shown_layers(ctx) if not x.members]
    if empty:                   # a part with no company counted: named in one line, its listed companies in the appendix
        spans: list[dict] = [{"text": "Named with the theme but with no company counted: "}]
        for i, x in enumerate(empty):
            if i:
                spans.append({"text": "; "})
            spans += [S.layer_cell(m, x.def_.id), {"text": " ("}] + S_count(ctx, f"model:listed:{x.def_.id}", "company listed", "companies listed") \
                + [{"text": ")"}]
        spans.append({"text": ". Their companies are in the appendix."})
        blocks.append(S.words("chain_empty", spans, priority=3))
    return S.section("value_chain", "value_chain", "The value chain", H.for_section("value_chain", m), blocks)


def chain_table(ctx: Ctx, compact: bool = False) -> "S.Block | None":
    """Each part's size: companies counted (and listed), revenue, market value and median margin, a row a part with a company counted;
    `compact` (half a page wide, beside a chart): counted, revenue and median margin only, so a part's name keeps to two lines."""
    m = ctx.model
    shown = counted_shown(ctx)
    if not shown:
        return None
    any_listed = any(x.adjacent for x in shown) and not compact
    mk = theme_margin_key(ctx)        # design round 3: one measure down the column
    if not any(usable(ctx, f"layer:{x.def_.id}:{mk}:median") for x in shown) and any(usable(ctx, f"layer:{x.def_.id}:net:median") for x in shown):
        mk = "net"                    # ov r1 (US REITs: "Median EBITDA margin", seven dashes and a "few"): the margin the parts have
    cols = [S.col("part", "Part"), S.col("n", "Companies counted", True)] + \
        ([S.col("listed", "Listed, not counted", True)] if any_listed else []) + \
        [S.col("revenue", "Revenue", True), S.col("cap", "Market value", True), S.col("margin", f"Median {in_words(label(mk))}", True)]
    rows = []
    for x in shown:
        lid = x.def_.id
        cells = {"part": S.layer_cell(m, lid), "n": S.ref_cell(m, f"layer:{lid}:members:count")}
        if any_listed:
            cells["listed"] = S.ref_cell(m, f"model:listed:{lid}")
        cells.update({"revenue": S.safe_cell(m, f"layer:{lid}:revenue:sum"), "cap": S.safe_cell(m, f"layer:{lid}:cap:sum"),
                      "margin": S.safe_cell(m, f"layer:{lid}:{mk}:median")})
        if compact:
            cells.pop("cap")
        rows.append(S.row(lid, cells, note=label(mk)))
    if compact:
        cols = [c for c in cols if c["id"] != "cap"]
    return S.table("chain_table", "Each part's size", cols, rows,
                   LT.no_median(m))


def S_count(ctx: Ctx, ref: str, one: str, many: str) -> list[dict]:
    from .base import count_spans
    return count_spans(ctx, ref, one, many)


def _member_row(ctx: Ctx, sym: str, lid: str, lender: bool) -> dict:
    m = ctx.model
    keys = ("revenue", "roa", "gnpa", "pb", "cap") if lender else ("revenue", "ebitda", "roce", "pe", "cap")
    cells = {"name": S.name_cell(m, sym)}
    for k in keys:
        cells[k] = S.ref_cell(m, f"co:{sym}:{k}")
    return S.row(sym, cells)


PAIRS = (("ebitda", "roce"), ("net", "roe"), ("roe", "pb"), ("net", "pe"))         # where a maker's companies stand, the first pair they have
LENDER_PAIRS = (("roa", "pb"), ("roe", "pb"), ("roa", "pe"))
_ABOUT = {"ebitda": "earns more on its sales", "net": "keeps more of its sales", "roce": "earns more on the capital it uses",
          "roe": "earns more on its shareholders' money", "roa": "earns more on its assets", "pb": "is valued more on its book",
          "pe": "is valued more on its earnings"}


def _scatter(ctx: Ctx, lid: str, syms: list[str], lender: bool) -> dict | None:
    """Where the part's largest companies stand on two of their measures: the first pair at least three of them have (a maker: EBITDA
    margin against ROCE, else net margin against ROE, ...; a lender: return on assets against P/B, ...); None when no pair has three."""
    m = ctx.model
    for xk, yk in (LENDER_PAIRS if lender else PAIRS):
        pts, dropped = [], []
        for s in syms:
            x, y = raw(ctx, f"co:{s}:{xk}"), raw(ctx, f"co:{s}:{yk}")
            if x is None or y is None:
                dropped.append({"member": s, "why": f"no {label(xk) if x is None else label(yk)}"})
                continue
            pts.append({"key": s, "name": S.name_cell(m, s)["text"], "x": x, "y": y, "size": raw(ctx, f"co:{s}:revenue"),
                        "cells": {"x": S.ref_cell(m, f"co:{s}:{xk}"), "y": S.ref_cell(m, f"co:{s}:{yk}")}})
        if len(pts) < 3:
            continue
        mult = yk in ("pb", "pe")
        return {"points": pts, "x_label": f"{label(xk)} (%)" if mult else label(xk), "y_label": f"{label(yk)} (x)" if mult else label(yk),
                "unit": "" if mult else "%", "members": [p["key"] for p in pts], "dropped": dropped, "table": f"members:{lid}",
                "label": [p["name"] for p in pts], "keys": (xk, yk)}
    return None


def layer(ctx: Ctx, x, scatter: bool = False) -> DocSection | None:
    m = ctx.model
    lid = x.def_.id
    if not x.members:
        ctx.omit("layer", "no member counted", f"layer:{lid}")
        return None
    from . import pictures as P
    if (got := P.part(ctx, x)) is not None:
        return got                  # deck241: the part's largest company against the others; the page below when it can't be drawn
    lender = is_lender_layer(ctx, lid)
    keys = ("revenue", "roa", "gnpa", "pb", "cap") if lender else ("revenue", "ebitda", "roce", "pe", "cap")
    ordered = by_revenue(ctx, x.members)
    top = ordered[:TOP_N]
    rows = [_member_row(ctx, s, lid, lender) for s in top]
    blocks = []
    sc = _scatter(ctx, lid, top, lender) if scatter else None
    if sc is not None:
        xk, yk = sc.pop("keys")
        blocks.append(S.visual("scatter", f"stand:{lid}", f"{label(xk)} against {label(yk)}, the largest companies", sc,
                               f"A dot a company: further right {_ABOUT[xk]}, higher {_ABOUT[yk]}; the dashed lines are the medians of the companies drawn.",
                               excluded_note=S.sentence("; ".join(sorted({d['why'] for d in sc['dropped']}))), span=6))
    else:
        with_rev = [s for s in top if refs.usable(m, f"co:{s}:revenue")]
        dropped = [{"member": s, "why": "no revenue figure"} for s in top if s not in with_rev]
        items = []
        for s in with_rev:
            share = f"co:{s}:share:{lid}"
            items.append({"key": s, "name": S.name_cell(m, s)["text"], "value": raw(ctx, refs.in_part(m, s, "revenue")),
                          "cell": S.ref_cell(m, refs.in_part(m, s, "revenue")), **({"share": S.ref_cell(m, share)} if refs.usable(m, share) else {})})
        if items:
            blocks.append(S.visual("share_bars", f"leaders:{lid}", "The largest by revenue", {"items": items, "top_n": TOP_N,
                                                                                             "members": with_rev, "dropped": dropped,
                                                                                             "table": f"members:{lid}"},
                                   "Each bar is one company's revenue in its latest year; the largest, first, is in the accent colour.",
                                   excluded_note=S.sentence("; ".join(sorted({d['why'] for d in dropped}))), span=6))
    cols = [S.col("name", "Company")] + [S.col(k, label(k), True) for k in keys]
    more = len(ordered) > len(top)
    blocks.append(S.table(f"members:{lid}", "Its largest companies" if more else "Its companies", cols, rows,
                          "Figures are each company's latest filed year; market value is at the latest close." +
                          (" Every company of the part, with its figures, is in the appendix." if more else ""), span=6))
    # polish171 (live: Narayana's line printed where Apollo's, the largest, was too long; Jana's where AU's was): the largest first, each by
    # its best line that fits a card, else its next stored line, else that line to a clause that fits; only then a smaller company
    lines = [(s_, t) for s_, t in ((s_, does_line(ctx, s_, entry=True)) for s_ in top) if t][:DOES]
    if lines:
        blocks.append(S.visual("icons", f"does:{lid}", "What the largest do",
                               {"items": [{"key": s_, "title": S.name_cell(m, s_), "text": S.blurb_cell(m, s_, t)} for s_, t in lines],
                                "cols": 3}, "Each company in its own words, said of it by name; a company whose words say nothing plain has no line here.",
                               priority=2, min_h=1.2))
        if by := credit(ctx, lines):          # the encyclopedia's sentences carry its address and licence
            blocks.append(S.words(f"credit:{lid}", by, priority=2))
    what = [t for t in (LT.what(m, lid), LT.scope(m, lid), LT.role_line(m, lid)) if t]
    spans = [{"text": " ".join(what)}] if what else []
    if by := P.by_business(ctx, top, " is counted in it by ", " are counted in it by "):          # (the table above prints the whole group)
        spans += by if spans else [{"text": by[0]["text"].lstrip()}, *by[1:]]
    if x.adjacent:
        # sweep198 (US consumer retail: "Listed with it but not counted: ..., 707 Cayman Holdings" failed C1, P0): each company is said by
        # its name span, its digits part of the name, never a figure
        names = by_revenue(ctx, x.adjacent)[:LARGEST]
        spans.append({"text": (" " if spans else "") + "Listed with it but not counted: "})
        for i, s_ in enumerate(names):
            if i:
                spans.append({"text": ", "})
            spans.append(S.name_cell(m, s_))
        spans.append({"text": (" and others" if len(x.adjacent) > LARGEST else "") + " (why is in the lists at the back)."})
    if spans:
        blocks.append(S.words(f"what:{lid}", spans, priority=3))
    return S.section(f"layer:{lid}", "layer", x.def_.name, H.for_section("layer", m, lid), blocks)


def layers(ctx: Ctx) -> list[DocSection]:
    """A page for each large part; their pictures alternate between the largest by revenue and where they stand (a scatter), ending on
    the scatter, so no two pages in a row lead with the same kind of picture."""
    own = own_page_layers(ctx)
    plan = [(len(own) - 1 - i) % 2 == 0 for i in range(len(own))]
    can = [_scatter(ctx, x.def_.id, by_revenue(ctx, x.members)[:TOP_N], is_lender_layer(ctx, x.def_.id)) is not None for x in own]
    out = []
    for x, sc in zip(own, alternate(plan, can)):
        s = layer(ctx, x, scatter=sc)
        if s:
            out.append(s)
    return out


def alternate(plan: list[bool], can: list[bool]) -> list[bool]:
    """tel183 (live Telecom, D3 on two pages: the Enterprise part's scatter had two of its three companies with a pair of measures, so its
    page fell back to the bars the page before led with, and the page after led with bars as planned): which pages draw the scatter (True)
    and which the bars, chosen knowing which parts can draw a scatter (`can`), so no two pages in a row lead with the same picture where
    any choice avoids it; among those, the one closest to `plan` (the alternation ending on the scatter). A plan every part can draw is
    kept as it is."""
    REPEAT = 100                    # more than any number of pages off the plan
    best: dict[bool, tuple[int, list[bool]]] = {}
    for i, want in enumerate(plan):
        nxt: dict[bool, tuple[int, list[bool]]] = {}
        for k in (True, False):
            if k and not can[i]:
                continue
            off = int(k != want)
            if not best:
                nxt[k] = (off, [k])
                continue
            cost, path = min(((c + off + (REPEAT if p == k else 0), pth) for p, (c, pth) in best.items()),
                             key=lambda cp: (cp[0], [a != b for a, b in zip(cp[1], plan)]))
            nxt[k] = (cost, path + [k])
        best = nxt
    if not best:
        return []
    return min(best.values(), key=lambda cp: (cp[0], [a != b for a, b in zip(cp[1], plan)]))[1]
