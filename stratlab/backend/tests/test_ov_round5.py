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
