"""Release 235 (the owner, 25 Dec 2026): /streak-alternative, for people who tested strategies on Zerodha's Streak."""
import re

import pytest
from fastapi.testclient import TestClient

from app import main, plans, stock_pages, streak_page
from app.config import settings
from app.models import Strategy

SITE = "https://stratlab.studio"


@pytest.fixture
def page(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_SITE_URL", SITE)
    r = TestClient(main.app).get("/streak-alternative")
    assert r.status_code == 200 and "s-maxage" in r.headers["cache-control"]
    return r.text


def test_the_page_can_be_found_and_opens_the_test_that_needs_no_sign_in(page):
    assert f'<link rel="canonical" href="{SITE}/streak-alternative">' in page and 'content="index,follow"' in page
    assert f'href="{SITE}/?from=streak#try">Try a test, no sign-up</a>' in page
    assert len(re.search(r'<meta name="description" content="([^"]*)"', page).group(1)) <= 200
    assert TestClient(main.app).head("/streak-alternative").status_code == 200


def test_it_says_what_stratlab_does_not_do(page):
    did = {a: b for a, b, _ in streak_page.rows()}
    assert did["Place the order"] == did["Work inside Kite"] == "No" and did["Scan for shares"] == did["Get an alert"] == "Partly"
    assert "StratLab never places a real order" in page and "isn&#x27;t part of Zerodha" in page
    assert "Streak, Zerodha and Kite are their owners' names" in page and "not investment advice" in page


def test_its_limits_are_the_plans_own(page, monkeypatch):
    f = plans.PLANS["free"]
    assert f"Free: {f['backtests_per_month']} tests a month." in page and f"Free: one session for {f['live_trial_days']} trading days." in page
    assert f"Free: {f['stock_alerts']} at a time." in page
    monkeypatch.setitem(f, "backtests_per_month", 7)
    assert "Free: 7 tests a month." in streak_page.page_html()
    # what the page puts on a paid plan is on that plan
    assert "scans" not in f["features"] and "scans" in plans.PLANS["basic"]["features"]
    assert "options_backtest" not in plans.PLANS["basic"]["features"] and "options_backtest" in plans.PLANS["pro"]["features"]


def test_its_other_limits_are_read_from_the_code_that_sets_them(monkeypatch):
    """Release 236: a trader found the page said more than the product does (alerts, the checks on a group, how far back candles go, scans, paper options)."""
    from app import formula_screen, scan, stock_alerts
    from app.engine import verdict
    said = lambda: {a: c for a, _, c in streak_page.rows()}      # noqa: E731
    now = said()
    # how far back each candle size goes: the broker source's own limits, and a changed one changes the page
    assert "10 years on daily candles, 2 years on 1-hour, 1 year on 15-minute and 120 days on 5-minute" in now["Test buy and sell rules on a share"]
    monkeypatch.setitem(streak_page.KITE_MAX_DAYS, "5m", 90)
    assert "90 days on 5-minute" in said()["Test buy and sell rules on a share"]
    # a group of shares runs every check but nearby settings
    assert "single share it also tries nearby settings" in now["See if the result was luck"] and "four checks" not in now["See if the result was luck"]
    strategy = Strategy(entry=[{"l": {"t": "price"}, "op": "gt", "r": {"t": "num", "v": 20000}}])
    base = {"times": ["2024-01-01", "2024-01-02"], "trades": [], "open_trades": [], "equity": [], "stats": {"ret": 0.0, "buy_hold_ret": 0.0}}
    got = verdict.evaluate_portfolio(None, base, strategy, 30, 3650)
    assert [c["id"] for c in got["checks"] if c["detail"].startswith("Not run on a group")] == ["nearby"]
    # a person's own rules: the watchlist up to the scan's limit, or a ready-made group a scan reads whole; the 500-share groups aren't
    assert f"up to {scan.MAX} shares" in now["Scan for shares"] and "NIFTY 50." in now["Scan for shares"] and "500" not in now["Scan for shares"]
    monkeypatch.setattr(scan, "MAX", 20)
    assert "up to 20 shares, or a ready-made group as big as the NIFTY Bank." in said()["Scan for shares"]
    # what an alert on a share watches
    alert = now["Get an alert"]
    assert "20, 50, 100, 150 or 200-day average" in alert and f"RSI ({stock_alerts.RSI_PERIOD})" in alert
    assert "macd" not in stock_alerts.KINDS and not any("macd" in k for k in (*formula_screen.INDICATORS, *formula_screen.FUNCS))
    assert "RSI, moving averages or Supertrend" in alert and "formula_alerts" in plans.PLANS["basic"]["features"] - plans.PLANS["free"]["features"]
    monkeypatch.setattr(stock_alerts, "MA_PERIODS", (10, 30))
    assert "10 or 30-day average" in said()["Get an alert"]
    # paper options close the same day
    assert "same-day only" in now["Trade the rules on paper"]


def test_it_is_in_the_footer_of_the_pages_the_server_draws(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_SITE_URL", SITE)
    assert f'<a href="{SITE}/streak-alternative">Streak alternative</a>' in stock_pages._foot()
