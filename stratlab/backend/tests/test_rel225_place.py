"""rel225 (the customer reviews of 24 Dec 2026): what kind of company a part of a theme can hold (intel/theme_kinds), the same rules for the map's
placement, the deck engine and the public page; names of customers that are names; plain words on the public theme pages; a median that says how many
companies it is of; large companies named with a theme and not counted, with why. Every line of a company's words here is its stored one."""
import copy

import pytest

from app import public_themes as P
from app import supply_extract as X
from app import supply_links as L
from app.intel import theme_base as B
from app.intel import theme_kinds as K

NBFC = "Non Banking Financial Company (NBFC)"


def _c(t, name, ind="", cap=None, what="", **kw):
    return {"ticker": t, "name": name, "industry": ind, "cap": cap, "what": what, "verified": True, "base": True, "basis": "industry", **kw}


def _banks():
    """The live /themes/in/indian-banks of 24 Dec 2026, its misplaced companies and their neighbours."""
    return [
        {"layer": "Large private banks", "companies": [_c("HDFCBANK", "HDFC Bank Limited", "Private Sector Bank", 1327000), _c("ICICIBANK", "ICICI Bank Limited", "Private Sector Bank", 1172000),
                                                       _c("SHRIRAMFIN", "Shriram Finance Ltd", NBFC, 205000), _c("JIOFIN", "Jio Financial Services Ltd", NBFC, 134000)]},
        {"layer": "Public sector banks", "companies": [_c("SBIN", "State Bank of India", "Public Sector Bank", 1008000), _c("PNB", "Punjab National Bank", "Public Sector Bank", 164000)]},
        {"layer": "Small finance banks", "companies": [_c("BAJFINANCE", "Bajaj Finance Ltd", NBFC, 669000), _c("CHOLAFIN", "Cholamandalam Investment & Finance Company Ltd", NBFC, 150000),
                                                       _c("AUBANK", "AU Small Finance Bank Limited", "", 71495), _c("CAPITALSFB", "Capital Small Finance Bank Ltd", "Other Bank", 1192)]},
        {"layer": "Regional and mid-sized private banks", "companies": [_c("FEDERALBNK", "The Federal Bank Limited", "Private Sector Bank", 84406), _c("CSBBANK", "CSB Bank Ltd", "Private Sector Bank", 4862)]},
        {"layer": "Private banks", "companies": [_c("UNIONBANK", "Union Bank of India", "Public Sector Bank", 150000), _c("FINOPB", "Fino Payments Bank Ltd", "Other Bank", 902)]},
    ]


def _at(vc):
    return {c["ticker"]: v["layer"] for v in vc for c in v["companies"]}


# ---------- banks ----------
def test_a_part_for_banks_holds_banks_public_and_private_apart_and_no_part_twice():
    was = _banks()
    before = copy.deepcopy(was)
    vc, rows = K.settle(was, None, "Indian banks", B.other_label("Indian banks"))
    at = _at(vc)
    assert was == before                                                  # the stored map is never changed
    for s in ("SHRIRAMFIN", "JIOFIN", "BAJFINANCE", "CHOLAFIN"):
        assert at[s] == B.other_label("Indian banks")
    out = {c["ticker"]: c for c in vc[-1]["companies"]}
    assert out["BAJFINANCE"]["listed"] and NBFC in out["BAJFINANCE"]["out_why"]
    assert at["UNIONBANK"] == "Public sector banks"
    assert at["FINOPB"] == "Regional and mid-sized private banks"         # the part nearest its size
    assert "Private banks" not in {v["layer"] for v in vc}                # said twice: one part
    assert {s: at[s] for s in ("HDFCBANK", "SBIN", "AUBANK", "CAPITALSFB", "FEDERALBNK")} == {
        "HDFCBANK": "Large private banks", "SBIN": "Public sector banks", "AUBANK": "Small finance banks", "CAPITALSFB": "Small finance banks",
        "FEDERALBNK": "Regional and mid-sized private banks"}
    again, more = K.settle(vc, None, "Indian banks", B.other_label("Indian banks"))
    assert not more and _at(again) == at                                  # said once: nothing more moves
    assert len(rows) == 6


@pytest.mark.parametrize("name,bank", [("Small finance banks", True), ("Large private banks", True), ("Regional banks", True), ("Banks and lending finance companies", False),
                                       ("Vehicle finance and small lending NBFCs", False), ("Non-bank lenders", False), ("Core banking software", False),
                                       ("Investment banks and brokers", False), ("Home loan lenders", False)])
def test_which_parts_are_for_banks(name, bank):
    assert K.bank_part(name) is bank


def test_a_us_bank_is_known_by_its_code_and_missing_words_move_no_one():
    names = ["Regional banks", "Payment networks"]
    assert K.home("Regional banks", _c("TFC", "Truist Financial Corp", "National Commercial Banks"), None, "Regional banks", names) is None
    assert K.home("Regional banks", _c("KEY", "KeyCorp"), "KeyCorp is a bank holding company under the BHCA.", "Regional banks", names) is None
    assert K.home("Regional banks", _c("ZZ", "Zeta Holdings"), None, "Regional banks", names) is None
    assert K.home("Regional banks", _c("SOFI", "Acme Lending Inc", "Personal Credit Institutions"), None, "Regional banks", names)[0] is None


def test_the_public_page_shows_the_map_as_the_rules_read_it(monkeypatch):
    monkeypatch.setattr(P, "_index_industries", lambda r: {})
    p = P.settled("IN", "indian bank", {"sector": "Indian banks", "value_chain": _banks()})
    listed = {c["ticker"]: v["name"] for v in P.public_layers(p) for c in v["companies"]}
    assert not {"BAJFINANCE", "SHRIRAMFIN", "JIOFIN", "CHOLAFIN"} & set(listed) and listed["UNIONBANK"] == "Public sector banks"
    n = P.counts(p)
    assert n["layers"] == 4 and n["all"] - n["listed"] == 4 and n["unlisted"] == [["of another kind of business than the theme's", 4]]
    assert p["kinds_out"] == ["BAJFINANCE", "CHOLAFIN", "JIOFIN", "SHRIRAMFIN"]
    # an industry the map's row lacks is read from the exchange's list
    monkeypatch.setattr(P, "_index_industries", lambda r: {"BAJFINANCE": NBFC})
    q = P.settled("IN", "x", {"sector": "Indian banks", "value_chain": [{"layer": "Small finance banks", "companies": [_c("BAJFINANCE", "Bajaj Finance Ltd", ""), _c("AUBANK", "AU Small Finance Bank")]}]})
    assert q["kinds_out"] == ["BAJFINANCE"]


def test_the_public_page_of_a_chip_theme_reads_the_stored_words(monkeypatch):
    import json
    monkeypatch.setattr(P, "_index_industries", lambda r: {})
    asked = []
    monkeypatch.setattr(P.db, "get_settings", lambda ks: asked.append(len(ks)) or {f"theme:evidence:US:{s}": json.dumps({"about": w, "at": "2026-12-01"}) for s, w in CHIP_WORDS.items()})
    p = P.settled("US", "semiconductor", {"sector": "Semiconductors", "value_chain": _chips()})
    at = {c["ticker"]: v["layer"] for v in p["value_chain"] for c in v["companies"]}
    assert at["MU"] == at["SNDK"] == K.MEMORY_PART and at["PLAB"] == "Suppliers of semiconductor parts and materials" and asked == [15]     # rel236: shown under a plain name
    # a store that can't be read shows the map as it was stored
    monkeypatch.setattr(P.db, "get_settings", lambda ks: (_ for _ in ()).throw(RuntimeError("busy")))
    q = {"sector": "Semiconductors", "value_chain": _chips()}
    assert P.settled("US", "semiconductor", q) is q


def test_a_company_of_another_kind_is_in_no_theme_shown_or_shared():
    from app import share
    c = _c("BAJFINANCE", "Bajaj Finance Ltd", NBFC)
    assert share.checked(c) and not share.checked({**c, "kind_out": "it is no bank"})


def test_the_public_page_says_how_a_company_was_checked_in_plain_words():
    said = P.evidence_said({"description_verified": 39, "industry_code_supported": 6, "not_confirmed": 5, "membership_unverified": 0})
    assert said == "39 checked in their own words, 6 on their official industry only, 5 whose own words describe other work, 0 not checked yet"
    for t in (P.METHOD, *P.EVIDENCE_PUBLIC.values()):
        assert "verified" not in t and "supported" not in t


# ---------- chips ----------
MU = ("We are a global leader in semiconductor memory and storage, powering AI and compute-intensive applications from cloud to edge. With a relentless focus on our customers, "
      "our comprehensive portfolio of high-performance DRAM, NAND, and NOR solutions deliver the speed, efficiency, and scale today's workloads demand.")
SNDK = ("Sandisk is a leading global semiconductor memory company with more than 30 years of innovation in NAND flash technology. We are a vertically integrated solutions provider with "
        "ownership of chip-level design and IP, front and back-end manufacturing.")
SKHY = "SK Hynix Inc. is a South Korean semiconductor company that manufactures dynamic random-access memory (DRAM) chips and flash memory chips."
SIMO = "We are a global leader in developing NAND flash controllers for SSDs and other solid state storage devices."
MCHP = "Our products include mixed-signal microcontrollers, microprocessors, analog, FPGA, data center, networking, and memory products."
CRUS = "Cirrus Logic Inc. is an American fabless semiconductor supplier that specializes in analog, mixed-signal, and audio DSP integrated circuits (ICs)."
PLAB = "Photronics, Inc. is one of the world's leading manufacturers of photomasks, which are high precision photographic quartz or glass plates."
PENG = "Penguin Solutions is the AI Factory Platform Company. We design, build, deploy, and manage next-generation data centers for enterprises."
QNITY = "Qnity Electronics, Inc. is a major provider of materials for the semiconductor manufacturing and electronics industries headquartered in Wilmington, Delaware."
TSM = "As a foundry, we manufacture semiconductors using our manufacturing processes for our customers based on proprietary integrated circuit designs provided by them."
GFS = "GF is a leading global semiconductor manufacturer with operations spanning three continents."
CHIP_WORDS = {"MU": MU, "SNDK": SNDK, "SKHY": SKHY, "SIMO": SIMO, "MCHP": MCHP, "CRUS": CRUS, "PLAB": PLAB, "PENG": PENG, "Q": QNITY, "TSM": TSM, "GFS": GFS, "NVDA": "NVIDIA designs GPUs."}


def _chips():
    row = lambda *s: [_c(x, x) for x in s]      # noqa: E731
    return [{"layer": "Fabless chip design", "companies": row("NVDA", "SKHY", "SIMO")}, {"layer": "Makers of their own products", "companies": row("INTC")},
            {"layer": "Contract wafer foundries", "companies": row("TSM", "GFS", "PENG", "PLAB")},
            {"layer": "Analog and power integrated device makers", "companies": row("MU", "SNDK", "MCHP", "CRUS", "Q")},
            {"layer": "Parts, component and ingredient makers", "companies": row("ENTG")}, {"layer": "Other semiconductor companies", "official": True, "basis": "rest", "companies": row("ZZZ")}]


def test_memory_makers_have_a_part_and_each_chip_company_is_with_its_kind():
    vc, rows = K.settle(_chips(), CHIP_WORDS.get, "Semiconductors")
    at = _at(vc)
    assert {s for s, v in at.items() if v == K.MEMORY_PART} == {"MU", "SNDK", "SKHY"}         # $153.4 bn of the analog part's $224.2 bn
    assert at["SIMO"] == "Fabless chip design" and at["MCHP"] == "Analog and power integrated device makers"
    assert at["CRUS"] == "Fabless chip design"
    # rel236: a maker of servers and memory modules has no chip of its own: listed out with its reason, no longer beside Intel
    assert at["PLAB"] == at["Q"] == "Parts, component and ingredient makers" and at["PENG"] == "Other semiconductor companies"
    assert at["TSM"] == at["GFS"] == "Contract wafer foundries"           # one that names no foundry, and nothing else either, stays
    assert at["INTC"] == "Makers of their own products" and at["ENTG"] == "Parts, component and ingredient makers"
    assert [v["layer"] for v in vc][-1] == "Other semiconductor companies"
    assert all(r["why"].startswith("its own words") for r in rows)
    assert not K.settle(vc, CHIP_WORDS.get, "Semiconductors")[1]


def test_two_memory_makers_make_no_part():
    words = {k: v for k, v in CHIP_WORDS.items() if k not in ("SKHY",)}
    vc, _ = K.settle(_chips(), words.get, "Semiconductors")
    assert K.MEMORY_PART not in {v["layer"] for v in vc} and _at(vc)["MU"] == "Analog and power integrated device makers"


# ---------- drugs ----------
WORDS = {
    "NATR": "We are a natural health and wellness company primarily engaged in the manufacturing and direct selling of nutritional and personal care products.",
    "VREOF": "Vireo Growth is a cannabis company whose mission is to provide safe access, quality products and great value to its customers.",
    "NEOG": "Neogen Corporation is an international food safety company that provides test kits and relevant products to detect dangerous substances in food. The company operates a product "
            "line of over 100 drug detection test kits worldwide for the detection of about 300 abused and therapeutic drugs in animal treatment.",
    "CVSI": "CV Sciences, Inc. is a consumer wellness company specializing in nutraceuticals and plant-based foods. Our hemp extracts are science-backed.",
}
KEPT = {
    "ANEB": "We are a clinical-stage pharmaceutical company developing treatments for cannabis-induced toxicity.",
    "RAPH": "We are a pharmaceutical drug research and development company focused on drug therapies based on cannabinoids, including cannabidiol, or CBD, oil.",
    "PRPH": "We are a biotech, genomics and consumer products company that develops and commercializes novel drugs, dietary supplements, and compounds.",
    "ENNATURE": "Established in 2009, Ennature today operates across the biopharma, nutraceuticals and biopolymers.",
    "HNIL": "Himalaya Nutravedics India Limited is engaged in the manufacturing of Ayurvedic and nutraceutical formulations.",
    "ADLINE": "Adline Chem Lab Ltd trades in pharmaceutical formulations, Nutraceutical, and Dietary products.",
    "IDXX": "We develop, manufacture and distribute products and provide services primarily for the companion animal veterinary market.",
    "NONE": "",
}


def test_a_drug_theme_counts_no_seller_of_cannabis_supplements_or_food_tests():
    for s, w in WORDS.items():
        assert K.outside(_c(s, s, "Pharmaceutical Preparations"), w, "Biotech"), s
        assert not K.outside(_c(s, s, "Pharmaceutical Preparations"), w, "Consumer staples"), s      # another theme's rule is its own
    for s, w in KEPT.items():
        assert not K.outside(_c(s, s, "Pharmaceuticals"), w, "Indian Pharma"), s
    # its name when its words say only where it is listed; its filings' titles are no words of its own
    assert K.outside(_c("TRLV", "Trulieve Cannabis Corp."), "Trulieve Cannabis Corp. is a reporting issuer in the United States and Canada.", "Biotech")
    assert not K.outside(_c("BHC", "Bausch Health Companies Inc."), "From its own filings: Quarterly report (10-Q). Earnings release (8-K).", "Biotech")


CLINICAL, SPECIALTY = "Clinical-stage platform developers", "Specialty and clinical-stage biotechs"
DRUG_PARTS = ["Research tools and diagnostics suppliers", CLINICAL, SPECIALTY, "Branded and generic drug portfolio makers"]


@pytest.mark.parametrize("words,money,moves", [
    ("We have built a diverse portfolio of approved therapies and product candidates aimed at addressing diseases with high unmet medical need.", (673.0, -80.0), True),     # Ultragenyx
    ("MannKind Corporation is a biopharmaceutical company focusing on the discovery, development, and commercialization of therapeutic products.", (348.97, 14.6), True),
    ("We are a clinical-stage biopharmaceutical company focused on developing and commercializing novel therapeutics.", (244.06, 28.3), False),                              # Keros: a partner's payment
    ("We have built a diverse portfolio of approved therapies and product candidates.", (12.0, None), False),                                                                  # no sales yet
    ("We are a precision medicine oncology company committed to the discovery, development, and commercialization of therapies.", (218.71, -71.6), False),                    # IDEAYA
])
def test_a_company_with_an_approved_product_on_sale_is_no_clinical_stage_developer(words, money, moves):
    got = K.home(CLINICAL, _c("X", "X Inc"), words, "Biotech", DRUG_PARTS, lambda c: money)
    assert (got is not None and got[0] == SPECIALTY) is moves


def test_a_maker_of_synthetic_dna_supplies_laboratories():
    twist = "Twist Bioscience is a public biotechnology company based in South San Francisco that manufactures synthetic DNA and DNA products for customers in a wide range of industries."
    assert K.home(DRUG_PARTS[3], _c("TWST", "Twist Bioscience Corp"), twist, "Biotech", DRUG_PARTS)[0] == DRUG_PARTS[0]


def test_a_year_with_no_operating_profit_filed_is_read_by_its_net_margin():
    assert B.earned({"revenue": 868.45, "ebitda": None, "net": 18.3}) == (868.45, 18.3) and B.grown_sales(868.45, 18.3)          # Harmony Biosciences
    assert B.earned({"revenue": 297.18, "ebitda": -8.5, "net": 3.0}) == (297.18, -8.5) and B.earned(None) == (0, None)


# ---------- parts that say the same thing ----------
def test_parts_that_differ_in_size_or_kind_stay_apart():
    mk = lambda n, k: {"layer": n, "companies": [_c(f"{n[:3]}{i}", "x", cap=100 * (i + 1)) for i in range(k)]}      # noqa: E731
    vc = [mk("Large private banks", 5), mk("Regional and mid-sized private banks", 9), mk("Small finance banks", 9), mk("Public sector banks", 11), mk("Aluminium", 14),
          mk("Aluminium and copper mining and smelting", 6)]
    assert len(K.merged_parts(vc)[0]) == 6
    halves = [{**mk("Integrated mills (larger)", 5), "scale": "larger"}, {**mk("Integrated mills (smaller)", 3), "scale": "smaller"}]
    assert len(K.merged_parts(halves)[0]) == 2
    one, rows = K.merged_parts([mk("Engines and machinery makers", 3), mk("Machinery and engines makers", 4)])
    assert [v["layer"] for v in one] == ["Machinery and engines makers"] and len(rows) == 3


# ---------- customers that are names ----------
@pytest.mark.parametrize("name", ["Creating New Products", "Enhancing Existing Products", "Processes", "Direct Customers Sales", "Distributors Sales", "Distribution Distributors",
                                  'Original Design Manufacturers ("ODMs")', "China-based"])
def test_a_heading_or_a_kind_of_buyer_is_no_name(name):
    assert not X.is_name(name)


def test_real_names_stand_and_a_drugs_share_of_sales_is_no_customer():
    for n in ("Kioxia", "Flash Ventures", "Texas Instruments", "Walmart", "Applied Materials", "Original Equipment Leasing GmbH", "Sterling Products Group", "Boeing"):
        assert X.is_name(n), n
    row = {"state": "text", "cp_symbol": None, "basis": "concentration"}
    assert not L.shown({**row, "counterparty": "Eliquis", "quote": "For example, Eliquis accounted for 13% of Total revenues in 2025."})
    assert L.shown({**row, "counterparty": "Kroger", "quote": "Our largest customer, Kroger, accounted for 13% of total revenues in 2025."})
    assert L.shown({**row, "state": "auto", "cp_symbol": "AVT", "counterparty": "Avnet", "quote": "Avnet accounted for 21% of our revenue."})
    assert not L.shown({**row, "state": "rejected", "counterparty": "Kroger", "quote": "Our largest customer, Kroger."})


# ---------- the deck engine and its pages ----------
@pytest.fixture(scope="module")
def chips_model():
    from tests.theme_engine import r2b_fixtures as F
    return F.golden("us-semiconductors")


def test_the_first_screen_says_how_many_a_median_is_of_and_who_is_left_out(chips_model):
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    d = to_json(web.build(*chips_model))
    blocks = {b["id"]: b for b in d["sections"][0]["blocks"]}
    tiles = {t["label"]: "".join(x["text"] for x in t["sub"]) for t in blocks["cover_tiles"]["meta"]["tiles"]}
    n = next(t["value"]["text"] for t in blocks["cover_tiles"]["meta"]["tiles"] if t["label"] == "Companies counted")
    assert tiles["Median EBITDA margin"].endswith(f" of {n} companies") and tiles["Median P/E"].endswith(f" of {n} companies")
    said = "".join(x["text"] for x in blocks["not_counted"]["rows"][0]["spans"])
    assert said.startswith("Listed in the US but based abroad, so in no total, median or chart here: Taiwan Semiconductor")


def test_a_share_worked_out_from_the_parts_is_named_by_the_parts(chips_model):
    from app.theme_engine.contracts import to_json
    from app.theme_engine.docs import web
    d = to_json(web.build(*chips_model))
    sec = next(s for s in d["sections"] if s["id"] == "sector_lens")
    mix = next(b for b in sec["blocks"] if b["id"].endswith("segment_mix"))
    assert mix["meta"]["basis"] == "layers" and mix["title"].startswith("The parts by kind of business")
    names = [i["name"] for i in mix["meta"]["items"]]
    assert "Fabless chip design" in names and K.MEMORY_PART in names
    assert "largest segment" not in sec["headline"] and "r&D" not in sec["headline"]


def test_the_engine_has_the_same_parts_as_the_map(chips_model):
    model, _ = chips_model
    at = {s: next((x.def_.name for x in model.layers if s in x.members or s in x.adjacent), "") for s in ("MU", "SNDK", "CRUS", "PLAB", "PENG", "TSM", "NTTYY")}
    assert at == {"MU": K.MEMORY_PART, "SNDK": K.MEMORY_PART, "CRUS": "Fabless chip design", "PLAB": "Suppliers of semiconductor parts and materials",
                  "PENG": "", "TSM": "Contract wafer foundries", "NTTYY": ""}


def test_a_company_with_one_segment_in_the_theme_is_listed_with_why():
    from app.theme_engine.universe import verify as V
    from app.theme_engine.universe.candidates import Cand
    segs = [{"name": "FMCG Cigarettes", "share_pct": 45.0}, {"name": "FMCG Others", "share_pct": None}, {"name": "Paperboards, Paper and Packaging", "share_pct": None},
            {"name": "Agri Business", "share_pct": None}]
    itc = Cand(symbol="ITC", name="ITC Ltd", segments=segs)
    f = {"seg": {"name": "Paperboards, Paper and Packaging", "pct": None}, "largest": {"name": "FMCG Cigarettes", "pct": 45.0}}
    assert V.theme_part(itc, f) == ("part of the theme by one of its 4 segments, “Paperboards, Paper and Packaging” (no share of revenue stored): listed with its layer, in no total")
    assert not V.theme_part(itc, {**f, "seg": {"name": "Paper chemicals", "pct": 8.0}})               # one that supplies the theme is none of it
    assert not V.theme_part(Cand(symbol="A", name="A", segments=segs[:1]), f) and not V.theme_part(itc, {"seg": None})


# ---------- Release 226 ----------
def test_a_telephone_company_makes_no_chips_on_the_page_either():
    from app.intel import theme_kinds as K
    ntt = {"ticker": "NTTYY", "name": "Nippon Telegraph & Telephone Corp", "industry": "Telephone Communications (No Radiotelephone)"}
    words = "Nippon Telegraph and Telephone Corp is the largest provider of fixed and mobile voice related services in Japan. It also sells telecommunications equipment."
    assert "runs a network" in K.outside(ntt, words, "Semiconductors")
    assert K.outside({**ntt, "industry": "Semiconductors & Related Devices"}, words, "Semiconductors") == "", "both must say so"
    qcom = {"ticker": "QCOM", "name": "Qualcomm", "industry": "Radio & TV Broadcasting & Communications Equipment"}
    assert K.outside(qcom, "Qualcomm develops chips and licenses technology for mobile and wireless networks.", "Semiconductors") == ""
    assert K.outside(ntt, words, "Telecom") == ""


def test_a_group_word_its_companies_write_in_capitals_is_shown_so():
    from app import groups
    g = {"name": "Icici", "named_by": "company names", "members": [], "anchor": None}
    assert groups.shown_name(g, [{"name": "ICICI Bank Ltd"}, {"name": "ICICI Lombard General Insurance Company Ltd"}]) == "ICICI"
    assert groups.shown_name({**g, "name": "Bajaj"}, [{"name": "Bajaj Finance Ltd"}]) == "Bajaj"
