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
