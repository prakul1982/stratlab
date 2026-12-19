"""Part-of-a-whole visuals: segment mix (stacked bars, or a treemap for one whole with many parts) and ownership bars (who holds the
shares: promoters, FIIs, DIIs, public), both from one stacked-bar core.

Rules kept here: bars start at zero (a stacked bar's first part sits on the zero line); a part's value prints inside it when it fits,
else it is named with its value off the bars (ui197: never under or beside its bar, over the gap between rows): in the legend, once,
for a part too small in every bar of one whole over time ("Government 0.2%"), else in the note under the chart; at most 8 categories get a palette colour, the
rest are summed into "Other" in the neutral colour and named under the chart; a part with no figure is dropped and named."""
from __future__ import annotations

import re

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import (
    drop,
    frame,
    legend,
    legend_height,
    names_note,
    narrow,
    note,
    periods,
    show,
)

MAX_CATS = len(tk.CATEGORICAL)
OTHER = "Other"


def text_on(fill: str) -> str:
    """Ink or white, whichever reads better on `fill`."""
    return tk.C["white"] if tk.contrast(fill, tk.C["white"]) >= tk.contrast(fill, tk.C["ink"]) else tk.C["ink"]


def _categories(groups: list[dict], order: list[str] | None) -> tuple[list[str], set[str]]:
    """The categories in a fixed order (given, else by total across groups), at most MAX_CATS - 1 named plus "Other" when there are more."""
    tot: dict[str, float] = {}
    for g in groups:
        for p in g["parts"]:
            tot[p["name"]] = tot.get(p["name"], 0.0) + max(0.0, p["value"])
    cats = [c for c in (order or []) if c in tot] + sorted((c for c in tot if c not in (order or [])), key=lambda c: -tot[c])
    if len(cats) <= MAX_CATS:
        return cats, set()
    keep = cats[:MAX_CATS - 1]
    return keep + [OTHER], set(cats[MAX_CATS - 1:])


def _stacked(sc: Scene, box: Box, groups: list[dict], cats: list[str], merged: set[str], *, share: bool, unit: str, dp: int,
             side: list[str] | None = None, vid: str = "") -> list[tuple[int, str, str, str]]:
    """One horizontal stacked bar per group. share=True: each bar is its group's 100%; else bars share a zero-based scale. A part's
    value prints inside it when it fits; the parts too narrow for it are returned as (group index, category, "Group: part value", value),
    never labelled outside their bar."""
    size = tk.SMALL
    color = {c: (tk.C["rest"] if c == OTHER else tk.category(i)) for i, c in enumerate(cats)}
    nar = narrow(box.w)
    names = [g["name"] for g in groups]
    nw = 0.0 if nar else min(max(ms.width(n, size) for n in names) + tk.S2, box.w * 0.3)
    side = side or [""] * len(groups)
    sw = 0.0 if nar or not any(side) else min(max(ms.width(s, size) for s in side if s) + tk.S2, box.w * 0.28)
    x0, x1 = box.x + nw, box.right - sw
    totals = [sum(max(0.0, p["value"]) for p in g["parts"]) for g in groups]
    top = 100.0 if share else max(totals + [1e-9])
    slot = box.h / len(groups)
    name_h = ms.lh(size) if nar else 0.0
    side_h = max((len(ms.wrap(sd, size, box.w)) for sd in side if sd), default=0) * ms.lh(size) if nar else 0.0
    bar_h = max(0.12, min(0.42, (slot - name_h - side_h) * 0.55))
    if slot - name_h - side_h < 0.16:
        sc.overflow.append(f"{vid}: no room for {len(groups)} bars ({box.h:.2f} in)")
    small: list[tuple[int, str, str, str]] = []
    for gi, g in enumerate(groups):
        y = box.y + gi * slot
        cy = y + name_h + (slot - name_h - side_h) / 2
        if nar:
            sc.text(box.x, y, box.w, g["name"], size, h=name_h, max_lines=1, color=tk.C["ink"], role="name")
        else:
            nh = len(ms.wrap(g["name"], size, nw - tk.S1)) * ms.lh(size)
            sc.text(box.x, cy - nh / 2, nw - tk.S1, g["name"], size, h=nh, max_lines=2, color=tk.C["ink"], role="name")
        vals: dict[str, float] = {}
        disp: dict[str, str] = {}
        for p in g["parts"]:
            c = OTHER if p["name"] in merged else p["name"]
            vals[c] = vals.get(c, 0.0) + max(0.0, p["value"])
            disp[c] = p.get("display") if c != OTHER else None
        tot = totals[gi] or 1e-9
        span = (x1 - x0) * ((tot if not share else 100.0) / top)
        x = x0
        for c in cats:
            v = vals.get(c)
            if not v:
                continue
            seg = span * v / tot
            pct = 100.0 * v / tot
            text = show(pct, None, "%", dp) if share and not disp.get(c) else show(v, disp.get(c), unit, dp)
            sc.rect(x, cy - bar_h / 2, max(seg, 0.002), bar_h, color[c], stroke=tk.C["card"], stroke_w=0.5,
                    role="rest" if c == OTHER else f"cat:{cats.index(c)}", tip=f"{g['name']}, {c}: {text}")
            tw = ms.width(text, size)
            if tw + 2 * tk.S1 <= seg and ms.lh(size) <= bar_h:
                sc.text(x + (seg - tw) / 2, cy - ms.lh(size) / 2, tw + 0.002, text, size, h=ms.lh(size), color=text_on(color[c]),
                        role="value", group=f"{vid}:values")
            else:
                # ui197 ("bad ui": a 0.2% part's label drawn under its bar, over the gap between rows and across the axis, two of them
                # run together): a part too narrow for its value is never labelled outside its bar; it is named with its value in the
                # legend or the note under the chart (_bars)
                small.append((gi, c, f"{g['name']}: {c} {text}" if len(groups) > 1 else f"{c} {text}", text))
            x += seg
        if side[gi]:
            if nar:
                sc.text(box.x, y + slot - side_h, box.w, side[gi], size, h=side_h, max_lines=3, color=tk.C["ink2"], role="label")
            else:
                sh = len(ms.wrap(side[gi], size, sw - tk.S2)) * ms.lh(size)
                sc.text(x1 + tk.S2, cy - sh / 2, sw - tk.S2, side[gi], size, h=sh, max_lines=2, color=tk.C["ink2"], role="label")
    sc.line(x0, box.y, x0, box.bottom, tk.C["ink2"], 0.75, role="zero")
    return small


def small_split(groups: list[dict], skipped: list[tuple[int, str, str, str]]) -> tuple[dict[str, str], list[str]]:
    """ui197: where the parts too narrow for their value are named. Bars of one whole over time: a part too narrow in every bar it is
    drawn in is named once, in the legend, with its latest value ("Government 0.2%"); the rest are listed in the note under the chart, a
    part too small in several bars once with the range of its values ("Government 0.1% to 0.3%")."""
    per: dict[str, set] = {}
    for gi, c, _tag, _t in skipped:
        per.setdefault(c, set()).add(gi)
    tiny: dict[str, str] = {}
    if periods(groups):
        drawn: dict[str, set] = {}
        for gi, g in enumerate(groups):
            for p in g["parts"]:
                if (p.get("value") or 0) > 0:
                    drawn.setdefault(p["name"], set()).add(gi)
        last = {c: t for gi, c, _tag, t in sorted(skipped)}
        tiny = {c: last[c] for c, gis in per.items() if c in drawn and gis >= drawn[c] and c != OTHER}
    out: list[str] = []
    done: set[str] = set()
    for _gi, c, tag, _t in skipped:
        if c in tiny or c in done:
            continue
        mine = [t for _g, c2, _tg, t in skipped if c2 == c]
        if len(mine) < 2:
            out.append(tag)
            continue
        # a part too small in several bars is named once, with the range of its values ("Government 0.1% to 0.3%"), never a line a bar
        done.add(c)
        nums = sorted(((float(m.group(0).replace(",", "").replace("−", "-")), t) for t in mine
                       if (m := re.search(r"[−-]?\d[\d,]*(?:\.\d+)?", t))), key=lambda x: x[0])
        if len(nums) == len(mine):
            lo, hi = nums[0][1], nums[-1][1]
            out.append(f"{c} {lo}" if lo == hi else f"{c} {lo} to {hi}")
        else:
            out.extend(tg for _g, c2, tg, _t in skipped if c2 == c)
    return tiny, out


def _bars(sc: Scene, box: Box, groups: list[dict], cats: list[str], merged: set[str], entries: list[tuple[str, str]] | None = None,
          **kw) -> None:
    """The legend (when `entries` are given) and the stacked bars with, under them, a note naming the parts too small to label on the
    bars (each with its value): drawn as a child scene, re-laid out until the legend's and the note's heights are settled. ui197: on
    bars of one whole over time a part too small in every bar is named in the legend with its latest value instead."""
    reserve, top, line, need, tiny = 0.0, 0.0, "", 0.0, {}
    for _ in range(6):
        shown = [(f"{c} {tiny[c]}" if c in tiny else c, col) for c, col in (entries or [])]
        lg = (legend_height(shown, box.w) + tk.S2) if shown else 0.0
        child = Scene(box.w, max(0.1, box.h - lg - reserve), kind="bars", id=kw.get("vid", ""))
        skipped = _stacked(child, Box(0, 0, child.w, child.h), groups, cats, merged, **kw)
        now, rest = small_split(groups, skipped)
        line = names_note("Small parts", rest, most=len(rest)) if rest else ""
        need = (ms.text_height([line], tk.SMALL, box.w) + tk.S2) if line else 0.0
        if need <= reserve + 1e-6 and now == tiny and abs(lg - top) < 1e-6:
            break
        reserve, tiny, top = max(reserve, need), now, lg
    if shown:
        legend(sc, box, shown)
    sc.place(box.x, box.y + top, child)
    sc.meta["small_parts"] = [tag for _gi, _c, tag, _t in skipped]
    sc.meta["small_in_legend"] = dict(tiny)
    if line:
        sc.text(box.x, box.bottom - (need - tk.S2), box.w, line, tk.SMALL, color=tk.C["muted"], role="note")


def _squarify(values: list[float], box: Box) -> list[Box]:
    """Squarified treemap (Bruls, Huizing and van Wijk 2000) of `values` (largest first) in `box`. int198: a part of no size (a segment
    stated at zero, BSE's and HDFCAMC's) has no area: it gets an empty tile (named in the note under the map, as any tile too small for its
    name) and never enters the layout's ratios (it divided by zero)."""
    if any(v <= 0 for v in values):
        pos = _squarify([v for v in values if v > 0], box) if any(v > 0 for v in values) else []
        it = iter(pos)
        return [next(it) if v > 0 else Box(box.x, box.y, 0, 0) for v in values]
    out: list[Box] = []
    total = sum(values)
    if total <= 0:
        return [Box(box.x, box.y, 0, 0) for _ in values]
    scale = box.w * box.h / total
    vals = [v * scale for v in values]
    x, y, w, h = box.x, box.y, box.w, box.h
    i = 0

    def worst(row, side):
        s = sum(row)
        return max(max(side * side * r / (s * s), (s * s) / (side * side * r)) for r in row)

    while i < len(vals):
        side = min(w, h)
        row = [vals[i]]
        j = i + 1
        while j < len(vals) and worst(row + [vals[j]], side) <= worst(row, side):
            row.append(vals[j])
            j += 1
        s = sum(row)
        if w >= h:                       # a column on the left
            cw = s / h if h else 0
            yy = y
            for r in row:
                rh = r / cw if cw else 0
                out.append(Box(x, yy, cw, rh))
                yy += rh
            x, w = x + cw, w - cw
        else:                            # a row on top
            rh = s / w if w else 0
            xx = x
            for r in row:
                rw = r / rh if rh else 0
                out.append(Box(xx, y, rw, rh))
                xx += rw
            y, h = y + rh, h - rh
        i = j
    return out


def _tile_text(p: dict, total: float, unit: str, dp: int, share: bool) -> str:
    return show(100.0 * p["value"] / total, None, "%", dp) if share and not p.get("display") else show(p["value"], p.get("display"), unit, dp)


def _tiles(parts: list[dict], box: Box, unit: str, dp: int, share: bool) -> list[tuple[dict, Box, str, bool]]:
    """Each part's tile, its value text and whether its name (at most 2 lines) and value show inside it."""
    size, pad = tk.SMALL, tk.S1
    total = sum(p["value"] for p in parts) or 1e-9
    out = []
    for p, b in zip(parts, _squarify([p["value"] for p in parts], box)):
        value = _tile_text(p, total, unit, dp, share)
        lines, ok = ms.fit_lines(p["name"], size, b.w - 2 * pad, 2)
        fits = ok and (len(lines) + 1) * ms.lh(size) <= b.h - 2 * pad and ms.width(value, size, True) <= b.w - 2 * pad
        out.append((p, b, value, fits))
    return out


def _treemap(sc: Scene, box: Box, parts: list[dict], unit: str, dp: int, share: bool, vid: str) -> list[str]:
    """One whole as tiles; a tile too small for its name and value is listed (name and value) in a note line under the map, never left
    unnamed."""
    size, pad = tk.SMALL, tk.S1
    parts = sorted(parts, key=lambda p: -p["value"])
    plan = _tiles(parts, box, unit, dp, share)
    small = [f"{p['name']} {v}" for p, _b, v, ok in plan if not ok]
    if small:
        line = names_note("Also", small, most=len(small))
        nh = ms.text_height([line], size, box.w)
        note(sc, box, line)
        plan = _tiles(parts, box.top(box.h - nh - tk.S2), unit, dp, share)
        small2 = [f"{p['name']} {v}" for p, _b, v, ok in plan if not ok]
        if small2 != small:                       # the smaller map leaves a different set out: list exactly what it leaves out
            sc.items.pop()
            line = names_note("Also", small2, most=len(small2))
            note(sc, box, line)
            small = small2
    for i, (p, b, value, fits) in enumerate(plan):
        fill = tk.category(i) if i < MAX_CATS else tk.C["rest"]
        sc.rect(b.x, b.y, b.w, b.h, fill, stroke=tk.C["card"], stroke_w=1.0, role=f"cat:{i}" if i < MAX_CATS else "rest",
                tip=f"{p['name']}: {value}")
        if fits:
            col = text_on(fill)
            t = sc.text(b.x + pad, b.y + pad, b.w - 2 * pad, p["name"], size, max_lines=2, color=col, role="name")
            sc.text(b.x + pad, b.y + pad + t.need_h(), b.w - 2 * pad, value, size, h=ms.lh(size), bold=True, color=col, role="value",
                    group=f"{vid}:values")
    return small


def segment_mix(groups: list[dict], *, w: float, h: float, form: str = "auto", share: bool = True, unit: str = "%", dp: int = 1,
                order: list[str] | None = None, title: str = "", how: str = "", vid: str = "segment_mix") -> Scene:
    """groups: [{"name", "parts": [{"name", "value", "display"}]}]: each group's revenue by segment (or a theme's revenue by layer).
    form: "bars" (one stacked bar a group), "treemap" (one group as tiles), "auto" (a treemap for one group of two or more parts, else
    bars; ui197: one whole drawn as one thin bar across an empty plot, MSFT's segments and TCS's balance sheet, is its tiles instead).
    share=True prints each part as its share of the group."""
    if form == "auto":
        form = "treemap" if len(groups) == 1 and len(groups[0].get("parts") or []) >= 2 else "bars"
    how = how or ("Each tile's area is its share of the whole." if form == "treemap" else
                  "Each bar is one whole split into its parts, left to right in the legend's order; bars start at zero.")
    sc, box = frame("segment_mix", w, h, title, how, vid)
    sc.meta["form"] = form
    shown = []
    for g in groups:
        parts, out = [], []
        for p in g.get("parts") or []:
            if p.get("value") is None:
                out.append((f"{g['name']}: {p['name']}", "no figure for the segment"))
            elif p["value"] < 0:
                out.append((f"{g['name']}: {p['name']}", "a negative figure cannot be a part of a whole"))
            else:
                parts.append(p)
        if not parts or sum(p["value"] for p in parts) <= 0:
            drop(sc, g["name"], "no segment with a figure")
            continue
        for m, why in out:
            drop(sc, m, why)
        shown.append({**g, "parts": parts})
    box = note(sc, box, names_note("No figure", [d.member for d in sc.dropped]))
    if not shown:
        return sc
    if form == "treemap":
        sc.meta["small"] = _treemap(sc, box, shown[0]["parts"], unit, dp, share, vid)
        return sc
    cats, merged = _categories(shown, order)
    entries = [(c, tk.C["rest"] if c == OTHER else tk.category(i)) for i, c in enumerate(cats)]
    if merged:
        box = note(sc, box, names_note(OTHER, sorted(merged), most=10))
    sc.meta["merged"] = sorted(merged)
    _bars(sc, box, shown, cats, merged, entries, share=share, unit=unit, dp=dp, vid=vid)
    return sc


HOLDER_ORDER = ["Promoters", "FIIs", "DIIs", "Government", "Public", "Others"]


def ownership_bars(holders: list[dict], *, w: float, h: float, title: str = "", dp: int = 1, move_pts: float = 1.0,
                   how: str = "Each bar is a company's shares by holder (100%); the words beside it say which holders moved by a point or more.",
                   vid: str = "ownership") -> Scene:
    """holders: [{"name", "as_of", "rows": [{"label", "value", "change", "display"}]}] (shareholding pattern, % of shares; change in
    points against the earlier filing). A company with no rows is dropped and named."""
    sc, box = frame("ownership", w, h, title, how, vid)
    groups, side = [], []
    for c in holders:
        rows = [r for r in c.get("rows") or [] if r.get("value") is not None]
        if not rows:
            drop(sc, c["name"], "no shareholding filed")
            continue
        total = sum(r["value"] for r in rows)
        groups.append({"name": c["name"], "parts": [{"name": r["label"], "value": r["value"], "display": r.get("display")} for r in rows]})
        moves = [f"{r['label']} {'+' if r['change'] > 0 else '−'}{abs(r['change']):.{dp}f} pts" for r in rows
                 if r.get("change") is not None and abs(r["change"]) >= move_pts]
        if abs(total - 100.0) > 1.5:
            moves.append(f"adds to {total:.{dp}f}%")
        side.append(", ".join(moves))
    box = note(sc, box, names_note("No shareholding", [d.member for d in sc.dropped]))
    if not groups:
        return sc
    cats, merged = _categories(groups, HOLDER_ORDER)
    entries = [(c, tk.C["rest"] if c == OTHER else tk.category(i)) for i, c in enumerate(cats)]
    _bars(sc, box, groups, cats, merged, entries, share=True, unit="%", dp=dp, side=side, vid=vid)
    return sc
