"""ov257: faults the live log showed in the last week of December, each closed by one rule.

- a BSE company the public price history knows by its trading symbol and not by its code has its chart (none was drawn before the broker's
  morning login);
- a document's page with a long empty stretch is read at once (one search over it held the whole server for seconds);
- a theme's member whose company page couldn't be built because the minute's turn was taken is asked for again in the same run."""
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


def test_a_page_with_a_long_empty_stretch_is_read_at_once(monkeypatch):
    from app import ipo_docs, pdf_proc
    raw = "Our Promoters\n\n\nand" + "\n" * 3000 + " \n" * 3000 + "12." + "\t" * 5000 + "Shareholding of our Promoters and Promoter Group\n\nTotal  5"
    got = pdf_proc.no_long_blanks(raw)
    assert got.split() == raw.split() and len(got) < 400                  # not a word lost
    assert "Promoters\n\n\nand" in got and got.endswith("Group\n\nTotal  5")  # the ordinary gaps as they were
    monkeypatch.setattr(pdf_proc, "_here", lambda data, n: ([raw, None], 2))
    pages, count = pdf_proc.page_texts(b"%PDF", 5)
    assert pages == [got, None] and count == 2
    assert ipo_docs.HOLD_HEADS[1][1].search(got)
    began = time.process_time()
    ipo_docs.shareholding(["\n" * 3000, got])
    assert time.process_time() - began < 2


def test_a_page_whose_turn_was_taken_is_asked_for_again_while_the_job_has_time():
    from app.intel import theme_routes as TR
    from app.stock_pages import Busy
    asked, slept = [], []

    def build(region, sym, free_at=3):
        asked.append(sym)
        if len(asked) < free_at:
            raise Busy()
        return {"years": [1]}
    assert TR._build_in_turn(build, "IN", "539337", time.monotonic() + 60, sleep=slept.append) == {"years": [1]}
    assert len(asked) == 3 and slept == [TR.GAP_FIX_AGAIN] * 2
    # the job's time over, or another fault: said at once, as before
    del asked[:], slept[:]
    with pytest.raises(Busy):
        TR._build_in_turn(build, "US", "AAA", time.monotonic() + 5, sleep=slept.append)
    with pytest.raises(ZeroDivisionError):
        TR._build_in_turn(lambda r, s: 1 / 0, "US", "AAA", time.monotonic() + 60, sleep=slept.append)
    assert len(asked) == 1 and slept == []
