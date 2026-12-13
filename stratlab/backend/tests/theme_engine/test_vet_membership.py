"""vet lane (13 Dec 2026): the theme's map vetted before its layers count (universe/vet.py), and the members the coordinator named.

- a layer of another business than the theme's is adjacent, with the evidence: FMCG's supermarket chains, hotels and agri-processing
  (commodity processors beside a branded-goods theme), Software's IT services, outsourcing, education and media layers;
- a layer whose kind word only qualifies the theme's own way of earning stays the theme's (REITs' retail and hotel landlords), as does one
  named for the theme's product, one its definition names, and one its companies' own words call the theme's;
- a branded maker the map put among the commodity processors moves to the core layer its own words name (Marico);
- NVIDIA ("hardware, systems, software, algorithms, ...") and Centrum Capital ("banking through Unity Small Finance Bank") are not members;
- ADP stays in its map layer: "Data" of its official industry only qualifies it."""
from __future__ import annotations

import functools

from app.theme_engine.universe import classify as CL
from app.theme_engine.universe import text as T


@functools.lru_cache(maxsize=None)
def _gold(slug):
    from app.theme_engine import universe as U
    from tools import golden as G
    d = G.inputs(slug)
    return U.build(d["region"], d["theme"], d["map"], G.GoldenSource(d))


def _d(slug):
    return {x.symbol: x for x in _gold(slug).membership.decisions}


def _layer(slug, sym):
    b = _gold(slug)
    lid = _d(slug)[sym].layer_id
    return next((x.name for x in b.membership.layers if x.id == lid), None)


def _role(slug, name):
    return next(x.role for x in _gold(slug).membership.layers if x.name == name)


# ---------- 1. layers of another business ----------
def test_fmcg_retail_hotels_and_commodity_processing_are_adjacent_with_evidence():
    b = _gold("fmcg")
    vetted = b.layers_how["vetted"]
    for name, kind in (("Value retail supermarket chains", "retailers"), ("Hotels and resorts and education", "hotels"),
                       ("Agri-processing, edible oil and rice", "commodity processors")):
        assert _role("fmcg", name) == "adjacent", name
        ev = next(v for v in vetted.values() if v["layer"] == name)
        assert ev["adjacent"] and ev["kind"].startswith(kind) and ev["rule"] and "companies" in ev, name
    d = _d("fmcg")
    for s in ("DMART", "VMM", "AWL", "IMAGICAA"):
        assert d[s].role == "adjacent" and not d[s].counted(), s
        assert any("not the theme's own business" in r for r in d[s].reasons), s
    for name in ("Branded packaged foods manufacturing (larger)", "Branded home, personal care and FMCG", "Contract manufacturing",
                 "Cigarette and tobacco manufacturers"):
        assert _role("fmcg", name) == "core", name


def test_fmcgs_largest_parts_are_led_by_its_brands():
    from tools import golden as G
    rows = G.inputs("fmcg").get("index_rows") or {}
    b, d = _gold("fmcg"), _d("fmcg")
    rev = {}
    for x in b.membership.layers:
        rev[x.name] = sum(float((rows.get(s) or {}).get("sales") or 0) for s, y in d.items() if y.layer_id == x.id and y.counted())
    top2 = sorted(rev, key=lambda k: -rev[k])[:2]
    assert set(top2) == {"Branded home, personal care and FMCG", "Branded packaged foods manufacturing (larger)"}
    lead = {}
    for s, y in d.items():
        if y.counted() and y.role == "core":
            k = _layer("fmcg", s)
            if k in top2 and float((rows.get(s) or {}).get("sales") or 0) > lead.get(k, ("", 0))[1]:
                lead[k] = (s, float(rows[s]["sales"]))
    assert {lead[k][0] for k in top2} == {"HINDUNILVR", "NESTLEIND"}


def test_a_branded_maker_among_the_commodity_processors_moves_to_its_own_layer():
    m = _d("fmcg")["MARICO"]
    assert m.counted() and _layer("fmcg", "MARICO") == "Branded home, personal care and FMCG"
    # a retailer's words naming the theme's goods never move it: DMart's "Foods, Non-Foods (FMCG)" makes no maker of it
    assert _layer("fmcg", "DMART") == "Value retail supermarket chains"


def test_a_sugar_maker_is_not_of_fmcg():
    e = _d("fmcg")["EIDPARRY"]                 # "EID Parry is engaged in Sugar, Nutraceuticals and ethanol production"
    assert not e.counted() and any("sugar and ethanol" in r for r in e.reasons)


def test_softwares_services_education_and_media_layers_are_adjacent():
    for name in ("IT services and government contractors", "Business process outsourcing", "Education and courses", "Media and content"):
        assert _role("us-software", name) == "adjacent", name
    d = _d("us-software")
    for s in ("CTSH", "LDOS", "CACI"):         # truth.yaml: adjacent
        assert d[s].role == "adjacent" and _layer("us-software", s) == "IT services and government contractors", s


def test_a_layer_whose_kind_word_qualifies_the_themes_own_work_stays_core():
    for slug, name in (("us-reits", "Retail and net lease landlords"), ("us-reits", "Hotel and leisure property owners"),
                       ("telecom", "Telecom infrastructure services and EPC"), ("capital-goods", "Engineering and construction contracts"),
                       ("textiles", "Spinning mills and yarn makers"), ("utilities", "Engineering and construction contracts")):
        assert _role(slug, name) == "core", (slug, name)


def test_a_layer_the_themes_definition_names_stays_core():
    from app.intel import theme_data as D
    from app.theme_engine import universe as U
    from tests.synthetic_themes_r27 import THEMES
    from tests.test_theme1 import TODAY
    region, m, f, market = dict(THEMES)["real estate (IN)"]()
    assert "building contractors" in m["summary"]
    b = U.build(region, m["sector"], m, D.Sources(TODAY, facts=f.get, index_rows=lambda mk=market: mk))
    assert next(x for x in b.membership.layers if x.name == "Construction contractors").role == "core"


# ---------- 2. the members the coordinator named ----------
def test_nvidia_is_no_software_infrastructure_member():
    n = _d("us-software")["NVDA"]
    assert n.role == "adjacent" and not n.counted() and any("one item of a long list" in r for r in n.reasons)


def test_adp_stays_in_its_map_layer():
    assert _d("us-software")["ADP"].counted() and _layer("us-software", "ADP") == "Enterprise application subscriptions"
    assert CL.industry_heads("Services-Computer Processing & Data Preparation") == {"proces", "prepar"}
    assert CL.industry_heads("Pesticides & Agrochemicals") == {"pestic", "agroch"}
    # "Construction Vehicles" says no construction contracts: ACE stays with the machinery makers (truth.yaml)
    assert _layer("capital-goods", "ACE") == "Industrial machinery and engines makers (larger)"


def test_a_group_that_banks_through_a_subsidiary_is_no_small_finance_bank():
    c = _d("private-banks")["CENTRUM"]
    assert c.role == "adjacent" and not c.counted() and any("runs its business through" in r for r in c.reasons)
    t = "Centrum Capital is a diversified financial-services group operating across banking through Unity Small Finance Bank, investment"
    assert T.via_subsidiary(t, t.index("Finance Bank"))
    t2 = "Our business model is based on building recurring revenue through software subscriptions."
    assert not T.via_subsidiary(t2, t2.index("software"))


def test_a_long_list_is_told_from_a_few_businesses():
    nv = "NVIDIA has a platform strategy, bringing together hardware, systems, software, algorithms, libraries, AI models and services"
    assert T.long_list_item(nv, nv.index("software"))
    nb = "The Co. operates in three major segments - Project Management Consultancy, Engineering Procurement & Construction, and Real Estate"
    assert T.list_item(nb, nb.index("Real Estate")) and not T.long_list_item(nb, nb.index("Real Estate"))
    vt = "Vindhya Telelinks Ltd, an MP Birla Group company, manufactures telecom, railway, solar and specialty cables"
    assert not T.long_list_item(vt, vt.index("telecom"))


def test_an_acronym_the_theme_does_not_spell_stays_in_its_phrase():
    ph = T.product_phrases("IT services", ["IT infrastructure, cloud and systems integration", "Vehicle finance and small lending NBFCs"])
    ncc = "NCC Limited undertakes turnkey EPC contracts. The company offers end-to-end infrastructure solutions across roads"
    assert T.find_phrase(ncc, ph) is None or T.find_phrase(ncc, ph)[0]["said"] == "IT"
    it = "Dynacons provides IT infrastructure management services"
    assert T.find_phrase(it, ph)[0]["said"] in ("IT", "IT infrastructure")
    pb = "PB Fintech is an online platform for insurance and lending products"
    assert T.find_phrase(pb, ph) is None                 # "lending" alone is not "small lending NBFCs"
    assert T.find_phrase("a deposit-taking small lending NBFC in Kerala", ph)[0]["said"].endswith("lending NBFCs")


def test_a_far_industrys_company_needs_two_words_of_its_layers_work():
    d = _d("defence")["LT"]                    # an engineering conglomerate: "infrastructure" alone is no defence layer's work
    assert not d.counted() or d.role == "conglomerate_segment"
    assert not _d("nbfcs")["POLICYBZR"].counted()       # an insurance and loans marketplace, no lender


def test_goods_made_for_the_themes_makers_are_a_suppliers():
    m = _d("fmcg")["MOLDTKPAC"]                # "injection-molded containers for lubes, paints, food and other products"
    assert m.role == "supplier" and not m.counted() and any("only as what its goods are for" in r for r in m.reasons)
    assert CL._blank_name("Mold-Tek Packaging is engaged in packaging", "Mold-Tek Packaging Ltd").startswith(" " * 18)
