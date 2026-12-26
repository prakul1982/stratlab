"""cfix191: the live MARUTI deck graded A 100 with six kinds of defect a reader sees on its pages. Each is fixed for every company and has a
gate (gates/reading.py, W1-W6) that holds a deck carrying it under A (gates/run.held_under_a):

- W1 "valued at 31.8x times earnings" (the multiple's cell prints its x): the words after it never say "times";
- W2 the peers' scatter "P/E (%)": each axis names its own measure's unit;
- W3 the company's own ROCE and ROE "–" beside its peers' and off its own scatter (docs/refs.own_figure read a yearly ratio from
  ratios.values alone), every peer's five-year sales growth "–" (model/peers kept the theme engine's row keys, "sales_5y", where every
  page reads the company's own ids, "sales_cagr_5y");
- W4 "Arithmetic on today's price, not a forecast." twice in a row (base.said_once);
- W5 "1 changes of its officers filed" (headlines.Count), and a lender's "Revenue ... were";
- W6 a half-empty page: the findings page (its scorecard was lost to the same join as W3), the price-assumes page split in two, a page of
  one officer change.

MARUTI is built from its golden inputs with production-shaped peers: each peer's stored page read through model/peers' own reader path
(the golden set stores no peer pages), and one auditor change filed."""
from __future__ import annotations

import copy

import pytest

from app.company_engine import contracts as K
from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs import refs as RF
from app.company_engine.docs.sections import base as B
from app.company_engine.docs.sections import management as MG
from app.company_engine.docs.sections import market as MK
from app.company_engine.docs.sections import valuation as VS
from app.company_engine.gates import reading as W
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.company_engine.model import peers as P
from app.company_engine.narrative import headlines as H
from app.theme_engine.contracts import Finding, GateReport, to_json
from app.theme_engine.docs import spec as S
from app.theme_engine.gates.run import grade
from tests.company_engine import cdeck1a_fixtures as FX
from tests.depth210_expect import others

BUILT_AT = "2026-12-16T00:00:00+00:00"


def _peer_reader(inp: dict):
    """Each listed peer's stored page: the company's own page under the peer's name, its figures moved apart (production's shape:
    intel/routes.public_facts, read by model/peers through the theme engine's figures)."""
    pf, members = inp["page_facts"], inp["peers"]["members"]

    def read(sym):
        i = next((k for k, m in enumerate(members) if m["symbol"] == sym), None)
        if i is None:
            return None
        f = copy.deepcopy(pf)
        f.update({"symbol": sym, "name": members[i]["name"], "market_cap": pf["market_cap"] * (0.6 + 0.1 * i),
                  "pe": round(pf["pe"] * (0.7 + 0.08 * i), 1), "pb": round(pf["pb"] * (1 + 0.2 * i), 2),
                  "roce": round(pf["roce"] * (0.8 + 0.12 * i), 1), "roe": round(pf["roe"] * (1 + 0.1 * i), 1)})
        f["growth"] = {k: (v * (0.5 + 0.15 * i) if v is not None else None) for k, v in (f.get("growth") or {}).items()}
        return f
    return read


@pytest.fixture(scope="module")
def maruti():
    inp = FX.golden("maruti")
    c = FX.companies()["maruti"]
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers(peer_facts=_peer_reader(inp)))
    ch = K.ManagementChange(date="2025-05-12", role="auditor", kind="resigned", url="https://example.com/a.pdf", reason_state="not_read")
    m = b.model.model_copy(update={"management": b.model.management.model_copy(update={"changes": [ch]})})
    return m


@pytest.fixture(scope="module")
def specs(maruti):
    return {aud: to_json(deck.build(maruti, audience=aud)) for aud in ("", "admin")}


def sec(spec: dict, sid: str) -> dict:
    return next(s for s in spec["sections"] if s["id"] == sid)


def blk(s: dict, bid: str) -> dict:
    return next(b for b in s["blocks"] if b["id"] == bid)


def codes(fs) -> list[str]:
    return sorted({f.code for f in fs})


# ---------- the fixed deck reads clean ----------
@pytest.mark.parametrize("aud", ["", "admin"])
def test_the_maruti_deck_has_no_reader_defect(maruti, specs, aud):
    # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
    assert others(W.check(specs[aud], maruti)) == [], [(f.code, f.subject, f.message) for f in W.check(specs[aud], maruti)]


# ---------- W1 ----------
def _times(spec: dict) -> None:
    """The live defect put back into the peers' title that prints the multiple."""
    for sp in blk(sec(spec, "peers"), "peer_table")["meta"]["headline_spans"]:
        sp["text"] = sp["text"].replace(" earnings against", " times earnings against")


def test_w1_the_multiple_is_never_followed_by_times(specs):
    # (changed on purpose, deck241: the title with the multiple is the one of the peers' table, behind the picture of the circles)
    head = S.joined_text(blk(sec(specs[""], "peers"), "peer_table")["meta"]["headline_spans"])
    assert " times " not in sec(specs[""], "peers")["headline"]
    assert " times " not in head and "x earnings against a peer median of" in head, head
    assert not [w for w in list(MK.METRIC_WORDS.values()) + list(VS.WORDS.values()) if "times" in w]
    bad = copy.deepcopy(specs[""])
    sec(bad, "peers")["headline"] = head.replace("x earnings", "x times earnings")
    assert codes(W.w1(bad)) == ["W1"]
    bad = copy.deepcopy(specs[""])                # and where it is printed now
    _times(bad)
    assert codes(W.w1(bad)) == ["W1"]


# ---------- W2 ----------
def test_w2_each_axis_names_its_own_unit(specs):
    sc = blk(sec(specs[""], "peers"), "peer_scatter")["meta"]
    assert sc["y_label"] == "P/E (x)" and sc["x_label"] == "ROCE (%)" and sc["unit"] == ""
    assert W.w2(specs[""]) == []
    bad = copy.deepcopy(specs[""])
    m = blk(sec(bad, "peers"), "peer_scatter")["meta"]
    m.update(y_label="P/E", x_label="ROCE")
    m.pop("unit")                               # the scatter's own default (%) on both axes: the live deck's "P/E (%)"
    got = W.w2(bad)
    assert len(got) == 1 and "y axis" in got[0].message and "'P/E (%)'" in got[0].message


# ---------- W3 ----------
def test_w3_peer_figures_are_kept_under_the_companys_own_ids():
    inp = FX.golden("maruti")
    p, _ = P.peer_set(inp, "autos", False, _peer_reader(inp))
    one = next(m for m in p.members if m.figures)
    assert {"sales_cagr_5y", "sales_cagr_3y", "profit_cagr_5y", "ebitda_margin", "net_margin", "roce", "roe", "pe"} <= set(one.figures)
    assert not {"sales_5y", "sales_3y", "profit_3y", "profit_5y", "ebitda", "net"} & set(one.figures)
    assert all(k == fv.key for k, fv in one.figures.items())
    assert p.enough and {"sales_cagr_5y", "ebitda_margin", "roce", "roe", "profit_cagr_5y"} <= set(p.aggregates)


def test_w3_the_company_has_its_own_ratios_beside_its_peers(maruti, specs):
    sym = maruti.header.symbol
    for k in ("roce", "roe", "ebitda_margin", "net_margin", "debt_equity"):      # a yearly ratio: its latest year
        assert RF.usable(maruti, f"co:{sym}:{k}") and RF.value(maruti, f"co:{sym}:{k}") == maruti.ratios.series[k][-1].value
    s = sec(specs[""], "peers")
    own = next(r for r in blk(s, "peer_table")["rows"] if r["key"] == sym)["cells"]
    assert own["roce"].get("ref") == f"co:{sym}:roce" and own["roe"].get("ref") == f"co:{sym}:roe"
    meds = {r["key"]: r["cells"]["own"] for r in blk(s, "peer_medians")["rows"]}
    assert meds["roce"].get("ref") and meds["roe"].get("ref")
    assert any(p["symbol"] == sym for p in blk(s, "peer_scatter")["meta"]["points"])
    # every peer's five-year sales growth is filled from its stored page, as the company's is from its statements
    assert all(r["cells"]["sales_cagr_5y"].get("ref") for r in blk(s, "peer_table")["rows"] if r["key"] != sym)
    # the findings page gets its scorecard against the peers' medians back (it needs three measures both have)
    assert blk(sec(specs[""], "findings"), "scorecard")


def test_w3_reads_a_blank_own_figure_a_one_row_column_and_a_missing_dot(maruti, specs):
    sym = maruti.header.symbol
    bad = copy.deepcopy(specs[""])
    s = sec(bad, "peers")
    t = blk(s, "peer_table")
    next(r for r in t["rows"] if r["key"] == sym)["cells"]["roce"] = {"text": "–"}
    # the column left filled by one row, the company's own: (changed on purpose, gold196: recaptured inputs 19 Dec) the recapture keeps
    # MARUTI's 11-year statements, so its own five-year growth prints, and every peer's is blanked here (on 16 Dec the company's was "–" and
    # all peers' but the first were blanked)
    for r in t["rows"]:
        if r["key"] != sym:
            r["cells"]["sales_cagr_5y"] = {"text": "–"}
    next(r for r in blk(s, "peer_medians")["rows"] if r["key"] == "roe")["cells"]["own"] = {"text": "–"}
    sc = blk(s, "peer_scatter")["meta"]
    sc["points"] = [p for p in sc["points"] if p["symbol"] != sym]
    msgs = [f.message for f in W.w3(bad, maruti)]
    assert any("own roce is '–'" in x for x in msgs) and any("own roe is '–' beside its peers' median" in x for x in msgs)
    assert any("column sales_cagr_5y is filled by one row" in x for x in msgs) and any("no dot is" in x for x in msgs)


def test_w3_the_family_median_beside_five_years_is_five_years(maruti):
    fam = maruti.valuation.assumes.family_median
    assert fam is not None and fam.source.ref == "co:peers:profit_cagr_5y"
    assert fam.value == pytest.approx(maruti.peers.aggregates["profit_cagr_5y"].value, abs=0.01)


# ---------- W4 ----------
def test_w4_a_sentence_is_said_once(specs):
    s = sec(specs["admin"], "assumes")
    words = " ".join(x["text"] for x in blk(s, "assumes_inputs")["rows"][0]["spans"])
    assert "not a forecast" not in words and words.startswith("Inputs:")
    assert blk(s, "assumes_grid")["how_to_read"].endswith("Arithmetic on today's price, not a forecast.")
    assert W.w4(specs["admin"]) == []
    bad = copy.deepcopy(specs["admin"])
    blk(sec(bad, "assumes"), "assumes_inputs")["rows"][0]["spans"].insert(0, {"text": "Arithmetic on today's price, not a forecast. "})
    assert codes(W.w4(bad)) == ["W4"]


def test_said_once_drops_a_repeated_sentence_and_keeps_marks():
    from app.theme_engine.docs import spec as S
    bl = [S.visual("kpi_tiles", "a", "A", {"tiles": []}, "One thing is said here. Marked n.m. where it means nothing."),
          S.words("b", [{"text": "One thing is said here. "}, {"text": "Another thing is new."}]),
          S.words("c", [{"text": "One thing is said here."}])]
    got = B.said_once(bl)
    assert [b.id for b in got] == ["a", "b"] and got[1].rows[0]["spans"] == [{"text": "Another thing is new."}]
    assert got[0].how_to_read == bl[0].how_to_read
    assert B.sentences("Marked n.m. where it means nothing. Next.") == ["Marked n.m. where it means nothing. ", "Next."]


# ---------- W5 ----------
def test_w5_a_count_of_one_is_singular(maruti, monkeypatch):
    # (changed on purpose, deep206deck: one change joins the filings page, so the page that heads "1 change of its officers" is built
    # with the join off)
    monkeypatch.setattr(MG, "CARDS_MIN", 1)
    specs = {"": to_json(deck.build(maruti))}
    head = sec(specs[""], "management")["headline"]
    assert head.startswith("1 change of its officers filed, the latest on"), head
    assert H.first(maruti, [H.Count("mgmt:changes", " change", " changes")]) [-1]["text"] == " change"
    bad = copy.deepcopy(specs[""])
    sec(bad, "management")["headline"] = head.replace("1 change of", "1 changes of")
    assert codes(W.w5(bad)) == ["W5"]
    sec(bad, "management")["headline"] = "Of the 1 promise, 1 were met"
    assert codes(W.w5(bad)) == ["W5"]
    for fine in ("1 business", "+0.1 pts on the quarter", "1 Dec 2026", "21 changes", "1.5x equity"):
        sec(bad, "management")["headline"] = fine
        assert W.w5(bad) == [], fine


def test_w5_a_lenders_revenue_takes_a_singular_verb():
    m = MB.build(FX.golden("hdfcbank"), BUILT_AT, MB.Readers())
    js = to_json(deck.build(m))
    head = sec(js, "quarters")["headline"]
    assert head.startswith("Revenue in the ") and " quarter was " in head, head
    assert W.w5(js) == []


# ---------- W6 ----------
def test_w6_the_pages_are_not_half_empty(specs):
    assert W.w6(specs[""]) == [] and W.w6(specs["admin"]) == []
    # what the price assumes is one page: its grid's figures as a table are in the appendix
    s = sec(specs["admin"], "assumes")
    assert blk(s, "assumes_table")["meta"].get("appendix")


def test_w6_one_officer_change_keeps_its_page_filled_for_every_reader(maruti, specs):
    # a filed auditor resignation is material: it stays in the body for every reader.
    # (changed on purpose, deep206deck: one change with no promise read is a table on the filings page, never a page of its own led by
    # count tiles "1, 1, 0, 0"; the method page says where it is)
    for aud in ("", "admin"):
        assert not [x for x in specs[aud]["sections"] if x["kind"] == "management"]
        s = next(x for x in specs[aud]["sections"] if x["kind"] in ("ownership", "events")
                 and any(b["id"] == "officer_changes_table" for b in x["blocks"]))
        assert not blk(s, "officer_changes_table")["meta"].get("appendix")
        row = blk(s, "officer_changes_table")["rows"][0]["cells"]
        assert row["role"]["text"] == "Auditor" and row["kind"]["text"] == "Resigned"
    said = [o for o in specs[""]["omitted"] if o["id"] == "management"]
    assert said and ("Filings and events" in said[0]["why"] or "Who owns it" in said[0]["why"])


def test_few_named_risks_join_the_filings_page_and_the_method_page_says_so():
    # (changed on purpose, gold196: recaptured inputs 19 Dec) BHARTIARTL's recapture keeps its daily closes, so its risks are listed under
    # its price line; MSFT (no closes stored) names three short risks, too short to fill half a page as cards (base.under_half), and they
    # join its filings page
    b = serve.build("US", "MSFT", built_at=BUILT_AT, inputs=FX.golden("msft"), readers=MB.Readers())
    js = to_json(b.spec)
    assert "risks" not in [s["kind"] for s in js["sections"]]
    ev = sec(js, "events")
    t = blk(ev, "risks_named")
    assert not t["meta"].get("appendix") and len(t["rows"]) < B.CARDS_TWO_UP
    bh = serve.build("IN", "BHARTIARTL", built_at=BUILT_AT, inputs=FX.golden("bhartiartl"), readers=MB.Readers())
    rk = sec(to_json(bh.spec), "risks")
    assert blk(rk, "price_line") and blk(rk, "risks_named")
    from app.theme_engine.gates.layout import laid_out
    _p, pg, _r, _a = laid_out(js)
    assert any(pl.block == "risks_named" for p in pg.pages if p.kind != "appendix" for pl in p.placements)     # on a body page
    gaps = blk(sec(js, "method"), "gaps")
    assert any("they are on the page 'Filings and events'" in r["cells"]["what"]["text"] for r in gaps["rows"] if r["key"] == "left:risks")


def test_the_method_page_holds_its_definitions_and_one_reason_is_said_once():
    from app.theme_engine.gates.layout import laid_out
    for slug in ("bajfinance", "hdfcbank"):
        c = FX.companies()[slug]
        b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())
        js = to_json(b.spec)
        _p, pg, _r, _a = laid_out(js)
        page = next(p for p in pg.pages if p.section == "method" and p.kind == "section")
        assert {pl.block for pl in page.placements} >= {"how_made", "definitions"}, slug
        gaps = blk(sec(js, "method"), "gaps")["rows"]
        family = [r for r in gaps if "not a page of this family's deck" in r["cells"]["what"]["text"]]
        assert len(family) == 1 and family[0]["key"] == "left:cash+working_capital+balance", slug
        assert family[0]["cells"]["where"]["text"] == "Profit into cash; Working capital; Balance sheet"


def test_w6_reads_a_page_of_one_card(maruti, monkeypatch):
    monkeypatch.setattr(MG, "CARDS_MIN", 1)       # the rule off: one change leads a page of its own, as on the live deck
    # (changed on purpose, ui197 round 2: two short pages now share one, so the page of one card is merged away; W6's reading of such a
    # page is checked with that merge off)
    from app.theme_engine.layout import paginate as PG
    monkeypatch.setattr(PG, "SHORT", 0.0)
    js = to_json(deck.build(maruti))
    assert sec(js, "management")["kind"] == "management"
    assert any("half empty" in f.message for f in W.w6(js))


@pytest.mark.parametrize("slug", FX.slugs())
def test_w6_no_golden_findings_page_is_half_empty(slug):
    c = FX.companies()[slug]
    b = serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())
    js = to_json(b.spec)
    assert not [f for f in W.w6(js) if f.subject == "company:page 2"], slug
    got = others(W.check(js, b.model))       # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
    assert got == [], [(f.code, f.subject, f.message) for f in got]


# ---------- the grade ----------
def test_a_reader_defect_holds_the_grade_under_a():
    w = Finding(code="W5", severity="P1", subject="company:x", message="a count of one with a plural")
    d = Finding(code="D1", severity="P1", subject="company:page 3", message="59% full")
    assert run.held_under_a(grade([w])).grade == "B" and run.held_under_a(grade([w])).score == run.HELD_SCORE
    assert run.held_under_a(grade([d])).grade == "A"                     # another P1 alone grades as it did
    assert run.held_under_a(grade([w, d, d, d, d])).score == 85          # a lower score is kept
    assert run.held_under_a(GateReport(stage="x", grade="incomplete")).grade == "incomplete"


def test_the_live_defects_grade_the_deck_under_a(maruti, specs):
    bad = copy.deepcopy(specs[""])
    _times(bad)
    r = run.docs(maruti, bad)
    assert "W1" in {f.code for f in r.findings} and r.grade != "A"


def test_a_source_of_many_filings_is_said_in_its_own_number():
    """Release 246: "The SEC filings is not stored for the company"."""
    from app.company_engine.figures import sector
    assert sector.not_kept("sec_filing") == "the SEC filings are not stored for the company"
    assert sector.not_kept("annual_report") == "the annual report is not stored for the company"
    assert sector.not_held("results") == "the quarterly results do not hold it" and sector.not_held("page") == "the stored page does not hold it"
    assert sector.SEVERAL <= set(sector.SOURCE_WORDS)
