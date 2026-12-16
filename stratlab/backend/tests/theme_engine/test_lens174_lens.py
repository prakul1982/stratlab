"""lens174 (the owner, 16 Dec: "industry-specific measures must obviously be there, at analyst depth"): every lens family reads the
measures a sell-side analyst of its sector tracks, its core measures first; the page, the deck and the guide show them with the existing
rules (a median needs three companies; a measure no company has stored is named, never shown as a figure), the long lists named in a line
or kept in the appendix."""
import json

import pytest

from app.theme_engine.contracts import to_json
from app.theme_engine.docs import web
from app.theme_engine.docs.sections import guide as G
from app.theme_engine.docs.sections import lens as LS
from app.theme_engine.lens import library as L
from tests.theme_engine import r2b_fixtures as F

LIB = L.load()


@pytest.mark.parametrize("fam,kpis", [
    ("hospitals", {"arpob", "occupancy", "beds_op", "alos", "payor_cash", "payor_insurance", "payor_govt", "intl_patients", "ip_share",
                   "beds_pipeline", "capex_per_bed", "mature_margin", "new_margin", "ebitda_per_bed", "oncology_share", "doctors",
                   "hospitals_n", "cities"}),
    ("banks", {"casa", "nim", "gnpa", "nnpa", "pcr", "credit_cost", "cet1", "crar", "cost_income", "retail_share", "deposit_growth",
               "slippage", "cd_ratio"}),
    ("nbfc", {"aum_growth", "yield_loans", "cost_of_funds", "spread", "nim", "stage2", "gnpa", "collection_eff", "disb_growth"}),
    ("insurance", {"vnb_margin", "ape_growth", "persistency_13", "persistency_61", "combined_ratio", "solvency", "embedded_value", "roev"}),
    ("it_services", {"deal_wins", "attrition", "utilisation", "headcount", "na_share", "bfsi_share", "top10_share", "ebit_margin"}),
    ("pharma", {"us_share", "india_share", "rd_share", "us_sales", "us_growth", "anda_pending", "anda_approvals", "price_erosion"}),
    ("cement", {"cem_capacity", "cem_util", "cem_ebitda_t", "cem_cost_t", "cem_volume", "volume_growth", "capacity_pipeline"}),
    ("autos", {"unit_sales", "ev_share", "realisation", "export_units_share", "market_share"}),
    ("telecom", {"arpu", "subscribers", "churn", "data_per_user", "arpu_growth", "data_subs"}),
    ("power", {"cuf", "mw_installed", "mw_pipeline", "tariff", "availability"}),
    ("fmcg", {"volume_growth", "rural_share", "gross_margin", "ad_share", "price_growth", "alt_channel_share"}),
    ("reits", {"reit_occupancy", "wale", "ffo_share", "leasing_spread", "ffo_ps_growth"}),
    ("semiconductors", {"gross_margin", "inventory_days", "dc_share", "rd_share"}),
])
def test_each_family_reads_the_measures_an_analyst_of_its_sector_tracks(fam, kpis):
    assert kpis <= {k.id for k in LIB[fam].kpis}, kpis - {k.id for k in LIB[fam].kpis}


def test_every_family_is_wider_its_core_measures_listed_first():
    for fam, sp in LIB.items():
        own = [k for k in sp.kpis if any(f.bucket != "figures" for f in k.figure)]
        assert len(sp.kpis) >= 12 and len(own) >= 6, fam
        flags = [k.core for k in sp.kpis]
        assert any(flags) and not all(flags) and flags == sorted(flags, reverse=True), fam        # core first, then extended
    raw = L.load_raw()
    assert all("core" in k for d in raw.values() for k in d["kpis"])
    assert sum(len(sp.kpis) for sp in LIB.values()) >= 400


def test_a_core_flag_that_is_not_true_or_false_or_out_of_order_is_refused():
    d = json.loads((L.LENS_DIR / "hospitals.json").read_text())
    d["kpis"][0]["core"] = "yes"
    d["kpis"][-1]["core"] = True                                      # a core measure after the extended ones
    d["kpis"][1]["colour"] = "red"
    probs = " ".join(L.problems(d, "hospitals.json"))
    assert "core must be true or false" in probs and "a core measure after an extended one" in probs and "unknown field 'colour'" in probs


def test_the_tiles_take_the_core_measures_before_the_extended_ones():
    model, _ = F.golden("hospitals")
    a = model.aggregates
    refs = [r["ref"] for r in model.lens.kpi_status["hospitals"] if r["status"] == "populated"]
    rows = [{"id": "x", "ref": refs[0], "core": False}, {"id": "y", "ref": refs[1], "core": True}]
    assert a[refs[0]].n >= 3 and a[refs[1]].n >= 3
    assert [r["id"] for r in LS.tile_order(model, rows)] == ["y", "x"]


def _docs(slug):
    model, about = F.golden(slug)
    return model, {k: to_json(v) for k, v in web.all_three(model, about, None, F.golden_primer(slug)).items()}


def test_the_lens_line_names_the_core_measures_not_stored_then_the_wider_ones():
    model, docs = _docs("hospitals")
    t = next(b for s in docs["analysis"]["sections"] for b in s["blocks"] if b["id"] == "lens_kpis")
    note = t["excluded_note"]
    core, wider = note.split("; wider measures: ")
    assert core.startswith("Not stored for any company counted") and "ARPOB" in core and "Cash share of revenue" in core
    assert "Doctors" in wider and "Cash share" not in wider and "ARPOB" not in wider
    # every measure of the lens with its definition, in the appendix
    notes = next(b for s in docs["analysis"]["sections"] for b in s["blocks"] if b["id"] == "notes")
    assert {r["key"] for r in notes["rows"] if r["key"].startswith("kpi:")} == {f"kpi:{k.id}" for k in LIB["hospitals"].kpis}


def test_the_guide_shows_the_main_measures_as_cards_and_names_the_rest():
    model, docs = _docs("private-banks")
    sec = next(s for s in docs["guide"]["sections"] if s["id"] == "numbers_means")
    b = sec["blocks"][0]
    rows = model.lens.kpi_status["banks"]
    shown = {i["key"] for i in b["meta"]["items"] if not str(i["key"]).startswith("primer:")}
    assert len(b["meta"]["items"]) <= G.MEANS_MAX
    a = model.aggregates
    # the cards go first to the core measures with a median (three companies or more), in the lens's order; one too few disclose, or an
    # extended one, waits for room and is named below
    first = [r["id"] for r in rows if r["status"] == "populated" and r["core"] and a[r["ref"]].n >= 3]
    assert len(rows) > G.MEANS_MAX and len(b["meta"]["items"]) == G.MEANS_NAMED and shown == set(first[:G.MEANS_NAMED])
    assert "branches" not in shown                         # an extended one (one bank's business update) waits for room: named below
    rest = [r["name"] for r in rows if r["id"] not in shown]
    assert rest and all(n in b["excluded_note"] for n in rest)
    assert sec["headline"].startswith("What the main measures mean")
