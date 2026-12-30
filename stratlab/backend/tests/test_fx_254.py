"""Release 254 (30 Dec 2026): a small currency's dollar rate. The source prints a pair to four decimals, so the Chilean peso's 0.00108 came as 0.001
and the won's 0.00069 as 0.0007: every dollar amount, and every ratio to the price, of a company reporting in one was off by 1 to 20 percent."""
from datetime import date

import pytest

from app import corp_actions as CA
from app import pricing
from app.intel import theme_data as D

QUOTES = {"EURUSD=X": 1.0677, "CLPUSD=X": 0.001, "USDCLP=X": 929.4, "COPUSD=X": 0.0003, "JPYUSD=X": 0.0062, "USDKRW=X": 1451.2}


def _quote(pair):
    if pair not in QUOTES:
        raise OSError("no such pair")
    return QUOTES[pair]


def test_a_small_currencys_rate_is_read_the_way_round_that_has_all_its_figures():
    assert pricing.usd_per("EUR", _quote) == 1.0677
    assert abs(pricing.usd_per("CLP", _quote) * 929.4 - 1) < 1e-9 and abs(pricing.usd_per("KRW", _quote) * 1451.2 - 1) < 1e-9
    assert pricing.usd_per("COP", _quote) is None              # only the cut quote: no rate, never one off by a fifth
    assert pricing.usd_per("JPY", _quote) == 0.0062
    with pytest.raises(OSError):
        pricing.usd_per("ARS", _quote)


def test_a_page_stored_with_a_cut_rate_is_not_converted_with_it():
    page = {"unit": "CLP million", "report_currency": "CLP", "fx": {"rate": 0.001, "at": "2026-12-22"}}
    assert D.report_fx(page, "US")[1] is None
    page["fx"]["rate"] = 1 / 929.4
    assert D.report_fx(page, "US")[1] == 1 / 929.4


class _Seoul:
    """A Korean bank's home listing and its depositary share: one payment missing from the share's own history."""
    pairs = {"KRWUSD=X": 0.0007, "USDKRW=X": 1451.2}
    PAID = ("2025-03-28", "2025-06-27", "2025-09-29", "2025-12-29", "2026-03-30", "2026-06-29")

    def meta(self, s):
        return {"XB": {"name": "Example Bank", "currency": "USD"}, "999990.KS": {"name": "Example Bank", "currency": "KRW"}}[s]

    def search(self, q):
        return [{"symbol": "999990.KS", "quoteType": "EQUITY", "longname": "Example Bank"}]

    def events(self, s):
        return {"dividends": [{"date": d, "amount": 910.0} for d in self.PAID]}

    def chart(self, s, tf, days, ttl=None):
        return {"candles": [{"t": d, "c": self.pairs[s]} for d in self.PAID] if s in self.pairs else []}


def _adr(rate):
    return [CA.row("US", "XB", {"kind": "dividend", "sub": "dividend", "label": "Dividend", "text": "x", "amount": round(910 * rate, 4)}, date.fromisoformat(d))
            for d in _Seoul.PAID if d != "2025-09-29"]


def test_a_missing_foreign_dividend_is_converted_with_a_whole_rate():
    got = CA._home_missing("XB", _adr(1 / 1451.2), _Seoul(), date(2026, 10, 8))
    assert [g["ex_date"] for g in got] == ["2025-09-29"] and abs(got[0]["amount"] - 910 / 1451.2) < 1e-3
    assert CA._day_rates("KRW", _Seoul())["2025-09-29"] == 1 / 1451.2


def test_only_the_cut_history_gives_no_converted_dividend():
    only = _Seoul()
    only.pairs = {"KRWUSD=X": 0.0007}
    assert CA._day_rates("KRW", only) == {} and CA._home_missing("XB", _adr(1 / 1451.2), only, date(2026, 10, 8)) == []
