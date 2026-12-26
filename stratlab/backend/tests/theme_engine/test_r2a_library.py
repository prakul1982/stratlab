"""r2a round 2: the rest of the infographic library (segment mix, treemap, ownership, margin-vs-growth, valuation dots, time lines,
margin waterfall, who-sells-what, icons, lanes, nodes) and the narrow width class for every visual: a title-free scene with its
how-to-read line, dropped members named with reasons, no layout finding at either class, bars from zero, the three renderers drawing it."""
import pytest

from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.scene import Circle, Line, Rect, Text
from app.theme_engine.render import pdf, pptx, svg
from app.theme_engine.viz import (
    bars,
    bold,
    diagram,
    flow,
    lines,
    matrix,
    mix,
    points,
    tiles,
    waterfall,
)
from app.theme_engine.viz.base import KEYED, axis_labels, span_domain, tick_text

from .r2a_fixtures import (
    DROPS,
    HOLDERS,
    MIX,
    PE,
    PRODUCTS,
    SCATTER,
    SELLS,
    STEPS,
    TREE,
    VISUALS,
)


def texts(sc):
    return [" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text)]


def rects(sc, pred=lambda r: True):
    return [(r, ox, oy) for r, ox, oy, _s in sc.walk() if isinstance(r, Rect) and pred(r)]


@pytest.mark.parametrize("name", sorted(VISUALS))
@pytest.mark.parametrize("cls", sorted(tk.WIDTH_CLASSES))
def test_every_visual_is_clean_at_both_width_classes(name, cls):
    sc = VISUALS[name](w=tk.WIDTH_CLASSES[cls], h=4.2, title="A title for the visual")
    # (changed on purpose, ui197: the how-to-read is kept on every scene, printed under a visual only where it is a key to its marks)
    assert sc.how_to_read and any(t.role == "how" for t, *_ in sc.walk() if isinstance(t, Text)) == (sc.kind in KEYED)
    assert sc.meta["width_class"] == cls
    assert [d.member for d in sc.dropped] == DROPS[name] and all(d.why for d in sc.dropped)
    assert checks.check_scene(sc) == [], [f.message for f in checks.check_scene(sc)]
    for d in sc.dropped:          # a dropped member is named on the picture, not only in the scene
        assert any(d.member in t or d.member.split(": ")[-1] in t for t in texts(sc)) or name in ("icons", "nodes")


@pytest.mark.parametrize("name", sorted(VISUALS))
def test_three_renderers_draw_every_visual(name):
    sc = VISUALS[name](w=tk.WIDTH_CLASSES["wide"], h=4.2)
    assert svg.render(sc).startswith("<svg")
    assert pdf.render([sc])[:5] == b"%PDF-"
    assert pptx.render([sc])[:2] == b"PK"
    both = svg.classes(VISUALS[name], h=4.2)
    assert set(both) == {"wide", "narrow"}


def test_palette_colours_only_from_tokens():
    from app.theme_engine.viz.bold_company import SHADES
    tokens = {c.upper() for c in tk.CATEGORICAL} | {v.upper() for v in tk.C.values()}
    # (changed on purpose, deck241: the approved deck's pictures have shades of their own, in the tokens' "picture" entry; a scene has no
    # transparency, so the map's cells and edges and the price's area are a token's colour mixed a set way towards another's)
    pic = {c.upper() for v in tk.T["picture"].values() for c in (v if isinstance(v, list) else [v])}
    lights = (tk.C["white"], tk.C["ink"], tk.C["on_dark"])
    pic |= {bold.blend(c, to, t) for c in pic for to in lights for t in (0.05, 0.1, 0.3)} | {bold.blend(tk.C["paper"], tk.C["bar"], 0.13)}
    drawn = {n for n in VISUALS if VISUALS[n].func.__module__ == bold.__name__}
    for name, build in VISUALS.items():
        # deck241: the owner's approved deck pictures use lighter and darker shades of the palette, named once in viz/bold_company.SHADES
        allowed = tokens | set(SHADES.values()) if name in ("coins", "peer_circles", "face_bars") else tokens
        for cls_w in tk.WIDTH_CLASSES.values():
            sc = build(w=cls_w, h=4.2)
            for it, *_ in sc.walk():
                for c in (getattr(it, "fill", None), getattr(it, "color", None), getattr(it, "stroke", None)):
                    assert c is None or c.upper() in (allowed | pic if name in drawn else allowed), (name, c)


def test_segment_mix_bars_are_shares_from_zero_with_a_legend():
    sc = mix.segment_mix(MIX, w=10, h=3.5)
    assert sc.meta["form"] == "bars"
    zero = next(it for it, *_ in sc.walk() if isinstance(it, Line) and it.role == "zero")
    segs = rects(sc, lambda r: r.role.startswith("cat:"))
    firsts = {}
    for r, *_ in segs:
        firsts.setdefault(round(r.y, 4), r.x)
    assert all(abs(x - zero.x1) < 1e-6 for x in firsts.values())
    # Voltas: 60 / 25 / 12 / 3 of 100 -> 60.0% printed; the legend names every category
    assert "60.0%" in texts(sc) and {"Room ACs", "Projects", "Products", "Exports"} <= set(texts(sc))
    assert any("No figure:" in t and "Quiet Ltd" in t for t in texts(sc))


def test_segment_mix_more_than_eight_parts_go_to_other_named():
    groups = [{"name": "G", "parts": [{"name": f"P{i}", "value": 20 - i} for i in range(11)]}]
    sc = mix.segment_mix(groups, w=10, h=3, form="bars")
    assert sc.meta["merged"] == ["P10", "P7", "P8", "P9"]
    assert any(t.startswith("Other: P10, P7, P8, P9") for t in texts(sc))
    assert rects(sc, lambda r: r.role == "rest")


def test_treemap_names_every_tile_or_lists_it():
    for w in tk.WIDTH_CLASSES.values():
        sc = mix.segment_mix(TREE, w=w, h=3.5)
        assert sc.meta["form"] == "treemap"
        shown = set(texts(sc))
        for p in TREE[0]["parts"]:
            inside = p["name"] in shown
            listed = any(p["name"] in s for s in sc.meta["small"])
            assert inside != listed, p["name"]
        area = sum(r.w * r.h for r, *_ in rects(sc, lambda r: r.role.startswith("cat:") or r.role == "rest"))
        tiles_ = [r for r, *_ in rects(sc, lambda r: r.role.startswith("cat:") or r.role == "rest")]
        assert abs(tiles_[0].w * tiles_[0].h / area - 40 / 100) < 0.01


def test_ownership_bars_print_moves_and_flag_a_bad_total():
    sc = mix.ownership_bars(HOLDERS, w=10, h=3)
    assert any("FIIs −10.0 pts, DIIs +9.6 pts" in t for t in texts(sc))
    assert any("FIIs +1.2 pts" in t for t in texts(sc))
    bad = [{"name": "Short Ltd", "rows": [{"label": "Promoters", "value": 50.0}, {"label": "Public", "value": 40.0}]}]
    assert any("adds to 90.0%" in t for t in texts(mix.ownership_bars(bad, w=10, h=2)))


def test_margin_growth_draws_every_dot_names_some_and_marks_medians():
    sc = points.margin_growth(SCATTER, w=10, h=4)
    dots = [c for c, *_ in sc.walk() if isinstance(c, Circle)]
    assert len(dots) == len(SCATTER) - 1 and all(c.tip for c in dots)
    assert 1 <= len(sc.meta["named"]) <= 10 and all(n in texts(sc) for n in sc.meta["named"])
    assert sum(1 for it, *_ in sc.walk() if isinstance(it, Line) and it.role == "median") == 2
    asked = points.margin_growth(SCATTER, w=10, h=4, label=["Company A Ltd", "Company B Ltd"])
    assert asked.meta["named"] == ["Company A Ltd", "Company B Ltd"]


def test_valuation_dots_zero_based_with_medians_and_n():
    sc = points.valuation_dots([{"name": "L", "members": [{"name": "A", "value": 10.0}, {"name": "B", "value": 30.0}, {"name": "C", "value": 20.0}]}],
                               w=8, h=2)
    assert "20.0x (n=3)" in texts(sc)
    ticks = [t for t in texts(sc) if t.endswith("x") and "n=" not in t]
    assert ticks[0] == "0x"


def test_time_lines_headline_is_the_last_point():
    sc = lines.time_lines(PE, w=10, h=3.5, unit="x")
    assert sc.meta["headline"] == {"series": "P/E", "label": "FY26", "value": 45.2, "display": "45.2x"}
    assert "P/E 45.2x" in texts(sc)
    shown = [{"name": "P/E", "points": [{"label": "FY25", "value": 40.0, "display": "40.0x"}, {"label": "FY26", "value": 41.0, "display": "41.0x"},
                                       {"label": "FY27", "value": None}]}]
    assert lines.time_lines(shown, w=10, h=3).meta["headline"]["display"] == "41.0x"


def test_time_lines_keep_a_minimum_span():
    flat = [{"name": "Flat", "points": [{"label": f"Y{i}", "value": 50.0 + 0.01 * i} for i in range(5)]}]
    lo, hi = span_domain([50.0, 50.04])
    assert hi - lo >= 5.0 - 1e-9
    sc = lines.time_lines(flat, w=10, h=3)
    ys = [c.cy for c, *_ in sc.walk() if isinstance(c, Circle) and c.r < 0.05]
    assert max(ys) - min(ys) < 0.1          # 0.04 on a span of at least 5: nearly flat, not a slope


def test_waterfall_steps_chain_and_totals_stand_on_zero():
    for w, orient in ((10, "columns"), (5.0, "rows")):
        sc = waterfall.margin_waterfall(STEPS, w=w, h=4)
        assert sc.meta["orientation"] == orient and sc.meta["gaps"] == []
        assert {"−90.2%", "+1.3%", "9.8%", "6.8%"} <= set(texts(sc))
        assert len(rects(sc, lambda r: r.role == "cat:0")) == 4
    bad = [{"name": "Revenue", "value": 100.0, "kind": "total"}, {"name": "Costs", "value": -80.0}, {"name": "EBITDA", "value": 25.0, "kind": "total"}]
    sc = waterfall.margin_waterfall(bad, w=10, h=3)
    assert sc.meta["gaps"] and any("EBITDA as filed is 25.0%; the steps before it add to 20.0%" in t for t in texts(sc))


def test_who_sells_what_numbers_its_columns_when_heads_do_not_fit():
    wide = matrix.who_sells_what(SELLS, PRODUCTS, w=tk.WIDTH_CLASSES["wide"], h=3)
    narrow = matrix.who_sells_what(SELLS, PRODUCTS, w=tk.WIDTH_CLASSES["narrow"], h=3)
    assert wide.meta["heads"] == "heads" and "Commercial HVAC and projects" in " ".join(texts(wide))
    assert narrow.meta["heads"] == "key"
    assert any(t.startswith("1 Room ACs · 2 Commercial HVAC and projects") for t in texts(narrow))
    assert "80%" in texts(wide) and "55%" in texts(wide)
    tall = [{"name": f"Co {i}", "cells": {"Room ACs": True}} for i in range(40)]
    assert any(f.code == "L1" for f in checks.check_scene(matrix.who_sells_what(tall, PRODUCTS, w=10, h=3)))


def test_diagrams_relayout_at_the_narrow_class():
    from .r2a_fixtures import ITEMS, LANES
    assert diagram.icons(ITEMS, w=10, h=3, cols=2).meta["cols"] == 2
    assert diagram.icons(ITEMS, w=5, h=4).meta["cols"] == 1
    sc = diagram.nodes(ITEMS, w=5, h=4)
    nums = sorted((c.cy, c.cx) for c, *_ in sc.walk() if isinstance(c, Circle))
    assert len({round(cx, 4) for _cy, cx in nums}) == 1          # down the page
    sc = diagram.lanes(LANES, w=5, h=4.2)
    assert any(t.startswith("Buy parts: Compressors") for t in texts(sc))
    assert any(f.code == "L1" for f in checks.check_scene(diagram.lanes(LANES * 4, w=5, h=3)))


def test_flows_relayout_at_the_narrow_class():
    from .r2a_fixtures import ACTORS, CHAIN, FLOWS
    assert flow.value_chain(CHAIN, w=5, h=4).meta["orientation"] == "down"
    sc = flow.money_flow(ACTORS, FLOWS, w=5, h=4.2)
    assert sc.meta["orientation"] == "list"
    for f in FLOWS:            # every flow drawn, including the one between two outer actors
        assert f["text"] in texts(sc)


def test_kpi_tiles_wrap_rows_instead_of_shrinking():
    many = [{"label": f"KPI {i}", "value": f"{i}.0%"} for i in range(6)]
    assert tiles.kpi_tiles(many, w=12, h=2).meta["tiles_per_row"] == 6
    sc = tiles.kpi_tiles(many, w=5, h=3)
    assert sc.meta["tiles_per_row"] == 3 and checks.check_scene(sc) == []


def test_axis_labels_shorten_without_hiding():
    q = [f"Q{i % 4 + 1} FY{24 + i // 4}" for i in range(8)]
    assert axis_labels(q, 1.4)["mode"] == "full"
    g = axis_labels(q, 0.5)
    assert g["mode"] == "grouped" and g["groups"] == [(0, 3, "FY24"), (4, 7, "FY25")] and [x[0] for x in g["lines"]][:4] == ["Q1", "Q2", "Q3", "Q4"]
    names = ["Contract manufacturers", "Branded makers"]
    assert axis_labels(names, 0.9, short={"Contract manufacturers": "Contract", "Branded makers": "Brands"})["mode"] == "short"
    assert axis_labels(names, 1.2)["mode"] == "stacked"
    assert axis_labels(["Extraordinarilylongword"], 0.3)["mode"] == "overflow"
    sc = bars.seasonality([{"label": lb, "value": 100.0 + i, "q": i % 4 + 1} for i, lb in enumerate(q)], w=5.0, h=3)
    assert sc.meta["axis"] == "grouped" and checks.check_scene(sc) == []
    shown = texts(sc)
    assert shown.count("FY24") == 1 and shown.count("FY25") == 1 and shown.count("Q1") == 2
    # (changed on purpose, ui197: the how-to-read line no longer takes 0.4 in under the chart: 2.6 in is the room the 3 in gave)
    tiny = bars.seasonality([{"label": lb, "value": 100.0} for lb in ["Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025"] * 2], w=2.0, h=2.6)
    assert any(f.code == "L1" for f in checks.check_scene(tiny))          # too narrow even grouped: reported, not hidden


def test_tick_text_shares_one_precision():
    assert tick_text([0, 2.5, 5, 7.5]) == ["0.0", "2.5", "5.0", "7.5"]
    assert tick_text([0, 50, 100], "x") == ["0x", "50x", "100x"]


def test_display_strings_win_over_the_fallback_format():
    sc = bars.share_bars([{"name": "A", "value": 12.345, "display": "12.3%"}], w=6, h=2)
    assert "12.3%" in texts(sc)
    sc = bars.seasonality([{"label": "Q1 FY26", "value": 1234.0, "display": "1,234"}, {"label": "Q2 FY26", "value": 1300.0, "display": "1,300"}],
                          w=6, h=2.5)
    assert {"1,234", "1,300"} <= set(texts(sc))


# ---- re-layouts found on the golden set (each was an L1/L3/L5 finding there before) ----

LONG = ["Other air conditioners (room ACs and cooling components) in India companies", "Precision auto and engineered components makers",
        "Contract manufacturers of complete AC units (larger)", "Consumer electronics and appliance retailers", "Contract manufacturing", "Retail"]


def test_bar_names_too_long_for_a_column_go_above_their_bars():
    rows = [{"name": LONG[0], "value": 30.0}, {"name": "Housing & Urban Development Corporation Ltd", "value": 20.0}]
    sc = bars.share_bars(rows, w=tk.WIDTH_CLASSES["narrow"], h=2.5)
    assert sc.meta["names"] == "above" and checks.check_scene(sc) == []
    assert bars.share_bars(rows, w=tk.WIDTH_CLASSES["wide"], h=2.5).meta["names"] == "left"


def test_seasonality_turns_to_rows_when_values_do_not_fit_over_columns():
    q = [{"label": lb, "value": 123456.0 + i} for i, lb in enumerate(["Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025",
                                                                     "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"])]
    sc = bars.seasonality(q, w=tk.WIDTH_CLASSES["narrow"], h=4)
    assert sc.meta["axis"] == "rows" and checks.check_scene(sc) == []
    assert "Dec 2024" in texts(sc) and "123,456" in texts(sc)


def test_time_lines_with_long_names_carry_them_in_a_legend():
    s = [{"name": "Life Insurance Corporation of India", "points": [{"label": f"FY{y}", "value": 100.0 + y} for y in range(19, 27)]},
         {"name": "SBI Life Insurance Company Ltd", "points": [{"label": f"FY{y}", "value": 50.0 + y} for y in range(19, 27)]}]
    for w in tk.WIDTH_CLASSES.values():
        sc = lines.time_lines(s, w=w, h=3.5)
        assert checks.check_scene(sc) == []
    sc = lines.time_lines(s, w=tk.WIDTH_CLASSES["narrow"], h=3.5)
    assert sc.meta["ends"] == "legend" and "Life Insurance Corporation of India 126.0" in texts(sc)
    assert sc.meta["headline"]["display"] == "126.0" and "126.0" in texts(sc)


def test_value_chain_keeps_names_whole_by_rows_then_numbers_then_a_list():
    six = [{"name": n, "text": "Who is in it."} for n in LONG]
    wide = flow.value_chain(six, w=tk.WIDTH_CLASSES["wide"], h=3.6)
    assert (wide.meta.get("rows", 1) > 1 or wide.meta.get("names") == "below" or wide.meta.get("orientation") in ("down", "list"))
    assert checks.check_scene(wide) == []
    nar = flow.value_chain(six, w=tk.WIDTH_CLASSES["narrow"], h=6)
    assert nar.meta["orientation"] == "list" and checks.check_scene(nar) == []
    assert all(n in " ".join(texts(nar)) for n in LONG[1:])


def test_nodes_run_down_when_names_do_not_fit_two_lines_across():
    sc = diagram.nodes([{"title": n} for n in LONG], w=tk.WIDTH_CLASSES["wide"], h=4.5)
    assert sc.meta["orientation"] == "down" and checks.check_scene(sc) == []
    assert diagram.nodes([{"title": "Makers"}, {"title": "Dealers"}], w=10, h=2).meta["orientation"] == "across"


def test_stacked_parts_too_small_to_label_are_named_under_the_bars():
    groups = [{"name": "Revenue by layer", "parts": [{"name": n, "value": v} for n, v in zip(LONG, [60, 30, 4, 3, 2, 1])]}]
    sc = mix.segment_mix(groups, w=3.85, h=4.6, form="bars")
    assert checks.check_scene(sc) == []
    small = sc.meta["small_parts"]
    assert small and any(t.startswith("Small parts:") and all(x in t for x in small) for t in texts(sc))


def test_value_axes_report_when_they_have_no_room():
    sc = lines.time_lines(PE, w=10, h=0.9, unit="x")
    assert any(f.code == "L1" and "no room" in f.message for f in checks.check_scene(sc))
