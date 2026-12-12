"""int163: the layout defects the golden set's admin captures (Release 161, real live data) found, each as a test on the shape that failed.

- Automotive (10 layers) and Utilities (9): the value chain's numbered cards in rows needed 4.74 and 4.65 in of a full page's 4.53 (L1 P0,
  and its words ran into the how-to-read line, L5 P0), each row as tall as its wordiest card; the cards now run down columns, each column
  as tall as its own cards, when the rows do not fit."""
from itertools import pairwise

from app.theme_engine.layout import blocks as bl
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.scene import Text
from app.theme_engine.viz import flow

from .r2a_golden import Block

LONG = ("These firms make engineered parts such as drivetrain, electronics, wiring and braking systems for vehicle makers. Contracts are "
        "linked to vehicle platforms and sold in bulk to a few large buyers.")
MID = "These companies design, assemble and sell cars and SUVs through dealers. They earn from vehicle sales, with mix and brand deciding realisations."
# the live Automotive map's ten layers as the analysis deck draws them: words for some, none for others, a count (and a listed count) each
AUTO = [{"name": n, "text": t, "sub": s} for n, t, s in [
    ("Component and systems suppliers (larger)", LONG, "70 companies counted, 2 listed"),
    ("Component and systems suppliers (smaller)", "", "67 companies counted"),
    ("Tyre manufacturers", "", "18 companies counted"),
    ("Passenger and utility vehicle makers", MID, "7 companies counted"),
    ("Two-wheeler makers", MID[:132], "10 companies counted"),
    ("Commercial vehicle makers", "", "6 companies counted"),
    ("Vehicle financiers", MID[:115], "0 companies counted, 3 listed"),
    ("Battery, tractor and engine-part makers", MID[:105], "5 companies counted"),
    ("Engineering and IT services providers", LONG[:186], "3 companies counted"),
    ("Software products and subscriptions", "", "2 companies counted")]]


def _numbers(sc):
    return [(t.lines[0], round(ox + t.x, 2), round(oy + t.y, 2)) for t, ox, oy, _ in sc.walk() if isinstance(t, Text) and t.role == "number"]


def test_a_ten_layer_chain_with_uneven_words_fits_a_page_as_columns():
    lb = bl.to_layout_block(Block(kind="value_chain", id="chain", visual=True, rows=AUTO))
    need = lb.need(tk.CONTENT_W)
    assert need <= tk.CONTENT_H - 0.5                       # with room on the page for its section's title
    sc = lb.build(w=tk.CONTENT_W, h=need)
    assert checks.check_scene(sc) == [] and sc.meta["orientation"] == "columns" and 2 <= sc.meta["cols"] <= 4
    nums = _numbers(sc)
    assert [n for n, *_ in nums] == [str(k + 1) for k in range(len(AUTO))]           # every stage drawn, in its order
    for (_, x1, y1), (_, x2, y2) in pairwise(nums):                               # down a column, then the top of the next
        assert (x2 == x1 and y2 > y1) or (x2 > x1 and y2 < y1)
    names = " ".join(" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text) and t.role == "name")
    assert all(s["name"] in names for s in AUTO)                                     # names whole


def test_the_columns_take_over_only_when_the_rows_do_not_fit():
    even = [{"name": f"Layer {k}", "text": "They make and sell the goods the layer is named for.", "sub": f"{k} companies counted"} for k in range(9)]
    for h in (3.0, 3.6, 4.4):
        sc = flow.value_chain(even, w=tk.CONTENT_W, h=h)
        assert sc.meta.get("orientation") != "columns"           # cards of one height: rows are as short, and read across
    sc = flow.value_chain(AUTO, w=tk.CONTENT_W, h=6.0)
    assert sc.meta.get("orientation") != "columns" and not [f for f in checks.check_scene(sc) if f.code in ("L1", "L5")]
