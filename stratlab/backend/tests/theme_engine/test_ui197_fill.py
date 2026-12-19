"""ui197 round 2 (the owner, of the restored design: "the space is not properly used and filled"): page fill is measured (layout/fill.py)
and used: two short pages share one (never under the document's floor of body pages), a body page's tables and tiles take the room
left, blocks side by side that need more than a page are stacked, an axis with no room for its ticks keeps fewer, and an appendix
table a few rows over a page is set closer onto one page."""
from __future__ import annotations

from app.theme_engine.layout import fill as FL
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.grid import Box, CONTENT
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
from app.theme_engine.layout.scene import Scene
from app.theme_engine.layout.table import TableSpec
from app.theme_engine.viz.base import x_axis
from tests.theme_engine import r2a_fixtures as fx


def _table(bid, n, cols=3, span="full"):
    return LayoutBlock(bid, "table", priority=2, span=span, table=TableSpec(["Name"] + [f"C{i}" for i in range(cols - 1)],
                                                               [[f"Row {i}"] + [f"{i}.{j}" for j in range(cols - 1)] for i in range(n)],
                                                               [False] + [True] * (cols - 1)))


def _short(sid, n=2):
    return SectionSpec(sid, sid.title(), f"{sid} finding", [LayoutBlock(f"{sid}_v", priority=1, min_h=1.0, max_h=1.2,
                                                                         build=fx.VISUALS["icons"], vkind="icons"), _table(f"{sid}_t", n)])


def _pages(n):
    return [SectionSpec(f"s{i}", f"S{i}", f"s{i} finding", [LayoutBlock(f"s{i}_v", priority=1, min_h=4.6, max_h=4.6,
                                                                         build=fx.VISUALS["share_bars"], vkind=k)])
            for i, k in zip(range(n), ["share_bars", "waterfall", "share_bars", "waterfall", "share_bars", "waterfall"])]


def test_the_fill_review_reads_drawn_marks_not_boxes():
    pg = paginate([_short("a")])
    page = compose(pg)[0]
    f = FL.page_fill(page)
    assert 0 < f.fill < 1 and 0 <= f.band < 1
    empty = Scene(tk.PAGE_W, tk.PAGE_H, kind="page")
    assert FL.page_fill(empty).fill == 0 and FL.page_fill(empty).band == 1.0 and FL.page_fill(empty).thin()


def test_two_short_pages_share_one_only_above_the_documents_floor():
    secs = _pages(2) + [_short("a"), _short("b")] + _pages(2)[::-1]
    alone = paginate(secs)                      # no floor given: as before, a page each
    assert len([p for p in alone.pages if p.kind != "appendix"]) == 6
    merged = paginate(secs, floor=3)
    body = [p for p in merged.pages if p.kind != "appendix"]
    assert len(body) == 5 and any(set(p.sections) >= {"a", "b"} for p in body)
    assert all(pl.box.bottom <= CONTENT.bottom + 1e-6 for p in body for pl in p.placements)
    assert len([p for p in paginate(secs, floor=6).pages if p.kind != "appendix"]) == 6      # never under the floor


def test_a_body_pages_table_takes_the_room_left():
    pg = paginate([SectionSpec("a", "A", "A finding", [LayoutBlock("v", priority=1, min_h=1.5, max_h=1.5, build=fx.VISUALS["icons"],
                                                                    vkind="icons"), _table("t", 4)])])
    pl = next(pl for p in pg.pages for pl in p.placements if pl.block == "t")
    assert pl.style is not None and pl.style[0] >= tk.BODY                        # set at 12 pt with more air
    page = compose(pg)[0]
    assert all(it.size >= tk.FLOOR for it, *_ in page.walk() if hasattr(it, "lines"))


def test_blocks_side_by_side_that_need_more_than_a_page_are_stacked():
    tall = LayoutBlock("bars", priority=1, span="half", min_h=6.0, max_h=6.2, build=fx.VISUALS["share_bars"], vkind="share_bars")
    pg = paginate([SectionSpec("a", "A", "A finding", [tall, _table("t", 30, span="half")])])
    assert any(m["action"] == "stack" for m in pg.moves)
    assert all(pl.box.bottom <= CONTENT.bottom + 1e-6 for p in pg.pages for pl in p.placements if pl.part or p.kind != "appendix")


def test_an_axis_with_no_room_keeps_fewer_ticks():
    sc = Scene(2.6, 2.0)
    x_axis(sc, Box(0, 0, 2.6, 2.0), 0, 250, "x", vid="pe")
    assert not sc.overflow and 2 <= len([it for it in sc.items if getattr(it, "role", "") == "tick"]) <= 4


def test_an_appendix_table_a_few_rows_over_a_page_is_set_closer_onto_one():
    pg = paginate([SectionSpec("s", "S", "S finding", [LayoutBlock("w", "text", priority=1, paras=["A finding."]),
                                                        LayoutBlock("big", "table", priority=3, appendix=True,
                                                                    table=_table("big", 20).table)])])
    app = [p for p in pg.pages if p.kind == "appendix"]
    assert len(app) == 1 and not any(pl.part for pl in app[0].placements)
    assert any(m["action"] == "dense" for m in pg.moves)
