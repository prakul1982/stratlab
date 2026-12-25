"""rel216: a company the map placed in no part of its own is never left in a part it can't be of (the live Biotech deck of 24 Dec: Eli Lilly, AbbVie,
Novo Nordisk and Takeda, in the map's "Other" group, went to "Clinical-stage platform developers" with the companies of "Pharmaceutical Preparations";
Amgen to the diagnostics suppliers by "Biological Products, (No Diagnostic Substances)")."""
import types

import pytest

from app.theme_engine import universe as U
from app.theme_engine.universe import classify as CL

PHARMA, BIO, DIAG = "Pharmaceutical Preparations", "Biological Products, (No Diagnostic Substances)", "In Vitro & In Vivo Diagnostic Substances"
STAGE, MIXED, BIG, TOOLS = ("Clinical-stage platform developers", "Specialty and clinical-stage biotechs", "Established pharmaceutical companies",
                            "Research tools and diagnostics suppliers")
# symbol: (the map's part, "" for its "Other" group; industry; revenue; operating margin; its words)
COS = {
    **{f"ST{i}": (STAGE, PHARMA, 5.0, -400.0, "A clinical-stage company with drug candidates in trials.") for i in range(8)},
    **{f"MX{i}": (MIXED, BIO, 300.0, -20.0, "A biotechnology company.") for i in range(5)},
    **{f"BG{i}": (BIG, PHARMA, 20000.0, 30.0, "A pharmaceutical company whose products are sold in many countries.") for i in range(3)},
    **{f"TL{i}": (TOOLS, DIAG, 900.0, 20.0, "Supplies diagnostic instruments and reagents to laboratories.") for i in range(3)},
    "LARGE": ("", PHARMA, 65000.0, 43.0, "A pharmaceutical company. Its products are marketed in ninety countries."),
    "MIDDLE": ("", PHARMA, 700.0, 22.0, "A company with medicines for the nervous system."),
    "LOSS": ("", PHARMA, 700.0, -70.0, "A company with medicines for rare conditions."),
    "SMALL": ("", PHARMA, 12.0, 5.0, "A company with a drug candidate."),
    "GENE": ("", BIO, 36000.0, 38.0, "The company operates in one operating segment: human therapeutics."),
    "YEN": ("", PHARMA, 65000.0, 10.0, "A company with a drug candidate in Japan."),
}


def _source():
    def facts(s):
        if s not in COS:
            return None
        _l, ind, rev, opm, _w = COS[s]
        f = {"name": f"{s.title()} Inc", "industry": ["Manufacturing", ind], "market_cap": 5000.0, "currency": "USD", "unit": "$ million",
             "years": [{"year": "Dec 2025", "sales": rev, "opm": opm, "profit": 1.0}]}
        return {**f, "unit": "JPY million", "fx": {"pair": "JPY/USD", "rate": 0.0065, "at": "2026-12-12"}} if s == "YEN" else f
    return types.SimpleNamespace(facts=facts, about=lambda s: COS[s][4] if s in COS else None, segments=lambda s: None,
                                 index_rows=lambda: [{"symbol": s, "name": f"{s.title()} Inc", "industry": c[1], "market_cap": 5000.0} for s, c in COS.items()])


def _built(theme):
    co = lambda s: {"ticker": s, "name": f"{s.title()} Inc", "industry": COS[s][1], "cap": 5000.0, "verified": True, "what": COS[s][4]}      # noqa: E731
    vc = [{"layer": x, "description": "", "companies": [co(s) for s, c in COS.items() if c[0] == x]} for x in (STAGE, MIXED, BIG, TOOLS)]
    vc.append({"layer": "Other biotech companies", "official": True, "basis": "rest", "description": "", "companies": [co(s) for s, c in COS.items() if not c[0]]})
    b = U.build("US", theme, {"sector": theme, "value_chain": vc, "sub_themes": [], "generated_at": 1.0}, _source())
    names = {x.id: x.name for x in b.membership.layers}
    return {d.symbol: (names.get(d.layer_id), " ".join(d.reasons)) for d in b.membership.decisions}


@pytest.fixture(scope="module")
def built():
    # rel236 (changed on purpose, a customer's report): a theme of biotech alone holds no large drug maker or laboratory supplier (the test below), so the
    # parts are tested on one that says it holds them
    return _built("Biotech and pharma")


def test_a_theme_of_biotech_alone_lists_the_large_drug_makers_and_laboratory_suppliers_apart():
    got = _built("Biotech")
    assert all(got[s][0] is None and "a large pharmaceutical company" in got[s][1] for s in ("LARGE", "BG0"))
    assert got["TL0"][0] is None and "laborator" in got["TL0"][1]
    assert got["GENE"][0] in (BIG, MIXED, STAGE) and got["MX0"][0] == MIXED and got["ST0"][0] == STAGE and got["SMALL"][0] == STAGE


def test_a_commercial_business_is_in_no_early_stage_part(built):
    for s in ("LARGE", "MIDDLE", "GENE"):
        assert built[s][0] == BIG and "revenue of a commercial business" in built[s][1]


def test_little_revenue_a_loss_or_another_currencys_large_number_moves_nothing(built):
    # 65,000 million yen is 420 million dollars; 700 with a loss is a company still paying for its trials
    assert built["SMALL"][0] == built["LOSS"][0] == built["YEN"][0] == STAGE


def test_the_maps_own_placements_stand(built):
    assert all(built[s][0] == c[0] for s, c in COS.items() if c[0])


def test_what_an_industry_says_it_is_not_is_no_word_of_it():
    assert CL.industry_says(BIO) == "Biological Products" and CL.industry_says(DIAG) == DIAG
    assert CL.industry_says("Wholesale-Petroleum & Petroleum Products (No Bulk Stations)") == "Wholesale-Petroleum & Petroleum Products"
    assert not any(w.startswith("diagn") for w in CL.industry_heads(BIO))


def test_a_drug_maker_is_settled_out_of_the_tools_suppliers():
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe.candidates import Cand
    layers = [LayerDef(id=n, name=n, family="", order=i) for i, n in enumerate((TOOLS, STAGE, BIG))]
    ctx = CL.Ctx(region="US", theme="Biotech", theme_id="biotech", layers=layers, phrases=[], layer_sales={BIG: 40000.0})
    drug = Cand("D", name="Drug Inc", industry=["Manufacturing", BIO], about="A biopharmaceutical company that sells its medicines.", revenue=2000.0)
    tool = Cand("T", name="Tool Inc", industry=["Manufacturing", DIAG], about="A supplier of laboratory instruments to pharmaceutical companies.", revenue=2000.0)
    assert CL.settled_part(drug, ctx, TOOLS)[0] == BIG and CL.settled_part(tool, ctx, TOOLS) is None
    assert CL.settled_part(drug, ctx, BIG) is None and CL.settled_part(drug, ctx, None) is None


def test_a_company_that_says_it_is_a_drug_maker_is_one_whatever_else_it_mentions():
    """rel217 (the live Biotech deck: Amgen, placed by the map with the laboratory suppliers)."""
    from app.intel import theme_base as B
    at = lambda words: B.kind_bar(TOOLS, {"name": "X Inc"}, words, "Biotech")[1]      # noqa: E731
    lab = " It has laboratories in ten countries and bought a genomics company."
    assert at("Amgen operates in one operating segment: human therapeutics." + lab) == "drugs"
    assert at("X is an American multinational biopharmaceutical company." + lab) == "drugs"
    for words in ("X is a supplier of instruments and reagents to every pharmaceutical company.", "X supplies laboratory instruments. Its customers develop medicines.",
                  "X is a pharmaceutical company and supplier of laboratory reagents.", "X operates in one segment: diagnostics.", "X makes sequencing instruments." + lab):
        assert at(words) == "", words


def test_the_map_s_placement_with_the_suppliers_is_mended_and_its_stage_reading_stands():
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe.candidates import Cand
    layers = [LayerDef(id=n, name=n, family="", order=i) for i, n in enumerate((TOOLS, STAGE, BIG))]
    ctx = CL.Ctx(region="US", theme="Biotech", theme_id="biotech", layers=layers, phrases=[], layer_sales={BIG: 40000.0})
    drug = Cand("D", name="Drug Inc", industry=["Manufacturing", BIO], about="Drug Inc operates in one operating segment: human therapeutics. It has laboratories.", revenue=36000.0)
    assert CL.settled_part(drug, ctx, TOOLS, mapped=True)[0] == BIG
    assert CL.settled_part(drug, ctx, STAGE, mapped=True) is None and CL.settled_part(drug, ctx, STAGE)[0] == BIG


def test_a_chip_maker_goes_to_the_makers_or_stays():
    """rel217: Semiconductors' golden map has Intel in "Fabless chip design" and no layer of makers its words fit: never "Outsourced packaging and test"."""
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe.candidates import Cand
    fabless, pack, idm = "Fabless chip design", "Outsourced packaging and test", "Analog and power integrated device makers"
    of = lambda *ns: CL.Ctx(region="US", theme="Semiconductors", theme_id="s", layers=[LayerDef(id=n, name=n, family="", order=i) for i, n in enumerate(ns)], phrases=[])      # noqa: E731
    chip = Cand("I", name="Chip Inc", industry=["Manufacturing", "Semiconductors & Related Devices"], about="A global designer and manufacturer of semiconductor products, with packaging and test sites.", revenue=50000.0)
    assert CL.settled_part(chip, of(fabless, pack), fabless) is None
    assert CL.settled_part(chip, of(fabless, pack, idm), fabless)[0] == idm
    assert CL.settled_part(chip, of(fabless, pack, idm), fabless, mapped=True) is None
