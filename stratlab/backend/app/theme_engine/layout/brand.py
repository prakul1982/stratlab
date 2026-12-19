"""ui197 (the owner: "why you fucked up the design the previous ones had good design"): the StratLab mark and the cover of the v1 decks
(app/deck.py), drawn into scenes so the PDF, the PPTX and the SVG draw the same shapes.

The mark is frontend/src/lib/brand.ts's MARK (the same paths as app/deck.py MARK_PATHS), its curves flattened to short lines, which every
renderer fills as polygons."""
from __future__ import annotations

import re
from functools import lru_cache

MARK_BOX = (254, 174, 156, 382)
MARK_PATHS = {
    "ribbon": "M266,308C268,322 300,338 330,352C370,372 400,392 404,418C408,432 394,448 390,460C390,440 360,416 320,396C285,378 262,362 257,343C254,330 258,316 266,308Z",
    "green": "M345,252C310,268 266,290 266,308C268,322 300,338 330,352C370,372 400,392 404,418V234Q404,230 400,230H361Q357,230 357,234V348L345,342Z",
    "red": "M257,343C262,362 285,378 320,396C362,416 391,436 390,460C390,480 350,510 316,530V405L306,399V453Q306,457 302,457H261Q257,457 257,453Z",
}
MARK_WICKS = {"greenWick": (381, 177, 10, 56), "redWick": (277, 455, 11, 98)}
MARK_FILL = {"ribbon": "FFFFFF", "greenWick": "12C48A", "green": "0C8A5C", "redWick": "FF444B", "red": "E6333C"}


def _path(d: str) -> list[tuple[float, float]]:
    toks = re.findall(r"[MCVHQLZ]|-?\d+(?:\.\d+)?", d)
    pts: list[tuple[float, float]] = []
    i, cur, cmd = 0, (0.0, 0.0), None
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                continue
        n = [float(t) for t in toks[i:i + 6] if not t.isalpha()]
        if cmd in ("M", "L"):
            cur = (n[0], n[1])
            pts.append(cur)
            i += 2
        elif cmd == "H":
            cur = (n[0], cur[1])
            pts.append(cur)
            i += 1
        elif cmd == "V":
            cur = (cur[0], n[0])
            pts.append(cur)
            i += 1
        elif cmd == "C":
            p0, p1, p2, p3 = cur, (n[0], n[1]), (n[2], n[3]), (n[4], n[5])
            for k in range(1, 13):
                t = k / 12
                pts.append(tuple((1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * e
                                 for a, b, c, e in zip(p0, p1, p2, p3)))
            cur = p3
            i += 6
        elif cmd == "Q":
            p0, p1, p2 = cur, (n[0], n[1]), (n[2], n[3])
            for k in range(1, 5):
                t = k / 4
                pts.append(tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2)))
            cur = p2
            i += 4
        else:
            i += 1
    return pts


@lru_cache(maxsize=1)
def mark_polys() -> tuple[tuple[str, tuple[tuple[float, float], ...]], ...]:
    """The mark's shapes in its own units, in drawing order: (fill, points)."""
    out = []
    for key in ("ribbon", "greenWick", "green", "redWick", "red"):
        if key in MARK_WICKS:
            x, y, w, h = MARK_WICKS[key]
            out.append((MARK_FILL[key], ((x, y), (x + w, y), (x + w, y + h), (x, y + h))))
        else:
            out.append((MARK_FILL[key], tuple(_path(MARK_PATHS[key]))))
    return tuple(out)


def mark_width(h: float) -> float:
    return MARK_BOX[2] * h / MARK_BOX[3]


def mark(sc, x: float, y: float, h: float) -> None:
    """The mark `h` inches tall with its top left at (x, y)."""
    bx, by, _bw, bh = MARK_BOX
    k = h / bh
    for fill, pts in mark_polys():
        sc.poly([(x + (px - bx) * k, y + (py - by) * k) for px, py in pts], fill, role="brand")
