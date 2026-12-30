"""web246, page 75: the X-ray's picture: each day's worth, the same money in the index, and how far under its best (xray_line.py)."""
import pytest

from app import money_mf_behaviour, xray, xray_line as L

DAYS = ["2026-01-05", "2026-02-02", "2026-03-02", "2026-04-01", "2026-05-04", "2026-06-01"]
A = [100, 120, 90, 110, 130, 125]
INDEX = [1000, 1100, 1000, 1050, 1200, 1250]
CHARTS = {"A": A, "^NSEI": INDEX, "^CRSLDX": [500, 500, 500, 500, 500, 500], "USA": [10, 11, 12, 13, 14, 15], "^GSPC": INDEX}


def chart(region, sym, rng):
    return {"candles": [{"t": d, "c": c} for d, c in zip(DAYS, CHARTS[sym])]} if sym in CHARTS else {"candles": []}


def row(sym, qty, avg, price, market="IN", via=None):
    return {"symbol": sym, "name": sym, "market": market, "qty": qty, "avg": avg, "invested": qty * avg, "value": qty * price, "sector": "Banks", "kind": "stock", "via": via}


def t(sym, d, side, qty, price):
    return {"symbol": sym, "d": d, "side": side, "qty": qty, "price": price}


TRADES = [t("A", DAYS[0], "B", 10, 100), t("A", DAYS[3], "B", 10, 110)]
VIEW = {"rows": [row("A", 20, 105, 125)], "usd_inr": 90.0}
ITEMS = [{"symbol": "A", "market": "IN", "since": DAYS[5]}]
DIVS = [{"sym": "A", "cur": "INR", "d": DAYS[4], "amount": 200.0}]


def line(level="pro", view=VIEW, items=ITEMS, mfd=None, trades=TRADES, paid=DIVS, now="2026-06-01", **k):
    return L.against(level, view, items, mfd or {}, trades, paid, chart, now=now, **k)


def test_each_day_is_the_shares_held_then_and_the_last_is_the_pages_own_value():
    got = line()
    assert got["days"] == DAYS and got["first"] == DAYS[0]
    assert got["value"] == [1000, 1200, 900, 2200, 2600, 2500]
    assert got["put_in"] == [1000, 1000, 1000, 2100, 1900, 1900], "a dividend is money taken out"
    n50 = got["index"][0]
    # 1,000 at 1,000 buys 1 unit; 1,100 at 1,050 buys 1.0476 more; the 200 dividend at 1,200 sells 0.1667
    assert n50["values"] == [1000, 1100, 1000, 2150, 2257.14, 2351.19]
    assert got["covers"]["stocks_trades"] == 1 and got["flat"] == []


def test_the_rates_are_the_xirr_cards_own():
    card = xray.build("pro", VIEW, ITEMS, {}, TRADES, DIVS, chart, {}, now="2026-06-01")["xirr"]["india"]
    got = line()["block"]
    # (changed on purpose, 30 Dec 2026: the card also lists the cash flows its rate is worked from)
    assert {k: v for k, v in card.items() if k not in ("covers", "moves")} == got
    assert line(divs=True)["index"][0]["values"][-1] == xray.index_twin([(DAYS[0], -1000), (DAYS[3], -1100), (DAYS[4], 200)], list(zip(DAYS, INDEX)), DAYS[5])["end_value"]
    assert line(divs=False)["block"]["xirr"] < got["xirr"], "without the dividend the rate is lower"


def test_under_its_best_leaves_money_put_in_aside():
    got = line(divs=False)
    # 100, 120 is the best, 90 is 25% under it; 10 more at 110 change nothing; 130 is a new best; 125 is 3.85% under that
    assert got["under"] == [0.0, 0.0, -25.0, pytest.approx(-8.33, abs=0.01), 0.0, -3.85]
    assert got["deepest"] == {"pct": -25.0, "best": DAYS[1], "low": DAYS[2]}
    for level in ("free", "basic"):
        less = line(level)
        assert less["under"] is None and less["deepest"] is None and less["value"] == line()["value"], "the falls are Pro's; the line is everyone's"


def test_a_part_of_the_time_starts_from_what_was_held_that_day():
    got = line(start=DAYS[2], divs=False)
    assert got["days"] == DAYS[2:] and got["value"][0] == 900 and got["put_in"][0] == 900
    assert got["index"][0]["values"][:2] == [900, 2045.0]
    got = line(end=DAYS[4], divs=False)
    assert got["days"][-1] == DAYS[4] and got["value"][-1] == 2600 and got["block"]["to"] == DAYS[4]
    assert line(start="2030-01-01")["days"] == []


def test_saved_stocks_stand_from_the_day_saved_and_a_stock_without_prices_at_its_cost():
    view = {"rows": [row("A", 5, 100, 125, via="kite"), row("ODD", 2, 50, 60)], "usd_inr": None}
    items = [{"symbol": "A", "market": "IN", "since": DAYS[3], "via": "kite"}, {"symbol": "ODD", "market": "IN", "since": DAYS[3]}]
    got = line(view=view, items=items, trades=[], paid=[])
    assert got["days"] == DAYS[3:] and got["value"] == [650, 750, 745] and got["flat"] == ["ODD"]
    assert line(view=view, items=items, trades=[], paid=[], acct="kite")["value"] == [550, 650, 625]
    assert line(view=view, items=items, trades=[], paid=[], acct="")["value"][-1] == 120, "files and typed in"
    assert line(view=view, items=items, trades=[], paid=[], acct="nobody")["block"] is None


def test_a_us_line_is_in_dollars_and_leaves_india_out():
    view = {"rows": [row("A", 20, 105, 125), row("USA", 10, 11, 15, market="US")], "usd_inr": 90.0}
    items = ITEMS + [{"symbol": "USA", "market": "US", "since": DAYS[1]}]
    got = line(view=view, items=items, market="US")
    assert got["days"] == DAYS[1:] and got["value"] == [110, 120, 130, 140, 150] and [x["key"] for x in got["index"]] == ["sp500"]


def test_funds_follow_their_statement_and_can_be_left_out(monkeypatch):
    monkeypatch.setattr(money_mf_behaviour, "stored", lambda code: None)
    scheme = {"k": "f1", "name": "Fund One", "folio": "1", "isin": "INF1", "amfi": "1"}
    mfd = {"schemes": [scheme], "txns": [{"k": "f1", "d": DAYS[0], "t": "purchase", "u": 10, "a": 1000}, {"k": "f1", "d": DAYS[2], "t": "redeem", "u": 5, "a": 600}], "kinds": {}, "fmv": {}}
    row_ = {"key": "f1", "name": "Fund One", "amfi": "1", "value": 700.0, "nav": 140.0, "nav_date": DAYS[5], "units": 5}
    monkeypatch.setattr(L.mf, "worked", lambda d: {"c": {"flows": {"f1": [(DAYS[0], -1000), (DAYS[2], 600)]}}})
    monkeypatch.setattr(L.mf, "holdings", lambda d, w, now: {"schemes": [dict(row_)]})
    monkeypatch.setattr(L.mf, "_amount", lambda t_: t_["a"])
    got = line(view={"rows": []}, items=[], mfd=mfd, trades=[], paid=[])
    assert got["value"] == [1000, 1000, 600, 600, 600, 700], "at each transaction's own NAV, the page's value today"
    assert got["put_in"][-1] == 400 and got["covers"]["funds"] == 1
    monkeypatch.setattr(money_mf_behaviour, "stored", lambda code: {"p": [[d, n] for d, n in zip(DAYS, (100, 110, 120, 125, 130, 140))]})
    assert line(view={"rows": []}, items=[], mfd=mfd, trades=[], paid=[])["value"] == [1000, 1100, 600, 625, 650, 700], "with the kept daily NAVs"
    assert line(view={"rows": []}, items=[], mfd=mfd, trades=[], paid=[], funds=False)["days"] == []


def test_a_long_time_is_thinned_and_keeps_its_ends_and_its_lowest_day():
    at = L._thin(2000, {777, 1234})
    assert len(at) <= L.POINTS + 4 and at[0] == 0 and at[-1] == 1999 and {777, 1234} <= set(at) and L._thin(5, {2}) == [0, 1, 2, 3, 4]
