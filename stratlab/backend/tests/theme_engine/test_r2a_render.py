"""r2a: one scene, three renderers. The PDF and SVG files are parsed back and their geometry compared (rects, lines, text baselines,
anchors and sizes); the PPTX has one shape per primitive."""
import io

import pytest
from lxml import etree
from pypdf import PdfReader
from pypdf.generic import ContentStream

from app.theme_engine.layout import measure as ms
from app.theme_engine.layout.paginate import compose, paginate
from app.theme_engine.layout.scene import Circle, Line, Poly, Rect, Scene, Text
from app.theme_engine.render import pdf, pptx, svg

from .r2a_fixtures import VISUALS, stress_sections

R = 2   # decimals compared, in points


def _pdf_geometry(data: bytes, page: int):
    rd = PdfReader(io.BytesIO(data))
    p = rd.pages[page]
    H = float(p.mediabox.height)
    cs = ContentStream(p.get_contents(), rd)
    rects, lines, texts = [], [], []
    size, pts = None, []
    for ops, op in cs.operations:
        if op == b"re":
            x, y, w, h = map(float, ops)
            rects.append((round(x, R), round(H - y - h, R), round(w, R), round(h, R)))
        elif op == b"m":
            pts = [tuple(map(float, ops))]
        elif op == b"l":
            pts.append(tuple(map(float, ops)))
        elif op == b"S" and len(pts) == 2:
            (x1, y1), (x2, y2) = pts
            lines.append((round(x1, R), round(H - y1, R), round(x2, R), round(H - y2, R)))
        elif op == b"Tf":
            size = float(ops[1])
        elif op == b"Tm":
            tx, ty = float(ops[4]), float(ops[5])
        elif op == b"Tj":
            texts.append((str(ops[0]), round(tx, R), round(H - ty, R), size))
    return sorted(rects), sorted(lines), texts


def _svg_geometry(doc: str):
    root = etree.fromstring(doc.encode())
    ns = "{http://www.w3.org/2000/svg}"
    f = lambda e, k: float(e.get(k))          # noqa: E731
    rects = sorted((round(f(e, "x"), R), round(f(e, "y"), R), round(f(e, "width"), R), round(f(e, "height"), R))
                   for e in root.iter(ns + "rect") if e.get("rx") is None)
    lines = sorted((round(f(e, "x1"), R), round(f(e, "y1"), R), round(f(e, "x2"), R), round(f(e, "y2"), R)) for e in root.iter(ns + "line"))
    texts = [(e.text, f(e, "x"), round(f(e, "y"), R), f(e, "font-size"), e.get("text-anchor")) for e in root.iter(ns + "text")]
    return rects, lines, texts


def _same(a, b, tol=0.02):
    return len(a) == len(b) and all(all(abs(x - y) <= tol for x, y in zip(p, q)) for p, q in zip(a, b))


@pytest.fixture(scope="module")
def pages():
    return compose(paginate(stress_sections(40)))


def test_pdf_and_svg_draw_the_same_geometry(pages):
    data = pdf.render(pages)
    for i in (0, 1, 2, len(pages) - 1):
        pr, pl, pt = _pdf_geometry(data, i)
        sr, sl, st = _svg_geometry(svg.render(pages[i]))
        assert _same(pr, sr), f"page {i + 1} rects differ"
        assert _same(pl, sl), f"page {i + 1} lines differ"
        assert len(pt) == len(st) and len(st) > 5
        for (ptxt, px, py, psize), (stxt, sx, sy, ssize, anchor) in zip(pt, st):
            assert (ptxt == stxt if stxt.isascii() else len(ptxt) == len(stxt)) and abs(py - sy) <= 0.02 and psize == ssize
            dw = ms.drawn_width(stxt, ssize, False, False) * 72
            # the PDF line starts where the SVG anchor says it does, for every alignment
            start = {"start": sx, "end": sx - dw, "middle": sx - dw / 2}[anchor]
            if anchor == "start":
                assert px == pytest.approx(sx, abs=0.02)
            else:
                assert px == pytest.approx(start, abs=3.0)     # bold/serif faces differ in width from the plain measure


def test_pptx_has_a_shape_per_primitive_and_the_same_text(pages):
    from pptx import Presentation
    data = pptx.render(pages[:2])
    prs = Presentation(io.BytesIO(data))
    for slide, sc in zip(prs.slides, pages[:2]):
        prims = [it for it, *_ in sc.walk()]
        n_text_lines = sum(sum(1 for ln in it.lines if ln) for it in prims if isinstance(it, Text))
        n_other = sum(1 for it in prims if isinstance(it, (Rect, Line, Poly, Circle)))        # the page background is the slide's fill
        assert len(slide.shapes) == n_text_lines + n_other
        got = sorted(s.text_frame.text for s in slide.shapes if s.has_text_frame and s.text_frame.text)
        want = sorted(ln for it in prims if isinstance(it, Text) for ln in it.lines if ln)
        assert got == want
    assert abs(prs.slide_width / 914400 - 13.333) < 0.001


def test_svg_width_classes_relayout_the_visual():
    out = svg.classes(VISUALS["share_bars"], h=4.0)
    assert set(out) == {"wide", "narrow"}
    wide, narrow = (etree.fromstring(out[k].encode()) for k in ("wide", "narrow"))
    assert float(wide.get("viewBox").split()[2]) > float(narrow.get("viewBox").split()[2])
    assert "tabular-nums" in out["wide"]


def test_scene_round_trips_through_json(pages):
    import json
    d = json.loads(json.dumps(pages[1].to_dict()))
    back = Scene.from_dict(d)
    assert svg.render(back) == svg.render(pages[1])
