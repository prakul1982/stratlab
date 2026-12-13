"""r3m (membership quality, M11 on the golden set): rules that hold for every theme, proven on the golden captures.

1. a company whose own first business sentence states a principal business of another kind than the theme's (v1's reviewed kinds,
   theme_data.PRINCIPAL_KINDS, and stage A's own in rules.json "kinds") is not of the theme, whatever placed it: a cable maker in Air
   conditioners, a paper trader, a consumer goods maker, a packaging maker and a plant engineer in Hospitals, a maker of bio-based chemicals
   and ethanol in FMCG; the same kind stays where the theme's name homes it (cables in Utilities)."""
from __future__ import annotations

from functools import lru_cache

from app.theme_engine.universe import build as U
from app.theme_engine.universe import candidates as CA
from tests.theme_engine import r1a_fixtures as F
from tools import golden


@lru_cache(maxsize=None)
def _gold(slug: str):
    data = golden.inputs(slug)
    return U(data["region"], data["theme"], data["map"], golden.GoldenSource(data))


def _d(slug: str) -> dict:
    return {d.symbol: d for d in _gold(slug).membership.decisions}


def _layer(slug: str, sym: str) -> str | None:
    b = _gold(slug)
    d = _d(slug)[sym]
    return next((x.name for x in b.membership.layers if x.id == d.layer_id), None)


# ---------- 1. another principal kind than the theme's ----------
def test_a_company_whose_own_first_sentence_states_another_kind_is_not_of_the_theme():
    for slug, sym, kind in (("hospitals", "DECCAN", "fast-moving consumer products"), ("hospitals", "BANDARAM", "paper and paperboard"),
                            ("hospitals", "BI", "packaging"), ("hospitals", "FABTECH", "process plant engineering"),
                            ("air-conditioners", "POLYCAB", "cables and wires"),
                            ("fmcg", "GODAVARIB", "chemicals and fuels")):          # stage A's own kind (rules.json "kinds")
        d = _d(slug)[sym]
        assert d.role in ("excluded", "supplier") and not d.counted() and d.layer_id is None, (slug, sym, d.role)
        assert any(f"a principal business of {kind}" in r for r in d.reasons), (slug, sym, d.reasons)


def test_a_kind_the_themes_name_homes_stays_in_the_theme():
    d = _d("utilities")
    for s in ("POLYCAB", "KEI"):                 # cable makers in Utilities: adjacent, listed in their layer, as before
        assert d[s].role == "adjacent" and _layer("utilities", s) == "Cable and wire makers", s
        assert not any("another kind than the theme's" in r for r in d[s].reasons), s
    assert _d("hospitals")["APOLLOHOSP"].counted()


# ---------- 2. a retailer of the theme's product is a customer ----------
def test_a_retailer_of_the_themes_product_is_a_customer():
    d = _d("air-conditioners")
    for s in ("EMIL", "AVL"):                    # consumer electronics retailers that sell ACs
        assert d[s].role == "customer" and not d[s].counted(), s
        assert any("a customer of the theme's makers" in r for r in d[s].reasons), s
    f = _d("fmcg")
    # (changed on purpose, vet, 13 Dec 2026: the coordinator's map vetting: FMCG's supermarket chains retail the theme's goods, another
    # business than making them; the layer is adjacent and its chains listed with it, in no total)
    for s in ("DMART", "VMM"):
        assert f[s].role == "adjacent" and not f[s].counted() and _layer("fmcg", s) == "Value retail supermarket chains", s


# ---------- 3. the layer's work, said in a company's own words ----------
def test_doing_words_and_prose_are_no_layers_work():
    ac = _d("air-conditioners")["HAVELLS"]       # "a leading Fast Moving Electrical Goods (FMEG) Company and a major ... manufacturer"
    assert not ac.counted() and not any("that layer's work (“manufacturer”)" in r for r in ac.reasons)
    for slug, sym in (("fmcg", "GALAXYSURF"), ("chemicals-india", "ANTHEM")):
        assert not _d(slug)[sym].counted(), (slug, sym)
    assert _d("textiles")["MANYAVAR"].counted()   # "a diverse portfolio of brands": its layer's work, after "market" is passed over


def test_a_map_placement_the_curated_list_names_stands_without_words():
    d = _d("us-semiconductors")["ASML"]          # its stored words are of its board, not its business
    assert d.role == "adjacent" and _layer("us-semiconductors", "ASML") == "Chip equipment and subsystem suppliers"
    assert any("the theme's curated list names it" in r for r in d.reasons) and any("based abroad" in r for r in d.reasons)


# ---------- 4. the map's companies v1's check left out ----------
def test_a_company_the_maps_check_left_out_is_decided_on_its_own_words():
    b = _gold("air-conditioners")
    pg = _d("air-conditioners")["PGEL"]          # dropped by v1's check as "the flagship company of PG Group"
    assert "map" in b.candidates["PGEL"].sources and pg.counted()
    assert any(e.kind == "description_quote" and "Original Design Manufacturing" in e.text for e in pg.evidence)
    for s in ("CROMPTON", "RAJESHEXPO"):         # named for a layer the map no longer has, their words never name ACs
        assert _d("air-conditioners")[s].role == "excluded", s


# ---------- 5. an unplaced company's layer by the work its own words say ----------
def test_an_unplaced_company_goes_where_two_words_of_its_own_say_one_layers_work():
    assert _layer("indian-pharma", "JUBLPHARMA") == "Contract research and manufacturing services"   # "contract research and development"
    assert _layer("indian-pharma", "MANGALAM") == "Active ingredient and intermediate makers"        # "Active Pharmaceutical Ingredients"
    # one word is not enough: a claims administrator's "health" never makes it a health insurer, nor "Data-Tech" a data-centre operator
    assert _layer("insurance", "MEDIASSIST") == "Distribution and aggregation"
    assert _layer("it-services", "UNIFIED") != "Data centres, hosting and networks"


# ---------- 6. a conglomerate in an adjacent layer ----------
def test_a_conglomerate_in_an_adjacent_layer_is_listed_as_one_in_no_total():
    d = _d("utilities")["SIEMENS"]
    assert d.role == "conglomerate_segment" and d.confidence == "low" and not d.counted()
    assert _layer("utilities", "SIEMENS") == "Power equipment and transformer makers (larger)"
    assert any("a layer adjacent to the theme" in r for r in d.reasons)
    assert any(g.symbol == "SIEMENS" and g.gap == "no_segments" for g in _gold("utilities").membership.data_gaps)


# ---------- 7. an acronym's spelled-out words, and a layer's own phrase ----------
def test_an_acronym_after_its_words_is_no_list_and_a_layers_own_phrase_places_the_company():
    from app.theme_engine.universe import text as T
    t = "Bondada Engineering Limited provides engineering, procurement, and construction (EPC) services and O&M services"
    assert not T.list_item(t, t.index("EPC"))
    t2 = "It makes fans, lights, pumps and air conditioners (AC)"
    assert T.list_item(t2, t2.index("AC)"))      # still the last item of a list
    d = _d("telecom")["BONDADA"]
    assert d.counted() and _layer("telecom", "BONDADA") == "Telecom infrastructure services and EPC"
    assert _layer("it-services", "IDREAM") != "IT infrastructure, cloud and systems integration"           # "Film Infrastructure"


# ---------- 8. a map layer of other work in a map-only theme ----------
AUTO = "Precision auto and engineered components makers"


def _ac_with_auto_parts(by="words"):
    w = F.ac()
    autos = [F._co(f"AUTO{i}", f"Auto Parts {i} Ltd", "Auto Components & Equipments",
                   f"Auto Parts {i} Ltd manufactures forged and machined engine parts, transmission and suspension components for automobile "
                   "makers.", 900 + i, 4000 + i) for i in range(4)]
    m = dict(w.m)
    m["value_chain"] = list(m["value_chain"]) + [{"layer": AUTO, "description": "They make forged, machined and engineered parts.",
                                                  "companies": [F._c(c["symbol"], c["name"], c["about"][:160], c["industry"], verified=False)
                                                                for c in autos]}]
    m["placements"] = {**m["placements"], "industries": ["Auto Components & Equipments"], "industries_by": by}
    return F.World(list(w.companies.values()) + autos, m)


def test_a_words_pick_is_read_again_and_an_auto_parts_layer_is_no_layer_of_an_ac_theme():
    w = _ac_with_auto_parts()
    assert CA.theme_industries("IN", F.AC, w.m, w.rows) == ([], "words")          # "components" alone picks no industry now
    assert CA.theme_industries("IN", F.AC, {**w.m, "placements": {**w.m["placements"], "industries_by": "ai"}}, w.rows)[0] \
        == ["Auto Components & Equipments"]                                       # the AI's own pick stands
    b = U("IN", F.AC, w.m, w.src(), **w.readers())
    d = {x.symbol: x for x in b.membership.decisions}
    assert AUTO not in {x.name for x in b.membership.layers} and set(b.layers_how["unsaid"]) == {"precision-auto-and-engineered-components-makers"}
    for i in range(4):
        x = d[f"AUTO{i}"]
        assert not x.counted() and x.role != "core", (x.symbol, x.role)
        assert any("named for other work than the theme's" in r for r in x.reasons), x.reasons
    assert d["VOLTAS"].counted() and d["AMBER"].counted()


def test_a_layer_of_other_work_stays_where_the_theme_has_an_official_industry():
    w = _ac_with_auto_parts(by="ai")              # the AI picked the auto industry: the industry is the theme's evidence, the layer stays
    b = U("IN", F.AC, w.m, w.src(), **w.readers())
    assert AUTO in {x.name for x in b.membership.layers} and not b.layers_how.get("unsaid")


# ---------- 9. a cut layer name ----------
def test_a_cut_layer_name_never_ends_in_a_joining_word():
    from app.theme_engine.contracts import LayerDef
    from app.theme_engine.universe import layers as LA
    x = LayerDef(id="h", name="Hotels and resorts and education and courses", order=0)
    out, _exp, done = LA.rule_repair([x], {"h": ["A", "B", "C"]}, "FMCG", merge_small=False)
    assert out[0].name == "Hotels and resorts and education" and any("cut to" in d for d in done)
    assert "Hotels and resorts and education" in {y.name for y in _gold("fmcg").membership.layers}


# ---------- 10. an adjacent kind stays in its adjacent layer ----------
def test_a_tea_grower_stays_in_the_adjacent_farming_layer():
    for s in ("MCLEODRUSS", "GOODRICKE", "DTIL", "ROSSELLIND", "NEAGI"):
        d = _d("fmcg")[s]
        assert d.role == "adjacent" and not d.counted() and _layer("fmcg", s) == "Farming and plantations", s
    u = _d("utilities")                           # a power producer the map put with the equipment makers still moves to a core layer
    assert u["NAVA"].counted() and _layer("utilities", "NAVA") == "Thermal and hydro generation"
