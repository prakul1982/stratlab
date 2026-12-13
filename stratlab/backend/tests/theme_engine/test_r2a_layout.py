"""r2a: tokens, measurement, grid, paginator (stress pages) and the layout gates on a clean document."""
import pytest

from app.theme_engine.layout import checks, grid
from app.theme_engine.layout import measure as ms
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
from app.theme_engine.layout.table import measure_table

from .r2a_fixtures import VISUALS, stress_sections, table


def test_tokens_match_the_plan_and_palette_is_colour_blind_safe():
    assert (tk.PAGE_W, tk.PAGE_H, tk.MARGIN, tk.COLUMNS, tk.GUTTER) == (13.333, 7.5, 0.6, 12, 0.2)
    # (changed on purpose, design, 13 Dec: the action title is a sentence on up to two lines, set at 20 pt, display 28 pt)
    assert [tk.DISPLAY, tk.TITLE, tk.HEADING, tk.BODY, tk.SMALL, tk.FLOOR] == [28, 20, 15, 12, 11, 11]
    assert abs(tk.BASELINE * 72 - 6) < 1e-9 and tk.T["space_pt"] == [4, 8, 12, 16, 24, 32]
    rep = tk.palette_report()
    assert rep["ok"], rep
    assert set(rep["pairs"]) == {"normal", "protan", "deutan", "tritan"}
    # v1's categorical palette is not: blue and purple merge under protanopia
    assert not tk.palette_report(["1F4FB5", "1E8A80", "B4500F", "6E4FA8", "A67C12", "3B7A2F", "A33D5E", "5E6B7F"])["ok"]
    assert tk.category(99) == tk.C["rest"]


def test_measure_uses_real_fonts_and_never_goes_under_the_floor():
    assert ms.width("WWWW", 12) > ms.width("iiii", 12) > 0
    assert ms.width("1111", 11) == pytest.approx(ms.width("8888", 11))          # tabular numerals
    assert ms.face("Revenue क") == "TE-Fb" and ms.face("Revenue") == "TE-Sans"
    lines = ms.wrap("a long sentence that must wrap onto more than one line here", 12, 1.5)
    assert len(lines) > 1 and all(ms.width(l, 12) <= 1.5 for l in lines)
    assert ms.fit(["short"], 3, 1, 15) == 15
    assert ms.fit(["word " * 400], 2, 0.5, 15) is None                           # never under 11 pt: the caller must move it
    assert ms.fit(["word " * 30], 3, 1.2, 15) >= tk.FLOOR


def test_grid_columns_and_gutters():
    full = grid.columns(0, 12)
    assert full.w == pytest.approx(tk.CONTENT_W)
    a, b = grid.columns(0, 8), grid.columns(8, 4)
    assert b.x - a.right == pytest.approx(tk.GUTTER)
    assert grid.on_grid(b.x) and grid.on_grid(a.right)
    with pytest.raises(ValueError):
        grid.columns(10, 4)


def test_numbers_get_their_measured_width_and_never_wrap():
    t = table(8)
    t.rows[0][2] = "12.1-15.3% to 18.4-22.9%"
    lay = measure_table(t, 8)
    assert lay.widths[2] >= ms.width(t.rows[0][2], t.size)
    assert not lay.problems


def test_stress_document_paginates_cleanly():
    pg = paginate(stress_sections(40))
    pages = compose(pg)
    findings = checks.check(pages, pg, required=["cover", "share", "season", "money"])
    assert [f for f in findings if f.severity == "P0"] == []
    assert [f.code for f in findings] == []
    splits = [m for m in pg.moves if m["action"] == "split"]
    assert splits and all(m["rows"][1] - m["rows"][0] >= tk.MIN_PART_ROWS for m in splits)
    parts = [pl.part or (0, 40) for p in pg.pages for pl in p.placements if pl.block == "tbl"]
    assert parts[0][0] == 0 and parts[-1][1] == 40 and all(b - a >= tk.MIN_PART_ROWS for a, b in parts)
    assert all(parts[i][1] == parts[i + 1][0] for i in range(len(parts) - 1))
    # the header repeats on every part
    heads = [[" ".join(t.lines) for t, *_ in (x for x in s.walk()) if getattr(t, "role", "") == "head"] for s in pages]
    assert sum(1 for h in heads if "Company" in h) == len(parts)
    assert all(p.meta["fill"] >= tk.MIN_FILL for p in pages)
    # (changed on purpose, design, 13 Dec: a table that does not fit beside its picture goes to the appendix, so the third page is the
    # picture alone, full width)
    assert [p.meta["template"] for p in pages][:3] == ["tiles_visual", "split_8_4", "full"]


def test_a_table_never_leaves_fewer_than_five_rows_on_a_page():
    pg = paginate([SectionSpec("s", "Table", "A table.", [LayoutBlock("v", priority=1, min_h=4.0, build=VISUALS["share_bars"]),
                                                          LayoutBlock("t", kind="table", table=table(9))])])
    parts = [pl.part for p in pg.pages for pl in p.placements if pl.block == "t"]
    parts = [p or (0, 9) for p in parts]
    assert parts == [(0, 9)] or all(b - a >= 5 for a, b in parts)


def test_overflow_order_secondary_then_short_labels_then_appendix():
    long_name = ("The Extremely Long Named Holding Company of Consolidated Industrial and Commercial Enterprises of the Western and "
                 "Southern Regions {i} Limited")
    secs = [SectionSpec("s", "Section", "Headline.", [
        LayoutBlock("lead", priority=1, min_h=3.4, build=VISUALS["share_bars"]),
        LayoutBlock("aside", priority=3, min_h=2.5, build=VISUALS["layer_bars"]),
        LayoutBlock("names", kind="table", table=table(3, short=True, name=long_name), splittable=False),
        LayoutBlock("huge", kind="table", table=table(60), splittable=False),
        LayoutBlock("tiny", kind="table", table=table(2), splittable=False, priority=3),
    ])]
    pg = paginate(secs)
    acts = [(m["action"], m.get("block")) for m in pg.moves]
    assert ("appendix", "aside") in acts      # (changed on purpose, design, 13 Dec: a secondary block past its page goes to the appendix)
    assert ("shorten", "names") in acts
    assert ("appendix", "huge") in acts
    app = [p for p in pg.pages if p.kind == "appendix"]
    assert app and app[0].placements[0].block == "huge"
    pages = compose(pg)
    assert any("Co 0" in " ".join(getattr(t, "lines", [])) for p in pages for t, *_ in p.walk())


def test_small_appendix_tables_share_a_page_and_thin_pages_merge():
    blocks = [LayoutBlock(f"a{i}", kind="table", table=table(2), splittable=False, appendix=True) for i in range(3)]
    secs = [SectionSpec("x", "Thin", "Little here.", [LayoutBlock("v", priority=1, min_h=1.2, max_h=1.4, build=VISUALS["kpi_tiles"])],
                        mergeable=True),
            SectionSpec("y", "Thin too", "And here.", [LayoutBlock("w", priority=1, min_h=1.2, max_h=1.4, build=VISUALS["kpi_tiles"])],
                        mergeable=True)]
    pg = paginate(secs)
    assert len(pg.pages) == 1 and pg.pages[0].sections == ["x", "y"]
    p = paginate([SectionSpec("z", "Z", "Z.", [LayoutBlock("big", priority=1, min_h=5.0, build=VISUALS["share_bars"])] + blocks)])
    p._appx = [pp for pp in p.pages if pp.kind == "appendix"]
    assert len(p._appx) == 1 and len(p._appx[0].placements) == 3
