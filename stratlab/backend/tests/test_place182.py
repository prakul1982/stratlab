"""place182: the review of 22 live theme decks (11 Dec): layers checked against what each company does (RC1), whole-company and holding-company
revenue out of layer totals (RC2), market values borne out by the company's own accounts and shares that say what they leave out (RC3), a
company's shown line its own words about its work under its own name (RC6), and one-off years and gains marked (RC12). Fixtures are shaped
like the review's cases, from the live dives' own rows."""
import inspect

from app import deck, stock_pages
from app.intel import theme_base as B
from app.intel import theme_data as T


# ---------- RC1: a company whose own words name another layer's kind better than its own layer's moves there ----------
def _co(t, name, what, industry="", cap=100.0, **kw):
    return {"ticker": t, "name": name, "what": what, "industry": industry, "cap": cap, "base": True, **kw}


def _rest(theme, cos):
    return {"layer": f"Other {theme} companies", "official": True, "basis": "rest", "companies": cos}


def _moved(rows):
    return {r["ticker"]: r["to"] for r in rows}


def test_an_api_maker_in_a_biosimilar_layer_moves_to_the_api_makers():
    vc = [{"layer": "Active ingredient and intermediate makers", "companies": [_co("DIVI", "Divi's Laboratories", "Divi's makes APIs and intermediates")]},
          {"layer": "Biosimilar developers", "companies": [
              _co("BIOCON", "Biocon Ltd", "Biocon develops and sells biosimilars and insulins", "Pharmaceuticals"),
              _co("NATCAPS", "Natural Capsules Ltd", "Natural Capsules manufactures Capsules and Steroidal APIs and their Intermediates and Derivatives",
                  "Pharmaceuticals")]},
          _rest("pharma", [])]
    out, rows = B.kind_word_moves(vc, None, "Indian Pharma")
    assert _moved(rows) == {"NATCAPS": "Active ingredient and intermediate makers"}
    assert "APIs" in rows[0]["why"] and "Biosimilar developers" in rows[0]["why"]
    api = next(v for v in out if v["layer"].startswith("Active"))
    moved = next(c for c in api["companies"] if c["ticker"] == "NATCAPS")
    assert moved["refit"]["from"] == "Biosimilar developers" and moved["placed_by"] == "by_words"


def test_agrochemical_makers_in_specialty_move_to_the_agrochemicals_layer_and_specialty_makers_stay():
    spec = "Specialty and performance chemicals (larger)"
    vc = [{"layer": "Custom synthesis and agrochemicals", "companies": [_co("PI", "PI Industries", "PI Industries makes agrochemicals")]},
          {"layer": "Organic intermediates and petrochemical derivatives", "companies": [_co("TNPP", "Tamilnadu Petroproducts", "makes petrochemical products")]},
          {"layer": spec, "scale": "larger", "companies": [
              _co("UPL", "UPL Ltd", "UPL is principally engaged in the business of agrochemicals, industrial chemicals, chemical intermediates, "
                  "speciality chemicals and production and sale of field crops", "Fertilizers & Agrochemicals > Pesticides & Agrochemicals"),
              _co("BAYERCROP", "Bayer CropScience Ltd", "Bayer CropScience is engaged in Agri Care business which primarily includes manufacture, "
                  "sale and distribution of insecticides, fungicides, herbicide and various other agrochemical products and corn seeds",
                  "Pesticides & Agrochemicals"),
              _co("DHANUKA", "Dhanuka Agritech Ltd", "Dhanuka Agritech manufactures a wide range of agro-chemicals like herbicides, insecticides",
                  "Pesticides & Agrochemicals"),
              _co("SPLPETRO", "Supreme Petrochem Ltd", "Supreme Petrochem Ltd is a petrochemical company engaged in the business of manufacturing "
                  "Polystyrene", "Chemicals & Petrochemicals > Petrochemicals"),
              _co("CHEMPLAST", "Chemplast Sanmar Ltd", "It is a major manufacturer of Speciality Chemicals such as Specialty Paste PVC resin and "
                  "Custom Manufactured Chemicals for agro-chemical, pharmaceutical and fine chemicals sector", "Specialty Chemicals"),
              _co("AARTI", "Aarti Industries", "Aarti Industries makes speciality chemicals and performance chemicals", "Specialty Chemicals")]},
          _rest("chemical", [_co("CRYSTAL", "Crystal Crop Protection Ltd", "Crystal Crop Protection is a crop solutions company with agrochemicals "
                                 "and seeds as its core offerings", "Pesticides & Agrochemicals")])]
    _, rows = B.kind_word_moves(vc, None, "Chemicals (India)")
    got = _moved(rows)
    for t in ("UPL", "BAYERCROP", "DHANUKA", "CRYSTAL"):
        assert got[t] == "Custom synthesis and agrochemicals", t
    assert got["SPLPETRO"] == "Organic intermediates and petrochemical derivatives"
    assert "CHEMPLAST" not in got and "AARTI" not in got          # its words say speciality chemicals, its own layer's: it stays


def test_a_gas_company_in_a_power_distribution_layer_moves_to_city_gas_and_a_power_distributor_stays():
    theme = "Utilities (Indian power, gas and water-linked infrastructure)"
    vc = [{"layer": "Integrated power distribution", "companies": [
              _co("GAIL", "GAIL (India) Limited", "GAIL is the largest state-owned natural gas processing and distribution company in India",
                  "Gas > Gas Transmission/Marketing", cap=132968.0),
              _co("INDIAPOWER", "India Power Corporation Ltd", "India Power Corporation Ltd is engaged in business of Power Distribution, Renewable "
                  "Power Generation and Smart Grid", "Power > Integrated Power Utilities"),
              _co("CESC", "CESC Limited", "CESC is an integrated power utility distributing electricity in Kolkata", "Power > Integrated Power Utilities")]},
          {"layer": "City gas distribution", "companies": [_co("IGL", "Indraprastha Gas Limited", "is in the business of city gas distribution")]},
          {"layer": "Renewable power producers", "companies": [_co("ADANIGREEN", "Adani Green Energy", "renewable power generation")]},
          _rest("utility", [])]
    _, rows = B.kind_word_moves(vc, None, theme)
    assert _moved(rows) == {"GAIL": "City gas distribution"}


def test_other_and_misplaced_fmcg_companies_go_where_their_words_say():
    vc = [{"layer": "Oilseed crushing, edible oil and staples", "companies": [_co("PATANJALI", "Patanjali Foods", "makes edible oil")]},
          {"layer": "Branded packaged foods manufacturing", "companies": [
              _co("AWL", "AWL Agri Business Limited", "Incorporated in 1999, Adani Wilmar Ltd deals in edible oil and food and other FMCG products",
                  "Agricultural Food & other Products > Edible Oil", cap=21129.0),
              _co("BRITANNIA", "Britannia Industries Limited", "Britannia manufactures biscuits and packaged foods", "Food Products > Packaged Foods")]},
          {"layer": "Branded home, personal care and FMCG", "companies": [_co("HUL", "Hindustan Unilever", "home and personal care products")]},
          {"layer": "Farming and plantations", "companies": [_co("MCLEODRUSS", "McLeod Russel India Ltd", "is in the business of cultivation of tea")]},
          _rest("FMCG", [
              _co("JYOTHYLAB", "Jyothy Labs Ltd", "JLL is renowned brand in the domestic FMCG industry.It has a diversified product portfolio spanning "
                  "four major categories of fabric care, dishwashing, household insecticides (HI) and personal care", "Household Products"),
              _co("GOODRICKE", "Goodricke Group Ltd", "Goodricke Group Ltd is in the business of cultivation, manufacture and sale of tea",
                  "Agricultural Food & other Products > Tea & Coffee"),
              _co("NOWORDS", "Silent Foods Ltd", "", "Packaged Foods")])]
    _, rows = B.kind_word_moves(vc, None, "FMCG (Fast Moving Consumer Goods)")
    assert _moved(rows) == {"AWL": "Oilseed crushing, edible oil and staples", "JYOTHYLAB": "Branded home, personal care and FMCG",
                            "GOODRICKE": "Farming and plantations"}          # a company with no words of its own stays where it is


def test_a_celebration_wear_brand_leaves_resale_and_a_telecom_epc_contractor_leaves_other():
    vc = [{"layer": "Branded apparel companies", "companies": [_co("PAGEIND", "Page Industries", "makes innerwear")]},
          {"layer": "Garment contract manufacturers", "description": "Contract makers of apparel for global brands",
           "companies": [_co("GOKEX", "Gokaldas Exports", "designs and manufactures garments")]},
          {"layer": "Resale and distribution", "companies": [
              _co("MANYAVAR", "Vedant Fashions Limited", "Vedant Fashions Limited caters to the Indian celebration wear market with a diverse portfolio "
                  "of brands", "Retailing > Speciality Retail"),
              _co("GCTL", "Game Changers Texfab Ltd", "Game Changers Texfab Ltd runs a fabric sourcing, distribution and retail platform, apparel "
                  "under Fall in Love", "Other Textile Products")]},
          _rest("textile", [])]
    _, rows = B.kind_word_moves(vc, None, "Textiles")
    assert _moved(rows) == {"MANYAVAR": "Branded apparel companies"}         # (its words say distribution, its own layer's: it stays)
    vc = [{"layer": "Telecom infrastructure services and EPC", "companies": [_co("HFCL", "HFCL", "telecom infrastructure services")]},
          {"layer": "Tower infrastructure", "companies": [_co("INDUSTOWER", "Indus Towers", "owns telecom towers")]},
          _rest("telecom", [_co("BONDADA", "Bondada Engineering Ltd", "Bondada Engineering Limited provides engineering, procurement, and "
                                "construction (EPC) services and operations and maintenance (O&M) services to companies operating in the telecom "
                                "and solar energy industry", "Telecom - Services > Telecom - Infrastructure")])]
    _, rows = B.kind_word_moves(vc, None, "Telecom")
    assert _moved(rows) == {"BONDADA": "Telecom infrastructure services and EPC"}


def test_common_words_and_customers_never_move_a_company():
    vc = [{"layer": "Component and systems suppliers", "companies": [
              _co("ASKAUTO", "ASK Automotive Ltd", "ASK Automotive Limited is a manufacturer of Advance Braking Systems for two-wheelers in India",
                  "Auto Components & Equipments"),
              _co("IGARASHI", "Igarashi Motors India Ltd", "Igarashi Motors India Ltd is engaged in the production of DC Motors for passenger "
                  "cars and utility vehicles", "Auto Components & Equipments")]},
          {"layer": "Two-wheeler makers", "companies": [_co("HEROMOTOCO", "Hero MotoCorp", "makes motorcycles and scooters")]},
          {"layer": "Passenger and utility vehicle makers", "companies": [_co("MARUTI", "Maruti Suzuki", "makes passenger cars")]},
          _rest("auto", [])]
    _, rows = B.kind_word_moves(vc, None, "Automotive")
    assert rows == []                     # whom its work is for is no kind of its own, and its official industry says its layer
    vc = [{"layer": "Mid-tier digital engineering and cloud services", "companies": [
              _co("PERSISTENT", "Persistent Systems Limited", "Persistent Systems provides software engineering and strategy services",
                  "Computers - Software & Consulting")]},
          {"layer": "Software product licences and platforms", "companies": [_co("TALLY", "Tally", "licenses accounting software")]},
          _rest("IT", [])]
    assert B.kind_word_moves(vc, None, "IT services")[1] == []


def test_the_rule_is_the_placement_s_last_step_after_the_lenders_one():
    src = inspect.getsource(B.place_rest)
    assert "kind_word_moves(out_vc, words_of, theme)" in src
    assert src.index("lend_kind_moves(out_vc, words_of)") < src.index("kind_word_moves(out_vc, words_of, theme)")


def test_a_company_whose_words_describe_work_outside_the_theme_is_listed_as_other_work():
    cases = {"BPPL is engaged in the business of trading of paper board and recycled wastepaper": "paper and paperboard",
             "Business Profile Fabtech provides end-to-end turnkey pharma plant solutions covering design, engineering, procurement":
                 "process plant engineering",
             "Bilcare Ltd. is engaged in the business of Pharmaceutical Packaging, Global Clinical Services, R&D services": "packaging",
             "Deccan Healthcare Ltd is a manufacturer of Fast moving consumer health products": "fast-moving consumer products"}
    for line, kind in cases.items():
        o = T.other_principal("Hospitals", "", line)
        assert o and o["of"] == "theme" and o["kind"] == kind, line
    assert T.other_principal("Hospitals", "", "Apollo Hospitals is Asia's foremost integrated healthcare services provider") is None
    # a theme of that work keeps them: paperboard is a packaging theme's own
    assert T.other_principal("Paper and packaging", "", "BPPL is engaged in the business of trading of paper board and recycled wastepaper") is None
    src = inspect.getsource(T)
    assert "first.get(s) in rest_layer" in src          # the theme's "Other" group is judged too


# ---------- RC2: whole-company and holding-company revenue ----------
def _row(sym, rev, **kw):
    return {"symbol": sym, "name": sym.title(), "revenue": rev, "ebitda": 10.0, "net": 5.0, "status": "core", "year": "Mar 2026", **kw}


def test_a_whole_company_figure_counts_at_its_segment_or_not_at_all_in_its_layer_s_revenue():
    rows = [_row("GRASIM", 175431.0), _row("ADITYA", 8000.0), _row("INDORAMA", 4000.0)]
    b = T.layer_block("Man-made fibre and yarn producers", rows, {"GRASIM"})
    assert b["revenue"] == 12000.0
    assert [x["symbol"] for x in b["whole_out"]] == ["GRASIM"] and b["segment_counted"] == []
    line = T.margin_line(b, None)
    assert "Grasim is left out of the layer's revenue total" in line
    rows = [_row("ITC", 78868.0, theme_seg={"name": "FMCG - Cigarettes", "pct": 40.0}), _row("GODFRYPHLP", 6000.0), _row("VSTIND", 1500.0)]
    b = T.layer_block("Cigarette and tobacco manufacturers", rows, {"ITC"})
    assert round(b["revenue"], 1) == round(78868.0 * 0.4 + 7500.0, 1)
    assert b["segment_counted"][0]["segment"] == "FMCG - Cigarettes" and b["whole_out"] == []
    assert "counted in the revenue total at its “FMCG - Cigarettes” segment, 40% of its revenue" in T.margin_line(b, None)


def test_a_layer_s_segment_is_the_one_its_own_name_says():
    segs = [{"name": "FMCG - Cigarettes", "share_pct": 40.0}, {"name": "FMCG - Others", "share_pct": 28.0}, {"name": "Hotels", "share_pct": 4.0},
            {"name": "Agri Business", "share_pct": 15.0}, {"name": "Paperboards, Paper & Packaging", "share_pct": 10.0}]
    assert T.layer_segment(segs, "FMCG (Fast Moving Consumer Goods)", "Cigarette and tobacco manufacturers") == {"name": "FMCG - Cigarettes", "pct": 40.0}
    assert T.layer_segment(segs, "FMCG (Fast Moving Consumer Goods)", "Branded packaged foods manufacturing") is None


def test_the_deck_never_takes_a_whole_company_figure_out_twice():
    assert deck._wide_revenue({"companies": [{"symbol": "GRASIM", "revenue": 175431.0, "company_wide": True}], "company_wide": ["GRASIM"],
                               "whole_out": [{"symbol": "GRASIM"}]}) == (0.0, 0)
    assert deck._wide_revenue({"companies": [{"symbol": "GRASIM", "revenue": 100.0, "company_wide": True}], "company_wide": ["GRASIM"]}) == (100.0, 1)


class _Holders:
    def __init__(self, rows):
        self.rows = rows

    def shareholding(self, sym):
        r = self.rows.get(sym)
        return {"q": {"Sep 2026": {"rows": r}}} if r else None


def test_a_holding_company_consolidating_a_member_through_its_promoter_group_is_counted_once():
    names = {"BRITANNIA": "Britannia Industries Limited", "BBTC": "The Bombay Burmah Trading Corporation Limited", "NESTLEIND": "Nestle India"}
    src = _Holders({"BRITANNIA": [["Associated Biscuits International Ltd", "", "promoter", "", 44.0],
                                  ["The Bombay Burmah Trading Corporation Limited", "", "promoter", "", 3.4],
                                  ["Britannia Brands Ltd", "", "promoter", "", 3.15],
                                  ["Life Insurance Corporation of India", "", "dii", "", 6.0]]})
    got = T.parents_of(sorted(names), names, src)
    assert got["BRITANNIA"]["parent"] == "BBTC" and got["BRITANNIA"]["by"] == "group" and got["BRITANNIA"]["pct"] > T.CONTROL_PCT
    rows = {"BRITANNIA": _row("BRITANNIA", 19152.0), "BBTC": _row("BBTC", 19539.0)}
    assert T.group_parent(rows["BBTC"], rows["BRITANNIA"])
    assert not T.group_parent(_row("TATASTEEL", 220000.0), rows["BRITANNIA"])          # a far larger group company is no parent by this alone
    parents = {"BRITANNIA": got["BRITANNIA"]}
    T.holding_across(rows, parents, {"BRITANNIA": "Branded packaged foods manufacturing", "BBTC": "Farming and plantations"}, set(), "FMCG")
    assert rows["BBTC"]["holds_elsewhere"][0]["symbol"] == "BRITANNIA"
    assert rows["BBTC"]["adjacent"]["where"] == "holding" and "promoter group" in rows["BBTC"]["adjacent"]["text"]
    b = T.layer_block("Farming and plantations", [rows["BBTC"], _row("MCLEODRUSS", 1154.0)], set())
    assert b["revenue"] == 19539.0 - 19152.0 + 1154.0


# ---------- RC3: a market value the company's own accounts bear out ----------
def _page(**kw):
    f = {"region": "IN", "symbol": "NESTLEIND", "price": 1282.8, "market_cap": 247337.0, "market_cap_unit": "₹ crore", "unit": "₹ crore",
         "pb": 43.2, "roe": 74.2, "bank": False, "years": [{"year": "Mar 2026", "sales": 23155.0, "profit": 3499.0}]}
    return {**f, **kw}


def test_a_high_price_to_book_borne_out_by_profit_and_return_on_equity_keeps_its_market_value():
    assert stock_pages.cap_problem(_page()) is None                                         # Nestle India: P/E 71, ROE 74%
    sbi = _page(symbol="SBILIFE", market_cap=179300.0, pb=8.9, roe=13.7, bank=True, years=[{"year": "Mar 2026", "sales": 112315.0, "profit": 2470.0}])
    assert stock_pages.cap_problem(sbi) is None
    # never borne out: no return on equity stored, a P/E far past any company's, or a return the P/B and P/E don't give
    assert stock_pages.cap_problem(_page(roe=None)) == "price to book out of range"
    assert stock_pages.cap_problem(_page(years=[{"year": "Mar 2026", "sales": 23155.0, "profit": 100.0}])) == "price to book out of range"
    assert stock_pages.cap_problem(_page(roe=10.0)) == "price to book out of range"
    maxf = _page(symbol="MFSL", market_cap=47700.0, pb=8.4, roe=1.5, bank=True, years=[{"year": "Mar 2026", "sales": 47674.0, "profit": 106.0}])
    assert stock_pages.cap_problem(maxf) == "price to book out of range"


def test_the_deck_s_largest_shares_say_how_many_have_no_market_value():
    size = {"no_value_n": 1, "no_value": [{"symbol": "NESTLEIND", "name": "Nestle India Limited"}]}
    assert deck.no_value_words(size, short=True) == "; 1 more has none"
    src = inspect.getsource(deck._glance) + inspect.getsource(deck._numbers)
    assert src.count("no_value_words(size, short=True)") >= 3


# ---------- RC6: what a company does, under its own name ----------
def test_a_shown_line_says_the_work_under_the_company_s_own_name():
    def shown(name, text):
        return B.shown_line(B.own_words(B.one_line(text), name), name)
    assert shown("Indraprastha Gas Limited", "Incorporated in the year 1998, Indraprastha Gas Limited (IGL) is in the business of city gas "
                 "distribution in Delhi") == "Indraprastha Gas Limited (IGL) is in the business of city gas distribution in Delhi"
    assert shown("Medi Assist Healthcare Services Ltd", "Incorporated in June 2000, Medi Assist is a health benefits administrator primarily "
                 "serving insurance companies") == "Medi Assist is a health benefits administrator primarily serving insurance companies"
    assert shown("Hindustan Foods Ltd", "Hindustan Foods Limited is an India-based company, which is engaged in contract manufacturing of FMCG "
                 "products") == "Hindustan Foods Limited is engaged in contract manufacturing of FMCG products"
    for name, text in (("Avio Smart Market Stack Limited", "Bartronics India Ltd provides Automatic Identification & Data Capture solutions"),
                       ("Health X Platform Ltd", "Sastasundar Ventures Ltd is in the business of providing healthcare services"),
                       ("Shriram Finance Limited", "STFC is engaged in the business of commercial vehicle financing"),
                       ("Sterlite Technologies Limited", "In July 2006, STL acquired the transmission line business of SIL"),
                       ("Tata Motors Ltd", "The commercial-vehicle undertaking was demerged into TML Commercial Vehicles Ltd w.e.f. 01.10.2025")):
        assert shown(name, text) == "", name
    for name, text in (("Bandaram Pharma Packtech Ltd", "BPPL is engaged in the business of trading of paper board"),
                       ("Tata Consultancy Services Limited", "TCS is an IT services, consulting and business solutions organization"),
                       ("Larsen & Toubro Limited", "L&T is a major technology, engineering, construction company")):
        assert shown(name, text) == text, name          # its own initials, or its name, are its own
    assert deck._what("Incorporated in the year 1998, Indraprastha Gas Limited (IGL) is in the business of city gas distribution",
                      "Indraprastha Gas Limited").startswith("Indraprastha Gas Limited (IGL) is")


def test_no_placeholder_and_no_phrase_cut_in_a_what_it_does_cell():
    assert deck.READ_NO_LINE == "–"
    t = ("Bombay Dyeing & Manufacturing Company is currently engaged in the business of Real Estate Development, Polyester Staple Fibre and "
         "Retail (Textiles)")
    cell = deck.layer_cell(deck._what(t, "Bombay Dyeing & Manufacturing Company Ltd"), "Other textile companies", 110)
    assert "business of Real;" not in cell and AMONG_NOT(cell)
    hf = ("HFCL Ltd (Himachal Futuristic Communications Limited) is a diverse telecom infrastructure enabler with active interest spanning telecom "
          "infrastructure development, system integration, and manufacture")
    assert "among its work: manufacture" not in deck.layer_cell(deck._what(hf, "HFCL Limited"), "Fibre and cable manufacturing", 110)


def AMONG_NOT(cell):
    return deck.AMONG not in cell or not cell.split(deck.AMONG)[0].rstrip("; ").endswith(" Real")


# ---------- RC12: one-off years and gains marked ----------
def test_a_net_margin_that_is_all_income_outside_operations_is_a_gain():
    r = {"ebitda": 5.6, "net": 24.6, "filed": {"sales": 335582.0, "profit": 82645.0, "opm": 6.0, "other_income": 86291.0, "op": 18719.0,
                                                "interest": 2827.0, "dep": 19784.0, "pbt": 82399.0, "tax_pct": -0.0, "unit": "₹ crore"},
         "year": "Mar 2026"}
    T.verify_net(r)
    assert r["gain"] is True and r["one_off"] is False and T.in_median(r, "net") is None


def test_a_one_off_year_s_margins_and_returns_are_not_reconciled():
    years = [{"year": "Mar 2023", "sales": 239.0, "opm": -89.5}, {"year": "Mar 2024", "sales": 76.0, "opm": -532.0},
             {"year": "Mar 2025", "sales": 72.0, "opm": -450.0}, {"year": "Mar 2026", "sales": 1879.0, "opm": 85.1}]
    r = {"symbol": "SPARC", "ebitda": 85.1, "net": 82.7, "roce": 164.0, "roe": 279.0, "years": years, "year": "Mar 2026",
         "filed": {"sales": 1879.0, "profit": 1553.0, "opm": 85.0, "other_income": -2.0, "op": 1599.0, "pbt": 1553.0, "unit": "₹ crore"}}
    T.verify_net(r)
    T.one_off_year(r)
    assert r["ebitda"] is None and r["roce"] is None and r["roe"] is None
    assert {k: v["state"] for k, v in r["held"].items()} == {"ebitda": T.UNVERIFIED, "roce": T.UNVERIFIED, "roe": T.UNVERIFIED}
    assert r["net"] == 82.7 and r["one_off"] is True and T.in_median(r, "net") is None          # kept on its row, marked †
    assert "one-off year" in r["verify"]["net"]["why"] and "₹1,879 crore" in r["verify"]["ebitda"]["why"]
    steady = {"ebitda": 24.0, "net": 15.0, "roce": 20.0, "years": [{"year": "Mar 2025", "sales": 100.0, "opm": 22.0},
                                                                   {"year": "Mar 2026", "sales": 600.0, "opm": 24.0}]}
    T.one_off_year(steady)
    assert steady["ebitda"] == 24.0 and not steady.get("held")          # a jump in revenue alone, at its usual margin, is no one-off year
