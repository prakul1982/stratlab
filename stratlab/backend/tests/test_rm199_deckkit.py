"""rm199: the shared pieces moved out of the v1 deck modules (app/deckkit) keep their behaviour after the old modules are gone.

Moved here from tests of deleted code: the candle cache read (tests/test_fix187.py's price-page test, whose deck page is gone; the cache read
is the company engine's: company_engine/inputs.price_bars) and the market index."""
from app import scan, universes
from app.deckkit import market


def test_the_candle_cache_is_read_with_the_intel_sec_module(monkeypatch):
    # fix187 (every live company deck, 12 Dec): `sec` is app.intel's; the read failed outside the try and every price was lost
    bars = [{"t": f"2026-10-{d:02d}T00:00:00-05:00", "c": 100.0 + d} for d in range(1, 21)]
    monkeypatch.setattr(universes, "resolve", lambda reg, region, items: (["US:ZZFIX"], None))
    scan._cache.set("US:ZZFIX", (0.0, bars), 60)
    assert market.bars_from_cache("ZZFIX", "US") == bars
    monkeypatch.setattr(universes, "resolve", lambda reg, region, items: ([], None))
    assert market.bars_from_cache("ZZNONE", "US") is None


def test_the_index_is_read_from_the_cache_by_its_code_or_name():
    assert market.INDEX == {"IN": ("^NSEI", "NIFTY 50"), "US": ("^GSPC", "S&P 500")}
    bars = [{"t": "2026-10-01", "c": 25000.0}]
    scan._cache.set("IN:NIFTY 50", (0.0, bars), 60)
    try:
        assert market.index_from_cache("IN") == bars
    finally:
        scan._cache.set("IN:NIFTY 50", (0.0, []), 1)
    assert str(market.market_tz("US")) == "America/New_York" and market.market_tz("IN") is market.IST
