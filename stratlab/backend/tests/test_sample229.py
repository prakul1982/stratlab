"""Release 229 (the owner, 25 Dec 2026: "no deck here?", /sample-deck with nothing to give): the deck made each night was past the store's limit, and the
storage cleaner had taken the last one kept."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import computed, library_admin, sample_deck


def test_a_large_deck_is_kept():
    assert computed.entry_max("deck:theme") >= 3 * 817_776


def test_the_cleaner_never_takes_the_deck_visitors_are_offered(monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(days=4)).timestamp()
    monkeypatch.setattr(computed, "index", lambda k: {"entries": {"offered": {"at": old, "meta": {}}, "another": {"at": old, "meta": {}}}})
    monkeypatch.setattr(library_admin, "deck_served", lambda meta, at: "an earlier day's")
    monkeypatch.setattr(sample_deck, "chosen", lambda *a: {"id": "offered"})
    assert library_admin.old_decks() == ["another"]
    monkeypatch.setattr(sample_deck, "chosen", lambda *a: None)
    assert sorted(library_admin.old_decks()) == ["another", "offered"]


def test_the_page_with_no_deck_is_not_cached(monkeypatch):
    monkeypatch.setattr(sample_deck, "chosen", lambda *a: None)
    sample_deck._PAGE.clear()
    assert sample_deck.sample_deck_page().headers["cache-control"] == "no-store"


# ---------- Release 257 (31 Dec): the list of kept decks forgot that a deck had passed today's checks, so none was ever offered ----------
@pytest.fixture
def store(monkeypatch):
    kept: dict = {}
    monkeypatch.setattr(computed.db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(computed.db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(computed.db, "update_setting", lambda k, f: kept.__setitem__(k, v) if (v := f(kept.get(k))) is not None else None)
    from app.intel import theme_routes
    theme_routes.DECK_CACHE.clear()
    yield kept
    theme_routes.DECK_CACHE.clear()


def _draw(monkeypatch, drawn: list):
    """The sample theme's PDF through the one place a theme's file is kept (theme_routes.drawn_file)."""
    from app import engine_door
    from app.intel import theme_routes
    from app.theme_engine import files
    monkeypatch.setattr(files, "file_for", lambda *a, **k: drawn.append(1) or engine_door.checked(b"%PDF-1.7 the sample deck"))
    monkeypatch.setattr(theme_routes, "engine_gate", lambda dive: {"engine": True, "items": [{"id": "all", "ok": True}]})
    theme_routes.DECK_CACHE.clear()
    return theme_routes.drawn_file("analysis", ("IN", "defence", "2026-12-30"), "India defence (PDF, 2026-12-31)", "IN", "India defence", {},
                                   {"as_of": "2026-12-30"}, {}, "pdf", False, keep=True)


def test_a_deck_just_made_is_the_deck_visitors_are_offered(store, monkeypatch):
    """Through the real store and its list: fails on Release 256 (chosen() was None the moment the deck was kept)."""
    assert sample_deck.chosen() is None
    drawn: list = []
    _draw(monkeypatch, drawn)
    row = sample_deck.chosen()
    assert row and row["label"].startswith("India defence") and sample_deck.sample_info()["available"] is True
    assert row["meta"]["drawn"] and row["meta"]["prices"] == "2026-12-30"          # so the night's turn knows it is today's and doesn't make it again


def test_a_deck_kept_before_the_list_said_so_is_offered_once_it_is_read_again(store, monkeypatch):
    """The decks Releases 255 and 256 kept are whole and passed: reading one again is enough, it is not drawn a second time."""
    drawn: list = []
    _draw(monkeypatch, drawn)
    k = computed.INDEX + "deck:theme"
    ix = json.loads(store[k])
    for e in ix["entries"].values():
        e["meta"].pop("checks"), e["meta"].pop("drawn")
    store[k] = json.dumps(ix)
    assert sample_deck.chosen() is None
    _draw(monkeypatch, drawn)
    assert drawn == [1] and sample_deck.chosen()["meta"]["drawn"]
