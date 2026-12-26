"""cdeck2a follow-ups (builder B's requests): the price line against its index and the results-day moves from the kept closes (page 17);
a filed lender figure dated by its filing, never one value under two periods; a segment's EBIT margin where disclosed; the valuation
page's multiple tile is the chart's last point."""
from datetime import date

from app.company_engine import serve
from app.company_engine.contracts import CompanyModel, from_json, to_json
from app.company_engine.docs import refs as R
from app.company_engine.figures import kept
from app.company_engine.figures import price as P
from app.company_engine.figures import sector as S
from app.company_engine.figures import segments as SEG
from app.company_engine.model import build as MB
from app.theme_engine.contracts import Close, FigureValue, Period, SourceRef
from app.theme_engine.docs import spec as SP
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck2a_fixtures as FX


# ---------- 1. the price against its index, and the results-day moves ----------
def test_the_kept_closes_fill_the_price():
    p, gaps = P.price(FX.rich())
    assert len(p.closes) == P.DAILY_KEEP and p.closes[-1].date == "2026-12-15"          # finished sessions only (kept before 16 Dec)
    assert all(date.fromisoformat(c.date).weekday() < 5 for c in p.closes)                   # sessions only
    assert len(p.closes_month_end) == P.MONTHS_KEEP and p.closes_month_end[-2].date == "2026-11-30"
    assert p.index_name == "NIFTY 50" and len(p.index_rebased) >= P.MONTHS_FROM               # the month ends: both hold 10 years
    first = p.closes_month_end[[c.date for c in p.closes_month_end].index(p.index_rebased[0].date)]
    assert p.index_rebased[0].price == first.price                                            # rebased to the share's close
    assert [(m.results_date, m.move_pct, m.index_move_pct) for m in p.results_moves] == [("2026-08-12", -1.95, 0.0),     # rel225: out at a time not known: over the day and the next
                                                                                           ("2026-11-04", 5.05, 0.0)]
    assert not any(g.section == "risks" for g in gaps)


def test_a_move_needs_closes_on_both_sides_of_the_day():
    cs = [Close(price=100.0, date="2026-01-02"), Close(price=110.0, date="2026-01-05"), Close(price=99.0, date="2026-03-02")]
    assert P._move(cs, "2026-01-03")["pct"] == 10.0                    # a Saturday: the next session against the one before
    assert P._move(cs, "2026-02-20") is None                     # the closes do not reach the day
    assert P._move(cs, "2026-01-02") is None                     # no session before it
    stored = [P.ResultsMove(results_date="2026-01-03", move_pct=7.0)]
    got = P.moves_from(["2026-01-03", "2026-02-20"], cs, [], stored)
    # rel225: the closes held first, by the app's one rule, with the sessions named (a stored move stood here without them)
    assert [(m.results_date, m.move_pct, m.index_move_pct, m.measured_from, m.measured_to) for m in got] == [("2026-01-03", 10.0, None, "2026-01-02", "2026-01-05")]


def test_with_no_index_kept_the_line_is_the_shares_alone_and_said():
    inp = FX.rich()
    del inp["kept"]["index"]
    p, gaps = P.price(inp)
    assert p.index_rebased == [] and p.index_name == "" and p.results_moves and p.results_moves[0].index_move_pct is None
    assert any("index's closes" in g.what for g in gaps) and any("index's move" in g.what for g in gaps)
    p, gaps = P.price(FX1.capture())
    assert p.closes == [] and p.closes_month_end == [] and any("daily closes" in g.what for g in gaps)


def test_a_daily_window_is_used_when_the_month_ends_are_few():
    inp = FX.rich()
    inp["kept"]["closes"] = kept.closes_piece(None, FX.daily_bars(), FX.AS_OF)
    p, _ = P.price(inp)
    assert len(p.closes_month_end) == 14 and p.index_rebased[0].date == p.closes[0].date     # the daily year, rebased at its start


def test_page_17_draws_the_price_against_its_index():
    b = serve.build("IN", "EXAMPLE", built_at="2026-12-16T00:00:00+00:00", inputs=FX.rich(), readers=MB.Readers())
    risk = next(s for s in b.spec.sections if s.kind == "risks")
    assert [x.id for x in risk.blocks][:1] == ["price_line"] and SP.c1(b.spec, b.model, R) == []


# ---------- 2. a filed figure dated by its filing ----------
def test_a_filed_figure_under_the_pages_year_label_is_dated_by_its_filing():
    src = SourceRef(kind="page", ref="IN:X")
    page = FigureValue(key="gnpa", value=1.11, unit="%", period=Period(label="Mar 2026", end="2026-03-31"), source=src)
    twin = FigureValue(key="gnpa_f", value=1.11, unit="%", period=Period(label="Sep 2026", end="2026-09-30"),
                       source=SourceRef(kind="sector_metrics", ref="IN:X:gnpa_f"))
    got = S.filed(page, {"gnpa": page, "gnpa_f": twin}, "gnpa")
    assert (got.key, got.period.end, got.source.kind) == ("gnpa", "2026-09-30", "sector_metrics")
    other = twin.model_copy(update={"value": 1.2})
    assert S.filed(page, {"gnpa": page, "gnpa_f": other}, "gnpa") is page       # a different value: the page's own year
    assert S.filed(page, {"gnpa": page}, "gnpa") is page


def test_a_banks_npa_is_shown_once_at_its_filing():
    m = MB.build(FX1.golden("hdfcbank"), "x")
    by = {k.id: k for k in m.lens.kpis}
    for kid in ("gnpa", "nnpa"):
        assert by[kid].values[0].period.end == "2026-09-30" and [p.period.label for p in by[kid].history] == ["Sep 2026"]
    assert [p.period.label for p in by["roa"].history] == ["Mar 2026", "Sep 2026"]          # two values, two periods: both kept


# ---------- 3. a segment's EBIT margin ----------
def test_a_segments_ebit_margin_where_disclosed():
    rows = SEG.rows_of([{"name": "Cement", "revenue": 800.0, "ebit": 120.0}, {"name": "Chemicals", "revenue": 200.0},
                        {"name": "Textiles", "revenue": 100.0, "ebit": 5.0, "ebit_margin": 4.8}], "cement")
    assert [r.ebit_margin for r in rows] == [15.0, None, 4.8]
    m = MB.build(FX.rich(), "x")
    assert from_json(CompanyModel, to_json(m)) == m and all(r.ebit_margin is None for p in m.segments.periods for r in p.segments)


# ---------- 4. the valuation page's tile is the chart's last point ----------
def test_the_multiples_tile_is_the_charts_last_point():
    b = serve.build("IN", "EXAMPLE", built_at="2026-12-16T00:00:00+00:00", inputs=FX.rich(), readers=MB.Readers())
    sec = next(s for s in b.spec.sections if s.kind == "valuation")
    line = next(x for x in sec.blocks if x.id == "multiple_years").meta["line"]
    tile = next(x for x in sec.blocks if x.id == "multiple_tiles").meta["tiles"][0]
    k = tile["value"]["ref"].split(":")[1].split("@")[0]
    band = b.model.valuation.history[k]
    # changed on purpose, rel247 (one multiple of today a deck): the line and the tile end at the cover's own multiple at its dated close; the latest month
    # end is the point before it
    assert tile["value"]["ref"] == f"val:{k}@close" and tile["value"]["value"] == line[-1]["value"] == getattr(b.model.valuation, k).value
    assert line[-2]["value"] == band.current.value and line[-1]["date"] == b.model.valuation.close.date
    assert R.display(b.model, tile["value"]["ref"]) == tile["value"]["text"]
