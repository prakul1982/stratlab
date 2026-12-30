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
    # (changed on purpose, ov252: a row carries the last check its file passed)
    from app import engine_door
    v1_row = {"id": "a", "label": "India defence (PDF, 2026-12-10)", "region": "IN",
              "meta": {"gate": {"items": [{"ok": True}]}, "prices": "2026-12-10"}}
    engine_row = {"id": "b", "label": "India cement (PDF, 2026-12-09)", "region": "IN",
                  "meta": {"gate": {"items": [{"ok": True}], "engine": True}, "prices": "2026-12-09", "checks": engine_door.check_key()}}
    assert sample_deck.pick([v1_row], versions=None) is None
    assert sample_deck.pick([v1_row, engine_row], versions=None)["id"] == "b"
    assert sample_deck.engine_drawn(engine_row) and not sample_deck.engine_drawn(v1_row)


# ---------- moved from the v1 deck's tests (tests/test_export.py, test_guide164.py, test_price102.py): the routes' rules, on the engine's files ----------
@pytest.fixture
def deck_routes(monkeypatch, kept):  # noqa: F811
    """The theme deck and guide routes on the research API's fake sources, the engine's file drawn as a stand-in (its own tests draw it)."""
    from fastapi.testclient import TestClient

    from app import db, engine_door, main
    from app.auth import current_profile
    from app.intel import theme_routes as T
    usage: list = []
    monkeypatch.setattr(db, "add_usage", lambda uid, k: usage.append(k))
    monkeypatch.setattr(db, "count_usage", lambda uid, k, since=None: usage.count(k))
    monkeypatch.setattr(T, "map_for_deck", lambda R_, profile, region, q, wait=8.0, pending=None: (region, q, {"sector": q, "generated_at": 1}))
    monkeypatch.setattr(T, "primer_for", lambda r, theme, m, wait=None: ({}, False))
    made = []
    # (changed on purpose, R211: the route says how long it waits for the file; the stand-ins take it)
    monkeypatch.setattr(T, "deck_file", lambda R_, r, theme, m, profile, fmt, biz, marked=False, wait=None: made.append(("deck", fmt)) or
                        (b"%PDF-engine" if fmt == "pdf" else b"PK-engine"))
    monkeypatch.setattr(T, "guide_file", lambda R_, r, theme, m, profile, fmt, marked=False, primer=None, wait=None: made.append(("guide", fmt)) or
                        (b"%PDF-guide" if fmt == "pdf" else b"PK-guide"))
    who = {"p": {"id": "u1", "_plan": "basic", "plan": "basic"}}
    main.app.dependency_overrides[current_profile] = lambda: who["p"]
    try:
        # (changed on purpose, ov252: a file leaves only with the last check's slip; the stand-ins are files that passed it)
        for body in (b"%PDF-engine", b"PK-engine", b"%PDF-guide", b"PK-guide"):
            engine_door.checked(body)
        yield TestClient(main.app), usage, made
    finally:
        main.app.dependency_overrides.pop(current_profile, None)


def test_the_deck_route_sends_both_formats_as_one_deck_and_stops_at_the_plan_limit(deck_routes):
    # (moved, rm199: tests/test_export.py's route test drew v1's deck; the rules are the route's, on the engine's file)
    c, usage, made = deck_routes
    r = c.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content == b"%PDF-engine"
    from app.intel import theme_routes as T
    want = T.deck_file_name("AI data centers", "US", "pdf", T.market_day("US"))
    assert r.headers["content-disposition"] == f'attachment; filename="{want}"' and want.startswith("StratLab - AI data centers theme (US) - ")
    assert usage.count("deck") == 1 and "deck:theme:US:ai-data-centers" in usage
    r = c.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=pptx")      # the same theme's other format: no second count
    assert r.status_code == 200 and r.content == b"PK-engine" and r.headers["content-disposition"].endswith('.pptx"') and usage.count("deck") == 1
    usage.extend(["deck"] * 4)                                                                 # Basic: five decks a month
    r = c.get("/research/theme-dive/deck?q=AI%20chips&region=US&format=pdf")
    assert r.status_code == 402 and r.json()["detail"]["code"] == "deck_limit"
    assert r.json()["detail"]["message"].startswith("You've made 5 slide decks this month.")
    assert c.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=doc").status_code == 400
    assert made == [("deck", "pdf"), ("deck", "pptx")]


def test_the_guide_route_sends_a_file_counted_with_the_analysis_deck_as_one(deck_routes):
    # (moved, rm199: tests/test_guide164.py's route test drew v1's guide; the guide is the engine's now)
    c, usage, made = deck_routes
    r = c.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content == b"%PDF-guide"
    assert "industry guide (US)" in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('.pdf"')
    assert usage.count("deck") == 1 and "deck:theme:US:ai-data-centers" in usage
    d = c.get("/research/theme-dive/deck?q=AI%20data%20centers&region=US&format=pdf")         # the analysis deck of the same theme: no second count
    assert d.status_code == 200 and usage.count("deck") == 1
    p = c.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=pptx")
    assert p.status_code == 200 and p.content == b"PK-guide" and usage.count("deck") == 1
    assert c.get("/research/theme-dive/guide?q=AI%20data%20centers&region=US&format=doc").status_code == 400


def test_a_marked_deck_is_kept_apart_from_the_shared_store(monkeypatch, kept):  # noqa: F811
    # (moved, rm199: tests/test_price102.py's test of v1's marked deck; the engine draws both)
    T, put, made = _route(monkeypatch, "IN:batteries=v2")
    drawn = []
    monkeypatch.setattr(files, "file_for", lambda kind, fmt, *a, **k: drawn.append(k.get("marked")) or
                        (b"%PDF-M" if k.get("marked") else b"%PDF-P"))
    a = T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False, marked=True)
    b = T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False)
    assert (a, b) == (b"%PDF-M", b"%PDF-P") and drawn == [True, False] and len(put) == 1     # only the unmarked one is shared
    assert T.deck_file(R, "IN", "Batteries", M, {"id": "u"}, "pdf", False, marked=True) == a and drawn == [True, False]
