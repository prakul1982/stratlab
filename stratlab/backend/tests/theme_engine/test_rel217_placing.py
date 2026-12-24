"""rel217 (the owner, 24 Dec, on the live Paper theme read through the telecom lens: "check this issue for other themes too and fix it proper globally"): a
theme part's industry is settled by its own companies, then its name, then the theme's, never by a word of its description."""
import pytest

from app.company_engine import family as FA
from app.theme_engine.contracts import Company, LayerDef, Membership, MembershipDecision
from app.theme_engine.lens import library as L
from app.theme_engine.lens import placing as P
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import layers as LA

PAPER, HEAVY, GEN = "Paper & Paper Products", "Heavy Electrical Equipment", "Power Generation"


def settle(name, theme, industries, region="IN", definition=""):
    filed = [P.filed_family([i] if region == "IN" else ["Manufacturing", i], region) if i else None for i in industries]
    return P.settle(LayerDef(id="x", name=name, definition=definition), theme, filed, region)[:2]


def test_the_paper_mills_are_paper_whatever_their_description_says():
    d = "Margins rest on owning fibre supply and on pricing power with utilities."
    x = LayerDef(id="x", name="Integrated mills", definition=d)
    assert L.family_for(x, "Paper and Paperboard (India)")[0] == "paper"
    assert LA.family_of("Integrated mills", d, "") == ""                       # no word of a description places a part
    assert settle("Integrated mills", "Paper and Paperboard (India)", [PAPER] * 9, definition=d) == ("paper", "companies")


@pytest.mark.parametrize("name,theme,inds,region,want", [
    ("Power equipment and transformer makers", "Utilities", [HEAVY] * 21 + [GEN] * 2, "IN", "capital_goods"),
    ("Thermal power generators", "Utilities", [GEN] * 6, "IN", "power"),
    ("Pharma and agro intermediates, custom synthesis", "Specialty chemicals", ["Specialty Chemicals"] * 17 + ["Pharmaceuticals"], "IN", "chemicals"),
    ("TV channels and news broadcasting", "Media and entertainment", ["TV Broadcasting & Software Production"] * 9, "IN", ""),
    ("Medical device and consumables makers", "Hospitals", ["Medical Equipment & Supplies"] * 20, "IN", "medtech"),
    ("Online travel booking platforms", "Airlines and travel", ["Tour, Travel Related Services"] * 6, "IN", ""),
    ("Explosives and missile makers", "Defence", ["Explosives"] * 5 + ["Aerospace & Defense"], "IN", "capital_goods"),
    ("Clinical-stage platform developers", "Biotech", ["Pharmaceutical Preparations"] * 30, "US", "pharma"),
    ("Advanced reactor and SMR developers", "Nuclear and SMRs", [None] * 4, "US", ""),
    ("Payment networks and processors", "Software", ["Services-Prepackaged Software"] * 6, "US", "payments"),       # the SEC's name is too wide
    ("Containerboard mills", "Paper and packaging", ["Paperboard Mills", "Paper Mills", "Paperboard Containers & Boxes"], "US", "paper"),
])
def test_a_part_is_read_by_its_companies_then_its_name(name, theme, inds, region, want):
    assert settle(name, theme, inds, region)[0] == want


@pytest.mark.parametrize("name,not_", [
    ("Clinical-stage platform developers", "real_estate"), ("TV broadcasting", "auto_components"), ("Government cybersecurity contractors", "capital_goods"),
    ("Network security appliances", "durables"), ("Specialty retailers", "chemicals"), ("Hydrocarbon producers", "power"),
    ("Pharmacies and drug stores", "pharma"), ("Transmission tower makers", "telecom"), ("Construction contractors", "autos"),
    ("Environmental services", "metals"), ("Designs licensed for royalties", "semiconductors"), ("Small hospitality firms", "hospitals")])
def test_a_loose_word_of_a_name_places_nothing(name, not_):
    assert L.named_family(name)[0] != not_


def test_every_part_of_a_membership_is_settled_and_read_so_everywhere():
    comps = {s: Company(symbol=s, region="IN", name=s, industry_path=["Paper, Forest & Jute Products", PAPER]) for s in "ABCD"}
    mem = Membership(theme_id="t", region="IN", name="Paper", layers=[LayerDef(id="m", name="Integrated mills", family="telecom")],
                     decisions=[MembershipDecision(symbol=s, role="core", layer_id="m", confidence="high") for s in "ABCD"])
    x = P.settled(mem, comps).layers[0]
    assert (x.family, x.family_by) == ("paper", "companies") and L.family_for(x, "Telecom")[0] == "paper"
    assert P.settled(mem, comps).hash and "Paper and packaging" in x.family_why


def test_the_industry_names_are_whole():
    assert FA.problems() == []
    assert FA.by_industry(["Paper, Forest & Jute Products", PAPER])[0] == "paper"
    assert FA.by_industry(["LPG/CNG/PNG/LNG Supplier"]) is None and P.filed_family(["Gas", "LPG/CNG/PNG/LNG Supplier"], "IN") == "oil_gas"


def test_equipment_for_a_list_of_industries_is_none_of_their_work():
    jash = ("Jash Engineering is manufacturing a wide range of equipment for Water Intake Systems, Water and Waste Water Pumping Stations and Treatment Plants, "
            "Storm Water Pumping Stations, Water Transmission Lines, Power, Steel, Cement, ")
    assert CL._FOR_OTHERS.search(jash)
    assert not CL._FOR_OTHERS.search("It sells chemicals for water treatment across India and many countries around the world through dealers and "
                                     "distributors and is a maker of ")
