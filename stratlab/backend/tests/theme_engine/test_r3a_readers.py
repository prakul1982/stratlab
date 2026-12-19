"""Release 3 builder A: the data readers (working capital from the kept Ratios table, sector KPIs from stored business updates and document
reads, segment splits), each writing FigureValues with their period, source and F7 range, and "not disclosed" where nothing states a KPI.
Fixtures only: no network (the stored readers are replaced by dicts and the golden captures)."""
import pytest

from app import stock_pages
from app.intel import theme_data as D
from app.theme_engine import pipeline, store, versions
from app.theme_engine.contracts import (
    Company,
    CompanyFigures,
    Evidence,
    FigureValue,
    LayerDef,
    Membership,
    MembershipDecision,
    Ops,
    Period,
    Segment,
    SourceRef,
)
from app.theme_engine.figures import kpi_catalog as K
from app.theme_engine.figures import measures as M
from app.theme_engine.figures import (
    readers,
    sector_kpis,
    sector_reads,
    segment_splits,
    working_capital,
)
from app.theme_engine.figures.company import company_figures
from app.theme_engine.figures.facts import read_piece
from app.theme_engine.universe import layers as LA
from tests.test_theme1 import TODAY, facts
from tests.theme_engine.r3a_fixtures import (
    ALKEM_ROW,
    AUTO_ROW,
    BANK_ROW,
    BANK_STATED_ROW,
    CEMENT_ROW,
    DOC_INSURER,
    DOC_TELECOM,
    PAGE,
    golden_inputs,
    golden_reads,
)

WHEN = "2026-12-12T00:00:00+00:00"
SRC = SourceRef(kind="page", ref="IN:X", hash="sha256:x")
STATES = {"ok", "n.a.", "unavailable", "not_comparable", "not_meaningful", "one_off", "check"}


# ---------- the Ratios table kept on the page ----------
def test_the_page_keeps_the_ratios_tables_working_capital_rows_and_fixed_assets():
    wc = stock_pages.kept_ratios(PAGE)
    assert wc["cols"] == ["Mar 2022", "Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]        # the last five years, TTM never a year
    assert wc["rows"]["receivable_days"] == [40.0, 42.0, 45.0, 47.0, 50.0]
    assert wc["rows"]["payable_days"][-1] == 60.0 and wc["rows"]["ccc"][-1] == 55.0 and wc["rows"]["wc_days"][-1] == 30.0
    assert wc["rows"]["fixed_assets"][-1] == 400.0 and wc["rows"]["sales"][-1] == 2000.0
    assert "roce" not in wc["rows"]                                       # only the working-capital rows are kept
    built = stock_pages.facts("IN", "ACME", PAGE, {"years": []}, {}, None, None, [], "NSE")
    assert built["wc_table"] == wc
    # a page whose tables have none of the rows keeps nothing: its facts are as before (no key)
    plain = stock_pages.facts("IN", "ACME", {"name": "Acme Ltd"}, {"years": []}, {}, None, None, [], "NSE")
    assert "wc_table" not in plain and stock_pages.kept_ratios({"name": "x"}) is None
    assert "wc_table" not in stock_pages.CONTENT_KEYS                     # the sitemap's change print is unchanged


def test_working_capital_is_read_from_the_kept_table_with_its_year_and_range():
    f = {"wc_table": stock_pages.kept_ratios(PAGE)}
    wc = working_capital.working_capital(f, SRC, "₹ crore")
    assert set(wc) == {k for k, _ in working_capital.KEYS}
    rd = wc["receivable_days"]
    assert (rd.value, rd.state, rd.unit, rd.period.label, rd.period.end, rd.period.months) == (50.0, "ok", "days", "Mar 2026", "2026-03-31", 12)
    assert rd.source.kind == "page" and rd.source.hash == SRC.hash and rd.source.ref.endswith("ratios:receivable_days")
    assert wc["inventory_days"].value == 900.0 and wc["inventory_days"].state == "check"               # F7: beyond 730 days
    assert any("F7: outside the range 0 to 730 days" in x for x in wc["inventory_days"].flags)
    assert wc["fixed_assets"].value == 400.0 and wc["fixed_assets"].unit == "₹ crore"
    ex = working_capital.extra(f, SRC)
    assert ex["wc_days"].value == 30.0 and ex["fixed_asset_turnover"].value == 5.0 and ex["fixed_asset_turnover"].unit == "x"
    assert "worked out" in ex["fixed_asset_turnover"].flags[0]
    h = working_capital.history(f, SRC)
    assert [x.value for x in h["receivable_days"]] == [40.0, 42.0, 45.0, 47.0, 50.0]
    assert [x.period.end for x in h["ccc"]][-1] == "2026-03-31"


def test_working_capital_is_unavailable_with_why_and_not_applicable_for_a_lender():
    none = {**working_capital.working_capital({"years": []}, SRC), **working_capital.extra({"years": []}, SRC)}
    assert all(v.state == "unavailable" and v.value is None and v.flags for v in none.values())
    lend = working_capital.working_capital({"wc_table": stock_pages.kept_ratios(PAGE)}, SRC, lender=True)
    assert all(v.state == "n.a." for v in lend.values())
    # a year with no figure in a row: the latest year that states it, with that year's period
    t = stock_pages.kept_ratios(PAGE)
    t["rows"]["payable_days"][-1] = None
    got = working_capital.working_capital({"wc_table": t}, SRC)["payable_days"]
    assert (got.value, got.period.label) == (58.0, "Mar 2025")
    # fixed assets with no fx rate: unavailable, never the page's own currency passed off as the theme's
    assert working_capital.working_capital({"wc_table": t}, SRC, rate=None)["fixed_assets"].state == "unavailable"


def test_a_us_maker_takes_its_filed_inventory_days_where_the_page_keeps_none():
    filed = FigureValue(key="inventory_days", value=95.0, unit="days", period=Period(label="Dec 2025", end="2025-12-31"),
                        source=SourceRef(kind="sector_metrics", ref="US:X:inventory_days"))
    wc = working_capital.us_fallback(working_capital.working_capital(None, SRC), {"inventory_days": filed})
    assert wc["inventory_days"].value == 95.0 and wc["inventory_days"].source.kind == "sector_metrics"


def test_company_figures_carry_the_working_capital_and_its_history():
    page = facts("WC", "Wc Ltd", [1000, 1100, 1300, 2000], [12, 12, 13, 14], [80, 90, 100, 120], wc_table=stock_pages.kept_ratios(PAGE))
    cf = company_figures("IN", "WC", read_piece("IN", "WC", {"WC": page}.get), "")
    assert cf.working_capital["receivable_days"].value == 50.0 and cf.working_capital["fixed_asset_turnover"].value == 5.0
    assert cf.working_capital["receivable_days"].source.hash == cf.piece_hash               # F1: the piece it was read from
    assert len(cf.history["receivable_days"]) == 5 and "sales" in cf.history
    old = company_figures("IN", "WC", read_piece("IN", "WC", {"WC": {k: v for k, v in page.items() if k != "wc_table"}}.get), "")
    assert old.working_capital["receivable_days"].state == "unavailable" and "receivable_days" not in old.history


# ---------- the KPI catalogue (the interface with the lens library) ----------
def test_every_kpi_has_a_bucket_a_range_and_a_family_and_the_interface_lists_them():
    for k in K.KPIS:
        assert k.bucket in ("ops", "lender", "insurer", "working_capital") and k.lo < k.hi and k.period in ("month", "quarter", "year", "point")
        assert k.bucket == "working_capital" or k.families
    face = K.interface()
    assert set(face["kpis"]) == {k.key for k in K.KPIS} and face["kpis"]["casa"]["bucket"] == "lender"
    assert face["profiles"]["hospitals"]["profile"] == "hospital" and "arpob" in face["profiles"]["hospitals"]["keys"]
    from app.intel import metric_registry as registry
    assert all(k.key in registry.BY_ID for k in K.KPIS if k.registry)          # a registry id is the registry's
    nd = K.not_disclosed("arpu", "looked for in its business updates")
    assert nd.state == "unavailable" and nd.flags[0].startswith(K.NOT_DISCLOSED) and nd.value is None


# ---------- measures ----------
@pytest.mark.parametrize("text,want", [("₹ 245", (245.0, "₹")), ("Rs 1,050 per tonne", (1050.0, "₹ per tonne")), ("52.3%", (52.3, "%")),
                                       ("433 million", (433.0, "million")), ("INR 12.5 crore", (12.5, "₹ crore")), ("n/a", (None, ""))])
def test_a_stated_value_is_read_as_a_number_and_its_unit(text, want):
    assert M.parse_value(text) == want


def test_a_document_measure_is_placed_by_the_period_it_names_never_by_its_filing_date():
    ms = M.from_document(DOC_TELECOM)
    by = {m.name: m for m in ms}
    assert by["ARPU"].end.isoformat() == "2026-09-30" and by["ARPU"].span == "quarter" and by["ARPU"].rank == 2
    assert by["Subscribers"].end.isoformat() == "2026-09-30"
    assert by["Postpaid subscribers"].end is None                         # no period named: none taken from the filing date
    assert by["ARPU"].source.kind == "document_read" and by["ARPU"].source.as_of == "2026-10-28"


# ---------- sector KPIs ----------
def test_autos_read_the_months_units_sold_never_production():
    got = sector_reads.read_company("autos", "MARUTI", "IN", AUTO_ROW)["ops"]
    u = got["unit_sales"]
    assert (u.value, u.unit, u.state, u.period.end, u.period.months) == (235478.0, "units", "ok", "2026-11-30", 1)
    assert u.source.kind == "business_update" and u.source.as_of == "2026-12-01" and "Total sales" in u.flags[1]
    assert got["unit_sales_growth"].value == 2.8 and got["unit_sales_growth"].unit == "%"
    # the headline a production filing: the newest total of sales is taken, never the production total
    prod = {**AUTO_ROW, "metric": "Production: Grand Total", "value": 205826.0}
    p = sector_reads.read_company("autos", "MARUTI", "IN", prod)["ops"]
    assert p["unit_sales"].value == 235478.0
    assert p["unit_sales_growth"].state == "unavailable"                     # the change is the headline's, which was production
    held = sector_reads.read_company("autos", "VST", "IN", {**AUTO_ROW, "change_year": None, "held": "a +66.0% move on the previous period"})
    assert held["ops"]["unit_sales_growth"].state == "unavailable" and "66.0%" in held["ops"]["unit_sales_growth"].flags[0]
    other = {**AUTO_ROW, "measures": [{**AUTO_ROW["measures"][1], "own": False}, *AUTO_ROW["measures"][:1], *AUTO_ROW["measures"][2:]]}
    assert sector_reads.read_company("autos", "TMPV", "IN", other)["ops"]["unit_sales"].state == "check"
    none = sector_reads.read_company("autos", "X", "IN", None)["ops"]
    assert none["unit_sales"].state == "unavailable" and none["unit_sales"].flags[0].startswith("not disclosed: none of its")


def test_a_banks_casa_is_its_stated_ratio_else_worked_out_on_one_filings_period_end():
    stated = sector_reads.read_company("banks", "SOUTHBANK", "IN", BANK_STATED_ROW)["lender"]
    assert stated["casa"].value == 31.55 and stated["casa"].state == "ok" and stated["casa"].period.end == "2026-09-30"
    worked = sector_reads.read_company("banks", "HDFCBANK", "IN", BANK_ROW)["lender"]
    assert worked["casa"].value == round(10520 / 33275 * 100, 2) and "worked out" in worked["casa"].flags[0]   # never the averages
    assert worked["nim"].state == "unavailable" and worked["nim"].flags[0].startswith("not disclosed")
    # CASA and deposits of different period ends: nothing worked out, not disclosed
    apart = {**BANK_ROW, "measures": [{**m, "period": "2026-06"} if "CASA" in m["metric"] else m for m in BANK_ROW["measures"]]}
    assert sector_reads.read_company("banks", "HDFCBANK", "IN", apart)["lender"]["casa"].state == "unavailable"


def test_cement_ebitda_a_tonne_is_stated_or_worked_out_on_a_matched_period_only():
    got = sector_reads.read_company("cement", "ACEM", "IN", CEMENT_ROW)["ops"]["cem_ebitda_t"]
    assert got.value == round(1200 * 1e7 / 9.5e6, 1) and got.period.label == "Quarter to Sep 2026" and "both of Quarter to Sep 2026" in got.flags[0]
    off = {**CEMENT_ROW, "measures": [{**m, "period": "2026-06"} if m["metric"] == "Sales volume" else m for m in CEMENT_ROW["measures"]]}
    assert sector_reads.read_company("cement", "ACEM", "IN", off)["ops"]["cem_ebitda_t"].state == "unavailable"
    said = {**CEMENT_ROW, "measures": [*CEMENT_ROW["measures"], {"metric": "EBITDA per tonne", "unit": "₹", "value": 1180.0, "period": "2026-09",
                                                                  "span": "quarter", "filed": "2026-10-20", "url": "u", "own": True}]}
    assert sector_reads.read_company("cement", "ACEM", "IN", said)["ops"]["cem_ebitda_t"].value == 1180.0
    # a cement maker's presentation measure (sector_ops) stands where nothing newer is filed
    ops = {"cem_ebitda_t": {"v": 990.0, "period": "Quarter to Jun 2026", "url": "p"}}
    assert sector_reads.read_company("cement", "ACEM", "IN", None, None, ops)["ops"]["cem_ebitda_t"].value == 990.0


def test_telecom_insurer_and_fmcg_kpis_come_from_the_document_read_within_their_ranges():
    t = sector_reads.read_company("telecom", "BHARTIARTL", "IN", None, DOC_TELECOM)["ops"]
    assert t["arpu"].value == 256.0 and t["arpu"].unit == "₹ a month" and t["arpu"].source.kind == "document_read"
    assert t["subscribers"].value == 433.0 and t["subscribers"].unit == "million"          # "43.3 crore" in millions
    assert t["arpu"].period.end == "2026-09-30" and t["arpu"].period.months == 3
    i = sector_reads.read_company("insurance", "HDFCLIFE", "IN", None, DOC_INSURER)["insurer"]
    assert i["vnb_margin"].value == 25.5 and i["ape"].value == round(7.2e10 / 1e7, 4) and i["vnb"].value == 1800.0
    wild = {"measures": [{"name": "ARPU", "value": "₹ 5,000", "period": "Q2 FY27", "quote": "ARPU ₹ 5,000", "source": {"at": "2026-10-28"}}]}
    w = sector_reads.read_company("telecom", "X", "IN", None, wild)["ops"]["arpu"]
    assert w.state == "check" and any("F7" in x for x in w.flags)                         # kept for display, never counted
    f = sector_reads.read_company("fmcg", "HUL", "IN", None, {"measures": [{"name": "Underlying volume growth", "value": "4%", "period": "Q2 FY27",
                                                                            "quote": "UVG 4%", "source": {"at": "2026-10-25"}}]})["ops"]
    assert f["volume_growth"].value == 4.0
    assert sector_reads.read_company("fmcg", "HUL", "IN", None, None)["ops"]["volume_growth"].flags[0].startswith("not disclosed")


def test_two_different_figures_for_one_period_neither_the_total_are_kept_for_checking():
    doc = {"measures": [{"name": "ARPU (mobile)", "value": "₹ 250", "period": "Q2 FY27"}, {"name": "ARPU (blended)", "value": "₹ 230", "period": "Q2 FY27"}]}
    got = sector_reads.read_company("telecom", "X", "IN", None, doc)["ops"]["arpu"]
    assert got.state == "check" and "230 and 250" in got.flags[-1]
    newer = {"measures": [{"name": "ARPU", "value": "₹ 250", "period": "Q2 FY27"}, {"name": "ARPU", "value": "₹ 230", "period": "Q1 FY27"}]}
    assert sector_reads.read_company("telecom", "X", "IN", None, newer)["ops"]["arpu"].value == 250.0      # the newest period


def test_a_profiles_measures_come_from_business_updates_too():
    row = {"metric": "Operational capacity", "unit": "MW", "span": "month", "period": "2026-09", "value": 20763.0, "filed": "2026-10-05", "url": "u",
           "measures": [{"metric": "Operational capacity", "unit": "MW", "span": "month", "period": "2026-09", "value": 20763.0, "own": True,
                         "filed": "2026-10-05", "url": "u", "quote": "Operational capacity 20,763 MW"}]}
    got = sector_reads.read_company("power", "ADANIGREEN", "IN", row)["ops"]
    assert got["mw_installed"].value == 20763.0 and got["mw_installed"].source.kind == "business_update"
    assert got["mw_installed"].period.end == "2026-09-30"


def test_merging_keeps_a_newer_figure_and_fills_what_was_not_disclosed():
    have = FigureValue(key="occupancy", value=70.0, unit="%", period=Period(label="Quarter to Sep 2026", end="2026-09-30"), source=SourceRef(kind="sector_ops"))
    fig = CompanyFigures(symbol="H", ops=Ops(profile="hospital", family="hospitals", kpis={"occupancy": have}))
    older = FigureValue(key="occupancy", value=60.0, unit="%", period=Period(label="Quarter to Jun 2026", end="2026-06-30"), source=SourceRef(kind="document_read"))
    out = sector_reads.merged(fig, {"ops": {"occupancy": older, "arpob": K.not_disclosed("arpob", "x")}, "lender": {"casa": older.model_copy(update={"key": "casa"})}})
    assert out.ops.kpis["occupancy"].value == 70.0 and out.ops.profile == "hospital" and out.ops.kpis["arpob"].state == "unavailable"
    assert out.lender["casa"].value == 60.0 and fig.ops.kpis.keys() == {"occupancy"}            # the input is unchanged


def test_kpi_period_ends_are_the_periods_last_day():
    fv = sector_kpis.kpi_value("occupancy", {"v": 73.0, "period": "Quarter to Sep 2026", "url": "u"}, "IN")
    assert fv.period.end == "2026-09-30" and fv.period.months == 3


def test_held_business_rows_across_the_members_are_held_as_v1_holds_them():
    rows = {"A": {**AUTO_ROW, "year_ago": 37530.0}, "B": {**AUTO_ROW, "value": 37530.0, "year_ago": 30000.0, "change_year": 25.1}}
    got = sector_reads.rows_for(["A", "B", "C"], lambda s: rows.get(s))
    assert set(got) == {"A", "B"} and got["A"].get("held") and got["A"]["change_year"] is None
    assert sector_reads.rows_for(["A"], lambda s: 1 / 0) == {}                # a store down: a data gap, never a failed build


# ---------- segment splits ----------
def test_a_business_update_that_files_a_total_and_its_parts_gives_the_split():
    segs = segment_splits.from_business_row(ALKEM_ROW)
    assert [(s.name, s.share_pct) for s in segs] == [("India sales", 66.5), ("International sales", 31.9), ("Biotech sales", 1.5)]
    assert all(s.period_end == "2026-09-30" and s.source_ref.kind == "business_update" for s in segs)
    assert segment_splits.checked(segs)[1] == []
    # parts that only come near the total (within 2%, not 0.5%) are never a split: a coincidental set
    near = {**ALKEM_ROW, "measures": [m for m in ALKEM_ROW["measures"] if m["metric"] != "Biotech sales"]}
    assert segment_splits.from_business_row(near) == []


def test_document_segments_are_sourced_and_checked_and_none_is_not_disclosed():
    b = {"sources": [{"title": "Presentation", "at": "2026-08-01", "url": "a"}, {"title": "Q2 presentation", "at": "2026-11-04", "url": "b"}]}
    segs = segment_splits.from_document([{"name": "Room AC", "share_pct": 70.0}, {"name": "Commercial", "share_pct": 40.0}], b)
    assert segs[0].source_ref.as_of == "2026-11-04" and segs[0].source_ref.ref == "b"
    figs = segment_splits.figures_of(segs)
    assert figs["segment:room_ac:share"].state == "check" and "add up to 110.0%" in figs["segment:room_ac:share"].flags[0]
    none = segment_splits.figures_of([])
    assert none["segment:none"].flags[0].startswith("not disclosed")


# ---------- the build ----------
class Src(D.Sources):
    def __init__(self, pages, rows, docs):
        super().__init__(TODAY, facts=pages.get)
        self.business = lambda s: rows.get(s)
        self.documents = lambda s: docs.get(s)


def _theme():
    pages = {s: facts(s, s, [1000, 1100, 1200, 1300], [20, 20, 21, 22], [100, 110, 120, 130], cap=50000, industry=("Banks",), bank=True)
             for s in ("HDFCBANK", "SOUTHBANK", "KOTAKBANK")}
    pages["ALKEM"] = facts("ALKEM", "Alkem", [1000, 1100, 1200, 1300], [20, 20, 21, 22], [100, 110, 120, 130], cap=50000, wc_table=stock_pages.kept_ratios(PAGE))
    decs = [MembershipDecision(symbol=s, role="core", layer_id="banks", confidence="high", evidence=[Evidence(kind="description_quote", text="a bank")])
            for s in ("HDFCBANK", "SOUTHBANK", "KOTAKBANK")]
    decs.append(MembershipDecision(symbol="ALKEM", role="core", layer_id="pharma", confidence="high", evidence=[Evidence(kind="description_quote", text="drugs")]))
    mem = Membership(theme_id="mix", region="IN", name="Mix", decisions=decs,
                     layers=[LayerDef(id="banks", name="Private banks", family="banks"), LayerDef(id="pharma", name="Pharma makers", family="pharma")])
    comps = {d.symbol: Company(symbol=d.symbol, region="IN", name=d.symbol) for d in decs}
    return mem, comps, pages


def test_the_build_writes_each_familys_kpis_and_a_split_and_without_the_readers_is_as_before():
    mem, comps, pages = _theme()
    rows = {"HDFCBANK": BANK_ROW, "SOUTHBANK": BANK_STATED_ROW, "ALKEM": ALKEM_ROW}
    b = pipeline.run("IN", "Mix", {"sector": "Mix"}, None, Src(pages, rows, {}), pages.get, None, store.Store(store.MemoryBackend()),
                     built_at=WHEN, membership=(mem, {**comps}))
    f = b.figures
    assert f["SOUTHBANK"].lender["casa"].value == 31.55 and f["HDFCBANK"].lender["casa"].value == 31.62
    assert f["KOTAKBANK"].lender["casa"].state == "unavailable" and f["KOTAKBANK"].lender["casa"].flags[0].startswith("not disclosed")
    assert [s.name for s in b.model.companies["ALKEM"].company.segments] == ["India sales", "International sales", "Biotech sales"]
    assert b.model.companies["ALKEM"].figures.working_capital["fixed_asset_turnover"].state == "ok"
    for cf in f.values():
        for fv in [*cf.lender.values(), *cf.ops.kpis.values(), *cf.working_capital.values()]:
            assert fv.state in STATES and fv.source.kind and (fv.value is None or fv.state != "ok" or not K.outside(fv.key, fv.value))
    plain = pipeline.run("IN", "Mix", {"sector": "Mix"}, None, D.Sources(TODAY, facts=pages.get), pages.get, None, store.Store(store.MemoryBackend()),
                         built_at=WHEN, membership=(mem, {**comps}))
    assert "casa" not in plain.figures["HDFCBANK"].lender and not plain.model.companies["ALKEM"].company.segments


def test_production_readers_attach_only_where_the_sources_have_none():
    class S:
        business = staticmethod(lambda s: "own")
    s = readers.attach(S(), "US")
    assert s.business("x") == "own" and callable(s.documents)
    assert readers.business_reader("US") is None                          # business updates are Indian filings only


def test_the_family_rule_no_longer_reads_pricing_power_or_utility_vehicles_as_power():
    assert LA.family_of("Passenger and utility vehicle makers") == "autos"
    assert LA.family_of("Mobile and broadband operators", "Margin depends on tariff pricing power and subscriber mix.", "Telecom") == "telecom"
    assert LA.family_of("Renewable power producers") == "power" and LA.family_of("Thermal and hydro generation") == "power"
    assert versions.changelog_names_every_version() == []


# ---------- the golden captures: what each theme gains ----------
# (changed on purpose, rel164, 12 Dec: automotive's unit_sales 14 -> 13 and unit_sales_growth 13 -> 12 on the re-capture: production's business updates for Automotive
# no longer return Atul Auto's November three-wheeler sales and growth (13 companies today against 14 at 00:52 the same day, read by GET; no code
# that reads business updates changed between the releases), so the live data has one fewer; a finding in the rel164 report)
GAINS = {"private-banks": {"casa": 5}, "automotive": {"unit_sales": 13, "unit_sales_growth": 12, "export_units_share": 8}, "hospitals": {"occupancy": 3, "arpob": 1},
         "nbfcs": {"aum": 4}, "utilities": {"mw_installed": 2}}


@pytest.mark.parametrize("slug", sorted(GAINS))
def test_golden_themes_gain_their_sector_kpis_from_what_the_capture_stores(slug):
    got = golden_inputs(slug)
    for k, n in GAINS[slug].items():
        have = [fv for fv in got.get(k, []) if fv.value is not None]
        assert len(have) >= n, (k, len(have))
        for fv in have:
            assert fv.period.end and fv.source.kind in ("business_update", "sector_ops", "document_read") and fv.state in STATES
            assert fv.state != "ok" or not K.outside(fv.key, fv.value)


def test_golden_pharma_gains_revenue_splits_that_add_up():
    from tools import golden as G
    d = G.inputs("indian-pharma")
    rows = {r["symbol"]: r for g in d["business"]["layers"] + d["business"].get("subs", []) for r in g.get("rows") or []}
    auro = segment_splits.from_business_row(rows["AUROPHARMA"])
    assert len(auro) == 5 and abs(sum(s.revenue for s in auro) - 10263.0) < 1 and segment_splits.checked(auro)[1] == []


# ---------- the lens library's reader interface (lane-r3b: lens/library.readers) ----------
def test_the_readers_write_every_key_the_lens_library_names_for_them():
    from app.theme_engine.lens import library as L
    want = {x for v in L.readers().values() for x in v}
    have = {f"{k.bucket}:{k.key}" for k in K.KPIS}
    # us:inventory_days and us:rd_share are the US filing reader's (sector_metrics), filled before release 3
    assert want - have == {"us:inventory_days", "us:rd_share"}
    # what the readers write beyond the lens's names is kept for the lens to take up (amounts beside their shares and growths)
    # (changed on purpose, lens200: the new lenses read asset turns, working_capital:fixed_asset_turnover, as a measure of their own)
    assert have - want == {"insurer:ape", "insurer:vnb", "ops:arpob", "ops:aum", "ops:occupancy", "working_capital:ccc",
                           "working_capital:fixed_assets", "working_capital:payable_days", "working_capital:wc_days"}
    # each KPI is read for the families whose lens names it, under the same bucket and key
    names = {(f, x.bucket, x.key) for f, spec in L.load().items() for k in spec.kpis for x in k.figure}
    for k in K.KPIS:
        for fam in k.families:
            assert (fam, k.bucket, k.key) in names or f"{k.bucket}:{k.key}" not in want, (fam, k.key)


def test_growth_kpis_take_the_change_filed_beside_their_measure():
    doc = {"measures": [{"name": "APE", "value": "₹ 7,200 crore", "period": "H1 FY27", "change": "+18% YoY", "source": {"at": "2026-10-20"}}]}
    i = sector_reads.read_company("insurance", "X", "IN", None, doc)["insurer"]
    assert i["ape_growth"].value == 18.0 and i["ape_growth"].period.end == "2026-09-30" and i["ape"].value == 7200.0
    bps = {"measures": [{"name": "APE", "value": "₹ 7,200 crore", "period": "H1 FY27", "change": "+40 bps", "source": {"at": "2026-10-20"}}]}
    assert sector_reads.read_company("insurance", "X", "IN", None, bps)["insurer"]["ape_growth"].state == "unavailable"
    row = {"metric": "Assets under management", "unit": "₹ crore", "span": "quarter", "period": "2026-09", "value": 14177.0, "change_year": 24.8,
           "filed": "2026-10-10", "url": "a", "measures": []}
    n = sector_reads.read_company("nbfc", "APTUS", "IN", row)["ops"]
    assert n["aum"].value == 14177.0 and n["aum_growth"].value == 24.8 and n["cost_of_funds"].flags[0].startswith("not disclosed")


def test_autos_shares_of_units_come_from_one_filings_month():
    more = [*AUTO_ROW["measures"],
            {**AUTO_ROW["measures"][1], "metric": "Exports", "value": 23500.0}, {**AUTO_ROW["measures"][1], "metric": "Total Domestic + Exports", "value": 235478.0},
            {**AUTO_ROW["measures"][1], "metric": "Electric vehicles", "value": 4700.0},
            {**AUTO_ROW["measures"][1], "metric": "Exports", "value": 20000.0, "period": "2026-10"}]
    got = sector_reads.read_company("autos", "MARUTI", "IN", {**AUTO_ROW, "measures": more})["ops"]
    assert got["export_units_share"].value == round(23500 / 235478 * 100, 2) and "worked out" in got["export_units_share"].flags[0]
    assert got["ev_share"].value == round(4700 / 235478 * 100, 2) and got["realisation"].flags[0].startswith("not disclosed")
    two = [*more, {**AUTO_ROW["measures"][1], "metric": "Exports (two-wheelers)", "value": 9000.0}]
    assert sector_reads.read_company("autos", "M", "IN", {**AUTO_ROW, "measures": two})["ops"]["export_units_share"].state == "unavailable"


def test_a_reported_split_gives_the_families_segment_shares():
    split = segment_splits.from_business_row(ALKEM_ROW)
    got = segment_splits.share_kpis(split, "pharma")
    assert got["india_share"].value == 66.5 and got["india_share"].period.end == "2026-09-30" and got["india_share"].basis == "segment"
    assert "us_share" not in got and segment_splits.share_kpis(split, "telecom") == {}
    p = sector_reads.read_company("pharma", "ALKEM", "IN", ALKEM_ROW, None, None, split)["ops"]
    assert p["india_share"].value == 66.5 and p["us_share"].flags[0].startswith("not disclosed")
    bad = [Segment(name="India", share_pct=80.0), Segment(name="US", share_pct=40.0)]
    assert segment_splits.share_kpis(bad, "pharma") == {}                 # a split adding to 120% is never used


LENS_GAINS = {"private-banks": "banks", "automotive": "autos", "hospitals": "hospitals", "nbfcs": "nbfc", "indian-pharma": "pharma"}


@pytest.mark.parametrize("slug", sorted(LENS_GAINS))
def test_golden_themes_disclose_more_of_their_lens_once_the_readers_fill_it(slug):
    """Done for lane-r3b's interface: a golden theme's "not disclosed" count drops wherever its stored data holds the figure."""
    from app.theme_engine.lens import library as L
    from app.theme_engine.model.build import build_model
    from tests.theme_engine import r2b_fixtures as F
    # (changed on purpose, vet, 13 Dec 2026: F.golden now reads the capture's business updates as production does; this test starts from
    # the build before they are read, as it always did)
    model = F.golden(slug, business=False)[0]
    reads, splits = golden_reads(slug)
    figs = {s: sector_reads.merged(mc.figures, reads[s]) if s in reads else mc.figures for s, mc in model.companies.items() if mc.figures}
    comps = {s: (mc.company.model_copy(update={"segments": splits[s]}) if s in splits and not mc.company.segments else mc.company)
             for s, mc in model.companies.items()}
    mem = Membership(theme_id=model.header.theme_id, region=model.header.region, name=model.header.name,
                     layers=[x.def_ for x in model.layers], decisions=[mc.decision for mc in model.companies.values()])
    after = build_model(mem, comps, figs, F.WHEN, claims=model.claims)
    fam = LENS_GAINS[slug]
    before = {r["id"]: r["status"] for r in model.lens.kpi_status[fam]}
    now = {r["id"]: r["status"] for r in after.lens.kpi_status[fam]}
    gained = sorted(k for k in now if now[k] == "populated" and before[k] == "not_disclosed")
    assert gained, (slug, before, now)
    assert after.aggregates[L.COUNT_NOT_DISCLOSED].value < model.aggregates[L.COUNT_NOT_DISCLOSED].value
    assert all(now[k] == "populated" for k in before if before[k] == "populated")         # nothing disclosed before is lost
