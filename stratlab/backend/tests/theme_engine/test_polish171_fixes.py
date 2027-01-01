"""polish171, part 2: global fixes found by reading the live hospital (31 pages) and private-bank (28 pages) engine decks, each with the
gate check that catches its class of problem (gates/design.py D13-D20, N4). Never per theme or company: each is shown on the golden set or
on a small built model, and each check is shown to fire on the problem it guards."""
import pytest

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import fmt, refs, web
from app.theme_engine.docs import spec as S
from app.theme_engine.docs.sections import chain as CH
from app.theme_engine.docs.sections import lens as LS
from app.theme_engine.gates import design as D
from app.theme_engine.model.build import prices_as_of
from app.theme_engine.narrative import blurbs as BL
from app.theme_engine.narrative import headlines as H
from app.theme_engine.narrative import text as T
from tests.theme_engine import r2b_fixtures as F


@pytest.fixture(scope="module")
def banks():
    model, about = F.golden("private-banks")
    return model, about, {k: to_json(v) for k, v in web.all_three(model, about).items()}


@pytest.fixture(scope="module")
def hospitals():
    model, about = F.golden("hospitals")
    return model, about, {k: to_json(v) for k, v in web.all_three(model, about).items()}


def _sec(doc, sid):
    return next(s for s in doc["sections"] if s["id"] == sid)


# ---------- 1. a median of fewer than three companies is never printed ----------
def test_a_median_of_one_or_two_companies_prints_few_reads_as_no_value_and_d13_fires_on_a_printed_one():
    model, about = F.golden("cement")                   # a part with one company that has a P/E
    docs = {k: to_json(v) for k, v in web.all_three(model, about).items()}
    thin = next(a for a in model.aggregates.values() if a.method == "median" and a.value is not None and 0 < a.n < 3)
    assert refs.display(model, thin.id) == fmt.TOO_FEW == "few" and refs.value(model, thin.id) is None
    assert not refs.usable(model, thin.id) and refs.display(model, thin.id + "#n") == str(thin.n)      # its count still prints
    fat = next(a for a in model.aggregates.values() if a.method == "median" and a.value is not None and a.n >= 3)
    assert refs.usable(model, fat.id)
    for kind, doc in docs.items():
        assert not D.thin_medians(model, kind, doc), kind
    # a document that printed the old number of a thin median is caught
    cell = {"text": fmt.show(thin.value, fmt.kind_of(thin.metric, thin.method, thin.unit)), "ref": thin.id}
    bad = {"sections": [{"id": "x", "headline_spans": [{"text": "Median "}, cell], "blocks": []}]}
    got = D.thin_medians(model, "analysis", bad)
    assert got and got[0].code == "D13" and got[0].severity == "P1"


def test_a_lens_measure_of_too_few_companies_says_so_in_the_lens_table_and_no_tile_shows_it(banks):
    model, _about, docs = banks
    rows = [k for k in LS.kpi_rows(LS.Ctx(model=model, kind="analysis")) if LS.too_few(model, k)]
    for k in rows:                              # the golden banks hold none; the rule is shown on the table builder either way
        assert not refs.usable(model, k["ref"])
    lens = _sec(docs["analysis"], "sector_lens")
    tiles = next(b for b in lens["blocks"] if b["kind"] == "kpi_tiles")
    for t in tiles["meta"]["tiles"]:
        if isinstance(t["value"], dict) and t["value"].get("ref"):
            assert refs.usable(model, t["value"]["ref"])


# ---------- 2. counts agree with their nouns ----------
def test_n4_reads_a_count_of_one_with_a_plural_and_the_templates_agree():
    assert "plural" in T.grammar("Median ROE 12.1%; 1 of the 8 measures are not disclosed")
    assert "plural" in T.grammar("Hospitals: 1 parts make it up")
    assert T.grammar("Median ROE 12.1%; 1 of the 8 measures is not disclosed") is None
    assert T.grammar("Q1 parts and 21 companies counted") is None and T.grammar("₹1 companies") is None
    assert "|part makes up|parts make up}" in H.PM and "|part makes it up|parts make it up}" in H.PMI
    assert "company owes more than its|companies owe more than their" in H.TEMPLATES["balance"][0]


# ---------- 3. the price date is the data's ----------
def test_the_price_date_is_the_latest_close_a_quorum_shares_and_d14_fires_otherwise(hospitals):
    assert prices_as_of(["2026-12-15"] * 44 + ["2026-12-14"] * 3 + ["2026-12-16", "2026-11-17"]) == "2026-12-15"
    assert prices_as_of(["2026-12-15"] * 20 + ["2026-12-12"] * 25) == "2026-12-15"
    assert prices_as_of(["2026-12-16", "2026-12-15", "2026-12-15"]) == "2026-12-16"
    assert prices_as_of([]) is None
    model, _about, docs = hospitals
    for kind, doc in docs.items():
        assert not D.price_date_findings(model, kind, doc), kind
    assert "{agg:co:<S>:close_date}" in H.TEMPLATES["price"][0]
    later = max(mc.figures.close.date for mc in model.companies.values() if mc.figures and mc.figures.close.date)
    off = model.model_copy(update={"header": model.header.model_copy(update={"prices_as_of": "2026-12-31"})})
    got = D.price_date_findings(off, "analysis", docs["analysis"])
    assert got and got[0].code == "D14" and later <= "2026-12-31"


# ---------- 4. a figure under check out of range prints n.m. ----------
def test_an_out_of_range_figure_under_check_prints_n_m_and_d15_fires_on_a_raw_one(hospitals):
    from app.theme_engine.contracts import FigureValue
    assert refs.out_of_range(-10880.0, "pct") and refs.out_of_range(5.0, "pct", ["invalid"]) and not refs.out_of_range(-12.2, "pct")
    assert refs.out_of_range(2000.0, "x") and not refs.out_of_range(60.0, "x")
    model, _about, docs = hospitals
    sym = sorted(model.companies)[0]
    mc = model.companies[sym]
    figs = mc.figures.model_copy(update={"figures": {**mc.figures.figures, "roe": FigureValue(key="roe", value=-10880.0, unit="%", state="check",
                                                                                                    flags=["invalid", "negative equity"], mark="check")}})
    m2 = model.model_copy(update={"companies": {**model.companies, sym: mc.model_copy(update={"figures": figs})}})
    assert refs.display(m2, f"co:{sym}:roe") == "n.m."
    raw = {"sections": [{"id": "appendix", "blocks": [{"kind": "table", "rows": [{"key": sym, "cells": {"roe": {"text": "−10,880.0%",
                                                                                                                "ref": f"co:{sym}:roe"}}}]}]}]}
    got = D.raw_marked(m2, "analysis", raw)
    assert got and got[0].code == "D15"
    for kind, doc in docs.items():
        assert not D.raw_marked(model, kind, doc)


# ---------- 5. the seasons on a page of their own; a lender's only when strong ----------
def test_the_seasons_are_a_page_of_their_own_and_a_lenders_only_when_strong(banks, hospitals):
    assert LS.strong_season([{"value": v} for v in (21.0, 24.5, 31.0, 23.5)])
    assert not LS.strong_season([{"value": v} for v in (24.2, 25.4, 27.0, 23.5)])
    model, _about, docs = banks
    assert model.lens.family in LS.LENDER_FAMILIES and model.lens.seasonality
    for kind, doc in docs.items():
        assert not any(b["id"].endswith("peer_shares") for s in doc["sections"] for b in s["blocks"])
        # the deck and the page leave a lender's weak season out; the guide keeps it on its lens page, beside the lines saying what is
        # not shown (a lender's lens page has no room for them)
        # (deck241: in a deck the seasons are a dial)
        assert any(b["kind"] in ("seasonality", "year_dial") for s in doc["sections"] for b in s["blocks"]) == (kind == "guide"), kind
    hmodel, _a, hdocs = hospitals
    season = _sec(hdocs["analysis"], "lens_season")
    assert [b["kind"] for b in season["blocks"]] == ["year_dial"] and "busiest quarter" in season["headline"]


def test_d20_fires_on_the_seasons_sharing_a_page():
    from app.theme_engine.layout.scene import Scene
    page = Scene(13.3, 7.5, kind="page")
    page.place(0.6, 1.5, Scene(6, 4, kind="seasonality", id="seasonality"))
    page.place(6.8, 1.5, Scene(6, 4, kind="table", id="peers"))
    page.meta["fill"] = 0.9

    class _P:
        kind, title, headline, placements, sections = "section", "Sector lens", "The busiest quarter", [], ["sector_lens"]

    class _G:
        pages, blocks = [_P()], {}
    got = D.page_checks("analysis", [page], _G())
    assert any(f.code == "D20" for f in got)


# ---------- 6. a column with no figure is not printed ----------
def test_a_table_column_with_no_figure_is_dropped_and_d16_fires_on_one(banks):
    rows = [S.row("a", {"part": {"text": "A"}, "pe": {"text": "16.7x"}, "ev": {"text": "–"}}),
            S.row("b", {"part": {"text": "B"}, "pe": {"text": "8.4x"}, "ev": {"text": "n.a."}})]
    cols = [S.col("part", "Part"), S.col("pe", "P/E", True), S.col("ev", "EV/EBITDA", True)]
    t = S.table("t", "T", cols, rows)
    assert [c["id"] for c in t.columns] == ["part", "pe"] and all("ev" not in r["cells"] for r in t.rows)
    model, _about, docs = banks
    val = next(b for b in _sec(docs["analysis"], "size_valuation")["blocks"] if b["id"] == "valuation_table")
    assert "ev_ebitda" not in [c["id"] for c in val["columns"]]                # every bank's EV/EBITDA is "–"
    for kind, doc in docs.items():
        assert not D.empty_column_findings(kind, doc)
    bad = {"sections": [{"id": "x", "blocks": [{"kind": "table", "id": "t", "columns": cols, "rows": rows}]}]}
    assert D.empty_column_findings("analysis", bad)[0].code == "D16"


# ---------- 7. a lender's page draws a lender's series ----------
def test_a_lenders_page_never_charts_its_cash_from_operations_and_d19_fires_if_it_does(banks):
    model, _about, docs = banks
    profiles = [s for s in docs["analysis"]["sections"] if s["kind"] == "profile"]
    assert profiles
    for s in profiles:
        keys = [g["key"] for b in s["blocks"] if b["kind"] == "small_multiples" for g in b["meta"]["groups"]]
        assert "cfo" not in keys and keys and set(keys) <= {k for k, _ in __import__("app.theme_engine.docs.sections.depth",
                                                                                     fromlist=["x"]).LENDER_HIST}
    assert not D.lender_cash_findings(model, "analysis", docs["analysis"])
    s = profiles[0]
    bad_blocks = [dict(b, meta={**b["meta"], "groups": b["meta"]["groups"] + [{"key": "cfo", "name": "Cash from operations", "points": []}]})
                  if b["kind"] == "small_multiples" else b for b in s["blocks"]]
    bad = {"sections": [dict(s, blocks=bad_blocks)]}
    assert D.lender_cash_findings(model, "analysis", bad)[0].code == "D19"


# ---------- 8. ranges have a labelled axis ----------
def test_a_bar_chart_with_whiskers_has_a_labelled_value_axis_and_d18_fires_on_one_without():
    from app.theme_engine.layout.scene import Scene
    from app.theme_engine.viz import bars
    sc = bars.layer_bars([{"name": "Big hospital chains", "median": 0.6, "lo": 0.1, "hi": 1.2, "n": 6, "display": "0.6x"},
                          {"name": "Regional groups", "median": 0.3, "lo": 0.0, "hi": 3.1, "n": 21, "display": "0.3x"}], w=12.0, h=3.0)
    ticks = [it for it in sc.items if getattr(it, "role", "") == "tick"]
    assert len(ticks) >= 2 and all(" ".join(t.lines).endswith("x") for t in ticks)
    assert D._drawn(sc, "range") and D._drawn(sc, "tick")
    bare = Scene(5, 3, kind="layer_bars", id="debt_bars")
    bare.line(0, 1, 2, 1, "000000", role="range")
    page = Scene(13.3, 7.5, kind="page")
    page.place(0, 0, bare)
    page.meta["fill"] = 0.9

    class _P:
        kind, title, headline, placements, sections = "section", "Balance sheets", "x", [], ["balance"]

    class _G:
        pages, blocks = [_P()], {}
    assert any(f.code == "D18" for f in D.page_checks("analysis", [page], _G()))


# ---------- 9. captions say only what is drawn ----------
def test_the_cover_tiles_caption_speaks_of_a_line_only_when_one_is_drawn(banks, hospitals):
    from app.theme_engine.docs.sections import overview as OV
    bmodel, _a, bdocs = banks
    # (changed on purpose, deck241: the analysis deck opens on the map of its companies' value and its tiles are the dark cover's; the web
    # page keeps them as cards)
    cap = next(b for b in _sec(bdocs["web"], "cover")["blocks"] if b["id"] == "cover_tiles")["how_to_read"]
    tiles = next(b for b in _sec(bdocs["web"], "cover")["blocks"] if b["id"] == "cover_tiles")["meta"]["tiles"]
    has_line = any(len(t.get("series") or []) >= OV.SPARK_MIN for t in tiles)
    assert ("line under a margin" in cap) == has_line
    assert "line under" not in OV.tiles_caption(None, [{"series": []}, {"series": [1.0]}])
    assert "line under" in OV.tiles_caption(None, [{"series": [1.0, 2.0, 3.0]}])
    from app.theme_engine.layout.scene import Scene
    page = Scene(13.3, 7.5, kind="page")
    page.place(0, 0, Scene(12, 2, kind="kpi_tiles", how_to_read="Each tile ...; the line under a margin is ..."))
    page.meta["fill"] = 0.9

    class _P:
        kind, title, headline, placements, sections = "section", "Cover", "x", [], ["cover"]

    class _G:
        pages, blocks = [_P()], {}
    assert any(f.code == "D17" for f in D.page_checks("analysis", [page], _G()))


# ---------- 10. what the largest do: the largest first ----------
def test_what_the_largest_do_takes_the_largest_companies_lines_first():
    long_line = ("AU Small Finance Bank provides a range of banking and financial services including retail banking, wholesale banking, "
                 "treasury operations and other services.")
    assert BL.trimmed(long_line, 130, "AU Small Finance Bank Ltd") == "AU Small Finance Bank provides a range of banking and financial services."
    assert BL.trimmed("Narayana Hrudayalaya provides economical healthcare services.", 130) == ("Narayana Hrudayalaya provides economical "
                                                                                               "healthcare services.")
    assert BL.trimmed("A " + "very " * 40 + "long line with no clause at all.", 130) == ""
    model, about = F.golden("private-banks")
    ctx = __import__("app.theme_engine.docs.sections.base", fromlist=["x"]).ctx_for(model, "analysis", about)
    assert CH.does_line(ctx, "AUBANK").startswith("AU Small Finance Bank")
    lid = model.companies["AUBANK"].decision.layer_id
    sec = CH.layer(ctx, next(x for x in model.layers if x.def_.id == lid))
    # (changed on purpose, deck241: the lines are on the rows of the part's picture, the largest company first)
    part = next(b for b in sec.blocks if b.id == f"part:{lid}")
    assert part.meta["rows"][0]["key"] == "AUBANK" and part.meta["rows"][0]["does"]["text"]          # the part's largest, not a smaller bank
    web_sec = CH.layer(__import__("app.theme_engine.docs.sections.base", fromlist=["x"]).ctx_for(model, "web", about),
                       next(x for x in model.layers if x.def_.id == lid))
    assert next(b for b in web_sec.blocks if b.id == f"does:{lid}").meta["items"][0]["key"] == "AUBANK"


# ---------- 11. the cover leads with its finding ----------
def test_the_cover_title_leads_with_the_companies_counted_and_their_size(hospitals, banks):
    model, _a, docs = hospitals
    # (changed on purpose, deck241: the analysis deck opens on the map of the value and says who holds most of it; its count, revenue and
    # market value are on the dark cover before it. The web page's title is as it was)
    assert _sec(docs["analysis"], "cover")["headline"].startswith("The three largest companies hold ")
    head = _sec(docs["web"], "cover")["headline"]
    n = refs.display(model, "theme:members:count")
    assert head.startswith(f"{model.header.name}: {n} companies counted whole, with revenue of")
    assert head.index("counted") < head.index("parts make it up")
    if refs.value(model, "model:layers") != refs.value(model, "model:layers:counted"):
        assert "Parts with no company counted are on the value chain's page." in \
            next(b for b in _sec(docs["web"], "cover")["blocks"] if b["id"] == "findings")["how_to_read"]
