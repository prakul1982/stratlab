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


def margin_growth(points: list[dict], *, w: float, h: float, x_label: str = "Revenue growth, 3-year a year", y_label: str = "EBITDA margin",
                  unit: str = "%", label: list[str] | None = None, most: int = 10, medians: bool = True, title: str = "",
                  how: str = "A dot a company: further right grew faster, higher earns more on each rupee of sales; dashed lines are the medians.",
                  vid: str = "margin_growth") -> Scene:
    """points: [{"name", "x" (growth), "y" (margin), "group" (layer), "size" (revenue, for which to name), "display_x", "display_y"}].
    `label`: the names to print (default: the largest and the extremes, at most `most`)."""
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
    order, colors = _groups(shown)
    if len(order) > 1 or order[0]:
        entries = [(g or "Other", colors[g]) for g in order]
        lg = legend_height(entries, box.w)
        legend(sc, box, entries)
        box = box.below(lg, tk.S2)
    size = tk.SMALL
    lab_h = ms.lh(size)
    sc.text(box.x, box.y, box.w, f"{y_label} ({unit})" if unit else y_label, size, h=lab_h, max_lines=1, color=tk.C["muted"], role="axis")
    xt = f"{x_label} ({unit}) →" if unit else f"{x_label} →"
    sc.text(box.x, box.bottom - lab_h, box.w, xt, size, h=lab_h, max_lines=1, align="right", color=tk.C["muted"], role="axis")
    plot = Box(box.x, box.y + lab_h + tk.S1, box.w, box.h - 2 * lab_h - 2 * tk.S1)
    xs, ys = [p["x"] for p in shown], [p["y"] for p in shown]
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
    for p in shown:
        c = sc.circle(X(p["x"]), Y(p["y"]), DOT, colors[p.get("group") or ""], stroke=tk.C["card"],
                      role=f"cat:{order.index(p.get('group') or '')}" if colors[p.get("group") or ""] != tk.C["rest"] else "rest",
                      tip=f"{p['name']}: {show(p['x'], p.get('display_x'), unit)} growth, {show(p['y'], p.get('display_y'), unit)} margin")
        dots.append(c.box())
    named = [p for p in shown if p["name"] in label] if label is not None else _pick(shown, ("x", "y"), most)
    labels = [Label(p["name"], size, (X(p["x"]), Y(p["y"])), around(X(p["x"]), Y(p["y"]), DOT, ms.width(p["name"], size), lab_h),
                    role="label", optional=label is None) for p in named]
    off = place_labels(sc, labels, obstacles=dots, area=Box(px0, plot.y, plot.right - px0, py1 - plot.y))
    off_names = {lb.text for lb in off}
    sc.meta["named"] = [p["name"] for p in named if p["name"] not in off_names]
    return sc


def valuation_dots(rows: list[dict], *, w: float, h: float, unit: str = "x", metric: str = "P/E", dp: int = 1, title: str = "",
                   how: str = "", theme_median: float | None = None, theme_display: str | None = None, vid: str = "valuation") -> Scene:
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
    allv = [m["value"] for r in shown for m in r["members"]] + ([theme_median] if theme_median else [])
    lo, hi = span_domain(allv, zero=True)
    med_txt = [f"{show(r['median'], r.get('median_display'), unit, dp)} (n={len(r['members'])})" for r in shown]
    rw = max(ms.width(t, size, True) for t in med_txt) + tk.S2 + 0.01
    nar = narrow(w)
    nw = 0.0 if nar else min(max(ms.width(r["name"], size) for r in shown) + tk.S2, box.w * 0.3)
    plot = Box(box.x + nw, box.y, box.w - nw - rw, box.h)
    py1, X, _ = x_axis(sc, plot, lo, hi, unit, vid, n=5 if not nar else 3)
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
            sc.circle(X(m["value"]), cy, DOT, tk.category(0), stroke=tk.C["card"], role="cat:0",
                      tip=f"{m['name']}: {show(m['value'], m.get('display'), unit, dp)}")
        mx = X(r["median"])
        sc.line(mx, cy - 0.12, mx, cy + 0.12, tk.C["ink"], 2.0, role="median")
        sc.text(plot.right + tk.S2, cy - lab_h / 2, rw - tk.S2, med_txt[i], size, h=lab_h, max_lines=1, bold=True, color=tk.C["ink"],
                role="value", group=f"{vid}:medians")
    if theme_median:
        tx = X(theme_median)
        sc.line(tx, plot.y, tx, py1, tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        sc.meta["theme_median"] = show(theme_median, theme_display, unit, dp)
    return sc
