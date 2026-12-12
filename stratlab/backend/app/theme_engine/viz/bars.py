"""Bar visuals: share bars (top-N plus the rest, missing values called out), layer comparison bars (median with the range and n), and
the seasonality strip (the 8 kept quarters). Every bar starts at zero."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.scene import Scene
from .base import Label, axis_labels, draw_axis_labels, drop, fmt, frame, names_note, nice_ticks, note, place_labels, show, zero_domain

NAME_MAX = 0.36           # a bar chart's name column: at most this share of the width


def _name_col(names: list[str], w: float, size: float) -> float:
    widest = max((ms.width(n, size) for n in names), default=0.5)
    return min(widest + tk.S2, w * NAME_MAX)


def _hbars(sc: Scene, box, rows: list[dict], unit: str, dp: int, size: float = tk.SMALL, vid: str = "") -> None:
    """Horizontal bars, one per row {"name", "value", "color", "lo", "hi", "note"}: names on the left (at most 2 lines), the value after
    each bar's end (inside the plot, never over another label), a zero line, optional range whiskers."""
    if not rows:
        return
    names = [r["name"] for r in rows]
    nw = _name_col(names, box.w, size)
    vals = [r["value"] for r in rows] + [r.get("lo") for r in rows if r.get("lo") is not None] + [r.get("hi") for r in rows if r.get("hi") is not None]
    lo, hi = zero_domain(vals)
    texts = [show(r["value"], r.get("display"), unit, dp) + (f"  {r['note']}" if r.get("note") else "") for r in rows]
    label_room = max(ms.width(t, size) for t in texts) + tk.S2
    px0, px1 = box.x + nw + tk.S2, box.right - label_room
    span = max(px1 - px0, 0.5)
    X = lambda v: px0 + (v - lo) / (hi - lo) * span          # noqa: E731
    slot = box.h / len(rows)
    bar_h = max(0.08, min(0.32, slot * 0.6))
    labels = []
    for i, r in enumerate(rows):
        cy = box.y + i * slot + slot / 2
        nl = ms.wrap(r["name"], size, nw - tk.S1)
        nh = len(nl) * ms.lh(size)
        sc.text(box.x, cy - nh / 2, nw - tk.S1, r["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        x0, x1 = sorted((X(0), X(r["value"])))
        sc.rect(x0, cy - bar_h / 2, max(x1 - x0, 0.002), bar_h, r.get("color") or tk.category(0), role=r.get("role", "cat:0"),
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
    place_labels(sc, labels, area=box)


def share_bars(items: list[dict], *, w: float, h: float, top_n: int = 8, unit: str = "%", dp: int = 1, title: str = "",
               how: str = "Each bar is a company's share; the rest are summed in the last bar. Bars start at zero.",
               rest_label: str = "Rest", vid: str = "share_bars") -> Scene:
    """items: [{"name", "value"}] (value None when not disclosed). The top `top_n` by value, then one bar for the rest; members with no
    value are dropped from the bars and named under them."""
    sc, box = frame("share_bars", w, h, title, how, vid)
    have = [i for i in items if i.get("value") is not None]
    missing = [i for i in items if i.get("value") is None]
    for m in missing:
        drop(sc, m["name"], "no figure disclosed")
    have.sort(key=lambda i: -i["value"])
    top, rest = have[:top_n], have[top_n:]
    rows = [{"name": i["name"], "value": i["value"], "display": i.get("display"), "color": tk.category(0), "role": "cat:0"} for i in top]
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
                     "color": tk.category(i), "role": f"cat:{i}"})
    box = note(sc, box, names_note("No member with a figure", [d.member for d in sc.dropped]))
    _hbars(sc, box, rows, unit, dp, vid=vid)
    return sc


def seasonality(quarters: list[dict], *, w: float, h: float, unit: str = "cr", dp: int = 0, title: str = "",
                how: str = "Each column is a quarter's revenue, oldest first; the same quarter a year apart shares a colour.",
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
    lo, hi = zero_domain([q["value"] for q in qs])
    ticks = nice_ticks(lo, hi, 4)
    lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
    size = tk.SMALL
    tw = max(ms.width(fmt(t, "", 0), size) for t in ticks) + tk.S1
    lab_h = ms.lh(size)
    px0, px1 = box.x + tw + tk.S1, box.right
    slot = (px1 - px0) / len(qs)
    ax = axis_labels([q["label"] for q in qs], slot, size, short)
    ax_h = ax["rows"] * lab_h + (0.04 if ax["groups"] else 0.0)
    py0, py1 = box.y + lab_h, box.bottom - ax_h - tk.S1
    Y = lambda v: py1 - (v - lo) / (hi - lo) * (py1 - py0)        # noqa: E731
    for t in ticks:
        sc.line(px0, Y(t), px1, Y(t), tk.C["line"], 0.5, role="grid")
        sc.text(box.x, Y(t) - lab_h / 2, tw, fmt(t, "", 0), size, h=lab_h, align="right", color=tk.C["muted"], role="tick", group=f"{vid}:ticks")
    bw = slot * 0.62
    labels = []
    for i, q in enumerate(qs):
        cx = px0 + slot * (i + 0.5)
        top, base = Y(max(q["value"], 0)), Y(min(q["value"], 0))
        qi = int(q.get("q") or (i % 4) + 1) - 1
        v = show(q["value"], q.get("display"), "", dp)
        sc.rect(cx - bw / 2, top, bw, max(base - top, 0.002), tk.category(qi), role=f"cat:{qi}", tip=f"{q['label']}: {v}")
        labels.append(Label(v, size, (cx, top), [(cx, top - lab_h, "center"), (cx, top - 2 * lab_h, "center")], role="value",
                            group=f"{vid}:values"))
    draw_axis_labels(sc, ax, px0, slot, py1 + tk.S1, size, vid)
    sc.meta["axis"] = ax["mode"]
    sc.line(px0, Y(0), px1, Y(0), tk.C["ink2"], 0.75, role="zero")
    place_labels(sc, labels, area=box)
    return sc
