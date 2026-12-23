"""r2a round 3: the layout defects builder C's end-to-end golden run found (B's DocSpecs through A's layout, every gate), each as a test
on the shapes that failed there: text columns that wrap in full, the owner's precision rules under L7, no near-empty page, value chains
with B's stage words, narrow KPI tiles with lakh-crore values, lanes with long part names."""
from app.theme_engine.layout import blocks as bl
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
from app.theme_engine.layout.scene import Scene, Text
from app.theme_engine.layout.table import TableSpec, measure_table, table_scene
from app.theme_engine.viz import diagram, flow, tiles

from . import r2a_fixtures as fx
from .r2a_golden import Block

WHAT = ("Karnataka Bank is engaged in providing a wide range of banking and financial services including retail banking, corporate "
        "banking and treasury operations across India.")


def _codes(sc):
    return sorted({f.code for f in checks.check_scene(sc)})


# ---- 1. tables: only the name column is capped at two lines ----

def test_text_columns_wrap_in_full_and_the_row_follows():
    t = TableSpec(["Company", "What it does", "Revenue"], [["Karnataka Bank", WHAT, "₹9,876 cr"], ["CSB Bank", "A bank.", "₹3,456 cr"]],
                  [False, False, True])
    sc = table_scene(t, 8.0, "members")
    assert checks.check_scene(sc) == []
    what = next(x for x, *_ in sc.walk() if isinstance(x, Text) and x.lines[0].startswith("Karnataka Bank is"))
    assert len(what.lines) >= 3 and what.role == "label"


def test_the_name_column_gets_two_lines_and_a_longer_name_is_still_reported():
    long = "Apollo Commercial Real Estate Finance Liquidating Trust"
    t = TableSpec(["Company", "Part", "Revenue", "P/E"], [[long, "Precision auto and engineered components makers", "₹1,234 cr", "12.3x"]],
                  [False, False, True, True])
    lay = measure_table(t, 8.0)
    assert lay.problems == [] and checks.check_scene(table_scene(t, 8.0)) == []
    narrow = TableSpec(t.head, t.rows, t.numeric)
    assert [f.code for f in checks.check_scene(table_scene(narrow, 2.6))].count("L1") >= 1


# ---- 2. L7: one precision per column per unit form; whole-printed margins exempt ----

def _column(cells, tags=None):
    t = TableSpec(["Name", "Value"], [[f"Co {i}", c] for i, c in enumerate(cells)], [False, True], tags=tags)
    return [f for f in checks.check_scene(table_scene(t, 6.0, "tbl")) if f.code == "L7"]


def test_l7_compares_within_a_unit_form():
    assert _column(["₹4,512 cr", "₹2.34 lakh cr", "₹9.5 cr", "₹36.04 lakh cr", "₹70,615 cr"]) == []
    assert _column(["$450 m", "$12.3 bn", "$1.23 tn"]) == []
    assert _column(["₹4,512 cr", "₹4,512.5 cr"])                 # real mixed precision within a form is still caught
    assert _column(["12.5%", "13.25%"])


def test_l7_exempts_margins_printed_whole_on_purpose():
    cells = [{"text": "13%", "value": 13.0, "kind": "pct", "state": "ok"}, {"text": "16.5%", "value": 16.5, "kind": "pct", "state": "ok"},
             {"text": "n.a.", "value": None, "kind": "pct", "state": "n.a."}]
    b = Block(kind="table", id="m", columns=[{"id": "name", "label": "Company", "numeric": False}, {"id": "m", "label": "Margin", "numeric": True}],
              rows=[{"name": f"Co {i}", "m": c} for i, c in enumerate(cells)])
    t = bl.table_spec(b)
    assert t.tags[0] == ["", "whole"] and t.tags[1] == ["", ""]
    assert [f for f in checks.check_scene(table_scene(t, 6.0, "m")) if f.code == "L7"] == []
    rounded = {"text": "13%", "value": 12.7, "kind": "pct", "state": "ok"}      # 12.7 printed "13%" is not whole on purpose
    assert bl.precision_tag(rounded) == ""
    assert _column(["13%", "16.5%"])                                           # untagged: still caught


# ---- 3. the paginator never leaves a near-empty page ----

def _dates():
    return LayoutBlock("cover_dates", kind="text", priority=3, paras=["Prices at the close of 11 Dec 2026; latest yearly figures to Mar 2026."],
                       min_h=0.2)


def test_a_small_block_after_the_cover_does_not_stand_alone():
    tiles_ = LayoutBlock("tiles", kind="tiles", priority=1, min_h=1.7, ideal_h=1.8, max_h=2.6, build=fx.VISUALS["kpi_tiles"])
    chain = LayoutBlock("chain", min_h=4.47, build=fx.VISUALS["value_chain"])
    nxt = SectionSpec("how", "How to read", "H.", [LayoutBlock("legend", priority=1, min_h=3.0, build=fx.VISUALS["icons"])])
    pg = paginate([SectionSpec("cover", "Cover", "H.", [tiles_, chain, _dates()]), nxt])
    pages = compose(pg)
    assert all(p.meta["fill"] >= tk.MIN_FILL for p in pages), [(p.meta["sections"], p.meta["fill"]) for p in pages]
    assert not any({pl.block for pl in p.placements} == {"cover_dates"} for p in pg.pages)
    assert checks.check(pages, pagination=pg) == []


def test_a_secondary_block_left_alone_folds_onto_the_next_page():
    big = LayoutBlock("v", priority=1, min_h=5.0, build=fx.VISUALS["icons"])
    sec = SectionSpec("s", "S", "H.", [big, _dates()])
    nxt = SectionSpec("n", "N", "H.", [LayoutBlock("w", priority=1, min_h=2.5, build=fx.VISUALS["seasonality"])])
    pg = paginate([sec, nxt])
    # (changed on purpose, design, 13 Dec: a secondary block (priority 3) that does not fit goes to the appendix, never onto another
    # section's page or a page of its own; a line of priority 4 or more still folds onto the next page's lead visual)
    assert [p.kind for p in pg.pages] == ["section", "section", "appendix"] and ("appendix", "cover_dates") in [
        (m["action"], m.get("block")) for m in pg.moves]
    pg = paginate([SectionSpec("s", "S", "H.", [big, LayoutBlock("cover_dates", kind="text", priority=4, paras=_dates().paras, min_h=0.2)]), nxt])
    assert len(pg.pages) == 2 and all(p.fill() >= tk.MIN_FILL for p in pg.pages)
    assert any(m["action"] == "fold" for m in pg.moves)
    assert [pl.block for pl in pg.pages[1].placements] == ["w", "cover_dates"]       # under the next page's lead visual (L6 kept)
    assert checks.check(compose(pg), pagination=pg) == []


def test_split_tables_leave_no_thin_last_part():
    sec = SectionSpec("s", "S", "H.", [LayoutBlock("v", priority=1, min_h=2.5, build=fx.VISUALS["seasonality"]),
                                       LayoutBlock("t", kind="table", table=fx.table(24))])       # (24 rows since R210: 21 now fit one page, the figures' headers on fewer lines)
    pg = paginate([sec])
    assert all(p.fill() >= tk.MIN_FILL for p in pg.pages), [round(p.fill(), 2) for p in pg.pages]
    parts = [pl.part for p in pg.pages for pl in p.placements if pl.block == "t"]
    assert parts[0][0] == 0 and parts[-1][1] == 24 and all(b - a >= tk.MIN_PART_ROWS for a, b in parts)
    assert checks.check(compose(pg), pagination=pg) == []


def test_appendix_parts_are_even_and_none_is_thin():
    from app.theme_engine.layout.paginate import _Paginator
    t = TableSpec(["Company", "Part", "Revenue"], [[f"Company {i}", (WHAT if i % 7 == 0 else "A part"), f"₹{1000 + i:,} cr"] for i in range(61)],
                  [False, False, True])
    parts = _Paginator.even_parts(t, tk.CONTENT_W)
    assert parts[0][0] == 0 and parts[-1][1] == 61 and all(b - a >= tk.MIN_PART_ROWS for a, b, _h in parts)
    assert all(h <= tk.CONTENT_H + 1e-6 for *_x, h in parts) and min(h for *_x, h in parts) >= tk.MIN_FILL * tk.CONTENT_H


# ---- 4. visuals ----

STAGES = [{"name": n, "text": "They earn from product sales, and what sets this layer apart is the brands and the doctors they reach.",
           "sub": f"{k} companies counted"} for k, n in enumerate(["Large-scale outsourcing and managed services",
                                                                    "Mid-tier digital engineering and cloud services", "Engineering R&D services",
                                                                    "Software product licences and platforms",
                                                                    "IT infrastructure, cloud and systems integration",
                                                                    "Healthcare and digital business process services",
                                                                    "Business process outsourcing", "Data centres, hosting and networks",
                                                                    "Makers of their own products"], 3)]


def test_value_chain_with_many_worded_stages_fits_a_page():
    lb = bl.to_layout_block(Block(kind="value_chain", id="chain", visual=True, rows=STAGES))
    need = lb.need(tk.CONTENT_W)
    assert need <= tk.CONTENT_H
    sc = lb.build(w=tk.CONTENT_W, h=need)
    assert checks.check_scene(sc) == [] and sc.meta.get("orientation") in ("grid", None)
    for few in (STAGES[:4], STAGES[:6]):
        for h in (3.0, 3.6, 4.4):
            sc = flow.value_chain(few, w=tk.CONTENT_W, h=h)
            assert "L5" not in _codes(sc)            # the stage words never run into the how-to-read line


def test_narrow_kpi_tiles_with_lakh_crore_values_and_long_labels():
    ts = [{"label": "Revenue, sum", "value": "₹10.27 lakh cr", "sub": "20 companies"},
          {"label": "Three largest, share of market value", "value": "62.1%"},
          {"label": "Median ROE", "value": "13.6%"}, {"label": "Members", "value": "20"}]
    for w in tk.WIDTH_CLASSES.values():
        sc = tiles.kpi_tiles(ts, w=w, h=3.6 if w < 6 else 1.9)
        assert checks.check_scene(sc) == [], (w, [f.message for f in checks.check_scene(sc)])
    assert tiles.kpi_tiles(ts, w=5.0, h=3.6).meta["tiles_per_row"] <= 2


def test_lanes_with_long_part_names_keep_them_on_two_lines():
    lanes_ = [{"title": t, "sub": "HDFC Bank, ICICI Bank, Axis Bank, Kotak Mahindra Bank", "steps": []}
              for t in ["Regional and mid-sized banks (smaller)", "Large-scale outsourcing and managed services",
                        "Higher-risk growth and turnaround private banks"]]
    for w in tk.WIDTH_CLASSES.values():
        sc = diagram.lanes(lanes_, w=w, h=3.6)
        assert checks.check_scene(sc) == [], (w, [f.message for f in checks.check_scene(sc)])
        assert sum(1 for x, *_ in sc.walk() if isinstance(x, Text) and x.lines and x.lines[0].startswith("HDFC Bank")) == 3


def test_placed_heights_are_ones_the_visual_draws_whole_at():
    lb = bl.to_layout_block(Block(kind="value_chain", id="chain", visual=True, rows=STAGES[:5]))
    for w in (tk.CONTENT_W, 7.93):
        assert lb.draws(w, lb.ideal(w)) and lb.draws(w, lb.need(w))
    assert isinstance(lb.build(w=7.93, h=lb.ideal(7.93)), Scene)


def test_the_matrix_reads_bs_lens_shape():
    # B's lens matrix (release 3): columns in meta["cols"] as {"id", "name"}, rows in meta["rows"] with "marks" of "●" cells
    b = Block(kind="matrix", id="lens_who_sells_what", visual=True, title="Who sells what", meta={
        "cols": [{"id": "life", "name": "Life insurance"}, {"id": "health", "name": "Health"}, {"id": "re", "name": "Reinsurance"}],
        "rows": [{"key": "LICI", "name": {"text": "Life Insurance Corporation Of India", "name": "LICI"}, "marks": {"life": {"text": "●"}}},
                 {"key": "STAR", "name": {"text": "Star Health"}, "marks": {"health": {"text": "●", "basis": "layer"}}}]})
    for cls in tk.WIDTH_CLASSES:
        sc = bl.scene_for(b, cls)
        assert checks.check_scene(sc) == []
        assert [d.member for d in sc.dropped] == ["Reinsurance"]
        assert sum(1 for x, *_ in sc.walk() if getattr(x, "role", "") == "cat:0") == 2
