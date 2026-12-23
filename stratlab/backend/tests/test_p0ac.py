"""p0ac (the owner's "Air conditioners (room ACs and cooling components) in India", live Release 158, 12 Dec): its map was written again
and its base became 144 auto-component makers, "Auto Components & Equipments" and "Trading - Auto components", matched by words_pick on the
bracket's generic "components" (the AI's pick was none: its prompt picks none when every industry is much wider than the theme).
- words_pick matches only on words that name something, the theme's head (outside brackets) first;
- a words-only base the theme's previous live members contradict (under 30% shared) is not taken: the previous pick stands;
- a redrawn map's check never removes, on its own, a member the previous map's read had confirmed on its own words."""
from datetime import datetime, timezone

from app.intel import theme_base as B
from app.intel import theme_routes as TR
from tests.test_themes_base import INDEX

AC = "Air conditioners (room ACs and cooling components) in India"


def known(region):
    return {B.key(i): i for i in INDEX[region]["industries"]}


def none_picked(system, text):
    return {"industries": []}


def busy(system, text):
    raise RuntimeError("busy")


def test_the_ac_theme_meets_no_auto_industry_on_its_bracket_words():
    assert B.words_pick(AC, known("IN")) == []
    assert not any("auto" in i.lower() for i in B.words_pick(AC, known("IN")))
    rows = [{"symbol": f"A{i}", "industry": "Auto Components & Equipments", "market_cap": 10.0} for i in range(20)] + \
        [{"symbol": "T1", "industry": "Trading - Auto components", "market_cap": 1.0}, {"symbol": "H1", "industry": "Household Appliances"}]
    store = {}
    got = B.industries_for("IN", AC, rows, none_picked, store.get, store.__setitem__)
    assert got["industries"] == [] and got["how"] == "ai"            # the AI said none: the map's own companies, no wrong base
    got = B.industries_for("IN", AC + " ", rows, busy, {}.get, lambda k, v: None)
    assert got["industries"] == [] and got["how"] == "pending"       # the AI busy: asked again, never a words base on "components"


def test_a_genuine_words_match_still_works():
    assert B.words_pick("Paints", known("IN")) == ["Paints"]
    assert "Auto Components & Equipments" in B.words_pick("Auto components", known("IN"))
    assert "Trading - Auto components" in B.words_pick("Auto components", known("IN"))
    assert B.words_pick("fertilisers", {B.key("Fertilizers"): "Fertilizers"}) == ["Fertilizers"]


def test_generic_words_alone_never_match_and_the_head_comes_first():
    k = {B.key(x): x for x in ("Cement & Cement Products", "Iron & Steel", "Auto Components & Equipments", "Electrical Equipment")}
    assert B.words_pick("Cooling components", k) == []                       # "components" names nothing
    assert B.words_pick("Equipment and parts makers", k) == []
    assert B.words_pick("Cement (steel components)", k) == ["Cement & Cement Products"]          # the head first
    assert B.words_pick("Building boom (cement and steel components)", k) == ["Cement & Cement Products", "Iron & Steel"]  # head matches none
    assert B.words_pick("Steel pipes and cement", {**k, B.key("Steel Pipes"): "Steel Pipes"}) == ["Steel Pipes"]     # the most head words


ROWS = [{"symbol": f"W{i}", "industry": "Widget Makers", "market_cap": 10.0} for i in range(10)] + \
    [{"symbol": f"P{i}", "industry": "Household Appliances", "market_cap": 5.0} for i in range(6)]


def test_a_words_base_the_previous_members_contradict_is_not_taken():
    prev = {"P0", "P1", "P2", "P3", "P4", "W0"}                                  # 1 of the 10 widget makers was a member before
    store = {}
    got = B.industries_for("IN", "Widgets", ROWS, none_picked, store.get, store.__setitem__, previous=lambda: prev)
    assert got["industries"] == [] and got["how"] == "ai"
    assert got["guard"]["words"] == ["Widget Makers"] and got["guard"]["shared"] == 1 and got["guard"]["base"] == 10
    # the previous stored pick stands when the AI can't answer now
    store = {"theme:industries:IN:widgets": '{"at": "2020-01-01T00:00:00+00:00", "industries": ["Household Appliances"], "rules": 1}'}
    got = B.industries_for("IN", "Widgets", ROWS, busy, store.get, store.__setitem__, previous=lambda: prev)
    assert got["industries"] == ["Household Appliances"] and got["how"] == "ai" and got["guard"]["kept"] == ["Household Appliances"]


def test_a_words_base_the_previous_members_share_is_taken():
    store = {}
    prev = {f"W{i}" for i in range(4)} | {"P0"}                                  # 4 of 10 (40%)
    got = B.industries_for("IN", "Widgets", ROWS, none_picked, store.get, store.__setitem__, previous=lambda: prev)
    assert got["industries"] == ["Widget Makers"] and got["how"] == "words" and "guard" not in got
    got = B.industries_for("IN", "Widgets", ROWS, none_picked, {}.get, lambda k, v: None, previous=lambda: {"P0", "P1"})
    assert got["industries"] == ["Widget Makers"]                                # too few members before to judge by
    got = B.industries_for("IN", "Widgets", ROWS, none_picked, {}.get, lambda k, v: None, previous=set)
    assert got["industries"] == ["Widget Makers"]                                # a theme read for the first time
    now = datetime(2026, 12, 12, tzinfo=timezone.utc)
    assert B.industries_for("IN", "Widget Makers", ROWS, busy, {}.get, lambda k, v: None, now=now,
                            previous=lambda: {"P0", "P1", "P2"})["industries"] == ["Widget Makers"]       # its own name: always its industry


def test_a_redrawn_map_carries_the_previous_members_and_confirmed_ones(monkeypatch):
    snap = {"stamp": 1700000000, "layers": ["A", "B"], "cos": {"X1": [1.0, 0], "X2": [1.0, 1]}, "rest": {"X3": 1},
            "why": {"X1": "in A: " + B.CONFIRMED_SAID + " A's work", "X2": "in B: filed under an official industry"}}
    monkeypatch.setattr(TR.theme_changes, "stored", lambda region, name: {"snap": snap})
    assert TR.previous_members("IN", "Theme", {"generated_at": 1800000000}) == {"X1", "X2", "X3"}       # any map's
    assert TR.previous_confirmed("IN", "Theme", {"generated_at": 1700000000}) == {"X1": "confirmed", "X2": "member"}
    assert TR.previous_confirmed("IN", "Theme", {"generated_at": 1800000000}) == {"X1": "confirmed"}    # (p0ac: another map, confirmed)


def test_rules_bumped_so_the_live_theme_is_checked_again():
    assert B.RULES == 89 and TR.PLACE_CARRY[89] == 88 and TR.PLACE_CARRY[88] == 87 and TR.PLACE_CARRY[87] == 86 and TR.EARLIER_MAX == 44 and B.PICK_RULES <= 86  # (changed on purpose, grown214: rules 89); (changed on purpose, place213, 23 Dec: rules 88)
