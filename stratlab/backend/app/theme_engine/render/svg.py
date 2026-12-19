"""SVG for the web from the same scenes, in points (72 per inch) so sizes match the PDF. Two width classes (tokens.json `width_classes`):
a visual is built once per class by its viz function at that width (`classes`), so narrow screens get a re-laid-out visual, not a
shrunk one."""
from __future__ import annotations

from html import escape

from ..layout import tokens as tk
from ..layout.scene import Scene
from .canvas import Canvas

FAM = tk.TYPE["web_families"]


def _n(v: float) -> str:
    return f"{v * 72:.2f}".rstrip("0").rstrip(".")


class SvgRenderer(Canvas):
    def __init__(self):
        self.parts: list[str] = []
        self.drawn = []

    def page(self, w, h, bg):
        self.parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_n(w)} {_n(h)}" width="{_n(w)}pt" height="{_n(h)}pt" '
                          f'font-variant-numeric="tabular-nums" style="font-variant-numeric: tabular-nums">')
        if bg:
            self.rect(0, 0, w, h, bg)

    def rect(self, x, y, w, h, fill, stroke=None, stroke_w=0.75, radius=0.0, tip=""):
        a = f'x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}" fill="{"#" + fill if fill else "none"}"'
        if radius:
            a += f' rx="{_n(radius)}"'
        if stroke:
            a += f' stroke="#{stroke}" stroke-width="{stroke_w:g}"'
        self.parts.append(f"<rect {a}>{f'<title>{escape(tip)}</title>' if tip else ''}</rect>" if tip else f"<rect {a}/>")

    def line(self, x1, y1, x2, y2, color, width=0.75, dash=None):
        d = f' stroke-dasharray="{" ".join(_n(v) for v in dash)}"' if dash else ""
        self.parts.append(f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" stroke="#{color}" stroke-width="{width:g}"{d}/>')

    def poly(self, pts, fill):
        self.parts.append(f'<polygon points="{" ".join(f"{_n(x)},{_n(y)}" for x, y in pts)}" fill="#{fill}"/>')

    def circle(self, cx, cy, r, fill, stroke=None, tip=""):
        s = f' stroke="#{stroke}"' if stroke else ""
        body = f"<title>{escape(tip)}</title>" if tip else ""
        self.parts.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="#{fill}"{s}>{body}</circle>')

    def text_line(self, ax, baseline, top, line_h, text, size, color, bold, head, anchor, width):
        fam = FAM.get("serif", FAM["sans"]) if head else FAM["sans"]       # ui197: a head line in the serif
        wt = ' font-weight="600"' if bold or head else ""
        self.parts.append(f'<text x="{_n(ax)}" y="{_n(baseline)}" font-size="{size:g}" font-family="{escape(fam)}"{wt} fill="#{color}" '
                          f'text-anchor="{anchor}">{escape(text)}</text>')

    def svg(self) -> str:
        return "".join(self.parts) + "</svg>"


def render(scene: Scene) -> str:
    """One scene as a standalone SVG document."""
    r = SvgRenderer()
    r.page(scene.w, scene.h, scene.bg)
    r.draw(scene)
    return r.svg()


def classes(build, *args, h: float, **kw) -> dict[str, str]:
    """The SVG of `build(*args, w=<class width>, h=h, **kw)` at each width class: {"wide": svg, "narrow": svg}."""
    return {name: render(build(*args, w=w, h=h, **kw)) for name, w in tk.WIDTH_CLASSES.items()}
