"""ui197: the owner's read of the HDFC Bank deck page by page ("bad ui"; "I need top notch decks with no issues dosent matter the
industry"), each defect fixed as a rule for every deck (company, theme analysis, industry guide; PDF, PPTX and the web's scenes).

- stacked bars: a part too narrow for its value is never labelled outside its bar (the 0.2% government holding was printed under each
  bar, over the gap between rows and across the axis, and twice run together on the last row): bars of one whole over time name it
  once in the legend with its latest value, other bars in the note under the chart."""
from __future__ import annotations

import pytest

from app.theme_engine.layout.checks import check_scene
from app.theme_engine.layout.scene import Rect, Text
from app.theme_engine.viz import mix

QUARTERS = ["Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"]
FOREIGN = [49.2, 48.3, 48.8, 48.4, 47.7, 44.1, 41.8, 39.4]


def _holders():
    rows = []
    for q, f in zip(QUARTERS, FOREIGN):
        pub = 16.2
        rows.append({"name": q, "rows": [{"label": "Government", "value": 0.2}, {"label": "Public", "value": pub},
                                         {"label": "Foreign investors", "value": f},
                                         {"label": "Domestic institutions", "value": round(100 - 0.2 - pub - f, 1)}]})
    return rows


def _abs(sc):
    return [(it, ox, oy) for it, ox, oy, _o in sc.walk()]


def test_a_part_too_small_for_its_value_is_never_labelled_outside_its_bar():
    for w, h in ((12.0, 4.0), (5.0, 5.2)):
        sc = mix.ownership_bars(_holders(), w=w, h=h)
        rects = [(it.x + ox, it.y + oy, it.w, it.h) for it, ox, oy in _abs(sc) if isinstance(it, Rect) and it.role.startswith("cat:")]
        values = [(it, ox, oy) for it, ox, oy in _abs(sc) if isinstance(it, Text) and it.role == "value"]
        assert values or w < 6          # a phone's bars are too thin for any value: the legend carries the latest ones
        for it, ox, oy in values:
            b = it.ink()
            x, y = b.x + ox, b.y + oy
            assert any(rx - 1e-6 <= x and x + b.w <= rx + rw + 1e-6 and ry - 1e-6 <= y and y + b.h <= ry + rh + 1e-6
                       for rx, ry, rw, rh in rects), (" ".join(it.lines), w)
        assert not any(it.role == "leader" for it, *_ in _abs(sc))
        assert check_scene(sc) == []
        legend = " | ".join(" ".join(it.lines) for it, *_ in _abs(sc) if isinstance(it, Text) and it.role == "legend")
        assert "Government 0.2%" in legend, legend
        notes = [" ".join(it.lines) for it, *_ in _abs(sc) if isinstance(it, Text) and it.role == "note"]
        assert not any("Government" in n for n in notes), notes


def test_several_wholes_side_by_side_name_their_small_parts_in_the_note():
    groups = [{"name": n, "parts": [{"name": "Cement", "value": v}, {"name": "Other", "value": 100 - v - 0.3},
                                    {"name": "Power", "value": 0.3}]} for n, v in (("UltraTech", 96.0), ("Ambuja", 90.0), ("Dalmia", 88.0))]
    sc = mix.segment_mix(groups, w=10.0, h=3.0, form="bars")
    notes = " ".join(" ".join(it.lines) for it, *_ in _abs(sc) if isinstance(it, Text) and it.role == "note")
    assert "Power 0.3%" in notes and "Dalmia: Power" not in notes and "UltraTech: Other 3.7%" in notes      # several bars: once
    assert check_scene(sc) == []
    assert not mix.periods(groups) and mix.periods([{"name": q} for q in ("Mar 2025", "FY26", "Q1 FY26", "2024")])


# ---------- the v1 decks' design system (the owner: "why you fucked up the design the previous ones had good design") ----------
from app.theme_engine import bridge, files  # noqa: E402
from app.theme_engine.layout import measure as ms  # noqa: E402
from app.theme_engine.layout import tokens as tk  # noqa: E402
from app.theme_engine.layout.scene import Line, Poly  # noqa: E402
from app.theme_engine.viz import bars, diagram, multiples, tiles  # noqa: E402


def _texts(sc, role=None):
    return [" ".join(it.lines) for it, *_ in sc.walk() if isinstance(it, Text) and (role is None or it.role == role)]


@pytest.fixture(scope="module")
def cement():
    from tests.theme_engine import r2b_fixtures as F
    model, about = F.golden("cement")
    return {k: files.document(model, k, about, F.primer_for(model)) for k in ("analysis", "guide")}


def test_the_file_opens_with_v1s_cover_and_every_page_has_v1s_frame(cement):
    for kind, spec in cement.items():
        pages = files.pages_of(spec)
        cover = pages[0]
        assert cover.bg == tk.C["dark"] and cover.meta["page_kind"] == "cover"
        assert "Cement" in _texts(cover, "title") and any("INDUSTRY GUIDE" in t or "THEME DEEP DIVE" in t for t in _texts(cover, "kicker"))
        # (changed on purpose, deck241: the approved cover's figures stand in a row under its city, a building a company, not in cards)
        assert len(_texts(cover, "number")) >= 3 and sum(1 for it, *_ in cover.walk() if isinstance(it, Rect) and it.role == "building") >= 3
        assert any(isinstance(it, Poly) and it.role == "brand" for it, *_ in cover.walk())                    # the mark
        assert not any(" / " in t for t in _texts(cover, "footer"))                                              # unnumbered
        assert check_scene(cover) == []
        for n, p in enumerate(pages[1:], 1):
            assert p.bg == tk.C["paper"]
            assert any(isinstance(it, Poly) and it.role == "brand" for it, *_ in p.walk()), n
            kick = _texts(p, "kicker")
            assert kick and kick[0].startswith("CEMENT") and kick[0] == kick[0].upper()
            title = next(it for it, *_ in p.walk() if isinstance(it, Text) and it.role == "title")
            assert title.head and ms.face(title.lines[0], head=True).startswith("TE-Serif")
            assert f"Not investment advice · {n} / {len(pages) - 1}" in _texts(p, "footer")


def test_a_figure_over_the_years_is_columns_on_a_labelled_axis_the_latest_in_the_accent():
    items = [{"name": f"Mar {y}", "value": v, "display": f"₹{v:,} cr"} for y, v in zip(range(2019, 2027), (10, 12, 15, 14, 18, 22, 25, 31))]
    sc = bars.share_bars(items, w=10, h=3.6, keep_order=True, top_n=len(items))
    assert sc.meta["form"] == "columns" and len(_texts(sc, "tick")) >= 3
    hl = [it for it in sc.items if isinstance(it, Rect) and it.role == "highlight"]
    assert len(hl) == 1 and hl[0].x == max(it.x for it in sc.items if isinstance(it, Rect) and it.role in ("cat:0", "highlight"))
    assert check_scene(sc) == []
    # names that are no periods (a profit and loss account, line by line) stay bars across
    assert bars.share_bars([{"name": n, "value": v} for n, v in (("Sales", 10), ("Costs", 7), ("Profit", 3))], w=10, h=3,
                           keep_order=True).meta.get("form") != "columns"


def test_small_multiples_each_have_a_value_axis():
    g = [{"name": "ROE", "points": [{"label": f"Mar {y}", "value": v, "display": f"{v}%"} for y, v in zip(range(2017, 2027),
                                                                                                         (18, 18, 17, 16, 16, 17, 17, 18, 15, 14))]},
         {"name": "Net margin", "points": [{"label": f"Mar {y}", "value": v, "display": f"{v}%"} for y, v in zip(range(2017, 2027),
                                                                                                                (21, 22, 21, 23, 25, 28, 27, 23, 22, 23))]}]
    sc = multiples.small_multiples(g, w=12, h=3.6, shared=False)
    ticks = [t for t in _texts(sc, "tick") if t.endswith("%")]
    assert len(ticks) >= 4 and sum(1 for it in sc.items if isinstance(it, Line) and it.role == "grid") >= 4
    assert check_scene(sc) == []


def test_tiles_are_cards_their_figures_in_the_serif_a_missing_value_muted():
    sc = tiles.kpi_tiles([{"label": "Return on equity", "value": "14.3%", "sub": "Mar 2026", "series": [1, 2, 3]},
                          {"label": "Attrition", "value": "Not disclosed", "sub": "looked for, not found"}], w=8, h=1.8)
    cards = [it for it in sc.items if isinstance(it, Rect) and it.role == "tile"]
    assert len(cards) == 2 and all(c.radius > 0 and c.fill == tk.C["card"] for c in cards)
    nums = {" ".join(it.lines): it for it in sc.items if isinstance(it, Text) and it.role == "number"}
    assert nums["14.3%"].head and not nums["Not disclosed"].head and nums["Not disclosed"].color == tk.C["muted"]
    assert check_scene(sc) == []


def test_findings_with_figures_are_figure_led_cards():
    words = [{"text": "Revenue grew "}, {"text": "+18.6%", "ref": "co:X:g", "kind": "chg"}, {"text": " a year"}]
    rows = bridge._items_rows([{"title": "", "text": words}, {"title": "", "text": [{"text": "ROE was "},
                                                                                   {"text": "14.3%", "ref": "co:X:roe", "kind": "pct"}]}])
    assert [r.get("figure") for r in rows] == ["+18.6%", "14.3%"]
    sc = diagram.icons(rows + rows[:1], w=12, h=3.2)
    assert sum(1 for it in sc.items if isinstance(it, Rect) and it.role == "tile") == 3 and "+18.6%" in _texts(sc, "number")
    assert check_scene(sc) == []
    # beside a chart (the company's scorecard), a list led by its figures: no cards, the figures in the serif
    led = diagram.icons(rows * 4, w=12, h=3.0, beside=True)
    assert not [it for it in led.items if isinstance(it, Rect) and it.role == "tile"] and "+18.6%" in _texts(led, "number")
    assert check_scene(led) == []
    # one or two findings stay lines (beside the table they lead)
    assert not [it for it in diagram.icons(rows, w=12, h=2.0).items if isinstance(it, Rect) and it.role == "tile"]


def test_parts_with_their_own_steps_are_lanes_a_row_a_part(cement):
    from app.theme_engine.docs.sections.guide import _lower_first
    sec = next(s for s in cement["guide"]["sections"] if s["kind"] == "earns")
    b = sec["blocks"][0]
    kind, rows, _m = bridge.adapt(b["kind"], b["meta"], b["title"])
    assert kind == "part_steps" and len(rows) == len(b["meta"]["parts"]) and all(r["steps"] for r in rows)
    head = "".join(x.get("text", "") for x in sec["headline_spans"])
    assert head.startswith("The first step for ") and " earns first by " not in head
    assert _lower_first("Quarry limestone") == "quarry limestone" and _lower_first("CAPEX first") == "CAPEX first"


def test_the_parts_page_draws_each_parts_revenue_and_its_largest_companies(cement):
    b = next(b for s in cement["guide"]["sections"] for b in s["blocks"] if b["kind"] == "lanes")
    kind, rows, _m = bridge.adapt(b["kind"], b["meta"], b["title"])
    sc = diagram.lanes(rows, w=12.1, h=5.0)
    assert sc.meta["form"] == "parts"
    # rel236: "Branded cement" has two companies, under the floor of a median: its revenue is drawn like any other part's
    assert "too few companies for a total" not in _texts(sc, "note") and all(r.get("value") for r in rows)
    assert sum(1 for it in sc.items if isinstance(it, Rect) and it.role == "chip") >= len(rows)
    assert len([it for it in sc.items if isinstance(it, Rect) and it.role == "cat:0"]) == sum(1 for r in rows if r.get("value"))
    assert check_scene(sc) == []


def test_one_whole_is_its_tiles_not_one_thin_bar():
    sc = mix.segment_mix([{"name": "Latest stated", "parts": [{"name": "A", "value": 53.0}, {"name": "B", "value": 26.0},
                                                             {"name": "C", "value": 21.0}]}], w=12, h=3)
    assert sc.meta["form"] == "treemap" and check_scene(sc) == []
