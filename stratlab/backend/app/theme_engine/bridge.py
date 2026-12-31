"""Builder B's DocSpecs as builder A's layout reads them (the release 2 integration glue, builder C).

B's blocks (docs/spec.py) carry a visual's items in `meta` (kpi_tiles {"tiles"}, value_chain {"stages"}, share_bars {"items"}, layer_bars
and valuation_dots {"layers"} or {"dots"}, seasonality {"quarters"}, time_line {"points"}, money_flow {"items", "flows"}, ownership_bars
{"bars"}, lanes {"lanes"}, nodes {"parts"}, icons and event_line {"items"}), each number beside its display cell; a table's rows are
{"key", "cells": {column id: cell}}; a text block's rows {"key", "spans"}. A's layout/blocks.py reads rows in its own shapes (its module
docstring) and a cell's "text"/"display" as the string to print. `a_block` maps one block, `a_spec` a whole document, so that
blocks.to_sections / scene_for lay out B's documents; every number a visual prints is the cell's text (the model's display string),
never the visual's own format. Neither side's files are changed for it."""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from .contracts import Contract, to_json


def txt(x: Any) -> str:
    """The printed words of a cell ({"text"}), a list of spans (joined) or a plain value."""
    if x is None:
        return ""
    if isinstance(x, dict):
        return str(x.get("text") or x.get("display") or "")
    if isinstance(x, list):
        return "".join(txt(v) for v in x)
    return str(x)


def num(value: Any, cell: Any) -> dict:
    """A plotted value with the display string the model prints for it (never the visual's own format)."""
    return {"value": value, "text": txt(cell)} if isinstance(cell, dict) and cell.get("text") is not None else {"value": value}


def _range_rows(layers: list[dict]) -> list[dict]:
    return [{"name": txt(x.get("name")), "median": num(x.get("median"), (x.get("cells") or {}).get("median")), "lo": x.get("lo"),
             "hi": x.get("hi"), "n": x.get("n")} for x in layers]


BADGE_MAX = 2          # builder A's icons draw the badge in a small round mark: a number or a two-letter mark, never a word


def _badge(x: Any) -> str:
    t = txt(x).strip()
    return t if 0 < len(t) <= BADGE_MAX else ""


def _items_rows(items: list[dict]) -> list[dict]:
    """icons from any item list: a card's title, its words and a line under it; a short badge (else A numbers the cards). Claims: the tag
    (else the side) as the title, the claim, its citation under it."""
    out = []
    for i in items:
        if i.get("claim") is not None and i.get("title") is None:
            # a claim (design round 1): the claim itself, and under it its tag with its date and outlet on one line (no title line)
            sub = txt(i.get("tag")) + (": " + txt(i.get("cite")) if txt(i.get("cite")) else "")
            out.append({"title": "", "text": txt(i.get("claim")), "sub": sub, "badge": _badge(i.get("badge"))})
            continue
        title = i.get("title") if i.get("title") is not None else i.get("tag")
        if not txt(title) and i.get("side"):
            title = str(i["side"]).capitalize()
        words = i.get("text") if i.get("text") is not None else i.get("claim")
        out.append({"title": txt(title), "text": txt(words),
                    "sub": txt(i.get("sub") if i.get("sub") is not None else i.get("cite")), "badge": _badge(i.get("badge")),
                    **({"figure": f} if (f := _figure(words)) else {})})
    return out


FIGURE_KINDS = ("amt", "pct", "x", "chg", "ratio", "num", "count")


def _figure(words: Any) -> str:
    """ui197 (the owner: "more infographics ... the fastest and easiest way to understand"): the first figure of an item's words (a span
    the model printed from a reference: an amount, a share, a multiple, a change), which the card leads with in large type; "" for none."""
    if not isinstance(words, list):
        return ""
    for sp in words:
        # R211: a fall's size after "fell" leads its card as the signed figure it is ("−8.0%")
        sp = sp["lead"] if isinstance(sp, dict) and isinstance(sp.get("lead"), dict) else sp
        if isinstance(sp, dict) and sp.get("ref") and str(sp.get("kind") or "") in FIGURE_KINDS and str(sp.get("text") or "").strip():
            return str(sp["text"]).strip()
    return ""


def adapt(kind: str, meta: dict, title: str) -> tuple[str, list[dict], dict]:
    """(builder A's kind, its rows, its meta) for builder B's visual kind and meta."""
    m = {k: v for k, v in meta.items() if k in ("top_n", "unit", "dp", "cols", "short", "headline_spans", "appendix_ok", "keep_order", "beside",
                                                     "fallback", "asks")}
    if kind == "kpi_tiles":
        # feat207cmp (additive): a tile's company colour ("ci"), a mark on the tile
        return kind, [{"label": txt(t.get("label")), "value": t.get("value"), "sub": txt(t.get("sub")), "series": t.get("series") or [],
                       **({"ci": t["ci"]} if isinstance(t.get("ci"), int) else {})} for t in meta.get("tiles") or []], m
    if kind == "value_chain":
        return kind, [{"name": txt(x.get("name")), "text": txt(x.get("text")), "sub": txt(x.get("sub"))} for x in meta.get("stages") or []], m
    if kind == "share_bars":
        # feat207cmp (additive): a bar's company colour ("ci"): every bar its company's colour, none highlighted
        return kind, [{"name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell")),
                       **({"ci": x["ci"]} if isinstance(x.get("ci"), int) else {}), **({"own": bool(x["own"])} if "own" in x else {})} for x in meta.get("items") or []], m
    if kind == "layer_bars" or (kind == "valuation_dots" and meta.get("layers")):
        return "layer_bars", _range_rows(meta.get("layers") or []), m
    if kind == "valuation_dots":
        # a dot a company, in its part's row when it has one (design round 1: every company's P/E, the part's median marked)
        return kind, [{"group": txt(x.get("group")) or "All", "name": txt(x.get("name")), "value": num(x.get("x"), x.get("cell"))}
                      for x in meta.get("dots") or []], {**m, **({"medians": meta["medians"]} if meta.get("medians") else {}),
                                                          **({"metric": meta["metric"]} if meta.get("metric") else {}),
                                                          **({"each": True} if meta.get("each") else {})}
    if kind == "seasonality":
        return kind, [{"label": txt(q.get("label")), "q": q.get("q"), "value": num(q.get("value"), q.get("cell"))}
                      for q in meta.get("quarters") or []], m
    if kind == "time_line" and meta.get("series"):
        # feat207cmp (additive): a line a series over the same periods (a comparison's companies side by side, one measure), the periods in
        # the order given (meta "labels"), so a series that lacks an early period never moves it to the end of the axis
        rows = [{"series": txt(s.get("name")) or "Series", "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell")),
                 **({"ci": s["ci"]} if isinstance(s.get("ci"), int) else {})}
                for s in meta.get("series") or [] for p in s.get("points") or []]
        return "time_lines", rows, {**m, **({"order": [txt(x) for x in meta["labels"]]} if meta.get("labels") else {})}
    if kind == "time_line":
        return "time_lines", [{"series": title or "Series", "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell"))}
                              for p in meta.get("points") or []], m
    if kind == "money_flow":
        return kind, [{"title": txt(x.get("title")), "text": txt(x.get("text"))} for x in meta.get("items") or []], \
            {**m, "flows": [{"a": f.get("a"), "b": f.get("b"), "text": txt(f.get("text"))} for f in meta.get("flows") or []]}
    if kind == "ownership_bars":
        return "ownership", [{"company": txt(b.get("name")), "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell"))}
                             for b in meta.get("bars") or [] for p in b.get("parts") or []], m
    if kind == "lanes":
        most = max([v for x in meta.get("lanes") or [] if isinstance(v := (x.get("revenue") or {}).get("value"), (int, float))] or [0])          # one scale, on however many pages
        # a lane: the part's name, its largest companies in one line under it (B's items are names, not steps of how it earns: as A's
        # steps each name took a box and a page of lanes ran off the page)
        return kind, [{"title": txt(x.get("name")), "sub": ", ".join(t for t in (txt(i) for i in x.get("items") or []) if t), "steps": [],
                       "chips": [t for t in (txt(i) for i in x.get("items") or []) if t], "count": txt(x.get("sub")),
                       **({"why": txt(x.get("why"))} if txt(x.get("why")) else {}),
                       **({"value": (x.get("revenue") or {}).get("value"), "display": txt(x.get("revenue")), "of": most}
                          if isinstance(x.get("revenue"), dict) and isinstance((x.get("revenue") or {}).get("value"), (int, float)) else {})}
                      for x in meta.get("lanes") or []], m
    if kind == "nodes" and meta.get("steps"):
        # guide201: how the product is made and reaches its buyer, an illustrated flow (viz/illustrate.step_flow)
        return "step_flow", [{"title": txt(x.get("title")), "text": txt(x.get("text")), "icon": str(x.get("icon") or "")}
                             for x in meta.get("steps") or []], m
    if kind == "nodes":
        parts = meta.get("parts") or []
        if any(x.get("steps") for x in parts):
            # ui197 (the live Cement guide, "How each part earns": six different parts drawn as steps 1 to 6 of one line, under "each row
            # is one part: the steps by which it earns"): parts with their own steps are lanes, a row a part, its steps in order across it
            # (its own kind, "part_steps": a picture of steps, not the parts page's sizes and companies before it, D3)
            return "part_steps", [{"title": txt(x.get("name")),
                              "sub": ", ".join(t for t in (txt(p.get("title")) for p in x.get("products") or []) if t),
                              "steps": [{"title": txt(st.get("title")), "text": txt(st.get("text"))} for st in x.get("steps") or []]}
                             for x in parts], m
        return kind, [{"title": txt(x.get("name")), "text": txt(x.get("what")),
                       "sub": ", ".join(txt(p.get("title")) for p in x.get("products") or [])} for x in parts], m
    if kind == "event_line":
        return "icons", [{"title": txt(x.get("date")), "text": txt(x.get("name")), "sub": txt(x.get("kind")), "badge": ""}
                         for x in meta.get("items") or []], m
    if kind == "segment_mix" and meta.get("groups"):
        # cdeck2b (additive): a bar a period, each split by segment (meta "groups": [{"name", "items"}])
        return kind, [{"group": txt(g.get("name")) or "All", "name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell"))}
                      for g in meta.get("groups") or [] for x in g.get("items") or []], {**m, "share": False, "unit": "%"}
    if kind == "segment_mix":
        # B's items are each segment's share of the family's revenue (a display cell): A prints the value's display, as given
        return kind, [{"group": title or "All", "name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell"))}
                      for x in meta.get("items") or []], {**m, "share": False, "unit": "%"}
    if kind == "matrix":
        cols = [{"id": c.get("id"), "label": txt(c.get("name") if c.get("name") is not None else c.get("label"))} for c in meta.get("cols") or []]
        return "who_sells_what", [{"name": txt(r.get("name")), "cells": {k: True for k, v in (r.get("marks") or {}).items() if v}}
                                  for r in meta.get("rows") or []], {**m, "columns": cols}
    if kind == "small_multiples":       # design round 2: a small line chart a part
        return kind, [{"group": txt(g.get("name")), "label": txt(p.get("label")), "value": num(p.get("value"), p.get("cell"))}
                      for g in meta.get("groups") or [] for p in g.get("points") or []], {**m, "shared": bool(meta.get("shared", True)),
                                                                                       **({"cols": meta["cols"]} if meta.get("cols") else {}),
                                                                                       # cdeck2b (additive): a panel's family median
                                                                                       **({"medians": {txt(g.get("name")): num(
                                                                                           g["median"].get("value"), g["median"])
                                                                                           for g in meta.get("groups") or []
                                                                                           if isinstance(g.get("median"), dict)}}
                                                                                          if any(isinstance(g.get("median"), dict)
                                                                                                 for g in meta.get("groups") or []) else {}),
                                                                                       # hist201 (additive): the median in each period
                                                                                       **({"median_lines": {txt(g.get("name")): [
                                                                                           num(c.get("value"), c) if isinstance(c, dict) else None
                                                                                           for c in g["median_line"]]
                                                                                           for g in meta.get("groups") or []
                                                                                           if isinstance(g.get("median_line"), list)}}
                                                                                          if any(isinstance(g.get("median_line"), list)
                                                                                                 for g in meta.get("groups") or []) else {})}
    if kind == "scorecard":             # design round 2: a part a row, a measure a column, each cell shaded by where it stands
        return kind, [{"name": txt(r.get("name")), "cells": {k: num((c or {}).get("value"), c) for k, c in (r.get("cells") or {}).items()}}
                      for r in meta.get("rows") or []], {**m, "cols": [{"id": c["id"], "label": txt(c.get("label")),
                                                                         "better": c.get("better", "higher")} for c in meta.get("cols") or []]}
    if kind == "waterfall":             # design round 2: the margin bridge, each step a model cell (a cost step drawn down)
        return "margin_waterfall", [{"name": txt(x.get("name")), "kind": x.get("kind") or "delta",
                                     "value": num(x.get("value"), x.get("cell"))} for x in meta.get("steps") or []], m
    if kind == "treemap":               # design round 2: a segment mix with many segments
        return kind, [{"name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell"))} for x in meta.get("items") or []], m
    if kind == "coins":                 # deck241: a hundred of sales in coins (viz/bold_company)
        return kind, [{"key": x.get("key"), "name": txt(x.get("name")), "value": num(x.get("value"), x.get("cell"))} for x in meta.get("parts") or []], \
            {**m, **{k: txt(meta[k]) for k in ("sign", "sub", "kept", "peer", "peers") if meta.get(k)}}
    if kind == "face_bars":             # deck241: a comparison's measures, a bar a company, each row its own scale
        order = list(meta.get("order") or [])
        return kind, [{"name": txt(x.get("name")), "cells": [num((c or {}).get("value"), c) for c in ((x.get("cells") or {}).get(s) for s in order)]}
                      for x in meta.get("measures") or []], {**m, "names": [txt((meta.get("names") or {}).get(s)) for s in order], "sub": txt(meta.get("sub"))}
    if kind == "scatter" and meta.get("circles"):
        # deck241: the company and its peers as circles, the market value the circle's area
        c = meta["circles"]
        return "peer_circles", [{"name": txt(p.get("name")), "x": num(p.get("x"), (p.get("cells") or {}).get("x")),
                                 "y": num(p.get("y"), (p.get("cells") or {}).get("y")), "size": p.get("size"), "me": bool(p.get("me"))}
                                for p in meta.get("points") or []], \
            {**m, "x_label": txt(c.get("x_label")), "y_label": txt(c.get("y_label")), "unit": c.get("unit") or "", "y_word": txt(c.get("y_word")),
             "sub": txt(c.get("sub")), "missing": txt(c.get("missing"))}
    if kind == "scatter":
        # design round 1: where a part's largest companies stand (docs/sections/chain): each dot's two figures as the model prints them
        return "margin_growth", [{"name": txt(p.get("name")), "x": num(p.get("x"), (p.get("cells") or {}).get("x")),
                                  "y": num(p.get("y"), (p.get("cells") or {}).get("y")), "size": p.get("size"),
                                  "group": p.get("group") or ""} for p in meta.get("points") or []], \
            {**m, **{k: meta[k] for k in ("x_label", "y_label", "unit", "label", "lead") if k in meta}}
    if kind == "icons":
        rows = _items_rows(meta.get("items") or [])
        if meta.get("drawn"):          # guide201: cards led by a drawn icon (viz/illustrate.icon_cards)
            return "icon_cards", [{**r, "icon": str(i.get("icon") or "")} for r, i in zip(rows, meta.get("items") or [])], m
        return kind, rows, m
    if kind == "price_events":          # cdeck2b (company plan section 4, additive): a dated line, the index beside it, a band, markers
        def pts(xs):
            return [{"date": p.get("date"), "value": num(p.get("value"), p.get("cell"))} for p in xs or []]
        band = {k: num((v or {}).get("value"), (v or {}).get("cell")) for k, v in (meta.get("band") or {}).items() if isinstance(v, dict)}
        marks = [{"date": x.get("date"), "key": txt(x.get("key")), "name": txt(x.get("name"))} for x in meta.get("markers") or []]
        # drawn through the time lines' entry (layout/blocks._lines reads "events"): the registry of visual kinds is unchanged
        return "time_lines", pts(meta.get("line")), {**m, "events": True, "index": pts(meta.get("index")), "band": band, "markers": marks,
                                             **{k: txt(meta[k]) for k in ("line_name", "index_name") if meta.get(k)},
                                             **({"monthly": True} if meta.get("monthly") else {})}
    if kind == "flag_strip":            # cdeck3b (company plan section 4, page 19, additive): drawn through the dots' entry
        def cv(c):
            return num((c or {}).get("value"), c) if isinstance(c, dict) else {"value": None}
        return "valuation_dots", [{"name": txt(r.get("name")), "value": cv(r.get("value")), "lo": cv(r.get("p10")), "hi": cv(r.get("p90")),
                                   "median": cv(r.get("median")), "out": bool(r.get("out")),
                                   **({"ci": r["ci"]} if isinstance(r.get("ci"), int) else {})} for r in meta.get("groups") or []], \
            {**m, "strip": True}
    if kind in DRAWN:
        return kind, [{k: txt(v) if isinstance(v, list) and k != "series" or k in ("name", "text") else v for k, v in r.items()} for r in meta.get("rows") or []], {**m, **{k: v if k in ("names", "total", "style") else txt(v) for k, v in meta.items() if k in DRAWN_WORDS}}
    if kind in PICTURES:                # deck241: the large pictures (viz/bold.py), every figure its cell's own words
        return kind, *_picture(kind, meta, m)
    return kind, [], m


# deck241: the large pictures' kinds (docs/sections/pictures.py builds them, layout/blocks.py draws them through viz/bold.py)
PICTURES = frozenset({"value_map", "profit_pool", "year_bubbles", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial"})
DRAWN_WORDS = ("lead", "foot", "names", "style", "total", "count", "under", "who", "peer", "span", "own_name", "paid_name", "unit", "beyond", "sign")
DRAWN = frozenset({"parts_map", "coins_over", "ground", "tracks", "cash_flow", "towers", "day_squares", "seats", "hundred_shares", "dated_line"})      # rel247: viz/bold_account, read as given: a cell keeps its own words


def _cell(c: Any) -> dict:
    return num(c.get("value"), c) if isinstance(c, dict) else {"value": None}


def _picture(kind: str, meta: dict, m: dict) -> tuple[list[dict], dict]:
    m = {**m, **{k: txt(meta[k]) for k in ("lead", "foot", "others", "left", "count", "bench_name", "noun") if meta.get(k)}}
    if kind == "value_map":
        return [{"name": txt(g.get("name")), "share": txt(g.get("share")),
                 "items": [{"name": txt(i.get("name")), "value": (i.get("cell") or {}).get("value"), "display": txt(i.get("cell"))}
                           for i in g.get("items") or []]} for g in meta.get("groups") or []], m
    if kind == "profit_pool":
        return [{"name": txt(p.get("name")), **{k: _cell((p.get("cells") or {}).get(k)) for k in ("sales", "margin", "profit", "share")}}
                for p in meta.get("parts") or []], m
    if kind == "year_bubbles":
        return [{"name": txt(d.get("name")), "value": d.get("value"), "display": txt(d.get("cell")), "size": d.get("size")}
                for d in meta.get("dots") or []], {**m, "bench": _cell(meta.get("bench"))}
    if kind == "part_share":
        return [{"name": txt(r.get("name")), "sales": _cell(r.get("sales")), "share": txt(r.get("share")), "does": txt(r.get("does")), "theirs": bool(r.get("theirs")),
                 "cells": {k: _cell(c) for k, c in (r.get("cells") or {}).items()}} for r in meta.get("rows") or []], \
            {**m, "cols": list(meta.get("cols") or []), "whole": _cell(meta.get("whole")), "must": meta.get("must") or 5}
    if kind == "price_profit" and meta.get("years"):          # rel247: no kept closes, its filed years drawn instead (viz/bold_account.ground)
        return list(meta["years"]), {**m, "names": meta.get("names"), "style": "steps", "years": True}
    if kind == "price_profit":
        return [{"label": txt(b.get("label")), "end": b.get("end"), "value": b.get("value"), "display": txt(b.get("cell"))} for b in meta.get("bars") or []], \
            {**m, "line": list(meta.get("line") or []), "last": {"text": txt(meta.get("last")), "on": txt(meta.get("last_on"))},
             "high": {"text": txt(meta.get("high")), "date": meta.get("high_on")}}
    if kind == "parts_flow":
        return [{"name": txt(p.get("name")), "text": txt(p.get("words")), "value": (p.get("cell") or {}).get("value"), "display": txt(p.get("cell"))}
                for p in meta.get("parts") or []], {**m, "total": _cell(meta.get("total"))}
    if kind == "hundred_note":
        return [{"name": txt(c.get("name")), "value": (c.get("cell") or {}).get("value"), "display": txt(c.get("cell"))} for c in meta.get("cuts") or []], m
    return [{"label": txt(q.get("name") or q.get("label")), "value": (q.get("cell") or {}).get("value"), "display": txt(q.get("cell"))}
            for q in meta.get("quarters") or []], {**m, "level": _cell(meta.get("level"))}


def note_of(block: dict) -> str:
    """The deck's note line under a block. ov r1 (round 33; Tata Motors Passenger Vehicles: "The net margin was 24.6% in Mar 2026" on a page without the
    sentence that the year's profit came from outside the business, which stood on the page before): `meta["again"]` is the section's own sentence said
    once more, for a block that opens a page of its own in the deck; the web page has the section whole and says it once (docs/spec.web_sections)."""
    return " ".join(x for x in (block.get("excluded_note"), (block.get("meta") or {}).get("again")) if x)


def a_block(block: dict):
    """A web block as builder A's layout/blocks.py reads one (attributes, its row shapes); a block that already has rows is passed as is."""
    meta = dict(block.get("meta") or {})
    kind, rows, m = block.get("kind") or "", list(block.get("rows") or []), meta
    columns = list(block.get("columns") or [])
    if not rows:
        kind, rows, m = adapt(kind, meta, block.get("title") or "")
        m = dict(m)
        columns = m.pop("columns", None) or columns
    return SimpleNamespace(kind=kind, id=block.get("id") or kind, rows=rows, meta=m, title=block.get("title") or "",
                           how_to_read=block.get("how_to_read") or "", excluded_note=note_of(block),
                           min_h=block.get("min_h") or 0.0, priority=block.get("priority") or 0, span=block.get("span") or 12,
                           splittable=False, columns=columns, visual=True)


def _table_rows(rows: list[dict]) -> list[dict]:
    """A table's rows as their cells; a band row (a group's name across the table, design round 1) keeps its mark."""
    def flat(c):                    # a cell that is a run of spans (names in a line) prints as their joined text
        return {"text": txt(c)} if isinstance(c, list) else c
    return [{**{k: flat(v) for k, v in r["cells"].items()}, **({"__band": True} if r.get("band") else {})}
            if isinstance(r, dict) and isinstance(r.get("cells"), dict) else r for r in rows]


def _text_rows(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        if isinstance(r, dict) and isinstance(r.get("spans"), list):
            out.append({"text": txt(r["spans"])})
        elif isinstance(r, dict) and "text" in r:
            out.append({"text": txt(r["text"])})
    return out


def any_block(block: dict):
    """Any block of a B document as A reads it: a visual mapped (a_block), a table's rows as its cells, a text block's spans joined."""
    if block.get("visual"):
        return a_block(block)
    kind = block.get("kind") or ""
    rows = list(block.get("rows") or [])
    rows = _table_rows(rows) if kind == "table" or block.get("columns") else _text_rows(rows) if kind == "text" else rows
    return SimpleNamespace(kind=kind, id=block.get("id") or kind, rows=rows, meta=dict(block.get("meta") or {}), title=block.get("title") or "",
                           how_to_read=block.get("how_to_read") or "", excluded_note=note_of(block),
                           min_h=block.get("min_h") or 0.0, priority=block.get("priority") or 0, span=block.get("span") or 12,
                           splittable=bool(block.get("splittable")), columns=list(block.get("columns") or []), visual=False)


SPLIT_KINDS = ("lanes", "part_steps", "icons", "nodes", "value_chain", "icon_cards")       # drawn in parts when one picture is taller than a page
# rel164 (live Capital goods, 13 parts, and Software (US), 16): a value chain whose numbered cards need more than a page (5.31 and 5.23 in
# of 4.53) ran off it (L1) and into its how-to-read line (L5); it is drawn in parts like the lanes, each later part numbering on
PAGE_ROOM = 0.99     # of the content height (design round 1: the headline is the page title, above the content area; a visual that
                     # needs the whole content height is one the fitter could not fit, and is drawn in parts)


def split_tall(ab) -> list:
    """A lanes, icons, nodes or value-chain visual taller than a page's content (A's measured need at full width) as consecutive parts that each fit,
    the later ones untitled; any other block as it is. (A's paginator places a visual whole: one taller than a page ran
    off it, L1, and its labels collided, L5.)"""
    if ab.kind not in SPLIT_KINDS or len(ab.rows) < 2:
        return [ab]
    from .layout import blocks
    from .layout.paginate import CONTENT
    if blocks.to_layout_block(ab).need(CONTENT.w) <= CONTENT.h * PAGE_ROOM:
        return [ab]
    half = (len(ab.rows) + 1) // 2
    first = SimpleNamespace(**{**vars(ab), "rows": ab.rows[:half]})
    meta = {**ab.meta, "start": int(ab.meta.get("start") or 0) + half} if ab.kind == "value_chain" else ab.meta
    # design round 1: the later part has no title of its own (never "continued"); it carries on under the first
    rest = SimpleNamespace(**{**vars(ab), "rows": ab.rows[half:], "id": f"{ab.id}:more", "meta": meta, "title": "", "how_to_read": ""})
    return split_tall(first) + split_tall(rest)


def a_spec(spec: Any, split: bool = True):
    """A whole B document (DocSpec or its JSON) as A's to_sections reads one."""
    d = to_json(spec) if isinstance(spec, Contract) else dict(spec)
    # a section whose every block is an appendix table (B's "appendix" section) adds no page of its own (an empty section page is an L4
    # and an L6 finding): its tables join the section before it, and A's paginator lays them out in its appendix pages
    def appendix_only(s):
        bl = s.get("blocks") or []
        return bool(bl) and all((b.get("meta") or {}).get("appendix") for b in bl)

    def on_deck(s):                  # rel247: a chart whose every figure the deck's own drawing prints is the web page's alone
        return [b for b in s.get("blocks") or [] if not (b.get("meta") or {}).get("web_only")]

    def parts(b):
        return split_tall(any_block(b)) if split else [any_block(b)]
    secs: list = []
    for s in d.get("sections") or []:
        bl = [p for b in on_deck(s) for p in parts(b)]
        if appendix_only(s) and secs:
            secs[-1].blocks.extend(bl)
            continue
        secs.append(SimpleNamespace(id=s.get("id") or "", title=s.get("title") or "", headline=s.get("headline") or txt(s.get("headline_spans") or []),
                                    kind=s.get("kind") or "", blocks=bl))
    return SimpleNamespace(kind=d.get("kind"), theme_id=d.get("theme_id"), sections=secs, required=[x.id for x in secs],
                           appendix_blocks=[b.get("id") or b.get("kind") for s in d.get("sections") or [] if appendix_only(s)
                                            for b in s.get("blocks") or []])
