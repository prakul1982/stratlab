"""cdeck1a (company plan sections 8, 10 and 12): a CompanyModel built from each golden company's frozen inputs, with no AI and no read
beyond them: zero K P0, every family KPI carried with a value or the reason it has none, nothing invented where the inputs are empty
(long history, segments, report cards and sector figures were null in the 16 Dec captures; gold196's 19 Dec recapture holds most of them,
and each check below reads what its own capture holds); the leak test (A, B, A byte-identical) and the build's memory budget."""
import tracemalloc

import pytest

from app.company_engine import contracts as K
from app.company_engine.gates import company as G
from app.company_engine.model import build as MB
from app.theme_engine import hashing
from app.theme_engine.lens import library as lens
from tests.company_engine import cdeck1a_fixtures as FX

BUILT_AT = "2026-12-16T00:00:00+00:00"
MEMORY_BUDGET = 120 * 1024 * 1024          # plan 10: a build's peak added memory
# the family picker's answer where it differs from the plan's guess in companies.json, each for the reason its stored inputs give
# (open questions for the owner in the lane report, never forced): GENSOL's only theme layer and its industry are capital goods'
PICKED = {"gensoleng": "capital_goods"}


@pytest.fixture(scope="module")
def models():
    return {s: (FX.golden(s), MB.build(FX.golden(s), BUILT_AT)) for s in FX.slugs()}


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_company_builds_with_no_k_p0(models, slug):
    inp, m = models[slug]
    r = G.report(m, inp)
    assert r.counts["P0"] == 0, [f.message for f in r.findings]
    assert r.grade in ("A", "B"), [f.message for f in r.findings]
    assert K.from_json(K.CompanyModel, K.to_json(m)) == m


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_golden_companys_family_and_evidence(models, slug):
    inp, m = models[slug]
    want = FX.companies()[slug]
    assert m.header.family == PICKED.get(slug, want["family"])
    assert m.header.family_evidence and all(e.text for e in m.header.family_evidence)
    assert m.lens.family == m.header.family


@pytest.mark.parametrize("slug", FX.slugs())
def test_each_family_kpi_is_carried_with_a_value_or_the_reason(models, slug):
    _inp, m = models[slug]
    spec = lens.get(m.header.family, m.header.region)              # (R211: a US company's by its US lens)
    assert spec is not None and [k.id for k in m.lens.kpis] == [k.id for k in spec.kpis]
    for k in m.lens.kpis:
        assert len(k.values) == 1
        if k.status == "populated":
            assert k.values[0].value is not None and k.gap is None and k.values[0].source.kind
        else:
            assert k.values[0].value is None and k.gap in ("not_read_yet", "not_disclosed", "source_unavailable") and k.values[0].flags
            assert any(g.section == "lens" and g.what.startswith(f"{k.name} ({k.id})") for g in m.data_gaps)


def test_the_stored_sector_measures_reach_the_model(models):
    def val(slug, kid):
        k = next(x for x in models[slug][1].lens.kpis if x.id == kid)
        return k.values[0].value if k.status == "populated" else None
    assert (val("hdfcbank", "gnpa"), val("hdfcbank", "cet1"), val("hdfcbank", "casa"), val("hdfcbank", "nim")) == (1.11, 18.87, 32.0, 3.16)
    assert (val("bhartiartl", "subscribers"), val("bhartiartl", "churn"), val("bhartiartl", "data_per_user")) == (377.224, 2.9, 36.5)
    assert val("hdfclife", "solvency") == 1.8 and val("sunpharma", "us_share") == 29.0 and val("msft", "rpo_growth_q") == 71.6        # (R211: its US lens's name)


@pytest.mark.parametrize("slug", FX.slugs())
def test_what_is_not_stored_is_said_never_invented(models, slug):
    inp, m = models[slug]
    if not inp.get("long_piece") and not (inp.get("long") or {}).get("page"):
        assert len(m.statements.years) <= 5 and m.statements.source.kind == "page"
        assert any(g.section == "financials" and "5 years stored" in g.what for g in m.data_gaps) or len(m.statements.years) < 5
        assert all(fv.value is None for fv in m.statements.lines["capex"])
    if not inp.get("segments"):
        assert m.segments.periods == [] and m.segments.state == "not_read_yet"
    if not inp.get("report_card"):
        assert m.management.promises == [] and any(g.section == "management" and "report card" in g.what for g in m.data_gaps)
    if not inp.get("business"):
        assert m.business.summary is None and any(g.section == "business" for g in m.data_gaps)
    # (changed on purpose, gold196: recaptured inputs 19 Dec) the captures now keep the deep dive's daily closes (kept.closes.daily), which
    # figures/price reads when the server's candles (prices.bars) are not held: only with neither stored are the closes empty and said so
    kept_daily = (((inp.get("kept") or {}).get("closes") or {}).get("daily")) if isinstance(inp.get("kept"), dict) else None
    if not (inp.get("prices") or {}).get("bars") and not kept_daily:
        assert m.price.closes == [] and any("daily closes" in g.what for g in m.data_gaps)
    assert not m.peers.enough and m.peers.aggregates == {}       # the captures hold the peers' names, not their figures
    assert len({(g.section, g.what, g.why) for g in m.data_gaps}) == len(m.data_gaps)


def test_a_report_cards_score_is_never_kept(models):
    _inp, m = models["sunpharma"]
    assert m.management.promises and "score" not in K.to_json(m.management)
    assert {p.result for p in m.management.promises} <= {"met", "missed", "pending", "unchecked"}


def test_leak_a_then_b_then_a_is_byte_identical():
    a1 = hashing.canonical(MB.build(FX.golden("apollohosp"), BUILT_AT))
    MB.build(FX.golden("hdfcbank"), BUILT_AT)
    MB.build(FX.golden("msft"), BUILT_AT)
    a2 = hashing.canonical(MB.build(FX.golden("apollohosp"), BUILT_AT))
    assert a1 == a2
    later = MB.build(FX.golden("apollohosp"), "2027-01-01T00:00:00+00:00")
    assert hashing.model_hash(later) == hashing.model_hash(MB.build(FX.golden("apollohosp"), BUILT_AT))


def test_a_build_leaves_its_inputs_as_they_were():
    inp = FX.golden("hdfcbank")
    before = hashing.canonical(inp)
    MB.build(inp, BUILT_AT)
    assert hashing.canonical(inp) == before


def test_a_builds_peak_memory_is_within_budget():
    inp = FX.golden("hdfcbank")
    MB.build(FX.fresh(inp), BUILT_AT)                            # libraries and the lens files loaded once, outside the measure
    tracemalloc.start()
    try:
        MB.build(inp, BUILT_AT)
        MB.build(FX.capture(long_piece=FX.long_piece()), BUILT_AT)
        _cur, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < MEMORY_BUDGET, peak
