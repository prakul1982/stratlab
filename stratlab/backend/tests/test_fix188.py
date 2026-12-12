"""fix188 (company membership in the live v1 decks, found by the six new golden themes, 12 Dec): the description pass recalled banks, a city
gas distributor and a property developer into Capital goods on "Capital"; a company only that pass recalled was counted on a word its
description says anywhere; map layers of lenders and asset managers (Capital goods) and of the theme's suppliers (Cement's "Steel, coal and
chemicals suppliers") were core layers; official-industry members whose own words state another business (fibre-cement sheets in Cement,
petroleum coke in Metals, a tobacco maker among Real estate's mall owners) were counted on their official industry alone. Synthetic data only."""
from app.intel import must_consider as M
from app.intel import theme_base as B
from app.intel import theme_data as D
from tests.test_theme1 import TODAY, facts

RECALLED = "its own stored description names “Capital”"


# ---------- the description pass ----------
def test_a_word_that_qualifies_a_generic_head_names_no_product_alone():
    """Fails before: "Capital goods (India)" was recalled on "Capital" alone (ICICI Bank, Signature Global's "National Capital Region")."""
    ph = M.product_phrases("Capital goods (India)")
    assert [p["said"] for p in ph] == ["Capital goods"]
    assert M.names_product("ICICI Bank is a bank with a capital markets arm in the National Capital Region", ph) == ""
    assert M.names_product("Thermax makes capital goods such as boilers and chillers", ph) == "Capital goods"
    assert M.qualifier_stems("Capital goods (India)") == {"capital"} and M.qualifier_stems("Financial services") == {"financial"}
    # (guard) a name whose head names the product is read as before; an entity head ("companies") is no product head
    assert [p["said"] for p in M.product_phrases("Cement")] == ["Cement"] and M.qualifier_stems("Cement") == set()
    assert [p["words"] for p in M.product_phrases("Non-bank lenders (NBFCs and housing finance companies)")][-1] == ["hous", "financ"]
    assert [p["said"] for p in M.product_phrases("Consumer durables")] == ["durables"]


def test_each_candidate_says_which_pass_added_it(monkeypatch):
    monkeypatch.setattr(M, "wanted", lambda *a, **k: [{"symbol": "AAA", "name": "A", "source": "own description", "why": "x"},
                                                      {"symbol": "BBB", "name": "B", "source": "segment disclosure", "why": "y"},
                                                      {"symbol": "CCC", "name": "C", "source": "nifty", "why": "z"}])
    out = M.with_must("IN", "Capital goods", {"value_chain": [{"layer": "L", "companies": []}]})
    assert {c["ticker"]: c["must_by"] for c in out["value_chain"][0]["companies"]} == {"AAA": "description", "BBB": "segment", "CCC": "list"}
    assert D.recalled_by_words({"must_by": "description"}) and not D.recalled_by_words({"must_by": "list", "must": RECALLED})
    assert D.recalled_by_words({"must": RECALLED}) and not D.recalled_by_words({"must": "on a stored index/ETF must-consider list"})


# ---------- a company only the description pass recalled ----------
def test_states_product_first_reads_the_first_thing_a_sentence_names():
    ph = M.product_phrases("Real estate")
    assert D.states_product_first("Signature Global is a real estate development company", ph) is True
    assert D.states_product_first("It is in the business of fertilisers, agri services, bulk chemicals and real estate", ph) is False
    assert D.states_product_first("Tech Mahindra provides IT services and consulting", ph) is None
    assert D.states_product_first("It develops and sells real estate in Pune", ph) is True        # a run of verbs is no list


def _machinery_rows():
    return [{"symbol": f"MAC{i}", "name": f"Machine {i} Ltd", "industry": "Industrial Machinery", "market_cap": 9000 - 1000 * i} for i in range(3)]


def _capital_goods(extra_layers=(), rest=(), more_facts=(), about=None):
    rows = _machinery_rows()
    ai = {"sector": "Capital goods (India)", "summary": "", "core": "", "sub_themes": [], "tailwinds": [], "risks": [], "generated_at": 0,
          "value_chain": [{"layer": "Industrial machinery makers", "description": "They make machines and pumps for factories.",
                           "companies": [{"ticker": r["symbol"], "name": r["name"], "what": "makes industrial machinery and pumps",
                                          "verified": True} for r in rows]}]}
    m = B.with_base(ai, {**ai, "placements": {"checked": True, "pending": 0}}, rows, [])
    m["value_chain"] += list(extra_layers)
    if rest:
        m["value_chain"].append({"layer": "Other capital good companies", "description": "", "official": True, "basis": "rest",
                                 "companies": list(rest)})
    f = {r["symbol"]: facts(r["symbol"], r["name"], [500, 600, 700, 800], [20.0, 21.0, 22.0, 18.0], [50, 60, 70, 80], cap=r["market_cap"],
                            pe=12.0, industry=(r["industry"],)) for r in rows}
    for s, n, ind in more_facts:
        f[s] = facts(s, n, [400, 450, 500, 550], [15.0, 16.0, 17.0, 18.0], [30, 35, 40, 45], cap=5000, pe=14.0, industry=ind)
    about = about or {}
    return D.build("IN", "Capital goods (India)", m, D.Sources(TODAY, facts=f.get, about=lambda s: about.get(s)))


def _row(dive, sym):
    return next(c for v in dive["layers"] for c in v["companies"] if c["symbol"] == sym)


def test_a_recalled_company_whose_business_is_another_and_far_is_in_no_figure():
    """Fails before: Indraprastha Gas, recalled on the "Capital" of Delhi's "National Capital Territory", counted as a member."""
    rest = [{"ticker": "GASCO", "name": "Gasco Ltd", "base": True, "must": RECALLED, "what": "Gasco distributes city gas in Delhi"},
            {"ticker": "CGMAKE", "name": "Cgmake Ltd", "base": True, "must": "its own stored description names “Capital goods”",
             "what": "Cgmake makes capital goods"},
            {"ticker": "NEARCO", "name": "Nearco Ltd", "base": True, "must": RECALLED, "what": "Nearco makes compressors"}]
    about = {"GASCO": "Gasco Ltd is in the business of city gas distribution in the National Capital Territory of Delhi.",
             "CGMAKE": "Cgmake Ltd is a maker of capital goods such as boilers and turbines.",
             "NEARCO": "Nearco Ltd manufactures air compressors, with offices in the National Capital Region."}
    dive = _capital_goods(rest=rest, about=about, more_facts=(("GASCO", "Gasco Ltd", ("Gas", "LPG/CNG/PNG/LNG Supplier")),
                                                              ("CGMAKE", "Cgmake Ltd", ("Electrical Equipment", "Heavy Electrical Equipment")),
                                                              ("NEARCO", "Nearco Ltd", ("Industrial Products", "Industrial Machinery"))))
    r = _row(dive, "GASCO")
    assert r["status"] == "unverified" and r["evidence"] == "not_confirmed" and r["calc"]["in"] is False, (r["status"], r["calc"])
    assert r["recalled_out"]["industry"] == "Gas   LPG/CNG/PNG/LNG Supplier" or "LPG" in r["recalled_out"]["industry"]
    assert "doesn't state it first" in r["theme"]["why"] and "far from the theme's work" in r["theme"]["why"]
    assert D.out_reason(r)["label"].startswith("not confirmed in the theme: its own words state another business first")
    # (guard) one whose sentence states the theme's product first stays; so does one of an official industry the theme's members hold
    for s in ("CGMAKE", "NEARCO"):
        assert _row(dive, s)["status"] != "unverified" and not _row(dive, s).get("recalled_out"), s


# ---------- layers of financiers, of the theme's suppliers, of IT services ----------
def test_a_layer_of_financiers_is_adjacent_in_a_theme_that_names_no_financial_business():
    for lay in ("Banks and lending finance companies", "Capital markets and asset management", "Vehicle financiers", "Home loan lenders (larger)"):
        a = D.finance_layer("Capital goods (India)", lay)
        assert a and a["kind"] == D.SCOPE_KINDS[0][0] and a["where"] == "layer", lay
        assert D.model_layer("Capital goods (India)", lay) == a
    # (guard) a financial theme's own layers, and layers named for something else
    assert D.finance_layer("Private banks", "Small finance banks") is None
    assert D.finance_layer("Non-bank lenders (NBFCs and housing finance companies)", "Housing finance") is None
    assert D.finance_layer("Insurance", "Health insurance underwriting") is None
    assert D.finance_layer("Real estate", "Residential developers") is None
    assert D.finance_layer("Capital goods (India)", "Other capital good companies") is None


def test_a_layer_that_sells_to_the_theme_is_adjacent():
    steel = "Producers and traders of steel, coal, chemicals and other inputs sold to cement and other heavy industries."
    equip = "Companies that make machinery, grinding media, bearings and turbines sold to industrial customers such as cement, mining and power."
    for lay, desc in (("Steel, coal and chemicals suppliers", steel), ("Industrial equipment and components makers", equip)):
        a = D.supplied_layer("Cement", lay, desc)
        assert a and a["where"] == "layer" and "sells to the theme's makers" in a["text"], lay
    # (guard) a layer of the theme's own product; a layer whose name shares the theme's word; a description that names no theme word
    assert D.supplied_layer("Cement", "Cement and ready-mix concrete", "makes cement and supplies ready-mix concrete to builders") is None
    assert D.supplied_layer("Utilities (Indian power, gas and water-linked infrastructure)", "Power equipment and transformer makers",
                            "transformers and switchgear sold to utilities and industry") is None
    assert D.supplied_layer("Automotive", "Component and systems suppliers",
                            "engineered parts for vehicle makers, sold in bulk to a few large buyers") is None
    assert D.supplied_layer("Cement", "Steel, coal and chemicals suppliers", "") is None


def test_a_layer_of_it_services_is_adjacent_where_the_theme_names_none():
    a = D.services_layer("Software", "IT services and government contractors")
    assert a and a["kind"] == "IT services businesses"
    assert D.services_layer("Software", "Business process outsourcing")
    assert D.services_layer("IT services", "IT infrastructure, cloud and systems integration") is None
    assert D.services_layer("Semiconductors", "Outsourced packaging and test") is None


def test_the_dive_lists_lenders_and_suppliers_layers_apart_from_the_core():
    """Fails before: Capital goods' banks and Cement's input suppliers counted in the core figures. A bank the map placed with no official
    industry is read by its stored page's; a contractor is not made adjacent on that alone."""
    bank_l = {"layer": "Banks and lending finance companies", "description": "Lenders.", "by_place": True,
              "companies": [{"ticker": "BANKX", "name": "Bankx Ltd", "what": "Bankx is a private sector bank", "base": True, "placed": "ai"}]}
    supp_l = {"layer": "Steel and chemicals suppliers", "description": "Producers of steel and chemicals sold to capital goods makers.",
              "by_place": True, "companies": [{"ticker": "STEELX", "name": "Steelx Ltd", "what": "Steelx makes steel", "base": True}]}
    in_own = {"ticker": "BANKY", "name": "Banky Ltd", "what": "Banky offers loans", "base": True, "placed": "ai"}
    dive = _capital_goods(extra_layers=[bank_l, supp_l],
                          more_facts=(("BANKX", "Bankx Ltd", ("Banks", "Private Sector Bank")), ("STEELX", "Steelx Ltd", ("Ferrous Metals", "Iron & Steel")),
                                      ("BANKY", "Banky Ltd", ("Banks", "Private Sector Bank"))))
    assert _row(dive, "BANKX")["adjacent"]["kind"] == D.SCOPE_KINDS[0][0]
    assert _row(dive, "STEELX")["adjacent"]["kind"] == "suppliers of the theme's makers"
    for s in ("MAC0", "MAC1", "MAC2"):
        assert not _row(dive, s).get("adjacent"), s
    # a lender placed in one of the map's own layers, its map entry with no industry: read by its page's
    m_layer = {"layer": "Industrial machinery makers (lenders aside)", "description": "", "companies": [in_own]}
    dive2 = _capital_goods(extra_layers=[m_layer], more_facts=(("BANKY", "Banky Ltd", ("Banks", "Private Sector Bank")),))
    a = _row(dive2, "BANKY").get("adjacent") or {}
    assert a.get("kind") == D.SCOPE_KINDS[0][0] and a.get("where") == "industry", a


# ---------- principal kinds ----------
def test_official_industry_members_whose_words_state_another_business():
    """Fails before: none of these sentences was read as another principal business."""
    cases = (("Capital goods (India)", "", "Signatureglobal (India) Limited is a real estate development company operating in the National "
              "Capital Region of Delhi", "property development"),
             ("Real estate", "Mall owners and operators", "Incorporated in 1930, Golden Tobacco Ltd deals in tobacco and tobacco related products",
              "tobacco"),
             ("Cement", "", "Visaka Industries Ltd manufactures cement fibre sheets, fibre cement boards & panels, solarpanels and synthetic yarn",
              "building products"),
             ("Cement", "", "BigBloc Construction Ltd manufactures, sells and marketing of AAC Blocks", "building products"),
             ("Metals and mining", "", "Goa Carbon Ltd manufactures and sells Calcined Petroleum Coke", "petroleum and metallurgical coke"),
             ("Metals and mining", "Ferro alloy producers", "Nilachal Carbo Metalicks Limited is engaged in the production of low-sulfur "
              "metallurgical coke", "petroleum and metallurgical coke"),
             ("Metals and mining", "Coal", "Sindhu Trade Links Ltd is primarily engaged in transportation logistics and support services", "logistics"),
             ("Metals and mining", "Zinc", "Sizemasters Technology Ltd manufactures and trades various types of gauges and tools",
              "measuring instruments and tools"),
             ("Capital goods (India)", "", "Aditya Infotech Limited (AIL) manufactures and provides video security and surveillance products, "
              "solutions, and services", "video security and surveillance"),
             ("Software", "", "Flutter is the world's leading online sports betting and iGaming operator based on revenue", "betting and gambling"))
    for theme, lay, line, kind in cases:
        o = D.other_principal(theme, lay, line)
        assert o and o["of"] == "theme" and o["kind"] == kind, (theme, line, o)
    # (guard) of the theme's own kind; a later item of a list; a kind said only in the company's own name; a lender's paper
    assert D.other_principal("Real estate", "Residential developers", "DLF is a real estate development company") is None
    assert D.other_principal("Building materials", "", "BigBloc Construction Ltd manufactures, sells and marketing of AAC Blocks") is None
    assert D.other_principal("Coal and coke", "", "Goa Carbon Ltd manufactures and sells Calcined Petroleum Coke") is None
    assert D.other_principal("Metals and mining", "Mining of coal and iron ore", "NMDC is engaged in exploration and production of Iron Ore "
                             "along with Diamond, production and sale of Sponge Iron and generation and sale of Wind Power") is None
    assert D.principal_kind("Indian Renewable Energy Development Agency Ltd was incorporated as a fully owned Govt company") is None
    assert D.other_principal("Hospitals", "Distribution and trading", "Bandaram Pharma Packtech Ltd deals in procurement and supply of "
                             "recycled paper")["kind"] == "paper and paperboard"
