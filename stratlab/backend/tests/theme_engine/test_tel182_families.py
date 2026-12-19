"""tel182 (17 Dec 2026): the Telecom map counted power-equipment makers (Skipper, Shilchar Technologies, Exicom Tele-Systems, Apar
Industries) as telecom companies, and its fibre trust as a network equipment maker. Global rules, every theme:
a. a company still counted whole whose main business is another lens family's (its stated segment revenue, else its official industry and
   its own words both) is excluded, with the reason;
b. an investment trust the map placed in no layer of its own goes to the theme's one layer whose companies earn rent;
c. a company's line drops a heading run into its description and is never cut at the ", and" of a list;
d. a banded table split across pages keeps each group's band with its group."""
from __future__ import annotations

import functools

from app.theme_engine.universe import classify as CL
from app.theme_engine.universe.candidates import Cand


@functools.lru_cache(maxsize=None)
def _gold(slug):
    from app.theme_engine import universe as U
    from tools import golden as G
    d = G.inputs(slug)
    return U.build(d["region"], d["theme"], d["map"], G.GoldenSource(d))


def _d(slug):
    return {x.symbol: x for x in _gold(slug).membership.decisions}


def _ctx(theme, industries=(), layers=(), earns=None):
    return CL.Ctx(region="IN", theme=theme, theme_id=theme.lower(), layers=list(layers), phrases=[],
                  home=CL.home_families(theme, industries), earns=dict(earns or {}))


# ---------- a. another family's main business ----------
def test_a_home_families_are_the_themes_name_and_official_industries():
    assert CL.home_families("Telecom", ["Telecom - Cellular & Fixed line services"]) == ("telecom",)
    home = CL.home_families("Utilities (Indian power, gas and water-linked infrastructure)", ["Power Generation", "Heavy Electrical Equipment"])
    assert home[0] == "power" and "capital_goods" in home          # its own official industries' families are the theme's own


def test_a_words_family_counts_each_familys_words_and_the_theme_wins_a_tie():
    assert CL.words_family("manufacturing Electronics & Telecom and Power & Distribution transformers", ("telecom",))[0] == "power"
    assert CL.words_family("manufactures telecom, railway, solar and specialty cables", ("telecom",))[0] == "telecom"
    got = CL.words_family("solutions spanning silicon design, silicon intellectual property (IP), simulation", ("semiconductors",))
    assert got is None or got[0] not in ("reits", "real_estate")      # intellectual property is no property business
    assert CL.words_family("", ("telecom",)) is None


def test_a_other_family_by_industry_and_words_both():
    ctx = _ctx("Telecom", ["Telecom - Infrastructure"])
    skipper = Cand(symbol="SKIPPER", name="Skipper Ltd", industry=["Electrical Equipment", "Heavy Electrical Equipment"],
                   about="Skipper Ltd is engaged in manufacturing and selling of Transmission & Distribution Structures and Pipes & Fittings")
    got = CL.other_family(skipper, ctx)
    assert got and got["by"] == "industry_words" and got["family"] == "power"
    assert "Heavy Electrical Equipment" in got["why"] and "Telecom" in got["why"]
    # the industry alone, or the words alone, decide nothing
    vindhya = Cand(symbol="VINDHYATEL", name="Vindhya Telelinks Ltd", industry=["Construction", "Civil Construction"],
                   about="Vindhya Telelinks Ltd manufactures telecom, railway, solar and specialty cables and FRP products at Rewa")
    assert CL.other_family(vindhya, ctx) is None
    valiant = Cand(symbol="VALIANT", name="Valiant Communications Ltd", industry=["Telecom - Equipment & Accessories"],
                   about="Valiant Communications Ltd manufactures communication equipment, primarily for power utilities")
    assert CL.other_family(valiant, ctx) is None
    assert CL.other_family(Cand(symbol="X", industry=["Heavy Electrical Equipment"]), ctx) is None      # no words: never removed
    assert CL.other_family(skipper, CL.Ctx(region="IN", theme="Telecom", theme_id="t", layers=[], phrases=[])) is None


def test_a_other_family_by_stated_segment_revenue():
    ctx = _ctx("Telecom")
    power = Cand(symbol="P", name="P Ltd", industry=["Telecom - Equipment & Accessories"], about="P makes telecom gear",
                 segments=[{"name": "Power transmission conductors", "share_pct": 70.0}, {"name": "Telecom cables", "share_pct": 30.0}])
    got = CL.other_family(power, ctx)
    assert got and got["by"] == "revenue" and got["family"] == "power" and "70%" in got["why"]
    # a split that gives the theme's family the majority keeps it, whatever its industry and words say
    tele = Cand(symbol="T", name="T Ltd", industry=["Heavy Electrical Equipment"], about="T makes transformers and transmission towers",
                segments=[{"name": "Telecom cables", "share_pct": 60.0}, {"name": "Power transformers", "share_pct": 40.0}])
    assert CL.other_family(tele, ctx) is None
    # a split for too little of revenue decides nothing by revenue (the industry and words rule reads it)
    part = Cand(symbol="Q", name="Q Ltd", industry=["Telecom - Infrastructure"], about="Q runs towers",
                segments=[{"name": "Power transmission conductors", "share_pct": 40.0}])
    assert CL.other_family(part, ctx) is None


def test_a_telecom_counts_no_power_equipment_maker():
    d = _d("telecom")
    # (changed on purpose, int198: a company of another family that a supplier or equipment layer places is an adjacent participant,
    # listed with its layer and in no total, never excluded; the owner's tel182 ask, no power-equipment maker counted, still holds)
    for s in ("SKIPPER", "SHILCTECH", "EXICOM", "APARINDS"):
        assert d[s].role in ("excluded", "supplier", "adjacent") and not d[s].counted(), s
        assert any("its main business is not the theme's" in r for r in d[s].reasons), (s, d[s].reasons)
    assert not d["EXIDEIND"].counted()
    for s in ("BHARTIARTL", "JPL", "IDEA", "INDUSTOWER", "HFCL", "STLTECH", "VINDHYATEL", "TEJASNET", "BONDADA", "TATACOMM"):
        assert d[s].counted(), s
    g = _gold("telecom").membership
    power = {x.id for x in g.layers if x.name == "Electrical and power equipment makers"}
    assert not [dc for dc in g.decisions if dc.layer_id in power and dc.role in ("core", "conglomerate_segment")]


def test_a_other_themes_change_only_where_their_main_business_is_another():
    d = _d("real-estate")
    for s in ("DEEPAKFERT", "TECHM"):                  # truth.yaml: excluded (fertilisers and chemicals; IT services)
        assert d[s].role == "excluded", s
    t = _d("textiles")
    for s in ("FCL", "SRF"):                           # chemical makers, textiles one business among others
        assert not t[s].counted(), s
    assert t["GRASIM"].role == "conglomerate_segment"  # a conglomerate's segment is read by the conglomerate rule
    assert _d("defence")["M&M"].role == "conglomerate_segment"
    a = _d("automotive")
    assert a["BAJFINANCE"].role == "adjacent" and a["TECHM"].role == "adjacent"      # adjacent participants untouched
    assert _d("us-semiconductors")["SNPS"].counted()
    assert _d("utilities")["MODINSU"].counted()         # electrical equipment is one of the utilities theme's own industries


# ---------- b. an investment trust goes where the theme's companies earn rent ----------
def test_b_trust_layer():
    from app.theme_engine.contracts import LayerDef
    layers = [LayerDef(id="towers", name="Tower infrastructure"), LayerDef(id="gear", name="Network equipment makers")]
    ctx = _ctx("Telecom", layers=layers, earns={"towers": "property", "gear": "making"})
    assert CL.trust_layer(Cand(symbol="DIGIFIBRE", name="Digital Fibre Infrastructure Trust"), ctx) == "towers"
    assert CL.trust_layer(Cand(symbol="X", name="Fibre Makers Ltd"), ctx) is None
    two = _ctx("Real estate", layers=layers, earns={"towers": "property", "gear": "property"})
    assert CL.trust_layer(Cand(symbol="R", name="Some Office REIT"), two) is None          # no single rent layer: as before
    d = _d("telecom")
    assert d["DIGIFIBRE"].counted() and d["DIGIFIBRE"].layer_id == "tower-infrastructure"


# ---------- c. a company's line ----------
def test_c_a_line_drops_a_run_in_heading_and_never_cuts_a_list():
    from app.theme_engine.narrative import blurbs as BL
    got = BL._sentences_ok("GTL Infrastructure Ltd provides passive telecom infrastructure sharing and energy management solutions Business",
                           "GTL Infrastructure", None, 300)
    assert got.endswith("energy management solutions.") and "Business" not in got
    assert BL._sentences_ok("Ather Energy runs the Electric Vehicle Business.", "Ather Energy", None, 300).endswith("Business.")  # its own word
    line = ("Bondada Engineering Limited provides engineering, procurement, and construction (EPC) services and operations and maintenance "
            "(O&M) services to companies operating in the telecom and solar energy industry")
    assert "procurement." not in BL.trimmed(line, 150, "Bondada Engineering")
    assert BL.trimmed("AU Small Finance Bank provides a range of banking and financial services, including deposits, loans and more to the "
                      "unbanked and underbanked customers across the country in many states of India", 80, "AU Small Finance Bank") == \
        "AU Small Finance Bank provides a range of banking and financial services."


# ---------- d. a group's band stays with its group ----------
def test_d_a_split_table_never_ends_a_part_on_a_band_and_repeats_it_on_a_part_inside_a_group():
    from app.theme_engine.layout.paginate import LayoutBlock, SectionSpec, compose, paginate
    from app.theme_engine.layout.table import TableSpec
    ended = repeated = 0
    for g in range(5, 14):
        rows, bands = [], []
        for i in range(90):
            band = i % g == 0
            rows.append([f"Group {i}" if band else f"Company {i}", "" if band else f"₹{i},000 cr", "" if band else f"{i}.0%"])
            bands.append(band)
        t = TableSpec(["Company", "Revenue", "Margin"], rows, [False, True, True], bands=bands)
        pg = paginate([SectionSpec("s", "S", "S", [LayoutBlock(id="t", kind="table", table=t, priority=2, min_h=1.0)])])
        parts = [(p, pl) for p in pg.pages for pl in p.placements if pl.block == "t" and pl.part]
        assert len(parts) >= 2, g
        for p, pl in parts:
            a, e = pl.part
            ended += bool(e < len(rows) and t.band(e - 1))
            repeated += pl.banded
        compose(pg)                                     # draws with the repeated bands
    assert ended == 0 and repeated > 0
