"""Design round 2 visuals:
- small multiples: one small line chart a group (a part of the theme) over the same years, on its value axis (ui197: labelled ticks and
  grid lines), its latest figure printed, on a shared scale (ratios, comparable across panels) or each on its own (amounts of very different sizes, said in the how-to-read);
- scorecard: a heat table, a row a part and a column a measure, each cell shaded from light to the ink by where it stands among the
  rows (the measure's direction says which end is better), its figure printed in it;
- treemap: a segment mix as rectangles whose areas are the shares (squarified), each named with its share; round 4: the smallest folded into
  one "Other (n)" tile, each of them named with its share in a line under the map (never a numbered tile with a key).

Every figure printed is the display string it came with (the model's, C1/C2); nothing is cut: what does not fit is reported (L1)."""
from __future__ import annotations

import math

import re

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from ..figures.rows import period_end
from .base import axis_text, drop, frame, is_money, money_unit, names_note, narrow, nice_ticks, note, show, span_domain, tick_text
from .mix import text_on

PANEL_GAP = 0.22
PANEL_MIN_W = 2.6           # ui197: the narrowest a panel is laid out (its value axis takes about 0.5 in of it)


def _mix(a: str, b: str, t: float) -> str:
    """The colour t of the way from a to b (hex)."""
    ca, cb = [int(a[i:i + 2], 16) for i in (0, 2, 4)], [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(ca, cb))


def small_multiples(groups: list[dict], *, w: float, h: float, shared: bool = True, unit: str = "", title: str = "", cols: int | None = None,
                    how: str = "One small chart a part, oldest year on the left; the first and latest figures are printed.",
                    vid: str = "small_multiples", scale: str = "") -> Scene:
    """groups: [{"name", "points": [{"label", "value", "display"}]}] in the order to draw; a group with under two points is dropped and
    named. `shared`: one value scale for every panel. `scale`: the words that say the unit, where the panels' ticks have no room for it."""
    sc, box = frame("small_multiples", w, h, title, how, vid)
    shown = []
    for g in groups:
        keep = [i for i, p in enumerate(g.get("points") or []) if p.get("value") is not None]
        pts = [g["points"][i] for i in keep]
        if len(pts) < 2:
            drop(sc, g.get("name", "?"), "fewer than two years")
        else:
            ml = g.get("median_line")
            ml = [ml[i] if i < len(ml) else None for i in keep] if isinstance(ml, list) and len(ml) == len(g.get("points") or []) else None
            shown.append({**g, "points": pts, "median_line": ml})
    box = note(sc, box, ". ".join(x for x in (scale, names_note("Fewer than two years", [d.member for d in sc.dropped])) if x))
    if not shown:
        return sc
    n = len(shown)
    cols = cols or (1 if narrow(w) else min(n, 4 if n > 6 else 3 if n > 2 else n))
    # ui197: a panel keeps room for its value axis, its name on two lines and its latest figure: never narrower than PANEL_MIN_W
    cols = max(1, min(cols, int((box.w + PANEL_GAP) // (PANEL_MIN_W + PANEL_GAP)) or 1))
    rows = -(-n // cols)
    pw = (box.w - PANEL_GAP * (cols - 1)) / cols
    ph = (box.h - PANEL_GAP * (rows - 1)) / rows
    size = tk.SMALL
    lab_h = ms.lh(size)
    allv = [p["value"] for g in shown for p in g["points"]] + [_median(g) for g in shown if _median(g) is not None] + \
        [v for g in shown for v in _median_line(g) if v is not None]
    glo, ghi = span_domain(allv, 0.15)
    sc.meta.update({"panels": n, "cols": cols, "shared": shared})
    for i, g in enumerate(shown):
        r, c = divmod(i, cols)
        x0, y0 = box.x + c * (pw + PANEL_GAP), box.y + r * (ph + PANEL_GAP)
        med = _median(g)
        med_txt = ("median " + show(med, g["median"].get("display"))) if med is not None else ""
        med_w = ms.width(med_txt, size) + tk.S1 if med_txt else 0.0
        beside = med_txt and ms.width(g["name"], size, True) + med_w <= pw
        t = sc.text(x0, y0, pw - (med_w if beside else 0.0), g["name"], size, bold=True, max_lines=2, color=tk.C["ink"], role="name")
        # ov r1 (Steel: one panel's axis lower than its neighbours'): the panels of a row start at one height, that of its longest name
        head = max(min(2, len(ms.wrap(q["name"], size, pw, True))) for q in shown[r * cols:(r + 1) * cols]) * lab_h if not any(_median(q) is not None for q in shown) else 0.0
        top = y0 + max(t.need_h(), head) + tk.S1
        if med_txt:          # cdeck2b (additive): the family median, beside the panel's name (else under it) and as a dashed line
            my = y0 if beside else top - tk.S1
            sc.text(x0 + pw - med_w + tk.S1, my, med_w - tk.S1, med_txt, size, h=lab_h, max_lines=1, align="right", color=tk.C["muted"],
                    role="note", group=f"{vid}:{g['name']}:median")
            if not beside:
                top = my + lab_h + tk.S1
        pts = g["points"]
        mline = _median_line(g)
        # rel247 (IndiGo's working-capital days, 3 and 5, on an axis of 3.0 to 5.0): a measure in whole numbers stands on nil, its ticks whole
        whole = not shared and _whole(pts)
        lo, hi = (glo, ghi) if shared else (min(0.0, min(p["value"] for p in pts)), max(1.0, max(p["value"] for p in pts))) if whole else span_domain([p["value"] for p in pts] + ([med] if med is not None else []) +
                                                       [v for v in mline if v is not None], 0.15)
        last = show(pts[-1]["value"], pts[-1].get("display"))
        lw = ms.width(last, size, True) + tk.S1
        py0, py1 = top + lab_h / 2 + 0.02, y0 + ph - lab_h - tk.S1
        # ui197 (the owner: "the previous ones had good design"; v1's charts had a value axis, the round-1 panels floated with no scale):
        # each panel has its value axis, labelled ticks on the left and grid lines behind the line, as few ticks as read apart
        unit_ = _unit(pts, unit)
        ticks: list[float] = []
        for k_ in (4, 3, 2):
            tt = nice_ticks(lo, hi, k_)
            if whole and any(not float(x).is_integer() for x in tt):
                tt = [float(x) for x in range(math.floor(lo), math.ceil(hi) + 1)]
            tlo, thi = min(lo, tt[0]), max(hi, tt[-1])
            if len(tt) < 2 or (py1 - py0) / (len(tt) - 1) >= lab_h + 0.02:
                ticks, lo, hi = tt, tlo, thi
                break
        # (ov r1, Automotive: "600,000" on one panel, "₹5 lakh cr" on the next): once one panel has no room for its unit, no panel's ticks carry it
        labels = [] if not ticks else tick_text(ticks, "") if scale and is_money(unit_) else axis_text(ticks, unit_, pw, size)
        if not scale and labels and is_money(unit_) and labels == tick_text(ticks, ""):
            # ov r1 (Telecom: "450,000" beside "₹4.14 lakh cr"): ticks with no room for their unit say it once under the panels
            return small_multiples(groups, w=w, h=h, shared=shared, unit=unit, title=title, cols=cols, how=how, vid=vid, scale=f"Amounts in {unit_}")
        tw = (max(ms.width(t_, size) for t_ in labels) + tk.S1) if labels else 0.0
        px0, px1 = x0 + tw + tk.S1, x0 + pw - lw - tk.S1
        if py1 - py0 < 0.25 or px1 - px0 < 0.4:
            sc.overflow.append(f"{vid}: the panel of '{g['name']}' is too small ({pw:.2f} x {ph:.2f} in)")
            continue
        X = lambda k, px0=px0, px1=px1, at=places([str(p.get("label", "")) for p in pts]): px0 + at[k] * (px1 - px0)
        Y = lambda v, lo=lo, hi=hi, py0=py0, py1=py1: py1 - (v - lo) / (hi - lo) * (py1 - py0)
        grp = f"{vid}:yticks" if shared else f"{vid}:{g['name']}:yticks"
        for t_, s_ in zip(ticks, labels):
            sc.line(px0, Y(t_), px1, Y(t_), tk.C["line"], 0.5, role="grid")
            sc.text(x0, Y(t_) - lab_h / 2, tw, s_, size, h=lab_h, align="right", color=tk.C["muted"], role="tick", group=grp)
        sc.line(px0, py1, px1, py1, tk.C["line2"], 0.75, role="axis")
        if lo < 0 < hi:
            sc.line(px0, Y(0), px1, Y(0), tk.C["ink2"], 0.75, role="zero")
        if sum(1 for v in mline if v is not None) >= 2:
            # hist201: the family's median in each period, a dashed line through the periods three or more companies hold (a gap where
            # fewer do), never a value filled in between
            for k in range(len(mline) - 1):
                if mline[k] is not None and mline[k + 1] is not None:
                    sc.line(X(k), Y(mline[k]), X(k + 1), Y(mline[k + 1]), tk.C["muted"], 0.9, dash=[0.05, 0.04], role="median")
        elif med is not None:
            sc.line(px0, Y(med), px1, Y(med), tk.C["muted"], 0.75, dash=[0.05, 0.04], role="median")
        for k in range(len(pts) - 1):
            sc.line(X(k), Y(pts[k]["value"]), X(k + 1), Y(pts[k + 1]["value"]), tk.category(0), 1.6, role="series")
        if len(pts) <= 16:
            for k in range(len(pts) - 1):
                sc.circle(X(k), Y(pts[k]["value"]), 0.025, tk.category(0), role="mark")
        sc.circle(X(len(pts) - 1), Y(pts[-1]["value"]), 0.045, tk.C["accent"], role="highlight",
                  tip=f"{g['name']}: {last} in {pts[-1].get('label', '')}")
        yl = min(max(Y(pts[-1]["value"]) - lab_h / 2, top), py1 - lab_h - 0.02)
        sc.text(px1 + tk.S1, yl, lw - tk.S1 / 2, last, size, h=lab_h, max_lines=1, bold=True, color=tk.C["ink"], role="number",
                group=f"{vid}:{g['name']}:last" if not shared else f"{vid}:last")
        a, b = str(pts[0].get("label", "")), str(pts[-1].get("label", ""))
        wa, wb = ms.width(a, size) + 0.02, ms.width(b, size) + 0.02
        if px0 + wa + tk.S2 >= px1 - wb and re.fullmatch(r"[A-Z][a-z]{2} \d{4}", a):          # ov r1 (US Telecom: Qualcomm's panel with "Sep 2026" alone): its year where the month has no room
            a = a[-4:]
            wa = ms.width(a, size) + 0.02
        if px0 + wa + tk.S2 < px1 - wb:      # the first period under the line's start when there is room beside the latest
            sc.text(px0, py1 + tk.S1 / 2, wa, a, size, h=lab_h, max_lines=1, color=tk.C["muted"], role="tick")
            mid = len(pts) // 2
            c_ = str(pts[mid].get("label", "")) if 0 < mid < len(pts) - 1 else ""
            wc = ms.width(c_, size) + 0.02
            if c_ and px0 + wa + tk.S3 < X(mid) - wc / 2 and X(mid) + wc / 2 + tk.S3 < px1 - wb:
                sc.text(X(mid) - wc / 2, py1 + tk.S1 / 2, wc, c_, size, h=lab_h, max_lines=1, align="center", color=tk.C["muted"],
                        role="tick")
        sc.text(px1 - wb, py1 + tk.S1 / 2, wb, b, size, h=lab_h, max_lines=1, align="right", color=tk.C["muted"], role="tick")
    return sc


def places(labels: list[str]) -> list[float]:
    """ov r1 (a panel of Mar 2023, Mar 2025 and Mar 2026, its three points evenly spaced, the year between the first two not stored): where each point
    stands from 0 to 1: by its date where every label is a month and its year, in order, and a period between two is missing; evenly else."""
    n = len(labels)
    even = [k / max(1, n - 1) for k in range(n)]
    ends = [period_end(x) for x in labels]
    if n < 3 or not all(ends):
        return even
    at = [int(e[:4]) * 12 + int(e[5:7]) for e in ends]
    steps = [b - a for a, b in zip(at, at[1:])]
    return [(x - at[0]) / (at[-1] - at[0]) for x in at] if min(steps) > 0 and max(steps) >= 2 * min(steps) else even


def _unit(pts: list[dict], unit: str) -> str:
    """The unit a panel's own display strings print with ("%" for 14.3%, "x" for 2.4x), else the chart's."""
    ends = {str(p.get("display") or "").strip()[-1:] for p in pts if p.get("display")}
    return "%" if ends == {"%"} else "x" if ends == {"x"} else unit if unit in ("%", "x") else money_unit(pts)


def _whole(pts: list[dict]) -> bool:
    """Whether a measure prints as small whole numbers (days, counts under a hundred), read from its own displays."""
    ds = [str(p.get("display") or "").lstrip("−-") for p in pts]
    return all(d.isdigit() and abs(p["value"]) < 100 for d, p in zip(ds, pts))


def _median_line(g: dict) -> list:
    """hist201 (additive): a panel's family median in each of its periods ({"median_line": [{"value", "display"} | None, ...]}, one a
    point), [] when the group carries none."""
    ml = g.get("median_line")
    if not isinstance(ml, list):
        return []
    return [float(x["value"]) if isinstance(x, dict) and isinstance(x.get("value"), (int, float)) and not isinstance(x.get("value"), bool)
            else None for x in ml]


def _median(g: dict) -> float | None:
    """cdeck2b (additive): a panel's family median, when the group carries one ({"median": {"value", "display"}})."""
    m = g.get("median")
    v = m.get("value") if isinstance(m, dict) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def scorecard(rows: list[dict], cols: list[dict], *, w: float, h: float, title: str = "",
              how: str = "A row a part, a column a measure: the darker the cell, the better the part stands on it among the parts shown.",
              vid: str = "scorecard") -> Scene:
    """rows: [{"name", "cells": {col id: {"value", "display"}}}]; cols: [{"id", "label", "better": "higher" | "lower"}]. A cell with no
    value prints "–" on paper."""
    sc, box = frame("scorecard", w, h, title, how, vid)
    if not rows or not cols:
        return sc
    size = tk.SMALL
    lab_h = ms.lh(size)
    over = narrow(w) or (box.w * 0.66 / len(cols) < max([ms.width(show(c2.get("value"), c2.get("display")), size)
                                                          for r in rows for c2 in r["cells"].values()] + [0.3]) + 0.1)
    if over:                             # the names over their rows, the measures across the full width
        return _scorecard_over(sc, box, rows, cols, size, lab_h, vid)
    name_w = min(max(ms.width(r["name"], size, True) for r in rows) + tk.S2, box.w * (0.34 if not narrow(w) else 0.4))
    cw = (box.w - name_w) / len(cols)
    head_h = max(len(ms.wrap(c["label"], size, cw - tk.S1, True)) for c in cols) * lab_h + tk.S1
    rh = (box.h - head_h) / len(rows)
    name_lines = max(len(ms.wrap(r["name"], size, name_w - tk.S1, True)) for r in rows)
    lines = max([min(name_lines, 2), 1, *(_cell_lines(r, cols, size, cw) for r in rows)])
    if rh < lab_h * lines + 0.08:
        sc.overflow.append(f"{vid}: rows {rh:.2f} in high, the names need {lab_h * lines + 0.08:.2f}")
        rh = max(rh, lab_h * max(2, lines) + 0.08)
    for j, c in enumerate(cols):
        sc.text(box.x + name_w + j * cw, box.y, cw - tk.S1, c["label"], size, bold=True, color=tk.C["muted"], align="center", role="head")
    y = box.y + head_h
    sc.line(box.x, y, box.right, y, tk.C["ink"], 1.0, role="rule")
    for r in rows:
        nh = min(len(ms.wrap(r["name"], size, name_w - tk.S1, True)), 2) * lab_h
        sc.text(box.x, y + (rh - nh) / 2, name_w - tk.S1, r["name"], size, h=nh, max_lines=2, bold=True, color=tk.C["ink"], role="name")
        for j, c in enumerate(cols):
            cell = r["cells"].get(c["id"]) or {}
            v = cell.get("value")
            x = box.x + name_w + j * cw
            fill = _shade(rows, c, v)
            sc.rect(x + 0.02, y + 0.02, cw - 0.04, rh - 0.04, fill, role="cell")
            _cell_text(sc, x, y, cw, rh, cell, size, fill, f"{vid}:{c['id']}")
        y += rh
    return sc


def _cell_words(cell: dict) -> str:
    return show(cell["value"], cell.get("display")) if cell.get("value") is not None else (cell.get("display") or "–")


def _cell_lines(r: dict, cols: list[dict], size: float, cw: float) -> int:
    """The lines a row's cells need: a figure stands on one; words in a figure's place take what they need (ov r32: "Not filed for Jan 2026 / Jul 2026",
    a comparison's cell, was held to one line and the whole deck was refused for running over its cell)."""
    return max([1, *(len(ms.wrap(_cell_words(c2), size, cw - tk.S1)) for c in cols if (c2 := r["cells"].get(c["id"]) or {}).get("value") is None)])


def _cell_text(sc, x: float, y: float, cw: float, ch: float, cell: dict, size: float, fill: str, group: str) -> None:
    txt, words = _cell_words(cell), cell.get("value") is None
    n = len(ms.wrap(txt, size, cw - tk.S1)) if words else 1
    pad, lab_h = (tk.S1 / 2 if n > 1 else 0.0), ms.lh(size)
    sc.text(x + pad, y + (ch - n * lab_h) / 2, cw - 2 * pad, txt, size, h=n * lab_h, max_lines=n, align="center", color=text_on(fill), role="note" if n > 1 else "number", group=group)


def _shade(rows, c, v):
    """The colour of a cell: where its figure stands among the column's. Two figures printed alike are one step (ov252: a bank's and a lender's gross
    NPA, both printed 1.1%, were the darkest and the lightest cell under the headline "the same")."""
    num = lambda x: isinstance(x, (int, float))      # noqa: E731
    seen: dict[str, float] = {}
    for r in rows:
        cell = r["cells"].get(c["id"]) or {}
        if num(cell.get("value")):
            k = str(show(cell["value"], cell.get("display")))
            seen[k] = max(cell["value"], seen.get(k, cell["value"]))
    vals = sorted(set(seen.values()))
    if not num(v) or len(vals) < 2:
        return tk.C["chip"] if num(v) else tk.C["paper"]
    t = next(i for i, x in enumerate(vals) if v <= x) / (len(vals) - 1)
    return _mix(tk.C["chip"], tk.C["bar"], 0.12 + 0.88 * (t if c.get("better", "higher") == "higher" else 1 - t))


CELL_MORE = 0.6         # the most a row of cells under its name grows past one line, in inches


def _scorecard_over(sc, box, rows, cols, size, lab_h, vid):
    cw = box.w / len(cols)
    head_h = max(len(ms.wrap(c["label"], size, cw - tk.S1, True)) for c in cols) * lab_h + tk.S1
    for j, c in enumerate(cols):
        sc.text(box.x + j * cw, box.y, cw - tk.S1, c["label"], size, bold=True, color=tk.C["muted"], align="center", role="head")
    y = box.y + head_h
    sc.line(box.x, y, box.right, y, tk.C["ink"], 1.0, role="rule")
    nh = [len(ms.wrap(r["name"], size, box.w, True)) * lab_h for r in rows]
    lines = max(_cell_lines(r, cols, size, cw) for r in rows)
    need = head_h + sum(n_ + lines * lab_h + 0.14 for n_ in nh)
    if need > box.h + 0.01:
        sc.overflow.append(f"{vid}: needs {need:.2f} in, has {box.h:.2f}")
    # gap211 (a three-bank comparison: ten measures as thin strips over an empty half page): the cells take the height the page leaves
    ch = lines * lab_h + 0.06 + min(max(box.h - need, 0.0) / len(rows), CELL_MORE)
    for r, n_ in zip(rows, nh):
        sc.text(box.x, y + 0.03, box.w, r["name"], size, h=n_, max_lines=2, bold=True, color=tk.C["ink"], role="name")
        y += n_ + 0.04
        for j, c in enumerate(cols):
            cell = r["cells"].get(c["id"]) or {}
            v = cell.get("value")
            fill = _shade(rows, c, v)
            sc.rect(box.x + j * cw + 0.02, y, cw - 0.04, ch, fill, role="cell")
            _cell_text(sc, box.x + j * cw, y, cw, ch, cell, size, fill, f"{vid}:{c['id']}")
        y += ch + 0.04
    sc.meta["layout"] = "over"
    return sc


def _squarify(values: list[float], x: float, y: float, w: float, h: float) -> list[tuple[float, float, float, float]]:
    """Rectangles with areas proportional to `values` (sorted large first), squarified (Bruls, Huizing and van Wijk)."""
    out: list[tuple[float, float, float, float]] = []
    vals = list(values)
    tot = sum(vals) or 1.0
    scale = w * h / tot
    areas = [v * scale for v in vals]

    def worst(row, side):
        s = sum(row)
        return max(max(side * side * a / (s * s), (s * s) / (side * side * a)) for a in row) if s and side else float("inf")
    while areas:
        side = min(w, h)
        row = [areas.pop(0)]
        while areas and worst(row + [areas[0]], side) <= worst(row, side):
            row.append(areas.pop(0))
        s = sum(row)
        if w >= h:                       # a column on the left
            cw = s / h if h else 0
            yy = y
            for a in row:
                rh = a / cw if cw else 0
                out.append((x, yy, cw, rh))
                yy += rh
            x, w = x + cw, w - cw
        else:                            # a row on top
            rh = s / w if w else 0
            xx = x
            for a in row:
                rw = a / rh if rh else 0
                out.append((xx, y, rw, rh))
                xx += rw
            y, h = y + rh, h - rh
    return out


def _ranked(sc: Scene, box: Box, shown: list[dict], size: float) -> Scene:
    """A segment mix as ranked bars (round 4: three segments in a third of the page left two tiles too narrow to name): a row a segment,
    largest first, its name over a bar as long as its share, the share at the bar's end; the largest in the accent colour."""
    lab_h = ms.lh(size)
    top = max(i["value"] for i in shown) or 1.0
    row = min((box.h) / max(len(shown), 1), 2 * lab_h + 0.9)
    bh = max(0.2, min(0.55, row - lab_h - 0.35))            # ov r1 (Real estate: three thin bars in the top third of a page): they take the room there is
    vw = max(ms.width(show(i["value"], i.get("display")), size, True) for i in shown) + tk.S2
    for k, it in enumerate(shown):
        y = box.y + k * row
        sc.text(box.x, y, box.w, it["name"], size, h=lab_h, max_lines=1, color=tk.C["ink"], role="name")
        bw = max(0.02, (box.w - vw) * it["value"] / top)
        sc.rect(box.x, y + lab_h + 0.03, bw, bh, tk.C["accent"] if k == 0 else tk.C["bar"], role="bar",
                tip=f"{it['name']}: {show(it['value'], it.get('display'))}")
        sc.text(box.x + bw + tk.S1, y + lab_h + 0.03 + bh / 2 - lab_h / 2, vw - tk.S1, show(it["value"], it.get("display")), size, h=lab_h, max_lines=1,
                bold=True, color=tk.C["ink"], role="value", group="treemap:values")
    sc.meta["form"] = "ranked"
    return sc


def treemap(items: list[dict], *, w: float, h: float, title: str = "",
            how: str = "Each rectangle is a segment, its area its share of the revenue; the largest is in the accent colour.",
            vid: str = "treemap") -> Scene:
    """items: [{"name", "value", "display"}] (shares); an item with no value is dropped and named."""
    sc, box = frame("treemap", w, h, title, how, vid)
    # round 4: "Other segments", "The other parts" are no segment: they go last, in the rest colour, never in the accent the largest segment takes
    rest_name = lambda i: bool(re.match(r"^(?:Not mapped|Other|Others|The other parts|Unallocated)\b", str(i.get("name") or ""), re.I))   # noqa: E731
    shown = sorted([i for i in items if isinstance(i.get("value"), (int, float)) and i["value"] > 0], key=lambda i: (rest_name(i), -i["value"]))
    for i in items:
        if not (isinstance(i.get("value"), (int, float)) and i["value"] > 0):
            drop(sc, i.get("name", "?"), "no share")
    if not shown:
        return sc
    size = tk.SMALL
    lab_h = ms.lh(size)

    def fits(label: str, rw: float, rh: float) -> bool:
        return rw > 0.5 and len(ms.wrap(label, size, rw - 0.12, True)) * lab_h + 0.1 <= rh and not ms.breaks_words(label, size, rw - 0.12, True)

    # round 4 (the coordinator: a tile too small for its label was numbered, with a key): every tile carries its own name and share; the
    # smallest are folded into one "Other (n)" tile, each of them named with its share in a line under the map
    for fold in [0] + list(range(2, len(shown) - 1)):          # at least two segments keep tiles of their own
        keep, rest = (shown[:len(shown) - fold], shown[len(shown) - fold:]) if fold else (shown, [])
        tiles = [(it, f"{it['name']} {show(it['value'], it.get('display'))}") for it in keep]
        line = ""
        if rest:
            tiles.append(({"name": f"Other ({len(rest)})", "value": sum(i["value"] for i in rest), "other": True}, f"Other ({len(rest)})"))
            line = f"Other ({len(rest)}): " + ", ".join(f"{i['name']} {show(i['value'], i.get('display'))}" for i in rest) + "."
        kh = ms.text_height([line], size, box.w) + tk.S1 if line else 0.0
        area = Box(box.x, box.y, box.w, box.h - kh)
        rects = _squarify([it["value"] for it, _ in tiles], area.x, area.y, area.w, area.h)
        if all(fits(lab, rw, rh) for (_it, lab), (_x, _y, rw, rh) in zip(tiles, rects)):
            break
    else:
        return _ranked(sc, box, shown, size)            # too narrow a box for tiles: a ranked mix, every segment named on its own row
    for k, ((it, label), (x, y, rw, rh)) in enumerate(zip(tiles, rects)):
        fill = tk.C["rest"] if it.get("other") or rest_name(it) else tk.C["accent"] if k == 0 else \
            _mix(tk.C["bar"], tk.C["chip"], min(0.75, 0.12 * k))
        sc.rect(x + 0.015, y + 0.015, max(rw - 0.03, 0.01), max(rh - 0.03, 0.01), fill, role="highlight" if k == 0 else "cell",
                tip=label)
        sc.text(x + 0.06, y + 0.05, rw - 0.12, label, size, bold=True, color=text_on(fill), role="label")
    if line:
        sc.text(box.x, area.bottom + tk.S1, box.w, line, size, color=tk.C["ink2"], role="note")
        sc.meta["other"] = [i["name"] for i in rest]
    return sc
