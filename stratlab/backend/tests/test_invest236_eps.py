"""A company that files quarters has its P/E and EPS on its last four quarters: 12- and 16-week quarters, a 53-week year, a fourth quarter given
only inside the year; a stored page from before that reading is built again once; and no page says a quarterly filer "reports yearly"."""
import json
import time
from datetime import date, timedelta

import pytest

from app import screens, stock_pages
from app.data_rules import FIGURE_RULE
from app.intel import routes, sec


def _facts(rows):
    return {"us-gaap": {"EarningsPerShareDiluted": {"units": {"USD/shares": [
        {"start": s, "end": e, "val": v, "filed": e, "form": "10-Q", "fy": 2026, "fp": "Q1"} for s, e, v in rows]}}}}


def _year(first: date, weeks, eps, nine_months=True, fourth=False):
    """One fiscal year's facts: each quarter alone, the year so far (or not), the year; the fourth alone only with `fourth`."""
    rows, at, total = [], first, 0.0
    for n, (w, v) in enumerate(zip(weeks, eps)):
        end = at + timedelta(days=7 * w - 1)
        total += v
        if n < 3 or fourth:
            rows.append((at.isoformat(), end.isoformat(), v))
        if n in (1, 2) and nine_months:
            rows.append((first.isoformat(), end.isoformat(), round(total, 2)))
        if n == 3:
            rows.append((first.isoformat(), end.isoformat(), round(total, 2)))
        at = end + timedelta(days=1)
    return rows, at


@pytest.mark.parametrize("weeks", [(13, 13, 13, 13), (13, 13, 13, 14), (12, 12, 12, 16), (12, 12, 12, 17), (16, 12, 12, 12), (12, 12, 12, 17)])
@pytest.mark.parametrize("nine", [True, False])
def test_the_last_four_quarters_are_used_whatever_the_weeks(weeks, nine):
    one, nxt = _year(date(2024, 9, 2), weeks, (4.0, 4.5, 4.9, 6.7), nine)
    two, after = _year(nxt, (weeks[0],), (5.6,), nine)
    q = sec.quarterly(_facts(one + two), sec.EPS, "USD/shares")
    year_end = (nxt - timedelta(days=1)).isoformat()
    assert len(q) == 5 and q[year_end] == pytest.approx(6.7)
    got = sec.eps_ttm(_facts(one + two), "USD", year_end, {year_end: 20.1})
    assert got["basis"] == "ttm" and got["value"] == pytest.approx(4.5 + 4.9 + 6.7 + 5.6)


def test_a_year_with_a_quarter_missing_gives_no_made_up_fourth():
    rows, nxt = _year(date(2024, 9, 2), (13, 13, 13, 13), (4.0, 4.5, 4.9, 6.7), False)
    end = (nxt - timedelta(days=1)).isoformat()
    q = sec.quarterly(_facts([r for r in rows if r[2] != 4.5]), sec.EPS, "USD/shares")
    assert end not in q


OLD = {"region": "US", "years": [{"year": "Aug 2026", "sales": 280000.0, "profit": 9200.0}], "v": stock_pages.FACTS_VERSION, "pe_basis": "year", "pe_end": "2026-08-30", "price": 900.0, "pe": 43.4, "eps": 20.76, "market_cap": 399000.0,
       "eps_q": {"2026-02-15": 4.58, "2026-05-10": 4.93, "2026-11-22": 5.66}}


def test_a_page_built_before_the_reading_is_built_again_once():
    assert stock_pages.eps_rule_due(OLD)
    assert not stock_pages.eps_rule_due({**OLD, "eps_rule": sec.EPS_RULE})
    assert not stock_pages.eps_rule_due({**OLD, "pe_basis": "ttm"})
    assert not stock_pages.eps_rule_due({**OLD, "eps_q": None})             # a yearly filer
    assert not stock_pages.eps_rule_due({**OLD, "region": "IN"})
    now = time.time()
    stored = lambda f: {"ts": now - 2 * stock_pages.UNREAD_FRESH, "price_ts": now + 9e5, "facts": f}   # noqa: E731
    assert not stock_pages.fresh(stored(OLD), "US", now)
    assert stock_pages.fresh(stored({**OLD, "eps_rule": sec.EPS_RULE, "fig_rule": FIGURE_RULE}), "US", now)          # (as every build now writes)


def test_the_screens_sweep_builds_it_first(monkeypatch):
    now = time.time()
    rows = [("stocks:page:US:AAA", {"ts": now - 90000, "facts": {**OLD, "symbol": "AAA", "name": "A"}}),
            ("stocks:page:US:BBB", {"ts": now - 90000, "facts": {**OLD, "symbol": "BBB", "name": "B", "eps_rule": sec.EPS_RULE, "fig_rule": FIGURE_RULE}})]
    rows = [(k, json.dumps(v)) for k, v in rows]
    monkeypatch.setattr(screens.db, "all_settings_with_prefix", lambda p: rows if p == "stocks:page:US:" else [])
    old = screens.build_index("US", store=False)["_old"]
    assert old.get("AAA", 0) >= screens.BEHIND_FIRST and "BBB" not in old


def test_the_words_are_true_of_the_company(monkeypatch):
    page = {"region": "US", "symbol": "X", "quote": {"price": 900.0}, "market_cap": 1e9,
            "metrics": [{"title": "Valuation", "items": [{"label": "P/E", "value": 40.0, "unit": "x"}, {"label": "EPS TTM", "value": 20.0, "unit": "money"}]}]}
    said = lambda f: (monkeypatch.setattr(routes, "public_facts", lambda r, s: f),                                      # noqa: E731
                      " ".join(str(i.get("note")) for g in routes.with_public_eps("US", page)["metrics"] for i in g["items"]))[1]
    assert "yearly" not in said({**OLD, "eps_rule": 1}) and "four quarters in a row" in said({**OLD, "eps_rule": 1})
    assert "reports yearly" in said({**OLD, "eps_q": None})
