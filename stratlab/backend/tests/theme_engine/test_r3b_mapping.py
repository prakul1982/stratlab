"""Release 3 builder B: segment names mapped onto a family's taxonomy (lens/mapping.py): the rules first, the AI only as a constrained,
validated and kept fallback. The asker is a fake here (no network): it records what it is asked and answers what the test gives it."""
import json

from app.theme_engine import store
from app.theme_engine.contracts import Company, LayerDef, Membership, MembershipDecision, Segment
from app.theme_engine.lens import library as L
from app.theme_engine.lens import mapping as M

DUR = L.get("durables")
BANKS = L.get("banks")


class FakeAsker:
    """The Asker's call shape (purpose, system, text) -> answer; counts calls and keeps what it was asked."""
    model = "ai:fake"

    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.calls = answer, fail, []

    def __call__(self, purpose, system, text):
        if self.fail:
            raise AssertionError("asked although the answer is kept")
        self.calls.append((purpose, system, json.loads(text)))
        return self.answer(json.loads(text)) if callable(self.answer) else self.answer


def test_the_rules_map_a_name_by_its_own_name_then_by_its_words():
    m = M.match(DUR, "Room air conditioners")
    assert (m["segment"], m["method"], m["confidence"]) == ("room_ac", "exact", "high")
    m = M.match(DUR, "Unitary Cooling Products (Room ACs)")
    assert (m["segment"], m["method"]) == ("room_ac", "words") and m["evidence"][0]["says"]
    m = M.match(DUR, "Electro-mechanical projects and packaged air conditioning")
    assert m["segment"] == "commercial_hvac"


def test_others_and_eliminations_are_in_no_segment_and_never_asked_about():
    for n in ("Others", "Unallocated", "Inter-segment eliminations", "Corporate and others"):
        m = M.match(BANKS, n)
        assert (m["segment"], m["method"]) == (None, "unallocated"), n
    a = FakeAsker({"map": []})
    M.map_names(BANKS, ["Others", "Treasury"], a)
    assert a.calls == []


def test_a_name_that_says_two_segments_equally_is_ambiguous_not_guessed():
    m = M.match(L.get("telecom"), "Mobile and broadband")
    assert (m["segment"], m["method"]) == (None, "ambiguous") and len(m["evidence"]) == 2


def test_a_layer_is_mapped_by_its_name_else_by_its_definition_at_low_confidence():
    x = LayerDef(id="x", name="Branded makers", definition="They sell split and window air conditioners to homes.")
    m = M.match_layer(DUR, x)
    assert (m["segment"], m["method"], m["confidence"]) == ("room_ac", "definition", "low")


def test_the_ai_is_asked_once_about_only_what_the_rules_leave_and_its_answer_is_checked():
    names = ["Room air conditioners", "Residential cooling", "Cooling solutions for buildings", "Gizmos", "Widgets", "Others"]

    def answer(q):
        assert sorted(q["NAMES"]) == ["Cooling solutions for buildings", "Gizmos", "Residential cooling", "Widgets"]
        assert {t["id"] for t in q["TAXONOMY"]} == {g.id for g in DUR.segments}
        return {"map": [{"name": "Residential cooling", "segment": "room_ac", "words": "Residential"},
                        {"name": "Cooling solutions for buildings", "segment": "commercial_hvac", "words": "for skyscrapers"},   # words not in it
                        {"name": "Gizmos", "segment": "teleporters", "words": "Gizmos"},                                     # not an id
                        {"name": "Widgets", "segment": "none", "words": "Widgets"},
                        {"name": "Not asked", "segment": "room_ac", "words": "Not"}]}                                         # never asked
    a = FakeAsker(answer)
    got = M.map_names(DUR, names, a)
    assert len(a.calls) == 1 and a.calls[0][0] == M.PURPOSE
    assert got["Room air conditioners"]["method"] == "exact"
    assert (got["Residential cooling"]["segment"], got["Residential cooling"]["method"]) == ("room_ac", "ai")
    assert got["Residential cooling"]["evidence"] == [{"source": "ai:fake", "says": "Residential"}]
    assert got["Cooling solutions for buildings"]["segment"] is None and "not in the name" in got["Cooling solutions for buildings"]["why"]
    assert got["Gizmos"]["segment"] is None and "not in the taxonomy" in got["Gizmos"]["why"]
    assert (got["Widgets"]["segment"], got["Widgets"]["method"]) == (None, "ai")
    assert "Not asked" not in got and got["Others"]["method"] == "unallocated"


def test_a_kept_answer_is_used_again_without_asking():
    st = store.Store(store.MemoryBackend())
    a = FakeAsker({"map": [{"name": "Residential cooling", "segment": "room_ac", "words": "Residential cooling"}]})
    M.map_names(DUR, ["Residential cooling"], a, st)
    again = M.map_names(DUR, ["Residential cooling"], FakeAsker(fail=True), st)
    assert again["Residential cooling"]["segment"] == "room_ac" and again["Residential cooling"]["kept"]
    # a rejected answer is not kept: the next build asks again
    bad = FakeAsker({"map": [{"name": "Gizmos", "segment": "teleporters", "words": "Gizmos"}]})
    M.map_names(DUR, ["Gizmos"], bad, st)
    again = FakeAsker({"map": []})
    M.map_names(DUR, ["Gizmos"], again, st)
    assert len(again.calls) == 1


def test_no_asker_or_no_answer_leaves_the_rules_mapping():
    got = M.map_names(DUR, ["Gizmos"], None)
    assert got["Gizmos"]["segment"] is None and got["Gizmos"]["method"] == "none"
    got = M.map_names(DUR, ["Gizmos"], FakeAsker(None))
    assert got["Gizmos"]["segment"] is None
    got = M.map_names(DUR, ["Gizmos"], FakeAsker("not json at all"))
    assert got["Gizmos"]["segment"] is None and "no valid answer" in got["Gizmos"]["why"]


def test_maps_for_maps_each_family_s_names_onto_its_own_taxonomy():
    layers = [LayerDef(id="ac", name="Room AC makers", family="durables"), LayerDef(id="bk", name="Private banks", family="banks")]
    mem = Membership(theme_id="t", region="IN", name="Cooling", layers=layers, decisions=[
        MembershipDecision(symbol="A", role="core", layer_id="ac", confidence="high"),
        MembershipDecision(symbol="B", role="core", layer_id="bk", confidence="high"),
        MembershipDecision(symbol="C", role="supplier", layer_id="ac", confidence="high")])
    comps = {"A": Company(symbol="A", region="IN", name="A", segments=[Segment(name="Residential cooling"), Segment(name="Projects")]),
             "B": Company(symbol="B", region="IN", name="B", segments=[Segment(name="Treasury")]),
             "C": Company(symbol="C", region="IN", name="C", segments=[Segment(name="Copper tubes")])}
    a = FakeAsker(lambda q: {"map": [{"name": n, "segment": "room_ac" if n.startswith("Residential") else "none", "words": n.split()[0]}
                                     for n in q["NAMES"]]})
    got = M.maps_for(mem, comps, "Cooling", a)
    assert set(got) == {"durables", "banks"}
    assert got["durables"]["Residential cooling"]["segment"] == "room_ac"
    assert got["durables"]["Projects"]["segment"] == "commercial_hvac"
    assert got["banks"]["Treasury"]["segment"] == "treasury"
    assert "Copper tubes" not in got["durables"]                     # a supplier's segments are not the theme's
    asked = {q["FAMILY"]: set(q["NAMES"]) for _, _, q in a.calls}          # one call a family, only what the rules leave
    assert asked["Consumer durables"] == {"Residential cooling"} and "Treasury" not in asked.get("Banks", set())
