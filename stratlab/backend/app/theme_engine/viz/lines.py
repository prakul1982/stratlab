"""Time lines: one or more series over the same periods (a P/E over five years, revenue and EBITDA over eight quarters).

The headline is the first series' last point, always (C3: a series headline equals the series' last point): the visual takes no
headline from outside, it reads it off the data and returns it in `meta["headline"]` for the section to print. Each line keeps a
minimum span (a flat series is not stretched into a slope); a period with no figure breaks the line there and is named; a series with
fewer than two points is dropped and named. Each line ends in its name and last value, placed clear of the others."""
from __future__ import annotations

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import (
    Label,
    money_unit,
    axis_labels,
    draw_axis_labels,
    drop,
    frame,
    legend,
    legend_height,
    names_note,
    narrow,
    note,
    place_labels,
    show,
    span_domain,
    y_axis,
)

MIN_SPAN = 0.1


def time_lines(series: list[dict], *, w: float, h: float, unit: str = "", dp: int = 1, title: str = "", zero: bool = False,
               short: dict[str, str] | None = None, order: list[str] | None = None,
               how: str = "Each line is one measure over time, oldest on the left; the bold dot and figure is the latest.",
               vid: str = "time_lines") -> Scene:
    """series: [{"name", "points": [{"label", "value", "display"}]}], every series over the same labels in time order; zero=True keeps
    zero on the scale (a level, not a ratio); `order` (feat207cmp, additive): the periods' order on the axis when the series do not each
    hold every period."""
    sc, box = frame("time_lines", w, h, title, how, vid)
    shown = []
    gaps = []
    for s in series:
        pts = s.get("points") or []
        if len(shown) >= len(tk.CATEGORICAL):
            drop(sc, s["name"], f"more than {len(tk.CATEGORICAL)} lines on one chart (each line needs its own colour)")
            continue
        have = [p for p in pts if p.get("value") is not None]
        if len(have) < 2:
            drop(sc, s["name"], "fewer than two periods with a figure")
            continue
        for p in pts:
            if p.get("value") is None:
                if len(series) == 1:          # round 4: one line's break is its own mark (the axis names the quarter; the caption says why)
                    continue
                drop(sc, f"{s['name']} {p['label']}", "no figure for the period")
                gaps.append(f"{s['name']} {p['label']}")
        shown.append(s)
    box = note(sc, box, names_note("Not drawn (no figure)", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    labels_x: list[str] = []
    for s in shown:
        for p in s["points"]:
            if p["label"] not in labels_x:
                labels_x.append(p["label"])
    if order:          # feat207cmp (additive): the periods in the order given, any others after them
        labels_x = [lb for lb in order if lb in labels_x] + [lb for lb in labels_x if lb not in order]
    first = shown[0]
    last = [p for p in first["points"] if p.get("value") is not None][-1]
    sc.meta["headline"] = {"series": first["name"], "label": last["label"], "value": last["value"],
                           "display": show(last["value"], last.get("display"), unit, dp)}
    size = tk.SMALL
    lab_h = ms.lh(size)
    axis_u = money_unit([p for s in shown for p in s["points"]]) or unit     # deep206deck: a money axis says its amounts in their words
    vals = [p["value"] for s in shown for p in s["points"] if p.get("value") is not None]
    lo, hi = span_domain(vals, MIN_SPAN, zero=zero)
    lasts = [[q for q in s["points"] if q.get("value") is not None][-1] for s in shown]
    ends_text = [f"{s['name']} {show(p['value'], p.get('display'), unit, dp)}" for s, p in zip(shown, lasts)]
    end_w = max(ms.width(t, size, k == 0) for k, t in enumerate(ends_text)) + tk.S2
    # names and last values at the lines' ends while they take at most a quarter of the width; else (the narrow class, long names)
    # in a legend over the chart, the headline's value still printed at its point
    keyed = narrow(w) or end_w > box.w * 0.25
    # feat207cmp (additive): series that carry their company's colour ("ci") keep it, all drawn alike (no first line set apart), and with
    # a legend no line's end is labelled (each line's latest figure is in the legend): every line or none
    # ov r1 (JSW Steel's line alone in Tata Steel's blue, under bars where it is green): one line drawn alone keeps its company's colour too
    theirs = all(isinstance(s.get("ci"), int) for s in shown)
    own = len(shown) > 1 and theirs
    cat = (lambda k: tk.category(shown[k]["ci"])) if theirs else tk.category
    if keyed and len(shown) > 1:          # round 4: one line needs no legend (the chart's title names it; its legend only repeated it)
        entries = [(t, cat(k)) for k, t in enumerate(ends_text)]
        lg = legend_height(entries, box.w)
        legend(sc, box, entries)
        box = box.below(lg, tk.S2)
    if keyed:
        end_w = 0.1 if own else ms.width(sc.meta["headline"]["display"], size, True) + tk.S2 + 0.1
    sc.meta["ends"] = "legend" if keyed else "lines"
    # the category axis decides its rows first (they set the plot's height)
    guess_slot = (box.w - end_w - 0.5) / max(1, len(labels_x))
    ax = axis_labels(labels_x, guess_slot, size, short)
    ax_h = ax["rows"] * lab_h + (0.04 if ax["groups"] else 0.0) + tk.S1
    # round 4: the y axis's tick width sets the slot, and the slot may want more label rows than were kept (a narrow page's year rows ran
    # into the caption): the rows are worked out on a scratch scene until they agree, then drawn once
    for _ in range(3):
        px0, _Y, _d = y_axis(Scene(sc.w, sc.h), Box(box.x, box.y, box.w - end_w, box.h - ax_h), lo, hi, axis_u, vid)
        slot = (box.right - end_w - px0) / max(1, len(labels_x))
        ax2 = axis_labels(labels_x, slot, size, short)
        h2 = ax2["rows"] * lab_h + (0.04 if ax2["groups"] else 0.0) + tk.S1
        ax = ax2
        if h2 <= ax_h + 1e-9:
            break
        ax_h = h2
    px0, Y, (lo, hi) = y_axis(sc, Box(box.x, box.y, box.w - end_w, box.h - ax_h), lo, hi, axis_u, vid)
    slot = (box.right - end_w - px0) / max(1, len(labels_x))
    if abs(slot - guess_slot) > 1e-6:
        ax = axis_labels(labels_x, slot, size, short)
    X = lambda i: px0 + slot * (i + 0.5)
    draw_axis_labels(sc, ax, px0, slot, box.bottom - ax_h + tk.S1, size, vid)
    sc.meta["axis"] = ax["mode"]
    ends = []
    obstacles = []
    for si, s in enumerate(shown):
        col = cat(si)
        lead = si == 0 and not own
        pos = {p["label"]: p for p in s["points"]}
        prev = None
        for i, lb in enumerate(labels_x):
            p = pos.get(lb)
            if p is None or p.get("value") is None:
                prev = None
                continue
            x, y = X(i), Y(p["value"])
            if prev:
                sc.line(prev[0], prev[1], x, y, col, 2.0 if si == 0 or own else 1.5, role="series")
            prev = (x, y)
            sc.circle(x, y, 0.035, col, role=tk.role(s["ci"]) if theirs else f"cat:{si}", tip=f"{s['name']}, {lb}: {show(p['value'], p.get('display'), unit, dp)}")
            obstacles.append(Box(x - 0.035, y - 0.035, 0.07, 0.07))
        lp = [p for p in s["points"] if p.get("value") is not None][-1]
        li = labels_x.index(lp["label"])
        x, y = X(li), Y(lp["value"])
        if lead:
            sc.circle(x, y, 0.07, col, stroke=tk.C["card"], role=tk.role(s["ci"]) if theirs else f"cat:{si}")
        text = f"{s['name']} {show(lp['value'], lp.get('display'), unit, dp)}"
        if keyed:
            if si or own:
                continue
            text = sc.meta["headline"]["display"]
        ends.append(Label(text, size, (x, y), [(x + 0.1, y - lab_h / 2, "left"), (x + 0.1, y - lab_h * 1.4, "left"),
                                               (x + 0.1, y + lab_h * 0.4, "left"), (x + 0.1, y - lab_h * 2.4, "left"),
                                               (x + 0.1, y + lab_h * 1.4, "left"), (x, y - 0.1 - lab_h, "center")],
                          color=col if si or own else tk.C["ink"], bold=lead, role="value", group=f"{vid}:ends"))
    place_labels(sc, ends, obstacles=obstacles, area=Box(px0, box.y, box.right - px0, box.h - ax_h))
    return sc
