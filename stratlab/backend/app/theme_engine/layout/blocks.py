"""From the shared contracts (contracts.Block / DocSection / DocSpec, builder B's DocSpec) to the paginator's LayoutBlock / SectionSpec.
Builder C calls `to_sections(spec)` (or `to_layout_block(block)` for one block), then paginate.paginate and paginate.compose, then
checks.check; the web takes `scene_for(block, width_class)` for one visual at a width class.

The release-2 fields of Block (title, columns, meta, visual) are read with defaults, so this works on the contract before and after
they land. What each field becomes:
- kind: a visual's name in VISUALS below (a chart, diagram or infographic), "kpi_tiles" (tiles), "table", or "text";
  a block marked `visual` whose kind is not a known visual becomes a scene that reports it (an L1 finding), never a silent gap;
- span (columns of 12): 9-12 full, 7-8 wide, 5-6 half, up to 4 narrow;
- priority: 1 lead, 2 primary (also 0, the contract's default), 3 or more secondary;
- min_h: the block's own when it gives one, else the kind's default (rows times a row height for row charts);
- how_to_read, title: the visual's own line and title; excluded_note: a note line under a visual, a text block after a table;
- splittable: tables only; meta["appendix"]: the block belongs in the appendix; meta["short"]: the short-label dictionary.

Row shapes, a row being a dict of display values (a field may be a cell {"value", "display", "ref"}: its value is plotted and its
display string printed, so the printed string is the formatter's, C2):
- share_bars: {"name", "value"}; meta top_n, unit, dp, rest_label
- layer_bars: {"name", "median", "lo", "hi", "n"}
- seasonality: {"label", "value", "q"}
- kpi_tiles: {"label", "value" (display string), "sub", "series", "peer_median"}
- value_chain: {"name", "text", "sub"}
- money_flow: rows are the actors {"title", "text"} (the first is the industry), meta["flows"] [{"a", "b", "text"}]
- segment_mix: {"group", "name", "value"} (rows without a group form one group named by the block title); meta form, share, order
- ownership: {"company", "label", "value", "change"}
- margin_growth: {"name", "x", "y", "group", "size"}; meta label (names to print), x_label, y_label
- valuation_dots: {"group", "name", "value"}; meta medians {group: cell}, theme_median (a cell), metric
- time_lines: {"series", "label", "value"}; meta zero
- margin_waterfall: {"name", "value", "kind": total | delta}
- who_sells_what: {"name", "cells": {column id: True | False | share | cell}}; the block's columns [{"id", "label"}] are the products
- icons, nodes: {"title", "text", "sub", "badge"}; lanes: {"title", "sub", "steps": [{"title", "text"}]}
- table: columns [{"id", "label", "numeric"}], a row {column id: text | number | cell}
- text: {"text"} paragraphs (or meta["paras"])."""
from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from ..viz import bars, bold_company, diagram, events, flow, lines, matrix, mix, multiples, points, strip, tiles, waterfall
from . import measure as ms
from . import tokens as tk
from .paginate import LayoutBlock, SectionSpec
from .scene import Scene
from .table import TableSpec

DISPLAY_OF = {"value": "display", "x": "display_x", "y": "display_y", "median": "display"}
DENSE_PAD = 0.035              # design round 1: the appendix's companies table, two to a page, rows set closer
ROW_H = 0.3                    # a row chart's height per row


def field(obj: Any, name: str, default: Any) -> Any:
    """A contract field that may not exist yet on this branch's contract (release-2 additive fields)."""
    v = getattr(obj, name, default)
    return default if v is None else v


def cell(v: Any) -> tuple[Any, str | None]:
    """(value, display) of a display-row field: a plain value, or a cell {"value", "display" | "text", "ref"}."""
    if isinstance(v, dict) and ({"value", "display", "text"} & set(v)):
        disp = v.get("display", v.get("text"))
        return v.get("value"), (None if disp is None else str(disp))
    return v, None


def flat(row: dict) -> dict:
    """A display row with each cell split into its value and the display string the visual prints."""
    out = {}
    for k, v in row.items():
        val, disp = cell(v)
        out[k] = val
        if disp is not None and k in DISPLAY_OF:
            out[DISPLAY_OF[k]] = disp
        elif disp is not None and val is None:          # a text cell (a name with its ref): its text is the value
            out[k] = disp
    return out


def text_of(v: Any) -> str:
    val, disp = cell(v)
    if disp is not None:
        return disp
    return "" if val is None else str(val)


def _grouped(rows: list[dict], key: str, default: str) -> list[tuple[str, list[dict]]]:
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(str(r.get(key) or default), []).append(r)
    return list(out.items())


def _opts(meta: dict, *names: str) -> dict:
    return {n: meta[n] for n in names if n in meta}


# ---------- one adapter a visual: (rows, meta, block) -> (viz function, its data args, its keyword args) ----------

def _share(rows, meta, b):
    return bars.share_bars, ([flat(r) for r in rows],), _opts(meta, "top_n", "unit", "dp", "rest_label", "keep_order")


def _layers(rows, meta, b):
    return bars.layer_bars, ([flat(r) for r in rows],), _opts(meta, "unit", "dp")


def _season(rows, meta, b):
    return bars.seasonality, ([flat(r) for r in rows],), _opts(meta, "unit", "dp", "short")


def _tiles(rows, meta, b):
    return tiles.kpi_tiles, ([{**flat(r), "value": text_of(r.get("value"))} for r in rows],), {}


def _chain(rows, meta, b):
    return flow.value_chain, ([flat(r) for r in rows],), ({"start": int(meta["start"])} if meta.get("start") else {})


def _money(rows, meta, b):
    return flow.money_flow, ([flat(r) for r in rows], [flat(f) for f in meta.get("flows") or []]), {}


def _mix(rows, meta, b):
    title = field(b, "title", "") or "All"
    groups = [{"name": g, "parts": [flat(r) for r in rs]} for g, rs in _grouped(rows, "group", title)]
    return mix.segment_mix, (groups,), _opts(meta, "form", "share", "unit", "dp", "order")


def _own(rows, meta, b):
    holders = [{"name": c, "rows": [flat(r) for r in rs if r.get("label")]} for c, rs in _grouped(rows, "company", "?")]
    return mix.ownership_bars, (holders,), _opts(meta, "dp", "move_pts")


def _scatter(rows, meta, b):
    return points.margin_growth, ([flat(r) for r in rows],), _opts(meta, "x_label", "y_label", "unit", "label", "most", "medians", "lead")


def _dots(rows, meta, b):
    if meta.get("strip"):                   # cdeck3b (additive): the company's checks against the family's p10-p90 (viz/strip.py)
        return strip.flag_strip, ([dict(r) for r in rows],), {}
    meds = meta.get("medians") or {}
    out = []
    for g, rs in _grouped(rows, "group", "All"):
        mv, md = cell(meds.get(g)) if g in meds else (None, None)
        out.append({"name": g, "members": [flat(r) for r in rs], "median": mv, "median_display": md})
    tv, td = cell(meta.get("theme_median"))
    return points.valuation_dots, (out,), {**_opts(meta, "unit", "metric", "dp", "each"), "theme_median": tv, "theme_display": td}


def _lines(rows, meta, b):
    if meta.get("events"):                  # cdeck2b (additive): a dated line with its index, band and markers (viz/events.py)
        return _events(rows, meta, b)
    series = [{"name": s, "points": [flat(r) for r in rs], **({"ci": rs[0]["ci"]} if isinstance(rs[0].get("ci"), int) else {})}
              for s, rs in _grouped(rows, "series", field(b, "title", "") or "Series")]
    return lines.time_lines, (series,), _opts(meta, "unit", "dp", "zero", "short", "order")


def _fall(rows, meta, b):
    return waterfall.margin_waterfall, ([flat(r) for r in rows],), _opts(meta, "unit", "dp")


def _matrix(rows, meta, b):
    """Columns from the block's columns, else meta["cols"] (names, or {"id", "name" | "label"}); rows {"name", "cells"} from the block,
    else B's lens shape in meta["rows"]: {"name", "marks": {column id: cell}} (a mark cell with text, "●", is a dot)."""
    specs = field(b, "columns", []) or [c if isinstance(c, dict) else {"id": c, "label": c} for c in meta.get("cols") or []]
    cols = [str(c.get("label") or c.get("name") or c.get("id")) for c in specs]
    ids = [c.get("id") or c.get("label") or c.get("name") for c in specs]
    by_id = dict(zip(ids, cols))
    src = rows or meta.get("rows") or []

    def mark(v):
        if isinstance(v, dict) and "value" not in v:
            return bool(str(v.get("text") or "").strip())
        return v
    rs = [{"name": text_of(r.get("name")),
           "cells": {by_id.get(k, k): mark(v) for k, v in (r.get("cells") or r.get("marks") or {}).items()}} for r in src]
    return matrix.who_sells_what, (rs, cols), _opts(meta, "unit", "dp", "short")


def _multiples(rows, meta, b):
    groups = [{"name": g, "points": [flat(r) for r in rs]} for g, rs in _grouped(rows, "group", "?")]
    meds = meta.get("medians") or {}           # cdeck2b (additive): a panel's family median, a dashed line
    for g in groups:
        if g["name"] in meds:
            v, d = cell(meds[g["name"]])
            if v is not None:
                g["median"] = {"value": v, "display": d}
    lines = meta.get("median_lines") or {}     # hist201 (additive): the median in each period, a dashed line through them
    for g in groups:
        if isinstance(lines.get(g["name"]), list):
            g["median_line"] = [({"value": cell(c)[0], "display": cell(c)[1]} if c is not None and cell(c)[0] is not None else None)
                                for c in lines[g["name"]]]
    return multiples.small_multiples, (groups,), _opts(meta, "shared", "unit", "cols")


def _events(rows, meta, b):
    """cdeck2b (company plan section 4, additive): price_events, a dated line with the index, a band and markers."""
    band = {}
    for k, v in (meta.get("band") or {}).items():
        val, disp = cell(v)
        if val is not None:
            band[k] = {"value": val, "display": disp}
    return events.price_events, ([flat(r) for r in rows],), {"index": [flat(r) for r in meta.get("index") or []], "band": band,
                                                             "markers": list(meta.get("markers") or []),
                                                             **_opts(meta, "unit", "dp", "line_name", "index_name", "monthly")}


def _scorecard(rows, meta, b):
    rs = [{"name": text_of(r.get("name")), "cells": {k: {"value": cell(v)[0], "display": cell(v)[1]} for k, v in (r.get("cells") or {}).items()}}
          for r in rows]
    return multiples.scorecard, (rs, list(meta.get("cols") or [])), {}


def _treemap(rows, meta, b):
    return multiples.treemap, ([flat(r) for r in rows],), {}


def _icons(rows, meta, b):
    if meta.get("asks"):            # rel247: the guide's sheet of questions, a row each across the page
        from ..viz import illustrate
        return illustrate.question_rows, ([flat(r) for r in rows],), {}
    return diagram.icons, ([flat(r) for r in rows],), _opts(meta, "cols", "beside", "fallback")


def _lanes(rows, meta, b):
    return diagram.lanes, ([flat(r) for r in rows],), {}


def _nodes(rows, meta, b):
    return diagram.nodes, ([flat(r) for r in rows],), {}


def _icon_cards(rows, meta, b):
    from ..viz import illustrate
    return illustrate.icon_cards, ([flat(r) for r in rows],), _opts(meta, "cols")


def _steps(rows, meta, b):
    from ..viz import illustrate
    return illustrate.step_flow, ([flat(r) for r in rows],), {}


def _bold(name: str, *names: str) -> Callable:
    """deck241: a large picture (viz/bold.py): its rows as the bridge shaped them, and the meta it reads by name."""
    def adapter(rows, meta, b):
        from ..viz import bold
        kw = _opts(meta, "lead", *names)
        if name == "price_profit" and meta.get("years"):
            return _drawn("ground", "names", "style")(rows, meta, b)
        if name == "price_profit":
            return bold.price_profit, (list(meta.get("line") or []), [dict(r) for r in rows]), kw
        return getattr(bold, name), ([dict(r) for r in rows],), kw
    return adapter


def _coins(rows, meta, b):
    return bold_company.hundred_coins, ([flat(r) for r in rows],), _opts(meta, "sign", "sub", "kept", "peer", "peers")


def _drawn(name: str, *names: str) -> Callable:
    """rel247: one of the company deck's large pictures (viz/bold_account), its rows and words as the document gives them."""
    def adapter(rows, meta, b):
        from ..viz import bold_account
        return bold_account.KINDS[name], ([dict(r) for r in rows],), _opts(meta, "lead", "foot", *names)
    return adapter


def _circles(rows, meta, b):
    return bold_company.peer_circles, ([flat(r) for r in rows],), _opts(meta, "x_label", "y_label", "unit", "y_word", "sub", "missing")


def _faces(rows, meta, b):
    ms_ = [{"name": r.get("name"), "cells": [{"value": v, "display": d or "–"} for v, d in (cell(c) for c in r.get("cells") or [])]} for r in rows]
    return bold_company.face_bars, (ms_, list(meta.get("names") or [])), _opts(meta, "sub")


# kind -> (adapter, LayoutBlock kind, min height, height per row, ideal height, max height)
VISUALS: dict[str, tuple[Callable, str, float, float, float, float]] = {
    "share_bars": (_share, "visual", 1.4, ROW_H, 3.5, 4.6),
    "layer_bars": (_layers, "visual", 1.4, ROW_H, 3.0, 5.2),       # polish171: up to 5.2 in, so its labelled axis fits under many rows
    "seasonality": (_season, "visual", 2.2, 0.0, 3.0, 4.0),
    "kpi_tiles": (_tiles, "tiles", 1.7, 0.0, 1.8, 2.6),
    "value_chain": (_chain, "visual", 2.0, 0.0, 2.8, 3.6),
    "money_flow": (_money, "visual", 3.6, 0.0, 4.4, 5.2),
    "segment_mix": (_mix, "visual", 1.6, 0.45, 3.0, 4.6),
    "ownership": (_own, "visual", 1.6, 0.45, 3.0, 4.6),
    "margin_growth": (_scatter, "visual", 2.4, 0.0, 3.6, 5.2),
    "valuation_dots": (_dots, "visual", 1.4, 0.3, 3.0, 4.6),
    "time_lines": (_lines, "visual", 2.4, 0.0, 3.2, 4.2),
    "margin_waterfall": (_fall, "visual", 2.6, 0.0, 3.4, 4.4),
    "who_sells_what": (_matrix, "visual", 1.4, 0.3, 3.0, 5.0),
    "icons": (_icons, "visual", 1.0, 0.0, 3.0, 4.6),
    "lanes": (_lanes, "visual", 2.4, 0.0, 3.6, 5.2),
    "part_steps": (_lanes, "visual", 2.4, 0.0, 3.6, 5.2),        # ui197: each part's own steps, a lane a part (the guide's "how each part earns")
    "nodes": (_nodes, "visual", 1.6, 0.0, 2.8, 3.8),
    "icon_cards": (_icon_cards, "visual", 1.2, 0.0, 3.6, 5.4),    # guide201: cards led by a drawn icon (the guide's explainer)
    "step_flow": (_steps, "visual", 2.4, 0.0, 4.0, 5.4),        # guide201: how the product is made, icon circles joined by arrows
    "small_multiples": (_multiples, "visual", 2.4, 0.0, 3.8, 5.2),
    "scorecard": (_scorecard, "visual", 1.6, 0.32, 3.6, 5.2),
    "treemap": (_treemap, "visual", 2.4, 0.0, 3.6, 4.8),
    # deck241: the large pictures, a page each (viz/bold.py)
    "value_map": (_bold("value_map"), "visual", 3.2, 0.0, 4.9, 5.4),
    "profit_pool": (_bold("profit_pool", "foot"), "visual", 3.2, 0.0, 4.9, 5.4),
    "year_bubbles": (_bold("year_bubbles", "bench", "bench_name"), "visual", 3.2, 0.0, 4.9, 5.4),
    "part_share": (_bold("part_share", "cols", "whole", "others", "foot", "must", "noun", "short"), "visual", 3.2, 0.0, 4.9, 5.4),
    "price_profit": (_bold("price_profit", "last", "high", "foot"), "visual", 3.4, 0.0, 4.9, 5.4),
    "parts_flow": (_bold("parts_flow", "total", "count", "noun"), "visual", 3.2, 0.0, 4.6, 5.4),
    "hundred_note": (_bold("hundred_note", "left", "foot"), "visual", 2.6, 0.0, 3.4, 5.4),
    "year_dial": (_bold("year_dial", "level", "foot"), "visual", 3.2, 0.0, 4.9, 5.4),
    # deck241 (viz/bold_company): each takes a page of its own
    "coins": (_coins, "visual", 4.2, 0.0, 5.2, 5.28),
    "peer_circles": (_circles, "visual", 4.4, 0.0, 5.2, 5.28),
    "face_bars": (_faces, "visual", 2.6, 0.45, 5.2, 5.28),
    # rel247 (viz/bold_account): the company deck's pages; each leaves room for a table or a row of tiles under it
    "parts_map": (_drawn("parts_map"), "visual", 2.4, 0.0, 3.6, 4.6),
    "coins_over": (_drawn("coins_over", "sign", "total", "count", "under", "beyond"), "visual", 4.2, 0.0, 5.2, 5.28),
    "ground": (_drawn("ground", "names", "style"), "visual", 2.9, 0.0, 3.7, 5.2),
    "tracks": (_drawn("tracks", "who", "peer", "span"), "visual", 1.6, 0.62, 4.6, 5.2),
    "cash_flow": (_drawn("cash_flow", "total", "count", "under"), "visual", 2.7, 0.0, 3.2, 5.0),
    "towers": (_drawn("towers", "own_name", "paid_name"), "visual", 2.8, 0.0, 3.6, 5.2),
    "day_squares": (_drawn("day_squares"), "visual", 2.4, 0.4, 4.6, 5.2),
    "seats": (_drawn("seats"), "visual", 1.9, 0.0, 4.2, 5.2),
    "hundred_shares": (_drawn("hundred_shares", "unit"), "visual", 3.0, 0.2, 4.7, 5.2),
    "dated_line": (_drawn("dated_line"), "visual", 2.6, 0.0, 4.6, 5.2),
}
ALIASES = {"tiles": "kpi_tiles", "kpis": "kpi_tiles", "waterfall": "margin_waterfall", "valuation": "valuation_dots", "scatter": "margin_growth",
           "lines": "time_lines", "timeline": "time_lines", "matrix": "who_sells_what", "chain": "value_chain",
           "moneymap": "money_flow", "money_map": "money_flow", "shares": "share_bars", "peer_shares": "share_bars"}
TABLES = {"table", "companies", "appendix_table"}
TEXTS = {"text", "prose", "paras", "note"}


def kind_of(block) -> str:
    k = str(block.kind or "").strip().lower()
    return ALIASES.get(k, k)


def _span(n: int) -> str:
    n = int(n or 12)
    return "full" if n >= 9 else "wide" if n >= 7 else "half" if n >= 5 else "narrow"


def _priority(p: int) -> int:
    p = int(p or 0)
    return 1 if p == 1 else 3 if p >= 3 else 2


def _unknown(kind: str, bid: str):
    def build(w: float, h: float) -> Scene:
        sc = Scene(w, h, kind=kind or "visual", id=bid)
        sc.overflow.append(f"{bid}: no visual named '{kind}' (the block cannot be drawn)")
        return sc
    return build


def _with_note(build: Callable[..., Scene], text: str, bid: str) -> Callable[..., Scene]:
    """The visual built a note line shorter, the block's excluded note under it."""
    def wrapped(w: float, h: float) -> Scene:
        nh = ms.text_height([text], tk.SMALL, w)
        child = build(w=w, h=max(0.1, h - nh - tk.S1))
        sc = Scene(w, h, kind=child.kind, id=bid, title=child.title, how_to_read=child.how_to_read)
        sc.meta.update(child.meta)
        sc.place(0, 0, child)
        sc.text(0, h - nh, w, text, tk.SMALL, h=nh, color=tk.C["muted"], role="note")
        return sc
    return wrapped


def visual_builder(block) -> Callable[..., Scene]:
    """build(w=, h=) -> Scene for a visual block."""
    k = kind_of(block)
    bid = block.id or k
    if k not in VISUALS:
        return _unknown(k, bid)
    rows = list(block.rows or [])
    meta = dict(field(block, "meta", {}))
    fn, args, kw = VISUALS[k][0](rows, meta, block)
    kw = {**kw, "vid": bid}
    if block.how_to_read:
        kw["how"] = block.how_to_read
    if field(block, "title", ""):
        kw["title"] = field(block, "title", "")
    build = partial(fn, *args, **kw)
    if block.excluded_note:
        build = _with_note(build, block.excluded_note, bid)
    return build


def table_spec(block) -> TableSpec:
    cols = field(block, "columns", [])
    meta = dict(field(block, "meta", {}))
    if not cols:                   # no declared columns: the first row's keys, numeric when its values are numbers
        first = (block.rows or [{}])[0]
        cols = [{"id": k, "label": k, "numeric": isinstance(cell(v)[0], int | float) and not isinstance(cell(v)[0], bool)}
                for k, v in first.items()]
    head = [str(c.get("label") or c.get("id") or "") for c in cols]
    numeric = [bool(c.get("numeric")) for c in cols]
    rows = [[text_of(r.get(c.get("id"))) for c in cols] for r in block.rows or []]
    tags = [[precision_tag(r.get(c.get("id"))) for c in cols] for r in block.rows or []]
    name_col = meta.get("name_col", next((i for i, n in enumerate(numeric) if not n), 0))
    bands = [bool(isinstance(r, dict) and r.get("__band")) for r in block.rows or []]
    return TableSpec(head, rows, numeric, name_col, dict(meta.get("short") or {}), tags=tags if any(any(t) for t in tags) else None,
                     bands=bands if any(bands) else None, pad_y=DENSE_PAD if meta.get("two_up") or meta.get("appendix") or meta.get("dense") else 0.05,
                     even=bool(meta.get("even")))


def precision_tag(v: Any) -> str:
    """"whole" for a percentage cell the formatter printed whole on purpose (its value is a whole number and its text has no decimals:
    an EBITDA margin filed in whole points, docs/fmt.pct(whole=True)); "" otherwise. L7 compares such cells only with each other."""
    if not isinstance(v, dict) or v.get("kind") != "pct":
        return ""
    val, text = v.get("value"), v.get("text", v.get("display"))
    if not isinstance(val, int | float) or isinstance(val, bool) or text is None or float(val) != int(float(val)):
        return ""
    from .checks import decimals
    return "whole" if decimals(str(text)) == 0 else ""


def _min_h(block, k: str) -> tuple[float, float | None, float | None]:
    _a, _lk, base, per_row, ideal, most = VISUALS[k]
    if k == "icons" and field(block, "meta", {}).get("asks"):
        most = VISUALS["icon_cards"][5]         # rel247: the sheet of questions takes the page's height, as cards do
    n = len(block.rows or [])
    if k in ("segment_mix", "ownership", "valuation_dots"):
        key = {"segment_mix": "group", "ownership": "company", "valuation_dots": "group"}[k]
        n = len({str(r.get(key) or "") for r in block.rows or []})
    if k == "share_bars":                  # the top N and one bar for the rest
        top = int(field(block, "meta", {}).get("top_n", 8))
        n = min(n, top + 1)
    # a floor only (half a row's share each): the visual's measured fit (fitter) decides what it needs
    need = base + per_row * n * 0.5
    if block.excluded_note:
        need += ms.lh(tk.SMALL) + tk.S1
    own = float(block.min_h or 0.0)
    lo = max(own, need) if own else need
    return lo, max(lo, ideal), max(lo, most)


def checker(build: Callable[..., Scene], most: float | None = None) -> Callable[[float, float], bool]:
    """ok(w, h): the visual at (w, h) draws with nothing cut off and no label collision (L1, L5), measured by building it (cached).
    polish171: below `most` (the kind's tallest), a chart that wants its value axis and had no room for it (meta "axis": "no_room", a bar
    chart with whiskers) is not yet ok, so the paginator gives it the height its labelled axis needs when the page has it."""
    from .checks import check_scene
    cache: dict[tuple[float, float], bool] = {}

    def ok(w: float, h: float) -> bool:
        key = (round(w, 3), round(h, 3))
        if key not in cache:
            sc = build(w=w, h=h)
            short = most is not None and h < most - 1e-6 and any(g.meta.get("axis") == "no_room" for g in sc.scenes())
            cache[key] = not short and not [f for f in check_scene(sc) if f.code in ("L1", "L5")]
        return cache[key]
    return ok


def fitter(build: Callable[..., Scene], lo: float, ok: Callable[[float, float], bool] | None = None) -> Callable[[float], float]:
    """fit(w): the least height (to 0.05 in), from `lo` up to a page's content height, at which the visual at width w draws with
    nothing cut off and no label collision (measured by building it: the paginator then reserves that much). A visual that does not
    draw whole even on a full page asks for the full page, and the gate reports what still does not fit."""
    ok = ok or checker(build)
    cache: dict[float, float] = {}

    def fit(w: float) -> float:
        key = round(w, 3)
        if key not in cache:
            if ok(w, lo):
                cache[key] = lo
            else:                    # the first passing height in 15% steps, then halved down to 0.05 in
                prev, h = lo, lo
                while h < tk.CONTENT_H - 1e-6 and not ok(w, h):
                    prev, h = h, min(h * 1.15, tk.CONTENT_H)
                if ok(w, h):
                    a, b = prev, h
                    while b - a > 0.05:
                        mid = (a + b) / 2
                        a, b = (a, mid) if ok(w, mid) else (mid, b)
                    h = b
                cache[key] = h
        return cache[key]
    return fit


def to_layout_block(block) -> LayoutBlock:
    """One contracts.Block as the paginator's LayoutBlock."""
    k = kind_of(block)
    meta = dict(field(block, "meta", {}))
    common = {"id": block.id or k, "priority": _priority(block.priority), "span": _span(block.span), "title": field(block, "title", ""),
              "appendix": bool(meta.get("appendix")), "appendix_ok": bool(meta.get("appendix_ok", True)), "own_page": bool(meta.get("own_page")),
              "kicker": str(meta.get("kicker") or ""),
              "headline": "".join(str(x.get("text") or "") for x in meta.get("headline_spans") or [] if isinstance(x, dict))}
    if k in TABLES:
        return LayoutBlock(kind="table", table=table_spec(block), splittable=bool(block.splittable), min_h=float(block.min_h or 0.5),
                           two_up=bool(meta.get("two_up")), up=int(meta.get("up") or 2), **common)
    if k in TEXTS:
        paras = [text_of(r.get("text")) for r in block.rows or [] if text_of(r.get("text")).strip()] or list(meta.get("paras") or [])
        return LayoutBlock(kind="text", paras=paras, min_h=float(block.min_h or 0.3), splittable=False, **common)
    if k in VISUALS:
        lo, ideal, most = _min_h(block, k)
        build = visual_builder(block)
        ok = checker(build, most)
        spark = k == "kpi_tiles" and any(len([v for v in (r.get("series") or []) if v is not None]) >= 2
                                         for r in (block.rows or []) if isinstance(r, dict))
        return LayoutBlock(kind=VISUALS[k][1], build=build, min_h=lo, ideal_h=ideal, max_h=most, splittable=False, fit=fitter(build, lo, ok),
                           ok=ok, vkind=k, spark=spark, **common)
    return LayoutBlock(kind="visual", build=_unknown(k, block.id or k), min_h=float(block.min_h or 1.0), splittable=False, **common)


def to_section(section, required: bool = True, mergeable: bool = False) -> SectionSpec:
    """One contracts.DocSection: its blocks in order, a table's excluded note as a text block after it."""
    blocks: list[LayoutBlock] = []
    for b in section.blocks:
        lb = to_layout_block(b)
        blocks.append(lb)
        if lb.kind == "table" and b.excluded_note and not field(b, "meta", {}).get("no_note"):
            blocks.append(LayoutBlock(f"{lb.id}:note", kind="text", priority=3, paras=[b.excluded_note], min_h=0.3, splittable=False,
                                      appendix=lb.appendix))          # ov r1 (Nuclear: "lowest, highest and how many companies ..." on a page, its table in the appendix)
    return SectionSpec(section.id, section.title or section.id, field(section, "headline", ""), blocks, required, mergeable)


def to_sections(spec, mergeable_kinds: set[str] | frozenset = frozenset()) -> list[SectionSpec]:
    """Every section of a contracts.DocSpec, in order (the analysis deck's or the guide's pages)."""
    return [to_section(s, mergeable=field(s, "kind", "") in mergeable_kinds) for s in spec.sections]


def scene_for(block, width_class: str = "wide", h: float | None = None) -> Scene:
    """One visual block's scene at a web width class (tokens.json width_classes), at `h` when given, else at the height its content
    needs (from the block's ideal height up)."""
    lb = to_layout_block(block)
    if lb.build is None:
        raise ValueError(f"{block.id}: a {lb.kind} block is not a visual (the web builds tables from its display rows)")
    w = tk.WIDTH_CLASSES[width_class]
    if h:
        return lb.build(w=w, h=h)
    # the web's height follows the content: from the ideal height, taller in steps until nothing overflows or collides (the narrow
    # class often re-lays a visual out down the page); what still does not fit at 6x is returned with its findings (rel164: 3x was too
    # short for a long value chain read down a phone's page, live Capital goods' 13 parts and Software (US)'s 16 needed 15.6 and 16.0 in
    # of 13.6; the page scrolls, so the picture is as tall as its words)
    from .checks import check_scene
    base = lb.ideal(w)
    for k in range(34):
        sc = lb.build(w=w, h=base * (1 + 0.15 * k))
        if not [f for f in check_scene(sc) if f.code in ("L1", "L5")]:
            break
    sc.meta["web_h"] = sc.h
    return sc
