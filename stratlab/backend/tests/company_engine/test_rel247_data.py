"""Release 247, the owner's IndiGo deck and Excel model of 26 Dec 2026 ("Why are the decks having this? Again, the issue of your data"): no price history,
because its first read had found nothing and was noted as filled for a month, and a click read closes for US companies only."""
from datetime import date, datetime, timedelta, timezone

import pytest

from app import computed
from app.company_engine import reads
from app.company_engine.figures import filings_upkeep as FU, keep, kept, upkeep

NOW = datetime(2026, 12, 26, 13, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(monkeypatch):
    kv, closes, opened = {}, {}, []
    monkeypatch.setattr(upkeep, "_db", lambda: type("D", (), {"get_setting": staticmethod(kv.get), "set_setting": staticmethod(kv.__setitem__)}))
    monkeypatch.setattr(kept, "_store_get", lambda kind, r, s: closes.get((r, s)))
    monkeypatch.setattr(kept, "_store_put", lambda kind, r, s, v: closes.__setitem__((r, s), v) or True)
    monkeypatch.setattr(computed, "index", lambda kind: {"entries": {str(i): {"label": x, "at": 1.0} for i, x in enumerate(
        opened if kind == keep.KIND else [f"{r}:{s}" for r, s in closes] if kind == kept.CLOSES_KIND else [])}})
    return kv, closes, opened


def bars(region, sym, rng, tf):
    return {"candles": [{"t": (date(2026, 12, 24) - timedelta(days=30 * i)).isoformat(), "c": 100.0 + i} for i in range(120)]}


def nothing(region, sym, rng, tf):
    return {"candles": []}


def test_a_read_that_found_nothing_is_tried_again_the_next_day_not_the_next_month(store):
    assert upkeep.fill_now("IN", "INDIGO", nothing, NOW) == []
    assert not reads.closes_missing("IN", "INDIGO", NOW + timedelta(hours=1))                   # just tried: no read on every click
    assert reads.closes_missing("IN", "INDIGO", NOW + timedelta(days=1))
    assert "IN:INDIGO" in upkeep.fill_now("IN", "INDIGO", bars, NOW + timedelta(days=1))
    assert not reads.closes_missing("IN", "INDIGO", NOW + timedelta(days=1))


def test_a_fill_noted_that_left_nothing_is_read_again_by_a_click_and_by_the_idle_turn(store):
    _kv, closes, opened = store
    st = {"filled": {"IN:INDIGO": (NOW - timedelta(days=1)).isoformat(), **{f"IN:{c}": NOW.isoformat() for c in ["^NSEI", "NIFTY 50", "NIFTY"]}}}
    upkeep._save(st)
    from app.deckkit.market import INDEX
    upkeep.fill("IN", INDEX["IN"][0], bars, NOW)
    upkeep._save(upkeep.note(upkeep._load(), f"IN:{INDEX['IN'][0]}", {"rows": [1]}, NOW))
    opened.append("IN:INDIGO")
    assert reads.closes_missing("IN", "INDIGO", NOW)
    assert upkeep.candidate(NOW, upkeep._load()) == "IN:INDIGO"
    assert upkeep.tick(NOW, bars, set()) in ({"filled": "IN:INDIGO"}, {"swept": 0})
    if ("IN", "INDIGO") not in closes:
        assert upkeep.tick(NOW, bars, set()) == {"filled": "IN:INDIGO"}
    assert upkeep.candidate(NOW, upkeep._load()) is None


def test_a_short_history_is_filled_all_the_same(store):
    """A company listed this year has few month ends: filled once, not read again on every click."""
    few = lambda *a: {"candles": bars(*a)["candles"][:5]}
    upkeep.fill_now("IN", "NEWCO", few, NOW)
    assert not reads.closes_missing("IN", "NEWCO", NOW)


def test_an_indian_company_s_click_reads_its_closes_too(store, monkeypatch):
    from app import shareholders
    from app.company_engine.figures import results_xbrl
    seen = []
    monkeypatch.setattr(upkeep, "fill_now", lambda r, s, now=None: seen.append((r, s)) or [f"{r}:{s}"])
    monkeypatch.setattr(shareholders, "mark_deck", lambda s: None)
    monkeypatch.setattr(shareholders, "deck_backfill", lambda s, n: {})
    monkeypatch.setattr(results_xbrl, "refresh", lambda *a, **k: {})
    assert FU.fill("IN", "INDIGO", None, NOW)["closes"] == ["IN:INDIGO"] and seen == [("IN", "INDIGO")]
    monkeypatch.setattr(FU, "_load", lambda: {"looked": {"IN:INDIGO": NOW.isoformat()}})
    monkeypatch.setattr(reads, "old_filings", lambda *a: False)
    assert reads.filings_missing("IN", "INDIGO", NOW)                                          # its filings are current, its closes are not there
