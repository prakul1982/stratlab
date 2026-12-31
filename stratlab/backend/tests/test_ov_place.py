"""The owner, 26 to 29 December 2026: US themes count the companies listed in the US and based abroad; and a company stands only in a theme and a part its own
business is of (hotels among airlines, Adani Power under renewables, lubricants among car makers, Ally Financial among small community banks, a line
saying that no company is placed in a part of eight)."""
import functools
from datetime import date

from app.intel import theme_data as D
from app.intel import theme_kinds as K

YEAR = date.today().year


def _c(name, industry, what="", **k):
    return {"ticker": name.split()[0].upper(), "name": name, "industry": industry, "what": what, **k}


# ---------- based abroad ----------
def test_one_that_files_a_yearly_report_at_the_sec_is_counted_and_one_that_files_none_is_not():
    for form in ("20-F", "40-F", "20-F/A"):
        assert D.abroad_why("TSM", {"annual_form": form}) and D.abroad_unfiled("TSM", {"annual_form": form, "annual_filed": f"{YEAR}-02-01"}) == ""
    assert D.abroad_unfiled("NVDA", {"annual_form": "10-K"}) == ""
    from app.intel import sec
    assert "home regulator" in D.abroad_unfiled("SKHY", {"no_numbers": sec.NO_RESULTS["home"]})
    assert "last annual report" in D.abroad_unfiled("OLD", {"annual_form": "20-F", "annual_filed": f"{YEAR - 4}-06-01"})


@functools.lru_cache(maxsize=1)
def _chips():
    from tests.theme_engine import r2b_fixtures as F
    return F.golden("us-semiconductors")


def test_the_deck_says_how_many_of_the_counted_file_as_foreign_companies():
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import refs, web
    model = _chips()[0]
    n = len(refs.abroad_counted(model))
    assert n > 10
    d = to_json(web.build(*_chips()))
    tiles = {t["label"]: "".join(x["text"] for x in t["sub"]) for b in d["sections"][0]["blocks"] if b["id"] == "cover_tiles" for t in b["meta"]["tiles"]}
    assert f"{n} foreign filers" in tiles["Companies counted"]        # (changed on purpose, ov r26: the form filed is known, not where a company is based)


# ---------- a trade of its own ----------
def test_hotels_and_lubricants_are_no_part_of_a_wider_theme():
    hotel, oil = _c("Lemon Tree Hotels", "Hotels & Resorts"), _c("Castrol India", "Lubricants")
    for theme in ("Airlines and travel", "Aviation"):
        assert "trade of their own" in K.outside(hotel, "It runs hotels.", theme)
    for theme in ("Hotels and tourism", "Hotels and casinos", "Leisure", "Real estate"):
        assert not K.outside(hotel, "It runs hotels.", theme), theme
    assert "trade of their own" in K.outside(oil, "It makes automotive and industrial lubricants.", "Automotive")
    for theme in ("Oil and gas", "Lubricants", "Specialty chemicals"):
        assert not K.outside(oil, "It makes automotive and industrial lubricants.", theme), theme


def test_a_power_company_that_says_coal_first_is_not_of_a_renewables_theme():
    c = _c("Adani Power", "Integrated Power Utilities")
    w = "Adani Power, a part of the Adani Group, is the largest private thermal power producer in India. Its group also runs renewable energy."
    assert "coal or gas" in K.outside(c, w, "Renewable energy") and not K.outside(c, w, "Power utilities")
    assert not K.outside(c, "It produces electricity from renewable sources and also runs thermal power plants.", "Renewable energy")
    assert not K.outside(c, "It is an engineering company that makes boilers.", "Solar power")


def test_a_seller_of_software_to_banks_is_no_bank():
    c = _c("Jack Henry", "Services-Computer Integrated Systems Design")
    w = "Jack Henry provides technology to community banks and credit unions."
    assert "it is no bank" in K.outside(c, w, "Regional banks") and "no bank" not in K.outside(c, w, "Banking software")
    assert not K.outside(_c("Ally Financial", "State Commercial Banks"), "Ally is a bank holding company.", "Regional banks")


# ---------- a part's name and its companies ----------
def _banks():
    small = [_c(f"S{i} Bancorp", "State Commercial Banks", cap=300 + 150 * i) for i in range(10)] + [_c("Ally Financial", "State Commercial Banks", cap=11000)]
    return [{"layer": "Small community banks", "description": "No companies are placed here.", "companies": small},
            {"layer": "Specialty, niche and digital lenders", "description": "Digital lenders.", "companies": [_c(f"D{i} Bank", "State Commercial Banks", cap=2000 + i) for i in range(3)]},
            {"layer": "Real estate-focused lenders", "description": "Property lenders.", "companies": [_c(f"R{i} Bank", "State Commercial Banks", cap=9000 + i) for i in range(3)]}]


def test_a_large_bank_is_in_no_part_for_small_ones_but_in_the_one_its_own_words_say():
    words = {"ALLY": "Ally Financial is a digital bank that makes car loans."}
    vc, rows = K.sized_right(_banks(), words.get, "Regional banks")
    assert [r for r in rows if r["ticker"] == "ALLY"] and "ALLY" in [c["ticker"] for c in vc[1]["companies"]]
    assert "ALLY" not in [c["ticker"] for c in vc[0]["companies"]] and len(vc[0]["companies"]) == 10
    even = [{"layer": "Small community banks", "companies": _banks()[0]["companies"][:10]}, *_banks()[1:]]
    assert K.sized_right(even, words.get, "Regional banks")[1] == []                    # the largest of evenly spread ones stays


def test_an_owner_of_land_or_buildings_is_no_mortgage_trust():
    names = ["Mortgage REITs", "Towers, data centres and niche property"]
    wy = _c("Weyerhaeuser", "Real Estate Investment Trusts")
    w = "The Weyerhaeuser Company is an American timberland company which owns approximately 10,400,000 acres of timberlands in the U.S."
    assert K.home("Mortgage REITs", wy, w, "Real estate investment trusts", names)[0] == names[1]
    assert K.home("Mortgage REITs", wy, w, "Real estate investment trusts", names[:1]) is None
    for w2 in ("AGNC is a leading provider of private capital to the U.S. housing market, investing in residential mortgage securities of agencies.", ""):
        assert K.home("Mortgage REITs", wy, w2, "Real estate investment trusts", names) is None


def test_a_power_company_is_in_the_part_of_its_own_fuel_wire_or_goods():
    names = ["Thermal and hydro generation", "Renewable and hydro project developers", "Power transmission and grid networks", "City gas distribution",
             "Power equipment and transformer makers (larger)", "Cable and wire makers"]
    thermal, clean, grid, gas, goods, _wire = names

    def to(layer, words, industry="Power Generation"):
        got = K.home(layer, _c("X", industry), words, "Utilities", names)
        return got[0] if got else layer
    adani = "Adani Power, a part of the diversified Adani Group, is the largest private thermal power producer in India. Its group also runs renewable energy."
    assert to(clean, adani) == thermal and to(thermal, adani) == thermal
    assert to(thermal, "It is in the business of solar power generation and its transmission.") == clean
    assert to(thermal, "Its power generation is from hydro and wind sources.") == thermal            # the part names water too
    assert to(thermal, "The holding company of a group operating 5,160 MW thermal and 145 MW renewable, with 40 MW solar.") == thermal
    assert to(thermal, "It is engaged in the business of manufacturing solar panels and modules of high efficiency.") == goods
    assert to(grid, "It delivers precision-engineered gearbox solutions.", "Power - Transmission") == goods
    assert to(clean, "It is engaged in generation of solar power and manufacturing of solar panels.") == clean
    assert to(clean, "It aims to produce electricity completely through renewable sources. It also manufactures solar roofs.") == clean
    assert to(gas, "It is in the business of sales and services related to electric vehicle chargers.", "Power Distribution") is None
    assert to(gas, "It supplies natural gas in the city of Mumbai.", "LPG/CNG/PNG/LNG Supplier") == gas and to(gas, "") == gas
    for layer in (thermal, clean, grid):
        assert to(layer, "It generates and sells power to the states.") == layer


def test_no_line_says_a_part_that_holds_companies_is_empty():
    out = K.plain_map({"sector": "Regional banks", "value_chain": _banks()})["value_chain"]
    assert out[0]["description"] == "" and out[1]["description"] == "Digital lenders."
    line = "Lenders to small firms. No companies are placed here."
    assert K.described([{"layer": "x", "description": line, "companies": [{"ticker": "A"}]}])[0]["description"] == "Lenders to small firms."
    assert K.described([{"layer": "x", "description": line, "companies": []}])[0]["description"] == line


def test_the_page_s_own_figures_say_it_no_more_than_the_map_does():
    """30 Dec 2026: the map had left the line out, the kept dive beside it still carried it for the eight small finance banks."""
    from app.intel import theme_routes
    kept = {"layers": [{"layer": "Small finance banks", "description": "No companies are placed here.", "companies": [{"symbol": f"S{i}"} for i in range(8)]},
                       {"layer": "Large banks", "description": "They lend. This company is large.", "companies": [{"symbol": "A"}, {"symbol": "B"}]}, {"layer": "Empty", "description": "No companies are placed here.", "companies": []}]}
    got = theme_routes.for_page(kept)["layers"]
    assert [x["description"] for x in got] == ["", "They lend.", "No companies are placed here."] and len(got[0]["companies"]) == 8
    assert kept["layers"][0]["description"] == "No companies are placed here."          # the kept dive itself is as it was


def test_a_theme_is_listed_once_under_one_name(monkeypatch):
    from app import computed
    from app.intel import theme_base, theme_library
    ix = {f"k{i}": {"region": "IN", "label": "Non-bank lenders (NBFCs)", "hits": h, "meta": {"q": q, "rules": theme_base.RULES, "members": 300 + i}}
          for i, (q, h) in enumerate([("non bank lender", 5), ("non bank lender nbfc", 27)])}
    monkeypatch.setattr(computed, "index", lambda kind: {"entries": ix})
    monkeypatch.setattr(theme_library, "find", lambda region, q: None)
    monkeypatch.setattr(theme_library, "updated_at", lambda region, r: (None, None))
    got = theme_library.suggest("IN", "")
    assert [x["q"] for x in got] == ["non bank lender nbfc"]


# ---------- an amount that is not nil ----------
def test_an_amount_that_is_not_nil_is_never_printed_as_nil():
    from app.theme_engine.docs import fmt
    assert [fmt.usd_m(x) for x in (0, 0.02, 0.3, 2.34, 9.97, 12.4)] == ["nil", "$0.02 m", "$0.3 m", "$2.3 m", "$10 m", "$12 m"]          # (changed on purpose, ov252: nothing is "nil", never "$0 m")
    assert [fmt.inr_cr(x) for x in (0.02, 0.3)] == ["₹0.02 cr", "₹0.3 cr"]          # (changed on purpose, 30 Dec 2026: two decimals, as a small multiple has)


def test_two_themes_shown_under_one_name_are_one_public_page(monkeypatch):
    from app import computed, public_themes
    from app.intel import theme_base
    ix = {f"k{i}": {"region": "IN", "label": "Non-bank lenders", "at": f"2026-12-1{i}", "meta": {"q": q, "rules": theme_base.RULES, "aliases": []}}
          for i, q in enumerate(["non bank lender", "non bank lender nbfc"])}
    monkeypatch.setattr(computed, "index", lambda kind: {"entries": ix})
    monkeypatch.setattr(public_themes, "_dive_pubs", lambda: {})
    monkeypatch.setattr(public_themes, "_gate", lambda row, m, pub: "")
    got = public_themes.entries("IN")
    assert [x["name"] for x in got] == ["non bank lender nbfc"] and "non-bank-lender" in got[0]["aliases"] and got[0]["slug"] == "non-bank-lenders"


# ---------- what a company is read as (step 5's replay: Red Cat, a maker of drones, was read as a lender) ----------
def test_a_form_or_a_name_makes_no_lender_or_holding_company_of_an_operating_one():
    from app import industry
    from app.intel import sec
    forms = lambda *f: {"filings": {"recent": {"form": list(f)}}}          # noqa: E731
    assert sec.company_kind({"sic": "7372", **forms("10-K", "N-2")}) is None
    for sic in ("", "6726", "6799"):
        assert sec.company_kind({"sic": sic, **forms("10-K", "N-2")}) == "bdc"
    of = lambda name, *path: industry.classify({"name": name, "industry_path": list(path)})["group"]          # noqa: E731
    assert of("CrowdStrike Holdings, Inc.", "Services", "Services-Prepackaged Software") == "general"
    assert of("Bajaj Holdings & Investment Ltd", "Financial Services", "Holding Company") == "holding" and of("Some Holdings Ltd") == "holding"
