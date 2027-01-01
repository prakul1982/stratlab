"""Release 261: what was kept from figures that today's rules read otherwise (a theme's page, its dive, a passing build, a drawn deck) is never shown as current,
not even for the seconds its new one takes: a page kept under earlier checks is otherwise shown at once (speed260)."""
import pytest

from app import engine_door, leader, refigured, sample_deck
from app.intel import theme_library, theme_routes
from app.theme_engine import best, served
from tests.test_r66e_fixes import keep, payload, w  # noqa: F401 (the stored-library fixture)
from tests.test_speed260 import _done
from tests.test_us211_speed import _ready, slow  # noqa: F401

DIVE = {"sector": "Ships", "as_of": "2026-12-18", "layers": [{"layer": "Yards", "companies": [{"symbol": "WMB", "revenue": 14899.0}, {"symbol": "JNJ"}]}]}


@pytest.fixture(autouse=True)
def listed(monkeypatch):
    monkeypatch.setattr(refigured, "_list", lambda *_: {"WMB": "SOst"})


@pytest.fixture()
def us(slow, monkeypatch):  # noqa: F811
    """A US theme's page kept before Release 261 with a changed company in it; the new one takes as long as the gate is shut."""
    from app.theme_engine import serve
    new = {"on": False}
    monkeypatch.setattr(theme_routes, "dive_of", lambda *a, **k: {**DIVE, **({refigured.RULE_KEY: refigured.rule()} if new["on"] else {})})
    monkeypatch.setattr(serve, "dives_for", lambda r, theme, m, dive: slow["gate"].wait(20) and {"all": {**dive, "mark": "new" if new["on"] else "old"}, "gated": None})
    m = {**slow["m"], "_library": "ship"}
    tid = serve.theme_id("ships", m)
    served.put("US", tid, {"all": {**DIVE, "mark": "old"}, "gated": None}, "x", "y")
    served._due.clear()
    new["on"] = True
    return {**slow, "tid": tid, "m": m, "see": lambda **k: theme_routes.page_dive("US", "ships", m, None, **k)}


def test_a_theme_page_of_old_figures_is_made_again_before_it_is_shown(us):
    for asked in (False, True):                                # the page, and a deck of it
        with pytest.raises(theme_routes.Preparing):
            us["see"](asked=asked)
    us["gate"].set()
    _ready()
    assert us["see"]()["mark"] == "new"


def test_one_whose_companies_read_the_same_or_of_todays_rule_is_shown_at_once(us, monkeypatch):
    monkeypatch.setattr(refigured, "_list", lambda *_: {"BAC": "n"})
    assert us["see"]()["mark"] == "old"
    monkeypatch.setattr(refigured, "_list", lambda *_: {"WMB": "SOst"})
    assert served.get("US", us["tid"], True) is None
    served.put("US", us["tid"], {"all": {**DIVE, "mark": "today", refigured.RULE_KEY: refigured.rule()}, "gated": None}, "x", "y")
    assert served.get("US", us["tid"], True)["dive"]["mark"] == "today" and not refigured.old_dive("IN", DIVE)
    us["gate"].set()
    _done("theme-page")


def test_a_kept_dive_of_old_figures_is_neither_served_nor_stood_in_with(monkeypatch):
    from app import computed, public_themes
    old, new = {"value": {"dive": DIVE}, "at": 1.0}, {"value": {"dive": {**DIVE, refigured.RULE_KEY: refigured.rule()}}, "at": 1.0}
    got = {}
    monkeypatch.setattr(computed, "index", lambda kind: {"entries": {"k": {"region": "US", "at": 1.0, "meta": {"q": "ship"}}}})
    monkeypatch.setattr(computed, "get_hk", lambda *a, **k: got["row"])
    monkeypatch.setattr(computed, "get", lambda *a, **k: got["row"])
    for row, shown in ((old, False), (new, True)):
        got["row"] = row
        assert bool(theme_routes.latest_dive("US", "ship")) is shown and bool(public_themes._dive("US", "ship", {"sector": "Ships"})) is shown
    assert theme_routes._of_old_figures("US", "ship") and not theme_routes._of_old_figures("US", "never opened")


def test_a_build_that_passed_on_old_figures_does_not_stand_in_for_one_that_fails(monkeypatch):
    class Kept:
        def __init__(self, graded):
            self.graded = graded

        def good(self, r, sid):
            return {"model_key": "sha256:old", "graded": self.graded}

        def get_model(self, key):
            return {"symbol": "WMB"}

        def published(self, r, sid):
            return None

        def keep_good(self, r, sid, key, graded):
            self.graded = graded
    from app.theme_engine import contracts
    monkeypatch.setattr(contracts, "from_json", lambda cls, js: type("M", (), {})())
    summ = {"counts": {"P0": 0}, "gates_v": 10 ** 6, "passed": True}
    find = lambda graded, r="US", sym="WMB": best.good_candidate(Kept(graded), r, sym, "sha256:new", None, None, "company", again=False)[0]      # noqa: E731
    assert find(summ) is None and find(summ, sym="JNJ") and find(summ, r="IN")
    assert find({**summ, refigured.RULE_KEY: refigured.rule()})["model_key"] == "sha256:old"
    store = Kept(summ)                                         # the same model passing today says so on its record
    best.note_good(store, "US", "WMB", "sha256:old", summ, "company")
    assert store.graded[refigured.RULE_KEY] == refigured.rule()


def test_a_us_sample_deck_of_old_figures_is_not_offered():
    row = {"region": "US", "meta": {"checks": engine_door.check_key()}}
    assert not sample_deck.passes_today(row) and sample_deck.passes_today({**row, "region": "IN"})
    assert sample_deck.passes_today({**row, "meta": {**row["meta"], refigured.RULE_KEY: refigured.rule()}})


def test_the_themes_of_old_figures_are_made_again_after_the_release(us, monkeypatch):
    from app import computed
    made, real = [], computed.index
    ix = {theme_library.KIND: {"entries": {"a": {"region": "US", "meta": {"q": "ship", "rules": theme_routes.theme_base.RULES}}}},
          theme_library.DIVE: {"entries": {"k": {"region": "US", "at": 1.0, "meta": {"q": "ship"}}}}}
    monkeypatch.setattr(computed, "index", lambda kind: ix.get(kind) or real(kind))
    monkeypatch.setattr(leader, "leading", lambda: True)
    monkeypatch.setattr(theme_library, "stored", lambda r, name: {"payload": us["m"], "name": name})
    monkeypatch.setattr(theme_routes, "_make_page", lambda r, name, m, *a, **k: made.append((r, name)))
    assert theme_routes.check_kept_pages(pause=0) == 1 and made == [("US", "ship")]
    assert theme_routes.check_kept_pages(pause=0) == 0
