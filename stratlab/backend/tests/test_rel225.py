"""Release 225 (customer review round of 24 Dec 2026): figures that differed between pages."""
from datetime import date

import app.deals  # noqa: F401  (first: vix and the newsletter job import each other through it)
import app.intel.company as C
from app import deepdive, vix
from app.intel import screener


class _Hub(C.Research):
    def __init__(self, level):
        self.level = level

    def _index_level(self, region, symbol):
        return self.level


BARS = [{"t": "2026-12-23T00:00:00+05:30", "o": 25500, "h": 25600, "l": 25450, "c": 25526.4, "v": 0},
        {"t": "2026-12-24T00:00:00+05:30", "o": 25500, "h": 25510, "l": 25200, "c": 25264.0, "v": 0}]


def _last(monkeypatch, today, at):
    monkeypatch.setattr(C, "market_today", lambda region, now=None: today)
    return _Hub({"price": 25280.4, "at": at})._with_today("IN", "^NSEI", BARS, level=True)


def test_an_index_ends_on_its_close_after_midnight_at_the_weekend_and_on_a_holiday(monkeypatch):
    # 24 Dec 2026 was a Thursday, the 25th a holiday, then the weekend
    for today, at in (("2026-12-25", "2026-12-24T15:30:00+05:30"), ("2026-12-26", "2026-12-24T15:30:00+05:30"),
                      ("2026-12-25", "2026-12-25T00:06:00+05:30")):                  # a reading stamped with the shut day itself
        got = _last(monkeypatch, today, at)
        assert len(got) == 2 and got[-1]["c"] == 25280.4 and got[-1]["t"][:10] == "2026-12-24", (today, at)
    # a level of a later session is not the older candle's
    got = _last(monkeypatch, "2026-12-29", "2026-12-28T15:30:00+05:30")
    assert got[-1]["c"] == 25264.0


def test_the_vix_change_is_from_the_close_before_its_own_session(monkeypatch):
    rows = [("2026-12-22", (13.0,) * 4), ("2026-12-23", (13.07,) * 4), ("2026-12-24", (12.66,) * 4)]
    monkeypatch.setattr(vix, "daily", lambda a, b: rows)

    class Feed:
        def ready(self):
            return True

        def quotes(self, keys):
            return {keys[0]: {"ltp": 12.66, "ts": "2026-12-24T15:30:00+05:30"}}
    for today in (date(2026, 12, 24), date(2026, 12, 25), date(2026, 12, 27)):
        got = vix.feed_quote(Feed(), today)
        assert (got["prev_close"], got["change"], got["change_pct"]) == (13.07, -0.41, -3.14)


def test_a_lenders_other_income_never_makes_its_profit_a_gain():
    cols = ["Mar 2025", "Mar 2026"]
    rows = {"Revenue": [336367, 348605], "Financing Profit": [1, 2], "Other Income": [134548, 160000], "Profit before tax": [92243, 105000], "Net Profit": [73440, 83685]}
    page = {"region": "IN", "pl": {"cols": cols, "rows": rows}, "quarters": {"cols": [], "rows": {}}}
    assert screener.gain_driven_profit(page, 1) is None                        # HDFC Bank: fees and treasury income are its business
    other = {**page, "pl": {"cols": cols, "rows": {k: v for k, v in rows.items() if k != "Financing Profit"}}}
    assert "other income" in screener.gain_driven_profit(other, 1)             # any other company's still reads n/m


def test_ten_year_growth_is_worked_out_from_the_stored_years():
    cols = [f"Mar {y}" for y in range(2016, 2027)]
    sales = [38000 + i * 100 for i in range(10)] + [77255]
    n = deepdive.numbers({"region": "IN", "pl": {"cols": cols, "rows": {"Sales": sales, "Net Profit": [9328] * 10 + [20623]}}, "quarters": {}, "balance": {}, "cashflow": {}})
    assert round(n["growth"]["sales_cagr_10y"], 1) == 7.4 and round(n["growth"]["profit_cagr_10y"], 1) == 8.3
    row = C.same_rounding([{"label": "1Y", "unit": "%±", "value": -23.52, "dp": None}, {"label": "3Y", "unit": "%±", "value": -11.0, "dp": 0}])
    assert row[0].get("dp") is None and row[1]["dp"] == 0                      # the price's own year keeps its decimal
