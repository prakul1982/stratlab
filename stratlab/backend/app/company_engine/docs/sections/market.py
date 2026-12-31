"""F: the company deck's market pages (company plan section 4): 11 peers and valuation, 15 who owns it (by category), 18 filings and
events. A peer comparison needs three peers with figures (K6, us211: the one number every page uses, model/peers.MIN_PEERS): with fewer
the page says so and prints no median, and a measure fewer than three of them have says how many do."""
from __future__ import annotations

import re

from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import drawn as DR
from .. import refs as R
from .base import Ctx, card_cols, cell, cell_words, name_cell, quoted, raw, sec_industry, section, stated, text, top_line, usable
from .opening import BASIS_LABEL, basis

# us211: how a US company's peers are chosen (figures/us_peers), by the last step taken
NEAR_WORDS = {"layer": "Companies in the same part of a theme it is in, near its size.",
              "industry": "Companies in the same line of business, those nearest its size (a tenth to ten times its market value first).",
              "sector": "Companies in the same line of business near its size and, as too few are, the largest companies of its sector."}
SCATTER_X = {"pe": "roce", "ev_ebitda": "roce", "pb": "roe", "p_ev": "roe"}
# cfix191 (the live MARUTI deck: "valued at 31.8x times earnings"): the multiple's cell prints its "x", so the words after it never say
# "times" again (gates/reading W1)
METRIC_WORDS = {"pe": "earnings", "pb": "book value", "ev_ebitda": "EBITDA", "p_ev": "embedded value"}
AXIS_UNIT = {"x": "x", "pct": "%", "chg": "%"}
PEER_COLS = [("cap", "Market value"), ("sales_cagr_5y", "Sales growth, five years"), ("ebitda_margin", "EBITDA margin"),
             ("net_margin", "Net margin"), ("roce", "ROCE"), ("roe", "ROE"), ("pe", "P/E"), ("pb", "P/B"), ("ev_ebitda", "EV/EBITDA")]
LENDER_SKIP = {"ebitda_margin", "roce", "ev_ebitda"}


def _scatter_axes(ctx: Ctx, b: str, cols: list[str] | None = None) -> tuple[str, str]:
    """(x, y) of the peers' scatter: the lens's peer_scatter when the model has both for the company, else a return against the multiple.
    cfix193 (the live GENSOL deck: no P/E of its own, so its scatter of P/E against ROCE had no dot of the company's while it said "The
    company is marked", W3): with no family multiple of its own, another multiple the company and two or more of the companies have, each
    against its own return; with none, the family's pair (the company is then said not to be drawn)."""
    try:
        from ....theme_engine.lens import library
        ps = library.company_block(ctx.family, ctx.model.header.region).get("peer_scatter") or []
    except Exception:
        ps = []
    alias = {"sales_growth": "sales_cagr_5y"}
    if len(ps) == 2:
        y, x = (alias.get(ps[0], ps[0]), alias.get(ps[1], ps[1]))
        if usable(ctx, f"co:{ctx.sym}:{x}") and usable(ctx, f"co:{ctx.sym}:{y}"):
            return x, y
    default = (SCATTER_X.get(b, "roce" if not ctx.lender else "roe"), b)
    for x, y in [default] + [(SCATTER_X[k], k) for k in SCATTER_X if k != b]:
        if (x, y) != default and cols is not None and not {x, y} <= set(cols):          # a pair two or more of the companies have
            continue
        if usable(ctx, f"co:{ctx.sym}:{x}") and usable(ctx, f"co:{ctx.sym}:{y}"):
            return x, y
    return default


def _barred(order: list[str], has: dict[str, list[str]], sym: str) -> list[str]:
    """ov r1 (Paccar, PayPal, Ocugen: the P/E of two of ten peers, none of the company's own, one of them in the company's colour): the measures for the
    peers' bars, best first: one that the company and two or more peers have, then the one the most peers have (GrowHub: the ROCE of three of its ten where six have an
    EBITDA margin), then any two; as given within each."""
    return sorted(order, key=lambda k: (0, 0) if sym in has[k] and len(has[k]) >= 3 else (1, -len(has[k])) if len(has[k]) >= 3 else (2, 0))


# cfix193: the peers page's finding with no multiple of the company's own: one of its returns or margins against the peers' median
HEAD_WORDS = {"roce": "ROCE", "roe": "ROE", "ebitda_margin": "EBITDA margin", "net_margin": "net margin",
              "sales_cagr_5y": "sales growth over five years"}


def _who(every: int, with_it: int) -> str:
    """ov r1 (Kiniksa: ten peers in its medians, nine bars, and nothing said): whose bars these are, with how many of the peers have one where not all do."""
    from ....theme_engine.narrative.text import number_word
    if with_it >= every or not with_it:
        return "its peers"
    return f"the {number_word(with_it)} of its {number_word(every)} peers with the figure"


def _bars(ctx: Ctx, syms: list[str], k: str, median: bool = False):
    """One figure of the company and its peers, a bar a company with it; None with fewer than two. `median`: only the peers its median counts."""
    m, sym = ctx.model, ctx.sym
    every, out = len([s for s in syms if s != sym]), R.out_of_median(m, k) if median else []
    syms = [s for s in syms if s not in out]
    items = [{"name": H.short_name(m, s), "value": raw(ctx, f"co:{s}:{k}"), "cell": cell(ctx, f"co:{s}:{k}"), "own": s == sym} for s in syms
             if usable(ctx, f"co:{s}:{k}")]
    if len(items) < 2:
        return None
    what = BASIS_LABEL[k][0] if k in BASIS_LABEL else _label(k, ctx)
    own = any(i.get("own") for i in items)        # ov252 (Wheeler REIT, its own market value held): the chart is of its peers then
    who = _who(every, len(items) - own)
    if out:
        who = who.replace("with the figure", "in the median")
    return S.visual("share_bars", "peer_bars", f"{what} of the company and {who}" if own else f"{what} of {who}",
                    {"items": items, "top_n": len(items)}, "A bar a company, the largest at the top" + ("; its own is marked." if own else "."), min_h=2.0)


def peers(ctx: Ctx):
    m, sym = ctx.model, ctx.sym
    b = basis(ctx)
    lender = ctx.lender or ctx.insurer
    members = [p for p in m.peers.members if any(f.usable() for f in p.figures.values())]
    # a column two or more of the companies fill (cfix191: a column that one row alone fills, the company's or a peer's, compares nothing:
    # the live MARUTI deck's "Sales growth, five years" filled for the company only, gates/reading W3)
    cols = [(k, top_line(ctx, lab)) for k, lab in PEER_COLS if not (lender and k in LENDER_SKIP)
            and sum(1 for s in [sym] + [p.symbol for p in members] if usable(ctx, f"co:{s}:{k}")) >= 2]
    if not members or not cols:
        ctx.omit("peers", "no peer has figures stored" if not members else "no measure is shared with the peers")
        return None
    x, y = _scatter_axes(ctx, b, [k for k, _l in cols])
    syms = [sym] + [p.symbol for p in members]
    rows = [S.row(s, {"name": name_cell(ctx, s), **{k: stated(ctx, f"co:{s}:{k}") for k, _l in cols}}) for s in syms]
    table = S.table("peer_table", "The company and its peers", [S.col("name", "Company")] + [S.col(k, lab, True) for k, lab in cols], rows,
                    "Market value and multiples " + _close_words(ctx) + "; other figures for each company's latest filed year.", priority=2)
    # the company's dot is its own colour, named in the key ("<its name>", "Peers"): cfix191, it was keyed "self" once the company had
    # its own ROCE and ROE to be drawn with
    pts, dropped = [], []
    for s in syms:
        if usable(ctx, f"co:{s}:{x}") and usable(ctx, f"co:{s}:{y}"):
            pts.append({"name": H.short_name(m, s), "symbol": s, "x": raw(ctx, f"co:{s}:{x}"), "y": raw(ctx, f"co:{s}:{y}"),
                        "cells": {"x": cell(ctx, f"co:{s}:{x}"), "y": cell(ctx, f"co:{s}:{y}")},
                        # deck241: the deck draws it as a circle, its area the market value (printed in the table behind it)
                        **({"size": raw(ctx, f"co:{s}:cap")} if usable(ctx, f"co:{s}:cap") else {}), **({"me": True} if s == sym else {}),
                        "group": H.short_name(m, sym) if s == sym else "Peers"})
        else:
            dropped.append({"member": s, "why": f"no {_label(x, ctx)} or {_label(y, ctx)} stored"})
    blocks = []
    xl, yl = _label(x, ctx), _label(y, ctx)
    # ov r1 (RenovoRx, priced on its book value with no return stored: circles of four of its ten peers and not of itself): where the company has the
    # multiple and no circle, the bars show it beside every peer that has it; nor (Embecta: three circles for its ten peers) where it has neither
    # and fewer than half of its peers have both; nor (Ryerson, a loss maker: five peers' circles under the title of its own EBITDA margin) where it has
    # neither of the two and another of the page's figures to be set beside theirs
    drawn_ = any(p.get("me") for p in pts)
    alone = not drawn_ and (usable(ctx, f"co:{sym}:{y}") or len(pts) * 2 < len(members) or
                             not usable(ctx, f"co:{sym}:{x}") and any(usable(ctx, f"co:{sym}:{k}") for k, _l in cols if k in HEAD_WORDS))
    if len(pts) >= 3 and not alone:
        # cfix191 (the live MARUTI deck's "P/E (%)"): each axis names its own measure's unit (a multiple "x", a return "%"), never the
        # chart's one default unit for both
        blocks.append(S.visual("scatter", "peer_scatter", f"{yl} against {xl}", {"points": pts, "x_label": _axis(ctx, x, xl),
                                                                                    "y_label": _axis(ctx, y, yl), "unit": "",
                                                                                    "label": [p["name"] for p in pts], "table": "peer_table",
                                                                                    "members": [p["symbol"] for p in pts], "dropped": dropped,
                                                                                    "circles": _circles(ctx, pts, dropped, x, y)},
                               f"A dot a company: across, its {xl.lower() if not xl[:2].isupper() else xl}; up, its "
                               f"{yl.lower() if not yl[:2].isupper() else yl}. " + _marked(ctx, pts, x, y), min_h=3.2))
    else:
        order = list(dict.fromkeys([*([y] if alone and usable(ctx, f"co:{sym}:{y}") else []), b, *(k for k, _l in cols)]))          # the family's multiple, else the first measure two or more have
        for k in _barred(order, {k: [s for s in syms if usable(ctx, f"co:{s}:{k}")] for k in order}, sym):
            if (bars := _bars(ctx, syms, k)) is not None:
                blocks.append(bars)
                break
    blocks.append(table)
    med_rows = []
    if m.peers.enough:
        for k, lab in cols:
            if k == "cap" or not usable(ctx, f"co:peers:{k}"):
                continue
            med_rows.append(S.row(k, {"m": text(lab), "own": stated(ctx, f"co:{sym}:{k}"),
                                      "med": cell(ctx, f"co:peers:{k}"), "n": cell(ctx, f"co:peers:{k}#n")}))
    if med_rows:
        named = _digit_name(ctx)
        blocks.append(S.table("peer_medians", "The company beside its peers' medians", [S.col("m", "Measure"), S.col("own", "Company", True),
                              S.col("med", "Peer median", True), S.col("n", "Peers with it", True)], med_rows,
                              _basis_words(ctx, with_name=not named), priority=3))
        if named:           # sweep198: an industry named with a digit ("2/3 Wheelers") is printed as a name, never as a bare number (C1)
            blocks.append(S.words("peer_basis", _basis_spans(ctx), priority=3))
        if out := _left_out(ctx, [k for k, _l in cols]):
            blocks.append(S.words("peer_out", out, priority=2))
    else:
        blocks.append(S.words("peer_note", [{"text": "Too few peers with figures to print a median (three are needed). "}, *_basis_spans(ctx)],
                              priority=3))
    if m.peers.enough and (short := _short_of(ctx, b, cols, len(members))):
        blocks.append(S.words("peer_short", [{"text": short}], priority=2))
    if link := [t for t in m.themes if t.name]:
        t = next((x for x in link if x.counted), link[0])
        blocks.append(S.words("theme_link", [{"text": f"Part of the {t.name} theme" + (f", in its {t.layer_name} part" if t.layer_name else "")
                                                       + (": its deck compares the whole part." if t.layer_name else ": its deck compares the whole theme."), **({"url": t.url} if t.url else {})}], priority=3))
    measures = list({k: top_line(ctx, HEAD_WORDS[k]) for k in [x, *HEAD_WORDS] if k in HEAD_WORDS and k in dict(cols)}.items())   # the scatter's first
    head = H.peers(m, sym, b, METRIC_WORDS.get(b, "earnings"), measures) if m.peers.enough else H.first(
        m, [H.Name(sym), " is valued at ", H.Ref(f"co:{sym}:{b}"), " " + METRIC_WORDS.get(b, "earnings") + " at the close of ",
            H.Ref("header:prices_as_of")],
        # cfix193: no multiple of its own at the close: its market value at the dated close (D5, S4)
        [H.Name(sym), " is valued at ", H.Ref(f"co:{sym}:cap"), " at the close of ", H.Ref("header:prices_as_of"),
         "; its peers are compared below"])
    head = head or [{"text": H.short_name(m, sym), "name": sym}, {"text": " and its peers, figure by figure"}]       # ov252: never the page's bare name (D5)
    # ov r1 (Affirm: "Its net margin was 45.3%, against a peer median of 17.0%" over bars of market value, neither figure on the page): the bars are of the
    # figure the title sets beside the peers' median
    said = next((g[1] for c in head if (g := re.fullmatch(r"co:peers:(\w+)", str(c.get("ref") or "")))), None)
    if blocks[0].id == "peer_bars" and said and said in dict(cols) and (bars := _bars(ctx, syms, said, median=True)) is not None:
        blocks[0] = bars
    if blocks[0].id == "peer_scatter":
        # deck241 (the approved deck pictures): the circles take a page, titled by where the company stands among them; the table behind them
        # is a page of its own under the title this page had. The web page keeps its scatter, its table and that title together
        drawn = H.peers_drawn(m, sym, x, y, [p["symbol"] for p in pts if p["symbol"] != sym])
        # ov r1 (Infosys: "is valued at 14.9x earnings" over circles of its P/B, too few peers with a figure for a word on where it stands): the circles are
        # titled by the multiple they are drawn on, and the page's own title goes to the table, which has its figures
        if not drawn and y != b and any(p.get("me") for p in pts):
            drawn = H.first(m, [H.Name(sym), " is valued at ", H.Ref(f"co:{sym}:{y}"), " " + METRIC_WORDS.get(y, _label(y, ctx)) + " at the close of ",
                                H.Ref("header:prices_as_of")])
        behind = head if drawn else [{"text": H.short_name(m, sym), "name": sym}, {"text": " and its peers, figure by figure"}]
        table = blocks[1]
        blocks[1] = table.model_copy(update={"meta": {**table.meta, "own_page": True, "headline_spans": behind or [{"text": "The company and its peers"}]}})
        if drawn:
            lead = blocks[0]
            blocks[0] = lead.model_copy(update={"meta": {**lead.meta, "web_headline": head or [{"text": "Peers and valuation"}]}})
            head = drawn
    return section("peers", "peers", "Peers and valuation", head, blocks)


UP_WORDS = {"pe": "profit", "pb": "book value", "ev_ebitda": "operating profit", "p_ev": "embedded value"}
FULL = {"roce": "Return on capital employed", "roe": "Return on equity"}
ACROSS_WORDS = {"roce": "earns more on the money in the business", "roe": "earns more on its shareholders' money", "roa": "earns more on its assets",
                "sales_cagr_5y": "grew its sales faster", "net_margin": "keeps more of its sales as profit", "ebitda_margin": "keeps more of its sales as operating profit"}


def _in_words(label: str) -> str:
    """A measure's label inside a sentence: "Sales growth, five years" -> "five-year sales growth"; an acronym keeps its capitals."""
    head, _, years = label.partition(", ")
    head = head[:1].lower() + head[1:] if head[1:2].islower() else head
    return f"{years.split()[0]}-year {head}" if years.endswith(" years") else head


def _circles(ctx: Ctx, pts: list[dict], dropped: list[dict], x: str, y: str) -> dict:
    """deck241: what the peers' circles print beside the points: how to read the two ways and the size, the multiple's short name, the unit of
    the return, and who is not drawn and why."""
    coin = "dollar" if ctx.model.header.region == "US" else "rupee"
    xl, yl = _label(x, ctx), _label(y, ctx)
    up = f"Higher up costs more for each {coin} of {UP_WORDS[y]}." if y in UP_WORDS else f"Higher up has the higher {yl}."
    across = f"Further right {top_line(ctx, ACROSS_WORDS[x])}." if x in ACROSS_WORDS else f"Further right has the higher {xl}."
    sized = sum(1 for p in pts if p.get("size")) == len(pts)
    size = " A bigger circle is worth more." if sized else " A bigger circle is worth more." if any(p.get("size") for p in pts) else ""
    missing: list[dict] = []
    gone = [d["member"] for d in dropped]
    if gone:
        missing.append({"text": f"Not drawn, with no {_in_words(xl)} or no {yl}: "})
        for i, s in enumerate(gone):
            missing += [{"text": " and " if i == len(gone) - 1 else ", "}] if i else []
            missing.append({"text": H.short_name(ctx.model, s), "name": s})
        missing.append({"text": "."})
    # ov r1 ("the smallest have no market value stored", of three small companies that have one): the ones without are named
    if bare := [p["symbol"] for p in pts if not p.get("size")] if size and not sized else []:
        missing.append({"text": (" " if missing else "") + "Drawn at the smallest size, with no market value stored: "})
        for i, s in enumerate(bare):
            missing += [{"text": " and " if i == len(bare) - 1 else ", "}] if i else []
            missing.append({"text": H.short_name(ctx.model, s), "name": s})
        missing.append({"text": "."})
    own = R.kind_of_figure(x, getattr(_own(ctx, x), "unit", "") or "")
    return {"x_label": top_line(ctx, FULL[x]) if x in FULL else xl, "y_label": yl, "sub": f"{up} {across}{size}", "y_word": yl, "unit": AXIS_UNIT.get(own, ""), "missing": missing}


def _own(ctx: Ctx, k: str):
    try:
        return R.own_figure(ctx.model, k)
    except R.UnknownRef:
        return None


# ov252: why a peer has no such multiple, by what the multiple is over (a lender's page gave the P/E's reason for its P/B)
SHORT_WHY = {"pe": "a loss in the year, or no earnings a share on today's share count, leaves one out", "pb": "a net worth not stored, or below zero, leaves one out",
             "ev_ebitda": "an operating loss, or a debt not stored, leaves one out"}


def _short_of(ctx: Ctx, b: str, cols: list, n: int) -> str:
    """us211: why the page's own multiple has no median of the peers': how many of them have one, in words ("" when it has a median)."""
    from ....theme_engine.narrative.text import number_word
    if usable(ctx, f"co:peers:{b}") or b not in dict(PEER_COLS):
        return ""
    k = sum(1 for p in ctx.model.peers.members if usable(ctx, f"co:{p.symbol}:{b}"))
    lab = _label(b, ctx)
    have = "None" if not k else "Only " + number_word(k)
    return (f"{have} of its {number_word(n)} peers {'has' if k <= 1 else 'have'} {'an' if b == 'ev_ebitda' else 'a'} {lab} ({SHORT_WHY.get(b, 'the figures it needs are not stored for the others')}), "
            f"so no median of it is printed: three are needed.")


def _left_out(ctx: Ctx, keys: list[str]) -> list[dict]:
    """ov r1 (the medians' "Peers with it" said six under a table that prints seven net margins, with no word why): the peers whose printed figure is in
    no median, each with its measures, and the reason; [] when every printed figure is in one."""
    by: dict[str, list[str]] = {}
    why: dict[str, None] = {}
    lost = False
    for k in keys:
        for s in R.out_of_median(ctx.model, k) if usable(ctx, f"co:peers:{k}") else []:
            by.setdefault(s, []).append(HEAD_WORDS.get(k, _label(k, ctx)))
            fv = R.peer(ctx.model, s).figures.get(k)
            why[_out_why(fv)] = None
            lost = lost or (getattr(fv, "value", None) or 0) < 0
    if not by:
        return []
    said: list[dict] = [{"text": "Printed in the table and not in the medians: "}]
    for i, (s, ks) in enumerate(by.items()):
        said += [{"text": " and " if i == len(by) - 1 else ", "}] if i else []
        said += [{"text": H.short_name(ctx.model, s), "name": s}, {"text": f" ({' and '.join(ks) if len(ks) < 3 else ', '.join(ks)})"}]
    said_why = [w for w in why if w] + ([CHECKED] if "" in why else [])
    first = said_why[0]
    who = ("Its {}" if len(by) == 1 else "The {} of each").format("figure" if first == CHECKED else "net result" if lost else "profit")          # round 30: two peers' losses said to be a profit
    rest = [("its figure " if w == CHECKED else "") + w for w in said_why[1:]]
    return [*said, {"text": f". {who} {', or '.join([first, *rest])}."}]


CHECKED = "is under a check of ours"


def _out_why(fv) -> str:
    """ov r1 (United Credit's peers: three with losses, each said to hold "a gain from outside the business"): why a peer's printed figure is in no
    median, from the figure's own state and flags, in words that follow "its profit"; "" for any other check of ours."""
    from ....intel.theme_data import NO_EBITDA
    from ....theme_engine.figures.marks import mark_of
    if mark_of(fv) == "gain":
        return "holds a gain from outside the business"
    if mark_of(fv) != "unreconciled":
        return ""
    note = " ".join(fv.flags)
    if NO_EBITDA in note:
        # ov r1 (Enact: MGIC kept out for this while nine peers with no operating profit stored either were in): what sets it apart is its size (theme_data.NET_UNUSUAL)
        return "is an unusual share of its revenue, with no operating profit stored to check it against"
    if " above EBITDA (" in note:
        return "is above the operating profit with " + ("only a part of it explained" if "covers part of it" in note else "nothing stored to explain it")
    return "does not agree with the other lines it filed"


def _marked(ctx: Ctx, pts: list[dict], x: str, y: str) -> str:
    """The scatter's last line: the company is marked when one of the dots is its own; else (cfix193, W3) it says plainly that the
    company is not drawn and which of its measures is missing."""
    if any(p["symbol"] == ctx.sym for p in pts):
        return "The company is marked."
    gone = [_label(k, ctx) for k in (x, y) if not usable(ctx, f"co:{ctx.sym}:{k}")]
    return f"{H.short_name(ctx.model, ctx.sym)} is not drawn: no {' or '.join(gone) or 'figure'} of its own is stored."


def _label(k: str, ctx: Ctx | None = None) -> str:
    words = dict(PEER_COLS).get(k, k.replace("_", " ").capitalize())
    return top_line(ctx, words) if ctx is not None else words


def _axis(ctx: Ctx, k: str, label: str) -> str:
    """An axis's label with its measure's own unit ("P/E (x)", "ROCE (%)"): the unit the measure's cells print in (docs/refs)."""
    try:
        own = R.own_figure(ctx.model, k)
    except R.UnknownRef:
        own = None
    u = AXIS_UNIT.get(R.kind_of_figure(k, getattr(own, "unit", "") or ""), "")
    return f"{label} ({u})" if u else label


def _close_words(ctx: Ctx) -> str:
    return "at the latest close stored for each company"


def _digit_name(ctx: Ctx) -> bool:
    """Whether the peers' industry is named with a digit ("2/3 Wheelers"): its name is then printed as a name span (_basis_spans)."""
    kind, _, what = (ctx.model.peers.basis or "").partition(":")
    return kind == "industry" and any(ch.isdigit() for ch in what)


def _basis_spans(ctx: Ctx) -> list[dict]:
    """The peers' basis as spans, the industry's name a name span (its digits are part of the name, never a figure: C1). sweep198:
    BAJAJ-AUTO, EICHERMOT, HEROMOTOCO, TVSMOTOR and OLAELEC's industry "2/3 Wheelers" printed as words failed C1 (P0)."""
    kind, _, what = (ctx.model.peers.basis or "").partition(":")
    if kind == "industry" and what:
        return [{"text": "Peers: companies of the same industry ("}, {"text": _industry(ctx, what), "name": _industry(ctx, what)},
                {"text": "), the company itself left out of every median."}]
    return [{"text": _basis_words(ctx)}]


def _industry(ctx: Ctx, name: str) -> str:
    """ov r1 ("Commercial Banks, Nec"): the peers' industry as a reader knows it, the SEC's title of it without its "not elsewhere classified"."""
    return sec_industry(name) if ctx.model.header.region == "US" else name


def _basis_words(ctx: Ctx, with_name: bool = True) -> str:
    b = ctx.model.peers.basis or ""
    kind, _, what = b.partition(":")
    if kind == "near":
        return "Peers: " + (w := NEAR_WORDS.get(what, NEAR_WORDS["industry"]))[:1].lower() + w[1:] + " The company itself is left out of every median."
    if kind == "industry" and what and with_name:
        return f"Peers: companies of the same industry ({_industry(ctx, what)}), the company itself left out of every median."
    if kind == "theme":
        return "Peers: the companies counted in the same part of its theme, the company itself left out of every median."
    return "Peers: companies of the same industry, the company itself left out of every median."


CATEGORIES = [("Promoters", "promoter"), ("Foreign investors", "fii"), ("Domestic institutions", "dii"), ("Government", "govt"),
              ("Public", "public"), ("Others", "others")]


CHART_QUARTERS = 8
MOVED_PTS = 0.1                  # ui197: a holder's share said "against" the chart's first quarter when it moved this many points or more
NAME_CHARS = 40                 # a holder's name on the chart, cut at a whole word (the table under it has the whole name)
NAMED_MIN = 3                    # named holders a page can lead with when no shareholding quarter by category is stored


def _named_only(ctx: Ctx):
    """cdeck2b (company plan section 4, page 15: named holders, phase 2): with no quarter by category stored, the holders of one per cent
    or more, each its stake as filed, lead the page."""
    m = ctx.model
    got = [(i, h) for i, h in enumerate(m.ownership.named[:12]) if usable(ctx, f"named:{i}:pct")]
    if len(got) < NAMED_MIN:
        return None
    from ....theme_engine.narrative.text import whole_clause
    items = [{"name": h.holder if len(h.holder) <= NAME_CHARS else whole_clause(h.holder, NAME_CHARS).rstrip(" -,"),
              "value": raw(ctx, f"named:pct@{i}"), "cell": cell(ctx, f"named:pct@{i}")} for i, h in got]
    blocks = [S.visual("share_bars", "named_bars", "Holders of one per cent or more", {"items": items, "top_n": len(items)},
                       "A bar a holder, the largest at the top: its stake as filed in the shareholding pattern.", min_h=2.6)]
    rows = [S.row(f"named:{i}", {"who": quoted(h.holder, "holder"), "kind": text(cell_words(h.kind)), "pct": cell(ctx, f"named:{i}:pct"),
                                 "chg": cell(ctx, f"named:{i}:change_pts") if usable(ctx, f"named:{i}:change_pts") else {"text": "–"},
                                 "q": text(h.quarter or "–")}) for i, h in got]
    blocks.append(S.table("named_holders", "The holders, their stakes and the change on the quarter", [S.col("who", "Holder"),
                          S.col("kind", "Kind"), S.col("pct", "Stake", True), S.col("chg", "Change on the quarter", True), S.col("q", "Quarter")],
                          rows, "As filed in the shareholding pattern; the change is in percentage points.", priority=2))
    i0, h0 = max(got, key=lambda x: raw(ctx, f"named:{x[0]}:pct") or 0)
    head = H.first(m, [H.Quote(h0.holder), " held ", H.Ref(f"named:{i0}:pct"), " of the shares" + (f" in {h0.quarter}" if h0.quarter else ""),
                       ", the largest stake filed by name"])
    blocks = DR.lead(DR.named(ctx, [i for i, _h in got]), blocks, whole=len(got) <= DR.HOLDERS_MOST, behind=[{"text": "The holders its filings name"}])
    if blocks[0].id == "drawn_owners" and len(got) <= DR.HOLDERS_MOST:
        blocks[-1] = DR.own_page(blocks[-1], [{"text": "The holders its filings name"}])
    return section("ownership", "ownership", "Who owns it", head, blocks)


def _class_jump(ctx: Ctx, qs: list[str]) -> str:
    """invest236: the page's own rule (holding_moves) on the quarters the chart shows."""
    from .... import holding_moves
    at = {R.holding_label(q.period_end): q for q in ctx.model.ownership.quarters}
    return holding_moves.deck_note([{"quarter": q, "promoters": at[q].promoter, "fiis": at[q].fii, "diis": at[q].dii, "government": at[q].govt,
                                     "public": at[q].public, "others": at[q].others, "shareholders": at[q].holders_count} for q in qs if q in at])


def ownership(ctx: Ctx):
    if ctx.model.header.region == "US":            # us211: the SEC's filings, in that market's words
        from . import us_pages
        return us_pages.ownership(ctx)
    m = ctx.model
    qs = [R.holding_label(q.period_end) for q in m.ownership.quarters][-12:]
    qs = [q for q in qs if any(usable(ctx, f"hold:{q}@{k}") for _n, k in CATEGORIES)]
    # cdeck2b: a holding by category with one category alone (the promoters' share, all the stored pages give) says less than the named
    # holders: they lead the page instead
    cats = [k for _n, k in CATEGORIES if qs and usable(ctx, f"hold:{qs[-1]}@{k}")]
    if not qs or (len(cats) < 2 and len([h for h in m.ownership.named if h.pct is not None]) >= NAMED_MIN):
        got = _named_only(ctx)
        if got is None:
            ctx.omit("ownership", "no shareholding quarter is stored")
        return got
    bars = []
    for q in qs[-CHART_QUARTERS:]:          # cdeck2b: the latest eight on the chart, so each bar has room for its labels
        parts = [{"label": n, "value": raw(ctx, f"hold:{q}@{k}"), "cell": cell(ctx, f"hold:{q}@{k}")} for n, k in CATEGORIES
                 if usable(ctx, f"hold:{q}@{k}") and (raw(ctx, f"hold:{q}@{k}") or 0) > 0]
        bars.append({"name": q, "parts": parts})
    blocks = [S.visual("ownership_bars", "holding_bars", "Who owns the shares, by quarter", {"bars": bars},
                       ("A bar a quarter, split by who holds the shares, as filed with the exchange. " + _class_jump(ctx, qs[-CHART_QUARTERS:])).strip(), min_h=2.8)]
    rows = []
    for i, h in enumerate(m.ownership.named[:10]):
        if not usable(ctx, f"named:{i}:pct"):
            continue
        rows.append(S.row(f"named:{i}", {"who": quoted(h.holder, "holder"), "kind": text(cell_words(h.kind)), "pct": cell(ctx, f"named:{i}:pct"),
                                         "chg": cell(ctx, f"named:{i}:change_pts") if usable(ctx, f"named:{i}:change_pts") else {"text": "–"},
                                         "q": text(h.quarter or "–")}))
    if rows:
        blocks.append(S.table("named_holders", "Holders of one per cent or more", [S.col("who", "Holder"), S.col("kind", "Kind"),
                              S.col("pct", "Stake", True), S.col("chg", "Change on the quarter", True), S.col("q", "Quarter")], rows,
                              "As filed in the shareholding pattern; the change is in percentage points.", priority=2))
    hc = [q for q in qs if usable(ctx, f"holders:{q}")]
    if len(hc) >= 2:
        blocks.append(S.table("holders_count", "Shareholders by quarter", [S.col("q", "Quarter"), S.col("n", "Shareholders", True)],
                              [S.row(q, {"q": text(q), "n": cell(ctx, f"holders:{q}")}) for q in hc[-6:]], priority=3))
    q0 = qs[-CHART_QUARTERS:][0]
    shares = DR.holders(ctx, qs[-CHART_QUARTERS:], CATEGORIES)      # rel247: the company as a hundred shares, the quarters on the page behind
    moved = {k for k in ("promoter", "fii") if usable(ctx, f"hold:{qs[-1]}@{k}") and usable(ctx, f"hold:{q0}@{k}")
             and abs((raw(ctx, f"hold:{qs[-1]}@{k}") or 0) - (raw(ctx, f"hold:{q0}@{k}") or 0)) >= MOVED_PTS}
    head = H.ownership(m, ctx.sym, qs[-1], q0, moved)
    if shares is not None:
        on = next((k for k in ("promoter", "fii") if head and any(str(s.get("ref") or "").endswith("@" + k) for s in head)), "")
        blocks = DR.lead(shares, blocks, whole=False, behind=H.moved_most(m, qs[-1], q0, on) or head)
    return section("ownership", "ownership", "Who owns it", head, blocks)


EVENTS_MOST = 12
CARDS_MOST = 6                   # cards on the page (the rest are in the appendix's list)
CARDS_FULL = 9                   # as many when two or more of them have no second line
CARD_WORDS = 64
LIST_WORDS = 90


GENERIC = frozenset({"general", "updates", "general updates", "others", "other"})


def card_sub(label: str, t: str) -> str:
    """deep206deck (filings cards read "Other update: General" over "General"): a card's second line is the filing's own title only when it
    says more than its kind: never a word that names no subject ("General", "Updates"), never the subject the kind already names ("General"
    under "Other update: General"); a title that opens with the kind keeps what follows it."""
    lab, t = " ".join(str(label or "").split()), " ".join(str(t or "").split())
    low, tl = lab.lower(), t.lower()
    if tl.startswith(low + ":"):
        t = t[len(lab) + 1:].strip()
        tl = t.lower()
    if _same_words(lab, t) or _same_words(lab.split(": ", 1)[0], t):
        return ""
    if not t or tl in GENERIC or (low.endswith(": " + tl) and tl != low) or (tl == low and low.rsplit(": ", 1)[-1] in GENERIC):
        return ""
    return t


def _same_words(a: str, b: str) -> bool:
    def bare(t: str) -> list[str]:
        return [w.rstrip("s") for w in re.findall(r"[a-z]+", t.lower())]
    return bool(bare(a)) and bare(a) == bare(b)


def card_name(label: str) -> str:
    """R211 ("Shareholder meeting: Shareholders meeting" on HDFC Bank's filings page): a kind whose subject says the kind again is the kind."""
    kind, _, subject = " ".join(str(label or "").split()).partition(": ")
    return kind if subject and (_same_words(kind, subject) or subject.strip().lower() in GENERIC) else " ".join(str(label or "").split())


def says_nothing(label: str, t: str) -> bool:
    """deep206deck: a filing classed only as another update whose title names no subject ("Other update: General"): kept in the appendix's
    list, never one of the page's cards while a filing that says what happened is there to take its place."""
    return str(label or "").lower().startswith("other update") and not card_sub(label, t)


def listed(e) -> str:
    """ov r1: a filing in the list: its kind and its own title, as on its card ("Acquisition" alone, or "Outcome of Board Meeting" twice, didn't say of
    what); another update is its title."""
    name = card_name(e.label) or e.kind.replace("_", " ").capitalize()
    sub = card_sub(name, e.text or "")
    return sub if sub and name.lower().startswith("other update") else f"{name}: {sub}" if sub else name


def _cut(t: str, n: int) -> str:
    """A filing's title cut at a whole word (never mid-word, never with an ellipsis: L1)."""
    from ....theme_engine.narrative.text import whole_clause
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else whole_clause(t, n)


def events(ctx: Ctx):
    m = ctx.model
    evs = [(i, e) for i, e in enumerate(m.events) if usable(ctx, f"event:{i}:date")][:EVENTS_MOST]
    if not evs:
        ctx.omit("events", "no filing is classified for the company")
        return None
    # deep206deck: the cards are the newest filings that say what happened (a generic "other update" only fills a page with too few),
    # newest first; a card's second line only when it says more than its kind
    said = [(i, e) for i, e in evs if not says_nothing(e.label or "", e.text or "")]
    # R211: a card whose filing says no more than its kind is a line shorter, so the page takes up to CARDS_FULL of them in place of white space
    bare = sum(1 for _i, e in said[:CARDS_MOST] if not card_sub(card_name(e.label), e.text or ""))
    most = CARDS_FULL if bare >= 2 and len(said) >= CARDS_FULL else CARDS_MOST
    cards = said[:most]
    if len(cards) < most:
        cards = sorted(cards + [x for x in evs if x not in said][:most - len(cards)], key=lambda x: x[0])
    items = []
    for i, e in cards:
        name = card_name(e.label) or e.kind.replace("_", " ").capitalize()
        sub = card_sub(name, _cut(e.text, CARD_WORDS))
        items.append({"date": cell(ctx, f"event:{i}:date"), "name": quoted(name, "filing"), "kind": quoted(sub, "filing") if sub else {"text": ""},
                      "on": str(e.date or "")[:10], "key": "results" if e.kind.startswith("results") else ""})
    joined = any("events" in j["into"] for j in ctx.joins)          # cfix191: another page's few items join this page (base.join)
    blocks = [S.visual("event_line", "events", "Filings and events, newest first",
                       {"items": [{k: v for k, v in x.items() if k not in ("on", "key")} for x in items], "cols": 2 if joined else card_cols(len(items))},
                       f"Each card is one filing with {R.filed_with(ctx.model.header.region)}: its date, what kind it is and its own title.", min_h=2.4)]
    blocks = DR.lead(DR.filings(items, R.filed_with(ctx.model.header.region)), blocks)          # rel247: the same filings on a line of dates
    rows = [S.row(f"e{i}", {"date": cell(ctx, f"event:{i}:date"), "what": quoted(_cut(listed(e), LIST_WORDS), "filing"),
                            "link": {"text": "Filing", "url": e.source.ref} if e.source and e.source.ref.startswith("http") else {"text": "–"}})
            for i, e in evs]
    blocks.append(S.table("events_table", "The filings, with links", [S.col("date", "Date"), S.col("what", "Filing"), S.col("link", "Source")],
                          rows, priority=3, appendix=True))
    if usable(ctx, "header:next_results"):
        blocks.append(S.words("next_results", [{"text": "Next results due on "}, cell(ctx, "header:next_results"), {"text": "."}], priority=2))
    return section("events", "events", "Filings and events", H.events(m, ctx.sym), blocks)
