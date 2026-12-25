"""Release 235 (the owner, 25 Dec 2026): /streak-alternative, for people who tested strategies on Zerodha's Streak."""
import re

import pytest
from fastapi.testclient import TestClient

from app import main, plans, stock_pages, streak_page
from app.config import settings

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
    assert did["Place the order"] == did["Work inside Kite"] == "No" and did["Scan for shares"] == "Partly"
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


def test_it_is_in_the_footer_of_the_pages_the_server_draws(monkeypatch):
    monkeypatch.setattr(settings, "PUBLIC_SITE_URL", SITE)
    assert f'<a href="{SITE}/streak-alternative">Streak alternative</a>' in stock_pages._foot()
