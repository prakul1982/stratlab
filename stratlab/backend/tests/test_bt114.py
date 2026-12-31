"""bt114 (report 025 and 026): the backtest's tax estimate sets losses off and carries them forward as the Tax report does, and
the unseen-years and nearby-settings checks are about the return above buying and holding. Each test fails on main."""
import pytest

from app.engine import costs as C

T0 = "T00:00:00+05:30"


def trade(entry, exit_, pnl):
    return {"entry_t": entry + T0, "exit_t": exit_ + T0, "pnl": pnl, "qty": 0, "entry": 0, "exit": 0}


# ---------- 025: loss set-off and carry-forward ----------
def test_a_loss_is_carried_forward_for_eight_years_and_no_longer():
    # a ₹1,00,000 short-term loss sold in FY 2016-17, a ₹50,000 short-term gain sold in FY 2025-26 (9 years on): the loss has lapsed,
    # so 20% of ₹50,000 = ₹10,000 is due (main carried it for ever and said ₹0)
    lapsed = [trade("2016-07-01", "2016-08-01", -100_000), trade("2025-06-02", "2025-07-01", 50_000)]
    assert C.tax_estimate("in_eq", lapsed)["amount"] == pytest.approx(10_000)
    # sold in FY 2017-18 (8 years before FY 2025-26): still set off, nothing due
    held = [trade("2017-07-01", "2017-08-01", -100_000), trade("2025-06-02", "2025-07-01", 50_000)]
    assert C.tax_estimate("in_eq", held)["amount"] == 0


def test_intraday_is_its_own_speculative_bucket_with_four_years():
    # opened and closed on one day: speculative business income. A ₹30,000 intraday loss in FY 2025-26 doesn't reduce the tax on a
    # ₹50,000 short-term gain (main netted it: ₹4,000 instead of ₹10,000), and is set off only against later intraday profit
    trades = [trade("2025-06-02", "2025-06-02", -30_000), trade("2025-07-01", "2025-08-01", 50_000)]
    got = C.tax_estimate("in_eq", trades)
    assert got["amount"] == pytest.approx(10_000)
    assert got["years"][0]["speculative"] == -30_000
    # next year ₹50,000 intraday profit, ₹30,000 absorbed: ₹20,000 income at the slab rate, not in the figure
    later = trades + [trade("2026-06-01", "2026-06-01", 50_000)]
    again = C.tax_estimate("in_eq", later)
    assert again["amount"] == pytest.approx(10_000)
    assert again["years"][-1]["speculative_taxable"] == 20_000
    assert any("carried forward for 4 years" in s for s in again["steps"])
    # five years on, the intraday loss has lapsed
    late = [trade("2025-06-02", "2025-06-02", -30_000), trade("2030-06-03", "2030-06-03", 50_000)]
    assert C.tax_estimate("in_eq", late)["years"][-1]["speculative_taxable"] == 50_000


def test_intraday_runs_give_the_speculative_steps_and_no_tax_figure():
    got = C.tax_estimate("in_eq_mis", [trade("2025-06-02", "2025-06-02", -30_000), trade("2026-06-01", "2026-06-01", 50_000)])
    assert got["amount"] is None and "speculative" in got["note"]
    assert got["years"][-1]["speculative_taxable"] == 20_000
    assert any("set off ₹30,000" in s for s in got["steps"])


def test_the_steps_are_in_plain_words_year_by_year():
    # FY 2024-25: ₹1,90,000 long-term gain (sold after 23 Jul 2024): ₹1.25 lakh exempt, ₹65,000 at 12.5% = ₹8,125 (the old estimate had no steps)
    got = C.tax_estimate("in_eq", [trade("2022-01-03", "2024-09-02", 190_000)])
    assert got["amount"] == pytest.approx(8_125)
    text = " ".join(got["steps"])
    assert "FY 2024-25" in text and "₹1,25,000 of long-term gains is exempt" in text and "estimated tax ₹8,125" in text


# ---------- 026: the checks are about the return above buying and holding ----------
from app.engine import verdict as V  # noqa: E402
from app.engine.hold import cumulative, exposure, span_return  # noqa: E402
from app.models import Strategy  # noqa: E402


def unseen(r2_pct, hold):
    # five closed trades in the unseen part adding up to r2_pct of ₹1,00,000
    trades = [{"pnl": r2_pct * 1000 / 5} for _ in range(5)]
    return V.unseen_check(trades, [], 100000, [False] * 5, [False] * 5, ("2020", "2022", "2022", "2023"), 10, hold=hold)


def test_unseen_passes_on_the_excess_over_buy_and_hold_not_on_a_profit():
    # Tata Steel: +25.0% on the unseen years while buying and holding made +54.6% there. Main: "passed, kept making money"
    got = unseen(25.0, 54.6)
    assert got["status"] == "fail" and "trailed buying and holding" in got["detail"] and "+25.0% against +54.6%" in got["detail"]
    assert got["data"]["hold"] == 54.6 and got["data"]["excess"] == pytest.approx(-29.6)
    # +10.0% against −5.0%: ahead of it
    assert unseen(10.0, -5.0)["status"] == "pass"
    # a loss smaller than buy and hold's loss is ahead of it too, and said as a loss
    lost = unseen(-2.0, -9.0)
    assert lost["status"] == "pass" and "lost money" in lost["detail"] and "but less than buying and holding" in lost["detail"]
    # a loss deeper than a gain of buy and hold's
    assert unseen(-2.0, 3.0)["status"] == "fail"
    # without a buy and hold figure (an older caller) the check is as it was
    assert V.unseen_check([{"pnl": 100.0}] * 5, [], 100000, [False] * 5, [False] * 5, ("2020", "2022", "2022", "2023"), 10)["status"] == "pass"


def test_nearby_counts_the_settings_that_beat_buy_and_hold(monkeypatch):
    # 25 settings all returning +25.0% (Tata Steel: "nearby passed 25/25") against buy and hold's +55.0%: none beat it
    s = Strategy(entry=[{"l": {"t": "ema", "p": 20}, "op": "xa", "r": {"t": "ema", "p": 50}}])
    cap = s.risk.capital
    monkeypatch.setattr(V, "simulate", lambda *a, **k: (None, [cap, cap * 1.25]))
    bars = [{"t": "2020-01-01", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}] * 5
    got = V.check_nearby(bars, s, 1, 1, "flat", None, True, 55.0)
    assert got["status"] == "fail" and got["data"]["beat"] == 0 and got["data"]["profitable"] == got["data"]["total"]
    assert "beat buying and holding (+55.0%)" in got["detail"] and "most trailed it" in got["detail"]
    # against buy and hold's −10.0% every one of them beats it
    ok = V.check_nearby(bars, s, 1, 1, "flat", None, True, -10.0)
    assert ok["status"] == "pass" and ok["data"]["beat"] == ok["data"]["total"]
    # no yardstick: made money, as before
    assert V.check_nearby(bars, s, 1, 1, "flat", None, True)["data"]["beat"] is None


def test_the_verdict_words_a_trailing_run_as_trailing_buy_and_hold():
    checks = [{"id": "unseen", "status": "fail", "data": {"hold": 54.6}}, {"id": "nearby", "status": "pass", "data": {"hold": 54.6}},
              {"id": "shuffle", "status": "pass"}, {"id": "sample", "status": "pass"}]
    v = V.decide(checks, 40, 25.0, Strategy(entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 1}}]), 1000, 3650, 54.6)
    assert v["verdict"] == "luck" and "it trailed buying and holding on the unseen part of the period" in v["summary"]
    assert v["headline"].endswith("trailed buy and hold on the unseen part of the period.")


def test_buy_and_hold_adds_stored_dividends_and_the_matched_line_scales_with_exposure():
    view = [{"t": f"2024-0{m}-01", "c": 100.0} for m in range(1, 7)]
    # a ₹5 dividend with its ex-date on 1 Mar: ₹100 → ₹100 + 5 = +5.0% over the six months at a flat price
    cum = cumulative(view, [("2024-03-01", 5.0), ("2023-12-01", 9.0)])        # the one before the start isn't counted
    assert cum == [0.0, 0.0, 5.0, 5.0, 5.0, 5.0]
    assert span_return(view, cum, 0, 5) == pytest.approx(5.0)
    # half the account in a position on average: half of buy and hold's return
    assert exposure([0, 50, 100, 50], [100, 100, 100, 100]) == pytest.approx(0.5)
    # a dividend over half the close is a split's mismatch, left out
    assert cumulative(view, [("2024-03-01", 80.0)])[-1] == 0.0


def test_backtest_reports_buy_and_hold_with_dividends_and_the_matched_line():
    from app.engine.core import backtest
    from tests.test_engine import bars_from
    s = Strategy(entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 0}}], exit=[{"l": {"t": "price"}, "op": "lt", "r": {"t": "num", "v": 0}}])
    bars = bars_from([100.0] * 40)
    price_only = backtest(bars, s, 5)
    assert price_only["stats"]["dividends"] == "not_stored" and price_only["stats"]["buy_hold_ret"] == pytest.approx(0.0)
    day = bars[20]["t"][:10]
    got = backtest(bars, s, 5, dividends=[(day, 2.0)])
    assert got["stats"]["dividends"] == "added" and got["stats"]["buy_hold_ret"] == pytest.approx(2.0)
    assert got["stats"]["buy_hold_price_ret"] == pytest.approx(0.0)
    assert 0 < got["stats"]["exposure"] <= 100
    assert got["stats"]["buy_hold_matched_ret"] == pytest.approx(got["stats"]["exposure"] / 100 * 2.0)
    assert len(got["buy_hold_matched"]) == len(got["buy_hold"])


def test_the_unseen_part_is_held_against_buying_and_holding_from_the_same_day():
    # lane T, 31 Dec 2026: a screen up 126.4% by the split added 71.0% of the START there, i.e. 31.4% on what it then held, while the
    # benchmark made 39.2% over the same days. "+71.0% against +39.2%, passed" compared two different bases.
    trades = [{"pnl": 126400.0}] + [{"pnl": 71000.0 / 5} for _ in range(5)]
    got = V.unseen_check(trades, [], 100000, [True] + [False] * 5, [False] * 6, ("2016", "2023", "2023", "2026"), 10, hold=39.2)
    assert got["status"] == "fail" and "+31.4% against +39.2%" in got["detail"]
    d = got["data"]
    assert round(d["unseen_ret"], 1) == 71.0 and round(d["unseen_own"], 1) == 31.4 and round(d["excess"], 1) == -7.8
    # after a loss before the split the same rule works the other way: 10% of the start is 20% of what was left
    down = V.unseen_check([{"pnl": -50000.0}] + [{"pnl": 2000.0}] * 5, [], 100000, [True] + [False] * 5, [False] * 6, ("2016", "2023", "2023", "2026"), 10, hold=15.0)
    assert down["status"] == "pass" and "+20.0% against +15.0%" in down["detail"]
