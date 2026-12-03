"""acc123: rules from the LIVE21 researcher A review (each test fails on Release 106 + tax landing)."""
from app import main  # noqa: F401, I001
from app.intel import grounding


def test_a_moving_average_distance_is_never_frozen_in_a_read_N03():
    for s in ("Shares trade 23.3% below their 50-day average.", "The price is 2.2% below its 50-day moving average.",
              "The 50-day average sits 14.0% above the 200-day average, so the price is 3.5% above its 200-day average."):
        assert grounding.frozen_price_fact(s), s
    assert not grounding.frozen_price_fact("The company uses a 50-day notice period for tenders.")
    assert not grounding.frozen_price_fact("Revenue grew 12% as the order book rose.")


def test_a_market_value_in_a_read_is_the_pages_of_now_N03():
    facts = {"market_cap": "₹18.07 lakh crore"}
    assert grounding.cap_current("Reliance's market value is ₹18.07 lakh crore.", facts)
    assert not grounding.cap_current("Reliance's market value is ₹17.86 lakh crore.", facts)
    assert grounding.cap_current("Revenue was ₹10.5 lakh crore.", facts)          # not a market value
    assert grounding.cap_current("Reliance's market value is ₹17.86 lakh crore.", {})   # no figure to judge by


def test_a_us_read_is_dated_on_the_new_york_day_N04(monkeypatch):
    import datetime as dt
    from app.intel import ai
    # 4 Dec 01:00 IST is still 3 Dec in New York
    class Fake(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return dt.datetime(2026, 12, 3, 20, 0, tzinfo=dt.timezone.utc).astimezone(tz)
    monkeypatch.setattr(dt, "datetime", Fake)
    assert ai.exchange_date("US").isoformat() == "2026-12-03"
