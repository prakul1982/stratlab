"""Release 229 (the owner, 25 Dec 2026: "no deck here?", /sample-deck with nothing to give): the deck made each night was past the store's limit, and the
storage cleaner had taken the last one kept."""
from datetime import datetime, timedelta, timezone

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
