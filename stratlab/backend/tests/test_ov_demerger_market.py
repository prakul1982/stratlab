"""30 Dec 2026: Vedanta showed "-33% over the year" on every market page because it split itself into new listed companies on 30 Apr 2026. A
demerger is no fall, on any page that reads a price history. The rule (app/demergers.py) is applied at the only two doors a price history comes in
by, the broker's candles and the public price history; what works the rule out itself asks for the history as it was sent.

The prices are the exchange's own of the demergers it listed between Sep 2025 and Oct 2026: the last day before each and its first day after."""
import json
import math
from html import unescape
from datetime import date, datetime, timedelta, timezone

import pytest

from app import breadth_live, closes, corp_actions, db, demergers as D, groups, heatmap, movers, official_close, stock_pages
from app.intel import yahoo as Y
from app.kite_service import KiteService

# symbol: (ex-date, the close before, the first price, high, low and close of the day)
REAL = {"VEDL": ("2026-04-30", 773.6, 289.5, 292.0, 268.7, 271.55), "TRIVENI": ("2026-07-22", 471.5, 289.95, 289.95, 275.5, 275.5),
        "BHAGYANGR": ("2026-10-08", 454.55, 39.0, 41.4, 39.0, 41.4), "VERANDA": ("2026-10-06", 212.76, 28.4, 29.72, 26.9, 29.72),
        "HINDUNILVR": ("2025-12-05", 2462.2, 2422.0, 2422.0, 2286.7, 2338.6), "SHANKARA": ("2025-09-24", 990.5, 255.0, 255.0, 242.25, 242.25),
        "DCMSRIND": ("2025-12-26", 172.16, 51.0, 54.52, 51.0, 54.52), "TMPV": ("2025-10-14", 660.75, 400.0, 421.55, 376.3, 395.45),
        "ALLCARGO": ("2025-11-12", 33.87, 10.6, 11.95, 10.6, 11.88)}
IST = "T00:00:00+05:30"


def _bar(day, o, h, l_, c, v=1000.0):
    return {"t": f"{day}{IST}", "o": o, "h": h, "l": l_, "c": c, "v": v}


def _days(end: str, n: int) -> list[str]:
    out, d = [], date.fromisoformat(end)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def candles(sym: str, before: int = 330, after: int = 30) -> list[dict]:
    """The real two days, with the close before held flat before them and the ex-date's close after them."""
    ex, prev, o, h, l_, c = REAL[sym]
    last = date.fromisoformat(ex) - timedelta(days=1)
    pre = [_bar(d, prev, prev, prev, prev) for d in _days(last.isoformat(), before)]
    d, post = date.fromisoformat(ex) + timedelta(days=1), []
    while len(post) < after:
        if d.weekday() < 5:
            post.append(_bar(d.isoformat(), c, c, c, c))
        d += timedelta(days=1)
    return [*pre, _bar(ex, o, h, l_, c), *post]


@pytest.fixture(autouse=True)
def stored(monkeypatch):
    kept = {D.KEY: json.dumps({y: {"at": "2027-02-01T00:00:00+00:00", "rows": [
        {"id": f"{s}|demerger|{v[0]}|", "region": "IN", "symbol": s, "kind": "demerger", "label": "Demerger", "text": "Demerger", "ex_date": v[0]}
        for s, v in REAL.items() if v[0][:4] == y]} for y in ("2025", "2026")})}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(corp_actions, "load_cached", lambda region: {"rows": []})
    D.forget()
    yield kept
    D.forget()


@pytest.mark.parametrize("sym", sorted(REAL))
def test_a_real_demerger_is_level_and_every_figure_is_the_companys_own_move(sym):
    ex, prev, first, _h, _l, close = REAL[sym]
    raw = candles(sym)
    out = D.level("IN", sym, raw)
    i = next(k for k, b in enumerate(out) if b["t"][:10] == ex)
    assert out[i - 1]["c"] == pytest.approx(first) and out[i:] == raw[i:]                 # level with the first price; nothing after it moves
    assert [b["v"] for b in out] == [b["v"] for b in raw]                                 # no share was traded more or less
    assert raw[i - 1]["c"] == prev                                                        # the source's own copy is never changed
    row = heatmap.heat_row(out)
    assert row[6] == pytest.approx((close / first - 1) * 100, abs=0.02)                   # the year: the move since that price
    assert max(abs(x) for x in row[1:7] if x is not None) < 13                            # no page's period shows the business split off as a fall
    assert D.level("IN", sym, out) == out                                                 # and it can't be applied twice


def test_a_source_that_has_stepped_its_own_way_ends_at_the_same_figures():
    """The broker's copy of VEDL had stepped 773.60 to 416.79 (0.5388 of it), which left the year at -33.37%."""
    raw = candles("VEDL")
    partly = [{**b, **{x: b[x] * 0.5388 for x in "ohlc"}} if b["t"][:10] < "2026-04-30" else b for b in raw]
    assert heatmap.heat_row(partly)[6] < -30
    assert [b["c"] for b in D.level("IN", "VEDL", partly)] == pytest.approx([b["c"] for b in D.level("IN", "VEDL", raw)])


def test_a_company_without_one_and_an_index_come_back_as_they_were():
    bars = candles("VEDL")
    assert D.level("IN", "RELIANCE", bars) is bars and D.level("US", "AAPL", bars) is bars and D.level("IN", None, bars) is bars
    after = [b for b in bars if b["t"][:10] >= "2026-04-30"]
    assert D.level("IN", "VEDL", after) is after                                         # nothing before it to set level


def test_a_first_price_that_cannot_be_read_leaves_no_candle_before_it_and_the_page_says_why():
    raw = [b for b in candles("VEDL", 260, 60) if not "2026-04-30" <= b["t"][:10] <= "2026-05-20"]      # suspended for three weeks after its ex-date
    out = D.level("IN", "VEDL", raw)
    assert out[0]["t"][:10] == "2026-05-21" and out == [b for b in raw if b["t"][:10] >= "2026-05-21"]
    row = heatmap.heat_row(out)
    assert row[5] is None and row[6] is None and "Prices before 30 Apr 2026 aren't shown" in (D.said("IN", "VEDL", "2026-04-30", "2026-07-30") or "")
    f = stock_pages.price_facts(out, who=("IN", "VEDL"))
    assert f["high52"] is None and f["cut_on"] == "2026-04-30" and "range_since" not in f                    # no range, and no "since listing"
    html = unescape(stock_pages.price_chart_html({**f, "currency": "INR"}, "IN", "VEDL"))
    assert "Prices before 30 Apr 2026 aren't shown" in html and "traded between" not in html


def test_the_brokers_candles_and_its_quote():
    k = KiteService.__new__(KiteService)
    k._by_token = {1: {"symbol": "VEDL", "type": "EQ", "exchange": "NSE"}, 2: {"symbol": "TCS", "type": "EQ", "exchange": "NSE"}}
    raw = candles("VEDL")
    k._history = lambda token, tf, days, **kw: raw
    assert k.history(1, "1d", 400)[0]["c"] == pytest.approx(289.5) and k.history(2, "1d", 400) == raw
    assert D.traded(k.history, 1, "1d", 400) == raw                                      # a test and a paper position work it out themselves
    assert k.history(1, "1d", 400)[0]["c"] == pytest.approx(289.5)                       # ...and only for that read
    at = datetime(2026, 4, 30, 10, 0, tzinfo=timezone.utc)
    assert k._prev("NSE:VEDL", at, 773.6, 289.5) == pytest.approx(289.5) and k._prev("NSE:VEDL", at, 773.6, None) is None      # the day's change is from its first price
    assert k._prev("NSE:VEDL", at + timedelta(days=1), 271.55, 280.0) == 271.55 and k._prev("NSE:TCS", at, 3000.0, 2990.0) == 3000.0


def test_a_page_of_older_minutes_is_level_with_the_newer_ones():
    k = KiteService.__new__(KiteService)
    k._by_token = {1: {"symbol": "VEDL", "type": "EQ", "exchange": "NSE"}}
    mins = {"2026-04-23": 760.0, "2026-04-29": 773.6, "2026-04-30": 289.5, "2026-05-04": 270.0}
    k._range = lambda token, tf, a, b: [_bar(d, p, p, p, p) for d, p in mins.items() if a.date().isoformat() <= d < b.date().isoformat()]
    day = lambda s: datetime.fromisoformat(s + "T00:00:00+05:30")                        # noqa: E731
    got = k.history_range(1, "1m", day("2026-04-20"), day("2026-04-25"))
    assert [b["c"] for b in got] == [pytest.approx(760 * 289.5 / 773.6)]


def test_the_public_history_and_a_us_spin_off_it_has_not_stepped():
    class Src(Y.Yahoo):
        def __init__(self, bars, spins=None):
            self.bars, self.spins = bars, spins

        def chart_as_sent(self, symbol, tf="1d", days=365, ttl=None, exact=False):
            return {"meta": {}, "candles": self.bars, **({"spins": self.spins} if self.spins else {})}
    raw = candles("VEDL")
    assert Src(raw).chart("VEDL.NS")["candles"][0]["c"] == pytest.approx(289.5) and Src(raw).chart("^NSEI")["candles"] is raw
    # HON's Solstice spin-off, 30 Oct 2025, recorded as 1061:1000; IP's of 7 Dec 2026 as 1118:1000 (32.73 to 31.98: its history is level already)
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    ip = Y._spin_offs("IP", {"1796653800": {"date": 1796653800, "numerator": 1118.0, "denominator": 1000.0}}, ny)
    assert [(a["ex_date"], a["kind"]) for a in ip] == [("2026-12-07", "demerger")]
    assert Y._spin_offs("NVDA", {"1": {"date": 1717853400, "numerator": 10.0, "denominator": 1.0}}, ny) == []       # a split is no spin-off
    level = [_bar("2026-12-04", 32.6, 33.8, 32.1, 32.73), _bar("2026-12-07", 31.98, 32.73, 29.73, 32.05)]
    assert Src(level, ip).chart("IP")["candles"] == level
    whole = [_bar("2026-12-04", 36.4, 37.8, 35.9, 36.6), level[1]]                       # the same day as a source would have it before its own step
    assert Src(whole, ip).chart("IP")["candles"][0]["c"] == pytest.approx(36.6 / 1.118)
    assert "spin-off" in D.said("US", "IP", "2026-12-04", "2026-12-07")


def test_the_live_prices_of_the_day_itself_before_the_evening_run():
    stored_row = [773.6, 0.5, 1.0, 2.0, 3.0, 4.0, 5.0, 900.0, 800.0]                      # stored on 29 Apr: the whole company's
    got = heatmap.live_row(stored_row, [271.55, 289.5, 500.0, 292.0, 268.7], parted=True)
    f = 271.55 / 289.5
    assert got[1] == pytest.approx((f - 1) * 100, abs=1e-3) and got[2:7] == [pytest.approx(((1 + r / 100) * f - 1) * 100, abs=0.01) for r in (1.0, 2.0, 3.0, 4.0, 5.0)]
    assert heatmap._parted("IN", "2026-04-29", "2026-04-30") == {"VEDL"} and heatmap._parted("IN", "2026-04-30", "2026-05-04") == set()
    marks = {"HINDUNILVR": ["2025-12-04", 2750.0, 2300.0, 0, 0]}
    q = {"HINDUNILVR": [2338.6, 2422.0, 1.0, 2422.0, 2286.7]}
    assert movers.live_marks(marks, q, "2025-12-05", {}, {"HINDUNILVR"})["HINDUNILVR"][3:] == [0, 0]       # not a new low: the old lows are the whole company's
    base = {"HINDUNILVR": [2462.2, 0, 2400.0 * 19, 2400.0 * 49, None, 2750.0, 2300.0]}
    c = breadth_live.count(base, {"HINDUNILVR": {"price": 2338.6, "prev_close": 2422.0, "low": 2286.7}}, ["HINDUNILVR"], "2025-12-05")
    assert c["lo"] == 0 and c["n52"] == 0


def test_the_exchanges_own_52_week_report_is_not_laid_over_a_level_history():
    """VEDL's page read "between 216.39 and 416.10": the report's 416.10 is of a day before the demerger, stepped the exchange's own way."""
    rep = {"day": "2026-12-30", "rows": {"VEDL": [416.10, "2026-04-21", 216.39, "2026-12-30"], "TCS": [3000.0, "2026-04-21", 2000.0, "2026-12-30"]}}
    now = datetime(2026, 12, 31, tzinfo=timezone.utc)
    assert official_close.range_row("VEDL", rep, now) is None and official_close.range_row("TCS", rep, now)[0] == 3000.0


def test_the_stored_closes_and_a_groups_change_count_what_was_split_off_once():
    k = closes.Keeper("2026-06-10")
    k.add("VEDL", D.level("IN", "VEDL", candles("VEDL")))
    doc = k.doc("2026-06-10")
    first, *_ = closes._closes(doc["s"]["VEDL"], (0,))
    assert first[1] == pytest.approx(28950, abs=1)
    # Vedanta after it: the company, and the four it became, which have no price before they listed
    t = lambda s, cap, year: {"s": s, "cap": cap, "r": [0.5, None, None, None, None, year]}      # noqa: E731
    new = [t("VAML", 132563, None), t("VEDPOWER", 12654, None), t("VOGL", 8975, None), t("VISL", 7691, None)]
    got = groups.combined([t("HINDZINC", 220752, 30.0), t("VEDL", 84931, -4.1), *new])
    before = 220752 / 1.3 + 84931 / 0.959
    assert got["change"]["1y"] == round(((220752 + 84931) / before - 1) * 100, 2)        # the new companies are in neither the "then" nor the "now"


def test_the_public_page_says_so():
    f = {"price": 217.39, "price_at": "2026-12-30", "price_basis": "close", "low52": 216.39, "high52": 297.5, "currency": "INR"}
    html = stock_pages.price_chart_html(f, "IN", "VEDL")
    assert "A business was split off on 30 Apr 2026: prices before it are set level with that day" in html
    assert "split off" not in stock_pages.price_chart_html(f, "IN", "TCS")
    assert "set level with that day's first price" in stock_pages.CHART_JS and "line steps" not in stock_pages.CHART_JS


def test_a_public_page_built_before_the_rule_is_built_again_when_opened():
    f = {"region": "IN", "symbol": "VEDL", "price_at": "2026-12-30", "price": 217.39}
    assert stock_pages.level_due(f) and not stock_pages.level_due({**f, "level_on": "2026-04-30"})
    assert not stock_pages.level_due({**f, "symbol": "TCS"}) and not stock_pages.level_due({**f, "price_at": "2026-04-29"})
    assert not stock_pages.level_due({**f, "price_at": "2027-05-30"}) and not stock_pages.level_due({**f, "region": "US"})


def test_the_list_that_cannot_be_read_costs_no_page(monkeypatch):
    def down(_):
        raise RuntimeError("down")
    monkeypatch.setattr(db, "get_setting", down)
    D.forget()
    bars = candles("VEDL")
    assert D.level("IN", "VEDL", bars) is bars and math.isfinite(bars[0]["c"])


def test_a_group_of_three_names_all_three():
    m = lambda s, n: {"symbol": s, "name": n}                                            # noqa: E731
    top = [m("BIGBLOC", "BIGBLOC Construction Limited"), m("MOHITIND", "Mohit Industries Limited"), m("MASKINVEST", "Mask Investments Limited")]
    g = {"name": "X", "named_by": "promoter", "anchor": "A Person", "members": top}
    assert groups.shown_name(g, top) == "BIGBLOC Construction, Mohit Industries and Mask Investments"
    assert groups.shown_name({**g, "members": top + [m("D", "Dee")]}, top) == "BIGBLOC Construction, Mohit Industries and others"


def test_a_holding_keeps_its_buy_price_and_the_page_names_the_split_it_went_through():
    from app import holdings_history as H
    days = _days("2026-10-20", 200)
    own = {"days": days, "s": {"VEDL": [280.0] * 200, "TCS": [3000.0] * 200}, "i": {}}
    row = lambda s, avg: {"symbol": s, "market": "IN", "qty": 10, "avg": avg, "invested": 10 * avg, "value": 2800.0}      # noqa: E731
    lines = lambda g, syms, idx: own                                                     # noqa: E731
    got = H.build([row("VEDL", 700.0), row("TCS", 2900.0)], 88.0, [], lines, lambda g, s: None)
    assert got["parted"] == [{"symbol": "VEDL", "ex_date": "2026-04-30"}]
    after = [{"symbol": "VEDL", "d": "2026-06-01", "side": "B", "qty": 10, "price": 280.0}]
    assert "parted" not in H.build([row("VEDL", 280.0)], 88.0, after, lines, lambda g, s: None)      # bought after it: nothing was split off from these


def test_a_dividend_from_before_the_split_is_not_added_back_to_level_prices():
    """A dividend of the whole company, per share, is no share of a price set level with the smaller company's (VEDL's 3% dividend would read as 9%)."""
    out = D.level("IN", "VEDL", candles("VEDL"))
    before, after = out[300]["t"][:10], out[340]["t"][:10]
    old, new = {"date": before, "amount": 25.0}, {"date": after, "amount": 11.0}
    assert stock_pages.as_traded(out, [old], symbol="VEDL") is out
    assert stock_pages.as_traded(out, [old]) != out                                       # what the pages would have drawn
    got = stock_pages.as_traded(out, [old, new], symbol="VEDL")
    assert got[339]["c"] == pytest.approx(out[339]["c"] + 11.0, abs=0.02)                 # one after it is undone as ever
    assert got[299]["c"] == pytest.approx(out[299]["c"] * got[339]["c"] / out[339]["c"], abs=0.02)
    plain = [_bar(d, 100.0, 100.0, 100.0, 100.0) for d in _days("2026-10-20", 60)]
    div = [{"date": plain[30]["t"][:10], "amount": 5.0}]
    assert stock_pages.as_traded(plain, div, symbol="TCS") == stock_pages.as_traded(plain, div)


# every demerger on the exchange's list of Jan 2022 to Dec 2026 with a factor above 2: (ex-date, the close before, that day's first price and its close),
# from the exchange's own daily file of the ex-date. (HEGAM traded as HEG and NDLVENTURE as NXTDIGITAL that day.)
LARGE = {"NDLVENTURE": ("2022-11-22", 436.75, 65.65, 68.9), "MIRZAINT": ("2023-03-29", 252.85, 33.0, 34.65), "NIITLTD": ("2023-06-08", 405.4, 92.15, 96.75),
         "OCCL": ("2024-07-01", 809.8, 199.0, 209.5), "ROSSELLIND": ("2024-09-20", 621.65, 179.8, 170.85), "HERCULES": ("2024-10-11", 678.9, 190.0, 199.5),
         "STAR": ("2024-12-06", 1485.05, 650.05, 682.55), "KESORAMIND": ("2025-03-10", 204.72, 10.23, 9.71), "SIEMENS": ("2025-04-07", 4928.15, 2450.0, 2812.45),
         "QUESS": ("2025-04-15", 604.9, 284.0, 298.2), "RAYMOND": ("2025-05-14", 1564.3, 525.0, 551.2), "ABFRL": ("2025-05-22", 268.95, 98.0, 89.85),
         "SHANKARA": ("2025-09-24", 990.5, 255.0, 242.25), "SKFINDIA": ("2025-10-15", 5008.4, 2300.0, 2266.1), "ALLCARGO": ("2025-11-12", 33.87, 10.6, 11.88),
         "DCMSRIND": ("2025-12-26", 172.16, 51.0, 54.52), "VEDL": ("2026-04-30", 773.6, 289.5, 271.55), "INDIAGLYCO": ("2026-09-02", 1111.7, 225.0, 236.2),
         "HEGAM": ("2026-09-07", 728.25, 260.0, 272.2), "VERANDA": ("2026-10-06", 212.76, 28.4, 29.72), "BHAGYANGR": ("2026-10-08", 454.55, 39.0, 41.4)}


def _pair(ex, prev, first, close, before=20):
    last = date.fromisoformat(ex) - timedelta(days=1)
    return [*[_bar(d, prev, prev, prev, prev) for d in _days(last.isoformat(), before)], _bar(ex, first, max(first, close), min(first, close), close)]


@pytest.mark.parametrize("sym", sorted(LARGE))
def test_every_large_factor_of_five_years_is_the_exchanges_own_two_prices(sym):
    ex, prev, first, close = LARGE[sym]
    out, rows = D.adjust(_pair(ex, prev, first, close), [{"id": sym, "symbol": sym, "ex_date": ex, "label": "Demerger", "text": "Demerger"}])
    assert rows[0]["state"] == "adjusted" and rows[0]["factor"] == pytest.approx(first / prev, abs=1e-6)
    assert prev / first > D.BIG and out[0]["c"] == pytest.approx(first)


@pytest.mark.parametrize("wrong", ["stray first price", "first price outside its day", "only the last candle stepped", "stale close", "no close"])
def test_a_large_factor_without_two_real_prices_cuts_the_history_and_says_so(wrong):
    bars = candles("BHAGYANGR")
    ex = REAL["BHAGYANGR"][0]
    i = next(k for k, b in enumerate(bars) if b["t"][:10] == ex)
    if wrong == "stray first price":
        bars[i] = {**bars[i], "o": 4.1, "l": 4.1}
    elif wrong == "first price outside its day":
        bars[i] = {**bars[i], "o": 33.0}
    elif wrong == "only the last candle stepped":
        bars[i - 1] = {**bars[i - 1], "c": 200.0}
    elif wrong == "stale close":
        bars = [b for b in bars if not "2026-09-20" < b["t"][:10] < ex]
    else:
        bars[i - 1] = {**bars[i - 1], "c": None}
    out = D.level("IN", "BHAGYANGR", bars)
    assert out[0]["t"][:10] == ex and all(b["c"] < 50 for b in out)
    assert D.cut_from("IN", "BHAGYANGR", out) == ex
    assert D.said("IN", "BHAGYANGR", out[0]["t"], out[-1]["t"]).startswith("Prices before 8 Oct 2026 aren't shown")
    assert heatmap.heat_row(out)[6] is None                                              # no figure for the year, never a false one


def test_a_day_nothing_traded_only_carries_the_old_price_on():
    bars = candles("VERANDA")
    i = next(k for k, b in enumerate(bars) if b["t"][:10] == "2026-10-06")
    idle = {**bars[i - 1], "t": bars[i]["t"], "v": 0.0}                                   # the ex-date without a trade; the new price is the next day's
    late = [*bars[:i], idle, {**bars[i], "t": bars[i + 1]["t"]}, *bars[i + 2:]]
    out = D.level("IN", "VERANDA", late)
    assert out[i]["c"] == pytest.approx(28.4) and out[0]["c"] == pytest.approx(28.4) and out[i + 1]["o"] == 28.4
    never = [*late[:i + 1], *[{**b, "o": 1.0, "l": 1.0} if k == 0 else b for k, b in enumerate(late[i + 1:])]]
    assert D.level("IN", "VERANDA", never)[0]["v"] > 0                                    # cut: the idle candle at the old price goes too


# ---------- the dividend yield (31 Dec 2026) ----------
def _paid(sym, *rows, region="IN"):
    return [{"region": region, "symbol": sym, "kind": "dividend", "ex_date": d, "amount": a, "sub": "interim" if region == "IN" else None} for d, a in rows]


def _file(prices, asked=None):
    head = "TckrSymb,SctySrs,PrvsClsgPric,OpnPric,HghPric,LwPric,ClsPric,LastPric,TtlTradgVol\n"

    class F:
        def text(self, url, want=".csv"):
            (asked if asked is not None else []).append(url)
            ymd = url.split("_0_0_0_")[1][:8]
            return head + "".join(f"{s},EQ,{p},{o},{o},{o},{o},{o},10\n" for (s, d), (p, o) in prices.items() if d.replace("-", "") == ymd)
    return F()


def test_the_exchanges_two_prices_are_read_once_for_each_recent_demerger_and_kept(stored):
    asked = []
    files = _file({(s, v[0]): (v[1], v[2]) for s, v in REAL.items() if s != "VERANDA"}, asked)
    today = date(2026, 12, 31)
    n = D.read_prices(files, today)
    recent = {s for s, v in REAL.items() if v[0] > "2025-11-26"}
    assert n == len(recent) == len(asked)
    assert D.kept("VEDL", "2026-04-30") == pytest.approx(289.5 / 773.6)
    assert D.kept("VERANDA", "2026-10-06") is None                                        # not in the file (another symbol that day): unknown for good
    assert D.read_prices(files, today) == 0 and len(asked) == n                           # never asked again
    D.forget()
    assert D.kept("VEDL", "2026-04-30") == pytest.approx(289.5 / 773.6)                   # from what is stored
    assert D.read_prices(_file({}), today, most=1) == 0


def test_a_dividend_of_the_whole_company_counts_at_the_part_that_stayed():
    from app import dividends as V
    rows = _paid("VEDL", ("2026-03-27", 11.0), ("2026-10-14", 5.0))
    unread = V.shown(stock_pages.dividend_list(rows, restate=True), 300.0, "2026-12-30")
    assert unread["div_yield"] == round(5 / 300 * 100, 2) and unread["div_parted_out"] == 1        # its share isn't known: left out, and said
    assert V.parted_words(unread).startswith("Dividends from before 30 Apr 2026") and "left out" in V.parted_words(unread)
    D.read_prices(_file({("VEDL", "2026-04-30"): (773.6, 289.5)}), date(2026, 12, 31))
    got = V.shown(stock_pages.dividend_list(rows, restate=True), 300.0, "2026-12-30")
    assert got["div_yield"] == round((5 + 11 * 289.5 / 773.6) / 300 * 100, 2) and got["div_parted"] == "2026-04-30" and not got["div_parted_out"]
    assert "counted at the part that stayed" in V.parted_words(got)
    before = V.shown(stock_pages.dividend_list(rows, restate=True), 773.6, "2026-04-29")
    assert before["div_yield"] == round(11 / 773.6 * 100, 2) and not V.parted_words(before)         # at a close before the split the whole of it counts
    later = V.shown(stock_pages.dividend_list(rows, restate=True), 300.0, "2027-06-01")
    assert later["div_yield"] == round(5 / 300 * 100, 2) and not V.parted_words(later)              # a year on there is nothing to say
    only = V.shown(stock_pages.dividend_list(_paid("VERANDA", ("2026-08-01", 2.0)), restate=True), 30.0, "2026-12-30")
    assert only["div_yield"] is None and "left out" in V.parted_words(only)                         # nothing left to count is no figure, not 0%


def test_a_company_without_a_demerger_and_a_us_spin_off_keep_their_yield(monkeypatch):
    from app import dividends as V
    tcs = _paid("TCS", ("2026-01-17", 11.0), ("2026-07-16", 12.0))
    assert all("parted" not in p for p in stock_pages.dividend_list(tcs, restate=True))
    assert V.shown(stock_pages.dividend_list(tcs, restate=True), 3000.0, "2026-12-30")["div_yield"] == round(23 / 3000 * 100, 2)
    # International Paper, 7 Dec 2026: the price source has its $0.463 a quarter at $0.4141 already, so nothing is taken off twice
    ip = _paid("IP", ("2026-02-23", 0.414132), ("2026-05-22", 0.414132), ("2026-08-14", 0.414132), ("2026-11-16", 0.414132), region="US")
    act = {"region": "US", "symbol": "IP", "kind": "demerger", "ex_date": "2026-12-07", "sub": "adj1118:1000", "label": "Price adjusted"}
    got = V.shown(stock_pages.dividend_list([*ip, act]), 38.0, "2026-12-30")
    assert got["div_yield"] == round(4 * 0.414132 / 38 * 100, 2) and got["div_parted"] == "2026-12-07" and "counted at the part" in V.parted_words(got)


def test_every_page_with_a_yield_says_how_the_old_dividends_count():
    from app.intel.company import with_dividend_yield
    D.read_prices(_file({("VEDL", "2026-04-30"): (773.6, 289.5)}), date(2026, 12, 31))
    rows = _paid("VEDL", ("2026-03-27", 11.0), ("2026-10-14", 5.0))
    page = {"region": "IN", "symbol": "VEDL", "quote": {"price": 300.0}, "summary": {"div_yield": 9.0},
            "metrics": [{"title": "Valuation", "items": [{"label": "Div yield", "value": 9.0, "kind": "%"}]}]}
    out = with_dividend_yield(page, rows, "2026-12-30", listed=True)
    item = out["metrics"][0]["items"][0]
    want = round((5 + 11 * 289.5 / 773.6) / 300 * 100, 2)
    assert item["value"] == want == out["summary"]["div_yield"] and "30 Apr 2026" in item["note"]
    none = with_dividend_yield(page, [], "2026-12-30")["metrics"][0]["items"][0]
    assert none["value"] is None and "whole company's dividends" in none["note"]                    # the source's own figure isn't today's company's
    f = {"region": "IN", "price": 300.0, "price_at": "2026-12-30", "div_yield": 5.33, "div_rule": 2}
    kept = stock_pages.with_regular_yield("IN", "VEDL", f, rows)                                    # a page stored before the rule is put right as it is served
    assert kept["div_yield"] == want and kept["div_parted"] == "2026-04-30"
    assert stock_pages.with_regular_yield("IN", "TCS", f, rows) is f
    said = dict(stock_pages._stats({**kept, "years": []}))["Dividend yield"]                       # the public page, and its dividends page
    assert said.startswith(f"{want:.2f}%") and "30 Apr 2026" in said
