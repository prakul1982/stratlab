"""guide201 (owner, 19 Dec: "Drawn icons and simple illustrations of the steps ... make the deck more engaging and good looking", no photos):
a small library of line icons drawn in code, so a PDF, a PPTX and an SVG draw the same geometry with the scene's own primitives (lines,
filled polygons and circles: no raster image, no font glyph, never a brand's logo).

Each icon is drawn on a 24-unit grid (y down) from a few operations:
- ("p", [(x, y), ...]) an open line; ("z", [...]) a closed one;
- ("a", cx, cy, r, a0, a1) an arc, the angles in degrees (0 to the right, 90 down);
- ("o", cx, cy, r) a ring (one filled shape: the outer circle and the inner one the other way round);
- ("d", cx, cy, r) a filled dot.
Every line is one stroke width (STROKE units of the grid), its corners rounded by a dot, in one colour on a round disc of the deck palette.

The industry primer (AI) names an icon by its key from KEYS (and the prompt lists them); `resolve` maps a key, or one of its ALIASES, to a
drawn icon. A key outside both is drawn as a neutral dot (FALLBACK) and counted: `draw` returns False and records it in the scene's
meta["icon_fallbacks"], and the design gate (D21) counts the keys a document names that are not here."""
from __future__ import annotations

import math

from ..layout import tokens as tk

STROKE = 1.7               # the one stroke width, in grid units (about 1.5 pt on an icon 0.3 in across)
GLYPH = 0.56               # the drawing's side, as a share of its disc's diameter
FALLBACK = "dot"


def _arc_pts(cx, cy, r, a0, a1, step=12.0):
    n = max(3, int(abs(a1 - a0) / step))
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def _rot(pts, cx, cy, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in pts]


def _gear():
    pts = []
    for i in range(16):
        a = math.radians(i * 22.5 + 11.25)
        r = 9.5 if i % 2 == 0 else 7.0
        for d in (-6, 6):
            pts.append((12 + r * math.cos(a + math.radians(d)), 12 + r * math.sin(a + math.radians(d))))
    return [("z", pts), ("o", 12, 12, 3.2)]


def _heart():
    pts = []
    for i in range(33):
        t = 2 * math.pi * i / 32
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((12 + x * 0.55, 11 - y * 0.55))
    return [("p", pts)]


def _capsule(cx, cy, length, r, deg):
    half = length / 2 - r
    pts = _arc_pts(cx + half, cy, r, -90, 90) + _arc_pts(cx - half, cy, r, 90, 270)
    pts.append(pts[0])
    return [("p", _rot(pts, cx, cy, deg)), ("p", _rot([(cx, cy - r), (cx, cy + r)], cx, cy, deg))]


def _fan():
    ops = [("o", 12, 12, 9.6), ("d", 12, 12, 1.6)]
    blade = [(12, 12), (10.2, 7), (12, 4.6), (13.8, 7), (12, 12)]
    for d in (0, 120, 240):
        ops.append(("p", _rot(blade, 12, 12, d)))
    return ops


def _cloud(dy=0.0):
    return [("a", 7.5, 14.5 + dy, 3.5, 90, 270), ("a", 12, 12 + dy, 5, 200, 340), ("a", 16.5, 14.5 + dy, 3.5, 270, 450),
            ("p", [(7.5, 18 + dy), (16.5, 18 + dy)])]


def _ellipse(cx, cy, rx, ry, deg=0.0, n=28):
    pts = [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
    return _rot(pts, cx, cy, deg) if deg else pts


def _sun():
    ops = [("o", 12, 12, 4.6)]
    for i in range(8):
        a = math.radians(i * 45)
        ops.append(("p", [(12 + 7.2 * math.cos(a), 12 + 7.2 * math.sin(a)), (12 + 10 * math.cos(a), 12 + 10 * math.sin(a))]))
    return ops


def _gavel():
    head = _rot([(9.5, 7.5), (18.5, 7.5), (18.5, 12.5), (9.5, 12.5)], 14, 10, -45)
    return [("z", head), ("p", [(12.2, 13.8), (4, 22)]), ("p", [(12, 21.5), (21, 21.5)])]


ICONS: dict[str, list] = {
    "dot": [("d", 12, 12, 3.2)],
    "factory": [("z", [(3, 21), (3, 12), (8, 9), (8, 12), (13, 9), (13, 12), (16.5, 12), (16.5, 3.5), (20, 3.5), (20, 21)]),
                ("p", [(6, 16.5), (8.5, 16.5)]), ("p", [(11, 16.5), (13.5, 16.5)])],
    "kiln": [("z", [(3, 7.5), (21, 11.5), (20, 15.5), (2, 11.5)]), ("p", [(7.5, 13), (7.5, 20)]), ("p", [(15.5, 14.8), (15.5, 20)]),
             ("p", [(2, 20), (22, 20)]), ("p", [(21.5, 9), (22.5, 6)])],
    "mine": [("p", [(4, 9.5), (8.5, 5.8), (14, 4.6), (20, 6)]), ("p", [(11.5, 5.2), (17, 21)])],
    "rock": [("z", [(2.5, 19.5), (5.5, 11), (11, 7.5), (17, 9), (21.5, 19.5)]), ("p", [(11, 7.5), (12.5, 13.5), (9.5, 19.5)]),
             ("p", [(12.5, 13.5), (17.5, 14)])],
    "truck": [("z", [(2, 6), (14, 6), (14, 17), (2, 17)]), ("z", [(14, 10), (18, 10), (21.5, 13.5), (21.5, 17), (14, 17)]),
              ("o", 6.5, 18.5, 2.2), ("o", 17.5, 18.5, 2.2)],
    "mixer": [("p", _ellipse(8.5, 11.5, 6.5, 4, -18)), ("z", [(15, 10), (19, 10), (22, 14), (22, 18), (15, 18)]),
              ("p", [(2, 18), (15, 18)]), ("o", 5.5, 19.5, 1.8), ("o", 18.5, 19.5, 1.8)],
    "ship": [("z", [(2, 14), (22, 14), (19, 20), (5, 20)]), ("z", [(7, 14), (7, 9), (14, 9), (14, 14)]), ("p", [(10.5, 9), (10.5, 4)])],
    "plane": [("z", [(12, 2), (13.5, 4), (13.5, 9), (21, 13.5), (21, 15.5), (13.5, 13.5), (13.5, 18), (16, 20), (16, 21.5), (12, 20.5),
                     (8, 21.5), (8, 20), (10.5, 18), (10.5, 13.5), (3, 15.5), (3, 13.5), (10.5, 9), (10.5, 4)])],
    "train": [("z", [(5, 3), (19, 3), (19, 17), (5, 17)]), ("z", [(7.5, 6), (16.5, 6), (16.5, 11), (7.5, 11)]), ("d", 8.5, 14, 1.1),
              ("d", 15.5, 14, 1.1), ("p", [(7.5, 17), (4.5, 21.5)]), ("p", [(16.5, 17), (19.5, 21.5)])],
    "warehouse": [("z", [(2, 21), (2, 9), (12, 3), (22, 9), (22, 21)]), ("z", [(7, 21), (7, 13), (17, 13), (17, 21)]),
                  ("p", [(7, 16.5), (17, 16.5)])],
    "shop": [("z", [(3, 4), (21, 4), (22.5, 9.5), (1.5, 9.5)]), ("p", [(4, 9.5), (4, 21), (20, 21), (20, 9.5)]),
             ("z", [(10, 21), (10, 14), (14, 14), (14, 21)])],
    "house": [("p", [(2.5, 11.5), (12, 3), (21.5, 11.5)]), ("p", [(5, 9.5), (5, 21), (19, 21), (19, 9.5)]),
              ("z", [(10, 21), (10, 15), (14, 15), (14, 21)])],
    "building": [("z", [(5, 21), (5, 3), (15, 3), (15, 21)]), ("p", [(15, 9), (20, 9), (20, 21)]), ("p", [(8, 7), (12, 7)]),
                 ("p", [(8, 11), (12, 11)]), ("p", [(8, 15), (12, 15)]), ("p", [(2.5, 21), (21.5, 21)])],
    "helmet": [("a", 12, 15.5, 8, 180, 360), ("p", [(2, 15.5), (22, 15.5)]), ("p", [(10, 8), (10, 12.5)]), ("p", [(14, 8), (14, 12.5)]),
               ("p", [(4, 15.5), (4, 18), (20, 18), (20, 15.5)])],
    "hospital": [("z", [(4, 21), (4, 5), (20, 5), (20, 21)]), ("p", [(12, 8.5), (12, 16.5)]), ("p", [(8, 12.5), (16, 12.5)])],
    "bank": [("z", [(2.5, 8.5), (12, 3), (21.5, 8.5)]), ("p", [(5.5, 11), (5.5, 18)]), ("p", [(10, 11), (10, 18)]), ("p", [(14, 11), (14, 18)]),
             ("p", [(18.5, 11), (18.5, 18)]), ("p", [(3, 20.5), (21, 20.5)])],
    "government": [("z", [(3, 21), (3, 12.5), (21, 12.5), (21, 21)]), ("a", 12, 12.5, 5, 180, 360), ("p", [(12, 7.5), (12, 2.5)]),
                   ("z", [(12, 2.5), (16, 4), (12, 5.5)]), ("p", [(7, 15), (7, 19)]), ("p", [(12, 15), (12, 19)]), ("p", [(17, 15), (17, 19)])],
    "phone": [("z", [(7, 2), (17, 2), (17, 22), (7, 22)]), ("p", [(10.5, 19), (13.5, 19)]), ("p", [(7, 5), (17, 5)])],
    "tower": [("p", [(12, 10), (7, 22)]), ("p", [(12, 10), (17, 22)]), ("p", [(9.2, 16.5), (14.8, 16.5)]), ("d", 12, 8.5, 1.6),
              ("a", 12, 8.5, 4, 140, 220), ("a", 12, 8.5, 4, -40, 40), ("a", 12, 8.5, 7.5, 145, 215), ("a", 12, 8.5, 7.5, -35, 35)],
    "signal": [("a", 12, 19, 4.5, 225, 315), ("a", 12, 19, 9, 225, 315), ("a", 12, 19, 13.5, 232, 308), ("d", 12, 19, 1.6)],
    "plug": [("z", [(6, 8), (18, 8), (18, 12), (14, 16), (10, 16), (6, 12)]), ("p", [(9.5, 3), (9.5, 8)]), ("p", [(14.5, 3), (14.5, 8)]),
             ("p", [(12, 16), (12, 22)])],
    "bolt": [("z", [(13.5, 2), (5, 13.5), (11, 13.5), (10, 22), (19, 10), (13, 10)])],
    "sun": _sun(),
    "wind": [("p", [(12, 11), (12, 22)]), ("p", [(12, 11), (12, 2)]), ("p", [(12, 11), (19.8, 15.5)]), ("p", [(12, 11), (4.2, 15.5)]),
             ("d", 12, 11, 1.6), ("p", [(8, 22), (16, 22)])],
    "drop": [("a", 12, 15, 6, -30, 210), ("p", [(6.8, 12), (12, 3), (17.2, 12)])],
    "fuel": [("z", [(4, 21), (4, 4), (13, 4), (13, 21)]), ("z", [(6, 6.5), (11, 6.5), (11, 10.5), (6, 10.5)]),
             ("p", [(13, 8), (16.5, 8), (19, 10.5), (19, 17), (17.5, 19), (16, 17.5)]), ("p", [(2, 21), (15, 21)])],
    "pipe": [("p", [(2, 9), (22, 9)]), ("p", [(2, 15), (22, 15)]), ("z", [(8.5, 7), (11, 7), (11, 17), (8.5, 17)]),
             ("p", [(16, 9), (16, 4.5)]), ("p", [(13.5, 4.5), (18.5, 4.5)])],
    "gear": _gear(),
    "chip": [("z", [(7, 7), (17, 7), (17, 17), (7, 17)]), ("z", [(10, 10), (14, 10), (14, 14), (10, 14)])]
            + [("p", [(x, 7), (x, 4)]) for x in (9.5, 12, 14.5)] + [("p", [(x, 17), (x, 20)]) for x in (9.5, 12, 14.5)]
            + [("p", [(7, y), (4, y)]) for y in (9.5, 12, 14.5)] + [("p", [(17, y), (20, y)]) for y in (9.5, 12, 14.5)],
    "pill": _capsule(12, 12, 19, 4.6, -45),
    "flask": [("p", [(9, 3), (15, 3)]), ("z", [(10, 3), (10, 9.5), (4, 20.5), (20, 20.5), (14, 9.5), (14, 3)]), ("p", [(7, 15), (17, 15)])],
    "car": [("z", [(2, 16.5), (2, 12.5), (5, 11.5), (8, 6.5), (16, 6.5), (19, 11.5), (22, 12.5), (22, 16.5)]), ("o", 7, 17, 2.3),
            ("o", 17, 17, 2.3), ("p", [(8.5, 11.5), (15.5, 11.5)])],
    "bike": [("o", 5.5, 16, 3.8), ("o", 18.5, 16, 3.8), ("p", [(5.5, 16), (9.5, 9.5), (15, 9.5), (18.5, 16)]),
             ("p", [(9.5, 9.5), (12, 16), (15, 9.5)]), ("p", [(15, 9.5), (16, 5.5), (19, 5.5)])],
    "rupee": [("p", [(7, 4), (17.5, 4)]), ("p", [(7, 8.5), (17.5, 8.5)]),
              ("p", [(7, 4), (11.5, 4), (14.5, 5.6), (15.2, 8.5), (14, 11), (11, 12.6), (7.5, 12.6), (16, 21)])],
    "dollar": [("p", [(16, 6.5), (14, 5), (10, 5), (8, 6.5), (8, 9), (10, 11), (14, 12.5), (16, 14.5), (16, 17), (14, 19), (10, 19),
                      (8, 17.5)]), ("p", [(12, 2.5), (12, 21.5)])],
    "coins": [("o", 9, 15, 5.8), ("a", 15, 9, 5.8, 165, 445)],
    "chart": [("p", [(3, 3), (3, 21), (21, 21)]), ("p", [(6.5, 16), (10, 11.5), (14, 14), (19.5, 6.5)]), ("p", [(16, 6.3), (19.5, 6.3),
                                                                                                             (19.7, 9.8)])],
    "bars": [("p", [(3, 21), (21, 21)]), ("z", [(5, 21), (5, 13), (9, 13), (9, 21)]), ("z", [(10, 21), (10, 8), (14, 8), (14, 21)]),
             ("z", [(15, 21), (15, 4), (19, 4), (19, 21)])],
    "pie": [("o", 12, 12, 9), ("p", [(12, 12), (12, 3)]), ("p", [(12, 12), (19.8, 16.5)])],
    "person": [("o", 12, 7, 4), ("a", 12, 21.5, 8, 180, 360)],
    "people": [("o", 8.5, 8, 3.2), ("a", 8.5, 20.5, 6, 180, 360), ("o", 16, 7, 3.2), ("a", 16, 19.5, 6, 200, 360)],
    "gavel": _gavel(),
    "scale": [("p", [(12, 3), (12, 20)]), ("p", [(7, 20.5), (17, 20.5)]), ("p", [(4, 7), (20, 7)]), ("p", [(4, 7), (1.5, 13)]),
              ("p", [(4, 7), (6.5, 13)]), ("a", 4, 13, 2.5, 0, 180), ("p", [(20, 7), (17.5, 13)]), ("p", [(20, 7), (22.5, 13)]),
              ("a", 20, 13, 2.5, 0, 180)],
    "shield": [("z", [(12, 2), (20, 5), (20, 11), (17, 17), (12, 21.5), (7, 17), (4, 11), (4, 5)]), ("p", [(8.5, 11.5), (11, 14), (15.5, 9)])],
    "document": [("z", [(5, 2), (15, 2), (19, 6), (19, 22), (5, 22)]), ("p", [(15, 2), (15, 6), (19, 6)]), ("p", [(8, 11), (16, 11)]),
                 ("p", [(8, 15), (16, 15)]), ("p", [(8, 19), (13, 19)])],
    "card": [("z", [(2, 6), (22, 6), (22, 18), (2, 18)]), ("p", [(2, 10), (22, 10)]), ("p", [(5, 14.5), (10, 14.5)])],
    "cart": [("p", [(2, 4), (5, 4), (8, 16), (19, 16), (21, 7), (6, 7)]), ("o", 9, 19.5, 1.7), ("o", 18, 19.5, 1.7)],
    "box": [("z", [(3, 7.5), (12, 3), (21, 7.5), (21, 17), (12, 21.5), (3, 17)]), ("p", [(3, 7.5), (12, 12.5), (21, 7.5)]),
            ("p", [(12, 12.5), (12, 21.5)])],
    "bag": [("p", [(8, 3), (16, 3)]), ("z", [(8.5, 6), (15.5, 6), (19, 12), (18, 21), (6, 21), (5, 12)]), ("p", [(9, 3), (8.5, 6)]),
            ("p", [(15, 3), (15.5, 6)]), ("p", [(8, 14), (16, 14)])],
    "crane": [("p", [(6, 22), (6, 3)]), ("p", [(9, 22), (9, 5)]), ("p", [(3, 5), (22, 5)]), ("p", [(6, 9), (9, 12)]), ("p", [(9, 12), (6, 15)]),
              ("p", [(19, 5), (19, 12)]), ("z", [(16.5, 12), (21.5, 12), (21.5, 15.5), (16.5, 15.5)]), ("p", [(3, 22), (12, 22)])],
    "wrench": [("p", [(4, 20.5), (12.5, 12)]), ("a", 15.8, 8.2, 4.8, 150, 420), ("d", 4.5, 20, 1.2)],
    "bricks": [("z", [(3, 5), (21, 5), (21, 19), (3, 19)]), ("p", [(3, 9.7), (21, 9.7)]), ("p", [(3, 14.3), (21, 14.3)]),
               ("p", [(12, 5), (12, 9.7)]), ("p", [(7.5, 9.7), (7.5, 14.3)]), ("p", [(16.5, 9.7), (16.5, 14.3)]), ("p", [(12, 14.3), (12, 19)])],
    "road": [("p", [(8, 3), (3, 21)]), ("p", [(16, 3), (21, 21)]), ("p", [(12, 4), (12, 7)]), ("p", [(12, 10.5), (12, 13.5)]),
             ("p", [(12, 17), (12, 21)])],
    "leaf": [("a", 17, 17, 12, 180, 270), ("a", 5, 5, 12, 0, 90), ("p", [(3.5, 20.5), (14, 10)])],
    "crop": [("p", [(12, 22), (12, 4)])] + [("p", [(12, y), (8, y - 3.5)]) for y in (9, 13.5, 18)]
            + [("p", [(12, y), (16, y - 3.5)]) for y in (9, 13.5, 18)],
    "flame": [("p", [(12, 2), (16, 7.5), (18, 12.5), (17.5, 17), (14.5, 21), (9.5, 21), (6.5, 17.5), (6, 13.5), (8, 9.5), (10, 12),
                     (11, 7), (12, 2)])],
    "thermometer": [("o", 12, 17.5, 3.6), ("p", [(10, 14.7), (10, 4.5)]), ("p", [(14, 14.7), (14, 4.5)]), ("a", 12, 4.5, 2, 180, 360),
                    ("d", 12, 17.5, 1.8), ("p", [(12, 15), (12, 8.5)])],
    "snow": [("p", [(12, 2), (12, 22)]), ("p", [(3.3, 7), (20.7, 17)]), ("p", [(3.3, 17), (20.7, 7)]), ("p", [(9.5, 3.5), (12, 6), (14.5, 3.5)]),
             ("p", [(9.5, 20.5), (12, 18), (14.5, 20.5)])],
    "fan": _fan(),
    "ac": [("z", [(2, 5), (22, 5), (22, 13), (2, 13)]), ("p", [(5, 10.5), (19, 10.5)]), ("d", 18.5, 7.6, 0.9), ("p", [(7, 16), (6, 20)]),
           ("p", [(12, 16), (12, 20)]), ("p", [(17, 16), (18, 20)])],
    "coil": [("p", [(3, 4), (21, 4), (21, 8.5), (3, 8.5), (3, 13), (21, 13), (21, 17.5), (3, 17.5), (3, 21)])],
    "compressor": [("a", 12, 9, 6, 180, 360), ("p", [(6, 9), (6, 19)]), ("p", [(18, 9), (18, 19)]), ("p", [(4.5, 19), (19.5, 19)]),
                   ("p", [(18, 12), (22, 12)]), ("p", [(12, 3), (12, 1)]), ("p", [(8, 21.5), (8, 19)]), ("p", [(16, 21.5), (16, 19)])],
    "monitor": [("z", [(2, 4), (22, 4), (22, 16), (2, 16)]), ("p", [(12, 16), (12, 20)]), ("p", [(8, 20), (16, 20)])],
    "server": [("z", [(4, 3), (20, 3), (20, 9), (4, 9)]), ("z", [(4, 9), (20, 9), (20, 15), (4, 15)]), ("z", [(4, 15), (20, 15), (20, 21), (4, 21)]),
               ("d", 7, 6, 0.9), ("d", 7, 12, 0.9), ("d", 7, 18, 0.9)],
    "cloud": _cloud(),
    "rain": _cloud(-3) + [("p", [(8.5, 18), (7.5, 21.5)]), ("p", [(12.5, 18), (11.5, 21.5)]), ("p", [(16.5, 18), (15.5, 21.5)])],
    "code": [("p", [(8, 6), (3, 12), (8, 18)]), ("p", [(16, 6), (21, 12), (16, 18)]), ("p", [(14, 4), (10, 20)])],
    "lock": [("z", [(5, 11), (19, 11), (19, 21), (5, 21)]), ("a", 12, 7.5, 4.5, 180, 360), ("p", [(7.5, 7.5), (7.5, 11)]),
             ("p", [(16.5, 7.5), (16.5, 11)]), ("d", 12, 15.5, 1.3)],
    "globe": [("o", 12, 12, 9.3), ("p", [(2.7, 12), (21.3, 12)]), ("p", _ellipse(12, 12, 4, 9.3))],
    "calendar": [("z", [(3, 5), (21, 5), (21, 21), (3, 21)]), ("p", [(3, 9.5), (21, 9.5)]), ("p", [(8, 3), (8, 7)]), ("p", [(16, 3), (16, 7)]),
                 ("d", 8, 13.5, 1), ("d", 12, 13.5, 1), ("d", 16, 13.5, 1), ("d", 8, 17.5, 1), ("d", 12, 17.5, 1)],
    "clock": [("o", 12, 12, 9.3), ("p", [(12, 6), (12, 12), (16, 14.5)])],
    "bed": [("p", [(2, 6), (2, 20)]), ("p", [(2, 16), (22, 16)]), ("p", [(22, 11.5), (22, 20)]), ("p", [(9.5, 11.5), (22, 11.5)]),
            ("z", [(4, 10), (8, 10), (8, 13.5), (4, 13.5)])],
    "stethoscope": [("p", [(7, 3), (7, 8)]), ("p", [(17, 3), (17, 8)]), ("a", 12, 8, 5, 0, 180), ("p", [(12, 13), (12, 16)]), ("o", 12, 18.6, 2.6)],
    "heart": _heart(),
    "tag": [("z", [(3, 3), (11, 3), (21, 13), (13, 21), (3, 11)]), ("d", 7.5, 7.5, 1.4)],
    "percent": [("p", [(18, 4.5), (6, 19.5)]), ("o", 7.5, 7, 2.6), ("o", 16.5, 17, 2.6)],
    "ingot": [("z", [(3, 17.5), (6, 9), (18, 9), (21, 17.5)]), ("p", [(6, 9), (8, 5.5), (16, 5.5), (18, 9)])],
    "shirt": [("z", [(8, 3), (3.5, 6), (2, 11), (6, 12), (6, 21), (18, 21), (18, 12), (22, 11), (20.5, 6), (16, 3), (14, 5), (10, 5)])],
    "battery": [("z", [(3, 7), (19, 7), (19, 17), (3, 17)]), ("z", [(19, 10), (21.5, 10), (21.5, 14), (19, 14)]), ("p", [(6.5, 10), (6.5, 14)]),
                ("p", [(10, 10), (10, 14)])],
    "meter": [("a", 12, 15, 8.5, 180, 360), ("p", [(3.5, 15), (20.5, 15)]), ("p", [(12, 15), (16.5, 9)]), ("d", 12, 15, 1.2),
              ("p", [(6, 19.5), (18, 19.5)])],
    "pole": [("p", [(12, 3), (12, 22)]), ("p", [(5, 6), (19, 6)]), ("p", [(6.5, 10.5), (17.5, 10.5)]), ("d", 5.5, 7.5, 1), ("d", 18.5, 7.5, 1),
             ("p", [(8, 22), (16, 22)])],
    "book": [("z", [(2.5, 5), (11, 6.5), (11, 21), (2.5, 19.5)]), ("z", [(21.5, 5), (13, 6.5), (13, 21), (21.5, 19.5)])],
    "question": [("a", 12, 8.5, 4.6, 180, 405), ("p", [(15.2, 11.8), (12, 13.6), (12, 16.2)]), ("d", 12, 20, 1.4)],
    "bulb": [("a", 12, 9.5, 6.5, 140, 400), ("p", [(7, 13.7), (9, 17)]), ("p", [(17, 13.7), (15, 17)]), ("p", [(9, 17), (15, 17)]),
             ("p", [(9.5, 20.3), (14.5, 20.3)])],
    "scissors": [("o", 6.5, 17, 3), ("o", 17.5, 17, 3), ("p", [(8.5, 14.8), (18, 3)]), ("p", [(15.5, 14.8), (6, 3)])],
    "spoon": [("p", _ellipse(12, 7, 3.6, 4.8)), ("p", [(12, 11.8), (12, 22)])],
    "bottle": [("z", [(10, 2.5), (14, 2.5), (14, 6.5), (17, 10), (17, 21.5), (7, 21.5), (7, 10), (10, 6.5)]), ("p", [(7, 14), (17, 14)])],
    "tv": [("z", [(2, 6), (22, 6), (22, 18), (2, 18)]), ("p", [(8, 2), (12, 6), (16, 2)]), ("p", [(7, 21), (17, 21)])],
    "film": [("z", [(3, 4), (21, 4), (21, 20), (3, 20)]), ("p", [(7, 4), (7, 20)]), ("p", [(17, 4), (17, 20)]), ("p", [(3, 12), (7, 12)]),
             ("p", [(17, 12), (21, 12)])],
    "fork": [("p", [(12, 11), (12, 22)]), ("p", [(8, 3), (8, 9), (16, 9), (16, 3)]), ("p", [(12, 3), (12, 9)])],
    "tractor": [("o", 7, 16, 4.5), ("o", 18.5, 18, 2.6), ("p", [(11.5, 16), (16, 16)]), ("z", [(5, 11.5), (9, 4.5), (14, 4.5), (14, 11.5)]),
                ("p", [(14, 9), (20, 9), (21, 15.5)]), ("p", [(18, 9), (18, 5)])],
}
ICONS["dot"] = [("d", 12, 12, 3.2)]

ALIASES = {
    "quarry": "mine", "mining": "mine", "pickaxe": "mine", "limestone": "rock", "coal": "rock", "ore": "rock", "mineral": "rock",
    "logistics": "truck", "delivery": "truck", "transport": "truck", "freight": "truck", "lorry": "truck", "ready-mix": "mixer",
    "port": "ship", "shipping": "ship", "import": "ship", "airline": "plane", "airport": "plane", "flight": "plane", "rail": "train",
    "railway": "train", "storage": "warehouse", "depot": "warehouse", "store": "shop", "dealer": "shop", "retail": "shop",
    "retailer": "shop", "distributor": "warehouse", "home": "house", "household": "house", "households": "house", "family": "house",
    "office": "building", "city": "building", "real estate": "building", "construction": "crane", "builder": "helmet",
    "contractor": "helmet", "worker": "helmet", "clinic": "hospital", "health": "hospital", "lender": "bank", "deposit": "bank",
    "state": "government", "regulator": "government", "law": "gavel", "court": "gavel", "rule": "gavel", "justice": "scale",
    "mobile": "phone", "smartphone": "phone", "app": "phone", "telecom": "tower", "antenna": "tower", "network": "signal",
    "wifi": "signal", "internet": "signal", "broadband": "signal", "electricity": "bolt", "power": "bolt", "energy": "bolt",
    "solar": "sun", "summer": "sun", "heat": "sun", "turbine": "wind", "water": "drop", "oil": "drop", "petrol": "fuel",
    "diesel": "fuel", "gas": "flame", "fire": "flame", "furnace": "flame", "pipeline": "pipe", "machine": "gear", "engine": "gear",
    "motor": "gear", "machinery": "gear", "semiconductor": "chip", "electronics": "chip", "medicine": "pill", "drug": "pill",
    "lab": "flask", "chemical": "flask", "chemicals": "flask", "research": "flask", "vehicle": "car", "auto": "car", "two-wheeler": "bike",
    "scooter": "bike", "money": "rupee", "cash": "rupee", "price": "tag", "payment": "card", "loan": "coins", "fee": "coins",
    "interest": "percent", "tax": "percent", "rate": "percent", "margin": "percent", "growth": "chart", "trend": "chart",
    "demand": "chart", "share": "pie", "market share": "pie", "volume": "bars", "capacity": "factory", "plant": "factory",
    "manufacturing": "factory", "maker": "factory", "industry": "factory", "company": "factory", "user": "person", "customer": "person",
    "buyer": "person", "consumer": "person", "patient": "bed", "doctor": "stethoscope", "staff": "people", "workers": "people",
    "employees": "people", "labour": "people", "insurance": "shield", "quality": "shield", "safety": "shield", "standard": "shield",
    "contract": "document", "licence": "document", "license": "document", "policy": "document", "invoice": "document",
    "subscription": "calendar", "season": "calendar", "monsoon": "rain", "weather": "rain", "cooling": "snow", "cold": "snow",
    "air conditioner": "ac", "condenser": "coil", "evaporator": "coil", "assembly": "wrench", "install": "wrench",
    "installation": "wrench", "service": "wrench", "repair": "wrench", "tools": "wrench", "cement": "bag", "sack": "bag",
    "package": "box", "parcel": "box", "goods": "box", "parts": "gear", "components": "chip", "steel": "ingot", "metal": "ingot",
    "aluminium": "ingot", "copper": "ingot", "textile": "shirt", "clothing": "shirt", "apparel": "shirt", "fabric": "shirt",
    "cell": "battery", "ev": "battery", "grid": "pole", "transmission": "pole", "meter reading": "meter", "gauge": "meter",
    "software": "code", "data centre": "server", "data center": "server", "datacenter": "server", "data": "server",
    "computer": "monitor", "screen": "monitor", "security": "lock", "export": "globe", "world": "globe", "global": "globe",
    "time": "clock", "wait": "clock", "farm": "crop", "agriculture": "crop", "grain": "crop", "food": "fork", "restaurant": "fork",
    "fmcg": "bottle", "beverage": "bottle", "drink": "bottle", "media": "film", "cinema": "film", "broadcast": "tv",
    "television": "tv", "idea": "bulb", "word": "book", "glossary": "book", "learn": "book", "careful": "question", "cut": "scissors",
    "brick": "bricks", "wall": "bricks", "highway": "road", "infrastructure": "road", "green": "leaf", "environment": "leaf",
    "ac unit": "ac", "hvac": "fan", "ventilation": "fan", "duct": "pipe", "temperature": "thermometer", "kitchen": "spoon",
    "cart": "cart", "shopping": "cart", "ecommerce": "cart", "e-commerce": "cart", "hotel": "bed", "tourism": "plane",
}

KEYS = tuple(k for k in ICONS if k != FALLBACK)          # the keys the primer may name (the prompt lists them)


def resolve(key) -> str | None:
    """The drawn icon a key names (its own, or an alias's), else None."""
    k = str(key or "").strip().lower().replace("_", " ")
    if not k:
        return None
    if k in ICONS and k != FALLBACK:
        return k
    if k in ALIASES:
        return ALIASES[k]
    k2 = k.replace(" ", "-")
    return ALIASES.get(k2) or (k2 if k2 in ICONS and k2 != FALLBACK else None)


def known(key) -> bool:
    return resolve(key) is not None


def draw(sc, key, cx: float, cy: float, d: float, *, disc: str | None = None, ink: str | None = None, role: str = "icon") -> bool:
    """The icon `key` on a round disc `d` inches across, centred on (cx, cy); a neutral dot where the key names no drawn icon (counted in
    sc.meta["icon_fallbacks"]). Returns whether the key named one."""
    disc = tk.C["accent_soft"] if disc is None else disc
    ink = ink or tk.C["accent"]
    name = resolve(key)
    if name is None:
        sc.meta.setdefault("icon_fallbacks", []).append(str(key or ""))
    if disc:
        sc.circle(cx, cy, d / 2, disc, role=role + "_disc")
    s = d * GLYPH
    u = s / 24.0
    x0, y0 = cx - s / 2, cy - s / 2
    sw = STROKE * u * 72.0                 # points
    rr = STROKE * u / 2                    # a joint's dot, inches

    def P(x, y):
        return (x0 + x * u, y0 + y * u)

    def stroke(pts, closed=False, joints=True):
        pts = [P(x, y) for x, y in pts]
        if closed:
            pts = pts + [pts[0]]
        for (a, b), (c, e) in zip(pts, pts[1:]):
            sc.line(a, b, c, e, ink, sw, role=role)
        if joints:
            for x, y in (pts[:-1] if closed else pts):
                sc.circle(x, y, rr, ink, role=role)
    for op in ICONS[name or FALLBACK]:
        t = op[0]
        if t in ("p", "z"):
            stroke(op[1], closed=t == "z")
        elif t == "a":
            pts = _arc_pts(*op[1:])
            stroke(pts, joints=False)
            for x, y in (pts[0], pts[-1]):
                q = P(x, y)
                sc.circle(q[0], q[1], rr, ink, role=role)
        elif t == "o":
            _, ox, oy, r = op
            outer = [P(x, y) for x, y in _arc_pts(ox, oy, r + STROKE / 2, 0, 360, 15)]
            inner = [P(x, y) for x, y in _arc_pts(ox, oy, max(0.1, r - STROKE / 2), 360, 0, 15)]
            sc.poly(outer + inner, ink, role=role)
        elif t == "d":
            _, ox, oy, r = op
            q = P(ox, oy)
            sc.circle(q[0], q[1], r * u, ink, role=role)
    return name is not None
