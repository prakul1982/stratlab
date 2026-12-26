"""r2a round 2: the mapping from the shared contracts (Block, DocSection, DocSpec) to the paginator's LayoutBlock / SectionSpec, with
hand-made Blocks of every kind: each maps, lays out on pages with no layout finding, prints the display strings it was given, and an
unknown visual is reported rather than dropped."""
import pytest

from app.theme_engine import contracts
from app.theme_engine.layout import blocks as bl
from app.theme_engine.layout import checks
from app.theme_engine.layout import tokens as tk
from app.theme_engine.layout.paginate import compose, paginate
from app.theme_engine.layout.scene import Text

from . import r2a_fixtures as fx

R2_FIELDS = {"title": "", "columns": [], "meta": {}, "visual": False}

if all(f in contracts.Block.model_fields for f in R2_FIELDS):
    Block = contracts.Block
else:                       # builder B's additive release-2 fields (lane-r2b 40ff927b) are not on this branch's contract yet
    class Block(contracts.Block):
        title: str = ""
        columns: list[dict] = []                  # noqa: RUF012 (pydantic copies defaults)
        meta: dict = {}                          # noqa: RUF012
        visual: bool = False


def cellv(v, d, ref=""):
    return {"value": v, "display": d, "ref": ref}


def _q(i):
    return {"label": f"Q{i % 4 + 1} FY{24 + i // 4}", "value": cellv(100.0 + i * 5, f"{100 + i * 5:,}"), "q": i % 4 + 1}


BLOCKS = {
    "share_bars": Block(kind="share_bars", id="share", visual=True, priority=1, span=8,
                        rows=[{"name": r["name"], "value": None if r["value"] is None else cellv(r["value"], f"{r['value']:.1f}%")} for r in fx.SHARES],
                        meta={"top_n": 6}),
    "layer_bars": Block(kind="layer_bars", id="layers", visual=True, span=4,
                        rows=[{"name": l["name"], "median": None if l["median"] is None else cellv(l["median"], f"{l['median']:.1f}%"),
                               "lo": l.get("lo"), "hi": l.get("hi"), "n": l.get("n")} for l in fx.LAYERS]),
    "seasonality": Block(kind="seasonality", id="season", visual=True, rows=[_q(i) for i in range(8)]),
    "kpi_tiles": Block(kind="kpi_tiles", id="tiles", visual=True, priority=1, rows=[{**t, "value": cellv(None, t["value"])} for t in fx.TILES]),
    "value_chain": Block(kind="value_chain", id="chain", visual=True, rows=fx.CHAIN),
    "money_flow": Block(kind="money_flow", id="money", visual=True, rows=fx.ACTORS, meta={"flows": fx.FLOWS}),
    "segment_mix": Block(kind="segment_mix", id="mix", visual=True, span=6,
                         rows=[{"group": g["name"], "name": p["name"], "value": p["value"]} for g in fx.MIX for p in g["parts"]]),
    "ownership": Block(kind="ownership", id="own", visual=True, span=6,
                       rows=[{"company": h["name"], **r} for h in fx.HOLDERS for r in h["rows"]] + [{"company": "Unfiled Ltd"}]),
    "margin_growth": Block(kind="margin_growth", id="scatter", visual=True, rows=fx.SCATTER, how_to_read="Right grew faster; up earns more."),
    "valuation_dots": Block(kind="valuation_dots", id="pe", visual=True,
                            rows=[{"group": r["name"], **m} for r in fx.DOTS for m in r["members"]],
                            meta={"medians": {"Branded makers": cellv(55.0, "55.0x")}, "theme_median": cellv(60.0, "60.0x"), "metric": "P/E"}),
    "time_lines": Block(kind="time_lines", id="pe_line", visual=True,
                        rows=[{"series": s["name"], **p, "value": p["value"] if p["value"] is None else cellv(p["value"], f"{p['value']:.1f}x")}
                              for s in fx.PE for p in s["points"]], meta={"unit": "x"}),
    "margin_waterfall": Block(kind="margin_waterfall", id="fall", visual=True, rows=fx.STEPS, excluded_note="Exceptional items are not filed."),
    "who_sells_what": Block(kind="who_sells_what", id="sells", visual=True,
                            columns=[{"id": f"p{i}", "label": p} for i, p in enumerate(fx.PRODUCTS)],
                            rows=[{"name": r["name"], "cells": {f"p{fx.PRODUCTS.index(k)}": v for k, v in r["cells"].items()}} for r in fx.SELLS]),
    "icons": Block(kind="icons", id="icons", visual=True, rows=fx.ITEMS),
    "lanes": Block(kind="lanes", id="lanes", visual=True, rows=fx.LANES),
    # (changed on purpose, ui197: the guide's parts with their own steps, a lane a part, drawn by the lanes)
    "part_steps": Block(kind="part_steps", id="part_steps", visual=True, rows=fx.LANES),
    "nodes": Block(kind="nodes", id="nodes", visual=True, rows=fx.ITEMS[:4]),
    # (changed on purpose, guide201: the guide's explainer: cards led by a drawn icon, and how a product is made as an illustrated flow)
    "icon_cards": Block(kind="icon_cards", id="icon_cards", visual=True, rows=[{**r, "icon": k} for r, k in zip(fx.ITEMS, ("factory", "truck",
                                                                                                                       "house", "shop", "bolt", "gear"))]),
    "step_flow": Block(kind="step_flow", id="step_flow", visual=True, rows=[{**r, "icon": k} for r, k in zip(fx.ITEMS[:6], ("mine", "kiln", "factory",
                                                                                                                          "bag", "truck", "house"))]),
    # design round 2: five-year small multiples, a heat scorecard and a treemap of segment shares
    "small_multiples": Block(kind="small_multiples", id="trend", visual=True,
                             rows=[{"group": g, "label": f"Mar {2021 + i}", "value": cellv(100.0 + i * k, f"{100 + i * k:,}")}
                                   for g, k in (("Branded makers", 12), ("Contract makers", 7), ("Parts", 3)) for i in range(5)]),
    "scorecard": Block(kind="scorecard", id="score", visual=True,
                       rows=[{"name": f"Part {i}", "cells": {"m": cellv(10.0 + i, f"{10 + i:.1f}%"), "g": cellv(5.0 - i, f"{5 - i:.1f}%")}}
                             for i in range(5)],
                       meta={"cols": [{"id": "m", "label": "EBITDA margin", "better": "higher"}, {"id": "g", "label": "Sales growth", "better": "higher"}]}),
    "treemap": Block(kind="treemap", id="tree", visual=True, span=6,
                     rows=[{"name": n, "value": cellv(v, f"{v:.0f}%")} for n, v in (("Rooms", 44.0), ("Pharmacy", 21.0), ("Diagnostics", 14.0),
                                                                                    ("Clinics", 11.0), ("Other", 10.0))]),
    # deck241: a hundred of sales in coins, the peers' circles, a comparison's measures face to face (each a page of its own)
    "coins": Block(kind="coins", id="coins", visual=True, how_to_read="A hundred coins.", rows=[{**x, "value": cellv(x["value"], x["display"])} for x in fx.COINS],
                   meta={"sign": "₹", "sub": "Each coin stands for one rupee in a hundred.", "kept": "Its net profit in the year"}),
    "peer_circles": Block(kind="peer_circles", id="circles", visual=True, how_to_read="A circle a company.",
                          rows=[{"name": x["name"], "x": cellv(x["x"], x["display_x"]), "y": cellv(x["y"], x["display_y"]), "size": x["size"],
                                 "me": bool(x.get("me"))} for x in fx.CIRCLES if x["x"] is not None],
                          meta={"x_label": "Return on capital employed", "y_label": "P/E", "unit": "%", "y_word": "P/E"}),
    "face_bars": Block(kind="face_bars", id="faces", visual=True, how_to_read="A row a measure.",
                       rows=[{"name": x["name"], "cells": [cellv(c["value"], c["display"]) for c in x["cells"]]} for x in fx.FACES],
                       meta={"names": ["Alpha", "Beta"], "sub": "Each pair of bars is on its own scale."}),
    "table": Block(kind="table", id="companies", splittable=True, priority=2,
                   columns=[{"id": "name", "label": "Company", "numeric": False}, {"id": "rev", "label": "Revenue ₹ cr", "numeric": True},
                            {"id": "m", "label": "EBITDA margin", "numeric": True}],
                   rows=[{"name": {"text": f"Company {i} Limited", "ref": f"co:C{i}:name"}, "rev": cellv(1000 + 37 * i, f"{1000 + 37 * i:,}"),
                          "m": cellv(10 + i * 0.37, f"{10 + i * 0.37:.1f}%")} for i in range(24)],
                   excluded_note="Two members have no filed figures.", meta={"short": {"Company 1 Limited": "Co 1"}}),
    "text": Block(kind="text", id="prose", priority=3, rows=[{"text": "The theme's members make room ACs and their parts."}]),
}


def _picture(kind: str) -> Block:
    """deck241: a large picture's block from its library fixture: its rows, and what it reads by name in the meta."""
    made = fx.VISUALS[kind]
    meta = {"lead": "What the picture shows, in a line.", **made.keywords}
    if kind == "price_profit":
        meta["line"] = made.args[0]
    return Block(kind=kind, id=f"big_{kind}", priority=1, how_to_read="How the picture reads.", rows=[dict(r) for r in made.args[-1]], meta=meta)


BLOCKS |= {k: _picture(k) for k in ("value_map", "profit_pool", "year_bubbles", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial")}


def _c(v, d):
    return {"value": v, "text": d}


# rel247: the company deck's drawings (viz/bold_account): the rows and the words they read, each with a loss or a missing figure among them
_DAYS = [{"label": f"Mar {y}", "cell": _c(float(d), str(d))} for y, d in ((2024, 40), (2025, 32), (2026, 25))]
ACCOUNT = {
    "parts_map": ([{"name": "Grey cement", "cell": _c(78.0, "78.0%")}, {"name": "Putty", "cell": _c(13.0, "13.0%")}, {"name": "Others", "cell": _c(9.0, "9.0%"), "rest": True}], {}),
    "coins_over": ([{"key": "costs", "name": "Running costs", "cell": _c(82.59, "₹82.59")}, {"key": "wear", "name": "Wear of equipment", "cell": _c(20.23, "₹20.23")}],
                   {"sign": "₹", "total": _c(102.82, "₹102.82"), "count": "Spent for every ₹100 billed", "under": "₹2.82 more than comes in", "beyond": "beyond it"}),
    "ground": ([{"label": f"Mar {y}", "top": _c(s_, f"₹{s_} cr"), "mid": None, "low": _c(p_, f"₹{p_} cr")} for y, s_, p_ in ((2024, 900, 40), (2025, 700, -60), (2026, 1100, 85))],
               {"names": ["Sales", "", "Net profit"], "style": "steps"}),
    "tracks": ([{"name": "Net margin", "own": _c(-2.8, "−2.8%"), "peer": _c(11.6, "11.6%"), "series": [8.9, 4.0, -2.8], "best": _c(8.9, "8.9%"), "best_on": "Mar 2024"},
                {"name": "ROCE", "own": _c(5.2, "5.2%"), "peer": None, "series": [], "best": None, "best_on": ""}],
               {"who": "Alpha", "peer": "The middle one of its peers", "span": "Mar 2024 to Mar 2026"}),
    "cash_flow": ([{"side": "in", "key": "cfo", "name": "Made by the business", "text": "cash from operations", "cell": _c(120.0, "₹120 cr")},
                   {"side": "out", "key": "capex", "name": "Equipment", "text": "capital spending", "cell": _c(70.0, "₹70 cr")},
                   {"side": "out", "key": "kept", "name": "Added to its cash", "text": "held at the year's end", "cell": _c(50.0, "₹50 cr")}],
                  {"total": _c(120.0, "₹120 cr"), "count": "Cash that came in", "under": "in the year to Mar 2026"}),
    "towers": ([{"side": "own", "key": "fixed_assets", "name": "Fixed assets", "text": "land and machines", "cell": _c(80.0, "₹80 cr")},
                {"side": "own", "key": "other_assets", "name": "Other assets", "text": "cash and dues", "cell": _c(20.0, "₹20 cr")},
                {"side": "paid", "key": "net_worth", "name": "Net worth", "text": "the shareholders' money", "cell": _c(100.0, "₹100 cr")}], {}),
    "day_squares": ([{"name": "Customers pay after", "text": "in days of sales", "cell": _c(25.0, "25"), "was": _c(40.0, "40"), "was_on": "Mar 2024", "series": _DAYS}], {}),
    "seats": ([{"name": "Load factor", "cell": _c(80.3, "80.3%"), "when": "Sep 2026", "share": True}, {"name": "Yield", "cell": _c(6.3, "6.3"), "when": "Sep 2026", "series": _DAYS}], {}),
    "hundred_shares": ([{"name": "Promoters", "cell": _c(60.0, "60.0%"), "was": _c(65.0, "65.0%"), "was_on": "Dec 2024", "series": [65.0, 60.0], "hot": True},
                        {"name": "Public", "cell": _c(40.0, "40.0%"), "was": None, "was_on": "", "series": [40.0]}], {}),
    "dated_line": ([{"on": f"2026-{m:02d}-10", "date": f"10 {n} 2026", "name": "Results", "text": "Results filed", "key": "results" if m % 2 else ""}
                    for m, n in ((5, "May"), (8, "Aug"), (11, "Nov"))], {}),
}
BLOCKS |= {k: Block(kind=k, id=f"account_{k}", priority=1, how_to_read="How the picture reads.", rows=rows, meta={"lead": "What the picture shows, in a line.", **meta})
           for k, (rows, meta) in ACCOUNT.items()}


def test_every_visual_kind_is_mapped():
    assert {k for k in BLOCKS if k not in ("table", "text")} == set(bl.VISUALS)


@pytest.mark.parametrize("kind", sorted(BLOCKS))
def test_each_block_maps_and_lays_out_cleanly(kind):
    b = BLOCKS[kind]
    lb = bl.to_layout_block(b)
    assert lb.id == b.id and lb.kind == ({"table": "table", "text": "text", "kpi_tiles": "tiles"}.get(kind, "visual"))
    assert lb.span == bl._span(b.span) and lb.priority == bl._priority(b.priority)
    # a section as B builds one: it leads with a visual (L6) and has more than one small block (L4: pages at least 45% full)
    other = BLOCKS["value_chain" if kind == "seasonality" else "seasonality"]
    blocks = [other, b] if lb.kind in ("table", "text") else [b, other]
    sec_spec = bl.to_section(contracts.DocSection(id="s", title="Section", headline="A headline.", blocks=blocks)) \
        if "headline" in contracts.DocSection.model_fields else bl.to_section(contracts.DocSection(id="s", title="Section", blocks=blocks))
    sec_spec.headline = "A headline."
    pg = paginate([sec_spec])
    pages = compose(pg)
    found = checks.check(pages, pagination=pg)
    assert found == [], [(f.code, f.message) for f in found]
    if lb.build:
        for cls in tk.WIDTH_CLASSES:
            sc = bl.scene_for(b, cls)
            assert checks.check_scene(sc) == [], (cls, [f.message for f in checks.check_scene(sc)])
            assert sc.id == b.id


def _texts(sc):
    return [" ".join(t.lines) for t, *_ in sc.walk() if isinstance(t, Text)]


def test_display_strings_and_options_reach_the_picture():
    sc = bl.scene_for(BLOCKS["share_bars"])
    assert "30.0%" in _texts(sc) and "Rest (8)" in _texts(sc)          # top_n=6 from meta, display strings from the cells
    sc = bl.scene_for(BLOCKS["time_lines"])
    assert sc.meta["headline"]["display"] == "45.2x" and "P/E 45.2x" in _texts(sc)
    sc = bl.scene_for(BLOCKS["valuation_dots"])
    assert "55.0x (n=5)" in _texts(sc) and sc.meta["theme_median"] == "60.0x"
    sc = bl.scene_for(BLOCKS["margin_growth"])
    assert sc.how_to_read == "Right grew faster; up earns more."
    sc = bl.scene_for(BLOCKS["margin_waterfall"])
    assert "Exceptional items are not filed." in _texts(sc)
    sc = bl.scene_for(BLOCKS["who_sells_what"], "wide")
    assert "Room ACs" in _texts(sc) and "55%" in _texts(sc)


def test_table_columns_cells_and_short_labels():
    t = bl.table_spec(BLOCKS["table"])
    assert t.head == ["Company", "Revenue ₹ cr", "EBITDA margin"] and t.numeric == [False, True, True] and t.name_col == 0
    assert t.rows[0] == ["Company 0 Limited", "1,000", "10.0%"] and t.short == {"Company 1 Limited": "Co 1"}
    sec = bl.to_section(contracts.DocSection(id="s", title="S", blocks=[BLOCKS["table"]]))
    assert [b.id for b in sec.blocks] == ["companies", "companies:note"] and sec.blocks[1].paras == ["Two members have no filed figures."]
    plain = Block(kind="table", id="t", rows=[{"Name": "A", "P/E": 12.5}])
    assert bl.table_spec(plain).numeric == [False, True]


def test_spans_priorities_and_heights():
    assert [bl._span(n) for n in (12, 9, 8, 7, 6, 5, 4, 3)] == ["full", "full", "wide", "wide", "half", "half", "narrow", "narrow"]
    assert [bl._priority(p) for p in (0, 1, 2, 3, 5)] == [2, 1, 2, 3, 3]
    own = Block(kind="seasonality", id="s", rows=[_q(0), _q(1)], min_h=3.3)
    assert bl.to_layout_block(own).min_h == 3.3
    tall = Block(kind="who_sells_what", id="m", rows=[{"name": f"C{i}", "cells": {"A": True}} for i in range(14)], meta={"cols": ["A"]})
    tl = bl.to_layout_block(tall)          # the floor is low; the measured fit gives 14 rows their height
    assert tl.need(tk.CONTENT_W) >= 14 * 0.26 and checks.check_scene(tl.build(w=tk.CONTENT_W, h=tl.need(tk.CONTENT_W))) == []
    assert bl.to_layout_block(Block(kind="table", id="a", meta={"appendix": True}, rows=[{"x": "1"}])).appendix


def test_unknown_visual_is_reported_not_dropped():
    b = Block(kind="sankey", id="odd", visual=True, rows=[{"a": 1}])
    sec = contracts.DocSection(id="s", title="S", blocks=[b])
    ss = bl.to_section(sec)
    ss.headline = "H."
    pg = paginate([ss])
    found = checks.check(compose(pg), pagination=pg)
    assert any(f.code == "L1" and "no visual named 'sankey'" in f.message for f in found)


def test_a_docspec_paginates_in_section_order():
    spec = contracts.DocSpec(kind="analysis", theme_id="air-conditioners", sections=[
        contracts.DocSection(id="cover", title="Air conditioners", blocks=[BLOCKS["kpi_tiles"], BLOCKS["value_chain"]]),
        contracts.DocSection(id="share", title="Who sells most", blocks=[BLOCKS["share_bars"], BLOCKS["layer_bars"]]),
        contracts.DocSection(id="mix", title="Segment mix", blocks=[BLOCKS["segment_mix"], BLOCKS["ownership"]]),
        contracts.DocSection(id="economics", title="Economics", blocks=[BLOCKS["margin_waterfall"], BLOCKS["table"]]),
    ])
    secs = bl.to_sections(spec)
    for s in secs:
        s.headline = f"{s.title}: the headline."
    assert [s.id for s in secs] == ["cover", "share", "mix", "economics"]
    pg = paginate(secs)
    pages = compose(pg)
    found = checks.check(pages, pagination=pg, required=["cover", "share", "mix", "economics"])
    assert found == [], [(f.code, f.subject, f.message) for f in found]
    assert pages[1].meta["template"] == "split_8_4" and pages[2].meta["template"] == "split_6_6"


def test_contract_fields_are_read_with_defaults():
    old = contracts.Block(kind="share_bars", id="s", rows=[{"name": "A", "value": 3.0}])
    lb = bl.to_layout_block(old)          # works on the contract without the release-2 fields too
    assert lb.title == "" and lb.build(w=6, h=2).id == "s"


def test_a_long_table_that_cannot_split_in_the_room_left_splits_from_the_next_page():
    # found by the mapping tests: a 24-row table after a 3 in visual went whole to the appendix and ran off its page
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec
    sec = SectionSpec("s", "S", "H.", [LayoutBlock("season", priority=1, min_h=3.0, build=fx.VISUALS["seasonality"]),
                                       LayoutBlock("tbl", kind="table", table=fx.table(24))])
    pg = paginate([sec])
    # (changed on purpose, design, 13 Dec: no "continued" pages; a table that does not fit beside its section's picture goes to the
    # appendix whole and is split there, each part a page of its own that fits, header repeated)
    assert ("appendix", "tbl") in [(m["action"], m.get("block")) for m in pg.moves]
    assert not any(p.kind == "continuation" for p in pg.pages)
    parts = [pl.part or (0, 24) for p in pg.pages for pl in p.placements if pl.block == "tbl"]
    assert parts[0][0] == 0 and parts[-1][1] == 24 and all(b - a >= 5 for a, b in parts)
    assert checks.check(compose(pg), pagination=pg) == []


def test_a_table_taller_than_a_page_in_the_appendix_is_split_across_appendix_pages():
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec
    sec = SectionSpec("s", "S", "H.", [LayoutBlock("season", priority=1, min_h=3.0, build=fx.VISUALS["seasonality"]),
                                       LayoutBlock("lede", kind="text", paras=["The full list is in the appendix."], min_h=0.3),
                                       LayoutBlock("all", kind="table", table=fx.table(45), appendix=True)])
    pg = paginate([sec])
    app = [p for p in pg.pages if p.kind == "appendix"]
    assert len(app) >= 2
    parts = [pl.part for p in app for pl in p.placements]
    assert parts[0][0] == 0 and parts[-1][1] == 45 and all(b - a >= 5 for a, b in parts)
    found = checks.check(compose(pg), pagination=pg)
    assert [f for f in found if f.severity == "P0"] == [], [(f.code, f.message) for f in found]


def test_visuals_ask_for_the_height_they_draw_whole_in():
    # found on the golden set: visuals ran off blocks sized by a declared minimum; the measured fit reserves what each one needs
    many = Block(kind="icons", id="i", visual=True, rows=[{"title": f"Part {i}", "text": "Makes and sells the parts this stage is named for, "
                                                                                       "to the makers of finished units."} for i in range(8)])
    lb = bl.to_layout_block(many)
    need = lb.need(tk.CONTENT_W)
    assert need > lb.min_h + 0.5 and checks.check_scene(lb.build(w=tk.CONTENT_W, h=need)) == []
    assert [f for f in checks.check_scene(lb.build(w=tk.CONTENT_W, h=lb.min_h)) if f.code == "L1"]
    assert lb.ideal(tk.CONTENT_W) >= need


def test_the_paginator_gives_back_unneeded_height_before_moving_a_block_on():
    # found on the golden set: KPI tiles at their ideal height pushed the value chain to its own page, leaving the cover 43% full
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec
    a = LayoutBlock("a", priority=1, min_h=1.7, ideal_h=2.6, build=fx.VISUALS["kpi_tiles"])
    b = LayoutBlock("b", min_h=3.0, build=fx.VISUALS["value_chain"])
    pg = paginate([SectionSpec("s", "S", "H.", [a, b])])
    assert len(pg.pages) == 1 and any(m["action"] == "compress" for m in pg.moves)
    pl = {p.block: p.box for p in pg.pages[0].placements}
    assert pl["a"].h >= 1.7 - 1e-6 and pl["b"].y >= pl["a"].bottom
    assert checks.check(compose(pg), pagination=pg) == []
