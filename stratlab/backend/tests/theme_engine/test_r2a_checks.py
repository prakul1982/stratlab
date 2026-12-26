"""r2a: the layout gates catch planted defects, one per invariant."""
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import compose, paginate
from app.theme_engine.layout.scene import Scene, Text

from .r2a_fixtures import stress_sections


def _page(**meta):
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="p")
    sc.meta.update({"page_kind": "section", "section": "s", "sections": ["s"], "headline": "Headline.", "lead_visual": True, "fill": 0.8})
    sc.meta.update(meta)
    return sc


def codes(pages, **kw):
    return sorted({f.code for f in checks.check(pages, **kw)})


def test_clean_page_passes():
    assert codes([_page()]) == []


def test_l1_cut_off_outside_and_ellipsis():
    p = _page()
    p.rect(13.0, 7.0, 1.0, 1.0, "000000")
    assert codes([p]) == ["L1"]
    p = _page()
    p.add(Text(1, 1, 2, 0.2, ["Something cut…"], 12))
    assert codes([p]) == ["L1"]
    p = _page()
    p.text(1, 1, 1.0, "a sentence far too long to fit in one short line", 12, max_lines=1)
    assert codes([p]) == ["L1"]


def test_l2_under_eleven_points():
    p = _page()
    p.add(Text(1, 1, 3, 0.3, ["tiny"], 9))
    assert "L2" in codes([p])


def test_l3_wrapped_number_and_three_line_name():
    p = _page()
    p.add(Text(1, 1, 3, 1, ["1,234", "567"], 12, role="number"))
    p.add(Text(5, 1, 3, 1, ["A", "very", "long name"], 12, role="name"))
    found = checks.check([p])
    assert {f.code for f in found} == {"L3"} and len(found) == 2


def test_l4_thin_page_l6_no_headline_no_lead_l8_missing_section():
    assert codes([_page(fill=0.3)]) == ["L4"]
    assert codes([_page(headline="", lead_visual=False)]) == ["L6"]
    assert codes([_page()], required=["s", "appendix"]) == ["L8"]


def test_l5_text_over_text():
    p = _page()
    p.text(1, 1, 3, "First label", 12)
    p.text(1.2, 1.05, 3, "Second label", 12)
    assert codes([p]) == ["L5"]


def test_l7_mixed_precision_in_a_group():
    p = _page()
    p.text(1, 1, 2, "12.5%", 12, role="number", group="col2")
    p.text(1, 2, 2, "13%", 12, role="number", group="col2")
    assert codes([p]) == ["L7"]


def test_l9_palette_not_colour_blind_safe():
    p = _page()
    p.rect(1, 1, 1, 1, "1F4FB5", role="cat:0")
    p.rect(3, 1, 1, 1, "6E4FA8", role="cat:1")
    assert codes([p]) == ["L9"]


def test_severities_follow_the_plan():
    assert {c for c, s in checks.SEVERITY.items() if s == "P0"} == {"L1", "L2", "L3", "L5"}


def test_paginator_problems_reach_the_gate():
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec

    from .r2a_fixtures import VISUALS
    pg = paginate([SectionSpec("s", "S", "S.", [LayoutBlock("v", priority=1, min_h=9.0, build=VISUALS["share_bars"])])])
    assert "L1" in codes(compose(pg), pagination=pg)
    pg = paginate(stress_sections(12))
    assert codes(compose(pg), pagination=pg) == []


def test_l6_a_table_may_stand_only_right_behind_its_sections_picture():
    """deck241: the page behind a drawn slide holds every figure of it in a table. Anywhere else a page still leads with a visual."""
    def behind(**meta):
        return _page(lead_visual=False, own_page=True, **meta)
    assert codes([_page(), behind()]) == []
    assert codes([behind()]) == ["L6"] and codes([_page(section="t"), behind()]) == ["L6"]
    assert codes([_page(), behind(), behind()]) == ["L6"] and codes([_page(), _page(lead_visual=False)]) == ["L6"]
