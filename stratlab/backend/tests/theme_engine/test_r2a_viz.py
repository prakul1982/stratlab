"""r2a: every visual renders from fixtures at both width classes with a how-to-read line, its dropped members named, zero-based bars
and no label collision or cut text at the wide class."""
import pytest

from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.scene import Line, Rect, Scene, Text
from app.theme_engine.render import svg
from app.theme_engine.viz import bars
from app.theme_engine.viz.base import KEYED, Label, nice_ticks, place_labels, zero_domain

from .r2a_fixtures import DROPS, VISUALS


@pytest.mark.parametrize("name", sorted(VISUALS))
def test_every_visual_renders_cleanly(name):
    for cls, w in tk.WIDTH_CLASSES.items():
        sc = VISUALS[name](w=w, h=4.2)
        # (changed on purpose, ui197: the how-to-read is kept on every scene, printed under a visual only where it is a key to its marks)
        assert sc.how_to_read and any(isinstance(t, Text) and t.role == "how" for t, *_ in sc.walk()) == (sc.kind in KEYED)
        assert [d.member for d in sc.dropped] == DROPS[name]
        assert all(d.why for d in sc.dropped)
        assert svg.render(sc).startswith("<svg")
        if cls == "wide":
            assert checks.check_scene(sc) == [], [f.message for f in checks.check_scene(sc)]


def test_bars_start_at_zero_and_rest_is_one_bar():
    sc = VISUALS["share_bars"](w=8, h=4)
    zero = [it for it, *_ in sc.walk() if isinstance(it, Line) and it.role == "zero"]
    assert len(zero) == 1
    # (changed on purpose, design, 13 Dec: the largest bar is drawn in the accent, its role "highlight"; the other bars in one ink)
    bars_ = [it for it, *_ in sc.walk() if isinstance(it, Rect) and (it.role.startswith("cat:") or it.role in ("rest", "highlight"))]
    assert len(bars_) == 9 and all(abs(b.x - zero[0].x1) < 1e-6 for b in bars_)
    assert sum(1 for b in bars_ if b.role == "highlight") == 1
    assert any("Rest (6)" in " ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text))
    assert any("No figure: Quiet Ltd" in " ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text))
    assert zero_domain([5, 9]) == (0.0, 9) and zero_domain([-3, 4]) == (-3, 4)


def test_layer_bars_show_range_and_n():
    sc = bars.layer_bars([{"name": "A", "median": 5.0, "lo": 1.0, "hi": 9.0, "n": 4}], w=6, h=2.5)
    texts = " ".join(" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text))
    assert "n=4" in texts and sum(1 for it, *_ in sc.walk() if isinstance(it, Line) and it.role == "range") == 3


def test_labels_move_off_with_a_leader_line_and_collisions_are_reported():
    sc = Scene(3, 1, kind="t", id="t")
    labels = [Label("Alpha", 11, (0.5, 0.5), [(0.5, 0.3, "left"), (0.5, 0.6, "left")]),
              Label("Beta", 11, (0.6, 0.5), [(0.5, 0.3, "left"), (0.5, 0.6, "left")])]
    place_labels(sc, labels)
    assert any(isinstance(it, Line) and it.role == "leader" for it in sc.items) and not sc.collisions
    place_labels(sc, [Label("Gamma", 11, (0.5, 0.5), [(0.5, 0.3, "left")])])
    assert sc.collisions and checks.check_scene(sc)[0].code == "L5"


def test_ticks_are_round():
    assert nice_ticks(0, 141) == [0, 50, 100, 150]
