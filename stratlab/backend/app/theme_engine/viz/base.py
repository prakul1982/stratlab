"""What every visual shares: the frame (title, the one-line "how to read", the plot box), axis ticks (v1 deck.py nice_ticks), zero-based
scales, and label placement that tries each candidate position in turn, draws a leader line when a label moves off its mark, and reports
a collision only when no candidate is free."""
from __future__ import annotations

import math
from dataclasses import dataclass

from ..layout import measure as ms
from ..layout import tokens as tk
from ..layout.grid import Box
from ..layout.scene import Dropped, Scene

HOW = tk.SMALL


def nice_ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    """Round axis ticks from lo to hi (about n of them)."""
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = math.floor(lo / step + 1e-9) * step
    out, t = [], start
    while len(out) < 12:
        out.append(round(t, 10))
        if t >= hi - 1e-9:
            break
        t += step
    return out


def zero_domain(values: list[float]) -> tuple[float, float]:
    """A bar scale's domain: always includes zero (bars start at zero), never empty."""
    lo, hi = min([0.0] + list(values)), max([0.0] + list(values))
    if hi - lo < 1e-12:
        hi = lo + 1.0
    return lo, hi


def fmt(v: float | None, unit: str = "", dp: int = 1) -> str:
    """A display number with a fixed precision (the docs formatter supplies display strings; this is only the visuals' fallback)."""
    if v is None:
        return "n.a."
    s = f"{v:,.{dp}f}"
    return f"{s}{unit}" if unit in ("%", "x") else f"{s} {unit}".strip()


def frame(kind: str, w: float, h: float, title: str = "", how: str = "", vid: str = "") -> tuple[Scene, Box]:
    """A visual's scene with its title on top and its "how to read" line at the bottom; the plot box between them."""
    sc = Scene(w, h, kind=kind, id=vid or kind, title=title, how_to_read=how)
    top, bottom = 0.0, h
    if title:
        t = sc.text(0, 0, w, title, tk.BODY, bold=True, max_lines=2, color=tk.C["ink2"], role="title")
        top = t.need_h() + tk.S2
    if how:
        lines = ms.wrap(how, HOW, w)
        hh = len(lines) * ms.lh(HOW)
        sc.text(0, h - hh, w, how, HOW, max_lines=1, color=tk.C["muted"], role="how")
        bottom = h - hh - tk.S2
    else:
        sc.overflow.append(f"{sc.id}: no 'how to read' line")
    return sc, Box(0, top, w, max(0.0, bottom - top))


def drop(sc: Scene, member: str, why: str) -> None:
    sc.dropped.append(Dropped(member, why))


@dataclass
class Label:
    text: str
    size: float
    anchor: tuple[float, float]                 # the mark the label belongs to
    candidates: list[tuple[float, float, str]]  # (x, y-top, align) positions to try, nearest first
    color: str = tk.C["ink2"]
    bold: bool = False
    role: str = "label"
    group: str = ""


def place_labels(sc: Scene, labels: list[Label], obstacles: list[Box] | None = None, area: Box | None = None) -> None:
    """Each label at its first candidate position free of the labels already placed (in this call, and the scene's value labels), the
    obstacles and the area's edges; a leader line
    from its mark when it is not at its first position; a collision reported when none is free (drawn at its first position)."""
    from ..layout.scene import Text
    placed: list[Box] = list(obstacles or []) + [it.ink() for it in sc.items if isinstance(it, Text) and it.role in ("value", "label")]
    area = area or Box(0, 0, sc.w, sc.h)
    for lb in labels:
        w = ms.width(lb.text, lb.size, lb.bold)
        h = ms.lh(lb.size)

        def box(c):
            x, y, al = c
            x0 = x if al == "left" else x - w if al == "right" else x - w / 2
            return Box(x0, y, w, h)

        choice = None
        for k, c in enumerate(lb.candidates):
            b = box(c)
            if area.contains(b) and not any(b.overlaps(p) for p in placed):
                choice = (k, c, b)
                break
        if choice is None:
            c = lb.candidates[0]
            choice = (0, c, box(c))
            sc.collisions.append(f"'{lb.text}' has no free place")
        k, c, b = choice
        placed.append(b)
        if k > 0:
            ax, ay = lb.anchor
            tx = min(max(ax, b.x), b.right)
            ty = b.y if ay < b.y else b.bottom if ay > b.bottom else ay
            sc.line(ax, ay, tx, ty, tk.C["muted"], 0.5, role="leader")
        sc.text(b.x, b.y, w + 0.002, lb.text, lb.size, h=h, color=lb.color, bold=lb.bold, role=lb.role, group=lb.group)
