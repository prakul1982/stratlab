"""R214: the live Biotech deck of 23 Dec led "Clinical-stage platform developers" with Eli Lilly ($65 bn of revenue), AbbVie, Novo Nordisk and Takeda, held
there as published after the stage rules had run, and "Research tools and diagnostics suppliers" held Amgen."""
import copy

from app.intel import theme_base as B

FIG = {"LLY": (65179.0, 43.9), "ABBV": (61160.0, 25.9), "JAZZ": (4267.6, -9.1), "SUPN": (719.0, 22.0), "TINY": (120.0, 30.0), "LOSS": (800.0, -40.0), "BIIB": (9890.0, 26.3),
       "ALNY": (3700.0, 15.0), "PFE": (62000.0, 38.0), "JNJ": (90000.0, 33.0), "GSK": (40000.0, 30.0), "TEVA": (16000.0, 28.0), "VTRS": (14000.0, 25.0), "ALKS": (1476.0, 19.0)}
WORDS = {"LLY": "Eli Lilly and Company is an American multinational pharmaceutical company. Its products are marketed in approximately 90 countries.",
         "ABBV": "AbbVie is a diversified research-based biopharmaceutical company.", "AMGN": "Amgen Inc. is an American multinational biopharmaceutical company.",
         "ALKS": "Alkermes plc is a fully-integrated biopharmaceutical company that focuses on developing medicines for psychiatric disorders.",
         "TMO": "Thermo Fisher Scientific is a global supplier of analytical instruments and specialty diagnostics to pharmaceutical companies.",
         "ILMN": "Illumina develops, manufactures and markets integrated systems for genomic sequencing."}


def fig(s):
    r = FIG.get(s)
    return {"revenue": r[0], "ebitda": r[1]} if r else {}


def layer(name, *syms):
    return {"layer": name, "description": "", "companies": [{"ticker": s, "name": s, "industry": "Pharmaceutical Preparations", "cap": 1.0} for s in syms]}


def at(vc):
    return {c["ticker"]: v["layer"] for v in vc for c in v["companies"]}


STAGE, MIXED, BIG, MANY = "Clinical-stage platform developers", "Specialty and clinical-stage biotechs", "Established pharmaceutical companies", "Branded and generic drug portfolio makers"


def biotech():
    return [layer(STAGE, "LLY", "ABBV", "JAZZ", "SUPN", "TINY", "LOSS", "A", "B"), layer(MIXED, "BIIB", "ALNY", "C", "D"), layer(BIG, "PFE", "JNJ", "GSK"), layer(MANY, "TEVA", "VTRS")]


def test_a_business_with_large_sales_is_in_no_early_stage_layer():
    vc, rows = B.grown_moves(biotech(), WORDS.get, "Biotech", fig)
    got = at(vc)
    assert got["LLY"] == got["ABBV"] == BIG and got["JAZZ"] in (BIG, MANY) and got["SUPN"] in (BIG, MANY)
    assert got["TINY"] == got["LOSS"] == got["A"] == STAGE                       # little revenue, or a loss on less than a billion: it stays
    assert got["ALNY"] == got["BIIB"] == MIXED                                    # a layer that sells too: only at the big companies' size
    assert {r["ticker"] for r in rows} == {"LLY", "ABBV", "JAZZ", "SUPN"} and all("commercial business" in r["why"] for r in rows)
    assert B.grown_moves(copy.deepcopy(vc), WORDS.get, "Biotech", fig)[1] == []     # done once


def test_nothing_moves_without_figures_or_a_commercial_layer():
    assert B.grown_moves(biotech(), WORDS.get, "Biotech", None)[1] == []
    assert B.grown_moves([layer(STAGE, "LLY", "A", "B"), layer("Research tools", "TMO", "ILMN")], WORDS.get, "Biotech", fig)[1] == []


def test_a_drug_maker_is_no_supplier_of_laboratory_tools():
    tools = "Research tools and diagnostics suppliers"
    vc = [layer(tools, "TMO", "ILMN", "AMGN", "ALKS"), layer(STAGE, "A", "B", "C"), layer(BIG, "PFE", "JNJ", "GSK")]
    vc, rows = B.kind_bars(vc, WORDS.get, "Biotech")
    got = at(vc)
    assert got["TMO"] == got["ILMN"] == tools and got["AMGN"] != tools and got["ALKS"] != tools
    assert {r["ticker"] for r in rows} == {"AMGN", "ALKS"} and all("drug maker" in r["why"] for r in rows)
    assert at(B.grown_moves(vc, WORDS.get, "Biotech", fig)[0])["ALKS"] == BIG


def test_a_theme_made_again_is_looked_at_on_its_next_view(monkeypatch):
    from app.intel import theme_routes as TR
    from app.theme_engine import serve
    monkeypatch.setattr(TR, "_looked", {("US", "medical-device"): 5.0, ("US", "software"): 6.0})
    TR.look_again("US", "medical device")
    assert TR._looked == {("US", "software"): 6.0}
    assert serve.theme_id("Medical devices", {"_library": "medical device"}) == "medical-device"      # the page's own key


def test_a_company_with_its_own_plants_is_not_fabless():
    words = {"INTC": "We are a global designer and manufacturer of semiconductor products.", "NVDA": "NVIDIA designs GPUs and has foundries make them.",
             "MRVL": "Marvell is a fabless supplier; we design, develop and sell integrated circuits."}
    vc, rows = B.kind_bars([layer("Fabless chip design", "INTC", "NVDA", "MRVL"), layer("Makers of their own products", "X", "Y")], words.get, "Semiconductors")
    got = at(vc)
    assert got["INTC"] == "Makers of their own products" and got["NVDA"] == got["MRVL"] == "Fabless chip design" and len(rows) == 1


def test_a_company_in_the_wrong_part_is_never_left_out_of_the_theme(monkeypatch):
    """The deck engine reads kind_bar as a veto: Intel was excluded from Semiconductors, not moved."""
    from types import SimpleNamespace as NS
    from app.theme_engine.universe import verify
    cand = lambda sym, about: NS(symbol=sym, name=sym, about=about, map_what="", industry=[])      # noqa: E731
    ctx = lambda theme, name: NS(theme=theme, layer=lambda _i: NS(name=name))      # noqa: E731
    intel = cand("INTC", "We are a global designer and manufacturer of semiconductor products.")
    assert B.kind_bar("Fabless chip design", {"name": "INTC"}, intel.about, "Semiconductors")[1] == "maker"
    assert verify.vetoes_of(intel, ctx("Semiconductors", "Fabless chip design"), "x") == []
    assert verify.vetoes_of(cand("AMGN", WORDS["AMGN"]), ctx("Biotech", "Research tools and diagnostics suppliers"), "x") == []
    lender = cand("LEND", "The company is a real estate finance company that originates senior mortgage loans.")
    assert B.kind_bar("Office property owners", {"name": "LEND"}, lender.about, "REITs")[1] == "lending"
    assert verify.vetoes_of(lender, ctx("REITs", "Office property owners"), "x")                      # the vetoes that were there still hold
