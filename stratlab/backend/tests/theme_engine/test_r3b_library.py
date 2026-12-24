"""Release 3 builder B: the lens library's data and its reader interface (lens/library.py, lens/lenses/*.json).

- every lens file is whole (KPIs with definition, unit, direction, period, source kind and figure keys; a segment taxonomy), the families
  the rest of the engine names each have a lens, and the measures the plan names are in their family's lens;
- every word the documents print from the library is figure-free (C1 reads no stray number);
- the reader interface: a KPI is read from the FigureValue key its file names; a reader that writes that key makes the KPI disclosed, a
  value outside the range is held under check and left out of the median, and with no value the KPI is "not disclosed";
- each layer's family is placed by its name, builder A's family, the theme and its definition, with evidence; a veto puts a family out."""
import json

import pytest

from app.intel import metric_registry as registry
from app.theme_engine.contracts import CompanyFigures, FigureValue, LayerDef, Ops, Period, SourceRef
from app.theme_engine.docs import fmt
from app.theme_engine.docs.spec import numbers_in
from app.theme_engine.figures.sector_kpis import FAMILY_PROFILE
from app.theme_engine.lens import library as L
from app.theme_engine.universe.layers import RULES

LIB = L.load()


def test_every_lens_file_is_whole():
    raw = L.load_raw()
    assert [p for f, d in raw.items() for p in L.problems(d, f)] == []
    assert len(LIB) >= 22 and len(raw) == len(LIB)
    for fam, sp in LIB.items():
        assert len(sp.kpis) >= 6, fam
        assert len(sp.segments) >= 4, fam
        assert sum(1 for k in sp.kpis if any(f.bucket != "figures" for f in k.figure)) >= 2, f"{fam}: too few of the family's own measures"
        for k in sp.kpis:
            assert k.unit in L.UNIT_KIND and k.direction in L.DIRECTIONS and k.period in L.PERIODS and k.source_kind in L.SOURCE_KINDS
            assert k.figure and all(f.bucket in L.BUCKETS and f.key for f in k.figure)
    assert len({sp.precedence for sp in LIB.values()}) == len(LIB)


def test_every_family_the_engine_names_has_a_lens():
    named = {fam for fam, _ in RULES["families"]}                      # builder A's layer families
    assert named <= set(LIB), named - set(LIB)
    assert set(FAMILY_PROFILE.values()) <= {"airline", "hospital", "cement", "power", "payments", "hotel", "epc", "realty", "it"}
    from app.theme_engine.docs.sections.lens import FAMILY_NAMES
    assert set(FAMILY_NAMES) <= set(LIB)


@pytest.mark.parametrize("fam,kpis", [
    ("banks", {"casa", "nim", "gnpa"}), ("insurance", {"vnb_margin", "ape_growth", "combined_ratio"}),
    ("telecom", {"arpu", "subscribers"}), ("autos", {"unit_sales", "unit_sales_growth"}), ("cement", {"cem_ebitda_t"}),
    ("durables", {"volume_growth", "import_content", "ad_share"}), ("fmcg", {"volume_growth", "ad_share", "gross_margin"}),
    ("hospitals", {"arpob", "occupancy"}), ("it_services", {"deal_wins", "attrition"}), ("pharma", {"us_share", "india_share"}),
    ("power", {"cuf"}), ("reits", {"reit_occupancy", "ffo_share"}), ("semiconductors", {"gross_margin", "inventory_days"})])
def test_the_plan_s_measures_are_in_their_family_s_lens(fam, kpis):
    assert kpis <= {k.id for k in LIB[fam].kpis}


def test_the_lens_words_print_no_figure():
    for fam, sp in LIB.items():
        assert not numbers_in(sp.name), fam
        for k in sp.kpis:
            for t in (k.name, k.definition, k.unit):
                assert numbers_in(t) == [], (fam, k.id, t)
        for g in sp.segments:
            assert numbers_in(g.name) == [] and numbers_in(g.means) == [], (fam, g.id)


def test_the_units_print_as_the_formatter_reads_them():
    assert {u: k for u, k in L.UNIT_KIND.items() if u not in ("%", "x")} == fmt.LENS_UNIT_KIND
    assert fmt.show(1234.4, fmt.kind_of("arpob", "median", "₹ a day")) == "1,234"
    assert fmt.show(-3.25, fmt.kind_of("unit_sales_growth", "median", "% chg")) == "−3.3%"
    assert fmt.show(12.3, fmt.kind_of("casa", "median", "%")) == "12.3%"


def test_a_kpi_read_from_a_sector_reader_names_a_registry_figure():
    """KPIs the existing readers fill (filed sector figures, sector_ops) use the registry's ids; the new ones name the release 3 reader."""
    for fam, sp in LIB.items():
        for k in sp.kpis:
            if k.source_kind in ("sector_metrics", "sector_ops"):
                assert any(f.key in registry.BY_ID for f in k.figure), (fam, k.id)
            if not any(f.bucket == "figures" or f.key in registry.BY_ID for f in k.figure):
                assert k.reader, f"{fam}.{k.id}: no reader fills it"


def test_the_reader_interface_lists_what_each_reader_fills():
    r = L.readers()
    assert "ops:unit_sales" in r["auto_monthly_sales"] and "ops:arpu" in r["telecom_kpis"] and "ops:subscribers" in r["telecom_kpis"]
    assert {"lender:casa", "lender:nim"} <= set(r["bank_presentation"])
    assert {"insurer:vnb_margin", "insurer:ape_growth"} <= set(r["insurer_vnb_ape"])
    assert "ops:cem_ebitda_t" in r["cement_ebitda_t"] and "working_capital:inventory_days" in r["ratios_table"]
    assert {"ops:volume_growth", "ops:ad_share", "ops:import_content"} <= set(r["fmcg_durables_kpis"])
    rows = L.interface()
    assert len(rows) == sum(len(sp.kpis) for sp in LIB.values())
    assert {"family", "kpi", "figure", "reader"} <= set(rows[0])
    json.dumps(rows)


def fv(key, v, unit="%", state="ok"):
    return FigureValue(key=key, value=v, unit=unit, state=state, period=Period(label="Sep 2026"), source=SourceRef(kind="presentation"))


def test_a_kpi_is_read_from_the_key_a_reader_writes():
    arpu = LIB["telecom"].kpi("arpu")
    cf = CompanyFigures(symbol="X")
    assert L.figure_of(cf, arpu) is None
    cf = cf.model_copy(update={"ops": Ops(profile=None, family="telecom", kpis={"arpu": fv("arpu", 210.0, "₹ a month")})})
    assert L.figure_of(cf, arpu).value == 210.0
    inv = LIB["semiconductors"].kpi("inventory_days")               # read from the US filing, else from the Ratios table
    us = CompanyFigures(symbol="U", us={"inventory_days": fv("inventory_days", 90.0, "days")})
    wc = CompanyFigures(symbol="W", working_capital={"inventory_days": fv("inventory_days", 70.0, "days")})
    assert (L.figure_of(us, inv).value, L.figure_of(wc, inv).value) == (90.0, 70.0)


def test_a_value_outside_the_kpi_range_is_held_under_check():
    k = LIB["hospitals"].kpi("arpob")
    assert L.in_range(k, fv("arpob", 60000.0, "₹ a day")).state == "ok"
    bad = L.in_range(k, fv("arpob", 29.0, "₹ a day"))
    assert bad.state == "check" and not bad.usable() and bad.flags[-1].startswith("F7")


def L_(name, family="", definition=""):
    return LayerDef(id=name.lower().replace(" ", "-"), name=name, family=family, definition=definition)


@pytest.mark.parametrize("name,family,theme,want", [
    ("Passenger and utility vehicle makers", "power", "Automotive", "autos"),
    ("Tyre manufacturers", "", "Automotive", "auto_components"),
    ("Mobile and broadband operators", "power", "Telecom", "telecom"),
    ("Chlor-alkali and soda ash producers", "power", "Chemicals (India)", "chemicals"),
    ("Infrastructure and power-sector financiers", "power", "Non-bank lenders", "nbfc"),
    ("Towers, data centres and niche property owners", "telecom", "Real estate investment trusts", "reits"),
    ("Analog and power integrated device makers", "power", "Semiconductors", "semiconductors"),
    ("Biosimilar developers", "real_estate", "Indian Pharma", "pharma"),
    ("Precision auto and engineered components makers", "durables", "Air conditioners", "durables"),   # a tie keeps builder A's family
    ("Life insurance underwriting", "insurance", "Insurance", "insurance"),
])
def test_a_layer_s_family_with_its_evidence(name, family, theme, want):
    got, ev = L.family_for(L_(name, family), theme)
    assert got == want, (got, ev)
    assert ev and all(e["source"] in L.WEIGHT and e["says"] for e in ev)


def test_a_veto_puts_a_family_out_and_nothing_fits_is_no_family():
    got, _ = L.family_for(L_("City gas distribution", "autos"), "Utilities")
    assert got == "oil_gas"             # the autos lens vetoes gas; (changed on purpose, rel217: a gas distributor's volumes and margins a unit are the
    #                                     oil and gas lens's measures, as its company page has read them since Release 206; the power lens asks for megawatts)
    assert L.family_for(L_("Assorted holdings", ""), "Miscellany") == ("", [])


def test_a_broken_lens_file_is_refused():
    d = json.loads((L.LENS_DIR / "banks.json").read_text())
    d["kpis"][0]["unit"] = "furlongs"
    d["kpis"][1]["id"] = d["kpis"][2]["id"]
    d["kpis"][3]["figure"] = []
    d["kpis"][4]["figure"] = [{"bucket": "nowhere", "key": "x"}]
    d["segments"][0]["id"] = "unmapped"
    probs = " ".join(L.problems(d, "banks.json"))
    for w in ("unit 'furlongs'", "twice", "no figure key", "bad figure", "reserved"):
        assert w in probs, w
    assert L.problems(d, "other.json") and "not named after its family" in " ".join(L.problems(d, "other.json"))
