"""Bar visuals: share bars (top-N plus the rest, missing values called out), layer comparison bars (median with the range and n), and
the seasonality strip (the 8 kept quarters). Every bar starts at zero."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from .base import (
    Label,
    axis_labels,
    axis_text,
    draw_axis_labels,
    drop,
    fmt,
    frame,
    money_unit,
    name_column,
    names_note,
    nice_ticks,
    note,
    periods,
    place_labels,
    show,
    tick_text,
    zero_domain,
)


def _unit_of(rows: list[dict], unit: str) -> str:
    """The unit the bars' own display strings print with ("x" for 0.6x, "%" for 21.8%), else the chart's."""
    ends = {str(r.get("display") or "").strip()[-1:] for r in rows if r.get("display")}
    return "x" if ends == {"x"} else "%" if ends == {"%"} else money_unit(rows) or unit


def _ticks(lo: float, hi: float, X, unit: str, size: float) -> tuple[list[float], list[str], float]:
    """(ticks inside the domain, as few as read apart and at least two; their labels; half a label's width)."""
    for n in (4, 3, 2):
        ticks = [t for t in nice_ticks(lo, hi, n) if lo - 1e-9 <= t <= hi + 1e-9]
        labels = tick_text(ticks, unit)
        half = max(ms.width(t, size) for t in labels) / 2 + 0.01
        if len(ticks) < 2 or all(X(b) - X(a) >= 2 * half + tk.S1 for a, b in zip(ticks, ticks[1:])):
            break
    return ticks, labels, half


def _value_ticks(sc: Scene, box, lo: float, hi: float, X, unit: str, size: float, vid: str, top_y: float | None = None,
                 after: float = -1e9):
    """Labelled ticks along the bottom of a bar chart's plot, their grid lines behind the bars; the box left above them. With `top_y`, the
    labels sit on that line above the plot instead (the title's row, those right of `after`, the title's end) and the plot keeps its
    whole box."""
    lab_h = ms.lh(size)
    plot = box if top_y is not None else box.top(box.h - lab_h - tk.S1)
    ticks, labels, half = _ticks(lo, hi, X, unit, size)
    kept = [(t, lab) for t, lab in zip(ticks, labels) if min(max(X(t) - half, box.x), box.right - 2 * half) >= after]
    for t, lab in kept:
        sc.line(X(t), plot.y, X(t), plot.bottom, tk.C["line"], 0.5, role="grid")
        x = min(max(X(t) - half, box.x), box.right - 2 * half)          # the end labels kept inside the chart
        sc.text(x, plot.bottom + tk.S1 if top_y is None else top_y, 2 * half, lab, size, h=lab_h, align="center", color=tk.C["muted"],
                role="tick", group=f"{vid}:xticks")
    return plot


def _top_row(sc: Scene, box, lo: float, hi: float, X, unit: str, size: float) -> float | None:
    """Where a chart with no room under its rows can label its axis: the title's row, right of the title (its end returned), when at least
    two ticks' labels sit clear of it; None otherwise."""
    from ..layout.scene import Text
    title = next((it for it in sc.items if isinstance(it, Text) and it.role == "title"), None)
    if title is None or len(title.lines) != 1:
        return None
    ticks, _labels, half = _ticks(lo, hi, X, unit, size)
    end = title.x + max(title.widths or [0.0]) + tk.S2
    clear = [t for t in ticks if min(max(X(t) - half, box.x), box.right - 2 * half) >= end]
    return end if len(clear) >= 2 else None


def _hbars(sc: Scene, box, rows: list[dict], unit: str, dp: int, size: float = tk.SMALL, vid: str = "") -> None:
    """Horizontal bars, one per row {"name", "value", "color", "lo", "hi", "note"}: names on the left (at most 2 lines), the value after
    each bar's end (inside the plot, never over another label), a zero line, optional range whiskers."""
    if not rows:
        return
    names = [r["name"] for r in rows]
    where, nw = name_column(names, box.w, size)
    above = where == "above"
    if above:
        nw = 0.0
    vals = [r["value"] for r in rows] + [r.get("lo") for r in rows if r.get("lo") is not None] + [r.get("hi") for r in rows if r.get("hi") is not None]
    lo, hi = zero_domain(vals)
    if lo < 0 and any(r.get("lo") is not None for r in rows):
        lo -= (hi - lo) * 0.06      # design round 2: a whisker that reaches below zero starts at its own end cap, clear of the plot's edge
    texts = [show(r["value"], r.get("display"), unit, dp) + (f"  {r['note']}" if r.get("note") else "") for r in rows]
    label_room = max(ms.width(t, size) for t in texts) + tk.S2
    px0, px1 = box.x + (nw + tk.S2 if nw else 0.0), box.right - label_room
    span = max(px1 - px0, 0.5)
    X = lambda v: px0 + (v - lo) / (hi - lo) * span
    if any(r.get("lo") is not None and r.get("hi") is not None for r in rows):
        # polish171 (live hospitals: debt-to-equity whiskers with no scale): a range's ends carry no value of their own, so a chart with
        # whiskers has a value axis with labelled ticks under it (the bars keep their own labels), where its rows keep room for their names
        hs = [len(ms.wrap(n, size, box.w if above else max(nw - tk.S1, 0.1))) * ms.lh(size) for n in names]
        room = box.h - ms.lh(size) - tk.S1
        if (room - sum(hs) >= 0.0) if above else (room / len(rows) >= max(hs) + 0.02):
            box = _value_ticks(sc, box, lo, hi, X, _unit_of(rows, unit), size, vid)
            sc.meta["axis"] = "drawn"
        elif (end := _top_row(sc, box, lo, hi, X, _unit_of(rows, unit), size)) is not None:
            title_y = next(it.y for it in sc.items if getattr(it, "role", "") == "title")
            _value_ticks(sc, box, lo, hi, X, _unit_of(rows, unit), size, vid, top_y=title_y, after=end)     # the title's row, right of it
            sc.meta["axis"] = "drawn"
        else:
            sc.meta["axis"] = "no_room"          # the paginator gives it more height when the page has it (layout/blocks.checker)
    name_h = [len(ms.wrap(n, size, box.w)) * ms.lh(size) if above else 0.0 for n in names]
    slot = (box.h - sum(name_h)) / len(rows)
    bar_h = max(0.08, min(0.32, slot * 0.6))
    labels = []
    y = box.y
    for i, r in enumerate(rows):
        if above:
            sc.text(box.x, y, box.w, r["name"], size, h=name_h[i], max_lines=2, color=tk.C["ink"], role="name")
            y += name_h[i]
            cy = y + slot / 2
        else:
            cy = y + slot / 2
            nl = ms.wrap(r["name"], size, nw - tk.S1)
            nh = len(nl) * ms.lh(size)
            sc.text(box.x, cy - nh / 2, nw - tk.S1, r["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        y += slot
        x0, x1 = sorted((X(0), X(r["value"])))
        hl = bool(r.get("highlight"))
        sc.rect(x0, cy - bar_h / 2, max(x1 - x0, 0.002), bar_h, tk.C["accent"] if hl else r.get("color") or tk.category(0),
                role="highlight" if hl else r.get("role", "cat:0"),
                tip=f"{r['name']}: {show(r['value'], r.get('display'), unit, dp)}")
        if r.get("lo") is not None and r.get("hi") is not None:
            a, b = X(r["lo"]), X(r["hi"])
            sc.line(a, cy, b, cy, tk.C["ink2"], 1.2, role="range")
            for v in (a, b):
                sc.line(v, cy - bar_h / 2, v, cy + bar_h / 2, tk.C["ink2"], 1.2, role="range")
        end = max(x1, X(r["hi"]) if r.get("hi") is not None else x1)
        text = texts[i]
        top = cy - ms.lh(size) / 2
        labels.append(Label(text, size, (end, cy), [(end + tk.S1, top, "left"), (end + tk.S1, top - ms.lh(size) * 0.9, "left"),
                                                    (end + tk.S1, top + ms.lh(size) * 0.9, "left")], role="value", group=f"{vid}:values"))
    sc.line(X(0), box.y, X(0), box.bottom, tk.C["ink2"], 0.75, role="zero")
    sc.meta["names"] = where
    place_labels(sc, labels, area=box)


def share_bars(items: list[dict], *, w: float, h: float, top_n: int = 8, unit: str = "%", dp: int = 1, title: str = "",
               how: str = "Each bar is a company's share; the rest are summed in the last bar. Bars start at zero.",
               rest_label: str = "Rest", vid: str = "share_bars", keep_order: bool = False) -> Scene:
    """items: [{"name", "value"}] (value None when not disclosed). The top `top_n` by value, then one bar for the rest; members with no
    value are dropped from the bars and named under them."""
    sc, box = frame("share_bars", w, h, title, how, vid)
    have = [i for i in items if i.get("value") is not None]
    missing = [i for i in items if i.get("value") is None]
    for m in missing:
        drop(sc, m["name"], "no figure disclosed")
    if not keep_order:          # design round 2: a measure where lower is better comes best (lowest) first, in the order given
        have.sort(key=lambda i: -i["value"])
    top, rest = have[:top_n], have[top_n:]
    if keep_order and not rest and len(top) >= 3 and periods([{"name": i["name"]} for i in top]):
        # ui197 (the v1 decks' column charts by year: "charts with real axes, gridlines, ticks and value labels"): a figure over the years
        # is columns, oldest on the left, on a labelled value axis, the latest in the accent (the page's headline is about it)
        box = note(sc, box, names_note("No figure", [m["name"] for m in missing]))
        qs = [{"label": i["name"], "value": i["value"], "display": i.get("display")} for i in top]
        _columns(sc, box, qs, unit, dp, vid, None, qs[-1])
        sc.meta["form"] = "columns"
        return sc
    # design round 1: one ink for the bars, the accent only where it means something (the largest, the one the page is about)
    own = any(isinstance(i.get("ci"), int) for i in top)    # feat207cmp (additive): each bar its company's colour, none highlighted
    rows = [{"name": i["name"], "value": i["value"], "display": i.get("display"), "color": tk.category(i["ci"] if own else 0),
             "role": tk.role(i["ci"]) if own else "cat:0", "highlight": not own and k == 0 and len(top) > 1} for k, i in enumerate(top)]
    if rest:
        rows.append({"name": f"{rest_label} ({len(rest)})", "value": sum(i["value"] for i in rest), "color": tk.C["rest"], "role": "rest"})
    box = note(sc, box, names_note("No figure", [m["name"] for m in missing]))
    _hbars(sc, box, rows, unit, dp, vid=vid)
    return sc


def layer_bars(layers: list[dict], *, w: float, h: float, unit: str = "%", dp: int = 1, title: str = "",
               how: str = "Bar: median. Whisker: lowest to highest. n: members.",
               vid: str = "layer_bars") -> Scene:
    """layers: [{"name", "median", "lo", "hi", "n"}]; a layer without a median is dropped (named, with its reason)."""
    sc, box = frame("layer_bars", w, h, title, how, vid)
    rows = []
    for i, l in enumerate(layers):
        if l.get("median") is None:
            drop(sc, l["name"], "no member with a figure")
            continue
        rows.append({"name": l["name"], "value": l["median"], "display": l.get("display"), "lo": l.get("lo"), "hi": l.get("hi"),
                     "note": f"n={l.get('n', 0)}",
                     "color": tk.category(0), "role": "cat:0"})          # one colour: each bar is named, and a theme may have 9+ layers
    if len(rows) > 1:                      # the highest median in the accent
        top = max(range(len(rows)), key=lambda k: rows[k]["value"])
        rows[top]["highlight"] = True
    box = note(sc, box, names_note("No member with a figure", [d.member for d in sc.dropped]))
    _hbars(sc, box, rows, unit, dp, vid=vid)
    return sc


def _columns(sc: Scene, box, qs: list[dict], unit: str, dp: int, vid: str, short: dict[str, str] | None = None,
             hl: dict | None = None) -> None:
    """Columns, one a period, oldest on the left, from zero: a value axis on the left with labelled ticks and grid lines behind the
    columns, each column's value over it, the periods under them (grouped or stacked at a narrow width, every label whole). `hl`, a
    column in the accent. When the values do not fit over their columns, the periods are drawn as rows instead."""
    lo, hi = zero_domain([q["value"] for q in qs])
    ticks = nice_ticks(lo, hi, 4)
    lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
    size = tk.SMALL
    # deep206deck: a money axis in its words where they fit the chart's width (axis_text), else the plain numbers as before
    tlabs = axis_text(ticks, money_unit(qs), box.w, tk.SMALL) if money_unit(qs) else [fmt(t, "", 0) for t in ticks]
    if tlabs == tick_text(ticks, "") and money_unit(qs):
        tlabs = [fmt(t, "", 0) for t in ticks]
    tw = max(ms.width(t, size) for t in tlabs) + tk.S1
    lab_h = ms.lh(size)
    px0, px1 = box.x + tw + tk.S1, box.right
    slot = (px1 - px0) / len(qs)
    vtexts = [show(q["value"], q.get("display"), "", dp) for q in qs]
    if max(ms.width(v, size) for v in vtexts) > slot * 0.95:
        # the values do not fit over their columns (the narrow class, large figures): the periods as rows, oldest on top
        rows = [{"name": q["label"], "value": q["value"], "display": vtexts[i], "color": tk.category(0), "role": "cat:0",
                 "highlight": q is hl} for i, q in enumerate(qs)]
        _hbars(sc, box, rows, unit, dp, vid=vid)
        sc.meta["axis"] = "rows"
        return
    ax = axis_labels([q["label"] for q in qs], slot, size, short)
    ax_h = ax["rows"] * lab_h + (0.04 if ax["groups"] else 0.0)
    py0, py1 = box.y + lab_h, box.bottom - ax_h - tk.S1
    Y = lambda v: py1 - (v - lo) / (hi - lo) * (py1 - py0)
    for t, tl in zip(ticks, tlabs):
        sc.line(px0, Y(t), px1, Y(t), tk.C["line"], 0.5, role="grid")
        sc.text(box.x, Y(t) - lab_h / 2, tw, tl, size, h=lab_h, align="right", color=tk.C["muted"], role="tick", group=f"{vid}:ticks")
    bw = slot * 0.62
    labels = []
    for i, q in enumerate(qs):
        cx = px0 + slot * (i + 0.5)
        top, base = Y(max(q["value"], 0)), Y(min(q["value"], 0))
        v = vtexts[i]
        on = q is hl
        sc.rect(cx - bw / 2, top, bw, max(base - top, 0.002), tk.C["accent"] if on else tk.category(0), role="highlight" if on else "cat:0",
                tip=f"{q['label']}: {v}")
        labels.append(Label(v, size, (cx, top), [(cx, top - lab_h, "center"), (cx, top - 2 * lab_h, "center")], role="value",
                            group=f"{vid}:values"))
    draw_axis_labels(sc, ax, px0, slot, py1 + tk.S1, size, vid)
    sc.meta["axis"] = ax["mode"]
    sc.line(px0, Y(0), px1, Y(0), tk.C["ink2"], 0.75, role="zero")
    place_labels(sc, labels, area=box)


def seasonality(quarters: list[dict], *, w: float, h: float, unit: str = "cr", dp: int = 0, title: str = "",
                how: str = "Each column is a quarter's revenue, oldest first; the largest is in the accent colour.",
                short: dict[str, str] | None = None, vid: str = "seasonality") -> Scene:
    """quarters: [{"label", "value", "q", "display"}] oldest first (up to the 8 kept quarters); q 1-4 picks the colour. Columns start at
    zero. At a narrow width the quarter labels group by year ("Q1 Q2 Q3 Q4" over one "FY24") or stack, every label still whole."""
    sc, box = frame("seasonality", w, h, title, how, vid)
    qs = [q for q in quarters if q.get("value") is not None]
    for q in quarters:
        if q.get("value") is None:
            drop(sc, q["label"], "no figure for the quarter")
    box = note(sc, box, names_note("No figure", [q["label"] for q in quarters if q.get("value") is None]))
    if not qs:
        return sc
    # design round 1: one ink; the largest quarter in the accent (four quarter shares: the season's peak; eight quarters: the largest)
    busiest = max(qs, key=lambda q: q["value"]) if len(qs) > 1 else None
    _columns(sc, box, qs, unit, dp, vid, short, busiest)
    return sc
    ax = axis_labels([q["label"] for q in qs], slot, size, short)
    ax_h = ax["rows"] * lab_h + (0.04 if ax["groups"] else 0.0)
    py0, py1 = box.y + lab_h, box.bottom - ax_h - tk.S1
    Y = lambda v: py1 - (v - lo) / (hi - lo) * (py1 - py0)
    for t, tl in zip(ticks, tlabs):
        sc.line(px0, Y(t), px1, Y(t), tk.C["line"], 0.5, role="grid")
        sc.text(box.x, Y(t) - lab_h / 2, tw, tl, size, h=lab_h, align="right", color=tk.C["muted"], role="tick", group=f"{vid}:ticks")
    bw = slot * 0.62
    labels = []
    for i, q in enumerate(qs):
        cx = px0 + slot * (i + 0.5)
        top, base = Y(max(q["value"], 0)), Y(min(q["value"], 0))
        qi = int(q.get("q") or (i % 4) + 1) - 1
        v = show(q["value"], q.get("display"), "", dp)
        hl = q is busiest
        sc.rect(cx - bw / 2, top, bw, max(base - top, 0.002), tk.C["accent"] if hl else tk.category(0), role="highlight" if hl else "cat:0",
                tip=f"{q['label']}: {v}")
        labels.append(Label(v, size, (cx, top), [(cx, top - lab_h, "center"), (cx, top - 2 * lab_h, "center")], role="value",
                            group=f"{vid}:values"))
    draw_axis_labels(sc, ax, px0, slot, py1 + tk.S1, size, vid)
    sc.meta["axis"] = ax["mode"]
    sc.line(px0, Y(0), px1, Y(0), tk.C["ink2"], 0.75, role="zero")
    place_labels(sc, labels, area=box)
    return sc
