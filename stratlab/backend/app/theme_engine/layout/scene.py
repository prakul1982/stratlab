"""The Scene: one visual (or one page) as positioned primitives, in inches from the top left. PDF, PPTX and SVG draw the same scene
(render/canvas.py), so their geometry is identical by construction; text arrives already wrapped and measured, with each line's baseline
fixed here, so no renderer wraps or fits anything itself.

A scene also carries what the gates need: its one-line "how to read", the members it dropped (with reasons), the label collisions its
builder could not resolve, and any text that did not fit its box (`overflow`, an L1 finding; nothing is ever cut with an ellipsis)."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from typing import Any

from . import measure as ms
from . import tokens as tk
from .grid import Box


@dataclass
class Rect:
    x: float
    y: float
    w: float
    h: float
    fill: str | None = None
    stroke: str | None = None
    stroke_w: float = 0.75
    radius: float = 0.0
    role: str = ""                 # "bar", "tile", "cell", "cat:<i>", ...
    tip: str = ""                  # hover text on the web
    t: str = "rect"

    def box(self) -> Box:
        return Box(self.x, self.y, self.w, self.h)


@dataclass
class Line:
    x1: float
    y1: float
    x2: float
    y2: float
    color: str = tk.C["line2"]
    width: float = 0.75
    dash: list[float] | None = None
    role: str = ""                 # "axis", "grid", "leader", "arrow", "zero"
    t: str = "line"

    def box(self) -> Box:
        return Box(min(self.x1, self.x2), min(self.y1, self.y2), abs(self.x2 - self.x1), abs(self.y2 - self.y1))


@dataclass
class Poly:
    points: list[tuple[float, float]]
    fill: str
    role: str = ""
    t: str = "poly"

    def box(self) -> Box:
        xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
        return Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))


@dataclass
class Circle:
    cx: float
    cy: float
    r: float
    fill: str
    stroke: str | None = None
    role: str = ""
    tip: str = ""
    t: str = "circle"

    def box(self) -> Box:
        return Box(self.cx - self.r, self.cy - self.r, 2 * self.r, 2 * self.r)


@dataclass
class Text:
    """Lines of text in the box (x, y, w, h). Line i's baseline is y + (i + 1) x line height - 0.28 x size; its anchor is the box's left,
    middle or right (align). `widths` are the lines' measured widths, `role` says what it is for the gates ("number" never wraps, "name"
    takes at most 2 lines), `group` ties numbers that must share a precision (L7)."""
    x: float
    y: float
    w: float
    h: float
    lines: list[str]
    size: float = tk.BODY
    color: str = tk.C["ink"]
    bold: bool = False
    head: bool = False
    align: str = "left"
    role: str = "label"
    group: str = ""
    widths: list[float] = field(default_factory=list)
    t: str = "text"

    def __post_init__(self):
        if not self.widths:
            self.widths = [ms.width(ln, self.size, self.bold, self.head) for ln in self.lines]

    def baselines(self) -> list[float]:
        lh = ms.lh(self.size)
        return [self.y + (i + 1) * lh - self.size * 0.28 / 72.0 for i in range(len(self.lines))]

    def anchor_x(self) -> float:
        return self.x + {"left": 0.0, "center": self.w / 2, "right": self.w}.get(self.align, 0.0)

    def need_h(self) -> float:
        return len(self.lines) * ms.lh(self.size)

    def box(self) -> Box:
        return Box(self.x, self.y, self.w, self.h)

    def ink(self) -> Box:
        """The box the drawn lines cover (for collisions): their widest line, placed by the alignment."""
        lw = max(self.widths or [0.0])
        x0 = {"left": self.x, "center": self.x + (self.w - lw) / 2, "right": self.x + self.w - lw}.get(self.align, self.x)
        return Box(x0, self.y, lw, self.need_h())


@dataclass
class Group:
    x: float
    y: float
    scene: Scene
    t: str = "group"

    def box(self) -> Box:
        return Box(self.x, self.y, self.scene.w, self.scene.h)


@dataclass
class Dropped:
    member: str
    why: str


@dataclass
class Scene:
    w: float
    h: float
    kind: str = ""
    id: str = ""
    title: str = ""
    how_to_read: str = ""
    items: list = field(default_factory=list)
    dropped: list[Dropped] = field(default_factory=list)
    collisions: list[str] = field(default_factory=list)     # labels the builder could not place apart
    overflow: list[str] = field(default_factory=list)       # text that did not fit its box (L1)
    meta: dict[str, Any] = field(default_factory=dict)
    bg: str | None = None
    cut: list[str] = field(default_factory=list)            # R217: words drawn in two pieces ("electrici" / "ty"), for the gate (L3)

    # ---- building ----
    def add(self, item):
        self.items.append(item)
        return item

    def rect(self, x, y, w, h, fill=None, **kw) -> Rect:
        return self.add(Rect(x, y, w, h, fill, **kw))

    def line(self, x1, y1, x2, y2, color=tk.C["line2"], width=0.75, **kw) -> Line:
        return self.add(Line(x1, y1, x2, y2, color, width, **kw))

    def poly(self, points, fill, **kw) -> Poly:
        return self.add(Poly([tuple(p) for p in points], fill, **kw))

    def circle(self, cx, cy, r, fill, **kw) -> Circle:
        return self.add(Circle(cx, cy, r, fill, **kw))

    def text(self, x, y, w, text, size=tk.BODY, *, h=None, max_lines=None, color=tk.C["ink"], bold=False, head=False, align="left",
             role="label", group="", paras: list[str] | None = None, gap=0.0) -> Text:
        """Text wrapped to `w` (whole words; a word is never broken for a name or a number) in a box `h` high (default: what it needs).
        What does not fit (more lines than `max_lines`, taller than `h`, a broken word, under the 11 pt floor) is recorded in
        `overflow`, drawn whole, and never cut."""
        paras = paras if paras is not None else [str(text)]
        while size > tk.FLOOR and any(ms.cut_words(p, size, w, bold, head) for p in paras):
            size = max(float(tk.FLOOR), size - 0.5)            # R217: a word wider than its place is set smaller, never drawn in two pieces
        lines: list[str] = []
        for p in paras:
            lines.extend(ms.wrap(p, size, w, bold, head))
        need = len(lines) * ms.lh(size)
        hh = need if h is None else h
        why = []
        if size < tk.FLOOR - 1e-9:
            why.append(f"{size} pt is under the {tk.FLOOR} pt floor")
        if max_lines is not None and len(lines) > max_lines:
            why.append(f"{len(lines)} lines where {max_lines} fit")
        if need > hh + 1e-6:
            why.append(f"needs {need:.2f} in, has {hh:.2f}")
        if role in ("number", "name") and any(ms.breaks_words(p, size, w, bold, head) for p in paras):
            why.append("a word is wider than its box")
        self.cut.extend(f"{self.id or self.kind}: '{x}'" for p in paras for x in ms.cut_words(p, size, w, bold, head))
        if why:
            self.overflow.append(f"{self.id or self.kind}: '{' '.join(paras)[:60]}' ({'; '.join(why)})")
        return self.add(Text(x, y, w, max(hh, need) if why else hh, lines, size, color, bold, head, align, role, group))

    def place(self, x, y, child: Scene) -> Group:
        return self.add(Group(x, y, child))

    # ---- reading ----
    def walk(self, ox: float = 0.0, oy: float = 0.0, path: str = "") -> Iterator[tuple[Any, float, float, Scene]]:
        """Every primitive with the offset of its scene and the scene it belongs to, groups flattened."""
        for it in self.items:
            if isinstance(it, Group):
                yield from it.scene.walk(ox + it.x, oy + it.y)
            else:
                yield it, ox, oy, self

    def scenes(self) -> Iterator[Scene]:
        yield self
        for it in self.items:
            if isinstance(it, Group):
                yield from it.scene.scenes()

    def to_dict(self) -> dict:
        def item(it):
            if isinstance(it, Group):
                return {"t": "group", "x": it.x, "y": it.y, "scene": it.scene.to_dict()}
            return asdict(it)
        d = {k: v for k, v in asdict(self).items() if k != "items"}
        d["items"] = [item(it) for it in self.items]
        return d

    @classmethod
    def from_dict(cls, d: dict) -> Scene:
        kinds = {"rect": Rect, "line": Line, "poly": Poly, "circle": Circle, "text": Text}
        s = cls(**{k: v for k, v in d.items() if k not in ("items", "dropped")})
        s.dropped = [Dropped(**x) for x in d.get("dropped") or []]
        for it in d.get("items") or []:
            if it["t"] == "group":
                s.items.append(Group(it["x"], it["y"], cls.from_dict(it["scene"])))
            else:
                kw = dict(it)
                if kw["t"] == "poly":
                    kw["points"] = [tuple(p) for p in kw["points"]]
                s.items.append(kinds[kw["t"]](**kw))
        return s


def label_overlaps(scene: Scene, tol: float = 0.01) -> list[tuple[str, str]]:
    """Pairs of text items of the scene (groups flattened, in page coordinates) whose drawn lines overlap: label collisions (L5)."""
    texts = []
    for it, ox, oy, _s in scene.walk():
        if isinstance(it, Text) and any(ln.strip() for ln in it.lines):
            b = it.ink()
            texts.append((Box(b.x + ox, b.y + oy, b.w, b.h), " ".join(it.lines)))
    out = []
    texts.sort(key=lambda t: t[0].x)
    for i, (a, ta) in enumerate(texts):
        for b, tb in texts[i + 1:]:
            if b.x >= a.right - tol:
                break
            if a.overlaps(b, tol):
                out.append((ta, tb))
    return out


# ---------- round 4: labels over marks and leader lines (the coordinator: the scatter's dense centre) ----------
def seg_hits_box(x1: float, y1: float, x2: float, y2: float, b: Box, tol: float = 0.01) -> bool:
    """Whether the segment (x1, y1)-(x2, y2) passes through the inside of box `b` shrunk by `tol` (Liang-Barsky)."""
    bx0, by0, bx1, by1 = b.x + tol, b.y + tol, b.right - tol, b.bottom - tol
    if bx0 >= bx1 or by0 >= by1:
        return False
    t0, t1 = 0.0, 1.0
    dx, dy = x2 - x1, y2 - y1
    for p, q in ((-dx, x1 - bx0), (dx, bx1 - x1), (-dy, y1 - by0), (dy, by1 - y1)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
    return True


def segs_cross(a: tuple, b: tuple) -> bool:
    """Whether two segments ((x1, y1, x2, y2)) cross at a point inside both (touching ends do not count)."""
    (x1, y1, x2, y2), (x3, y3, x4, y4) = a, b
    d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(d) < 1e-12:
        return False
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
    return 0.02 < t < 0.98 and 0.02 < u < 0.98


def mark_overlaps(scene: Scene, tol: float = 0.01) -> list[str]:
    """L5 (round 4) inside one visual's scene: a placed label over a dot, a leader line through another label, or two leader lines
    crossing (the scatter's names in its dense centre)."""
    labels = [it.ink() for it in scene.items if isinstance(it, Text) and it.role == "label" and any(ln.strip() for ln in it.lines)]
    names = [" ".join(it.lines) for it in scene.items if isinstance(it, Text) and it.role == "label" and any(ln.strip() for ln in it.lines)]
    dots = [it.box() for it in scene.items if isinstance(it, Circle)]
    leaders = [(it.x1, it.y1, it.x2, it.y2) for it in scene.items if isinstance(it, Line) and it.role == "leader"]
    # ov r37: a name written inside its circle is a name too (a line ran through "P/B 8.8x")
    named = [*zip(labels, names), *((it.ink(), " ".join(it.lines)) for it in scene.items if isinstance(it, Text) and it.role == "inside" and any(ln.strip() for ln in it.lines))]
    if not dots:                       # the scatters and the lines (a bar chart's own label leaders are its placement's)
        return []
    out = []
    for b, n in zip(labels, names):
        if any(b.overlaps(d, tol) for d in dots):
            out.append(f"label '{n[:40]}' covers a dot")
    for i, ld in enumerate(leaders):
        for b, n in named:
            own = abs(min(max(ld[2], b.x), b.right) - ld[2]) < 0.02 and abs(min(max(ld[3], b.y), b.bottom) - ld[3]) < 0.02
            if not own and seg_hits_box(*ld, b, tol):
                out.append(f"a leader line runs through label '{n[:40]}'")
        for other in leaders[i + 1:]:
            if segs_cross(ld, other):
                out.append("two leader lines cross")
    return out
