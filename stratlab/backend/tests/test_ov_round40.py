"""The fresh round of 31 Dec 2026: one test a fault it found."""
from datetime import date

import pytest

from app import plans, screen_backtest


# ---------- a refusal names the plan that lifts it, not the reader's own ----------
def test_a_limit_points_at_the_plan_above_the_readers_own():
    for plan, up in (("free", "basic"), ("basic", "pro")):
        name = plans.PLANS[plan]["name"]
        for key in ("screens", "stock_alerts", "backtests_per_month", "watchlist_symbols", "holdings"):
            said = plans.limit_message(plan, key, f"Your {name} plan keeps {plans.PLANS[plan][key]}. Delete one to add another", "of them")
            assert plans.named_plan(said) == up, said
    assert plans.named_plan("The Basic plan keeps 10 indicators on a chart. Pro has no limit.") == "pro"
    # two plans that both do it: the smaller one's price
    assert plans.named_plan("Quarterly rebalancing is on Basic and Pro. Free rebalances monthly.") == "basic"
    assert plans.named_plan("Family portfolios are on Basic (1 member) and Pro (4 members).") == "basic"


@pytest.mark.parametrize("plan,years,want", [("free", 8, "basic"), ("free", 15, "pro"), ("basic", 15, "pro")])
def test_a_longer_screen_backtest_is_offered_on_a_plan_that_reaches_it(plan, years, want):
    limits = {"years": plans.PLANS[plan]["screen_backtest_years"], "quarterly": True}
    with pytest.raises(screen_backtest.PlanError) as e:
        screen_backtest.clean({"formula": "RSI > 50", "years": years}, limits, date(2026, 10, 28))
    said = str(e.value)
    assert plans.named_plan(said) == want, said
    assert said.startswith(f"Your plan tests the last {limits['years']} years.") and ("Basic goes" in said) == (want == "basic")


# ---------- a paper session's lowest point is said on its own market's clock ----------
@pytest.mark.parametrize("off,zone", [("+05:30", "IST"), ("-04:00", "ET"), ("-05:00", "ET"), ("+00:00", "UTC")])
def test_the_lowest_point_of_the_day_names_the_clock_its_time_is_on(off, zone):
    from app import risk
    trades = [[f"2026-10-15T10:05:00{off}", -500.0], [f"2026-10-15T14:00:00{off}", 400.0]]
    snap = {"id": "a", "name": "a", "instrument": {"currency": "USD" if zone != "IST" else "INR", "market": "IN" if zone == "IST" else "US"},
            "account": {"capital": 10000, "equity": 9900, "realised": -100.0, "trades": 2}, "closed": trades, "equity_curve": [], "started_at": f"2026-10-15T09:30:00{off}"}
    f = risk.summary([snap], today="2026-10-16")["currencies"][0]["deepest_fall"]
    assert (f["at"], f["zone"]) == ("10:05", zone)


# ---------- an options session on expiry day says so in words, with no computer date ----------
def test_the_expired_contracts_note_has_no_computer_date():
    import re
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.models import OptionStrategy
    from app.options.engine import Contracts, OptionsEngine
    s = OptionStrategy(underlying="NIFTY", legs=[{"side": "buy", "opt": "CE"}], timing={"entry": "09:30", "lastEntry": "15:35", "squareoff": "15:39"})
    e = OptionsEngine(s)
    rows = [{"opt": o, "strike": k, "symbol": f"N{k}{o}"} for o in ("CE", "PE") for k in (24950, 25000, 25050)]
    e.step(datetime(2026, 11, 3, 15, 45, tzinfo=ZoneInfo("Asia/Kolkata")), 25000.0, Contracts(rows, 75, "2026-11-03", "NFO"), {}, True)
    assert "expired" in e.note and not re.search(r"\d{4}-\d\d", e.note)


# ---------- "Value it yourself" names what is missing, not a price the page shows ----------
def test_the_value_tab_names_only_what_is_missing():
    from app.dcf_inputs import inputs
    view = {"symbol": "X", "currency": "INR", "numbers": {"years": [{"year": "Mar 2026", "sales": 100.0}]}, "snapshot": {"price": 339.65, "market_cap_cr": None}}
    assert inputs({}, view)["why"].startswith("Its market value isn't stored")
    assert inputs({}, {**view, "snapshot": {"price": None, "market_cap_cr": 500.0}})["why"].startswith("Its price isn't stored")
    assert inputs({}, {**view, "snapshot": {}})["why"].startswith("Its price or market value isn't stored")
