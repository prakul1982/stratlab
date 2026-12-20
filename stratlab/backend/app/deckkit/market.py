"""Market pieces (rm199: moved unchanged from company_deck.py and deck.py): the index a region's prices are read against (`INDEX`), the
daily candles the scan cache holds for a company and for the index (`bars_from_cache`, `index_from_cache`: never a read of a source), and
the time zone a market dates itself in (`market_tz`)."""
from __future__ import annotations

from datetime import timedelta, timezone


IST = timezone(timedelta(hours=5, minutes=30))


def market_tz(region: str | None):
    """r60b (LIVE9A-005): the timezone a deck dates itself in: its market's (New York for a US theme, India's otherwise)."""
    if region == "US":
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/New_York")
    return IST


INDEX = {"IN": ("^NSEI", "NIFTY 50"), "US": ("^GSPC", "S&P 500")}


# ---------- what the server stores (no source is asked anything while the deck is made) ----------
def _bars_from_cache(sym: str, region: str) -> list[dict] | None:
    """The company's daily candles as the scan cache holds them (the deep dive's own price check has just read them), or None.
    fix187 (every live company deck, 12 Dec: no "Share price over the year" page in TCS, Polycab, Subros or Apple): `sec` is app.intel's,
    never app's; the import failed outside the try, so gather left the price out for every company."""
    try:
        from .. import main, scan, universes
        from ..intel import sec
        s = sec.price_symbol(sym) if region == "US" else sym
        ids, _ = universes.resolve(main.markets, region, [{"symbol": s}])
        hit = scan._cache.get(ids[0]) if ids else None
    except Exception:
        return None
    bars = hit[1] if isinstance(hit, tuple) else hit
    return bars or None


def _index_from_cache(region: str) -> list[dict] | None:
    from .. import scan
    code, name = INDEX[region]
    for key in (f"{region}:{code}", f"{region}:{name}"):
        hit = scan._cache.get(key)
        bars = hit[1] if isinstance(hit, tuple) else hit
        if bars:
            return bars
    return None


bars_from_cache = _bars_from_cache
index_from_cache = _index_from_cache
