"""r2a round 2: the layout gates L1-L9 on the golden set. Every golden theme's captured inputs are turned into contracts.Blocks of every
visual kind (r2a_golden.py: no DocSpec from builder B yet), mapped (layout/blocks.py), paginated and composed into pages, and checked;
each visual is also built for the web at both width classes. Zero findings is the bar: a finding here is a layout defect to fix."""
import pytest

from app.theme_engine import contracts
from app.theme_engine.layout import blocks as bl
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import compose, paginate
from app.theme_engine.render import pdf, pptx, svg

from . import r2a_golden as g


def _doc(slug):
    bs = g.blocks(slug)
    secs = [bl.to_section(contracts.DocSection(id=k, title=k.title(), blocks=v)) for k, v in bs.items()]
    for s in secs:
        s.headline = f"{s.title}: the section's headline."
    pg = paginate(secs)
    return bs, pg, compose(pg)


def test_the_golden_set_is_here():
    assert len(g.SLUGS) >= 15


@pytest.mark.parametrize("slug", g.SLUGS)
def test_golden_deck_pages_pass_l1_to_l9(slug):
    bs, pg, pages = _doc(slug)
    found = checks.check(pages, pagination=pg, required=list(bs))
    assert found == [], [(f.code, f.subject, f.message) for f in found]
    assert all(p.meta["fill"] >= tk.MIN_FILL for p in pages)
    kinds = {bl.kind_of(b) for v in bs.values() for b in v}
    assert len(kinds & set(bl.VISUALS)) >= 14          # every visual but the money map and lanes (the capture has no primer flows)


@pytest.mark.parametrize("slug", g.SLUGS)
def test_golden_visuals_pass_at_both_web_width_classes(slug):
    for sec in g.blocks(slug).values():
        for b in sec:
            if bl.to_layout_block(b).build is None:
                continue
            for cls in tk.WIDTH_CLASSES:
                sc = bl.scene_for(b, cls)
                found = checks.check_scene(sc)
                assert found == [], (b.id, cls, [(f.code, f.message) for f in found])
                for d in sc.dropped:
                    assert d.why


def test_golden_members_left_out_of_a_visual_are_named_with_reasons():
    bs = g.blocks("private-banks")          # banks have no EBITDA margin or P/E for some: those are dropped and named
    sc = bl.scene_for(next(b for b in bs["economics"] if b.id == "pe"), "wide")
    texts = " ".join(" ".join(t.lines) for t, *_ in sc.walk() if hasattr(t, "lines"))
    assert sc.dropped and all(d.why for d in sc.dropped)
    for d in sc.dropped[:6]:                       # the note names the first six and counts the rest
        assert d.member in texts
    if len(sc.dropped) > 6:
        assert f"and {len(sc.dropped) - 6} more" in texts


def test_golden_deck_renders_in_all_three_formats():
    _bs, _pg, pages = _doc("air-conditioners")
    assert pdf.render(pages)[:5] == b"%PDF-"
    assert pptx.render(pages)[:2] == b"PK"
    assert all(svg.render(p).startswith("<svg") for p in pages)
