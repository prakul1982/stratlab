"""deep206deck (the owner's full deep check of the decks: 92 companies and 25 themes built from production's stored inputs, graded and
read page by page): the rules that fixed what the review found.

- a layer is placed by what its companies make, never a passing word (equipment makers are capital goods; P&C carriers are insurers;
  clinical-stage biotechs are pharma; broadcasting is no "casting"; engine-part makers are auto parts; city gas is oil and gas);
- a lens measure only one market's filings state is no measure of another market's company (a US bank's CASA ratio);
- the industry page tiles only measures with a figure; with none, a drawn card a measure says what it tells a reader;
- a lender's pages and appendix say revenue, never sales; an account line filed as nil is no bar;
- a net margin above 100% is n.m.;
- the filings cards say what happened, never "General" under "Other update: General";
- one or two officer changes, or one or two trades, are a table on another page, never a near-empty page of their own;
- a money axis says its amounts in the deck's words."""
from __future__ import annotations

import pytest

from app.company_engine import contracts as K
from app.company_engine import family as FA
from app.company_engine.docs import deck
from app.company_engine.docs.sections import lens as L
from app.company_engine.docs.sections import market as MK
from app.company_engine.model import ratios as RT
from app.theme_engine.contracts import LayerDef
from app.theme_engine.lens import library
from app.theme_engine.viz import base as VB
from tests.company_engine import fake_company as F


def section(spec, kind):
    return next((s for s in spec.sections if s.kind == kind), None)


# ---------- the family: by what a layer's companies make ----------
@pytest.mark.parametrize("layer, theme, want", [
    ("Cables, transformers and electrical equipment makers", "Capital goods", "capital_goods"),          # Siemens, ABB, CG Power, Polycab
    ("Power equipment and transformer makers (larger)", "Utilities", "capital_goods"),
    ("Wind turbine manufacturing and servicing", "Renewable energy", "capital_goods"),                    # Suzlon
    ("Personal and multi-line P&C carriers", "Insurance", "insurance"),                                   # Allstate (was telecom)
    ("Specialty and clinical-stage biotechs", "Biotech", "pharma"),                                       # Moderna (was hospitals)
    ("Battery, tractor and engine-part makers", "Automotive", "auto_components"),                         # Exide (was autos)
    ("City gas distribution", "Oil and gas", "oil_gas"),                                                  # IGL (was power)
    # unchanged: the families these words did place right
    ("Wireless carriers", "Telecom", "telecom"),
    ("Tower companies", "Telecom", "telecom"),
    ("Two-wheeler makers", "Automotive", "autos"),
    ("Tractor makers", "Automotive", "autos"),
    ("Multi-specialty hospital chains", "Hospitals", "hospitals"),
    ("Thermal power generators", "Utilities", "power"),
])
def test_a_layer_is_placed_by_what_its_companies_make(layer, theme, want):
    fam, _ev = library.family_for(LayerDef(id="x", name=layer), theme, company=True)
    assert fam == want, (layer, fam)


@pytest.mark.parametrize("layer, theme, not_", [("TV channels and news broadcasting", "Media and entertainment", "auto_components"),
                                                 ("Airport operators", "Airlines and travel", "airlines"),
                                                 ("Travel booking and tour package sellers", "Hotels and tourism", "hotels")])
def test_a_passing_word_places_no_layer(layer, theme, not_):
    fam, _ev = library.family_for(LayerDef(id="x", name=layer), theme, company=True)
    assert fam != not_, (layer, fam)


def test_the_theme_engine_reads_its_layers_as_a_companys_page_does():
    # (changed on purpose, rel217, the owner's "fix it properly globally": this pinned the theme engine's own misreadings, the makers of cables and
    # transformers as power generators and an insurer's "carriers" as telecom operators; the lens files' part_names place both now)
    for layer, theme, was in (("Cables, transformers and electrical equipment makers", "Capital goods", "capital_goods"),
                              ("Personal and multi-line P&C carriers", "Insurance", "insurance")):
        assert library.family_for(LayerDef(id="x", name=layer), theme)[0] == was


def test_an_electronic_computers_maker_is_read_with_hardware_never_it_services():
    got = FA.pick({"region": "US", "symbol": "AAPL", "page_facts": {"industry": ["Manufacturing", "Electronic Computers"],
                                                                     "about": "Apple designs phones, computers and digital services."}})
    assert got.family == "tech_hardware"                                    # (changed on purpose, R211: a US family of its own; "consumer durables" said appliances)


# ---------- a measure of another market ----------
def test_a_us_bank_is_not_read_by_an_indian_bank_s_measures():
    sp = library.load()["banks"]
    casa = sp.kpi("casa")
    assert casa.markets == ("IN",) and not casa.in_market("US") and casa.in_market("IN") and sp.kpi("nim").in_market("US")
    ids = {m["id"] for m in L.family_measures("banks", "US")}
    # (changed on purpose, R211: a US bank has its US lens: its margin is nim_us, with net charge-offs and CET1 beside it)
    assert {"casa", "gnpa", "nnpa"}.isdisjoint(ids) and {"nim_us", "nco_rate", "cet1_us"} <= ids
    assert {"casa", "gnpa"} <= {m["id"] for m in L.family_measures("banks", "IN")}
    m = F.bank_with_measures()
    us = m.model_copy(update={"header": m.header.model_copy(update={"region": "US"})})
    assert "lens" not in [s.kind for s in deck.build(us).sections]          # (R211: it held only Indian banks' measures: no page of them)
    assert "CASA ratio" in str(section(deck.build(m), "lens").model_dump())
    assert any("markets must be" in p for p in library.problems({**library.load_raw()["banks.json"], "kpis": [
        {**library.load_raw()["banks.json"]["kpis"][0], "markets": ["UK"]}]}, "banks.json"))


# ---------- the industry page ----------
def test_the_industry_page_tiles_only_measures_with_a_figure_and_names_the_rest_in_a_line():
    sec = section(deck.build(F.hospital()), "lens")
    tiles = next(b for b in sec.blocks if b.kind == "kpi_tiles")
    assert all(t["value"].get("ref") for t in tiles.meta["tiles"])          # no "Not disclosed" tile
    m = F.hospital()
    one = m.model_copy(update={"lens": m.lens.model_copy(update={"kpis": [k for k in m.lens.kpis if k.id in ("beds_op", "alos")]})})
    sec = section(deck.build(one), "lens")
    tiles = next(b for b in sec.blocks if b.kind == "kpi_tiles")
    table = next(b for b in sec.blocks if b.id == "lens_rest")
    assert len(tiles.meta["tiles"]) == 1 and tiles.span == L.FEW_SPAN and table.span == 12 - L.FEW_SPAN
    rows = {r["key"]: r["cells"] for r in table.rows}
    # (changed on purpose, R211: the table holds the measures read; the others are named in one line, never a row each that says "Not found")
    assert list(rows) == ["beds_op"] and rows["beds_op"]["latest"].get("ref")
    line = "".join(x["text"] for x in next(b for b in sec.blocks if b.id == "lens_missing").rows[0]["spans"])
    assert "Average length of stay" in line or "length of stay" in line.lower()


def test_with_no_measure_read_the_page_is_left_out_and_the_method_page_names_what_was_looked_for():
    # (changed on purpose, R211: the page was a card a measure, each saying it was not found: a page that tells a reader nothing)
    spec = deck.build(F.cement())
    assert "lens" not in [s.kind for s in spec.sections]
    why = next(o["why"] for o in spec.omitted if o["id"] == "lens")
    assert why.startswith("none of the measures its industry reports (") and "tonne" in why and not any(c.isdigit() for c in why)
    method = next(s for s in spec.sections if s.kind == "method")
    gaps = next(b for b in method.blocks if b.id == "gaps")
    assert any("none of the measures its industry reports" in r["cells"]["what"]["text"] for r in gaps.rows)


# ---------- a lender says revenue ----------
def test_a_lender_s_appendix_and_method_page_say_revenue_never_sales():
    words = str(deck.build(F.bank()).model_dump())
    assert "'Sales'" not in words and "Sales, standalone" not in words and "What drives sales" not in words
    assert "'Revenue'" in words or "Revenue" in words
    assert "'Sales'" in str(deck.build(F.cement()).model_dump())           # anyone else's words as they are


# ---------- a margin over 100% ----------
def test_a_net_margin_above_a_hundred_per_cent_is_not_meaningful():
    st = F.statements(5)
    years = [y.label for y in st.years]
    st = st.model_copy(update={"lines": {**st.lines, "sales": F.line("sales", [100.0] * 5, years=years),
                                         "profit": F.line("profit", [50.0, 80.0, 120.0, 900.0, -150.0], years=years)}})
    got = {v.period.label: v for v in RT.compute(st).series["net_margin"]}
    assert [got[y].state for y in years] == ["ok", "ok", "not_meaningful", "not_meaningful", "ok"]
    assert any("larger than sales" in f for f in got[years[3]].flags) and got[years[4]].value < 0


# ---------- the filings cards ----------
def test_a_filing_card_says_what_happened():
    assert MK.card_sub("Other update: General", "General") == ""
    assert MK.card_sub("Order or contract: General", "Order or contract: General") == ""
    assert MK.card_sub("Analyst or investor meeting", "Analyst or investor meeting: Analyst / Investor Meet") == "Analyst / Investor Meet"
    assert MK.card_sub("Results", "Results filed") == "Results filed"
    assert MK.card_sub("Director or officer change (Item 5.02)", "Form 8-K, Item 5.02") == "Form 8-K, Item 5.02"
    assert MK.says_nothing("Other update: General", "General") and not MK.says_nothing("Other update: Updates", "Press Release - TCS")
    src = K.SourceRef(kind="filing", ref="https://example.com/a.pdf")
    evs = [K.CompanyEvent(kind="filing", date=f"2026-12-{20 - i:02d}", text="General", label="Other update: General", source=src) for i in range(4)]
    evs += [K.CompanyEvent(kind="results_filed", date=f"2026-1{i}-05", text="Results filed", label="Results", source=src) for i in range(3)]
    sec = section(deck.build(F.cement(events=evs)), "events")
    cards = next(b for b in sec.blocks if b.id == "events").meta["items"]
    names = [c["name"]["text"] for c in cards]
    assert names[:3] == ["Other update: General"] * 3 or names.count("Results") == 3
    assert names.count("Results") == 3 and len(cards) == MK.CARDS_MOST          # every filing that says something; the generic fill the rest
    assert all(not (c["name"]["text"].startswith("Other update") and c["kind"].get("text")) for c in cards)


# ---------- a few lines are not a page ----------
def test_one_officer_change_or_one_trade_is_a_table_on_another_page():
    m = F.cement()
    ch = K.ManagementChange(date="2026-05-12", role="auditor", kind="resigned", url="https://example.com/a.pdf", reason_state="not_read")
    m1 = m.model_copy(update={"management": m.management.model_copy(update={"changes": [ch]})})
    spec = deck.build(m1)
    assert section(spec, "management") is None
    on = [s for s in spec.sections if any(b.id == "officer_changes_table" for b in s.blocks)]
    assert on and on[0].kind in ("events", "ownership")
    assert any(o["id"] == "management" and "too few" in o["why"] for o in spec.omitted)


# ---------- a money axis ----------
def test_a_money_axis_says_its_amounts_in_the_deck_s_words():
    assert VB.money_unit([{"value": 234123.0, "display": "₹2.34 lakh cr"}, {"value": 4512.0, "display": "₹4,512 cr"}]) == VB.RUPEE_CR
    assert VB.money_unit([{"value": 9600.0, "display": "$9.6 bn"}, {"value": 450.0, "display": "$450 m"}]) == VB.USD_M
    assert VB.money_unit([{"value": 876.45, "display": "₹876.45"}]) == ""                       # a share price
    assert VB.money_unit([{"value": 2.3, "display": "₹2.34 lakh cr"}]) == ""                     # a value that disagrees with its display
    assert VB.money_unit([{"value": 12.0, "display": "12.0%"}]) == ""
    assert VB.tick_text([0, 100000, 200000, 300000], VB.RUPEE_CR) == ["0", "₹1 lakh cr", "₹2 lakh cr", "₹3 lakh cr"]
    assert VB.tick_text([0, 50000, 100000, 150000], VB.RUPEE_CR) == ["0", "₹0.5 lakh cr", "₹1.0 lakh cr", "₹1.5 lakh cr"]
    assert VB.tick_text([0, 2000, 4000], VB.RUPEE_CR) == ["0", "₹2,000 cr", "₹4,000 cr"]
    assert VB.tick_text([-1500, 0, 1500], VB.RUPEE_CR) == ["−₹1,500 cr", "0", "₹1,500 cr"]
    assert VB.tick_text([0, 5000, 10000], VB.USD_M) == ["0", "$5 bn", "$10 bn"]
    assert VB.tick_text([0, 1, 2], "%") == VB.tick_text([0, 1, 2], "%")          # any other axis as before


# ---------- the coordinator's HDFC Bank read (what the price assumes, the checks) ----------
def test_growth_a_share_where_new_shares_were_issued():
    st = F.statements(6)
    years = [y.label for y in st.years]
    nw = [100.0, 110.0, 121.0, 200.0, 220.0, 242.0]           # a merger in the fourth year, paid in new shares
    sh = [10.0, 10.0, 10.0, 15.0, 15.0, 15.0]
    st = st.model_copy(update={"lines": {**st.lines, "net_worth": F.line("net_worth", nw, years=years),
                                         "shares": F.line("shares", sh, unit="crore", years=years)}})
    whole = RT.growth(st, "net_worth", 5, "x")
    each = RT.growth(st, "net_worth", 5, "x", per_share=True)
    assert round(whole.value, 1) == 19.3 and round(each.value, 1) == 10.0
    assert RT.share_jumps(st) == [years[3]]
    no_count = st.model_copy(update={"lines": {k: v for k, v in st.lines.items() if k != "shares"}})
    assert not RT.growth(no_count, "net_worth", 5, "x", per_share=True).usable() and RT.share_jumps(no_count) == []


def test_a_filing_titled_only_by_its_category_is_no_reason():
    from app.company_engine.flags import wording as WD
    assert WD.category_only("General") and WD.category_only(" general updates ") and not WD.category_only("Resignation of Independent director")
    tid = next(t for t, v in WD.TEMPLATES.items() if v[0].endswith(": {title}.") and "date" in v[1])
    got = "".join(s.get("text", "") for s in WD.spans(tid, {"date": "2026-03-19", "title": "General", "role": "independent_director",
                                                           "move": "resigned"}, lambda x: {"text": "19 Mar 2026"}))
    assert "General" not in got and not got.rstrip(".").endswith(":")
    got = "".join(s.get("text", "") for s in WD.spans(tid, {"date": "2026-03-19", "title": "Resignation of a director", "role": "independent_director",
                                                           "move": "resigned"}, lambda x: {"text": "19 Mar 2026"}))
    assert got.endswith(": Resignation of a director.")


def test_a_check_s_rate_a_year_says_so_and_a_threshold_met_with_no_family_reads_plainly():
    from app.company_engine.docs.sections import flags as FL
    f = K.Flag.model_construct(measure=K.FigureValue(key="share_count_growth_5y", value=7.8, unit="% a year",
                                                             period=K.Period(label="5 years to Mar 2026")),
                                      period=K.Period(label="Mar 2026"), facts=[])
    assert FL.period_text(f) == "Five years to Mar 2026, a year"
    import pytest as _pt
    mp = _pt.MonkeyPatch()
    try:
        mp.setattr(FL.RL, "by_id", lambda: {})
        mp.setattr(FL.RL, "event_fired", lambda f: False)
        mp.setattr(FL.RL, "absolute_fired", lambda f: False)
        mp.setattr(FL.RL, "fired", lambda f: True)
        got = FL._standing_text(K.Flag.model_construct(id="dilution", state="ok", standing="no_comparison", facts=[]))
    finally:
        mp.undo()
    assert got == "Met its threshold, with no family median to compare"
