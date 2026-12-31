"""cdeck2b (company plan section 4 and 11, phase 2, builder B): the full-depth company deck on hand-made models with phase 2's parts.

- pages 3 (segments), 4 (the industry's measures with lines and family medians), 12 (valuation over time), 13 (what the price assumes,
  for its audience only), 14 (management: said and done), 16 (trades) and 17 (what moves the stock), and a lender's and an insurer's own
  pages in place of 7-9;
- a deck with every part reaches 16-26 body pages at grade A, no P0, every printed number reproducing its id (C1);
- a page with nothing to show is left out and named on the method page, never drawn empty; no page asks the reader to press a button;
- counts only on the management page (never a score); valuation pages hold history and arithmetic only (S2);
- the new visual (price_events) and the additive medians draw what they are given."""
import json
import tracemalloc

import pytest

from app.company_engine.docs import deck
from app.company_engine.docs import refs as R
from app.company_engine.docs.sections import assumes as A
from app.company_engine.gates import advice, run
from app.theme_engine.contracts import to_json
from app.theme_engine.docs import spec as S
from tests.company_engine import fake_company as F
from tests.company_engine import fake_company2 as F2
from tests.depth210_expect import but_for

RICH = {"cement": F2.cement_full, "conglomerate": F2.conglomerate, "bank": F2.bank_full, "insurer": F2.insurer_full}


def kinds(spec) -> list[str]:
    return [s.kind for s in spec.sections]


def section(spec, kind):
    return next((s for s in spec.sections if s.kind == kind), None)


def block(sec, bid):
    return next((b for b in sec.blocks if b.id == bid), None)


def printed_text(spec) -> str:
    return " ".join(t for _w, t, _r, _d in S.printed(spec))


@pytest.fixture(scope="module")
def built():
    out = {}
    for name, fn in RICH.items():
        m = fn()
        spec = deck.build(m)
        out[name] = (m, spec, run.docs(m, spec))
    return out


@pytest.mark.parametrize("name", sorted(RICH))
def test_a_deck_with_every_part_has_sixteen_to_twenty_six_body_pages_at_grade_a(built, name):
    m, spec, r = built[name]
    assert r.counts["P0"] == 0, [f for f in r.findings if f.severity == "P0"]
    r = but_for(r)                       # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
    assert r.grade == "A", (r.score, [(f.code, f.subject, f.message) for f in r.findings])
    pages = [f for f in r.findings if f.code == "D4"]
    assert not pages, pages
    assert 16 <= deck.body_pages(spec) <= 26, deck.body_pages(spec)
    for s in spec.sections:
        if s.kind != "appendix":
            assert s.blocks and s.blocks[0].visual, s.id
    assert S.c1(spec, m, R) == []


def test_the_cement_makers_deck_carries_every_phase_two_page_in_the_plans_order(built):
    _m, spec, _r = built["cement"]
    ks = kinds(spec)
    for k in ("segments", "lens", "valuation", "management", "ownership", "trades", "risks"):
        assert k in ks, k
    assert ks.index("segments") < ks.index("lens") < ks.index("financials")
    assert "assumes" not in ks                     # the default audience is admin: a deck for no one in particular has no page 13
    assert ks[:3] == ["cover", "findings", "business"] and ks[-2:] == ["method", "appendix"]


def test_segments_are_a_bar_a_period_in_the_companys_names_and_a_conglomerate_gets_its_tiles_by_area(built):
    sec = section(built["cement"][1], "segments")
    mix = block(sec, "segments_by_period")
    # (changed on purpose, rel247: the deck leads with the latest split as tiles; the bar a period opens the page behind and leads the web page)
    assert sec.blocks[0].kind == "parts_map" and mix.meta["own_page"]
    assert [g["name"] for g in mix.meta["groups"]] == ["Mar 2024", "Mar 2025", "Mar 2026"]
    assert {x["name"] for g in mix.meta["groups"] for x in g["items"]} == {"Grey cement", "White cement and putty", "Ready-mix concrete"}
    assert all(x["cell"]["ref"].startswith("seg:share@") for g in mix.meta["groups"] for x in g["items"])
    table = block(sec, "segments_table")
    assert [c["label"] for c in table.columns][-2:] == ["EBIT, Mar 2024", "EBIT, Mar 2026"]
    assert "".join(x["text"] for x in sec.headline_spans) == "Grey cement was 78.0% of revenue in Mar 2026, against 80.0% in Mar 2024"
    con = section(built["conglomerate"][1], "segments")
    web = [b for b in con.blocks if not b.meta.get("deck_only")]
    assert web[0].kind == "treemap" and len(web[0].meta["items"]) == 5 and web[1].kind == "segment_mix"


def test_one_reported_segment_or_none_stored_leaves_the_page_out_and_says_why():
    from app.company_engine import contracts as K
    m = F2.cement_full()
    one = m.model_copy(update={"segments": K.Segments(periods=[K.SegmentPeriod(period_end="2026-03-31", segments=[
        K.SegmentRow(name="Cement", share_pct=100.0, revenue=13000.0)])], state="one_segment")})
    spec = deck.build(one)
    assert "segments" not in kinds(spec)
    assert [o["why"] for o in spec.omitted if o["id"] == "segments"] == ["the company reports one segment"]
    none = deck.build(F.cement())
    assert [o["why"] for o in none.omitted if o["id"] == "segments"] == ["its segments are not in the documents read so far"]      # (changed on purpose, depth210: the owner's words for a reader, never "stored")


def test_the_industry_page_draws_its_measures_over_eight_periods_with_the_family_median(built):
    sec = section(built["cement"][1], "lens")
    lines = block(sec, "lens_lines")
    assert {g["key"] for g in lines.meta["groups"]} == {"cem_ebitda_t", "cem_volume", "cem_util", "cem_capacity"}
    assert all(len(g["points"]) == 8 for g in lines.meta["groups"])
    meds = {g["key"]: g["median"]["ref"] for g in lines.meta["groups"] if g.get("median")}
    assert meds == {"cem_ebitda_t": "kpi:cem_ebitda_t:median", "cem_volume": "kpi:cem_volume:median", "cem_util": "kpi:cem_util:median"}
    tiles = block(sec, "lens_tiles").meta["tiles"]
    assert all(len(t["series"]) == 8 for t in tiles)                       # each tile's sparkline


def test_a_banks_own_pages_take_the_place_of_pages_seven_to_nine(built):
    _m, spec, _r = built["bank"]
    ks = kinds(spec)
    assert {"lenders_quality", "lenders_funding", "lenders_capital"} <= set(ks) and not {"cash", "working_capital", "balance"} & set(ks)
    q = section(spec, "lenders_quality")
    # (changed on purpose, rel247: a card a measure leads the deck's page, every period's line on the page behind)
    lines = block(q, "lenders_quality_lines")
    assert q.blocks[0].kind == "seats" and len(q.blocks[0].meta["rows"]) == 4 and lines.kind == "small_multiples" and lines.meta["own_page"]
    assert [g["key"] for g in lines.meta["groups"]] == ["gnpa", "nnpa", "credit_cost", "pcr"]
    assert lines.meta["groups"][0]["median"]["ref"] == "kpi:gnpa:median"
    assert "".join(x["text"] for x in q.headline_spans) == "Gross NPA was 1.2% in Sep 2026, from 1.5% in Dec 2024"
    cap = section(spec, "lenders_capital")
    assert {g["key"] for g in block(cap, "lenders_capital_lines").meta["groups"]} == {"cet1", "crar", "roa"}
    # the industry page names which page draws which measure over time, and draws none of them again
    lens = section(spec, "lens")
    assert block(lens, "lens_lines") is None and block(lens, "lens_pages") is not None
    refs = {r for _w, _t, r, _ in S.printed(spec) if r}
    assert not [r for r in refs if any(k in r for k in ("ebitda", ":ccc", "debt_equity", "receivable_days"))], refs


def test_an_insurers_own_pages_are_solvency_and_persistency(built):
    ks = kinds(built["insurer"][1])
    assert {"insurers_solvency", "insurers_persistency"} <= set(ks) and not {"lenders_quality", "cash", "balance"} & set(ks)


def test_a_lenders_page_with_no_depth_of_its_own_is_left_out_and_its_measures_stay_on_the_industry_page():
    spec = deck.build(F.bank_with_measures())          # CASA and gross NPA over four quarters: two pages with lines, capital none
    ks = kinds(spec)
    assert "lenders_quality" in ks and "lenders_funding" in ks and "lenders_capital" not in ks
    assert "no capital and returns measure" in next(o["why"] for o in spec.omitted if o["id"] == "lenders_capital")
    m = F.bank()
    from app.company_engine import contracts as K
    one = m.model_copy(update={"lens": K.CompanyLens(family="banks", valuation_basis="pb", kpis=[
        F.kpi("gnpa", "Gross NPA", "%", [1.3], ["Sep 2026"])])})
    spec = deck.build(one)
    assert "lenders_quality" not in kinds(spec)
    assert "on the industry's own page" in next(o["why"] for o in spec.omitted if o["id"] == "lenders_quality")


def test_valuation_over_time_is_the_multiple_with_its_band_and_dated(built):
    _m, spec, _r = built["cement"]
    sec = section(spec, "valuation")
    lead = sec.blocks[0]
    assert lead.kind == "price_events" and len(lead.meta["line"]) == 61          # the month ends and, rel247, the cover's own multiple at its close
    assert lead.meta["line"][-1]["cell"]["ref"] == "val:ev_ebitda@close"
    assert {k: v["cell"]["ref"] for k, v in lead.meta["band"].items()} == {"lo": "val:ev_ebitda:p10", "hi": "val:ev_ebitda:p90",
                                                                           "median": "val:ev_ebitda:median"}
    head = "".join(x["text"] for x in sec.headline_spans)
    assert head == "The EV/EBITDA was 21.3x at the close of 15 Dec 2026, against a median of 18.6x since Dec 2021"
    assert advice.s2(to_json(spec)) == [] and advice.s4(to_json(spec)) == []


def test_what_the_price_assumes_is_drawn_only_for_its_audience(monkeypatch):
    m = F2.cement_full()
    monkeypatch.delenv("COMPANY_ASSUMES_AUDIENCE", raising=False)
    assert A.required() == "admin"
    assert "assumes" not in kinds(deck.build(m)) and "assumes" not in kinds(deck.build(m, audience="pro"))
    spec = deck.build(m, audience="admin")
    assert "assumes" in kinds(spec) and "assumes" not in {o["id"] for o in deck.build(m).omitted}     # never named to others
    sec = section(spec, "assumes")
    grid = sec.blocks[0]
    assert grid.kind == "scorecard" and len(grid.meta["rows"]) == 3 and len(grid.meta["cols"]) == 3
    assert {c["ref"].split("@")[0] for r in grid.meta["rows"] for c in r["cells"].values()} == {"assume:growth"}
    # rel225 (the analyst's F29): the headline stands on the lower exit multiple (it was the higher, 22.0x)
    assert "".join(x["text"] for x in sec.headline_spans).startswith("At a 12.0% discount rate and an exit multiple of 15.0x, today's price")
    words = printed_text(spec)
    assert "not a forecast" in words
    r = run.docs(m, spec)
    assert r.counts["P0"] == 0 and advice.s2(to_json(spec)) == [] and advice.s1(to_json(spec)) == []
    assert S.c1(spec, m, R) == []
    monkeypatch.setenv("COMPANY_ASSUMES_AUDIENCE", "pro")
    assert "assumes" in kinds(deck.build(m, audience="pro")) and "assumes" not in kinds(deck.build(m, audience="basic"))
    assert A.audience_of({"plan": "pro"}) == "pro" and A.audience_of({"plan": "basic"}) == "basic" and A.audience_of({}, True) == "admin"
    monkeypatch.setenv("COMPANY_ASSUMES_AUDIENCE", "nonsense")
    assert A.required() == "admin"


def test_management_prints_counts_never_a_score(built):
    m, spec, _r = built["cement"]
    sec = section(spec, "management")
    tiles = {t["label"]: t["value"] for t in sec.blocks[0].meta["tiles"]}
    assert {k: v["ref"] for k, v in tiles.items()} == {"Met": "mgmt:met", "Missed": "mgmt:missed", "Pending": "mgmt:pending",
                                                       "Can't check yet": "mgmt:unchecked"}
    assert [tiles[k]["text"] for k in ("Met", "Missed", "Pending", "Can't check yet")] == ["3", "1", "1", "1"]
    assert "".join(x["text"] for x in sec.headline_spans) == "Of the 4 promises from its calls the filings can settle, 3 were met and 1 missed"
    assert block(sec, "officer_changes_table") is not None
    words = printed_text(spec).lower()
    assert "score" not in words.replace("no score is kept or printed", "")


def test_promises_no_figure_settles_lead_as_cards_never_as_tiles_of_noughts(built):
    """R210 (the owner's look at BHARTIARTL's deck): tiles of 0, 0, 0 and 6 over a table whose every row said "Can't check yet"."""
    from app.company_engine.docs.sections.base import Ctx
    from app.company_engine.docs.sections import management as MG
    m = built["cement"][0]
    some = [p.model_copy(update={"result": "pending", "actual": ""}) for p in m.management.promises][:3]
    sec = MG.management(Ctx(m.model_copy(update={"management": m.management.model_copy(update={"promises": some})}), audience="admin"))
    lead = sec.blocks[0]
    assert lead.kind == "event_line" and [x["name"]["text"] for x in lead.meta["items"]] == \
        [p.what for p in sorted(some, key=lambda p: p.said_on, reverse=True)]                   # (changed on purpose, ov r1: the latest said first)
    assert not any(b.kind == "kpi_tiles" for b in sec.blocks)
    assert not any(b.id == "promises" for b in sec.blocks)                  # every promise is on a card: no second list of them


def test_trades_and_what_moves_the_stock(built):
    _m, spec, _r = built["cement"]
    t = section(spec, "trades")
    assert t.blocks[0].kind == "event_line" and len(t.blocks[0].meta["items"]) == 6
    assert t.blocks[0].meta["items"][0]["date"]["ref"] == "trade:date@0"
    assert "".join(x["text"] for x in t.headline_spans).startswith("Promoters' trades came to a net ₹15 cr")
    r = section(spec, "risks")
    lead = r.blocks[0]
    assert lead.kind == "price_events" and len(lead.meta["line"]) == 250 and len(lead.meta["index"]) == 250
    assert lead.meta["index_name"] == "Nifty 50" and "50" not in lead.title
    assert {x["key"] for x in lead.meta["markers"]} == {"R"}
    assert block(r, "moves_table") is not None and block(r, "risks_named") is not None
    assert advice.s4(to_json(spec)) == []


def test_a_page_with_nothing_to_show_is_named_on_the_method_page_and_no_page_asks_for_a_button():
    spec = deck.build(F.thin())
    left = {o["id"] for o in spec.omitted}
    assert {"segments", "valuation", "management", "trades", "risks"} <= left
    method = section(spec, "method")
    gaps = block(method, "gaps")
    said = " ".join(c.get("text", "") for row in gaps.rows for c in row["cells"].values() if isinstance(c, dict))
    for words in ("Segments", "Valuation over time", "Management: said and done", "Who is buying and selling", "What moves the stock"):
        assert words in said, words
    for name, fn in list(RICH.items()) + [("thin", F.thin), ("bank", F.bank)]:
        sp = deck.build(fn())
        text = printed_text(sp).lower()
        assert "press " not in text and "not in this deck yet" not in text, name
        assert all(s.title != "Not in this deck yet" for s in sp.sections)


@pytest.mark.parametrize("name", sorted(RICH))
def test_every_word_of_the_rich_decks_passes_the_advice_line(built, name):
    _m, spec, _r = built[name]
    assert advice.check(spec) == []
    assert advice.check(deck.build(RICH[name](), audience="admin")) == []


def test_price_events_draws_the_band_the_index_and_the_markers():
    from app.theme_engine.viz.events import price_events
    line = [{"date": f"2026-0{m}-15", "value": 10.0 + m, "display": f"{10 + m}.0x"} for m in range(1, 10)]
    idx = [{"date": p["date"], "value": 10.0 + 0.5 * i, "display": f"{10 + 0.5 * i}"} for i, p in enumerate(line)]
    sc = price_events(line, w=10, h=4, index=idx, band={"lo": {"value": 11, "display": "11.0x"}, "hi": {"value": 17, "display": "17.0x"},
                                                       "median": {"value": 14, "display": "14.0x"}},
                      markers=[{"date": "2026-03-01", "key": "R", "name": "results day"}, {"date": "2025-01-01", "key": "R", "name": "results day"}],
                      line_name="P/E", index_name="Index")
    roles = [getattr(it, "role", "") for it in sc.items]
    assert "band" in roles and "median" in roles and roles.count("marker") >= 2
    assert sc.meta["markers"] == 1 and [d.member for d in sc.dropped] == ["results day 2025-01-01"]
    texts = [" ".join(it.lines) for it in sc.items if hasattr(it, "lines")]
    assert any("19.0x" in t for t in texts) and any("median 14.0x" in t for t in texts)
    assert not sc.overflow
    thin = price_events(line[:1], w=10, h=4)
    assert thin.dropped and not [it for it in thin.items if getattr(it, "role", "") == "cat:0"]


def test_small_multiples_draw_a_median_only_where_one_is_given():
    from app.theme_engine.viz.multiples import small_multiples
    g = [{"name": "Gross NPA", "points": [{"label": "Q1", "value": 1.0}, {"label": "Q2", "value": 1.2}], "median": {"value": 2.0, "display": "2.0%"}},
         {"name": "Net NPA", "points": [{"label": "Q1", "value": 0.4}, {"label": "Q2", "value": 0.5}]}]
    sc = small_multiples(g, w=8, h=3, shared=False)
    assert sum(1 for it in sc.items if getattr(it, "role", "") == "median") == 1
    plain = small_multiples([{k: v for k, v in x.items() if k != "median"} for x in g], w=8, h=3, shared=False)
    assert not [it for it in plain.items if getattr(it, "role", "") == "median"]


def test_the_same_model_gives_the_same_deck_whatever_was_built_between():
    a1 = json.dumps(to_json(deck.build(F2.cement_full(), audience="admin")), sort_keys=True, ensure_ascii=False)
    deck.build(F2.bank_full())
    deck.build(F2.insurer_full())
    a2 = json.dumps(to_json(deck.build(F2.cement_full(), audience="admin")), sort_keys=True, ensure_ascii=False)
    assert a1 == a2


def test_a_full_deck_and_its_gates_stay_within_the_memory_budget():
    m = F2.cement_full()
    run.docs(m, deck.build(m))
    tracemalloc.start()
    try:
        run.docs(m, deck.build(m, audience="admin"))
        _cur, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 120 * 1024 * 1024, peak
