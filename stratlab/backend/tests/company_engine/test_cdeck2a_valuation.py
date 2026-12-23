"""cdeck2a (company plan 3.3 Valuation, pages 12 and 13; S2): the multiples at each month end with their median and p10-p90, dividend yield
and payout, and the reverse-valuation grid: arithmetic over named inputs only, labelled "not a forecast", never a single value."""
import pytest

from app.company_engine.contracts import CompanyModel, from_json, to_json
from app.company_engine.figures import kept
from app.company_engine.gates import company as G
from app.company_engine.model import build as MB
from app.company_engine.model import valuation as V
from app.theme_engine.contracts import Aggregate
from tests.company_engine import cdeck1a_fixtures as FX1
from tests.company_engine import cdeck2a_fixtures as FX


@pytest.fixture(scope="module")
def rich():
    return MB.build(FX.rich(), "x")


def test_the_reverse_grid_is_hand_checked_arithmetic():
    # 40 times earnings now, 20 at the exit, 10% a year for 10 years: (2 x 1.1^10)^(1/10) - 1 = 17.8951%
    assert V.implied_growth(40.0, 20.0, 10.0) == pytest.approx(17.8951, abs=1e-4)
    assert V.implied_growth(20.0, 20.0, 12.0) == pytest.approx(12.0, abs=1e-9)          # the multiple held: growth equals the rate
    assert V.implied_growth(-5.0, 20.0, 10.0) is None and V.implied_growth(10.0, 0.0, 10.0) is None


def test_the_month_end_band_of_every_multiple(rich):
    h = rich.valuation.history
    assert set(h) == {"pe", "pb", "ev_ebitda", "div_yield"} and all(b.state == "ok" for b in h.values())
    pe = h["pe"]
    assert pe.months == 120 and pe.since == "2016-12-28" and pe.until == "2026-11-30"          # the daily closes' month end
    close = next(c.price for c in rich.price.closes_month_end if c.date == "2026-11-30")      # December still trading: not in the band
    # Nov 2026: the close over the four quarters' EPS known by then (Dec 2025 to Sep 2026: 0.34 + 0.35 + 0.36 + 0.37 = 1.42)
    assert pe.current.value == pytest.approx(close / 1.42, abs=0.01)
    vals = sorted(p.value for p in pe.series)
    assert pe.median.value == pytest.approx((vals[59] + vals[60]) / 2, abs=0.01)
    assert pe.p10.value <= pe.median.value <= pe.p90.value and pe.excluded == 0
    assert "four quarters" in pe.basis and "test candles" in pe.basis
    # book value a share: net worth over the shares (Mar 2026: 610 / 10 = 61, known from 30 May 2026)
    assert h["pb"].current.value == pytest.approx(close / 61.0, abs=0.01)
    # dividend a share: EPS 2.1 x 30% payout = 0.63, over the close
    assert h["div_yield"].current.value == pytest.approx(0.63 / close * 100, abs=0.01)


def test_what_the_price_assumes_with_the_own_median(rich):
    a = rich.valuation.assumes
    assert a.state == "ok" and a.metric == "pe" and a.grows == "profit" and a.note == V.NOTE and a.years == 10
    # changed on purpose, R211: the company's own low and high stand beside its median (one exit multiple was one column across the page)
    assert list(a.exits) == ["own_median", "own_low", "own_high"] and a.discount_rates == [10.0, 12.0, 14.0]
    assert a.exits["own_low"].value < a.exits["own_median"].value < a.exits["own_high"].value
    assert [(g.discount_rate, g.exit_basis) for g in a.grid] == [(r, k) for k in a.exits for r in (10.0, 12.0, 14.0)]
    own = a.exits["own_median"].value
    assert a.grid[0].implied_growth_10y == pytest.approx(V.implied_growth(40.0, own, 10.0), abs=1e-4)
    assert a.start.value == 40.0 and set(a.company_history) == {"3y", "5y", "10y"} and any("not counted" in x for x in a.inputs_named)
    assert from_json(CompanyModel, to_json(rich)) == rich


def test_the_family_median_is_an_exit_when_four_peers_give_one(rich):
    peers = rich.peers.model_copy(update={"enough": True, "aggregates": {
        "pe": Aggregate(id="peers:pe", metric="pe", method="median", value=25.0, n=5, of=5),
        # cfix191: the family median beside the company's five years is the peers' five-year profit growth, kept under the company's
        # own id (model/peers.OWN_KEY); it was their three-year growth ("profit_3y") under a five-year label
        "profit_cagr_5y": Aggregate(id="peers:profit_cagr_5y", metric="profit_cagr_5y", method="median", value=11.0, n=5, of=5)}})
    a = V.assumes(rich.valuation, "hospitals", False, rich.statements, rich.ratios, peers, rich.valuation.history)
    assert list(a.exits) == ["family_median", "own_median"] and len(a.grid) == 6 and a.family_median.value == 11.0
    assert a.grid[0].implied_growth_10y == pytest.approx(V.implied_growth(40.0, 25.0, 10.0), abs=1e-4)
    # rel206: where new shares part growth a share from growth in all, the peers' median (of total growth) is not printed beside it
    more = rich.statements.model_copy(deep=True)
    more.lines["shares"] = [fv.model_copy(update={"value": fv.value * 1.5}) if i >= len(more.lines["shares"]) - 3 else fv
                            for i, fv in enumerate(more.lines["shares"])]
    b = V.assumes(rich.valuation, "hospitals", False, more, rich.ratios, peers, rich.valuation.history)
    assert b.per_share and b.family_median is None and list(b.exits) == ["family_median", "own_median"]
    assert b.company_history["5y"].value < a.company_history["5y"].value


def test_a_lenders_grid_grows_book_value_at_a_cost_of_equity():
    inp = FX.rich()
    inp["page_facts"]["industry"] = ["Banks", "Private Sector Bank"]
    inp["themes"], inp["kpi_collect"] = [], None                 # a hospital split would decide the family by revenue
    m = MB.build(inp, "x")
    a = m.valuation.assumes
    assert m.header.family == "banks" and a.metric == "pb" and a.grows == "book" and "ev_ebitda" not in m.valuation.history
    assert a.state == "ok" and a.start.value == 2.0 and any("cost of equity" in x for x in a.inputs_named)
    # book value growth delivered: net worth 610 on 580 over 3 years
    assert a.company_history["3y"].value == pytest.approx(((610 / 580) ** (1 / 3) - 1) * 100, abs=1e-3)


def test_a_short_or_missing_history_is_said():
    inp = FX.rich()
    inp["kept"]["closes"] = kept.closes_piece(None, FX.month_end_bars(months=20), FX.AS_OF)
    m = MB.build(inp, "x")
    pe = m.valuation.history["pe"]
    assert pe.state == "short" and pe.months == 20 and "the band needs 36" in pe.note
    assert m.valuation.assumes.state == "not_read_yet" and "no exit multiple" in m.valuation.assumes.why
    m = MB.build(FX1.capture(long_piece=FX1.long_piece()), "x")
    lead = m.valuation.history[m.lens.valuation_basis]
    assert list(m.valuation.history) == ["ev_ebitda"] and lead.state == "not_read_yet" and lead.series == []
    assert any(g.section == "valuation" and "month-end history" in g.what for g in m.data_gaps)
    assert any(g.section == "assumes" for g in m.data_gaps)


def test_a_loss_month_is_left_out_and_counted():
    st = MB.build(FX1.capture(long_piece=FX1.long_piece()), "x").statements
    lines = dict(st.lines)
    lines["eps"] = [fv.model_copy(update={"value": -1.0}) if fv.period.label == "Mar 2020" else fv for fv in lines["eps"]]
    st = st.model_copy(update={"lines": lines})
    closes = [(f"2020-{m:02d}-28", 30.0) for m in range(6, 13)]
    b = V.band("pe", closes, st, [], "EXAMPLE", "")
    assert b.excluded == 7 and b.state == "not_meaningful" and b.series == []


def test_the_rich_model_passes_the_k_gates(rich):
    r = G.report(rich, FX.rich())
    assert r.counts["P0"] == 0, [f.message for f in r.findings if f.severity == "P0"]
