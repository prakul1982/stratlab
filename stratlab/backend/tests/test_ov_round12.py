"""ov r1, round 12: the engine's decks read as pictures (Affirm, Kite Realty, Hotels and casinos, HDFC Bank, IT services, ...); a rule each."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

HERE = Path(__file__).parent


@pytest.mark.parametrize("line,name,want", [
    ("American Healthcare REIT, Inc., a Maryland corporation, is a self-managed real estate investment trust, or REIT, that acquires clinical healthcare real estate.",
     "American Healthcare REIT, Inc.", "American Healthcare REIT is a self-managed real estate investment trust that acquires clinical healthcare real estate."),
    ("Chipotle Mexican Grill, Inc., a Delaware corporation, together with its subsidiaries, owns and operates Chipotle Mexican Grill restaurants.", "Chipotle Mexican Grill Inc",
     "Chipotle Mexican Grill owns and operates Chipotle Mexican Grill restaurants."),
    ("Canadian Natural Resources Limited, or CNRL or Canadian Natural is a senior Canadian oil and natural gas company.", "Canadian Natural Resources Ltd",
     "Canadian Natural Resources is a senior Canadian oil and natural gas company."),
    ("The Bank of New York Mellon Corporation, a Delaware corporation, is a global financial services platforms company.", "Bank of New York Mellon Corp",
     "Bank of New York Mellon is a global financial services platforms company."),          # it read "Bank of New York Mellon of New York Mellon Corporation"
    ("Tech Mahindra provides comprehensive range of IT services.", "Tech Mahindra Ltd", "Tech Mahindra provides a comprehensive range of IT services."),
    ("Hatsun Agro Product Ltd has been in business for over 50 years.", "Hatsun Agro Product Ltd", ""),
    ("Through its two title underwriting subsidiaries, ITIC and NITIC, the Company underwrites title insurance.", "Investors Title Co",
     "Through its two title underwriting subsidiaries, ITIC and NITIC, Investors Title underwrites title insurance.")])
def test_a_companys_own_line_is_said_by_its_name_without_its_law_form(line, name, want):
    from app.theme_engine.narrative import blurbs as B
    got = B.rewrite(line, name)
    assert got == want or not want and (not got or B._not_a_fact(got, name))


@pytest.mark.parametrize("line,name", [
    ("Odigma Consultancy Solutions has a national presence.", "Odigma Consultancy Solutions Ltd"),
    ("Studio City conducts its principal activities through its subsidiaries, which are primarily located in Macau.", "Studio City Ltd"),
    ("Tata Consultancy Services is the flagship company and a part of Tata group.", "Tata Consultancy Services Limited"),
    ("Financial holding company status provided the Corporation with the flexibility to offer insurance products.", "Chemung Financial Corp"),
    ("Hines Global Income Trust is sponsored by Hines, a fully integrated global real estate investment firm.", "Hines Global Income Trust")])
def test_a_line_that_says_nothing_of_the_work_is_no_line(line, name):
    from app.theme_engine.narrative.blurbs import _not_a_fact
    assert _not_a_fact(line, name)


def test_a_sentence_too_long_for_a_line_gives_its_whole_clauses_and_never_a_cut_one():
    from app.theme_engine.narrative import blurbs as B
    long_ = ("Acme Homes acquires, owns and operates a portfolio of senior housing, focusing primarily on skilled nursing facilities, outpatient medical buildings and other "
             "healthcare-related facilities that it leases to operators across the United States, the United Kingdom and the Isle of Man under long leases.")
    assert B.lines_of(long_, "Acme Homes Inc", None, 240)[0] == "Acme Homes acquires, owns and operates a portfolio of senior housing."
    bad = ("Immersion is a premier licensing company focused on the invention, acceleration, and scaling through licensing of innovative haptic technologies that allow people to use "
           "their sense of touch to engage with products and experience the digital world around them in many ways and places.")
    assert not any(x.endswith("and scaling.") for x in B.lines_of(bad, "Immersion Corp", None, 240))


def test_two_sentences_with_no_space_are_two():
    from app.theme_engine.narrative import blurbs as B
    got = B.lines_of("K Z Leasing provides loans and finance.KZLFL is categorized as a loan company.", "K Z Leasing Ltd", None, 240)
    assert got and "finance.KZ" not in got[0]


def test_a_list_opens_with_no_comma_and_a_cut_never_ends_on_describing_or_joining_words():
    from app.deckkit.text import whole_clause
    from app.theme_engine.narrative.blurbs import tidy
    assert "including cargo handling" in tidy("Its services, including, cargo handling, are sold in India.")
    t = "Kite Realty is engaged in the ownership, operation, acquisition, development, and redevelopment of high-quality, open-air, grocery-anchored shopping centers and vibrant mixed-use assets in high-growth Sun Belt and select strategic gateway markets, which it leases to national, regional and local tenants under long leases."
    assert whole_clause(t, 135).endswith("development, and redevelopment")
    assert whole_clause("Grant Of Stock Options And Restricted Stock Units Under ESOP/RSU Scheme", 55) == "Grant Of Stock Options And Restricted Stock Units"


def test_a_name_filed_with_a_space_after_its_hyphen():
    from app.stock_pages import letters_up
    assert letters_up("Unified Data- Tech Solutions Ltd") == "Unified Data-Tech Solutions Ltd"


def test_a_parts_line_never_repeats_its_name_and_hotels_are_companies():
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.docs.sections import lens as L
    from app.theme_engine.narrative import layer_text as LT
    from tests.theme_engine import r2b_fixtures as F
    m = F.synthetic()[0][1].model_copy(deep=True)
    at, name = m.layers[0].def_.id, "Residential and healthcare REITs"
    m.layers[0].def_ = LayerDef(id=at, name=name, includes=["healthcare REITs"])
    assert LT.scope(m, at) == "" and "healthcare REITs" not in LT.what(m, at)
    m.layers[0].def_ = LayerDef(id=at, name=name, includes=["student housing"])
    assert "student housing" in LT.scope(m, at)
    assert "hotels" not in L._ARE and "hospitals" not in L._ARE and L._ONE["hotels"] == "hotel" and L._ONE["hospitals"] == "hospital"


def test_the_note_of_the_measures_not_stored_adds_up_with_the_title():
    """Ports and shipping: "found so far: 3 of the 15" over a table of two; one line still, or a full table sends it to the back (Private banks)."""
    from app.theme_engine.docs.sections.lens import not_disclosed_note as note
    assert note(["Turnaround"], 10, ["Growth", "Branches"]) == "Not stored for any company counted: Turnaround, and ten of twelve wider ones." or \
        note(["Turnaround"], 10, ["Growth", "Branches"]) == "Not stored for any company counted: Turnaround and ten of twelve wider ones."
    assert note(["Turnaround"], 0, ["Growth"]).endswith("The wider measure found is in the appendix.")
    assert note(["A", "B"], 3) == "Not stored for any company counted: A, B, and three wider measures."


def _golden(slug):
    from app.company_engine.docs import deck
    from tests.company_engine.compare_fixtures import golden
    return deck.build(golden(slug), audience="pro")


def test_hdfc_bank_says_each_thing_once_and_right():
    d = _golden("hdfcbank")
    text = json.dumps(d.model_dump() if hasattr(d, "model_dump") else d, default=str, ensure_ascii=False)
    assert "During market hours" not in text and "With the market shut" in text          # its results come out on a Saturday
    assert '"Retail loans"' in text and " made up " in text and " was 53.0%" not in text
    assert "not stored yet, so no series is broken by one: not read yet" not in text
    assert "of these measures" not in text and "of its capital and returns measures" in text


def test_a_share_the_split_prints_is_not_said_to_be_missing():
    from app.company_engine.docs.sections import segments as SG
    from tests.company_engine.compare_fixtures import golden
    from app.company_engine.docs import deck
    ctx = deck.context(golden("hdfcbank")) if hasattr(deck, "context") else None
    if ctx is None:
        from app.company_engine.docs.sections.base import Ctx
        ctx = Ctx(golden("hdfcbank"))
    assert SG.says_share(ctx, "Retail share of loans")
    assert not SG.says_share(ctx, "Small business share of loans") and not SG.says_share(ctx, "Retail share of revenue") and not SG.says_share(ctx, "CASA ratio")


def test_a_workbook_with_no_price_opens_on_the_market_value_and_says_so():
    """Kite Realty: "the sales growth starts at a round 10% a year" over a cell of 37.2%; "eBITDA margin"; "1 year-ends, Dec 2025 to Dec 2025"; "A steady company" on one year."""
    import io

    import openpyxl
    from app.company_engine.docs import workbook as W
    from tests.company_engine.compare_fixtures import golden
    m = golden("msft").model_copy(deep=True)
    m.valuation.close = type(m.valuation.close)()
    wb = openpyxl.load_workbook(io.BytesIO(W.to_bytes(m, "")))
    said = [str(ws["A3"].value) for ws in wb if ws.title.startswith("DCF (")]
    assert said and all("round 10% a year" not in s for s in said) and any("today's market value" in s for s in said)
    words = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if isinstance(c.value, str))
    assert "eBITDA" not in words and " eV/" not in words


def test_the_bars_are_of_the_titles_figure():
    """Affirm, Astronics, Kite Realty, Rigel, Wayfair: a title about a margin over bars of market value."""
    from app.company_engine.docs.sections import market as MK
    from app.company_engine.docs.sections.base import Ctx
    from tests.company_engine import deck241_fixtures as D
    from tests.company_engine.compare_fixtures import golden
    m = D.with_peers(golden("tcs"), {"INFY": (440000.0, 16.0), "WIPRO": (181000.0, 13.0), "HCLTECH": (378000.0, 12.0)}, keys=(("cap", "₹ crore"), ("net_margin", "%")))
    sec = MK.peers(Ctx(m))
    bars = next(b for b in sec.blocks if b.id == "peer_bars")
    title = str(sec.headline)
    assert "net margin" in title.lower() and bars.title.lower().startswith("net margin"), (title, bars.title)
    v = MK._bars(Ctx(m), ["TCS", "INFY", "WIPRO", "HCLTECH"], "net_margin", median=True)
    assert len(v.meta["items"]) == 4
