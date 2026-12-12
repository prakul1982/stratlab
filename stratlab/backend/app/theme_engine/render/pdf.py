"""PDF from scenes with reportlab (v1 deck.py PdfRenderer's primitives, on the registered faces of layout/measure.py)."""
from __future__ import annotations

import io

from ..layout import measure as ms
from ..layout.scene import Scene
from .canvas import Canvas


def _col(h):
    from reportlab.lib.colors import HexColor
    return HexColor("#" + h.lstrip("#"))


class PdfRenderer(Canvas):
    def __init__(self, title: str = "StratLab"):
        from reportlab.pdfgen import canvas
        ms.fonts()
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pageCompression=0)
        self.c.setTitle(title)
        self.c.setAuthor("StratLab")
        self.started = False
        self.H = 0.0
        self.drawn = []

    def _y(self, y):                 # inches from the top to points from the bottom
        return (self.H - y) * 72

    def page(self, w, h, bg):
        if self.started:
            self.c.showPage()
        self.started = True
        self.H = h
        self.c.setPageSize((w * 72, h * 72))
        if bg:
            self.rect(0, 0, w, h, bg)

    def rect(self, x, y, w, h, fill, stroke=None, stroke_w=0.75, radius=0.0, tip=""):
        if fill:
            self.c.setFillColor(_col(fill))
        if stroke:
            self.c.setStrokeColor(_col(stroke))
            self.c.setLineWidth(stroke_w)
        args = dict(stroke=1 if stroke else 0, fill=1 if fill else 0)
        if radius:
            self.c.roundRect(x * 72, self._y(y + h), w * 72, h * 72, radius * 72, **args)
        else:
            self.c.rect(x * 72, self._y(y + h), w * 72, h * 72, **args)

    def line(self, x1, y1, x2, y2, color, width=0.75, dash=None):
        self.c.setStrokeColor(_col(color))
        self.c.setLineWidth(width)
        self.c.setDash([d * 72 for d in dash] if dash else [])
        self.c.line(x1 * 72, self._y(y1), x2 * 72, self._y(y2))
        if dash:
            self.c.setDash([])

    def poly(self, pts, fill):
        p = self.c.beginPath()
        p.moveTo(pts[0][0] * 72, self._y(pts[0][1]))
        for px, py in pts[1:]:
            p.lineTo(px * 72, self._y(py))
        p.close()
        self.c.setFillColor(_col(fill))
        self.c.drawPath(p, stroke=0, fill=1)

    def circle(self, cx, cy, r, fill, stroke=None, tip=""):
        self.c.setFillColor(_col(fill))
        if stroke:
            self.c.setStrokeColor(_col(stroke))
        self.c.circle(cx * 72, self._y(cy), r * 72, stroke=1 if stroke else 0, fill=1)

    def text_line(self, ax, baseline, top, line_h, text, size, color, bold, head, anchor, width):
        f = ms.face(text, bold, head)
        dw = ms.drawn_width(text, size, bold, head)
        x = ax if anchor == "start" else ax - dw if anchor == "end" else ax - dw / 2
        self.c.setFillColor(_col(color))
        self.c.setFont(f, size)
        self.c.drawString(x * 72, self._y(baseline), text)

    def bytes(self) -> bytes:
        self.c.save()
        return self.buf.getvalue()


def render(pages: list[Scene], title: str = "StratLab") -> bytes:
    return PdfRenderer(title).document(pages).bytes()
