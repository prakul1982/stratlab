"""hist201: the lens pages draw each measure over its stored quarters with the family median in each.

- a measure with three or more periods is a panel of a small-multiples chart: the company's line, its latest point labelled, the family's
  median in each period dashed where three or more companies hold it (a gap where fewer do, never a value filled in);
- a chart's latest point is the same figure its page's tile or table prints as the latest; a title states only periods its page draws (W7);
- with fewer than three periods a page keeps its tiles and table and says plainly how many periods are stored;
- a measure's line is on one basis (never standalone and consolidated in one line);
- the HDFCBANK fixture of a real presentation's stated quarters (hist201_fixtures) draws CASA over seven period ends."""
from __future__ import annotations

import pytest

from app.company_engine import contracts as K
from app.company_engine.docs import deck
from app.company_engine.figures import sector
from app.company_engine.gates import reading, run
from app.theme_engine.lens import library as lens
from app.theme_engine.viz import multiples
from tests.company_engine import fake_company as F
from tests.company_engine import fake_company2 as F2

MEDIAN_OK = {"gnpa": [1.9, 1.85, 1.8, 1.75], "nnpa": [0.6, 0.58, 0.55, 0.52], "casa": [35.0, 34.6, 34.2, 34.0]}


def bank_with_medians() -> K.CompanyModel:
    """The eight-quarter bank of the deck fixtures with its family's median in each period: "ok" (four companies) in the latest four,
    "few" (two) before."""
    m = F2.bank_full()
    kpis = []
    for k in m.lens.kpis:
        meds = MEDIAN_OK.get(k.id)
        if meds:
            vals = k.values
            ms = [K.KpiMedian(label=v.period.label, end=v.period.end, n=2, state="few", members=["A", "B"]) for v in vals[:-4]]
            ms += [K.KpiMedian(label=v.period.label, end=v.period.end, value=x, n=4, state="ok", members=["A", "B", "C", "D"])
                   for v, x in zip(vals[-4:], meds)]
            k = k.model_copy(update={"medians": ms, "family_median": None})
        kpis.append(k)
    return m.model_copy(update={"lens": m.lens.model_copy(update={"kpis": kpis})})


def bank_short(n: int) -> K.CompanyModel:
    """The bank with `n` periods of each of its measures."""
    qs = F.QUARTERS[-n:]
    kp = [F.kpi("gnpa", "Gross NPA", "%", [1.3, 1.2][-n:], qs), F.kpi("nnpa", "Net NPA", "%", [0.4, 0.37][-n:], qs),
          F.kpi("credit_cost", "Credit cost", "%", [0.5, 0.45][-n:], qs), F.kpi("casa", "CASA ratio", "%", [33.0, 32.0][-n:], qs),
          F.kpi("cet1", "CET1 ratio", "%", [17.0, 18.0][-n:], qs), F.kpi("roa", "ROA", "%", [1.7, 1.8][-n:], qs),
          F.kpi("nim", "Net interest margin", "%", [3.3, 3.2][-n:], qs)]
    m = F.bank()
    return m.model_copy(update={"lens": K.CompanyLens(family="banks", valuation_basis="pb", kpis=kp)})


def _section(spec, sid):
    return next(s for s in spec.sections if s.id == sid)


def _blocks(sec, kind):
    return [b for b in sec.blocks if b.kind == kind]


@pytest.fixture(scope="module")
def full():
    m = bank_with_medians()
    return m, deck.build(m)


def test_a_lender_page_draws_the_family_median_in_each_period_a_gap_where_fewer_than_three_hold_it(full):
    _m, spec = full
    g = next(g for b in _section(spec, "lenders_quality").blocks if b.meta.get("groups") for g in b.meta["groups"] if g["key"] == "gnpa")
    line = g["median_line"]
    assert len(line) == len(g["points"]) == 8
    assert line[:4] == [None] * 4 and [c["ref"] for c in line[4:]] == [f"kpi:gnpa:median@{p}" for p in F.QUARTERS[-4:]]
    assert "dashed line is the family median" in next(b for b in _section(spec, "lenders_quality").blocks if b.meta.get("groups")).how_to_read


def test_a_chart_s_latest_point_is_its_table_s_and_its_tile_s_latest_figure(full):
    _m, spec = full
    for sec in spec.sections:
        if sec.kind not in ("lens", "lenders_quality", "lenders_funding", "lenders_capital"):
            continue
        tables = {r["key"]: r["cells"] for b in sec.blocks if b.kind == "table" and b.id != "lender_returns" for r in b.rows}
        tiles = {t["value"].get("ref", "").partition("@")[0]: t["value"].get("ref") for b in sec.blocks
                 for t in (b.meta.get("tiles") or []) if isinstance(t.get("value"), dict)}
        for b in sec.blocks:
            for g in b.meta.get("groups") or []:
                last = g["points"][-1]["cell"]["ref"]
                cells = tables.get(g["key"]) or {}
                shown = [c["ref"] for k, c in cells.items() if k != "med" and isinstance(c, dict) and c.get("ref")]
                assert not shown or shown[-1] == last, (sec.id, g["key"], shown[-1], last)
                assert tiles.get(f"kpi:{g['key']}", last) == last


def test_no_title_states_a_period_its_page_does_not_draw(full):
    m, spec = full
    assert [f for f in run.docs(m, spec).findings if f.code == "W7"] == []
    page = {"sections": [{"id": "lenders_quality", "headline_spans": [{"ref": "kpi:gnpa@Jun 2026", "text": "1.2%"},
                                                                     {"ref": "kpi:gnpa:median@Jun 2026", "text": "1.8%"}],
                          "blocks": [{"kind": "visual", "meta": {"groups": [{"points": [{"cell": {"ref": "kpi:gnpa@Sep 2026"}}],
                                                                             "median_line": [{"ref": "kpi:gnpa:median@Sep 2026"}]}]}}]}]}
    got = reading.w7(page)
    assert [f.code for f in got] == ["W7"] and "kpi:gnpa@Jun 2026" in got[0].message          # the median is no measure of the company's


@pytest.mark.parametrize("n,words", [(1, "one period"), (2, "two periods")])
def test_with_fewer_than_three_periods_a_page_keeps_its_tiles_and_table_and_says_how_many_are_stored(n, words):
    spec = deck.build(bank_short(n))
    for sid in ("lenders_quality",):
        sec = _section(spec, sid)
        assert not [b for b in sec.blocks if b.meta.get("groups")]          # no line drawn from too few points
        assert [b for b in sec.blocks if b.meta.get("tiles")] and _blocks(sec, "table")
        said = next(b for b in sec.blocks if b.id == f"{sid}_table").excluded_note     # the note line under the table
        assert words in said.lower() and "fills as quarters are read" in said and not any(ch.isdigit() for ch in said)


def test_the_renderer_draws_the_median_through_the_periods_that_hold_it_and_never_between_a_gap():
    pts = [{"label": q, "value": v, "display": f"{v}%"} for q, v in zip(F.QUARTERS[-5:], [1.4, 1.3, 1.25, 1.2, 1.1])]
    med = [{"value": 1.9, "display": "1.9%"}, None, {"value": 1.8, "display": "1.8%"}, {"value": 1.75, "display": "1.75%"}, {"value": 1.7, "display": "1.7%"}]
    sc = multiples.small_multiples([{"name": "Gross NPA", "points": pts, "median_line": med}], w=6.0, h=3.0, shared=False)
    dashed = [i for i in sc.items if getattr(i, "role", "") == "median"]
    assert len(dashed) == 2                     # Sep-Dec 2025 has no median: the Jun 2025 point stands alone, no line through the gap
    sc2 = multiples.small_multiples([{"name": "Gross NPA", "points": pts}], w=6.0, h=3.0, shared=False)
    assert not [i for i in sc2.items if getattr(i, "role", "") == "median"]      # a theme chart carries none: drawn as before


def test_a_measure_s_line_is_on_one_basis_its_latest_known_point_s():
    kpi = next(k for k in lens.get("banks").kpis if k.id == "casa")
    pt = lambda end, v, b: {"end": end, "v": v, "value": f"{v}%", "basis": b, "source": {"at": "2026-10-17", "url": "u"}}   # noqa: E731
    rec = {"series": {"casa": [pt("2025-12-31", 30.0, "consolidated"), pt("2026-03-31", 34.0, "standalone"), pt("2026-06-30", 33.0, ""),
                               pt("2026-09-30", 32.0, "standalone")]}}
    got = sector.kpi_history(kpi, None, {"kpi_collect": rec}, None)
    assert [(p.period.label, p.value) for p in got] == [("Mar 2026", 34.0), ("Jun 2026", 33.0), ("Sep 2026", 32.0)]
    assert got[0].basis == "standalone"
    peer = sector.peer_history(kpi, {"kpi_collect": rec})
    assert sorted(peer) == ["2026-03", "2026-06", "2026-09"]


def test_the_hdfcbank_fixture_of_a_real_presentation_s_quarters_draws_casa_over_seven_period_ends():
    from app.company_engine import serve
    from app.company_engine.model import build as MB
    from tests.company_engine import hist201_fixtures as HF
    inp = HF.hdfc_inputs()
    b = serve.build(inp["region"], inp["symbol"], built_at="2026-12-16T00:00:00+00:00", inputs=inp, readers=MB.Readers())
    casa = next(k for k in b.model.lens.kpis if k.id == "casa")
    assert [(p.period.label, p.value) for p in casa.history] == [("Sep 2023", 38.0), ("Mar 2024", 38.0), ("Mar 2025", 35.0), ("Dec 2025", 34.0),
                                                                 ("Mar 2026", 34.0), ("Jun 2026", 32.0), ("Sep 2026", 32.0)]
    assert casa.values[0].period.label == "Sep 2026" and casa.history[-1].value == casa.values[0].value     # the card's latest
    assert {p.source.as_of for p in casa.history} == {"2026-07-18", "2026-10-17"}
    fund = _section(b.spec, "lenders_funding")
    g = next(g for x in fund.blocks for g in (x.meta.get("groups") or []))
    assert g["key"] == "casa" and g["points"][-1]["cell"]["ref"] == "kpi:casa@Sep 2026"
    quality = _section(b.spec, "lenders_quality")
    # (changed on purpose, web205: the note says only what the block holds, never a promise beside a drawn chart)
    assert "One period of its asset quality measures has been read so far, so none of them is drawn over time here" in next(x for x in quality.blocks if x.id == "lenders_quality_table").excluded_note
    r = run.whole(b, b.spec)
    assert r.counts["P0"] == 0 and not [f for f in r.findings if f.code == "W7"]
