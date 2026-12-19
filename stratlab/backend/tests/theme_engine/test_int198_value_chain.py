"""int198: a company of another lens family that a supplier, equipment or value-chain layer places (or an EPC contractor of the theme's
plant, by its own words) is an adjacent participant, listed with its layer and in no total, never excluded (lens200 left out Garden
Reach, PACCAR, Lloyds Engineering and KEC by tel182's family rule). Every other company of another family stays excluded."""
from app.theme_engine.contracts import LayerDef
from app.theme_engine.universe import classify as CL
from app.theme_engine.universe.candidates import Cand


def _ctx(theme, layers):
    return CL.Ctx(region="IN", theme=theme, theme_id=theme.lower(), layers=list(layers), phrases=[], home=CL.home_families(theme, ()))


OIL = [LayerDef(id="ofs", name="Oilfield services and equipment makers"), LayerDef(id="lng", name="LNG import and gas transmission")]
PORTS = [LayerDef(id="ship", name="Shipbuilding and repair"), LayerDef(id="ports", name="Port and terminal operators")]
RAIL = [LayerDef(id="eqp", name="Rail and truck equipment makers"), LayerDef(id="ltl", name="LTL and freight transportation carriers")]


def test_a_supplier_or_equipment_layer_keeps_its_member_adjacent():
    ctx = _ctx("Oil and gas", OIL)
    lloyds = Cand(symbol="LLOYDSENGG", name="Lloyds Engineering Works Ltd",
                  about="Lloyds Steels Industries is primarily engaged in the design, manufacturing and commissioning of heavy equipment, "
                        "machinery and systems for the hydrocarbon sector, oil and gas, steel plants and power plants.")
    assert "Oilfield services and equipment makers" in CL.value_chain_supplier(lloyds, ctx, "ofs")
    grse = Cand(symbol="GRSE", name="Garden Reach Shipbuilders & Engineers Ltd",
                about="Garden Reach Shipbuilders & Engineers Ltd is a premier shipbuilding company in India, catering to the shipbuilding "
                      "requirements of the Indian Navy and the Indian Coast Guard.")
    assert CL.value_chain_supplier(grse, _ctx("Ports and shipping", PORTS), "ship")
    pcar = Cand(symbol="PCAR", name="PACCAR Inc", about="The Truck segment includes the design, manufacture and distribution of commercial trucks.")
    assert CL.value_chain_supplier(pcar, _ctx("Railroads and trucking", RAIL), "eqp")


def test_an_epc_contractor_is_kept_by_its_own_words_in_any_layer():
    kec = Cand(symbol="KEC", name="KEC International Ltd",
               about="KEC International is a global infrastructure EPC major. It has presence in the verticals of Power Transmission and "
                     "Distribution, Railways, Civil, Urban Infrastructure, Solar, Oil & Gas Pipelines, and Cables.")
    got = CL.value_chain_supplier(kec, _ctx("Oil and gas", OIL), "lng")
    assert got and "EPC" in got


def test_every_other_company_of_another_family_is_not_kept():
    ctx = _ctx("Logistics", PORTS)
    mm = Cand(symbol="M&M", name="Mahindra & Mahindra Ltd",
              about="Mahindra & Mahindra Ltd is one of the most diversified automobile company in India with presence across 2-wheelers, "
                    "3-wheelers, PVs, CVs, tractors & earthmovers. It also has presence across financial services and logistics.")
    assert CL.value_chain_supplier(mm, ctx, "ports") is None                    # an operators' layer is no supplier's
    ntpc = Cand(symbol="NTPC", name="NTPC Ltd", about="NTPC is primarily involved in generation and sale of bulk power to State power utilities.")
    assert CL.value_chain_supplier(ntpc, _ctx("Oil and gas", OIL), "lng") is None
    assert CL.value_chain_supplier(ntpc, _ctx("Oil and gas", OIL), None) is None        # no layer places it: nothing to list it with
    # a layer of the theme's own work done for hire is no supplier's layer (The GEO Group in Homebuilders' contractors)
    geo = Cand(symbol="GEO", name="The GEO Group Inc", about="The GEO Group specialises in secure facilities, processing centers and reentry centers.")
    hb = _ctx("Homebuilders", [LayerDef(id="con", name="Specialty and commercial construction contractors")])
    assert CL.value_chain_supplier(geo, hb, "con") is None


def test_the_golden_telecom_lists_its_power_equipment_makers_adjacent_and_counts_none():
    from tests.theme_engine.test_tel182_families import _d
    d = _d("telecom")
    for s in ("EXICOM", "SKIPPER"):
        assert d[s].role == "adjacent" and d[s].layer_id and not d[s].counted(), (s, d[s].role)
        assert any("a layer that supplies the theme's businesses" in r for r in d[s].reasons), d[s].reasons
