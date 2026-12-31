"""gold196: the 15 golden companies' inputs recaptured from production on 19 Dec (8 named quarters, segments, document reads, the
collector's reads, long statements, kept closes and filings). The richer inputs showed seven deck defects, each fixed as a rule for every
company:

- a segment split listing a subtotal beside its parts ("Apollo HealthCo (total)" with its offline and online parts) counted it twice and
  marked APOLLOHOSP diversified, its hospital measures turned off (family.without_subtotals);
- a figure matched by name ("Total customer base (consolidated)") was taken over the sector collector's read of the KPI itself ("Mobile
  subscribers") for the same quarter (theme_engine/figures/measures.pick);
- a KPI read only from the monthly sales filings, with those filings not stored, printed "not disclosed" once other sources were stored
  (figures/sector._why);
- a description with a figure in its last sentence was dropped whole from the cover and the business page (opening._about);
- a three-line description beside the rating letters' AI line pushed the cover's "About this deck" table to the appendix (opening.cover);
- one check standing out left the flags page 29% drawn, the table of checks run sent to the appendix whole (sections/flags);
- the results filings' extra rows pushed the other changes off the "What changed" page (sections/changes), and three short named risks
  drew a page under half full (sections/risks, base.under_half)."""
from __future__ import annotations

from datetime import date

import pytest

from app.company_engine import family as F
from app.company_engine import serve
from app.company_engine.docs import deck
from app.company_engine.docs.sections import base as B
from app.company_engine.docs.sections import flags as FL
from app.company_engine.gates import reading as W
from app.company_engine.gates import run
from app.company_engine.model import build as MB
from app.theme_engine.contracts import SourceRef, to_json
from app.theme_engine.figures import kpi_catalog as KC
from app.theme_engine.figures import measures as M
from app.theme_engine.gates.layout import laid_out
from tests.company_engine import cdeck1a_fixtures as FX
from tests.depth210_expect import but_for, others

BUILT_AT = "2026-12-16T00:00:00+00:00"


def _built(slug):
    c = FX.companies()[slug]
    return serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers())


def _sec(js, sid):
    return next((s for s in js["sections"] if s["id"] == sid), None)


def _blocks_on(js, sid):
    _p, pg, _r, _a = laid_out(js)
    return [pl.block for p in pg.pages if p.section == sid and p.kind != "appendix" for pl in p.placements]


# ---------- segments: a subtotal is not a segment ----------
def test_a_subtotal_beside_its_parts_is_left_out_and_the_shares_restated():
    segs = [{"name": "Hospitals", "share_pct": 35.8}, {"name": "Pharmacy - Offline", "share_pct": 26.5},
            {"name": "Pharmacy - Online", "share_pct": 3.7}, {"name": "Pharmacy (total)", "share_pct": 30.1}, {"name": "Clinics", "share_pct": 3.9}]
    got = F.without_subtotals(segs)
    assert [s["name"] for s in got] == ["Hospitals", "Pharmacy - Offline", "Pharmacy - Online", "Clinics"]
    assert [s["share_pct"] for s in got] == [51.2, 37.9, 5.3, 5.6]
    # a grand total row is one too; a business named "Total ..." whose share is no sum of others stays; no total, nothing changes
    assert [s["name"] for s in F.without_subtotals([{"name": "A", "revenue": 60}, {"name": "B", "revenue": 40},
                                                     {"name": "Total", "revenue": 100}])] == ["A", "B"]
    keep = [{"name": "Total Gas", "share_pct": 20.0}, {"name": "Oil", "share_pct": 50.0}, {"name": "Power", "share_pct": 30.0}]
    assert F.without_subtotals(keep) == keep
    plain = [{"name": "A", "share_pct": 70.0}, {"name": "B", "share_pct": 30.0}]
    assert F.without_subtotals(plain) == plain


def test_a_row_of_another_cut_is_left_out_of_a_mix_over_the_whole():
    segs = [{"name": "Cars", "share_pct": 47.8}, {"name": "UVs", "share_pct": 40.2}, {"name": "Vans", "share_pct": 6.3},
            {"name": "LCV", "share_pct": 1.8}, {"name": "Other makers", "share_pct": 3.9}, {"name": "Exports", "share_pct": 15.5}]
    assert [s["name"] for s in F.without_subtotals(segs)] == ["Cars", "UVs", "Vans", "LCV", "Other makers"]
    two = [{"name": "A", "share_pct": 60.0}, {"name": "B", "share_pct": 50.0}, {"name": "C", "share_pct": 10.0}]
    assert F.without_subtotals(two) == two                      # no one row makes it whole: nothing is guessed
    m = MB.build(FX.golden("maruti"), BUILT_AT)
    assert abs(sum(r.share_pct for r in m.segments.periods[0].segments) - 100) < 0.5


def test_apollo_is_read_as_one_hospitals_business_with_its_measures_on():
    m = MB.build(FX.golden("apollohosp"), BUILT_AT)
    assert m.header.family == "hospitals" and not m.header.diversified
    assert m.segments.families == {"hospitals": 100.0}
    names = [r.name for r in m.segments.periods[0].segments]
    assert not any("(total)" in n for n in names) and abs(sum(r.share_pct for r in m.segments.periods[0].segments) - 100) < 0.5
    got = {k.id: k for k in m.lens.kpis}
    assert got["occupancy"].status == "populated" and got["beds_op"].status == "populated"


# ---------- the collector's read of the KPI itself first ----------
def _m(name, value, unit, key=""):
    return M.Measure(name, None, value, unit, date(2026, 9, 30), "quarter", SourceRef(kind="document_read", ref="x"), "", True, 2, None, key)


def test_the_collectors_read_of_a_kpi_comes_before_a_total_matched_by_name():
    kpi = KC.BY_KEY["subscribers"]
    got = M.pick(kpi, [_m("Total customer base (consolidated)", 692579, "thousand"), _m("Mobile subscribers", 377.224, "million", "subscribers")])
    assert got.value == 377.224 and got.state == "ok"
    alone = M.pick(kpi, [_m("Total customer base (consolidated)", 692579, "thousand"), _m("Mobile subscribers", 377.224, "million")])
    assert alone.value == 692.579                       # read by name alone, the total is still the total
    m = MB.build(FX.golden("bhartiartl"), BUILT_AT)
    assert next(k for k in m.lens.kpis if k.id == "subscribers").values[0].value == 377.224


# ---------- a monthly KPI whose filings are not stored ----------
def test_a_monthly_kpi_with_its_filings_not_stored_is_not_stored_yet_not_undisclosed():
    m = MB.build(FX.golden("maruti"), BUILT_AT)
    # (changed on purpose, depth210: the quarter's units its document read states are read now, so the monthly measure with its filings not stored is
    # its electric share; and a presentation's measure no read ever asked its presentation for is not stored yet, never "not disclosed")
    ev = next(k for k in m.lens.kpis if k.id == "ev_share")
    assert ev.gap == "not_read_yet" and "monthly sales filings" in ev.values[0].flags[0]
    assert "looked for in the read of its own documents" in ev.values[0].flags[0]
    other = next(k for k in m.lens.kpis if k.id == "market_share")
    assert other.gap == "not_read_yet" and "has not been read for it" in other.values[0].flags[0]


# ---------- the description ----------
def test_a_descriptions_sentences_before_a_figure_are_kept():
    b = _built("msft")
    js = to_json(b.spec)
    rows = {r["key"]: r for r in next(x for x in _sec(js, "cover")["blocks"] if x["id"] == "about")["rows"]}
    words = rows["about"]["cells"]["text"]["text"]
    assert words.startswith("Microsoft sells cloud services") and "$" not in words and "331" not in words
    assert any(x["id"] == "how_it_earns" for x in _sec(js, "business")["blocks"])


@pytest.mark.parametrize("slug", ["sunpharma", "voltas"])
def test_the_cover_keeps_its_table_beside_the_tiles(slug):
    b = _built(slug)
    js = to_json(b.spec)
    assert _blocks_on(js, "cover") == ["cover_tiles", "about"]
    cover = next(r for r in next(x for x in _sec(js, "cover")["blocks"] if x["id"] == "about")["rows"] if r["key"] == "about")
    biz = next(r for x in _sec(js, "business")["blocks"] if x["id"] == "how_it_earns" for r in x["rows"] if r["key"] == "summary")
    short, whole = cover["cells"]["text"]["text"], biz["cells"]["text"]["text"]
    # (changed on purpose, ov r1's one gate: Sun Pharma's words make a claim of their own, so its plain sentence stands on both pages, whole on the cover)
    assert (len(short) < len(whole) or len(whole) < 160) and whole.startswith(short.rstrip(".")) and short.endswith(".")            # the business page prints it whole (changed on purpose, ov r1: a cut that stands as a sentence ends as one)
    assert not [f for f in W.w6(js) if f.subject == "company:page 1"]


def test_a_cover_that_fits_keeps_its_whole_description():
    b = _built("tcs")
    js = to_json(b.spec)
    cover = next(r for r in next(x for x in _sec(js, "cover")["blocks"] if x["id"] == "about")["rows"] if r["key"] == "about")
    biz = next(r for x in _sec(js, "business")["blocks"] if x["id"] == "how_it_earns" for r in x["rows"] if r["key"] == "summary")
    assert cover["cells"]["text"]["text"] == biz["cells"]["text"]["text"]


# ---------- the flags page with one card ----------
def test_a_flags_page_of_one_card_keeps_the_checks_run():
    b = _built("tcs")
    spec = deck.build(b.model, audience="admin")
    js = to_json(spec)
    fl = _sec(js, "flags")
    ids = [x["id"] for x in fl["blocks"]]
    assert ids[0] == "flags_out" and len(fl["blocks"][0]["meta"]["items"]) < B.CARDS_MIN
    body = next(x for x in fl["blocks"] if x["id"] == "flags_all")
    assert not body["meta"].get("appendix") and len(body["rows"]) <= FL.BODY_ROWS
    assert body["rows"][0]["cells"]["out"]["text"] == "Yes"                 # what stands out first
    assert "flags_all" in _blocks_on(js, "flags")
    more = next((x for x in fl["blocks"] if x["id"] == "flags_more"), None)
    assert more is None or more["meta"].get("appendix")
    assert len(body["rows"]) + (len(more["rows"]) if more else 0) == len(b.model.flags)
    # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
    assert W.w6(js) == [] and but_for(run.whole(b, spec)).grade == "A"


# ---------- short cards lead no page ----------
def test_under_half_reads_a_short_list_of_cards():
    from app.theme_engine.docs import spec as S
    short = S.visual("icons", "x", "X", {"items": [{"title": {"text": "A"}, "text": {"text": "One line."}}] * 3, "cols": 1}, "", min_h=2.4)
    long = S.visual("icons", "x", "X", {"items": [{"title": {"text": "A"}, "text": {"text": "A longer line of words. " * 12}}] * 5,
                                        "cols": 1}, "", min_h=2.4)
    assert B.under_half(short) and not B.under_half(long)


# ---------- the bar the owner set for the switch ----------
@pytest.mark.parametrize("slug", FX.slugs())
def test_every_golden_deck_has_no_p0_and_grades_a_or_b_for_both_readers(slug):
    b = _built(slug)
    for spec in (b.spec, deck.build(b.model, audience="admin")):
        r = run.whole(b, spec)
        assert r.counts["P0"] == 0 and r.grade in ("A", "B"), (slug, r.grade, r.score, [(f.code, f.subject) for f in r.findings])
        # (changed on purpose, depth210: W8 lists the industry pages the captured inputs leave mostly without figures; all else as before)
        assert [f for f in others(r.findings) if f.code.startswith("W")] == [], slug
