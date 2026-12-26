"""PowerPoint from the same scenes with python-pptx (v1 deck.py PptxRenderer's primitives). Text is placed a line at a time in a box the
measured size of the line (no wrapping, no autofit by PowerPoint): text in Calibri, narrower than the Plex Sans the layout measured with,
a head line (a title, a cover's name, a big figure) in Georgia, no wider than the serifs it was measured with; every line fits where the
PDF puts it."""
from __future__ import annotations

import io

from ..layout import tokens as tk
from .canvas import Canvas

EMU = 914400


class PptxRenderer(Canvas):
    def __init__(self):
        from pptx import Presentation
        self.prs = Presentation()
        self.s = None
        self.drawn = []

    @staticmethod
    def rgb(h):
        from pptx.dml.color import RGBColor
        return RGBColor.from_string(h.lstrip("#").upper())

    @staticmethod
    def flat(shp):
        """No shadow: python-pptx gives every shape and line the template theme's style, whose effect is one (deck241: each rule of a table and
        each grid line was a blurred grey band). Fill, line and width are all set on the shape itself, so nothing else came from the style."""
        from pptx.oxml.ns import qn
        style = shp._element.find(qn("p:style"))
        if style is not None:
            shp._element.remove(style)

    def page(self, w, h, bg):
        from pptx.util import Inches
        self.prs.slide_width, self.prs.slide_height = Inches(w), Inches(h)
        self.s = self.prs.slides.add_slide(self.prs.slide_layouts[6])
        if bg:
            self.s.background.fill.solid()
            self.s.background.fill.fore_color.rgb = self.rgb(bg)

    def rect(self, x, y, w, h, fill, stroke=None, stroke_w=0.75, radius=0.0, tip=""):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Emu, Pt
        shp = self.s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                      Emu(int(x * EMU)), Emu(int(y * EMU)), Emu(int(max(w, 0.001) * EMU)), Emu(int(max(h, 0.001) * EMU)))
        if radius:
            shp.adjustments[0] = min(0.5, radius / max(min(w, h), 0.01))
        if fill:
            shp.fill.solid()
            shp.fill.fore_color.rgb = self.rgb(fill)
        else:
            shp.fill.background()
        if stroke:
            shp.line.color.rgb = self.rgb(stroke)
            shp.line.width = Pt(stroke_w)
        else:
            shp.line.fill.background()
        self.flat(shp)
        return shp

    def line(self, x1, y1, x2, y2, color, width=0.75, dash=None):
        from pptx.enum.dml import MSO_LINE_DASH_STYLE
        from pptx.enum.shapes import MSO_CONNECTOR
        from pptx.util import Emu, Pt
        c = self.s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(int(x1 * EMU)), Emu(int(y1 * EMU)), Emu(int(x2 * EMU)), Emu(int(y2 * EMU)))
        c.line.color.rgb = self.rgb(color)
        c.line.width = Pt(width)
        if dash:
            c.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        self.flat(c)

    def poly(self, pts, fill):
        from pptx.util import Emu
        e = [(int(px * EMU), int(py * EMU)) for px, py in pts]
        ff = self.s.shapes.build_freeform(e[0][0], e[0][1], scale=1.0)
        ff.add_line_segments(e[1:], close=True)
        shp = ff.convert_to_shape(Emu(0), Emu(0))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        shp.line.fill.background()
        self.flat(shp)

    def circle(self, cx, cy, r, fill, stroke=None, tip=""):
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Emu
        shp = self.s.shapes.add_shape(MSO_SHAPE.OVAL, Emu(int((cx - r) * EMU)), Emu(int((cy - r) * EMU)), Emu(int(2 * r * EMU)), Emu(int(2 * r * EMU)))
        shp.fill.solid()
        shp.fill.fore_color.rgb = self.rgb(fill)
        if stroke:
            shp.line.color.rgb = self.rgb(stroke)
        else:
            shp.line.fill.background()
        self.flat(shp)

    def text_line(self, ax, baseline, top, line_h, text, size, color, bold, head, anchor, width):
        from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
        from pptx.util import Emu, Pt
        x = ax if anchor == "start" else ax - width if anchor == "end" else ax - width / 2
        tb = self.s.shapes.add_textbox(Emu(int(x * EMU)), Emu(int(top * EMU)), Emu(int(max(width, 0.05) * EMU)), Emu(int(line_h * EMU)))
        tf = tb.text_frame
        tf.word_wrap = False
        tf.auto_size = MSO_AUTO_SIZE.NONE
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = {"end": PP_ALIGN.RIGHT, "middle": PP_ALIGN.CENTER}.get(anchor, PP_ALIGN.LEFT)
        p.line_spacing = Pt(line_h * 72)
        r = p.add_run()
        r.text = text
        f = r.font
        f.size, f.bold = Pt(size), bool(bold)
        fam = tk.TYPE["pptx_families"]
        f.name = fam.get("serif", fam["sans"]) if head else fam["sans"]        # ui197: a head line in the serif (Georgia), as v1's decks
        f.bold = bool(bold) and not head
        f.color.rgb = self.rgb(color)

    def bytes(self) -> bytes:
        buf = io.BytesIO()
        self.prs.save(buf)
        return buf.getvalue()


def render(pages) -> bytes:
    return PptxRenderer().document(pages).bytes()
