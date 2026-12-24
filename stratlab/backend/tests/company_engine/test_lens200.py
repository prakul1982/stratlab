"""lens200 (the owner: "the industry specific measures should be there obviously"): sweep198 found 21 of its 241 sampled companies with no
lens family, because no lens existed for their industry: oil and gas and refiners, ports, logistics, exchanges and brokers, asset managers,
retail and e-commerce, film exhibition. Each now has a lens file (theme_engine/lens/lenses), mapped in the company engine (industries.json,
the lens names on a theme layer) and the theme engine alike (lens/library.family_for), with:
- the measures an analyst of the industry reads first, each with its definition, unit, period and plausible range, read only as the company
  states them (document reads and the collector's read of its latest presentation: kpi_catalog, intel/kpi_collect), else "not stored yet"
  or "not disclosed", never a figure made up;
- figures worked out from the filed accounts (source kind "accounts": EBITDA margin, debt over EBITDA, asset turns, inventory and debtor
  days, ROCE, ROE, net margin, revenue growth), shown on the industry page, so every company of these industries shows several real figures.
The companies are the sweep's own captures of production's stored inputs (tests/company_engine/lens200_inputs, read-only, offline)."""
from __future__ import annotations

import copy
import pathlib

import pytest

from app.company_engine import family as F
from app.company_engine import us_family
from app.company_engine import serve
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.intel import kpi_collect as C
from app.theme_engine.contracts import LayerDef
from app.theme_engine.figures import kpi_catalog as K
from app.theme_engine.figures import sector_reads
from app.theme_engine.lens import library as L
from tools import company_capture as CC

BUILT_AT = "2026-12-19T05:30:00+00:00"
ROOT = pathlib.Path(__file__).with_name("lens200_inputs")
NEW = ("oil_gas", "ports", "logistics", "capital_markets", "asset_managers", "retail", "cinemas")


def capture(slug: str) -> dict:
    return CC.load(slug, root=ROOT)


def model(slug: str, inp: dict | None = None):
    return MB.build(inp or capture(slug), BUILT_AT, MB.Readers())


def kpis(m) -> dict:
    return {k.id: k for k in m.lens.kpis}


# ---------- the lens files ----------
@pytest.mark.parametrize("fam,want", [
    ("oil_gas", {"grm", "throughput", "capacity_util", "production", "realisation", "sales_volume", "gas_volume", "ebitda",
                 "debt_ebitda", "inventory_days"}),
    ("ports", {"cargo_volume", "container_volume", "realisation", "capacity_util", "capacity", "market_share", "ebitda", "asset_turns"}),
    ("logistics", {"shipments", "tonnage", "container_volume", "revenue_per_shipment", "realisation_teu", "volume_growth", "ebitda",
                   "asset_turns"}),
    ("capital_markets", {"adtv", "market_share", "active_clients", "accounts", "revenue_per_client", "cost_income", "ebitda"}),
    ("asset_managers", {"aum", "equity_share", "market_share", "aum_yield", "sip_flows", "opex_aum", "ebitda"}),
    ("retail", {"stores", "retail_area", "revenue_sqft", "sssg", "gmv", "take_rate", "inventory_days", "asset_turns", "ebitda"}),
    ("cinemas", {"screens", "footfalls", "atp", "sph", "occupancy", "ebitda", "asset_turns"}),
])
def test_each_new_lens_reads_the_measures_an_analyst_of_its_industry_reads_first(fam, want):
    sp = L.get(fam)
    assert sp is not None and want <= {k.id for k in sp.kpis if k.core}, want - {k.id for k in sp.kpis}
    for k in sp.kpis:
        assert k.definition and k.unit in L.UNIT_KIND and k.period in L.PERIODS
        assert k.range is not None or k.source_kind == "page", (fam, k.id)          # every measure but a valuation multiple has its range
    worked = [k for k in sp.kpis if k.source_kind == "accounts"]
    assert len(worked) >= 4 and all(f.bucket in ("figures", "working_capital", "us") for k in worked for f in k.figure)
    assert L.company_problems(L.load_raw()[f"{fam}.json"].get("company"), fam) == []


def test_the_accounts_source_is_a_known_kind_and_the_barrel_a_known_unit():
    assert L.SOURCE_KINDS["accounts"] == "Worked out from the filed accounts"
    assert L.UNIT_KIND["$ a barrel"] == "num"
    from app.theme_engine.docs import fmt
    assert fmt.show(9.84, fmt.kind_of("grm", "median", "$ a barrel")) == "9.8"


# ---------- the family ----------
@pytest.mark.parametrize("slug,fam,kind", [
    ("reliance", "oil_gas", "theme_layer"), ("ongc", "oil_gas", "theme_layer"), ("bpcl", "oil_gas", "theme_layer"),
    ("xom", "oil_majors", "industry"), ("adaniports", "ports", "theme_layer"), ("delhivery", "logistics", "theme_layer"),
    ("concor", "logistics", "theme_layer"), ("bse", "capital_markets", "theme_layer"), ("angelone", "capital_markets", "theme_layer"),
    ("mcx", "capital_markets", "theme_layer"), ("cdsl", "capital_markets", "theme_layer"), ("hdfcamc", "asset_managers", "theme_layer"),
    ("dmart", "retail", "industry"), ("trent", "retail", "industry"), ("nykaa", "retail", "industry"), ("eternal", "retail", "industry"),
    ("pvrinox", "cinemas", "theme_layer"),
])
def test_the_sampled_companies_with_no_lens_are_placed_in_their_industry_s_family(slug, fam, kind):
    fp = F.pick(capture(slug))
    assert fp.family == fam and fp.evidence[0].kind == kind
    # (changed on purpose, R211: a US company is placed by its SEC industry, never by a theme's layer: ExxonMobil among the oil majors)
    ind = F.by_industry(F.industry_path(capture(slug)), *(("US", us_family.words_of(capture(slug))) if slug == "xom" else ()))
    if slug == "pvrinox":
        # "Film Production, Distribution & Exhibition" also files producers and distributors: the cinema chain is placed by its theme layer
        assert ind is None
    else:
        assert ind[0] == fam                                                  # the industry alone says the same (industries.json)


def test_industries_json_names_only_lens_families():
    assert F.problems() == []
    assert F.related("ports", "logistics") and F.related("capital_markets", "asset_managers") and not F.related("retail", "logistics")


# ---------- the company's industry measures ----------
def _shown_and_named(slug: str):
    m = model(slug)
    ks = kpis(m)
    shown = {i: k.values[0].value for i, k in ks.items() if k.status == "populated"}
    return m, ks, shown


def test_oil_and_gas_shows_its_worked_out_figures_and_names_the_refiners_measures_not_stored():
    m, ks, shown = _shown_and_named("bpcl")
    assert m.header.family == "oil_gas"
    assert shown["ebitda"] == 9.1 and shown["debt_ebitda"] == 1.3 and shown["inventory_days"] == 51.0 and shown["roce"] == 25.6
    for i in ("grm", "throughput", "production", "realisation", "sales_volume", "gas_volume"):          # never a figure no stored source states
        k = ks[i]
        assert k.status == "not_disclosed" and k.gap == "not_read_yet" and k.values[0].value is None
        assert k.values[0].flags[0].startswith("not stored yet")
    _, ks, shown = _shown_and_named("reliance")                                            # its document read stored, its GRM not in it
    # (changed on purpose, depth210: that read never asked its presentation for the refining margin, so it is not stored yet)
    assert shown["ebitda"] == 17.0 and ks["grm"].gap == "not_read_yet" and ks["grm"].values[0].value is None


def test_ports_show_margin_leverage_and_asset_turns_each_over_its_years():
    m, ks, shown = _shown_and_named("adaniports")
    assert m.header.family == "ports" and not m.header.diversified
    assert shown["ebitda"] == 59.0 and shown["debt_ebitda"] == 2.8 and shown["roce"] == 14.1
    assert shown["asset_turns"] == pytest.approx(38736.0 / 131652.0, abs=1e-3)          # the year's revenue over its net block
    hist = ks["asset_turns"].history
    assert len(hist) == 5 and hist[-1].period.label == "Mar 2026" and hist[0].value == pytest.approx(0.2737, abs=1e-4)
    assert ks["cargo_volume"].status == "not_disclosed" and ks["cargo_volume"].values[0].value is None


def test_logistics_exchanges_asset_managers_retail_and_cinemas_each_show_several_real_figures():
    # (changed on purpose, rel225: return on equity is worked out one way everywhere, the profit over the two year-ends' average equity: BSE's 2,487 over
    # the average of 4,424 and 6,673 is 44.8%, not the source's own 46.0%)
    for slug, fam, want in (("delhivery", "logistics", {"ebitda": 6.1, "receivable_days": 48.0, "sales_1y": 17.6}),
                            ("concor", "logistics", {}),
                            ("bse", "capital_markets", {"ebitda": 67.9, "net_margin": 48.5, "roe": 44.8, "sales_1y": 59.5}),
                            ("hdfcamc", "asset_managers", {"ebitda": 82.1, "net_margin": 61.9, "roe": 32.9, "sales_1y": 13.9}),
                            ("dmart", "retail", {"inventory_days": 37.0, "ebitda": 7.5, "sales_1y": 15.9}),
                            ("nykaa", "retail", {"inventory_days": 109.0}),
                            ("pvrinox", "cinemas", {"ebitda": 31.5, "debt_ebitda": 3.2, "sales_1y": 16.6})):
        m, ks, shown = _shown_and_named(slug)
        assert m.header.family == fam, slug
        assert sum(1 for i in shown if ks[i].source_kind == "accounts") >= 4, (slug, shown)
        assert {i: shown.get(i) for i in want} == want, slug
        assert all(k.values[0].value is None for k in ks.values() if k.status != "populated"), slug


def test_a_measure_the_company_states_in_its_document_read_is_read_with_its_period():
    inp = copy.deepcopy(capture("adaniports"))
    inp["business"] = {"read": {"business": {"measures": [
        {"name": "Cargo volumes handled", "value": "121.5 MMT", "period": "Q2 FY27", "quote": "Cargo volumes handled 121.5 MMT",
         "source": {"title": "Investor presentation", "at": "2026-11-05", "url": "https://example.invalid/p.pdf"}},
        {"name": "Container volumes", "value": "2.6 million TEUs", "period": "Q2 FY27", "quote": "Container volumes 2.6 million TEUs",
         "source": {"title": "Investor presentation", "at": "2026-11-05", "url": "https://example.invalid/p.pdf"}}]}}}
    ks = kpis(model("adaniports", inp))
    cargo, box = ks["cargo_volume"], ks["container_volume"]
    assert cargo.status == "populated" and cargo.values[0].value == 121.5 and cargo.values[0].period.end == "2026-09-30"
    assert box.values[0].value == 2.6
    # (changed on purpose, depth210: not in the stored read, which was never asked for it, so it is not stored yet)
    assert ks["realisation"].gap == "not_read_yet" and "looked for in the read of its own documents" in ks["realisation"].values[0].flags[0]


@pytest.mark.parametrize("slug", ["bpcl", "adaniports", "delhivery", "bse", "hdfcamc", "dmart", "pvrinox"])
def test_the_deck_draws_the_industry_page_with_its_figures_and_passes_its_gates(slug):
    inp = capture(slug)
    b = serve.build(inp["region"], inp["symbol"], built_at=BUILT_AT, inputs=inp, readers=MB.Readers())
    sec = next((s for s in b.spec.sections if s.kind == "lens"), None)
    assert sec is not None
    tiles = next(bl for bl in sec.blocks if bl.id == "lens_tiles").meta["tiles"]
    assert len(tiles) >= 4 and all(t["value"].get("ref", "").startswith("kpi:") for t in tiles[:4])     # real figures, each an id
    words = " ".join(str(x.get("text", "")) for bl in sec.blocks if bl.id == "lens_missing" for x in bl.rows[0]["spans"])
    # (changed on purpose, depth210: the owner's words for a reader, never "stored")
    assert "Not found in the documents read so far" in words or "Not disclosed" in words
    r = run.whole(b, b.spec)
    assert r.grade in ("A", "B") and not [f for f in r.findings if f.severity == "P0"], [(f.code, f.message) for f in r.findings][:5]


# ---------- the readers: each measure read only as the company states it ----------
def _doc(*ms):
    return {"measures": [{"name": n, "value": v, "period": p, "source": {"at": "2026-11-05", "url": "u"}} for n, v, p in ms]}


@pytest.mark.parametrize("fam,ms,want", [
    ("oil_gas", [("Gross refining margin", "US$ 9.8/bbl", "Q2 FY27"), ("Crude throughput", "18.2 MMT", "Q2 FY27"),
                 ("Benchmark Singapore GRM", "$ 6.1/bbl", "Q2 FY27"), ("Crude oil price realisation", "USD 68.4 per barrel", "Q2 FY27"),
                 ("Natural gas transmission volumes", "121.4 MMSCMD", "Q2 FY27")],
     {"grm": 9.8, "crude_throughput": 18.2, "crude_realisation": 68.4, "gas_volume": 121.4}),
    ("ports", [("Cargo handled", "121.5 MMT", "Q2 FY27"), ("Container volumes handled", "2.6 million TEUs", "Q2 FY27"),
               ("Revenue per tonne", "₹ 640", "Q2 FY27")], {"cargo_volume": 121.5, "container_volume": 2.6, "port_realisation": 640.0}),
    ("logistics", [("Express parcel shipments", "208 million", "Q2 FY27"), ("Revenue per TEU", "₹ 16,500", "Q2 FY27")],
     {"shipments": 208.0, "realisation_teu": 16500.0}),
    ("capital_markets", [("NSE active clients", "7.9 million", "Q2 FY27"), ("Demat accounts", "15.2 crore", "Sep 2026"),
                         ("ADTV", "₹ 4,20,000 crore", "Q2 FY27")], {"active_clients": 7.9, "accounts": 152.0, "adtv": 420000.0}),
    ("asset_managers", [("QAAUM", "₹ 8,05,000 crore", "Q2 FY27"), ("Equity share of AUM", "64.2%", "Q2 FY27"),
                        ("Monthly SIP flows", "₹ 3,900 crore", "Sep 2026")], {"amc_aum": 805000.0, "equity_share": 64.2, "sip_flows": 3900.0}),
    ("retail", [("Number of stores", "432", "Sep 2026"), ("Same-store sales growth", "8.1%", "Q2 FY27"), ("GMV", "₹ 4,120 crore", "Q2 FY27"),
                ("Take rate", "14.6%", "Q2 FY27")], {"stores": 432.0, "sssg": 8.1, "gmv": 4120.0, "retail_take_rate": 14.6}),
    ("cinemas", [("Footfalls", "38.6 million", "Q2 FY27"), ("Average ticket price", "₹ 265", "Q2 FY27"), ("Spend per head", "₹ 138", "Q2 FY27"),
                 ("Occupancy", "24.5%", "Q2 FY27"), ("Screens", "1,750", "Sep 2026")],
     {"footfalls": 38.6, "atp": 265.0, "sph": 138.0, "cinema_occupancy": 24.5, "screens": 1750.0}),
])
def test_each_industry_s_measures_are_read_from_the_company_s_own_words_and_unit(fam, ms, want):
    got = sector_reads.read_company(fam, "X", "IN", None, _doc(*ms))["ops"]
    assert {k: got[k].value for k in want} == want
    for k in K.for_family(fam):                                          # every measure of the family is present, a figure or why not
        fv = got.get(k.key) if k.bucket == "ops" else None
        assert fv is None or fv.value is not None or fv.flags[0].startswith(K.NOT_DISCLOSED)


def test_one_terminal_s_volume_is_never_read_as_the_company_s():
    """The in-logistic capture's ADANIPORTS business update: "CWIT handled highest ever monthly volume at 134,960 TEUs in Mar'26" (one
    terminal abroad) beside the company's own "Total cargo volume" of 50 MMT in Nov 2026."""
    row = {"metric": "Total cargo volume", "unit": "MMT", "span": "month", "period": "2026-11", "value": 50.0, "change_year": 22.0,
           "filed": "2026-12-02", "url": "u", "measures": [
               {"metric": "Total cargo volume", "unit": "MMT", "period": "2026-11", "value": 50.0, "own": True},
               {"metric": "Container volume at CWIT", "unit": "TEUs", "period": "2026-03", "value": 134960.0, "own": True}]}
    got = sector_reads.read_company("ports", "ADANIPORTS", "IN", row)["ops"]
    assert got["cargo_volume"].value == 50.0 and got["cargo_volume"].period.end == "2026-11-30"
    assert got["container_volume"].value is None


def test_a_margin_not_in_dollars_a_barrel_is_never_read_as_one():
    got = sector_reads.read_company("oil_gas", "X", "IN", None, _doc(("Gross refining margin", "Rs 650 crore", "Q2 FY27")))["ops"]
    assert got["grm"].value is None and got["grm"].flags[0].startswith(K.NOT_DISCLOSED)
    assert C.in_unit("usd_rate", 9.8, "US$/bbl", "GRM of US$ 9.8/bbl in Q2") == (9.8, "")
    assert C.in_unit("usd_rate", 650.0, "Rs crore", "GRM of Rs 650 crore")[0] is None
    assert C.in_unit("usd_rate", 9.8, "$", "GRM of $ 9.8 in the quarter")[1] == "a barrel is not written beside it"
    assert C.value_text("usd_rate", 9.8) == "$ 9.8"


def test_the_collector_asks_each_new_family_s_measures_core_first():
    for fam in NEW:
        asked = [it.key for it in C.items_for(fam)]
        reads = {f.key for k in L.get(fam).kpis if k.source_kind == "presentation" for f in k.figure}
        assert reads <= set(asked), (fam, reads - set(asked))


# ---------- the theme engine places the same industries' layers ----------
@pytest.mark.parametrize("layer,theme,definition,want", [
    ("Refining and petrochemicals", "Oil and gas", "", "oil_gas"),
    ("Exploration and production", "Oil and gas", "", "oil_gas"),
    ("LNG import and gas transmission", "Oil and gas", "", "oil_gas"),
    ("Integrated oil majors", "Oil and gas", "", "oil_gas"),
    # (changed on purpose, rel217: the power lens asks a gas distributor for megawatts and plant load; the oil and gas lens holds its gas volumes,
    # and its company page has read it so since Release 206)
    ("City gas distribution", "Oil and gas", "", "oil_gas"),
    ("Port and terminal operators", "Ports and shipping", "", "ports"),
    ("Port-linked rail and container logistics", "Ports and shipping", "", "logistics"),
    ("Shipbuilding and repair", "Ports and shipping", "", "capital_goods"),
    ("Road freight carriers", "Logistics", "", "logistics"),
    ("Class I railroads", "Railroads and trucking", "", "logistics"),
    ("Exchanges and commodity bourses", "Capital markets", "", "capital_markets"),
    ("Stock broking (larger)", "Capital markets", "", "capital_markets"),
    ("Asset management", "Capital markets", "", "asset_managers"),
    ("Online stock-holding retailers", "Consumer retail", "", "retail"),
    ("Value retail supermarket chains", "Consumer staples", "", "retail"),
    ("Cinema chains and training services", "Media and entertainment", "", "cinemas"),
    ("Spirits brand owning and bottling (larger)", "Alcoholic beverages",
     "This layer blends, bottles and markets whisky to state-licensed retailers.", ""),     # selling to retailers is not retailing
])
def test_a_theme_layer_of_these_industries_is_read_through_its_lens(layer, theme, definition, want):
    got, ev = L.family_for(LayerDef(id="x", name=layer, definition=definition), theme)
    assert got == want, (got, ev)
