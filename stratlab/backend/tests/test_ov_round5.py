"""The engine's review, rounds 5 and on (30 Dec 2026): what a reader found in more decks, themes and workbooks, each as one rule of the shared engine."""
import json
import re
from pathlib import Path

import pytest

from app import report_card as RC
from app.company_engine.docs.sections import base, management as MG, market, trades
from app.company_engine.figures import business as B, events as EV
from app.theme_engine.narrative import blurbs, layer_text as LT, text as T
from tests.company_engine import compare_fixtures as CF


def ctx(slug):
    return base.Ctx(model=CF.golden(slug))



# ---------- what a call's sentence names ----------
def test_a_sentence_of_a_call_with_two_percentages_names_no_target():
    q = ("And we have been guiding on this point that 13.1% in this year should be in the range of anything upwards of 17%, 18% with addition of insurance, "
         "with addition of various other levers of growth in margin that the Company is working on.")
    assert RC.fix({"metric": "margin", "low": 13.1, "unit": "%", "period": "FY26", "what": q[:160], "quote": q}) is None
    asked = "And when you say again on the guidance part, you are talking about probably a margin compression from here on because we ended the year at 24.2%."
    assert RC.fix({"metric": "margin", "low": 24.2, "unit": "%", "period": "FY27", "what": asked, "quote": asked}) is None
    past = "We delivered, as you would have seen through our press release, a revenue growth of 6% for this quarter, on the back of all our brands."
    assert RC.fix({"metric": "revenue_growth", "low": 6, "unit": "%", "period": "FY27", "what": past, "quote": past}) is None


def test_a_sentence_of_a_call_loses_its_speaker_and_its_first_words():
    q = "Nitin Agarwal: But steadily, we will be looking forward to grow about 2% to 3% this year on our diagnostic margins."
    got = RC.fix({"metric": "margin", "low": 2, "high": 3, "unit": "%", "period": "FY26", "what": q, "quote": q})
    assert got["what"] == "Steadily, we will be looking forward to grow about 2% to 3% this year on our diagnostic margins."
    line = "EBITDA margin of 20% to 22%, with revenue growth of 15%"                     # a line written for the target stays, whatever else it says
    assert RC.fix({"metric": "ebitda_margin", "low": 20, "high": 22, "unit": "%", "what": line, "quote": "we guide to a margin of 20% to 22%"})["what"] == line


@pytest.mark.parametrize("g,unit,said", [
    ({"low": 500, "unit": "crore", "metric": "ebitda", "what": "EBITDA per metric ton of ₹500 (a per-ton figure, not crore)", "quote": "cross an EBITDA per metric ton of INR500."}, "", "₹500 a ton"),
    ({"low": 2800, "unit": "crore", "metric": "other", "what": "Stand-alone gold loan branches at year end (count, not crore)", "quote": "close to 2,800 on stand-alone gold branches"}, "", "2,800"),
    ({"low": 60, "high": 62, "unit": "%", "metric": "other", "what": "New loans of 60 to 62 million in the year (million, not %)", "quote": "between 60 million to 62 million new loans"}, "million", "60 to 62 million"),
    ({"low": 2500, "unit": "%", "metric": "other", "what": "Renewable capacity of about 2.5 GW in FY27", "quote": "the so-called 2.5, we will do 100% for ourselves."}, "", "2,500 MW"),
    ({"low": 1500, "unit": "crore", "metric": "ebitda", "what": "EBITDA of about ₹1,500 crore", "quote": "we are guiding near INR 1,500 crore of EBITDA"}, "crore", "₹1,500 crore"),
    ({"low": 25, "high": 40, "unit": "%", "metric": "other", "what": "Improvement in costs of 25 to 40 basis points (bps, not %)", "quote": "a 25 to 40 basis point improvement"}, "bps", "25 to 40 bps")])
def test_a_figure_named_on_a_call_carries_its_own_unit(g, unit, said):
    once = RC.fix({"period": "FY27", **g})
    twice = RC.fix(once)
    assert (once["unit"], once["what"]) == (twice["unit"], twice["what"]) == (unit, once["what"]) and "not " not in once["what"]
    row = {**twice, "unit": twice["unit"] or RC.counted_in(twice)}
    assert B._target(row) == said


def test_a_promise_whose_words_hold_a_figure_is_not_said_to_name_none():
    assert MG.names_a_figure("Start-up losses of about ₹150 crore expected from the new hospitals next year")
    for w in ("New hospitals to break even by Q3-Q4 of next year", "Demerger to complete by end of FY26", "Beds to open in the next 12 to 18 months", "Listing by 31 December 2026"):
        assert not MG.names_a_figure(w), w


# ---------- filings and trades ----------
def filing(day, name, url="", **k):
    return {"at": day, "name": name, "title": name, "url": url, **k}


def test_a_filing_is_one_event_whichever_lists_hold_it():
    f = {"red_flags": [{"at": "2026-11-02", "subject": "Amalgamation/Merger", "label": "Acquisition, merger or stake", "url": "https://x/a.pdf", "category": "deal", "severity": "info"}],
         "page": [filing("2026-11-02", "Acquisition, merger or stake: Amalgamation/Merger", "https://x/a.pdf"), filing("2026-11-04", "Analyst or investor meeting: Investor Meet/Con. Call Updates", "https://x/b.pdf"),
                  filing("2026-12-09", "Financial results: Clarification - Financial Results")]}
    kept = {"rows": [{"at": "2026-12-09", "category": "results", "label": "Financial results", "severity": "info", "subject": "Clarification - Financial Results"},
                     {"at": "2026-11-04", "category": "investor_meet", "label": "Analyst or investor meeting", "severity": "info", "subject": "Investor Meet/Con. Call Updates", "url": "https://x/b.pdf"},
                     {"at": "2026-11-04", "category": "board", "label": "Board meeting", "severity": "info", "subject": "Investor Meet/Con. Call Updates", "url": "https://x/c.pdf"}]}
    evs, *_ = EV.look_back({"region": "IN", "symbol": "X", "as_of": "2026-12-18", "filings": f, "kept": {"filings": kept}})
    assert [(e.date, e.label, e.text) for e in evs] == [
        ("2026-12-09", "Financial results", "Clarification - Financial Results"), ("2026-11-04", "Board meeting", "Investor Meet/Con. Call Updates"),
        ("2026-11-04", "Analyst or investor meeting", "Investor Meet/Con. Call Updates"), ("2026-11-02", "Acquisition, merger or stake", "Amalgamation/Merger")]


@pytest.mark.parametrize("slug", ["itc", "apollohosp", "maruti", "bajfinance"])
def test_the_filings_list_says_the_kind_once_and_no_filing_twice(slug):
    c = ctx(slug)
    links = [(e.date, e.source.ref) for e in c.model.events if e.source and e.source.ref.startswith("http")]
    assert len(links) == len(set(links))
    table = next(b for b in market.events(c).blocks if b.id == "events_table")
    for r in table.rows:
        t = r["cells"]["what"]["text"]
        kind, _, rest = t.partition(": ")
        assert not rest.startswith(kind + ":"), t


def test_the_latest_trade_is_the_latest_and_a_name_is_a_name():
    c = ctx("apollohosp")
    sec = trades.trades(c)
    title = str(sec.headline)
    newest = max(t.date for t in c.model.ownership.trades)
    assert newest == "2026-11-25" and "25 Nov 2026" in title
    table = next(b for b in sec.blocks if b.id == "trades_table")
    at = [int(r["key"][1:]) for r in table.rows]
    days = [c.model.ownership.trades[i].date for i in at]
    assert days == sorted(days, reverse=True) and set(c.model.ownership.trade_summary.largest) & set(range(len(c.model.ownership.trades))) <= set(at)
    assert "P Vijayakumar Reddy" in [r["cells"]["who"]["text"] for r in table.rows]


# ---------- a part's words ----------
@pytest.mark.parametrize("said,left", [
    ("They earn rent and lease income, and the layer is set apart by its tower and data-centre core.", "They earn rent and lease income"),
    ("Akamai also delivers content, which sets this layer apart from pure security software.", "Akamai also delivers content"),
    ("They earn mainly from sales; this layer differs from the insurance layer in selling equipment.", "They earn mainly from sales"),
    ("What sets this layer apart is terminal density and pricing discipline.", ""),
    ("This layer brews beer and sells it through state-controlled distribution.", "This part brews beer and sells it through state-controlled distribution"),
    ("The layer is mixed by size, so scale and funding costs differ widely within it.", "The part is mixed by size, so scale and funding costs differ widely within it"),
    ("Makers of a thin layer of silicon.", "Makers of a thin layer of silicon.")])
def test_a_reader_is_told_of_parts_and_not_of_the_map(said, left):
    assert LT._said_of_it(said) == left


def test_an_empty_part_is_no_description():
    from app.intel.theme_kinds import NOT_A_PART
    assert NOT_A_PART.search("Layer is empty.") and not NOT_A_PART.search("This part makes glass bottles for bottlers.")


# ---------- a company's line ----------
@pytest.mark.parametrize("said,left", [
    ("IIFL offers offering diversified loans", "IIFL offers diversified loans"), ("It is a Non- Deposit taking lender", "It is a Non-Deposit taking lender"),
    ("Muthoot is NBFC that provides gold loans", "Muthoot is an NBFC that provides gold loans"), ("It is REIT that owns malls", "It is a REIT that owns malls"),
    ("It offers in In Vitro Fertilization", "It offers in In Vitro Fertilization")])
def test_a_line_says_a_word_once_and_takes_its_article(said, left):
    assert blurbs.undoubled(said) == left


def test_a_line_that_is_the_only_one_does_not_open_on_also():
    assert blurbs.opening("Kemper also offers life and other insurance.") == "Kemper offers life and other insurance."
    assert blurbs.opening("Kemper offers auto cover and also life insurance.") == "Kemper offers auto cover and also life insurance."


@pytest.mark.parametrize("line", ["The company has received an initial Rs.", "It is a diversified lender with a presence.", "The Government gave IREDA the 'Navaratna Status.",
                                  "Sammaan is a lender with a strong presence."])
def test_a_line_cut_before_its_point_is_weak(line):
    assert blurbs.weak(line)


# ---------- a theme's figures and titles ----------
def test_a_part_s_market_value_is_told_when_it_speaks_for_the_part():
    from app.theme_engine.figures.market_value import speaks
    assert not speaks({"BIG": None, "MID": None, "SMALL": 2.4}, {"BIG": 9000, "MID": 700, "SMALL": 3})
    assert speaks({"BIG": 500, "MID": None}, {"BIG": 9000, "MID": 700}) and speaks({"A": None}, {"A": None})


def test_a_measure_not_found_is_not_said_to_be_undisclosed():
    from app.theme_engine.narrative import headlines as TH
    from tests.theme_engine import r2b_fixtures as F
    m, _ = F.golden("nbfcs")
    n = m.aggregates["lens:kpis_populated:count"]
    none = m.model_copy(update={"aggregates": {**m.aggregates, n.id: n.model_copy(update={"value": 0})}})
    for kind in ("lens_means", "lens_means_main"):
        some, nil = T.joined(TH.headline(kind, m)), T.joined(TH.headline(kind, none))
        assert "disclose" not in some + nil and not re.search(r"\b0 of\b", nil) and not nil.endswith(" by")
        assert "found" in some


@pytest.mark.parametrize("slug", ["nbfcs", "hospitals", "us-software", "metals-mining"])
def test_no_page_says_the_parts_stand_in_an_order_the_theme_does_not_hold(slug):
    from app.theme_engine.docs.sections import base as TB, chain
    from tests.theme_engine import r2b_fixtures as F
    m, about = F.golden(slug)
    c = TB.ctx_for(m, "analysis", about)
    sec = chain.value_chain(c)
    said = json.dumps([b.model_dump() for b in sec.blocks if b], default=str) + str(sec.headline)
    assert "order goods" not in said.lower(), slug


def test_a_part_s_page_gives_every_company_it_lists_its_share():
    from app.theme_engine.docs.sections import pictures as P
    from app.theme_engine.model import build
    from tests.theme_engine import r2b_fixtures as F
    assert build.PEER_SHARES == P.SHARE_ROWS
    m, _ = F.golden("nbfcs")
    assert max(len(x) for x in m.lens.peer_shares.values()) == build.PEER_SHARES


def test_a_british_measure_is_not_looked_for_in_an_american_insurer():
    from app.theme_engine.lens import library
    lens = json.loads((Path(library.__file__).parent / "lenses" / "insurance.json").read_text())
    kpi = next(k for k in lens["kpis"] if k["id"] == "protection_share")
    assert kpi["markets"] == ["IN"]


def test_a_mix_counts_the_companies_of_the_theme_s_total():
    from tests.theme_engine import r2b_fixtures as F
    for slug in ("nbfcs", "insurance", "private-banks"):
        m, _ = F.golden(slug)
        total = set(m.aggregates["theme:revenue:sum"].members)
        for a in m.aggregates.values():
            if ":seg:" in a.id:
                assert set(a.members) <= total, (slug, a.id)


# ---------- round 6 ----------
def test_a_line_on_where_a_company_came_from_is_not_what_it_does():
    assert blurbs.not_business("Paccar traces its predecessors to Seattle Car Manufacturing Company formed in 1905.", "Paccar")
    assert blurbs.not_business("Kitex Garments Limited was incorporated in 1992 and is promoted by Mr. Sabu M Jacob.", "Kitex Garments Limited")
    for good in ("Acme was founded in 1951 and makes cotton yarn.", "Acme traces lost shipments for airlines.", "Acme makes glass and is promoted by the Rao family."):
        assert not blurbs.not_business(good, "Acme"), good
    assert blurbs.tidy("an Indore-registered trading -led company, a Pune- based maker") == "an Indore-registered trading-led company, a Pune-based maker"
    assert blurbs.tidy("short- and long-term loans - all secured") == "short- and long-term loans - all secured"


def test_an_industry_is_named_without_what_it_is_not():
    assert base.sec_industry("Biological Products, (No Diagnostic Substances)") == "Biological products"
    assert base.sec_industry("Pharmaceutical Preparations") == "Pharmaceutical preparations"


def test_the_peers_bars_are_of_a_figure_the_company_has():
    has = {"pe": ["B", "C"], "cap": ["A", "B", "C", "D"], "roe": ["B", "C", "D"]}
    assert market._barred(["pe", "roe", "cap"], has, "A") == ["cap", "roe", "pe"]
    assert market._barred(["pe", "cap"], {"pe": ["A", "B", "C"], "cap": ["A", "B", "C"]}, "A") == ["pe", "cap"]          # the family's multiple first
    assert market._barred(["pe"], {"pe": ["B", "C"]}, "A") == ["pe"]


def test_half_of_the_peers_is_not_only():
    from app.company_engine.docs import refs as R
    from app.company_engine.narrative import headlines as H
    from tests.test_ov_company_page import F
    m = F.cement()
    sym, own, n = m.header.symbol, R.value(m, f"co:{m.header.symbol}:pe"), len(m.peers.members) // 2 * 2

    def at(low):
        mem = [p.model_copy(update={"figures": {**p.figures, "pe": p.figures["roe"].model_copy(update={"key": "pe", "unit": "x", "value": own + (-5 if k < low else 5),
                                                                                                       "state": "ok"})}}) for k, p in enumerate(m.peers.members[:n])]
        got = m.model_copy(update={"peers": m.peers.model_copy(update={"members": mem})})
        return "".join(str(s.get("text") or s.get("name") or "") for s in H.peers_drawn(got, sym, "roe", "pe", [p.symbol for p in mem]))
    assert "half of its peers are priced lower" in at(n // 2) and "only" not in at(n // 2)
    assert "only" in at(1) and "half" not in at(1)


def test_a_run_in_heading_and_a_list_s_verbs_are_put_right():
    t = blurbs.undoubled("Milestones The Co.enjoys a market share. It manufactures, purchase and sells beverages /liquids.")
    assert t == "Milestones The Company enjoys a market share. It manufactures, purchases and sells beverages/liquids."
    assert blurbs.named(blurbs.headless("Business Operations: Union Bank of India lends across retail and farm loans.", "Union Bank of India"), "Union Bank of India").startswith("Union Bank of India lends")
    assert blurbs.garbled("BCL has a presence in the segment being a grain-based ethanol producers.")
    for good in ("SAL is a preferred supplier to leading manufacturers of cars.", "Acme sells to the leading producers of steel.", "Acme is a maker of tools for a group of exporters."):
        assert not blurbs.garbled(good), good
    assert T.sentences("Comfort Intech has evolved from an investment co. into a diversified business covering goods trading and liquor.", 70) != \
        "Comfort Intech has evolved from an investment co."


def test_a_share_that_prints_as_nothing_is_not_said():
    from app.theme_engine.viz import bold
    assert bold.a_share({"text": "0.0%"}) == "" and bold.a_share({"text": "0.1%"}) == "0.1%" and bold.a_share(None) == ""


def test_what_is_left_is_told_of_the_companies_that_file_it():
    from app.theme_engine.docs.sections import base as TB, depth
    from tests.theme_engine import r2b_fixtures as F
    said = {}
    for slug in F.golden_slugs():
        m, about = F.golden(slug)
        a, r = m.aggregates.get("theme:ebitda:weighted"), m.aggregates.get("theme:revenue:sum")
        if a is None or r is None or a.value is None:
            continue
        words = "".join(str(x.get("text") or x.get("display") or "") for x in depth._left_of_it(TB.ctx_for(m, "analysis", about)))
        said[a.n >= r.n] = words
        assert ("of it" in words) == (a.n >= r.n), slug
    assert said


def test_a_guide_names_the_pages_before_only_where_it_has_them():
    from app.theme_engine.docs.sections import base as TB, guide, lens
    from tests.theme_engine import r2b_fixtures as F
    for slug in ("private-banks", "cement", "it-services"):
        m, about = F.golden(slug)
        secs = guide.numbers(TB.ctx_for(m, "guide", about)) or []
        words = json.dumps([s.model_dump() for s in secs], default=str)
        if "On the pages before this one" in words:
            assert len(secs) > 1, slug


def test_words_a_pdf_broke_in_two_are_put_together():
    from app.company_engine.words import rejoined
    assert rejoined("as the ba se starts to kick in on a 2 -year CAGR basi s.") == "as the base starts to kick in on a 2-year CAGR basis."
    assert rejoined("We ex pect some r ecovery wit h our partners by the end of the year .") == "We expect some recovery with our partners by the end of the year."
    for same in ("the company's top lines and oil", "S and P rates it", "it rose in Q2 on a high base", "Vitamin B and C", "a cross-border loan", "Debt s and others"):
        assert rejoined(same) == same


def test_a_half_year_of_cash_and_of_seasons_is_said_as_it_is():
    from app.company_engine.docs.sections import lens as CL
    from app.company_engine.docs.sections.base import cell_words
    assert CL.in_period("6 months to Sep 2026") == " in the six months to Sep 2026" and CL.period_words("3 months to Sep 2026") == "Quarter to Sep 2026"
    assert cell_words("promoter (Bank)") == "Promoter (Bank)" and cell_words(None) == "–" and cell_words("eGov plan") == "eGov plan"


def test_a_double_name_has_two_capitals():
    from app.theme_engine.narrative import text as TT
    assert TT.short_name("Cleveland-cliffs Inc") == TT.short_name("CLEVELAND-CLIFFS INC.") == "Cleveland-Cliffs"
    assert TT.short_name("Dai-ichi Karkaria Ltd") == "Dai-ichi Karkaria" and TT.short_name("Mini-mill steel, pipe and alloy makers") == "Mini-mill steel, pipe and alloy makers"
    assert TT.short_name("TMC the metals company Inc.") == "TMC the metals company"
    assert blurbs.rewrite("Southern Copper believes Southern Copper Corporation is one of the largest integrated copper producers in the world.",
                          "Southern Copper Corp") == "Southern Copper says it is one of the largest integrated copper producers in the world."
    assert blurbs.rewrite("In particular, Martin Marietta Materials supplies resources for roads.", "Martin Marietta Materials Inc").startswith("Martin Marietta Materials supplies")


def test_the_company_a_title_names_is_named_on_its_chart():
    from app.theme_engine.viz import points
    pts = [{"name": f"Company {i}", "x": 10 + (i % 5) * 0.4, "y": 20 + (i % 7) * 0.5, "group": "", "size": 100 - i} for i in range(24)]
    sc = points.margin_growth(pts, w=6, h=3.2, lead="Company 22")
    assert sc.meta["named"][0] == "Company 22"


@pytest.mark.parametrize("stored, shown", [
    ("Asml Holding NV", "ASML Holding NV"), ("Axt Inc", "AXT Inc"), ("Kla Corp", "KLA Corp"), ("Dsp Mutual Fund", "DSP Mutual Fund"), ("Icici Bank Ltd", "ICICI Bank Ltd"),
    ("India Fund Iv AIF", "India Fund IV AIF"), ("Rezolve Ai", "Rezolve AI"), ("Dr Reddy's Laboratories Ltd", "Dr Reddy's Laboratories Ltd"), ("Revium Rx.", "Revium Rx."),
    ("Hal Robotics", "Hal Robotics"), ("Hardcastle & Waud Mfg", "Hardcastle & Waud Mfg"), ("Ups And Downs Inc", "Ups And Downs Inc")])
def test_letters_are_capitals_in_every_name(stored, shown):
    from app import stock_pages
    from app.intel import theme_data, theme_routes
    assert stock_pages.as_written(stored) == shown == theme_data.shown_name(stored)
    assert theme_routes.for_page({"layers": [{"companies": [{"symbol": "X", "name": stored}]}]})["layers"][0]["companies"][0]["name"] == shown


def test_no_row_of_the_appendix_is_dashes_and_a_market_value():
    from app.theme_engine.docs.sections import appendix, base as TB
    from tests.theme_engine import r2b_fixtures as F
    for slug in F.golden_slugs():
        m, about = F.golden(slug)
        sec = appendix.appendix(TB.ctx_for(m, "analysis", about))
        tables = {b.id: b for b in sec.blocks}
        for r in (tables["companies"].rows if "companies" in tables else []):
            cells = [v for k, v in (r.get("cells") or {}).items() if k not in ("name", "cap")]
            assert not cells or any(c.get("state") == "ok" for c in cells), (slug, r["key"])


# ---------- round 7 ----------
def test_the_parts_of_a_hundred_add_up_as_printed():
    from app.company_engine.docs import per100
    out = [("costs", "Running costs, less other income", 20.91), ("tax", "Tax", 0.94), ("wear", "Wear", 3.48), ("profit", "Profit kept", 2.76)]
    got = per100._whole(out, 28.08, 100.0)                       # HBG Hotels: the filed lines miss their total by ₹0.01 cr
    assert round(sum(round(p["value"], 2) for p in got), 2) == 100.0 and round(got[-1]["value"], 2) == 9.83 and got[0]["value"] == 74.43


def test_every_golden_companys_parts_add_up_to_the_hundred():
    from app.company_engine.docs import per100
    from tests.company_engine import cdeck1a_fixtures as S1
    n = 0
    for sym in S1.slugs():
        m = CF.golden(sym)
        ps = per100.parts(m, m.statements.years[-1].label)
        n += bool(ps)
        assert not ps or round(sum(round(p["value"], 2) for p in ps), 2) == 100.0, sym
    assert n >= 8


def test_a_company_left_at_the_end_of_a_line_goes():
    from app.theme_engine.narrative.blurbs import tidy
    assert tidy("Incorporated in 1993, Purple Finance Ltd provides micro and small enterprises with secured business loans Company.").endswith("secured business loans.")
    for right in ("It is a financial services Company.", "ABC Ltd is one of the largest dairy products Company.", "Hindustan Foods Company is a maker of foods."):
        assert tidy(right) == right


def test_a_share_below_nil_is_no_share():
    from app.company_engine.docs import refs as R
    m = CF.golden("tatapower")
    fv = (m.ratios.series.get("other_income_share_of_pbt") or [None])[-1]
    assert fv is not None
    assert R._fv(fv.model_copy(update={"value": -3.3, "state": "ok"}), "pct").state == "not_meaningful"
    assert R._fv(fv.model_copy(update={"value": 3.3, "state": "ok"}), "pct").value == 3.3


def test_coins_past_the_hundred_stop_at_the_nearest_half():
    from app.theme_engine.viz import bold_account as BA
    def drawn(v):
        rows = [{"key": "costs", "name": "Running costs", "cell": {"text": "x", "value": v}}]
        return BA.coins_over(rows, w=12.0, h=4.6, total={"text": "x", "value": v}, count="Spent", under="more", beyond="beyond it")
    a, b, c = drawn(103.24), drawn(103.4), drawn(100.1)
    assert (a.meta["coins"], b.meta["coins"], c.meta["coins"]) == (103, 104, 101)


def test_a_names_ending_before_a_bracket_ends_no_sentence():
    t = "It also provides products. Innodata Inc. (Nasdaq: INOD) is a global data company. It sells to Dr. Reddy's. Made by Tata Steel Ltd. The end."
    got = base.sentences(t)
    assert "".join(got) == t and len(got) == 5 and got[1].startswith("Innodata Inc. (Nasdaq: INOD) is")


def test_a_peer_left_out_for_its_kind_is_not_too_few_peers():
    from app.company_engine.docs.sections import closing
    assert not closing.GAP_WORDS["too_few_peers"]


def test_the_peers_bars_say_how_many_peers_have_one():
    assert market._who(10, 9) == "the nine of its ten peers with the figure" and market._who(10, 10) == market._who(3, 0) == "its peers"
    assert market._who(4, 1) == "the one of its four peers with the figure"


def test_a_first_line_stands_by_itself():
    from app.one_sentence import why_not          # (changed on purpose: the page's own check gave way to the one gate of every page)
    _says = lambda x, first, name="Foo Ltd": not why_not(x, name)          # noqa: E731
    for x in ("Department of Defense) providing a comprehensive suite of mission-critical solutions.", "Government and allies.", "GAAP.",
              "Yosef Eichorn graduated from Empire State College with a BS in Liberal Arts.", "This segment develops, produces and markets jet aircraft.",
              "In addition, a new plant is commencing production in Vietnam.", "However, the Company made the decision to enter mining.",
              "ASML Holding N.V. is a public limited liability company organized under Dutch law."):
        assert not _says(x, True), x
    assert _says("It is primarily engaged in the development of IT parks.", True) and _says("Peraso sells millimeter wavelength chips and memory (SRAM) chips.", True, "Peraso Inc")
    # a list with its marks, a legal form between the name and its verb, and a sentence that leans on another are left out, not repaired
    assert not _says("Peraso sells: i) millimeter wavelength chips, and ii) memory (SRAM) chips.", True, "Peraso Inc") and not _says("These are made at the company's own plants.", False)


def test_sentences_keep_initials_and_names_whole():
    for t, n in (("W. R. Berkley Corporation is an insurer. It grew.", 2), ("Arthur J. Gallagher & Co. sells insurance. It grew.", 2), ("V.S.T. Tillers makes tractors.", 1),
                 ("It sells U.S. Food and Drug Administration cleared devices. It grew.", 2), ("It builds homes in the U.S. We offer loans.", 2),
                 ("It works with M/s. Lelon Electronics and Nath Farms Pvt. Ltd. It grew.", 2)):
        got = base.sentences(t)
        assert len(got) == n and "".join(got) == t, got


def test_an_article_on_a_word_is_no_description():
    from app.theme_engine.narrative import blurbs as B
    assert not B._text_of("A shell corporation is a company or corporation with no significant assets. Shell companies may be registered to an address.")
    assert not B._text_of({"profile": "A mineral resource is a reasonable estimate of mineralization."})
    assert B._text_of("A global transformation is underway, and we believe Bandwidth is at its centre.")
    assert B.unheaded("It is engaged in manufacturing/ trading of tea. One of Indias leading makers.") == \
        "It is engaged in manufacturing and trading of tea. One of India's leading makers."
    assert "grinding/honing" in B.unheaded("It offers welding, grinding/honing and plating.")
    assert [B._third(v) for v in ("continued", "may", "acquired", "need", "design")] == ["continued", "may", "acquired", "needs", "designs"]
    assert B._we("We substantially redesigned our programs.", "Relmada") == "Relmada substantially redesigned its programs."


def test_one_set_of_accounts_is_counted_once():
    from types import SimpleNamespace as NS
    from app.theme_engine.figures import consolidation as C
    def fig(rev, ebitda, net, cap):
        v = lambda x: None if x is None else NS(value=x, period="FY25", usable=lambda: True)          # noqa: E731
        return NS(figures={k: v(x) for k, x in (("revenue", rev), ("ebitda", ebitda), ("net", net), ("cap", cap)) if x is not None})
    figs = {"TRP": fig(10696.25, 70.9, 23.1, 71713), "TCPA": fig(10679.49, 70.9, 23.1, None), "ES": fig(13547.2, 39.8, 12.5, 26508), "CNTHP": fig(13547.2, 39.8, 12.5, None),
            "NSARO": fig(13547.2, 39.8, 12.5, None), "A": fig(43.46, 11.0, 3.5, 96), "B": fig(43.35, 11.0, 3.5, 42), "PAA": fig(44262, 5.4, 3.2, 17436), "PAGP": fig(44262, 5.4, 0.6, 5210)}
    assert C.same_accounts(set(figs), figs) == {"TCPA": "TRP", "CNTHP": "ES", "NSARO": "ES"}


def test_a_parts_line_is_the_companys_own_business():
    """Every line the parts' pages would show for the 60 largest companies of each captured theme was read (round 7)."""
    from app.theme_engine.narrative import blurbs as B
    for name, x in (("Digital Realty Trust Inc", "The digital economy continues to grow and change how enterprises create and deliver value."), ("PG&E Corp", "The Utility generates revenues mainly through the sale of electricity."),
                    ("Wells Fargo & Co", "(the Bank) was the Company's principal subsidiary."), ("Evergy Inc", "Evergy operates primarily through the following wholly-owned direct subsidiaries listed below."),
                    ("Ameren Corp", "Ameren's subsidiaries are separate, independent legal entities with separate businesses."), ("Lowe's Companies Inc", "Lowe's common stock is listed on the New York Stock Exchange."),
                    ("Advani Hotels Ltd", "Advani Hotels is surrounded by landscaped gardens and a golf course."), ("Ashiana Housing Ltd", "Ashiana Housing is principal business activity of the company is Real Estate Development."),
                    ("Benares Hotels Ltd", "Benares Hotels operates its hotels, viz."), ("Balkrishna Industries Ltd", "Balkrishna Industries has a product range."), ("Solventum Corp", "Solventum is a health care company that.")):
        assert B.weak(x, name), x
    for name, x in (("Digital Realty Trust Inc", "Digital Realty owns and runs data centers in the United States and Europe."), ("Leonardo DRS Inc", "Leonardo DRS provides advanced defense technology to U.S. national security customers."),
                    ("Tamil Nadu Newsprint Ltd", "Tamil Nadu Newsprint manufactures and markets Paper, Paper Board, Cement, and generates Power.")):
        assert not B.weak(x, name), x


def test_a_line_is_cut_only_at_the_end_of_a_clause():
    from app.theme_engine.narrative import blurbs as B, text as T
    assert T.split_sentences("It is a low-cost provider of U.S. LNG sourced from gas basins. It grew. It is in the U.S. We sell.") == \
        ["It is a low-cost provider of U.S. LNG sourced from gas basins.", "It grew.", "It is in the U.S.", "We sell."]
    x = "Abercrombie & Fitch manages its business on a geographic basis, consisting of three reportable segments: Americas; Europe, the Middle East and Africa; and Asia-Pacific, with stores in each."
    assert "Americas." not in B.trimmed(x, 120, "Abercrombie & Fitch Co")
    assert B.fewer("Bank of Baroda provides various services, such as personal banking, corporate banking, international banking, and treasury services.", 130, "Bank of Baroda") == ""


def test_plain_verbs_take_only_deeds():
    from app.theme_engine.narrative import blurbs as B
    r = lambda t, n: B.rewrite(B.unheaded(t), n)          # noqa: E731
    assert "builds materials" not in r("Everest Industries Ltd is engaged in business of Building materials and Pre-Engineered Steel Buildings.", "Everest Industries Ltd")
    assert r("Alok Industries is engaged in manufacturing of textile, including mending and packing activities.", "Alok Industries Ltd").endswith("including mending and packing activities.")
    assert r("Universal Cables Ltd is predominantly engaged in the business of manufacturing a large range of power cables.", "Universal Cables Ltd") == "Universal Cables makes a large range of power cables."
    assert r("Shipping Corporation of India is engaged involved in business of transporting goods and passengers.", "Shipping Corporation of India Ltd").endswith(" transports goods and passengers.")
    assert r("UltraTech Cement, is the world's largest cement company outside China.", "UltraTech Cement Ltd").startswith("UltraTech Cement is ")
    assert r("Robust Hotels is engaged in managing and operating of hotel Hyatt Regency Chennai.", "Robust Hotels Ltd").endswith("Hyatt Regency Chennai.")
    assert r("Reliance Communications Ltd own and operate IP enabled networks.", "Reliance Communications Ltd") == "Reliance Communications owns and operates IP enabled networks."
    assert B.unheaded("It makes medicines.(Source : 202003 Annual Report Page No:159) The company grew.") == "It makes medicines. The company grew."
    assert B.headless("Market Position: UltraTech Cement is the largest.", "UltraTech Cement Ltd") == "UltraTech Cement is the largest."


def test_a_margin_not_reconciled_far_out_of_range_prints_nm():
    from app.theme_engine.docs import refs as R
    from app.theme_engine.figures import marks
    from app.theme_engine.contracts import FigureValue
    from types import SimpleNamespace as NS
    f = lambda v: FigureValue(key="ebitda", value=v, state="check", flags=["not_reconciled", ""])          # noqa: E731
    one = lambda v: R.resolve(NS(header=NS(region="US"), companies={"G": NS(figures=NS(figures={"ebitda": f(v)}, lender={}, insurer={}, us={}))}), "co:G:ebitda").state          # noqa: E731
    assert marks.mark_of(f(-17954.6)) == "unreconciled" and one(-17954.6) == "not_meaningful" and one(31.0) == "check"


def test_a_names_inner_capitals():
    from app.theme_engine.narrative.text import short_name
    for a, b in (("Nextera Energy Inc", "NextEra Energy"), ("Metlife Inc", "MetLife"), ("Horton D R Inc", "D.R. Horton"), ("Astrazeneca PLC", "AstraZeneca"), ("Hubspot Inc", "HubSpot"),
                 ("Mastec Inc", "MasTec"), ("Nstar Electric Co", "NSTAR Electric"), ("Apis India Ltd", "Apis India")):
        assert short_name(a) == b, short_name(a)
