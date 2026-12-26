"""r2c: builder B's visual blocks (docs/spec.py: items in meta, each number beside its display cell) mapped onto builder A's row shapes
(layout/blocks.py), on B's own documents for the synthetic themes with a primer (every section and every visual kind B makes). Every
visual becomes one of A's visuals with rows to draw, and every number a visual prints is the model's display string (a cell's text)."""
from app.theme_engine import serve_web as W
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from tests.theme_engine import r2b_fixtures as F

A_KINDS = {"share_bars", "layer_bars", "seasonality", "kpi_tiles", "value_chain", "money_flow", "ownership", "valuation_dots", "time_lines",
           "icons", "lanes", "nodes", "segment_mix", "who_sells_what",
           "margin_growth",       # (changed on purpose, design, 13 Dec: a part's page shows where its companies stand, B's scatter)
           "small_multiples", "scorecard", "treemap", "margin_waterfall",  # (changed on purpose, design, 13 Dec, round 2: five-year trends, a
# scorecard, a treemap, the margin bridge)
           "part_steps",          # (changed on purpose, ui197: the guide's parts with their own steps, a lane a part, never one line of parts)
           "value_map", "profit_pool", "part_share", "parts_flow", "hundred_note", "year_dial",      # (changed on purpose, deck241: the approved
# pictures, viz/bold.py)
           "icon_cards", "step_flow"}   # (changed on purpose, guide201: the explainer's cards led by drawn icons, and its illustrated steps)


def visuals():
    for name, model in F.synthetic():
        for kind, sp in web.all_three(model, None, None, F.primer_for(model)).items():
            for s in to_json(sp)["sections"]:
                for b in s["blocks"]:
                    if b["visual"]:
                        yield name, kind, b


def cell_texts(x, out):
    if isinstance(x, dict):
        if isinstance(x.get("text"), str) and x.get("ref"):
            out.add(x["text"])
        for v in x.values():
            cell_texts(v, out)
    elif isinstance(x, list):
        for v in x:
            cell_texts(v, out)
    return out


def test_every_visual_b_makes_becomes_one_of_as_with_rows_and_the_models_strings():
    kinds = set()
    for name, doc, b in visuals():
        ab = W.a_block(b)
        kinds.add(b["kind"])
        assert ab.kind in A_KINDS, (name, doc, b["kind"])
        assert ab.rows, (name, doc, b["id"])
        texts = cell_texts(b["meta"], set())
        for r in ab.rows:
            for v in r.values():
                if isinstance(v, dict) and "value" in v and v.get("value") is not None:
                    assert v.get("text") in texts, (b["id"], v)         # a plotted number prints its cell's text, never A's format
        assert ab.title == b["title"] and ab.how_to_read == b["how_to_read"]
    # every kind B's documents make here is mapped (the synthetic themes with a primer show every section)
    # (changed on purpose, design, 13 Dec: a part has a page of its own from OWN_MIN companies counted and the synthetic themes' parts are
    # smaller, so their documents draw no share bars; share bars are still mapped, as below)
    assert {"kpi_tiles", "value_chain", "layer_bars", "valuation_dots", "seasonality", "time_line", "ownership_bars", "icons",
            "event_line", "money_flow", "lanes", "nodes"} <= kinds
    k, rows, _ = W._adapt("share_bars", {"items": [{"name": "A", "value": 2.0, "cell": {"text": "₹2 cr", "ref": "r", "value": 2.0}}]}, "")
    assert (k, rows) == ("share_bars", [{"name": "A", "value": {"value": 2.0, "text": "₹2 cr"}}])


def test_the_mapping_by_kind():
    c = {"text": "20%", "ref": "x", "value": 20.0}
    k, rows, meta = W._adapt("layer_bars", {"layers": [{"name": "Cells", "median": 20.0, "lo": 18.0, "hi": 22.0, "n": 5, "cells": {"median": c}}],
                                            "members": ["cells"], "dropped": []}, "")
    assert (k, rows, meta) == ("layer_bars", [{"name": "Cells", "median": {"value": 20.0, "text": "20%"}, "lo": 18.0, "hi": 22.0, "n": 5}], {})
    k, rows, _ = W._adapt("time_line", {"points": [{"label": "Mar 2026", "value": 13.9, "cell": c}]}, "Margin")
    assert (k, rows) == ("time_lines", [{"series": "Margin", "label": "Mar 2026", "value": {"value": 13.9, "text": "20%"}}])
    k, rows, meta = W._adapt("money_flow", {"items": [{"title": {"text": "Buyers"}, "text": {"text": "They buy."}}],
                                            "flows": [{"a": 0, "b": 1, "text": {"text": "Goods"}}]}, "")
    assert (k, rows, meta["flows"]) == ("money_flow", [{"title": "Buyers", "text": "They buy."}], [{"a": 0, "b": 1, "text": "Goods"}])
    k, rows, _ = W._adapt("icons", {"claims": True, "items": [{"side": "risk", "claim": {"text": "Rates rise."}, "tag": "Rates",
                                                                "cite": [{"text": "RBI, "}, {"text": "5 Dec 2026", "ref": "d"}]}]}, "")
    # (changed on purpose, design, 13 Dec: a claim has no title line; its tag leads the line under it, with the date and outlet)
    assert rows == [{"title": "", "text": "Rates rise.", "sub": "Rates: RBI, 5 Dec 2026", "badge": ""}]
    # a badge is a number or a short mark in builder A's round badge, never a word (a word would not fit it: L1, L3)
    _k, rows, _ = W._adapt("icons", {"items": [{"badge": "Counted", "title": {"text": "Counted"}, "text": {"text": "In every total."}},
                                               {"badge": "n.m.", "title": {"text": "n.m."}, "text": {"text": "Not meaningful."}},
                                               {"badge": "1", "title": {"text": "One"}, "text": {"text": "x"}}]}, "")
    assert [r["badge"] for r in rows] == ["", "", "1"]
    _k, rows, _ = W._adapt("icons", {"claims": True, "items": [{"side": "tailwind", "claim": {"text": "Demand grows."}, "cite": []}]}, "")
    # (changed on purpose, design, 13 Dec: a claim has no title line; the side is the column it is in)
    assert rows[0]["title"] == "" and rows[0]["text"] == "Demand grows." and rows[0]["badge"] == ""
    _k, rows, _ = W._adapt("event_line", {"items": [{"date": {"text": "5 Dec 2026", "ref": "d"}, "name": {"text": "A", "name": "A"},
                                                     "kind": {"text": "Corporate action"}}]}, "")
    assert rows == [{"title": "5 Dec 2026", "text": "A", "sub": "Corporate action", "badge": ""}]
    k, rows, _ = W._adapt("ownership_bars", {"bars": [{"name": "A", "parts": [{"label": "Promoters", "value": 43.0, "cell": c}]}]}, "")
    assert (k, rows) == ("ownership", [{"company": "A", "label": "Promoters", "value": {"value": 43.0, "text": "20%"}}])
    # a block already in A's row shapes is passed as it is
    ab = W.a_block({"kind": "share_bars", "id": "x", "visual": True, "rows": [{"name": "A", "value": 1.0}], "meta": {"top_n": 3}})
    assert ab.rows == [{"name": "A", "value": 1.0}] and ab.meta == {"top_n": 3}


def test_a_document_as_as_layout_reads_it_tables_text_appendix_and_tall_visuals_in_parts():
    from app.theme_engine import bridge as B
    lanes = [{"name": f"Part {i}", "text": {"text": "x"}, "items": [{"text": f"Co {i}{k}", "name": f"S{i}{k}"} for k in range(3)], "sub": []}
             for i in range(30)]
    spec = {"kind": "analysis", "theme_id": "t", "sections": [
        {"id": "a", "title": "A", "headline_spans": [{"text": "Head"}], "blocks": [
            {"kind": "lanes", "id": "lanes", "visual": True, "title": "Lanes", "meta": {"lanes": lanes}},
            {"kind": "table", "id": "t", "columns": [{"id": "n", "label": "N", "numeric": True}],
             "rows": [{"key": "S0", "cells": {"n": {"text": "5", "ref": "r", "value": 5}}}]},
            {"kind": "text", "id": "w", "rows": [{"key": "w", "spans": [{"text": "Five "}, {"text": "5", "ref": "r"}, {"text": " of them."}]}]}]},
        {"id": "appendix", "kind": "appendix", "title": "Appendix", "blocks": [
            {"kind": "table", "id": "companies", "columns": [{"id": "n"}], "rows": [], "meta": {"appendix": True}}]}]}
    sp = B.a_spec(spec)
    assert [s.id for s in sp.sections] == ["a"] and sp.required == ["a"] and sp.appendix_blocks == ["companies"]
    ids = [b.id for b in sp.sections[0].blocks]
    parts = [b for b in sp.sections[0].blocks if b.kind == "lanes"]
    assert len(parts) > 1 and ids[0] == "lanes" and all(i.startswith("lanes") for i in ids[:len(parts)])          # 30 lanes: in parts
    # (changed on purpose, design, 13 Dec: no "continued" anywhere; the later parts carry on untitled)
    assert sum(len(p.rows) for p in parts) == 30 and parts[1].title == ""
    # (changed on purpose, ui197: a lane carries its companies as chips and its count; the parts page draws them)
    assert parts[0].rows[0] == {"title": "Part 0", "sub": "Co 00, Co 01, Co 02", "steps": [], "chips": ["Co 00", "Co 01", "Co 02"], "count": ""}
    t = next(b for b in sp.sections[0].blocks if b.id == "t")
    assert t.rows == [{"n": {"text": "5", "ref": "r", "value": 5}}] and not t.visual
    assert next(b for b in sp.sections[0].blocks if b.id == "w").rows == [{"text": "Five 5 of them."}]
    assert sp.sections[0].blocks[-1].id == "companies" and sp.sections[0].blocks[-1].meta == {"appendix": True}
    assert sp.sections[0].headline == "Head"
    # unsplit: as given
    assert len([b for b in B.a_spec(spec, split=False).sections[0].blocks if b.kind == "lanes"]) == 1


def test_the_lens_visuals_segment_mix_and_who_sells_what():
    from app.theme_engine import bridge as B
    c = {"text": "88.9%", "ref": "family:insurance:seg:life:revenue:share", "value": 88.9}
    ab = B.a_block({"kind": "segment_mix", "id": "mix", "visual": True, "title": "Segment mix: Insurers",
                    "meta": {"items": [{"key": "life", "name": "Life insurance", "value": 88.9, "cell": c}]}})
    assert ab.kind == "segment_mix" and ab.rows == [{"group": "Segment mix: Insurers", "name": "Life insurance", "value": {"value": 88.9, "text": "88.9%"}}]
    assert ab.meta == {"share": False, "unit": "%"}
    ab = B.a_block({"kind": "matrix", "id": "wsw", "visual": True, "title": "Who sells what",
                    "meta": {"cols": [{"id": "life", "name": "Life insurance"}, {"id": "health", "name": "Health"}],
                             "rows": [{"key": "LICI", "name": {"text": "LIC", "name": "LICI"}, "marks": {"life": {"text": "●", "basis": "layer"}}}],
                             "dropped": []}})
    assert ab.kind == "who_sells_what" and ab.rows == [{"name": "LIC", "cells": {"life": True}}]
    assert ab.columns == [{"id": "life", "label": "Life insurance"}, {"id": "health", "label": "Health"}] and "columns" not in ab.meta
