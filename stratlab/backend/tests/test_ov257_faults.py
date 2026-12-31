"""ov257: faults the live log showed in the last week of December, each closed by one rule.

- a BSE company the public price history knows by its trading symbol and not by its code has its chart (none was drawn before the broker's
  morning login)."""
import time

import httpx
import pytest

from app.intel.net import NotFound
from app.intel.yahoo import Yahoo


def _yahoo(known: dict[str, int]):
    asked = []

    def answer(req):
        sym = req.url.path.rsplit("/", 1)[1]
        asked.append(sym)
        n = known.get(sym)
        if n is None:
            return httpx.Response(404, json={"chart": {"result": None, "error": {"code": "Not Found"}}})
        now = int(time.time())
        ts = [now - 86400 * (n - i) for i in range(n)]
        q = {k: [10.0 + i for i in range(n)] for k in ("open", "high", "low", "close", "volume")}
        return httpx.Response(200, json={"chart": {"result": [{"meta": {"exchangeTimezoneName": "Asia/Kolkata", "symbol": sym}, "timestamp": ts,
                                                               "indicators": {"quote": [q]}}], "error": None}})
    y = Yahoo(transport=httpx.MockTransport(answer))
    return y, asked


def test_a_bse_company_unknown_by_its_code_is_asked_for_by_its_trading_symbol():
    y, asked = _yahoo({"TITANBIO.BO": 200, "500325.BO": 200, "GONE.BO": 1})
    y.bse_name = {"524717": "TITANBIO", "539337": "GONE", "500325": "RELIANCE", "111111": "111111"}.get
    assert len(y.chart("524717.BO", "1d", 400)["candles"]) > 100 and asked == ["524717.BO", "TITANBIO.BO"]
    y.chart("524717.BO", "1h", 30)
    assert asked[2:] == ["TITANBIO.BO"]                                  # by that name from then on
    del asked[:]
    y.chart("500325.BO", "1d", 400)
    assert asked == ["500325.BO"]                                        # one the source knows by code is asked for once
    # a name with no history under it, one with no name, and any other symbol: no such prices, as before
    for sym in ("539337.BO", "111111.BO", "222222.BO", "NOSUCH.NS", "ZZZZ"):
        with pytest.raises(NotFound):
            y.chart(sym, "1d", 400)
    assert "GONE.NS" not in asked and y.events("524717.BO")["dividends"] == []
