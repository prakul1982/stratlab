"""ui197: the owner's read of the HDFC Bank deck page by page ("bad ui"; "I need top notch decks with no issues dosent matter the
industry"), each defect fixed as a rule for every deck (company, theme analysis, industry guide; PDF, PPTX and the web's scenes).

- stacked bars: a part too narrow for its value is never labelled outside its bar (the 0.2% government holding was printed under each
  bar, over the gap between rows and across the axis, and twice run together on the last row): bars of one whole over time name it
  once in the legend with its latest value, other bars in the note under the chart."""
from __future__ import annotations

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
    assert "UltraTech: Power 0.3%" in notes and "Dalmia: Power 0.3%" in notes
    assert check_scene(sc) == []
    assert not mix.periods(groups) and mix.periods([{"name": q} for q in ("Mar 2025", "FY26", "Q1 FY26", "2024")])
