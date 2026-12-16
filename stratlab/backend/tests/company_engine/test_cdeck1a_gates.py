"""cdeck1a (company plan section 7, gates K1-K10): each check passes on a model built the engine's way and fails on the fault it is there
to catch. A P0 is an F and blocks publishing; the grade is the theme engine's."""
import pytest

from app.company_engine.contracts import Restated
from app.company_engine.figures import long as L
from app.company_engine.gates import company as G
from app.company_engine.model import build as MB
from app.company_engine.model import ratios as R
from app.theme_engine.contracts import Aggregate
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine.test_cdeck1a_identity import peer_facts, peers_input


@pytest.fixture(scope="module")
def built():
    inp = FX.capture(long_piece=FX.long_piece(), peers=peers_input(6), themes=[{"theme": "Hospitals", "layer": "Large multi-specialty hospital networks"}])
    return inp, MB.build(inp, readers=MB.Readers(peer_facts=peer_facts({})))


def codes(m, inp=None):
    return [(f.code, f.severity) for f in G.run(m, inp)]


def test_a_model_built_the_engines_way_passes_every_k_check(built):
    inp, m = built
    assert m.peers.enough and m.statements.source.kind == L.LONG_KIND and m.ownership.quarters
    r = G.report(m, inp)
    assert r.findings == [] and r.grade == "A" and r.passed and r.stage == "company"
    assert G.report(m).grade == "incomplete"                     # K1 and K9 untested without the inputs: never graded A-C


def test_k1_a_figure_off_the_stored_source(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.statements.lines["sales"][-1].value = 999.0
    assert ("K1", "P0") in codes(bad, inp)
    page = FX.capture()                                          # the stored page's 5 years reproduce too
    assert not [c for c in codes(MB.build(page), page) if c[0] == "K1"]


def test_k2_a_series_on_two_bases(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.statements.lines["profit"][3].basis = "standalone"
    assert ("K2", "P0") in codes(bad, inp)
    bad = m.model_copy(deep=True)
    bad.quarterly.basis = "standalone"
    assert ("K2", "P0") in codes(bad, inp)


def test_k3_a_label_not_from_its_period_end_and_an_unmarked_part_year(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.statements.years[-1].label = "FY26"
    assert ("K3", "P0") in codes(bad, inp)
    bad = m.model_copy(deep=True)
    bad.statements.years[-1].months = 15
    assert ("K3", "P0") in codes(bad)


def test_k4_a_ratio_not_from_ratios_py(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.ratios.values["sales_cagr_3y"].value = 12.0
    assert ("K4", "P0") in codes(bad, inp)
    bad = m.model_copy(deep=True)
    bad.quarterly.quarters[-1].sales_yoy = 1.0
    assert ("K4", "P0") in codes(bad, inp)


def test_k5_a_restated_year_not_marked(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.statements.restated = [Restated(year="Mar 2024", line="sales", before=185.0, now=190.0)]
    assert ("K5", "P1") in codes(bad, inp)
    p = FX.long_piece()
    p["restated"] = [{"year": "Mar 2024", "line": "sales", "before": 185.0, "now": 190.0, "seen_at": "2026-12-12"}]
    good_in = FX.capture(long_piece=p)
    assert not [c for c in codes(MB.build(good_in), good_in) if c[0] == "K5"]


def test_k6_a_median_from_too_few_peers_or_the_company_itself(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.peers.members = bad.peers.members[:3]
    assert ("K6", "P0") in codes(bad, inp)
    bad = m.model_copy(deep=True)
    bad.peers.members[0].symbol = "EXAMPLE"
    assert ("K6", "P0") in codes(bad, inp)
    bad = m.model_copy(deep=True)
    bad.peers.aggregates["roce"] = Aggregate(id="x", metric="roce", method="median", value=1.0, members=["EXAMPLE"])
    assert ("K6", "P0") in codes(bad, inp)
    few = MB.build(FX.capture(peers=peers_input(2)))
    assert not few.peers.enough and few.peers.aggregates == {} and not [c for c in codes(few) if c[0] == "K6"]


def test_k7_a_lender_shown_ebitda_and_a_kpi_out_of_range_counted():
    g = FX.golden("hdfcbank")
    m = MB.build(g)
    assert not [c for c in codes(m, g) if c[0] == "K7"]
    bad = m.model_copy(deep=True)
    bad.statements.lines["ebitda"][-1] = bad.statements.lines["sales"][-1].model_copy(update={"key": "ebitda"})
    assert ("K7", "P0") in codes(bad, g)
    bad = m.model_copy(deep=True)
    k = next(x for x in bad.lens.kpis if x.id == "gnpa")
    k.values[0] = k.values[0].model_copy(update={"value": 99.0})
    assert ("K7", "P0") in codes(bad, g)


def test_k8_holdings_that_do_not_add_up(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.ownership.quarters[-1].public = 5.0                       # 50 + 20 + 15 + 5 = 90
    assert ("K8", "P1") in codes(bad, inp)


def test_k9_figures_older_than_the_latest_results_not_said(built):
    inp, m = built
    late = FX.fresh(inp)
    late["filings"]["results"]["past"].insert(0, "2027-01-20")
    assert ("K9", "P0") in codes(m, late)
    rebuilt = MB.build(late)
    assert rebuilt.header.figures_before == "2027-01-20" and not [c for c in codes(rebuilt, late) if c[0] == "K9"]


def test_k10_a_demerger_year_not_marked_and_marked(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.header.demerger_on = "2025-10-01"
    found = codes(bad, inp)
    assert ("K10", "P1") in found
    good = bad.model_copy(deep=True)
    good.statements.not_comparable = L.not_comparable_years(good.statements.years, [("2025-10-01", "demerger")])
    good.ratios = R.compute(good.statements, False, ["2025-10-01"])
    assert not [c for c in codes(good, inp) if c[0] in ("K10", "K4")]


def test_any_p0_is_an_f_that_does_not_pass(built):
    inp, m = built
    bad = m.model_copy(deep=True)
    bad.statements.lines["sales"][-1].value = 999.0
    r = G.report(bad, inp)
    assert r.grade == "F" and not r.passed and r.counts["P0"] >= 1
