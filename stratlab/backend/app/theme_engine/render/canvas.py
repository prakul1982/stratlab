"""The shared walk over a Scene (ported from v1 deck.py Canvas: its primitives rect, text, line, poly). Each renderer implements the
primitives; `draw` walks the scene and calls them with page coordinates in inches, so PDF, PPTX and SVG draw the same geometry."""
from __future__ import annotations

from ..layout.scene import Circle, Line, Poly, Rect, Scene, Text


class Canvas:
    """A renderer: page(w, h, bg) starts a page; rect/line/poly/circle/text_line draw (inches, from the top left)."""

    drawn: list[str]

    def page(self, w: float, h: float, bg: str | None) -> None:
        raise NotImplementedError

    def rect(self, x, y, w, h, fill, stroke=None, stroke_w=0.75, radius=0.0, tip=""):
        raise NotImplementedError

    def line(self, x1, y1, x2, y2, color, width=0.75, dash=None):
        raise NotImplementedError

    def poly(self, pts, fill):
        raise NotImplementedError

    def circle(self, cx, cy, r, fill, stroke=None, tip=""):
        raise NotImplementedError

    def text_line(self, ax, baseline, top, line_h, text, size, color, bold, head, anchor, width):
        """One line: `ax` is the anchor (left, centre or right edge per `anchor` start|middle|end), `baseline` its baseline, `top` and
        `line_h` its line box (for renderers that place boxes), `width` its measured width."""
        raise NotImplementedError

    def draw(self, scene: Scene, ox: float = 0.0, oy: float = 0.0) -> None:
        self.__dict__.setdefault("drawn", [])
        for it, dx, dy, _s in scene.walk(ox, oy):
            if isinstance(it, Rect):
                self.rect(it.x + dx, it.y + dy, it.w, it.h, it.fill, it.stroke, it.stroke_w, it.radius, it.tip)
            elif isinstance(it, Line):
                self.line(it.x1 + dx, it.y1 + dy, it.x2 + dx, it.y2 + dy, it.color, it.width, it.dash)
            elif isinstance(it, Poly):
                self.poly([(px + dx, py + dy) for px, py in it.points], it.fill)
            elif isinstance(it, Circle):
                self.circle(it.cx + dx, it.cy + dy, it.r, it.fill, it.stroke, it.tip)
            elif isinstance(it, Text):
                anchor = {"left": "start", "center": "middle", "right": "end"}.get(it.align, "start")
                from ..layout import measure as ms
                lh = ms.lh(it.size)
                for i, (ln, bl, w) in enumerate(zip(it.lines, it.baselines(), it.widths)):
                    if ln:
                        self.drawn.append(ln)
                        self.text_line(it.anchor_x() + dx, bl + dy, it.y + dy + i * lh, lh, ln, it.size, it.color, it.bold, it.head,
                                       anchor, w)

    def document(self, pages: list[Scene]):
        for p in pages:
            self.page(p.w, p.h, p.bg)
            self.draw(p)
        return self
