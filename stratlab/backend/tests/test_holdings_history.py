"""My Holdings through the year (holdings_history.py): the quantity and cost behind each day, and whose days they are."""
import pytest

from app import closes
from app import holdings_history as H

DAYS = ["2026-10-19", "2026-10-20", "2026-10-21", "2026-10-22"]


@pytest.fixture(autouse=True)
def store(monkeypatch):
    kept = {}
    monkeypatch.setattr(closes.db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(closes.db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    closes.clear()
    yield
    closes.clear()


def t(sym, d, side, qty, price):
    return {"symbol": sym, "d": d, "side": side, "qty": qty, "price": price}


def row(sym, qty, avg, value, market="IN"):
    return {"symbol": sym, "market": market, "qty": qty, "avg": avg, "invested": qty * avg if avg else None, "value": value}


def test_steps_follow_the_trades_and_end_at_the_pages_own_figures():
    trades = [t("A", "2026-01-05", "B", 10, 100), t("A", "2026-02-05", "B", 10, 200), t("A", "2026-03-05", "S", 5, 300)]
    assert H.steps(trades, 15, 166.67) == [["2026-01-05", 10, 1000.0], ["2026-02-05", 20, 3000.0], ["2026-03-05", 15, round(15 * 166.67, 2)]], "first in, first out: 5 at 100 left"
    assert H.steps(trades, 40, 166.67) is None, "the file holds more than the trades bought"
    assert H.steps(trades, 15, 400) is None, "the cost isn't the trades'"
    assert H.steps([t("A", "2026-01-05", "S", 5, 300)], 5, 300) is None, "sold what these files never bought"
    assert H.steps([], 5, 300) is None and H.steps(trades, 15, None) is None


def _world():
    keep = closes.Keeper("2026-10-22")
    keep.add("A", [{"t": d, "c": c} for d, c in zip(DAYS, (100, 101.5, 103, 99))])
    keep.add("LATE", [{"t": d, "c": c} for d, c in zip(DAYS[2:], (50, 52.25))])
    keep.add_index("nifty50", dict(zip(DAYS, (25000, 25100, 25200, 25050))))
    closes.save("IN", keep, "2026-10-22")


def test_the_stored_closes_of_a_few_stocks_come_back_day_by_day():
    _world()
    got = closes.lines("IN", ["A", "LATE", "NOBODY"], ["nifty50", "sp500"])
    assert got["days"] == DAYS and got["s"] == {"A": [100, 101.5, 103, 99], "LATE": [None, None, 50, 52.25]}
    assert got["i"] == {"nifty50": [25000, 25100, 25200, 25050]}


def test_each_holding_day_by_day_and_what_has_no_price_is_named():
    _world()
    read = []

    def chart(region, sym):
        read.append((region, sym))
        if sym == "ETF":
            return {"candles": [{"t": "2026-10-20T00:00:00", "c": 10}, {"t": "2026-10-22", "c": 11}]}
        raise RuntimeError("no prices")
    rows = [row("A", 10, 100, 990), row("LATE", 4, 50, 209), row("ETF", 100, 10, 1100), row("GONE", 1, 5, None), row("FREE", 3, None, 30), row("AAPL", 1, 200, 230, "US")]
    got = H.build(rows, None, [t("A", "2026-10-20", "B", 10, 100)], closes.lines, chart)
    assert got["days"] == DAYS and got["traded"] == 1
    assert got["stocks"]["IN:A"] == {"c": [100, 101.5, 103, 99], "steps": [["2026-10-20", 10, 1000]]}
    assert got["stocks"]["IN:LATE"] == {"c": [None, None, 50, 52.25]}
    assert got["stocks"]["IN:ETF"] == {"c": [None, 10, 10, 11]}, "a fund the closes don't hold is read from its chart, a day without a close at the last one"
    assert got["left_out"] == ["AAPL", "FREE", "GONE"], "no rupee rate, no buy price, no price at all"
    assert got["index"] == [{"key": "nifty50", "name": "NIFTY 50", "c": [25000, 25100, 25200, 25050]}]
    assert sorted(read) == [("IN", "ETF"), ("IN", "GONE")]


def test_charts_are_read_for_a_few_only_and_no_closes_draws_nothing():
    _world()
    read = []
    rows = [row(f"E{i}", 1, 10, 10 + i) for i in range(H.CHARTS + 5)]
    H.build(rows, None, [], closes.lines, lambda g, s: read.append(s) or {})
    assert len(read) == H.CHARTS
    assert H.build(rows, None, [], lambda g, s, k: {"days": [], "s": {}, "i": {}}, lambda g, s: {})["days"] == []


def test_an_answer_is_kept_until_the_holdings_change():
    _world()
    H._cache.clear()
    rows, calls = [row("A", 10, 100, 990)], []

    def lines_of(*a):
        calls.append(a)
        return closes.lines(*a)
    H.answer("u-hist", rows, None, [], lines_of, lambda g, s: {})
    H.answer("u-hist", [{**rows[0], "value": 1000}], None, [], lines_of, lambda g, s: {})
    assert len(calls) == 1, "a price moving doesn't read the closes again"
    H.answer("u-hist", [row("A", 11, 100, 990)], None, [], lines_of, lambda g, s: {})
    H.answer("u-other", rows, None, [], lines_of, lambda g, s: {})
    assert len(calls) == 3
    for n in range(H.KEPT + 5):
        H.answer(f"u-{n}", rows, None, [], lines_of, lambda g, s: {})
    assert len(H._cache) == H.KEPT


def test_every_holding_a_plan_keeps_is_in_the_line():
    """31 Dec 2026: an account of 199 stocks had its line and "Money put in" from the largest 100, and the page said the other 99 had no price."""
    keep = closes.Keeper("2026-10-22")
    rows = []
    for i in range(300):
        keep.add(f"S{i}", [{"t": d, "c": 10.0 + i} for d in DAYS])
        rows.append(row(f"S{i}", 1, 10, 10 + i))
    closes.save("IN", keep, "2026-10-22")
    got = H.build(rows, None, [], closes.lines, lambda g, s: {})
    assert len(got["stocks"]) == 300 and got["left_out"] == []
