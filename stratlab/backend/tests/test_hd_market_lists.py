"""31 Dec: what the market-wide lists hold."""
from app import main  # noqa: F401, I001  (main first: it loads the modules in the order they need)
import httpx
import pytest
from types import SimpleNamespace

from app.intel import company as C, filings as F
from tests.test_review_r7t import StubKite


def test_a_rights_entitlement_is_not_a_company_whatever_its_number():
    """The exchange's list names a company's second issue of rights "CAMLIN-RE1" (31 Dec): it counted as a company, at 5 paise, in every
    list of all NSE stocks, "-RE" and "-PP" alone being left out."""
    rows = [*(f"CO{i},Company {i} Limited,EQ,01-Jan-2010,10,1,INE{i:09d},10" for i in range(150)), "CAMLIN-RE1,Camlin Fine Sciences Limited,BE,28-DEC-2026,1,1,INE052I20018,1",
            "OLD-RE,Old Limited,BE,28-DEC-2026,1,1,INE052I20019,1", "PART-PP1,Part Paid Limited,EQ,28-DEC-2026,1,1,INE052I20020,1", "M-REAL,M Real Limited,EQ,28-DEC-2026,1,1,INE052I20021,1"]
    text = "SYMBOL,NAME OF COMPANY, SERIES, DATE OF LISTING, PAID UP VALUE, MARKET LOT, ISIN NUMBER, FACE VALUE\n" + "\n".join(rows)
    got = [c["symbol"] for c in F.NSEFilings(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=text))).all_equities()]
    assert len(got) == 151 and got[-1] == "M-REAL"


# ---------- every Indian index on a tile is the exchange's own, not the other source's last tick ----------
@pytest.mark.parametrize("sym,name,opened,close", [("^INDIAVIX", "INDIA VIX", 13.3875, 13.37), ("^CRSLDX", "NIFTY 500", 23461.25, 23642.85), ("^CNXIT", "NIFTY IT", 31839.0, 32097.05)])
def test_every_indian_index_tile_ends_on_the_exchanges_close(monkeypatch, sym, name, opened, close):
    """31 Dec, live: India VIX stood at 13.3875, its opening figure, hours after it closed at 13.37: only three indices were read from the broker."""
    monkeypatch.setattr(C, "market_open", lambda region, now=None: False)
    monkeypatch.setattr(C, "market_today", lambda region, now=None: "2026-12-31")
    k = StubKite({f"NSE:{name}": {"price": close, "open": opened, "high": close + 1, "low": opened - 1, "at": "2026-12-31T15:30:00+05:30"}},
                 [{"t": "2026-12-30T00:00:00+05:30", "o": 1.0, "h": 9e9, "l": 1.0, "c": 13.0, "v": 0.0},
                  {"t": "2026-12-31T00:00:00+05:30", "o": opened, "h": opened, "l": opened, "c": opened, "v": 0.0}])
    k.by_symbol = lambda s, ex="NSE": {"token": 7} if (ex, s) == ("NSE", name) else None

    class Other:
        def chart(self, *a, **kw):
            return {"meta": {"currency": "INR"}, "candles": list(k.candles)}
    got = C.Research(k, finnhub=SimpleNamespace(ready=lambda: False), yahoo=Other()).chart("IN", sym, "3m", "1d")
    assert got["source"] == "Kite" and got["candles"][-1]["c"] == close
