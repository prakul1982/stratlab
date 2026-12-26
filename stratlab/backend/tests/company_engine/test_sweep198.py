"""sweep198: the company engine built and graded over a wide sample of production's stored inputs (about 240 companies across every
family: lenders, IT, pharma, autos, PSUs, holding companies, recent listings, loss-makers, US filers), read-only, offline, with the code
production serves. Each failure is fixed as a rule for every company; each test here is a small input distilled from the failing capture.

- a stored page whose every year is marked "(S)" (the standalone accounts: IRFC files no consolidated ones) had no year the statements
  read, and the appendix crashed on its empty span; a page with only its first years marked (JIOFIN's consolidated accounts start a year
  later) keeps one basis and names the years left out (figures/long.page_rows);
- the appendix of a company with no stored year at all draws no statement table, never an IndexError (sections/closing.appendix);
- a lens figure outside the lens KPI's own range came through "ok" from the stored page (SBICARD's NII over assets 25.52% against the
  NBFC lens's 0 to 25) and K7 failed the build: it is held in state "check" with its F7 flag (figures/sector.in_range);
- a lender whose stored page is not marked a bank (JIOFIN) was valued on EV/EBITDA, a K7 P0: a multiple not for lenders is "n.a." for
  every lender (model/build._valuation)."""
from __future__ import annotations

from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.figures import long as L
from app.company_engine.figures import sector as S
from app.company_engine.gates import company as GC
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.contracts import FigureValue, Period, SourceRef
from app.theme_engine.lens import library as lens
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-19T05:30:00+00:00"


def _marked(inp: dict, which) -> dict:
    """The capture with its page's years (and the Ratios rows' columns) marked "(S)" where `which(i)` holds."""
    pf = inp["page_facts"]
    pf["years"] = [{**y, "year": f"{y['year']} (S)" if which(i) else y["year"]} for i, y in enumerate(pf["years"])]
    return inp


def _grade(inp: dict):
    b = serve.build(inp["region"], inp["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    return b, run.whole(b, b.spec)


# ---------- the standalone-marked years ----------
def test_a_page_whose_every_year_is_standalone_reads_them_as_standalone_accounts():
    inp = _marked(FX.capture(), lambda i: True)
    rows, basis, left = L.page_rows(inp["page_facts"])
    assert basis == "standalone" and left == [] and [r["year"] for r in rows] == [f"Mar {y}" for y in range(2022, 2027)]
    m = MB.build(inp, BUILT_AT, MB.Readers())
    assert m.statements.basis == "standalone" and [y.label for y in m.statements.years] == [f"Mar {y}" for y in range(2022, 2027)]
    assert m.quarterly.basis == "standalone"
    assert [fv.value for fv in m.statements.lines["sales"]] == [170.0, 180.0, 190.0, 200.0, 210.0]
    assert GC.k1(m, inp) == [] and GC.k2(m) == []          # K1 reads the source's years the same way; one basis throughout


def test_a_page_whose_first_years_are_standalone_keeps_one_basis_and_names_the_years_left_out():
    inp = _marked(FX.capture(), lambda i: i == 0)
    rows, basis, left = L.page_rows(inp["page_facts"])
    assert basis == "consolidated" and left == ["Mar 2022 (S)"] and len(rows) == 4
    m = MB.build(inp, BUILT_AT, MB.Readers())
    assert [y.label for y in m.statements.years] == [f"Mar {y}" for y in range(2023, 2027)]
    assert any(g.section == "financials" and g.what.startswith("Mar 2022 (S)") for g in m.data_gaps)
    assert GC.k1(m, inp) == []


def test_unmark_keeps_a_part_year():
    assert L.unmark("Mar 2021 (S) 6m") == "Mar 2021 6m" and L.year_of(L.unmark("Mar 2021 (S) 6m")).months == 6
    assert L.unmark("Mar 2026") == "Mar 2026"


def test_a_standalone_only_company_builds_and_passes():
    b, r = _grade(_marked(FX.capture(), lambda i: True))
    assert b.model.statements.years and any(s.kind == "appendix" for s in b.spec.sections)
    assert not [f for f in r.findings if f.severity == "P0"], [(f.code, f.message) for f in r.findings if f.severity == "P0"]


def test_the_appendix_of_a_company_with_no_stored_year_draws_no_statement_table():
    inp = FX.capture()
    inp["page_facts"]["years"] = []
    b = serve.build("IN", "EXAMPLE", built_at=BUILT_AT, inputs=inp, readers=MB.Readers())       # no IndexError
    assert not b.model.statements.years
    assert not any(blk.id.startswith("app:statements") for s in b.spec.sections for blk in s.blocks)


# ---------- the lens KPI's own range ----------
def _nbfc_kpi(kid: str):
    return next(k for k in lens.get("nbfc").kpis if k.id == kid)


def test_a_lens_figure_outside_its_lens_range_is_held_in_check_and_never_counted():
    kpi = _nbfc_kpi("nii_assets")
    lo, hi = kpi.range
    src = SourceRef(kind="page", ref="IN:X:lender:nii_assets")
    out = S.in_range(FigureValue(key="nii_assets", value=hi + 0.52, unit="%", period=Period(label="Mar 2026", end="2026-03-31"), source=src), kpi)
    assert out.state == "check" and out.value == hi + 0.52 and out.flags[0].startswith("F7:")
    inside = FigureValue(key="nii_assets", value=(lo + hi) / 2, unit="%", source=src)
    assert S.in_range(inside, kpi) is inside
    held = FigureValue(key="nii_assets", value=hi + 9, unit="%", state="unavailable", source=src)
    assert S.in_range(held, kpi) is held                     # only an "ok" figure is checked


def test_a_lender_page_figure_outside_the_lens_range_passes_k7():
    inp = FX.capture(industry=("Finance", "Non Banking Financial Company (NBFC)"))
    inp["page_facts"].update(bank=True, lender={"nii_assets": 25.52, "roa": 3.29, "gnpa": 1.9, "nnpa": 0.77, "year": "Mar 2026"})
    m = MB.build(inp, BUILT_AT, MB.Readers())
    k = next((k for k in m.lens.kpis if k.id == "nii_assets"), None)
    if m.header.family == "nbfc" and k is not None and k.values and k.values[0].value is not None:
        assert k.values[0].state == "check"
    assert not [f for f in GC.k7(m, inp) if "outside its range" in f.message]


# ---------- a lender's valuation ----------
def test_a_lender_is_never_valued_on_ev_ebitda_even_when_its_page_states_one():
    # JIOFIN's stored page: an "Investment Company" (an NBFC by industries.json) not marked a bank, with borrowings, cash and an operating
    # margin the figures reader works an EV/EBITDA out of
    inp = FX.capture(industry=("Finance", "Investment Company"))
    inp["page_facts"].update(bank=False, pe=79.8, pb=1.1, market_cap=138742.0, debt=41325.0, cash=12459.0, opm=66.0)
    m = MB.build(inp, BUILT_AT, MB.Readers())
    assert m.header.family == "nbfc"
    assert m.valuation.ev_ebitda is None or m.valuation.ev_ebitda.value is None
    assert not [f for f in GC.k7(m, inp) if "valued on" in f.message]
    assert not any(g.what.startswith("EV/EBITDA") for g in m.data_gaps if g.section == "valuation")


# ---------- an industry named with a digit ----------
def _peered(industry):
    peers = [f"PEER{i}" for i in range(6)]
    inp = FX.capture(industry=industry, peers={"members": [{"symbol": p, "name": f"Peer {i} Ltd"} for i, p in enumerate(peers)],
                                               "basis": "industry", "lender": False})
    inp["page_facts"].update(market_cap=50000.0, pe=30.0, pb=5.0, roce=20.0, roe=18.0, opm=15.0)

    def peer_facts(sym):
        pf = FX.capture(symbol=sym, industry=industry)["page_facts"]
        k = 1 + int(sym[-1]) / 10
        pf.update(name=f"Peer {sym[-1]} Ltd", market_cap=40000.0 * k, pe=25.0 * k, pb=4.0 * k, roce=15.0 * k, roe=14.0 * k, opm=12.0 * k)
        return pf
    return serve.build("IN", "EXAMPLE", built_at=BUILT_AT, inputs=inp, readers=MB.Readers(peer_facts=peer_facts))


def test_an_industry_named_with_a_digit_is_printed_as_a_name_and_passes_c1():
    b = _peered(("Automobile and Auto Components", "2/3 Wheelers"))
    assert b.model.peers.basis == "industry:2/3 Wheelers"
    r = run.whole(b, b.spec)
    assert not [f for f in r.findings if f.code == "C1"], [(f.subject, f.message) for f in r.findings if f.code == "C1"]
    peers = next(s for s in b.spec.sections if s.kind == "peers")
    spans = [sp for blk in peers.blocks if blk.id in ("peer_basis", "peer_note") for row in blk.rows for sp in row["spans"]]
    assert {"text": "2/3 Wheelers", "name": "2/3 Wheelers"} in spans
    assert all("2/3" not in (blk.how_to_read or "") for blk in peers.blocks)


def test_an_industry_named_without_a_digit_keeps_its_words_line():
    b = _peered(("Healthcare", "Hospital"))
    peers = next(s for s in b.spec.sections if s.kind == "peers")
    assert not any(blk.id == "peer_basis" for blk in peers.blocks)
    med = next((blk for blk in peers.blocks if blk.id == "peer_medians"), None)
    if med is not None:
        assert "(Hospital)" in med.how_to_read


# ---------- the cash page of a company with years of losses ----------
def test_the_cash_page_of_a_loss_maker_leads_with_its_lines():
    inp = FX.capture()
    for i, y in enumerate(inp["page_facts"]["years"]):
        y.update(profit=-2800.0 + 100 * i, cfo=1700.0 + 50 * i, sales=4000.0 + 100 * i)
    b, r = _grade(inp)
    cash = next(s for s in b.spec.sections if s.kind == "cash")
    # (changed on purpose, rel247: the deck leads with the year's cash as a flow; the lines still lead the web page)
    web = [b for b in cash.blocks if not b.meta.get("deck_only")]
    assert cash.blocks[0].kind == "cash_flow" and web[0].visual and web[0].id == "cash_lines"
    assert [g["name"] for g in web[0].meta["groups"]][:2] == ["Cash from operations", "Net profit"]
    assert not [f for f in r.findings if f.code == "L6"]


def test_the_cash_page_of_a_profitable_company_still_leads_with_cash_to_profit():
    inp = FX.capture()
    b = serve.build("IN", "EXAMPLE", built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    cash = next(s for s in b.spec.sections if s.kind == "cash")
    assert cash.blocks[0].kind == "cash_flow" and next(b for b in cash.blocks if not b.meta.get("deck_only")).id == "cfo_to_profit"


# ---------- a company named with a digit ----------
def test_a_company_named_with_a_digit_passes_c1_and_a_digit_elsewhere_still_fails_it():
    from app.theme_engine.docs import spec as TS
    inp = FX.capture(symbol="PAYTM")
    inp["page_facts"]["name"] = "One 97 Communications Ltd"
    b, r = _grade(inp)
    assert b.model.header.name == "One 97 Communications Ltd"
    assert not [f for f in r.findings if f.code == "C1"], [(f.subject, f.message) for f in r.findings if f.code == "C1"]
    assert TS.own_names(b.spec)[0] == "One 97 Communications Ltd"
    # a bare number beside the name is still a number with no model id
    sec = b.spec.sections[0]
    bad = b.spec.model_copy(update={"sections": [sec.model_copy(update={"title": "One 97 Communications Ltd, 12 businesses"}),
                                                 *b.spec.sections[1:]]})
    assert [f for f in TS.c1(bad, b.model, __import__("app.company_engine.docs.refs", fromlist=["x"])) if "12" in f.message]


def test_a_name_with_no_digit_is_read_as_before():
    from app.theme_engine.docs import spec as TS
    b = serve.build("IN", "EXAMPLE", built_at=BUILT_AT, inputs=FX.capture(), readers=MB.Readers())
    assert TS.own_names(b.spec) == []


# ---------- stored words cut with an ellipsis ----------
def test_stored_words_cut_with_an_ellipsis_are_printed_to_their_last_whole_clause():
    from app.company_engine.words import uncut
    assert uncut("Successful completion of Pre-approval Inspection (PAI) by US FDA at Unit-IV of APL Healthcare Limited, a…") == \
        "Successful completion of Pre-approval Inspection (PAI) by US FDA at Unit-IV of APL Healthcare Limited"
    assert uncut("we expect commissioning of the fields within the span of this year...") == \
        "we expect commissioning of the fields within the span of this year"
    assert uncut("Board meeting to consider results…") == "Board meeting to consider results"
    assert uncut("Intimation of a board meeting… to be held") == "Intimation of a board meeting… to be held"     # not at the end
    assert uncut("") == "" and uncut("Plain words.") == "Plain words."


def test_a_flag_quoting_a_cut_filing_name_prints_no_ellipsis():
    from app.company_engine.flags import wording as WD
    got = WD.spans("approvals.filed", {"date": "2026-12-10", "title": "Successful completion of Pre-approval Inspection (PAI) by US FDA "
                                       "at Unit-IV of APL Healthcare Limited, a…"}, lambda x: {"text": "10 Dec 2026", "ref": f"x:{x}"})
    quoted = [s for s in got if s.get("outlet") == "filing"]
    assert quoted and not any("…" in s["text"] or "..." in s["text"] for s in quoted)


def test_another_s_words_in_a_deck_cell_are_uncut():
    from app.company_engine.docs.sections.base import quoted
    assert quoted("we expect commissioning of the fields within the span of this year...", "company") == {
        "text": "we expect commissioning of the fields within the span of this year", "outlet": "company"}


# ---------- industries the sample found unplaced ----------
def test_a_beverages_maker_and_a_gold_miner_are_read_through_their_lens_families():
    """KO ("Beverages") and NEM ("Gold And Silver Ores") had no family, so no industry measures: industries.json now places them."""
    from app.company_engine import family as F
    for industry, fam in ((("Manufacturing", "Beverages"), "fmcg"), (("Resources", "Gold And Silver Ores"), "metals")):
        inp = FX.capture(region="US", symbol="EXAMPLE", industry=industry)
        assert F.pick(inp).family == fam, industry
