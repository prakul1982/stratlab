"""rm199 (the owner: "scrap the old one fully and let the new one take over everything"): a theme's deck and guide are the engine's, or
an honest "not ready", never v1's files.

- with no engine version served (the dive says "not_ready"), or a file the engine cannot draw, the deck and the guide answer 503
  "deck_not_ready" in plain words, and nothing is counted;
- the Free plan's marked deck is the engine's own, with the engine's mark on every page;
- the sample deck offered on the Plans page is only ever one the engine drew."""
from types import SimpleNamespace

import pytest

from app import sample_deck
from app.theme_engine import files
from tests.theme_engine.test_polish171_files import IST, _route
from tests.theme_engine.test_r3c_switch import kept  # noqa: F401  (the settings-table fixture)

M = {"sector": "Batteries", "generated_at": 1}
R = SimpleNamespace(IST=IST)


def test_a_not_ready_dive_has_no_deck_and_no_guide_never_v1s(monkeypatch, kept):  # noqa: F811
    T, put, made = _route(monkeypatch, "IN:batteries=v2")
    monkeypatch.setattr(T, "engine_dive", lambda r, theme, m, dive, profile=None: {**dive, "engine_fallback": "not_ready",
                                                                                  "engine_served": "none"})
    with pytest.raises(T.DeckNotReady):
        T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False)
    with pytest.raises(T.DeckNotReady):
        T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False, marked=True)
    with pytest.raises(T.DeckNotReady):
        T.guide_file(R, "IN", "Batteries", M, {"id": "u"}, "pptx")
    assert made == [] and put == [] and not T.DECK_CACHE._d


def test_the_routes_say_not_ready_plainly_and_count_nothing(monkeypatch, kept):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import db, main
    from app.auth import current_profile
    from app.intel import theme_routes as T
    counted = []
    monkeypatch.setattr(db, "add_usage", lambda uid, k: counted.append(k))
    monkeypatch.setattr(T, "map_for_deck", lambda R_, profile, region, q, wait=8.0, pending=None: ("IN", "Batteries", dict(M)))
    monkeypatch.setattr(main, "check_deep", lambda profile, kind, sym, region, mark=None: mark)
    monkeypatch.setattr(T, "primer_for", lambda r, theme, m, wait=None: ({}, False))

    def nope(*a, **k):
        raise T.DeckNotReady("Batteries", "deck")

    def nope_g(*a, **k):
        raise T.DeckNotReady("Batteries", "guide")
    monkeypatch.setattr(T, "deck_file", nope)
    monkeypatch.setattr(T, "guide_file", nope_g)
    main.app.dependency_overrides[current_profile] = lambda: {"id": "u1", "plan": "pro", "_plan": "pro"}
    try:
        c = TestClient(main.app)
        r = c.get("/research/theme-dive/deck?q=Batteries&region=IN&format=pdf")
        assert r.status_code == 503 and r.json()["detail"]["code"] == "deck_not_ready"
        assert r.json()["detail"]["message"].startswith("The Batteries deck isn't ready")
        r = c.get("/research/theme-dive/guide?q=Batteries&region=IN&format=pdf")
        assert r.status_code == 503 and r.json()["detail"]["message"].startswith("The Batteries industry guide isn't ready")
        assert counted == []
    finally:
        main.app.dependency_overrides.pop(current_profile, None)


def test_frees_marked_deck_is_the_engines_with_its_own_mark(monkeypatch, kept):  # noqa: F811
    T, put, made = _route(monkeypatch, "IN:batteries=v2")
    asked = []
    monkeypatch.setattr(files, "file_for", lambda kind, fmt, *a, **k: asked.append((kind, fmt, k.get("marked"))) or b"%PDF-engine-marked")
    assert T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False, marked=True) == b"%PDF-engine-marked"
    assert asked == [("analysis", "pdf", True)] and put == []          # a marked file is never kept in the shared store
    assert "v1-deck" not in made


def test_the_engines_mark_is_the_made_with_line_and_the_themes_public_address():
    from app.deckkit import mark
    assert mark.MADE_WITH == "Made with StratLab · stratlab.studio"
    spec = {"header": {}}
    footer = files.footer_of(spec, f"{mark.MADE_WITH} · stratlab.studio/themes/in/batteries")
    assert footer.startswith("Made with StratLab · stratlab.studio")


def test_the_sample_deck_is_only_ever_one_the_engine_drew():
    v1_row = {"id": "a", "label": "India defence (PDF, 2026-12-10)", "region": "IN",
              "meta": {"gate": {"items": [{"ok": True}]}, "prices": "2026-12-10"}}
    engine_row = {"id": "b", "label": "India cement (PDF, 2026-12-09)", "region": "IN",
                  "meta": {"gate": {"items": [{"ok": True}], "engine": True}, "prices": "2026-12-09"}}
    assert sample_deck.pick([v1_row], versions=None) is None
    assert sample_deck.pick([v1_row, engine_row], versions=None)["id"] == "b"
    assert sample_deck.engine_drawn(engine_row) and not sample_deck.engine_drawn(v1_row)
