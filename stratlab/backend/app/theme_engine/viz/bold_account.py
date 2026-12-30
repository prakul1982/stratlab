"""rel247 (the owner, 26 Dec, of IndiGo's deck: "the changes we made in illustration and everything, you're just doing it in themes, not in
companies?"): the company deck's own large pictures, in the theme deck's language (flat, a blue ramp, one orange accent, cream paper):

- ground: a year (or a quarter) a step: its sales as a stair, its profit as a block on the ground line under it, a loss below the ground;
- tracks: a margin or a return a row, the company's mark and the middle one of its peers on one line, the years beside it;
- cash_flow: where a year's cash came from and where it went, a band as thick as its amount;
- towers: what the company owns beside who paid for it, two buildings of one height;
- day_squares: the working-capital days, a square a day;
- seats: the industry's own measures: a share as a hundred seats, that many of them filled; any other as a large figure, with its periods;
- hundred_shares: a hundred parts of a whole (the company's shares, its sales) coloured by whose they are;
- dated_line: filings on a line of dates;
- years_skyline: the night cover of a company with no price history: a building a year, as tall as the year's sales.

Every figure printed is the display string it was given (the model's cell), never formatted or worked out here: a value only sets a length,
an area or a place. No text is under 11 pt. In a narrow box each is drawn as plain rows, every figure kept."""
from __future__ import annotations

import math
from datetime import date

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Scene
from .base import narrow, note
from .bold import BODY, PIC, RAMP, SMALL, U, _ribbon, blend, fits, opened, put, rows_only, said, val
from .mix import text_on

C = tk.C
LINE = ms.lh(SMALL)
HEADS = (13.0, 12.0, SMALL)


def _wide(text: str, size: float, bold=False, head=False) -> float:
    return ms.width(text, size, bold, head) + 0.02


def _foot(sc: Scene, box: Box, foot: str) -> Box:
    if not foot:
        return box
    fh = ms.text_height([foot], SMALL, box.w)
    sc.text(box.x, box.bottom - fh, box.w, foot, SMALL, color=C["muted"], role="note")
    return Box(box.x, box.y, box.w, box.h - fh - tk.S2)


def _ringed(sc: Scene, x: float, y: float, r: float, fill: str, ring: str, wide: float = 0.03, **kw) -> None:
    """A disc of `fill` in a ring of `ring`."""
    sc.circle(x, y, r, ring, **kw)
    sc.circle(x, y, max(r - wide, r * 0.3), fill, **kw)


def _short(sc: Scene, need: float, have: float, what: str) -> None:
    sc.overflow.append(f"{sc.id}: {what} needs {need:.2f} in, there are {have:.2f}")


def _spread(centres: list[float], heights: list[float], lo: float, hi: float) -> list[float]:
    """Tops for labels of `heights` as near their `centres` as they can stand between lo and hi, none over another."""
    ys = [c - h / 2 for c, h in zip(centres, heights)]
    for _ in range(3):
        at = lo
        for i, h in enumerate(heights):
            ys[i] = max(ys[i], at)
            at = ys[i] + h
        at = hi
        for i in reversed(range(len(ys))):
            ys[i] = min(ys[i], at - heights[i])
            at = ys[i]
    return ys


def _spark(sc: Scene, box: Box, pts: list[float], *, zero: bool = True, dot: str = C["bar"]) -> None:
    """A small line of a measure's periods, its last one marked; the nil line dashed when the values cross it."""
    if len(pts) < 2:
        return
    lo, hi = min(pts), max(pts)
    if zero and lo < 0 < hi or lo == hi:
        lo, hi = min(lo, 0.0), max(hi, 0.0)
    span = (hi - lo) or 1.0

    def at(i, v):
        return box.x + i / (len(pts) - 1) * box.w, box.bottom - (v - lo) / span * box.h
    if lo < 0 < hi:
        y = at(0, 0.0)[1]
        sc.line(box.x, y, box.right, y, C["rest"], 0.75, dash=[0.04, 0.04], role="zero")
    line = [at(i, v) for i, v in enumerate(pts)]
    for a, b in zip(line, line[1:]):
        sc.line(*a, *b, C["bar"], 1.5, role="spark")
    sc.circle(*line[-1], 0.05, dot, role="spark")


# ---------- sales and profit, a step a year ----------
def ground(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "ground", lead: str = "", foot: str = "",
           names: list[str] | None = None, style: str = "steps") -> Scene:
    """rows: [{"label", "top": cell, "mid": cell | None, "low": cell | None}], oldest first; names: what each band is (top, mid, low)."""
    sc, box = opened("ground", w, h, title, how, vid, lead)
    rs = [r for r in rows if val(r.get("top")) is not None]
    names = list(names or ["Sales", "", "Net profit"]) + ["", "", ""]
    if not rs:
        return sc
    lows = [val(r.get("low")) for r in rs]
    has_low, has_mid = any(v is not None for v in lows), any(said(r.get("mid")) for r in rs)
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["label"], ", ".join(t for t in (said(r["top"]), said(r.get("mid")), said(r.get("low"))) if t)) for r in rs])
    box = _foot(sc, box, foot)
    n = len(rs)
    gut = min(1.5, max([_wide(w_, SMALL, True) for x in (names[0], names[2] if has_low else "", names[1] if has_mid else "") if x for w_ in
                        ms.wrap(x, SMALL, 1.3, True)] + [0.3]) + 0.12)
    x0, slot = box.x + gut, (box.w - gut) / n
    # a slot narrower than its figure: the figures stand at two heights, turn about
    two = max(_wide(said(r[k]), SMALL, True) for r in rs for k in ("top", "low") if said(r.get(k))) > slot - 0.04
    lift = LINE if two else 0.0
    mid_h = LINE + 0.05 if has_mid else 0.0
    lab_h = LINE + 0.06
    room = box.h - lab_h - mid_h - (LINE + lift + 0.05)
    up, down = max([v for v in lows if v and v > 0] or [0.0]), max([-v for v in lows if v and v < 0] or [0.0])
    low_h = 0.0
    if has_low:
        low_h = max(1.05, room * 0.36) if room > 2.2 else room * 0.4
        pad = (LINE + lift + 0.03) * ((up > 0) + (down > 0))
        low_bar = low_h - pad
        if low_bar < 0.2:
            _short(sc, 0.2, low_bar, "the profit's band")
            return sc
    top_h = room - low_h - (0.12 if has_low else 0.0)
    if top_h < 0.5:
        _short(sc, 0.5, top_h, "the sales' band")
        return sc
    peak = max(max(val(r["top"]) for r in rs), 1e-9)
    base = box.y + LINE + lift + 0.05 + top_h                      # the ground the stair stands on
    gap = 0.0 if style == "steps" else min(0.16, slot * 0.18)
    for i, r in enumerate(rs):
        v = max(0.0, val(r["top"]))
        bh = max(v / peak * top_h, 0.012)
        x = x0 + i * slot
        fill = C["bar"] if i == n - 1 else blend(RAMP[5], RAMP[2], i / max(n - 1, 1))
        sc.rect(x + gap / 2, base - bh, slot - gap, bh, fill, radius=0.0 if style == "steps" else 0.04, role="step", tip=f"{r['label']}: {said(r['top'])}")
        put(sc, x + slot / 2, base - bh - LINE - 0.02 - (lift if i % 2 else 0.0), said(r["top"]), SMALL, bold=i == n - 1, align="center", role="value")
        y = base + 0.04
        if said(r.get("mid")):
            fallen = (val(r["mid"]) or 0) < 0
            put(sc, x + slot / 2, y, said(r["mid"]), SMALL, color=C["accent"] if fallen else C["muted"], align="center", role="change")
    sc.line(x0, base, box.right, base, C["ink2"], 1.0, role="ground")
    sc.text(box.x, base - max(top_h * 0.5, 2 * LINE), gut - 0.1, names[0], SMALL, bold=True, role="band")
    if has_mid:
        sc.text(box.x, base + 0.04, gut - 0.1, names[1], SMALL, h=LINE, max_lines=1, color=C["muted"], role="band")
    y = base + mid_h
    if has_low:
        k = low_bar / ((up + down) or 1.0)
        g = y + 0.12 + ((LINE + lift + 0.03) if up else 0.0) + up * k   # the ground line of the profits
        for i, (r, v) in enumerate(zip(rs, lows)):
            x = x0 + i * slot
            if v is None:
                put(sc, x + slot / 2, g - LINE - 0.02 if up else g + 0.02, said(r.get("low")) or "–", SMALL, color=C["muted"], align="center", role="value")
                continue
            bh = max(abs(v) * k, 0.012)
            pw = min(slot * 0.62, 0.9)
            sc.rect(x + (slot - pw) / 2, g - bh if v >= 0 else g, pw, bh, C["bar"] if v >= 0 else C["accent"], role="profit" if v >= 0 else "loss",
                    tip=f"{r['label']}: {said(r['low'])}")
            off = lift if i % 2 else 0.0
            ty = g - bh - LINE - 0.02 - off if v >= 0 else g + bh + 0.02 + off
            put(sc, x + slot / 2, ty, said(r["low"]), SMALL, bold=i == n - 1, color=C["ink"] if v >= 0 else C["accent"], align="center", role="value")
        sc.line(x0, g, box.right, g, C["ink2"], 1.0, role="ground")
        nh = ms.text_height([names[2]], SMALL, gut - 0.1, True)
        sc.text(box.x, g - nh - 0.02 if up else g + 0.02, gut - 0.1, names[2], SMALL, bold=True, role="band")
    for i, r in enumerate(rs):
        put(sc, x0 + (i + 0.5) * slot, box.bottom - LINE, r["label"], SMALL, color=C["muted"], align="center", role="when")
    sc.meta["losses"] = sum(1 for v in lows if v is not None and v < 0)
    return sc


# ---------- margins and returns beside the peers' ----------
def tracks(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "tracks", lead: str = "", foot: str = "",
           who: str = "", peer: str = "The middle one of its peers", span: str = "") -> Scene:
    """rows: [{"name", "own": cell, "peer": cell | None, "series": [numbers, oldest first], "best": cell | None, "best_on":
    label}]. A row with no peer runs to the best of the company's own years; with neither it has its figure alone."""
    sc, box = opened("tracks", w, h, title, how, vid, lead)
    rs = [r for r in rows if val(r.get("own")) is not None]
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], said(r["own"]) + (f"; peers {said(r['peer'])}" if val(r.get("peer")) is not None else "")) for r in rs])
    box = _foot(sc, box, foot)
    peers = any(val(r.get("peer")) is not None for r in rs)
    kx = box.x
    if peers:                                    # the key: whose mark is whose
        for lab, own in ((who, True), (peer, False)):
            if own:
                sc.circle(kx + 0.09, box.y + LINE / 2, 0.08, C["bar"], role="key")
            else:
                _ringed(sc, kx + 0.09, box.y + LINE / 2, 0.08, C["card"], C["accent"], role="key")
            t = put(sc, kx + 0.24, box.y, lab, SMALL, color=C["muted"], role="key")
            kx += 0.24 + t.w + 0.4
    lined = any(len(r.get("series") or []) >= 2 for r in rs)
    top = box.y + (LINE + 0.12 if peers else 0.0)
    if lined and span:
        put(sc, box.right, box.y if peers else top, span, SMALL, color=C["muted"], align="right", role="band")
        top = max(top, box.y + LINE + 0.12)
    rh = (box.bottom - top) / len(rs)
    if rh < 0.62:
        _short(sc, 0.62 * len(rs), box.bottom - top, "the rows")
        return sc
    nw = min(3.0, max(_wide(x, 13, True) for r in rs for x in ms.wrap(r["name"], 13, 2.4, True)) + 0.1)
    fz = 26.0 if rh > 0.85 else 20.0
    fw = max(_wide(said(r["own"]), fz, head=True) for r in rs) + 0.25
    sw = 2.6 if lined else 0.0
    tx0, tx1 = box.x + nw + fw + 0.15, box.right - sw - (0.45 if lined else 0.1)
    for i, r in enumerate(rs):
        y, own, pv = top + i * rh, val(r["own"]), val(r.get("peer"))
        cy = y + rh / 2
        if i:
            sc.line(box.x, y, box.right, y, C["line2"], 0.75, role="rule")
        nh = ms.text_height([r["name"]], 13, nw - 0.1, True)
        sc.text(box.x, cy - nh / 2, nw - 0.1, r["name"], 13, bold=True, role="part")
        put(sc, box.x + nw, cy - ms.lh(fz) / 2, said(r["own"]), fz, head=True, color=C["bar"] if own >= 0 else C["accent"], role="amount")
        best = val(r.get("best")) if pv is None else None
        if len(r.get("series") or []) >= 2:
            _spark(sc, Box(box.right - sw, cy - min(0.3, rh * 0.3), sw - 0.1, min(0.6, rh * 0.6)), [float(v) for v in r["series"]])
        if pv is None and best is None:
            continue
        lo, hi = min(0.0, own, pv or 0.0, best or 0.0), max(0.0, own, pv or 0.0, best or 0.0)
        reach = (hi - lo) or 1.0

        def X(v, lo=lo, reach=reach):
            return tx0 + 0.2 + (v - lo) / reach * (tx1 - tx0 - 0.4)
        ty = cy - 0.08
        sc.rect(tx0, ty - 0.045, tx1 - tx0, 0.09, PIC["track"], radius=0.045, role="track")
        a, b = sorted((X(0.0), X(own)))
        sc.rect(a, ty - 0.045, max(b - a, 0.01), 0.09, RAMP[3] if own >= 0 else blend(C["accent"], C["card"], 0.45), role="reach")
        sc.line(X(0.0), ty - 0.13, X(0.0), ty + 0.13, C["ink2"], 1.0, role="nil")
        if pv is not None:
            _ringed(sc, X(pv), ty, 0.13, C["card"], C["accent"], role="peer", tip=f"{peer}: {said(r['peer'])}")
        sc.circle(X(own), ty, 0.13 if pv is None or abs(X(pv) - X(own)) > 0.08 else 0.08, C["bar"] if own >= 0 else C["accent"], role="own",
                  tip=f"{who}: {said(r['own'])}")
        if pv is not None:
            pw = _wide(said(r["peer"]), SMALL, True)
            put(sc, min(max(X(pv), tx0 + pw / 2), tx1 - pw / 2), ty + 0.15, said(r["peer"]), SMALL, bold=True, color=C["accent"], align="center", role="value")
        else:
            at_best = abs(own - best) < 1e-9
            flat = len({round(float(v), 1) for v in r.get("series") or []}) == 1
            t = "the same in each of these years" if at_best and flat else "its best of these years" if at_best else f"its best of these years: {said(r['best'])} in {r.get('best_on')}"
            pw = _wide(t, SMALL)
            if not at_best:
                sc.line(X(best), ty - 0.13, X(best), ty + 0.13, C["muted"], 1.5, role="best")
            put(sc, min(max(X(best), tx0 + pw / 2), tx1 - pw / 2), ty + 0.15, t, SMALL, color=C["muted"], align="center", role="was")
    return sc


# ---------- a year's cash ----------
def cash_flow(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "cash_flow", lead: str = "", foot: str = "",
              total: dict | None = None, count: str = "", under: str = "") -> Scene:
    """rows: [{"side": "in" | "out", "name", "text", "cell", "key"}]; `total`: the cash that came in, `count` and `under` the lines on its block."""
    sc, box = opened("cash_flow", w, h, title, how, vid, lead)
    ins, outs = ([{**r, "v": abs(val(r.get("cell")) or 0.0)} for r in rows if r.get("side") == s and val(r.get("cell"))] for s in ("in", "out"))
    if not ins or not outs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], said(r["cell"])) for r in ins + outs])
    box = _foot(sc, box, foot)
    bw = 2.0
    cx0 = box.x + (box.w - bw) / 2
    lw = 3.3                                       # the words' columns, at both sides
    whole = max(sum(r["v"] for r in ins), sum(r["v"] for r in outs))
    air = 0.14 * (max(len(ins), len(outs)) - 1)
    H = min(box.h - air, 3.4)
    if H < 1.2:
        _short(sc, 1.2, H, "the bands")
        return sc
    top = box.y + (box.h - H) / 2
    tones = {"in": [RAMP[1], RAMP[2], RAMP[3], RAMP[4]], "out": [RAMP[2], RAMP[3], RAMP[4], RAMP[5]]}
    for side, rs in (("in", ins), ("out", outs)):
        left = side == "in"
        sizes = [max(r["v"] / whole * H, 0.03) for r in rs]
        need = []
        for r in rs:
            nh = ms.text_height([r["name"]], 13, lw, True)
            need.append(nh + ms.lh(20) + (ms.text_height([said(r.get("text"))], SMALL, lw) if said(r.get("text")) else 0.0) + 0.1)
        if sum(need) > box.h + 1e-6:
            _short(sc, sum(need), box.h, "the words")
            return sc
        gap = (box.h - sum(max(s, 0.0) for s in sizes)) / max(len(rs), 1) if len(rs) > 1 else 0.0
        gap = min(gap, 0.9)
        run = sum(sizes) + gap * (len(rs) - 1)
        y = box.y + (box.h - run) / 2
        ys = []
        for s in sizes:
            ys.append(y)
            y += s + gap
        labs = _spread([a + s / 2 for a, s in zip(ys, sizes)], need, box.y, box.bottom)
        ex = box.x + lw + 0.2 if left else box.right - lw - 0.2
        cy = top
        for i, (r, s, a, ly) in enumerate(zip(rs, sizes, ys, labs)):
            fill = C["accent"] if r.get("key") in ("burn", "gap") else tones[side][min(i, 3)]
            if left:
                sc.poly(_ribbon(ex, a, a + s, cx0, cy, cy + s), fill, role="band")
            else:
                sc.poly(_ribbon(cx0 + bw, cy, cy + s, ex, a, a + s), fill, role="band")
            sc.rect(ex - 0.09 if left else ex, a, 0.09, s, C["ink2"], role="end")
            cy += s
            x = box.x if left else ex + 0.2
            al = "right" if left else "left"
            nh = ms.text_height([r["name"]], 13, lw, True)
            sc.text(x, ly, lw, r["name"], 13, bold=True, align=al, role="part")
            sc.text(x, ly + nh, lw, said(r["cell"]), 20, h=ms.lh(20), max_lines=1, head=True, align=al, color=C["accent"] if fill == C["accent"] else C["ink"], role="value")
            if said(r.get("text")):
                sc.text(x, ly + nh + ms.lh(20), lw, said(r["text"]), SMALL, align=al, color=C["muted"], role="does")
    sc.rect(cx0, top, bw, H, C["ink"], radius=0.05, role="total")
    tt = said(total)
    z = next((q for q in (28.0, 24.0, 20.0, 17.0, 15.0) if _wide(tt, q, head=True) <= bw - 0.3), 15.0)
    ch, uh = ms.text_height([count], 13, bw - 0.3), ms.text_height([under], 12, bw - 0.3)
    ty = top + (H - ch - ms.lh(z) - uh) / 2
    sc.text(cx0 + 0.15, ty, bw - 0.3, count, 13, align="center", color=C["on_dark"], role="inside")
    sc.text(cx0 + 0.15, ty + ch, bw - 0.3, tt, z, max_lines=1, head=True, align="center", color=C["on_dark"], role="amount")
    sc.text(cx0 + 0.15, ty + ch + ms.lh(z), bw - 0.3, under, 12, align="center", color=C["dark_muted"], role="inside")
    return sc


# ---------- what it owns, and who paid for it ----------
def towers(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "towers", lead: str = "", foot: str = "",
           own_name: str = "What it owns", paid_name: str = "Who paid for it") -> Scene:
    """rows: [{"side": "own" | "paid", "name", "text", "cell", "key"}], the largest part of each tower at its foot; a part with key "short" (the
    owners' money below nil) is drawn on what it owns, in orange, so both towers stand as tall."""
    sc, box = opened("towers", w, h, title, how, vid, lead)
    sides = {s: [{**r, "v": abs(val(r.get("cell")) or 0.0)} for r in rows if r.get("side") == s and val(r.get("cell"))] for s in ("own", "paid")}
    sides = {s: rs for s, rs in sides.items() if rs}
    if not sides:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], said(r["cell"])) for rs in sides.values() for r in rs])
    box = _foot(sc, box, foot)
    head = ms.lh(13) + 0.06
    base, tall = box.bottom - 0.02, box.h - head - 0.02
    whole = max(sum(r["v"] for r in rs) for rs in sides.values())
    tw = min(2.7, box.w * 0.22)
    gap = 0.5
    lone = len(sides) == 1
    lw = (box.w - 2 * tw - gap) / 2 - 0.35 if not lone else 5.0
    tones = {"own": [RAMP[0], RAMP[1], RAMP[2], RAMP[3], RAMP[4]], "paid": [RAMP[1], RAMP[3], RAMP[5], RAMP[6]]}
    for s, rs in sides.items():
        left = s == "own" and not lone
        tx = box.x + box.w / 2 - gap / 2 - tw if left else box.x + box.w / 2 + gap / 2 if not lone else box.x + 1.2
        order = sorted(rs, key=lambda r: (r.get("key") == "short", -r["v"]))
        hs = [max(r["v"] / whole * tall, 0.02) for r in order]
        need = [ms.lh(20) + ms.text_height([r["name"]], SMALL + 1, lw, True) + (ms.text_height([said(r.get("text"))], SMALL, lw) if said(r.get("text")) else 0.0)
                + 0.06 for r in order]
        if sum(need) > tall + 1e-6:
            _short(sc, sum(need), tall, "the parts' words")
            return sc
        y, tops = base, []
        for r, bh, k in zip(order, hs, range(9)):
            y -= bh
            tops.append(y)
            fill = C["accent"] if r.get("key") == "short" else tones[s][min(k, len(tones[s]) - 1)]
            sc.rect(tx, y, tw, bh, fill, stroke=C["paper"], stroke_w=1.0, role="floor", tip=f"{r['name']}: {said(r['cell'])}")
            r["fill"] = fill
        idx = list(reversed(range(len(order))))                       # from the top down
        labs = _spread([tops[i] + hs[i] / 2 for i in idx], [need[i] for i in idx], base - tall, base)
        for i, ly in zip(idx, labs):
            r = order[i]
            x = tx - 0.3 - lw if left else tx + tw + 0.3
            al = "right" if left else "left"
            my, cy = tops[i] + hs[i] / 2, ly + need[i] / 2
            a, b = (tx, tx - 0.22) if left else (tx + tw, tx + tw + 0.22)
            sc.line(a, my, b, cy, C["rest"], 1.0, role="lead")
            nh = ms.text_height([r["name"]], SMALL + 1, lw, True)
            sc.text(x, ly, lw, said(r["cell"]), 20, h=ms.lh(20), max_lines=1, head=True, align=al, color=C["accent"] if r.get("key") == "short" else C["ink"], role="value")
            sc.text(x, ly + ms.lh(20), lw, r["name"], SMALL + 1, bold=True, align=al, role="part")
            if said(r.get("text")):
                sc.text(x, ly + ms.lh(20) + nh, lw, said(r["text"]), SMALL, align=al, color=C["muted"], role="does")
        nm = own_name if s == "own" else paid_name
        put(sc, tx + tw / 2, box.y, nm, 13, bold=True, align="center", role="band")
    sc.line(box.x if not lone else box.x + 0.9, base, box.right, base, C["ink2"], 1.25, role="ground")
    return sc


# ---------- days, a square a day ----------
def day_squares(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "day_squares", lead: str = "", foot: str = "") -> Scene:
    """rows: [{"name", "text", "cell", "was": cell | None, "was_on": label, "series": [{"label", "cell"}]}]: a row a measure, a square for each of its days, and a
    column a year at the right; a row below nil (paid before it pays) is drawn hollow in orange."""
    sc, box = opened("day_squares", w, h, title, how, vid, lead)
    rs = [r for r in rows if val(r.get("cell")) is not None]
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], f"{said(r['cell'])} days") for r in rs])
    box = _foot(sc, box, foot)
    lined = any(len(r.get("series") or []) >= 2 for r in rs)
    top = box.y
    rh = (box.bottom - top) / len(rs)
    longest = max(len(r.get("series") or []) for r in rs)
    nw, sw = 3.1, min(5.4, 0.54 * longest) if lined else 0.0
    zx = box.x + nw + 0.2
    zw = box.right - sw - 0.4 - zx
    most = max(max(1, round(abs(val(r["cell"])))) for r in rs)
    pit = next((p for p in (0.75, 0.6, 0.5, 0.42, 0.36, 0.3, 0.26, 0.22, 0.18, 0.15, 0.125, 0.105, 0.09, 0.075, 0.06) if int(zw / p) * int((rh - 0.24) / p) >= most), 0.0)
    if rh < 0.8 or not pit:
        _short(sc, 0.8 * len(rs), box.bottom - top, "the rows")
        return sc
    per = max(1, int((rh - 0.24) / pit))
    for i, r in enumerate(rs):
        y, v = top + i * rh, val(r["cell"])
        cy, days = y + rh / 2, round(abs(v))
        if i:
            sc.line(box.x, y, box.right, y, C["line2"], 0.75, role="rule")
        words = [said(r.get("text"))] if said(r.get("text")) else []
        was = f"{said(r['was'])} in {r['was_on']}" if said(r.get("was")) and r.get("was_on") else ""
        fz = 44.0 if rh > 2.6 else 26.0 if rh > 1.05 else 20.0
        nh = ms.text_height([r["name"]], 13, nw, True)
        wh = ms.text_height(words, SMALL, nw) if words and rh > ms.lh(fz) + nh + LINE * 3 else 0.0
        ty = cy - (ms.lh(fz) + nh + wh) / 2
        t = put(sc, box.x, ty, said(r["cell"]), fz, head=True, color=C["bar"] if v >= 0 else C["accent"], role="amount")
        put(sc, box.x + t.w + 0.08, ty + ms.lh(fz) - ms.lh(12) - 0.05, "day" if days == 1 else "days", 12, color=C["muted"], role="unit")
        if was:
            put(sc, box.x + t.w + 0.62, ty + ms.lh(fz) - ms.lh(12) - 0.05, was, SMALL, color=C["muted"], role="was")
        sc.text(box.x, ty + ms.lh(fz), nw, r["name"], 13, bold=True, role="part")
        if wh:
            sc.text(box.x, ty + ms.lh(fz) + nh, nw, words[0], SMALL, color=C["muted"], role="does")
        # columns of `lines` squares, a full column of seven a week where the row is tall enough
        lines = next((k for k in (1, 2, 5, 7) if k <= per and int(zw / pit) * k >= most), per)
        used = min(lines, max(days, 1))
        y0, sq = cy - used * pit / 2, pit * 0.84
        for d in range(days):
            sx, sy = zx + (d // lines) * pit, y0 + (d % lines) * pit
            if v >= 0:
                sc.rect(sx, sy, sq, sq, RAMP[2], radius=min(0.03, sq * 0.15), role="day")
            else:
                sc.rect(sx, sy, sq, sq, C["card"], stroke=C["accent"], stroke_w=1.0, radius=min(0.03, sq * 0.15), role="day")
        if len(r.get("series") or []) >= 2:
            high = min(rh - 0.2, 1.7 if len(rs) > 1 else 3.0)
            _columns(sc, Box(box.right - sw, cy - high / 2, sw, high), r["series"])
    return sc


def _columns(sc: Scene, b: Box, series: list[dict]) -> None:
    """A measure's years as columns on one ground line: each year's figure at its column, the first year and the last named under them."""
    pts = [(str(p["label"]), said(p["cell"]), float(val(p["cell"]))) for p in series if val(p.get("cell")) is not None]
    slot = b.w / len(pts)
    top, low = max(0.0, *(p[2] for p in pts)), min(0.0, *(p[2] for p in pts))
    room = b.h - LINE * 2 - 0.06 - (LINE if low < 0 else 0.0)
    if room < 0.2 or top - low <= 0 or any(_wide(p[1], SMALL) > slot - 0.02 for p in pts):
        _spark(sc, Box(b.x, b.y + b.h * 0.2, b.w - 0.1, b.h * 0.6), [p[2] for p in pts])
        return
    k = room / (top - low)
    gy = b.y + LINE + top * k
    for i, (_lab, t, v) in enumerate(pts):
        cx, cw = b.x + (i + 0.5) * slot, min(slot * 0.62, 0.42)
        last = i == len(pts) - 1
        hh = max(abs(v) * k, 0.012)
        fill = (C["bar"] if last else RAMP[5]) if v >= 0 else (C["accent"] if last else "E3A77A")
        sc.rect(cx - cw / 2, gy - hh if v >= 0 else gy, cw, hh, fill, role="col", tip=f"{_lab}: {t}")
        put(sc, cx, gy - hh - LINE if v >= 0 else gy + hh, t, SMALL, bold=last, align="center", color=C["ink2"], role="value")
    sc.line(b.x, gy, b.right, gy, C["ink2"], 1.0, role="ground")
    fy = b.bottom - LINE
    a, z = pts[0][0], pts[-1][0]
    put(sc, b.x, fy, a, SMALL, color=C["muted"], role="tick")
    if _wide(a, SMALL) + _wide(z, SMALL) + 0.15 <= b.w:
        put(sc, b.right, fy, z, SMALL, color=C["muted"], align="right", role="tick")


# ---------- the industry's own measures ----------
def _hundred(sc: Scene, x: float, y: float, side: float, v: float, fill: str = C["bar"]) -> None:
    """A hundred seats, ten by ten from the foot up, `v` of them filled (the last one in part)."""
    pit = side / 10
    sq = pit * 0.82
    for k in range(100):
        row, col = divmod(k, 10)
        sx, sy = x + col * pit, y + side - (row + 1) * pit
        part = min(1.0, max(0.0, v - k))
        sc.rect(sx, sy, sq, sq, fill if part >= 1 else PIC["track"], radius=0.02, role="seat")
        if 0 < part < 1:
            sc.rect(sx, sy, max(sq * part, 0.004), sq, fill, role="seat")


MOST_YEARS = 11
CHANGE_MOST = 400.0             # a change past this has a year before too small to draw beside it
TIMES_MOST = 16.0
UNDER_LEAST = 1.0               # the least a picture under a card's words takes


def seats(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "seats", lead: str = "", foot: str = "") -> Scene:
    """rows: [{"name", "cell", "when", "what", "share": whether the figure is a share of a whole, "median": cell | None, "series": [{"label",
    "cell"}], "change": whether the figure is a change on a year before, "of", "set":
    the names of two amounts where the figure is the second ("set") in a hundred of the first ("of"), "times": whether it is a multiple}]: a card a measure. Its picture: a share as
    a hundred seats, its periods as columns, a change as the year before beside the year, a multiple as that many blocks."""
    sc, box = opened("seats", w, h, title, how, vid, lead)
    rs = [r for r in rows if said(r.get("cell"))]
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], f"{said(r['cell'])} {said(r.get('when'))}".strip()) for r in rs])
    box = _foot(sc, box, foot)
    n = len(rs)
    cols = n if n <= 3 else 2 if n == 4 else 3 if n <= 6 else 4
    lines = -(-n // cols)
    gap = 0.18
    cw, ch = (box.w - gap * (cols - 1)) / cols, (box.h - gap * (lines - 1)) / lines
    if n <= 3:
        ch = min(ch, 4.4)
    if ch < 1.3:
        _short(sc, 1.3 * lines, box.h, "the cards")
        return sc
    beside = cw > 3.3 or ch < 2.2                      # the picture at the words' side, or, in a narrow card, under them
    sizes = [HEADS[0], 36.0]                          # one size of name and one of figure for all the cards: the largest that all of them take
    for i, r in enumerate(rs * 2):
        draw, i = i >= n, i % n
        last = i // cols == lines - 1
        wide = cw if not last or n % cols == 0 else (box.w - gap * (n - (lines - 1) * cols - 1)) / (n - (lines - 1) * cols)
        x, y = box.x + (i % cols) * (wide + gap), box.y + (i // cols) * (ch + gap)
        if draw:
            sc.rect(x, y, wide, ch, C["card"], stroke=C["line2"], stroke_w=0.75, radius=0.07, role="card")
        v = val(r["cell"])
        pad = 0.16
        pts = [(p["label"], said(p["cell"]), val(p["cell"])) for p in r.get("series") or [] if val(p.get("cell")) is not None]
        full = bool(r.get("share")) and v is not None and 0 <= v <= 100
        bars = not full and len(pts) >= 2 and all(p[2] >= 0 for p in pts) and max(p[2] for p in pts) > 0
        side = min(ch - 2 * pad, wide * 0.44, 2.1) if beside else min(wide - 2 * pad, 2.4)
        two = None if full or bars or v is None else (1 + v / 100, "Year before" if _wide("Year before", SMALL) + _wide("Now", SMALL) + 0.12 <= side else "Before", "Now") if r.get("change") and -100 < v <= CHANGE_MOST else \
            (v / 100, said(r["of"]), said(r["set"])) if r.get("of") and 0 < v <= CHANGE_MOST else None
        times = not full and not bars and not two and bool(r.get("times")) and v is not None and 0 < v <= TIMES_MOST
        pic = full or bars or bool(two) or times
        if beside:
            tx, tw, ty0, th = x + pad, wide - 2 * pad - (side + 0.2 if pic else 0.0), y + pad, ch - 2 * pad
        else:
            tx, tw, ty0, th = x + pad, wide - 2 * pad, y + pad, ch - 2 * pad - (UNDER_LEAST + 0.12 if pic else 0.0)
        heads = tuple(q for q in HEADS if q <= sizes[0]) or (SMALL,)
        got = fits(r["name"], tw, 3 * ms.lh(13), heads, lines=3) or (SMALL, ms.wrap(r["name"], SMALL, tw, True))
        nz, nh = got[0], len(got[1]) * ms.lh(got[0])
        fz = next((q for q in (36.0, 32.0, 28.0, 24.0, 20.0, 17.0, 15.0) if _wide(said(r["cell"]), q, head=True) <= tw and nh + ms.lh(q) + (LINE if said(r.get("when")) else 0.0) <= th), 15.0)
        if not draw:
            sizes = [min(sizes[0], nz), min(sizes[1], fz)]
            continue
        fz = min(fz, sizes[1])
        when, what, med = said(r.get("when")), said(r.get("what")), said(r.get("median"))
        rest = [(t, c) for t, c in ((when, C["muted"]), (f"{med} is the middle one of its industry" if med else "", C["accent"]), (what, C["muted"])) if t]
        hs, used = [], nh + ms.lh(fz)
        for t, _c in rest:
            hh = ms.text_height([t], SMALL, tw)
            hs.append(hh)
            used += hh + 0.04
        if used > th + 1e-6:                       # nothing a card says is left out: the page gives it the room, or the chart that was there stays
            _short(sc, used + LINE, th, "a card's words")
        if not beside:
            side = min(side, ch - 2 * pad - used - 0.12)
        run = min(wide - 2 * pad, 2.2 * side) if bars and not beside else side          # under the words the columns may run wide
        ty = ty0 + (max(0.0, (th - used) / 2) if beside else 0.0)
        sc.text(tx, ty, tw, r["name"], nz, bold=True, color=C["ink2"], role="part")
        sc.text(tx, ty + nh, tw, said(r["cell"]), fz, h=ms.lh(fz), max_lines=1, head=True, color=C["bar"] if v is None or v >= 0 else C["accent"], role="amount")
        ty += nh + ms.lh(fz)
        for (t, c), hh in zip(rest, hs):
            sc.text(tx, ty + 0.03, tw, t, SMALL, color=c, role="note")
            ty += hh + 0.04
        if not pic:
            continue
        px, py = (x + wide - pad - side, y + (ch - side) / 2) if beside else (x + pad, y + ch - pad - side)
        if full:
            _hundred(sc, px, py, side, v)
        elif two:                                  # two columns to one scale: the year before and the year, or the profit and the cash
            tall, hi = side - LINE - 0.04, max(1.0, two[0])
            for k, (lab, q) in enumerate(((two[1], 1.0), (two[2], two[0]))):
                bh = max(tall * q / hi, 0.02)
                bx = px + k * side / 2 + side * 0.09
                sc.rect(bx, py + tall - bh, side * 0.32, bh, RAMP[4] if k == 0 else C["bar"] if two[0] >= 1 else C["accent"], role="bar")
                put(sc, bx + side * 0.16, py + tall + 0.02, lab, SMALL, color=C["muted"], align="center", role="tick")
        elif times:                                # a block for one time over, the last in part
            cols_ = 1 if v <= 1 else 2 if v <= 4 else 3 if v <= 9 else 4
            of = math.ceil(v - 1e-9)
            deep = -(-of // cols_)
            q = min(side / cols_, side / deep, 0.8)
            ox, oy = px + (side - cols_ * q if beside else 0.0), py + (side - deep * q) / 2
            for k in range(of):
                bx, by, on = ox + (k % cols_) * q, oy + (k // cols_) * q, min(1.0, v - k)
                sc.rect(bx, by, q * 0.88, q * 0.88, PIC["track"], radius=0.03, role="block")
                sc.rect(bx, by, max(q * 0.88 * on, 0.01), q * 0.88, C["bar"], radius=0.03 if on >= 1 else 0.0, role="block")
        else:
            pts = pts[-MOST_YEARS if r.get("all_years") else -6:]          # ov r1: a growth over ten years stands on eleven
            z = SMALL
            tall, slot = side - 2 * LINE - 0.06, run / len(pts)
            each = all(_wide(p[1], z) <= slot - 0.02 and _wide(p[0], z) <= slot - 0.02 for p in pts)
            top = max(p[2] for p in pts)
            for k, (lab, t, pv) in enumerate(pts):
                bh = max(pv / top * tall, 0.02)
                bx = px + k * slot
                end = k == len(pts) - 1
                foot_y = py + tall + (LINE + 0.02 if each else 0.0)
                sc.rect(bx + slot * 0.14, foot_y - bh, slot * 0.72, bh, C["bar"] if end else RAMP[4], role="bar", tip=f"{lab}: {t}")
                if each:
                    put(sc, bx + slot / 2, foot_y - bh - LINE, t, z, bold=end, align="center", role="value")
                    put(sc, bx + slot / 2, py + side - LINE, lab, z, color=C["muted"], align="center", role="when")
                elif end or k == 0 and _wide(t, z) + _wide(pts[-1][1], z, True) + 0.12 <= run:      # narrow columns: the first and the last, said under them
                    put(sc, px + run if end else px, foot_y + 0.02, t, z, bold=end, align="right" if end else "left", role="value")
                    put(sc, px + run if end else px, foot_y + 0.02 + LINE, lab, z, color=C["muted"], align="right" if end else "left", role="when")
    return sc


# ---------- a hundred parts of a whole ----------
HUNDRED = (RAMP[0], RAMP[2], RAMP[4], "8D8470", RAMP[6], "E3A77A", C["rest"], RAMP[1])


def _parts_of(vals: list[float], cells: int = 100) -> list[int]:
    """How many of `cells` each part takes, the largest remainders first; a part of its own gets at least the square its figure rounds to."""
    total = sum(vals) or 1.0
    exact = [v / total * cells for v in vals]
    got = [int(x) for x in exact]
    for i in sorted(range(len(vals)), key=lambda i: got[i] - exact[i])[:cells - sum(got)]:
        got[i] += 1
    return got


def hundred_shares(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "hundred_shares", lead: str = "", foot: str = "",
                   unit: str = "share") -> Scene:
    """rows: [{"name", "text", "cell", "was": cell | None, "was_on": label, "moved": cell | None, "series": [numbers], "rest": bool}], as they stand
    in the grid; `rest` marks everyone not named (pale)."""
    sc, box = opened("hundred_shares", w, h, title, how, vid, lead)
    rs = [{**r, "v": val(r.get("cell"))} for r in rows]
    rs = [r for r in rs if r["v"] is not None and r["v"] > 0]
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], said(r["cell"]) + (f", {said(r['was'])} in {r['was_on']}" if said(r.get("was")) else "")) for r in rs])
    box = _foot(sc, box, foot)
    side = min(box.h, 4.7)
    pit = side / 10
    gy = box.y + (box.h - side) / 2
    seq, k = [], 0
    for r, n in zip(rs, _parts_of([r["v"] for r in rs])):
        r["fill"] = C["chip"] if r.get("rest") else C["accent"] if r.get("hot") else HUNDRED[min(k, len(HUNDRED) - 1)]
        k += 0 if r.get("rest") or r.get("hot") else 1
        seq += [r["fill"]] * n
    for i, f in enumerate(seq[:100]):
        col, row = divmod(i, 10)
        sc.rect(box.x + col * pit, gy + row * pit, pit * 0.88, pit * 0.88, f, stroke=C["line2"] if f == C["chip"] else None, stroke_w=0.75, radius=0.04, role="share")
    lx, lw = box.x + side + 0.5, box.w - side - 0.5
    lined = any(len(r.get("series") or []) >= 2 for r in rs)
    sw = 1.7 if lined else 0.0
    step = min(box.h / len(rs), 0.98)
    y = box.y + (box.h - step * len(rs)) / 2
    fz = 24.0 if step >= 0.68 else 18.0 if step >= 0.5 else 15.0
    vw = max(_wide(said(r["cell"]), fz, head=True) for r in rs) + 0.1
    nw = lw - 0.34 - vw - (sw + 0.25 if lined else 0.0) - 0.1
    for i, r in enumerate(rs):
        cy = y + step / 2
        if i:
            sc.line(lx, y, box.right, y, C["line2"], 0.75, role="rule")
        sc.rect(lx, cy - 0.1, 0.2, 0.2, r["fill"], stroke=C["line2"] if r.get("rest") else None, stroke_w=0.75, radius=0.03, role="key")
        sub = said(r.get("text")) or (f"{said(r['was'])} in {r['was_on']}" + (f", {said(r['moved'])}" if said(r.get("moved")) else "") if said(r.get("was")) else "")
        got = fits(r["name"], nw, step - (LINE if sub else 0.0), (14.0, 13.0, 12.0, SMALL), lines=2)
        if got is None:
            _short(sc, step + 0.1, step, f"{r['name'][:20]}'s row")
            return sc
        nh = len(got[1]) * ms.lh(got[0])
        sh = ms.text_height([sub], SMALL, nw) if sub else 0.0
        if sh and nh + sh > step + 1e-6:
            _short(sc, nh + sh, step, "a row")
        sc.text(lx + 0.34, cy - (nh + sh) / 2, nw, r["name"], got[0], bold=True, role="part")
        if sub:
            sc.text(lx + 0.34, cy - (nh + sh) / 2 + nh, nw, sub, SMALL, color=C["muted"], role="was")
        if len(r.get("series") or []) >= 2:
            sh_ = min(0.42, step * 0.5)
            _spark(sc, Box(lx + 0.34 + nw + 0.1, cy - sh_ / 2, sw - 0.1, sh_), [float(v) for v in r["series"]], zero=False)
        sc.text(box.right - vw, cy - ms.lh(fz) / 2, vw, said(r["cell"]), fz, h=ms.lh(fz), max_lines=1, head=True, align="right",
                color=C["ink"] if i else C["bar"], role="value")
        y += step
    sc.meta["parts"] = {r["name"]: seq.count(r["fill"]) for r in rs}
    return sc


# ---------- filings on a line of dates ----------
def _iso(x) -> date | None:
    try:
        return date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


DATED_MOST = 10


def dated_line(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "dated_line", lead: str = "", foot: str = "") -> Scene:
    """rows: [{"on": ISO day, "date": cell, "name", "text", "key": "results" | ...}], any order: the oldest at the left, a card each, turn about over
    and under the line."""
    sc, box = opened("dated_line", w, h, title, how, vid, lead)
    rs = sorted(({**r, "d": _iso(r.get("on"))} for r in rows if _iso(r.get("on"))), key=lambda r: r["d"])
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(said(r["date"]), " ".join(t for t in (said(r["name"]), said(r.get("text"))) if t)) for r in reversed(rs)])
    box = _foot(sc, box, foot)
    n = len(rs)
    turn = n > 4                                  # five or more stand turn about, over and under
    slot = box.w / n
    a_side = -(-n // 2) if turn else n
    cw = min((box.w + 0.18) / a_side - 0.18, 3.3)
    need = []
    for r in rs:
        need.append(ms.lh(13) + ms.text_height([said(r["name"])], 12, cw - 0.18, True) + (ms.text_height([said(r["text"])], SMALL, cw - 0.18) if said(r.get("text")) else 0.0))
    ups = [i for i in range(n) if turn and i % 2 == 0 or not turn]
    up_h, down_h = max(need[i] for i in ups), max([need[i] for i in range(n) if i not in ups] or [0.0])
    axis = LINE + 0.24
    stem = 0.32
    total = up_h + down_h + axis + stem * (2 if turn else 1)
    if total > box.h + 1e-6:
        _short(sc, total, box.h, "the cards")
        return sc
    extra = box.h - total
    stem += min(extra / (2 if turn else 1), 0.75) * 0.8
    total = up_h + down_h + axis + stem * (2 if turn else 1)
    y = box.y + (box.h - total) / 2 + up_h + stem
    a, b = rs[0]["d"], rs[-1]["d"]
    days = max((b - a).days, 1)
    xa, xb = box.x + slot / 2, box.right - slot / 2

    def X(d):
        return xa + (d - a).days / days * (xb - xa)
    # the line, a tick a month (or fewer, where there are many)
    sc.rect(box.x, y, box.w, 0.05, C["ink2"], radius=0.025, role="line")
    months = [(a.year + (a.month - 1 + k) // 12, (a.month - 1 + k) % 12 + 1) for k in range(0, (b.year - a.year) * 12 + b.month - a.month + 1)]
    every = max(1, -(-len(months) // 10))
    used, ticks = [], []
    for k, (yy, mm) in enumerate(months):
        d = date(yy, mm, 1)
        if k % every or d < a and k:
            continue
        t = d.strftime("%b %Y")
        tw = _wide(t, SMALL)
        x = min(max(X(max(d, a)) - (0 if d >= a else 0), box.x), box.right - tw)
        if any(x < q + 0.12 for q in used):
            continue
        used.append(x + tw)
        ticks.append((x, tw, t))
    ys_down = y + 0.1 + LINE + 0.04
    left: dict[int, float] = {}
    for side in (0, 1) if turn else (0,):
        its = [i for i in range(n) if not turn or i % 2 == side]
        for i, x in zip(its, _spread([box.x + (i + 0.5) * slot for i in its], [cw + 0.18] * len(its), box.x, box.right + 0.18)):
            left[i] = x
    for i, r in enumerate(rs):
        up = not turn or i % 2 == 0
        x = left[i]
        dx = X(r["d"])
        hot = r.get("key") == "results"
        tint = C["accent"] if hot else C["bar"]
        ty = y - stem - need[i] if up else ys_down + stem - 0.1
        end = y - stem + 0.02 if up else ty - 0.02
        sc.line(dx, y + (0.0 if up else 0.05), x + 0.022, y - stem if up else ty, C["rest"], 1.0, role="stem")      # from the card's own edge
        sc.rect(x, ty, 0.045, need[i], tint, radius=0.02, role="edge")
        _ringed(sc, dx, y + 0.025, 0.1, tint, C["paper"], 0.02, role="day")
        t = said(r["date"])
        sc.text(x + 0.13, ty, cw - 0.13, t, 13, h=ms.lh(13), max_lines=1, head=True, color=tint, role="date")
        nh = ms.text_height([said(r["name"])], 12, cw - 0.18, True)
        sc.text(x + 0.13, ty + ms.lh(13), cw - 0.18, said(r["name"]), 12, bold=True, role="part")
        if said(r.get("text")):
            sc.text(x + 0.13, ty + ms.lh(13) + nh, cw - 0.18, said(r["text"]), SMALL, color=C["muted"], role="does")
    for x, tw, t in ticks:                       # over the lines to the cards, on a patch of the paper
        sc.rect(x - 0.05, y + 0.13, tw + 0.1, LINE - 0.02, C["paper"], role="patch")
        sc.text(x, y + 0.12, tw, t, SMALL, h=LINE, color=C["muted"], role="tick")
    return sc


# ---------- the cover of a company with no price history ----------
SKY_YEARS = 2                       # fewer years of sales than this make no street


def years_skyline(spec: dict, facts: dict) -> Scene | None:
    """A building a year, as tall as the year's sales, its windows lit, the latest one named with its figure; None with fewer than two years."""
    from . import bold_company as BC
    for bid, one in (("drawn_years", "year"), ("drawn_quarters", "quarter"), ("drawn_capital", "year")):
        meta = (BC._block(spec, bid) or {}).get("meta") or {}
        rows = [r for r in meta.get("rows") or [] if (val(r.get("top")) or 0) > 0][-12:]
        if len(rows) >= SKY_YEARS:
            break
    else:
        return None
    names = meta.get("names") or ["Sales"]
    from ..files import _sentences
    from ..narrative.text import number_word
    W, M, CW = tk.PAGE_W, tk.MARGIN, tk.CONTENT_W
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="cover", bg=C["dark"])
    words = Scene(tk.PAGE_W, tk.PAGE_H)
    BC._brand_row(words, C["on_dark"])
    if facts["kicker"]:
        words.text(M, 1.06, CW, facts["kicker"], tk.SMALL, max_lines=1, bold=True, color=C["brand"], role="kicker")
    z = next((x for x in (BC._pt(54), 42, 38, 34, 30) if ms.fit_lines(facts["name"], x, CW, 1, head=True)[1]), 30)
    t = words.text(M, 1.06 + LINE + 0.01, CW, facts["name"], z, max_lines=2, head=True, color=C["on_dark"], role="title")
    y = t.y + t.need_h() + 0.02
    many = number_word(len(rows)) if len(rows) <= 12 else str(len(rows))
    tail = f"Below, {many} {one}s of its {str(names[0]).lower()}, a building a {one}."
    paras, aw = BC.ended(_sentences(facts["about"])), min(CW, 10.4)
    while True:
        text = " ".join([*paras, tail])
        az = next((x for x in (BC._pt(16), 13, 12) if len(ms.wrap(text, x, aw)) <= (2 if x > 12 else 3)), None)
        if az or not paras:
            break
        paras = paras[:-1]
    ab = words.text(M, y, aw, text, az or 12, color=C["dark_muted"], role="about")
    base = BC.LINE_BASE
    sky = base - (ab.y + ab.need_h()) - 2 * LINE - 0.3
    if sky < 0.8:
        return None
    inks = [i.ink() for i in words.items if getattr(i, "t", "") == "text"]
    star = blend(C["on_dark"], C["dark"], 0.65)
    n = len(rows)
    slot = min(CW / n, 2.0)
    bw = slot * 0.78
    x0 = M + (CW - slot * n) / 2
    peak = max(val(r["top"]) for r in rows)
    tops = [base - max(val(r["top"]) / peak * sky, 0.06) for r in rows]
    for i in range(60):
        sx, sy, sr = (i * 197) % 1120 * U, (i * 83) % 300 * U, ((i * 7) % 3 * 0.35 + 0.5) * U
        k = int((sx - x0) / slot)
        roof = tops[k] - 2 * LINE - 0.1 if 0 <= k < n else base
        if sy < roof and not any(b.x - 0.05 < sx < b.right + 0.05 and b.y - 0.05 < sy < b.bottom + 0.05 for b in inks):
            sc.circle(sx, sy, sr, star, role="star")
    # a far row of roofs behind, so the street reads as a city
    for i in range(int(W / 0.34) + 1):
        bh = 0.25 + ((i * 37) % 11) * 0.055
        sc.rect(i * 0.34, base - bh, min(0.31, W - i * 0.34), bh, PIC["night"] if i % 2 else blend(PIC["night"], C["dark"], 0.35), role="far")
    panes = 0
    for i, (r, top) in enumerate(zip(rows, tops)):
        x, bh, last = x0 + i * slot + (slot - bw) / 2, base - top, i == n - 1
        sc.rect(x, top, bw, bh, "2F5FC4" if last else PIC["night2"], role="building", tip=f"{r['label']}: {said(r['top'])}")
        pw = 0.075
        nx, ny = int((bw - 0.12) / (pw * 2)), int((bh - 0.12) / (pw * 2.4))
        ox = (bw - (nx * pw * 2 - pw)) / 2
        for a in range(nx):
            for b in range(ny):
                if (a * 13 + b * 7 + i * 3) % 5 < 2 and panes < 1400:
                    sc.rect(x + ox + a * pw * 2, top + 0.1 + b * pw * 2.4, pw, pw * 1.3, PIC["window"], role="window")
                    panes += 1
        t = said(r["top"])
        if last or _wide(t, SMALL) <= slot - 0.05:
            tw = _wide(t, 13 if last else SMALL, last)
            put(sc, min(x + bw / 2, W - M - tw / 2), top - ms.lh(13 if last else SMALL) - 0.04, t, 13 if last else SMALL, bold=last,
                color=C["on_dark"] if last else C["dark_muted"], align="center", role="price")
        put(sc, x + bw / 2, base + BC.YEARS_H, str(r["label"]), SMALL, color=C["on_dark"] if last else C["dark_muted"], align="center", role="tick")
    sc.line(0, base, W, base, PIC["ground"], 1.25, role="ground")
    sc.items.extend(words.items)
    sc.overflow.extend(words.overflow)
    sc.cut.extend(words.cut)
    tiles = BC._tiles(spec, facts)
    if tiles:
        step = CW / max(len(tiles), 4)
        one = min(BC._size(v, step - 0.2, (BC._pt(22), 18, 17, 16, 15, 14, 13, 12), head=True) for v, _l in tiles)
        for i, (v, lab) in enumerate(tiles):
            sc.text(M + i * step, BC.STATS_Y, step - 0.1, v, one, max_lines=1, head=True, color=C["on_dark"], role="number")
            sc.text(M + i * step, BC.STATS_Y + ms.lh(one), step - 0.2, lab, tk.SMALL, max_lines=2, color=C["dark_muted"], role="label")
    BC._foot(sc, facts["foot"], C["dark_muted"], C["dark_line"])
    return sc


# ---------- a loss year's coins ----------
OVER_FILL = {"costs": (C["rest"], "8D8470"), "wear": ("E3A77A", C["white"]), "tax": (RAMP[2], C["white"]), "items": (RAMP[2], C["white"])}
OVER_MOST = 400                  # more coins than this are too small to count


def coins_over(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "coins_over", lead: str = "", foot: str = "",
               sign: str = "₹", total: dict | None = None, count: str = "", under: str = "", beyond: str = "") -> Scene:
    """rows: [{"key" (OVER_FILL), "name", "cell"}], a year's costs in a hundred of its sales, more than a hundred together: a coin for each one spent, the
    ones past the hundred it takes in ringed in orange and set apart. `total`: what it spends, `count` its name, `under` the line under it, `beyond`
    the words under the coins past the hundred."""
    sc, box = opened("coins_over", w, h, title, how, vid, lead)
    rs = [{**r, "v": val(r.get("cell"))} for r in rows if (val(r.get("cell")) or 0) > 0]
    whole = sum(r["v"] for r in rs)
    if not rs or whole <= 100 or whole > OVER_MOST:
        sc.overflow.append(f"{sc.id}: not a year that spent more than it took in")
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(count, said(total))] + [(r["name"], said(r["cell"])) for r in rs])
    box = _foot(sc, box, foot)
    # ov r1 (Vivo Bio Tech: four whole coins for "₹3.24 more than comes in"): to the nearest half coin, as the coins of a year with a profit are
    half_coins = max(201, int(whole * 2 + 0.5))
    n = -(-half_coins // 2)
    rows_ = 10 if n <= 200 else 20
    over = n - 100
    c1, c2 = 100 // rows_, -(-over // rows_)
    cap = 2 * LINE + 0.08
    gap = 0.34
    pit = min((box.h - cap) / rows_, (box.w * 0.56 - gap) / (c1 + max(c2, 2)), 0.47)
    r = pit * 0.42
    gy = box.y + 0.02
    ends, run = [], 0.0
    for p in rs:
        run += p["v"]
        ends.append((run, p["key"]))

    def key_at(x):
        return next((k for e, k in ends if x < e - 1e-9), ends[-1][1])
    for i in range(n):
        past = i >= 100
        j = i - 100 if past else i
        cx = box.x + (j // rows_ + 0.5) * pit + (c1 * pit + gap if past else 0.0)
        cy = gy + (j % rows_ + 0.5) * pit
        fill, ink = OVER_FILL[key_at(i + 0.5 if i + 0.5 < whole else whole - 1e-6)]
        cut = i == n - 1 and half_coins % 2 == 1
        if past:
            _ringed(sc, cx, cy, r, C["card"] if cut else fill, C["accent"], min(0.035, r * 0.25), role="coin")
            if cut:
                q = r - min(0.035, r * 0.25)
                sc.poly([(cx - q * math.sin(t * math.pi / 24), cy - q * math.cos(t * math.pi / 24)) for t in range(25)], fill, role="coin")
        else:
            sc.circle(cx, cy, r, fill, role="coin")
        if len(sign) == 1 and 2 * r >= ms.lh(SMALL) + 0.02 and not cut:
            put(sc, cx, cy - ms.lh(SMALL) / 2, sign, SMALL, bold=True, align="center", color=ink, role="coin")
    gw = c1 * pit
    by = gy + rows_ * pit + 0.05
    sc.text(box.x, by, gw, "what it takes in", SMALL, h=LINE, max_lines=1, align="center", color=C["muted"], role="note")
    bx = box.x + gw + gap
    bw = max(c2 * pit + 0.2, 1.3)
    sc.text(bx + c2 * pit / 2 - bw / 2, by, bw, beyond, SMALL, align="center", color=C["accent"], bold=True, role="note")          # under the middle of its coins, as the other is
    lx = max(bx + c2 * pit, bx + 1.25) + 0.4
    lw = box.right - lx
    z = next((q for q in (44.0, 40.0, 36.0, 32.0, 28.0) if _wide(said(total), q, head=True) <= lw * 0.62), 26.0)
    y = gy
    ch = ms.text_height([count], 15, lw, True)
    sc.text(lx, y, lw, count, 15, bold=True, role="part")
    sc.text(lx, y + ch, lw, said(total), z, h=ms.lh(z), max_lines=1, head=True, color=C["accent"], role="amount")
    y += ch + ms.lh(z)
    uh = ms.text_height([under], 13, lw)
    sc.text(lx, y, lw, under, 13, color=C["muted"], role="note")
    y += uh + 0.2
    step = min((box.bottom - y) / len(rs), 0.95)
    vw = max(_wide(said(p["cell"]), 22, head=True) for p in rs) + 0.05
    for p in rs:
        sc.line(lx, y, box.right, y, C["line2"], 0.75, role="rule")
        cy = y + step / 2
        sc.circle(lx + 0.1, cy, 0.1, OVER_FILL[p["key"]][0], role="key")
        got = fits(p["name"], lw - 0.34 - vw - 0.1, step, (14.0, 13.0, 12.0, SMALL), lines=2)
        if got is None:
            _short(sc, 0.5, step, "a cost's row")
            return sc
        nh = len(got[1]) * ms.lh(got[0])
        sc.text(lx + 0.34, cy - nh / 2, lw - 0.34 - vw - 0.1, p["name"], got[0], bold=True, role="part")
        sc.text(box.right - vw, cy - ms.lh(22) / 2, vw, said(p["cell"]), 22, h=ms.lh(22), max_lines=1, head=True, align="right", role="value")
        y += step
    sc.meta["coins"] = n
    return sc


# ---------- what the company is made of ----------
def parts_map(rows: list[dict], *, w: float, h: float, title: str = "", how: str = "", vid: str = "parts_map", lead: str = "", foot: str = "") -> Scene:
    """rows: [{"name", "cell", "rest": the filer's own "other"}]: a tile a business, as large as its part, the largest in orange; one too small for its
    words is named with its figure in the line under the map."""
    from .mix import _squarify
    sc, box = opened("parts_map", w, h, title, how, vid, lead)
    rs = sorted((r for r in rows if (val(r.get("cell")) or 0) > 0), key=lambda r: (bool(r.get("rest")), -val(r["cell"])))
    if not rs:
        return sc
    if narrow(w):
        return rows_only(sc, note(sc, box, foot), [(r["name"], said(r["cell"])) for r in rs])
    box = _foot(sc, box, foot)

    def laid(area: Box):
        out = []
        for r, t in zip(rs, _squarify([val(r["cell"]) for r in rs], area)):
            tw, rh = t.w - 0.3, t.h
            got = None
            for fz in (40.0, 34.0, 28.0, 24.0, 20.0, 17.0, 14.0):
                f = fits(r["name"], tw, rh - 0.2 - ms.lh(fz), HEADS, lines=3) if tw > 0.4 and rh > 0.6 and _wide(said(r["cell"]), fz, head=True) <= tw else None
                if f:
                    got = (fz, f)
                    break
            out.append((r, t, got))
        return out
    plan = laid(box)
    small = [r for r, _b, got in plan if not got]
    if small:
        line = "Also: " + ", ".join(f"{r['name']} {said(r['cell'])}" for r in small) + "."
        nh = ms.text_height([line], SMALL, box.w)
        plan = laid(Box(box.x, box.y, box.w, box.h - nh - 0.1))
        if [r["name"] for r, _b, got in plan if not got] != [r["name"] for r in small]:
            _short(sc, box.h + 0.4, box.h, "the tiles")
            return sc
        sc.text(box.x, box.bottom - nh, box.w, line, SMALL, color=C["muted"], role="note")
    k = 0
    for i, (r, b, got) in enumerate(plan):
        fill = C["rest"] if r.get("rest") else C["accent"] if i == 0 else RAMP[min(k, len(RAMP) - 1)]
        k += 0 if r.get("rest") or i == 0 else 1
        sc.rect(b.x + 0.02, b.y + 0.02, max(b.w - 0.04, 0.01), max(b.h - 0.04, 0.01), fill, radius=0.05, role="tile", tip=f"{r['name']}: {said(r['cell'])}")
        if got:
            fz, (nz, lines) = got
            ink = text_on(fill)
            sc.text(b.x + 0.15, b.y + 0.12, b.w - 0.3, r["name"], nz, bold=True, color=ink, role="part")
            sc.text(b.x + 0.15, b.y + 0.12 + len(lines) * ms.lh(nz), b.w - 0.3, said(r["cell"]), fz, h=ms.lh(fz), max_lines=1, head=True, color=ink, role="amount")
    return sc


KINDS = {"parts_map": parts_map, "coins_over": coins_over, "ground": ground, "tracks": tracks, "cash_flow": cash_flow, "towers": towers, "day_squares": day_squares, "seats": seats,
         "hundred_shares": hundred_shares, "dated_line": dated_line}
TEXT = BODY
