"""Dot visuals: the margin-vs-growth scatter (a company a dot, its layer its colour, the peer medians as dashed lines) and valuation dots
(a row a layer, a dot a company on one multiple's zero-based scale, the layer's median marked and printed).

Every dot is drawn and carries its name as hover text; the dots named on the picture are the ones asked for (`label`), else the
largest and the extremes, placed clear of the other labels and dots with leader lines, a collision reported when no place is free. A
member with no figure (or a multiple that is not meaningful) is dropped and named under the picture with the reason."""
from __future__ import annotations

import statistics

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import (
    Label,
    around,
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
    x_axis,
    y_axis,
)

DOT = 0.055


def _groups(items: list[dict]) -> tuple[list[str], dict[str, str]]:
    order: list[str] = []
    for it in items:
        g = it.get("group") or ""
        if g not in order:
            order.append(g)
    return order, {g: (tk.category(i) if i < len(tk.CATEGORICAL) - 1 or len(order) <= len(tk.CATEGORICAL) else tk.C["rest"])
                   for i, g in enumerate(order)}


def _pick(points: list[dict], keys: tuple[str, str], most: int) -> list[dict]:
    """The dots worth naming: the largest by size, then each axis's highest and lowest, at most `most`."""
    out: list[dict] = []

    def add(p):
        if p not in out and len(out) < most:
            out.append(p)
    for p in sorted(points, key=lambda p: -(p.get("size") or 0))[: max(1, most // 2)]:
        if p.get("size"):
            add(p)
    for k in keys:
        s = sorted(points, key=lambda p: p[k])
        if s:
            add(s[-1])
            add(s[0])
    for p in sorted(points, key=lambda p: -(p.get("size") or 0)):
        add(p)
    return out


LEFT_OFF = "Not named on the chart (no clear room): "
OFF_NOTE = "A hollow dot on the edge is off the scale; its own figure is printed with its name."


def _fence(vals: list[float]) -> tuple[float, float]:
    """The range a scatter's axis keeps: the values, but no further than three spreads of their middle half beyond it (from eight
    values; fewer are all kept)."""
    lo, hi = min(vals), max(vals)
    if len(vals) < 8:
        return lo, hi
    q = statistics.quantiles(vals, n=4)
    iqr = q[2] - q[0]
    if iqr <= 0:
        return lo, hi
    return max(lo, q[0] - 3 * iqr), min(hi, q[2] + 3 * iqr)


def margin_growth(points: list[dict], *, w: float, h: float, x_label: str = "Revenue growth, 3-year a year", y_label: str = "EBITDA margin",
                  unit: str = "%", label: list[str] | None = None, most: int = 8, medians: bool = True, title: str = "",
                  how: str = "A dot a company: further right grew faster, higher earns more on its sales; dashed lines are the medians.",
                  vid: str = "margin_growth", lead: str = "", _reserve: bool = False) -> Scene:
    """points: [{"name", "x" (growth), "y" (margin), "group" (layer), "size" (revenue, for which to name), "display_x", "display_y"}].
    `label`: the names to print (default: the largest and the extremes, at most `most`). `lead`: the one the page's title names, placed first."""
    sc, box = frame("margin_growth", w, h, title, how, vid)
    shown = []
    for p in points:
        if p.get("x") is None and p.get("y") is None:
            drop(sc, p["name"], "no growth or margin figure")
        elif p.get("x") is None:
            drop(sc, p["name"], "no growth figure")
        elif p.get("y") is None:
            drop(sc, p["name"], "no margin figure")
        else:
            shown.append(p)
    box = note(sc, box, names_note("Not shown (no figure)", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    # round 4: a name asked for that has no clear place is left off the chart and named under it, never drawn over a dot, a name or a
    # leader (the room for that line is kept now, the line written once the names are placed)
    asked = [p["name"] for p in shown if label is not None and p["name"] in label]
    left_room = None
    if asked and _reserve:
        lh_ = ms.lh(tk.SMALL)               # one line: the names left off, the rest counted ("and 2 more")
        left_room = Box(box.x, box.bottom - lh_, box.w, lh_)
        box = box.top(box.h - lh_ - tk.S2)
    xs, ys = [p["x"] for p in shown], [p["y"] for p in shown]
    # round 4 (hospitals: one company's +202% growth pressed the other 39 into a sixth of the width): a value far outside the rest
    # (beyond three spreads of the middle half) is drawn on the scale's edge as a hollow dot, named with its own figure
    fx, fy = _fence(xs), _fence(ys)
    off = {id(p) for p in shown if not (fx[0] <= p["x"] <= fx[1] and fy[0] <= p["y"] <= fy[1])}
    if off:
        xs = [min(max(v, fx[0]), fx[1]) for v in xs]
        ys = [min(max(v, fy[0]), fy[1]) for v in ys]
        box = note(sc, box, OFF_NOTE)
        off_note = sc.items[-1]
    order, colors = _groups(shown)
    if len(order) > 1 or order[0]:
        # ov r1 (Semiconductors: three parts, each beside the same grey swatch): the parts past the palette share one colour, so one entry
        past = [g for g in order if len(order) > len(tk.CATEGORICAL) and colors[g] == tk.C["rest"]]
        entries = [(g or "Other", colors[g]) for g in order if g not in past] + ([("The other parts" if len(past) > 1 else past[0] or "Other", tk.C["rest"])] if past else [])
        lg = legend_height(entries, box.w)
        legend(sc, box, entries)
        box = box.below(lg, tk.S2)
    size = tk.SMALL
    lab_h = ms.lh(size)
    sc.text(box.x, box.y, box.w, f"{y_label} ({unit})" if unit else y_label, size, h=lab_h, max_lines=1, color=tk.C["muted"], role="axis")
    xt = f"{x_label} ({unit}) →" if unit else f"{x_label} →"
    sc.text(box.x, box.bottom - lab_h, box.w, xt, size, h=lab_h, max_lines=1, align="right", color=tk.C["muted"], role="axis")
    plot = Box(box.x, box.y + lab_h + tk.S1, box.w, box.h - 2 * lab_h - 2 * tk.S1)
    ylo, yhi = span_domain(ys)
    # the y axis first (its tick width sets where x starts), then the x axis inside what is left
    px0, Y, (ylo, yhi) = y_axis(sc, Box(plot.x, plot.y, plot.w, plot.h - lab_h - tk.S1), ylo, yhi, "", vid, n=4 if not narrow(w) else 3)
    xlo, xhi = span_domain(xs)
    py1, X, (xlo, xhi) = x_axis(sc, Box(px0, plot.y, plot.right - px0, plot.h), xlo, xhi, "", vid, n=5 if not narrow(w) else 3)
    if medians and len(shown) >= 3:
        mx, my = statistics.median(xs), statistics.median(ys)
        sc.line(X(mx), plot.y, X(mx), py1, tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        sc.line(px0, Y(my), plot.right, Y(my), tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        sc.meta["medians"] = {"x": mx, "y": my}
    dots = []
    rules = []                                           # round 4: the medians and the zero lines, which no name is printed across
    if sc.meta.get("medians"):
        rules += [(X(sc.meta["medians"]["x"]), plot.y, X(sc.meta["medians"]["x"]), py1), (px0, Y(sc.meta["medians"]["y"]), plot.right,
                                                                                             Y(sc.meta["medians"]["y"]))]
    if xlo < 0 < xhi:
        rules.append((X(0), plot.y, X(0), py1))
    if ylo < 0 < yhi:
        rules.append((px0, Y(0), plot.right, Y(0)))
    if off:                         # the axes are rounded past the fence: only a value beyond the drawn scale is off it
        off = {id(p) for p in shown if not (xlo - 1e-9 <= p["x"] <= xhi + 1e-9 and ylo - 1e-9 <= p["y"] <= yhi + 1e-9)}
        if not off and off_note in sc.items:
            sc.items.remove(off_note)
        fx, fy = (min(fx[0], xlo), max(fx[1], xhi)), (min(fy[0], ylo), max(fy[1], yhi))
    ex = (xlo if fx[0] > min(p["x"] for p in shown) else fx[0], xhi if fx[1] < max(p["x"] for p in shown) else fx[1])
    ey = (ylo if fy[0] > min(p["y"] for p in shown) else fy[0], yhi if fy[1] < max(p["y"] for p in shown) else fy[1])
    cx = lambda p: X(min(max(p["x"], ex[0]), ex[1]) if not fx[0] <= p["x"] <= fx[1] else p["x"])    # noqa: E731  (off-scale: on the edge)
    cy = lambda p: Y(min(max(p["y"], ey[0]), ey[1]) if not fy[0] <= p["y"] <= fy[1] else p["y"])    # noqa: E731
    for p in shown:
        if id(p) in off:
            c = sc.circle(cx(p), cy(p), DOT, tk.C["card"], stroke=colors[p.get("group") or ""], role="offscale",
                          tip=f"{p['name']}: {show(p['x'], p.get('display_x'), unit)} growth, {show(p['y'], p.get('display_y'), unit)} margin")
            dots.append(c.box())
            continue
        c = sc.circle(X(p["x"]), Y(p["y"]), DOT, colors[p.get("group") or ""], stroke=tk.C["card"],
                      role=f"cat:{order.index(p.get('group') or '')}" if colors[p.get("group") or ""] != tk.C["rest"] else "rest",
                      tip=f"{p['name']}: {show(p['x'], p.get('display_x'), unit)} growth, {show(p['y'], p.get('display_y'), unit)} margin")
        dots.append(c.box())
    named = [p for p in shown if p["name"] in label] if label is not None else _pick(shown, ("x", "y"), most)
    # ov r1 (Steel: "Of the ten largest, Southern Copper grew fastest", its dot without a name): the title's company is named before any other
    first = [p for p in shown if lead and p["name"] == lead]
    named = [p for p in shown if id(p) in off] + [p for p in first + [q for q in named if q not in first] if id(p) not in off]

    def text(p):
        if id(p) not in off:
            return p["name"]
        far = "x" if not fx[0] <= p["x"] <= fx[1] else "y"
        return f"{p['name']}, {show(p[far], p.get('display_' + far), unit)}"
    labels = [Label(text(p), size, (cx(p), cy(p)), around(cx(p), cy(p), DOT, ms.width(text(p), size), lab_h),
                    role="label", optional=id(p) not in off) for p in named]
    # round 4 (the coordinator: names crowding the dense centre): a name only where it is free of every dot, name and rule, its leader short
    # and crossing nothing; the others keep their hover text
    left = place_labels(sc, labels, obstacles=dots, area=Box(px0, plot.y, plot.right - px0, py1 - plot.y), lines=rules, near=16)
    off_names = {lb.text for lb in left}
    gone = [n for n in asked if n in off_names]
    if gone and left_room is None:          # drawn again with a line kept for the names it leaves off (no blank line otherwise)
        return margin_growth(points, w=w, h=h, x_label=x_label, y_label=y_label, unit=unit, label=label, most=most, medians=medians,
                             title=title, how=how, vid=vid, lead=lead, _reserve=True)
    if gone and left_room is not None:
        for k in range(len(gone), -1, -1):
            line = (LEFT_OFF + ", ".join(gone[:k]) + (f" and {len(gone) - k} more" if k < len(gone) else "") + "." if k else
                    f"{len(gone)} {'dot' if len(gone) == 1 else 'dots'} not named (no clear room); see the table.")
            if ms.width(line, tk.SMALL) <= left_room.w:
                break
        sc.text(left_room.x, left_room.y, left_room.w, line, tk.SMALL, h=left_room.h, max_lines=1, color=tk.C["muted"],
                role="note")
    sc.meta["named"] = [p["name"] for p in named if p["name"] not in off_names]
    return sc


def valuation_dots(rows: list[dict], *, w: float, h: float, unit: str = "x", metric: str = "P/E", dp: int = 1, title: str = "",
                   how: str = "", theme_median: float | None = None, theme_display: str | None = None, vid: str = "valuation",
                   each: bool = False) -> Scene:
    """rows: [{"name" (layer), "members": [{"name", "value", "display"}], "median", "median_display"}] on one zero-based scale. A member
    whose multiple is missing or not meaningful (zero or negative: a loss) is dropped and named. The row's median is a bar mark with its
    value printed at the row's end, with n."""
    how = how or f"A dot a company's {metric}; the dark mark is the layer's median (printed on the right, with n); the scale starts at zero."
    sc, box = frame("valuation", w, h, title, how, vid)
    size = tk.SMALL
    lab_h = ms.lh(size)
    shown = []
    for r in rows:
        mem = []
        for m in r.get("members") or []:
            if m.get("value") is None:
                drop(sc, m["name"], f"no {metric}")
            elif m["value"] <= 0:
                drop(sc, m["name"], f"{metric} not meaningful (a loss or no earnings)")
            else:
                mem.append(m)
        if not mem:
            drop(sc, r["name"], f"no member with a meaningful {metric}")
            continue
        med = r.get("median")
        if med is None:
            med = statistics.median(m["value"] for m in mem)
        shown.append({**r, "members": mem, "median": med})
    box = note(sc, box, names_note(f"No meaningful {metric}", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    if each:
        shown.sort(key=lambda r: -r["members"][0]["value"])
    allv = [m["value"] for r in shown for m in r["members"]] + ([theme_median] if theme_median else [])
    # round 4 (FMCG: one part's 58.6x median beside a company at 700x pressed every other dot into a tenth of the scale): a value far
    # beyond the rest is a hollow dot on the scale's right edge
    top = _fence(allv)[1]
    far = max(allv) > top
    if far:
        box = note(sc, box, "A hollow dot on the right edge is off the scale (its figure is in the tables).")
        off_note = sc.items[-1]
        allv = [min(v, top) for v in allv]
    lo, hi = span_domain(allv, zero=True)
    # `each` (round 4): a row is one company, its own figure printed at the row's end, with no median mark
    med_txt = [show(r["members"][0]["value"], r["members"][0].get("display"), unit, dp) if each else
               f"{show(r['median'], r.get('median_display'), unit, dp)} (n={len(r['members'])})" for r in shown]
    rw = max(ms.width(t, size, True) for t in med_txt) + tk.S2 + 0.01
    nar = narrow(w)
    if each and nar:                                  # a company a row: its name beside its dot while the plot keeps room for its axis
        nw_each = min(max(ms.width(r["name"], size) for r in shown) + tk.S2, box.w * 0.45)
        nar = box.w - nw_each - rw < 2.6
    nw = 0.0 if nar else min(max(ms.width(r["name"], size) for r in shown) + tk.S2, box.w * (0.45 if each else 0.3))
    plot = Box(box.x + nw, box.y, box.w - nw - rw, box.h)
    # ov r1 (Biotech: a hollow dot at the 88x of an axis that runs to 100x read as 88x): the edge is the drawn scale's, and only a value past it is off it
    py1, X, (lo, hi) = x_axis(sc, plot, lo, hi, unit, vid, n=5 if not nar else 3)
    if far and max(m["value"] for r in shown for m in r["members"]) <= hi and off_note in sc.items:
        sc.items.remove(off_note)
    slot = (py1 - plot.y) / len(shown)
    for i, r in enumerate(shown):
        y0 = plot.y + i * slot
        name_h = len(ms.wrap(r["name"], size, box.w)) * lab_h if nar else 0.0
        cy = y0 + name_h + (slot - name_h) / 2
        if nar:
            sc.text(box.x, y0, box.w, r["name"], size, h=name_h, max_lines=2, color=tk.C["ink"], role="name")
        else:
            nh = len(ms.wrap(r["name"], size, nw - tk.S1)) * lab_h
            sc.text(box.x, cy - nh / 2, nw - tk.S1, r["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        sc.line(X(lo), cy, plot.right, cy, tk.C["line"], 0.5, role="row")
        for m in r["members"]:
            out_ = far and m["value"] > hi
            sc.circle(X(min(m["value"], hi)), cy, DOT, tk.C["card"] if out_ else tk.category(0),
                      stroke=tk.category(0) if out_ else tk.C["card"], role="offscale" if out_ else "cat:0",
                      tip=f"{m['name']}: {show(m['value'], m.get('display'), unit, dp)}")
        mx = X(min(r["median"], hi))
        if not each:
            sc.line(mx, cy - 0.12, mx, cy + 0.12, tk.C["ink"], 2.0, role="median")
        sc.text(plot.right + tk.S2, cy - lab_h / 2, rw - tk.S2, med_txt[i], size, h=lab_h, max_lines=1, bold=True, color=tk.C["ink"],
                role="value", group=f"{vid}:medians")
    if theme_median:
        tx = X(theme_median)
        sc.line(tx, plot.y, tx, py1, tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        sc.meta["theme_median"] = show(theme_median, theme_display, unit, dp)
    return sc
