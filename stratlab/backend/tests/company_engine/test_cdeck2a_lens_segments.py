"""cdeck2a (company plan 3.3 Lens and Segments, pages 3 and 4; 3.5; 3.6): each industry measure over its stored periods with the family's
median in each (of 3 or more same-family companies, else "few"), segments by period mapped to the lens taxonomy, the lender's and
insurer's page groups and amounts, the family settled by revenue for every company, and the lens files' "company" blocks."""
import pytest

from app.company_engine import family as F
from app.company_engine.figures import sector as S
from app.company_engine.figures import segments as SEG
from app.company_engine.model import build as MB
from app.intel import kpi_collect, sector_metrics
from app.theme_engine.lens import library as lens
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck2a_fixtures as FX


# ---------- the stores keep earlier periods ----------
def test_sector_figures_keep_their_earlier_periods():
    a = {"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.2, "period": "Jun 2026", "source": "s", "base": None}}}
    b = sector_metrics.with_history({"end": "2026-09-30", "metrics": {"gnpa_f": {"v": 1.1}}}, a)
    assert b["history"] == [{"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 1.2, "period": "Jun 2026", "source": "s"}}}]
    c = sector_metrics.with_history({"end": "2026-12-31", "metrics": {}}, b)
    assert [h["end"] for h in c["history"]] == ["2026-09-30", "2026-06-30"]
    assert sector_metrics.with_history({"end": "2026-09-30", "metrics": {}}, b)["history"] == b["history"]      # the same period read again
    many = {"end": "2020-03-31", "metrics": {"x": {"v": 1}}, "history": [{"end": f"20{y:02d}-03-31", "metrics": {}} for y in range(5, 19)]}
    assert len(sector_metrics.with_history({"end": "2026-03-31", "metrics": {}}, many)["history"]) == sector_metrics.HISTORY_MAX


def test_the_collector_keeps_an_earlier_presentation_when_a_newer_one_is_read():
    rec = FX.collected(history=False)
    kpi_collect.with_history(rec, "https://x/p4")
    assert rec["history"][0]["doc"]["url"] == "https://x/p3" and "quote" not in rec["history"][0]["measures"][0]
    assert rec["history"][0]["measures"][0]["v"] == 60000.0 and len(rec["history"][0]["segments"]) == 2
    before = list(rec["history"])
    kpi_collect.with_history(rec, "https://x/p3")                  # the same document read again for added measures: nothing moves
    assert rec["history"] == before


# ---------- a measure over time, and the family's median ----------
def test_a_banks_filed_measures_over_their_periods():
    inp = FX1.capture(industry=("Banks", "Private Sector Bank"))
    inp["sector_metrics"] = FX.sector_piece()
    m = MB.build(inp, "x")
    by = {k.id: k for k in m.lens.kpis}
    assert [(p.period.label, p.value) for p in by["gnpa"].history] == [("Dec 2025", 1.4), ("Mar 2026", 1.3), ("Jun 2026", 1.2), ("Sep 2026", 1.1)]
    assert [p.value for p in by["cet1"].history] == [17.0, 17.5, 18.0] and all(p.source.kind == "sector_metrics" for p in by["cet1"].history)
    assert [md.state for md in by["gnpa"].medians] == ["few"] * 4 and by["gnpa"].family_median is None
    assert m.lens.groups["lenders_quality"][:2] == ["gnpa", "nnpa"] and "cet1" in m.lens.groups["lenders_capital"]
    assert m.sector_inputs.kind == "lender" and [(p.period.label, p.value) for p in m.sector_inputs.amounts["deposits"]] == [
        ("Mar 2025", 950.0), ("Sep 2025", 1000.0), ("Mar 2026", 1035.5), ("Sep 2026", 1100.0)]
    assert m.lens.flags_skip and "gnpa_rise" in m.lens.flags_extra


def test_presentation_measures_and_page_measures_over_time():
    m = MB.build(FX.rich(), "x")
    by = {k.id: k for k in m.lens.kpis}
    assert [(p.period.label, p.value) for p in by["arpob"].history] == [("Mar 2026", 56000.0), ("Jun 2026", 58000.0), ("Sep 2026", 60000.0)]
    assert len(by["ebitda"].history) == 11 and by["ebitda"].history[0].period.label == "Mar 2016"      # 10 years and the base year
    assert [p.value for p in by["sales_1y"].history][:2] == [9.0909, 8.3333]                            # 120 on 110, 130 on 120
    assert by["ev_ebitda"].history and all(p.period.end[5:7] == "03" for p in by["ev_ebitda"].history[:-1])   # fiscal year ends
    assert m.lens.history_periods == 11 and all(k.core in (True, False) for k in m.lens.kpis)


def test_the_family_median_needs_three_peers_a_period():
    kpi = lens.get("banks").kpi("gnpa")
    hist = S.kpi_history(kpi, None, {"sector_metrics": FX.sector_piece()}, None)
    peers = {f"P{i}": {"2026-09": 1.0 + i, "2026-06": 2.0} for i in range(3)}
    peers["P9"] = {"2026-09": 9.0}
    med = {x.label: x for x in S.medians(hist, peers)}
    assert (med["Sep 2026"].state, med["Sep 2026"].value, med["Sep 2026"].n) == ("ok", 2.5, 4)
    assert (med["Jun 2026"].state, med["Jun 2026"].value) == ("ok", 2.0)
    assert (med["Mar 2026"].state, med["Mar 2026"].value, med["Mar 2026"].n) == ("few", None, 0)


def test_peers_stored_pieces_give_the_median_in_a_build():
    peers = {"members": [{"symbol": f"P{i}", "name": f"Peer {i}"} for i in range(4)], "basis": "industry"}
    inp = FX1.capture(industry=("Banks", "Private Sector Bank"), peers=peers)
    inp["sector_metrics"] = FX.sector_piece()

    def facts(sym):
        return {"symbol": sym, "region": "IN", "name": sym, "industry": ["Banks", "Private Sector Bank"], "bank": True, "roe": 12.0,
                "years": [{"year": "Mar 2026", "sales": 100.0, "profit": 10.0}], "market_cap": 1000.0, "pb": 2.0, "price": 10.0,
                "price_at": "2026-12-15", "unit": "₹ crore", "basis": "consolidated", "v": 11}

    def sector(sym):
        i = int(sym[1:])
        return {"sector_metrics": {"end": "2026-09-30", "metrics": {"gnpa_f": {"v": 1.0 + i}},
                                   "history": [{"end": "2026-06-30", "metrics": {"gnpa_f": {"v": 2.0 + i}}}]}}
    m = MB.build(inp, "x", MB.Readers(peer_facts=facts, peer_sector=sector))
    g = next(k for k in m.lens.kpis if k.id == "gnpa")
    med = {x.label: x for x in g.medians}
    assert (med["Sep 2026"].value, med["Sep 2026"].n, med["Jun 2026"].value) == (2.5, 4, 3.5) and med["Mar 2026"].state == "few"
    assert g.family_median is None or g.family_median.value == 2.5


# ---------- segments by period ----------
def test_segments_by_period_mapped_to_the_taxonomy():
    inp = FX.rich()
    sg, gaps = SEG.segments(inp, "hospitals")
    assert sg.state == "ok" and [p.label for p in sg.periods] == ["Sep 2026", "Jun 2026"] and sg.taxonomy == "hospitals"
    rows = {r.name: r for r in sg.periods[0].segments}
    assert rows["Healthcare services"].mapped_to == "inpatient" and rows["Pharmacy distribution"].mapped_to is None   # ambiguous: no guess
    assert sg.periods[1].segments[0].share_pct == 55.0 and sg.periods[0].unit == "₹ crore" and sg.periods[0].source_ref.kind == "presentation"
    assert sg.families == {"hospitals": 100.0} and not gaps


def test_one_segment_named_only_and_nothing_stored():
    inp = FX1.capture()
    inp["segments"] = [{"name": "Cement", "share_pct": 100.0}]
    assert SEG.segments(inp, "cement")[0].state == "one_segment"
    inp["segments"] = [{"name": "Retail", "share_pct": None}, {"name": "Wholesale", "share_pct": None}]
    sg, gaps = SEG.segments(inp, "banks")
    assert sg.state == "not_disclosed" and sg.periods and any(g.why == "not_disclosed" for g in gaps)
    sg, gaps = SEG.segments(FX1.capture(), "cement")
    assert sg.state == "not_read_yet" and sg.periods == [] and gaps[0].why == "not_read_yet"
    inp = FX1.capture()
    inp["kpi_collect"] = {"asked": ["segments"], "held": [{"key": "segments", "why": "fewer than two segments with their revenue"}]}
    sg, _ = SEG.segments(inp, "cement")
    assert sg.state == "not_disclosed" and "fewer than two segments" in sg.note


# ---------- the family, settled by revenue (every company) ----------
ITC_SPLIT = [{"name": "FMCG - Cigarettes", "share_pct": 40.0}, {"name": "FMCG - Others", "share_pct": 26.0},
             {"name": "Agri Business", "share_pct": 24.0}, {"name": "Paperboards, Paper & Packaging", "share_pct": 10.0}]


def test_a_company_with_a_third_of_revenue_outside_its_family_is_diversified_and_keeps_its_family():
    inp = FX1.capture(themes=[{"theme": "FMCG", "layer": "Cigarette and tobacco manufacturers"}], industry=("Diversified FMCG",))
    inp["segments"] = ITC_SPLIT
    fp = F.pick(inp)
    assert fp.family == "fmcg" and fp.diversified and "34% of its stated segment revenue is outside fmcg" in fp.evidence[0].text
    inp["segments"] = [{**s, "share_pct": None} for s in ITC_SPLIT]                # no stated shares: nothing decided
    assert not F.pick(inp).diversified
    hul = [{"name": "Home Care", "share_pct": 36.0}, {"name": "Beauty & Wellbeing", "share_pct": 21.0},
           {"name": "Personal Care", "share_pct": 17.0}, {"name": "Foods", "share_pct": 24.0}, {"name": "Others", "share_pct": 2.0}]
    inp["segments"] = hul
    assert not F.pick(inp).diversified


def test_revenue_decides_between_a_theme_layer_and_another_family():
    inp = FX1.capture(themes=[{"theme": "Capital goods", "layer": "Other capital good companies"}], industry=("Electrical Equipment",))
    inp["segments"] = [{"name": "Solar EPC", "share_pct": 80.0}, {"name": "Electric vehicle leasing", "share_pct": 20.0}]
    assert F.pick(inp).family == "capital_goods"                                   # an EPC contractor's revenue is capital goods'
    inp["segments"] = [{"name": "Solar power generation", "share_pct": 80.0}, {"name": "EPC", "share_pct": 20.0}]
    fp = F.pick(inp)
    assert fp.family == "power" and "80% of its stated segment revenue is in power" in fp.evidence[0].text
    inp["segments"] = [{"name": "Solar power generation", "share_pct": 40.0}]       # less than SPLIT_WHOLE stated: nothing decided
    assert F.pick(inp).family == "capital_goods"


def test_related_families_are_one_business():
    msft = [{"name": "Productivity and Business Processes", "share_pct": 42.0}, {"name": "Intelligent Cloud", "share_pct": 42.0},
            {"name": "More Personal Computing", "share_pct": 16.0}]
    inp = FX1.capture(themes=[{"theme": "Software", "layer": "Broad software platforms and cloud applications"}],
                      industry=("Services", "Services-Prepackaged Software"))
    inp["segments"] = msft
    fp = F.pick(inp)
    assert fp.family == "software" and not fp.diversified


@pytest.mark.parametrize("slug", FX1.slugs())
def test_every_golden_company_keeps_its_family(slug):
    want = {"gensoleng": "capital_goods"}.get(slug, FX1.companies()[slug]["family"])
    assert F.pick(FX1.golden(slug)).family == want


# ---------- the lens files' "company" blocks ----------
# every family has its block (cement's released with the owner's OK, 16 Dec)
HELD: set[str] = set()


def test_every_lens_family_has_a_whole_company_block():
    raw = lens.load_raw()
    assert len(raw) == 33          # (changed on purpose, rel217: paper and packaging); (changed on purpose, rel213: medical devices apart from hospitals); (changed on purpose, lens200: seven new lens families, each with its company block)
    for name, d in raw.items():
        assert isinstance(d.get("company"), dict) or name in HELD, name
        assert lens.problems(d, name) == [], name
    assert lens.company_block("banks")["skip"] == ["working_capital", "cash", "capex", "balance"]
    assert lens.company_block("insurance")["pages"] == ["insurers"] and lens.company_block("metals")["valuation_basis"] == "ev_ebitda"
    assert {f: lens.company_block(f)["valuation_basis"] for f in ("banks", "nbfc", "insurance", "it_services", "hospitals")} == {
        "banks": "pb", "nbfc": "pb", "insurance": "pb", "it_services": "pe", "hospitals": "ev_ebitda"}
