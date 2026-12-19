"""serve170 (the owner, 13 Dec): the best version served and the known-issues notice, global for every theme.

A. Whenever a theme is served by the engine (and as the decision recorded for each shadow build), the version served is chosen among the
   new build, the last good build kept in the store and v1's deck, all graded with the switch's checks: no P0 and the highest score; when
   every candidate has a P0, the fewest P0 and then the highest score, flagged urgent; v1 only when it genuinely grades better. The choice
   is on the switch row; shadow still serves v1 exactly.
B. When the version served has a P0 (never for P1 or P2 alone): the deck's and the guide's cover say "Under review: N known issues, listed on
   the last page", a last page lists them in plain words with where each is, the web dive carries the list, and Admin lists the themes
   served with known issues, worst first. A version with no P0 carries none of it."""
import io
import json

import pytest
from fastapi.testclient import TestClient

from app.intel import theme_data as D
from app.theme_engine import best, known_issues, pipeline, serve, store, switch
from tests.test_theme1 import TODAY
from tests.theme_engine.test_r1b_engine import theme
from tests.theme_engine.test_r3c_switch import gate_of, kept, report, run, v1  # noqa: F401  (kept: the settings-table fixture)

M = {"sector": "Batteries"}
V1_DIVE = {"layers": [], "sector": "Batteries", "marker": "v1"}
ENV = {"THEME_ENGINE_THEMES": "IN:batteries=v2data"}


def cand(id_, score=90, p0=0, grade=None, key=""):
    return {"id": id_, "score": score, "counts": {"P0": p0, "P1": 0, "P2": 0}, "grade": grade or ("F" if p0 else "B"), "model_key": key or id_}


# ---------- the rule ----------
def test_the_candidate_with_no_p0_and_the_highest_score_is_served_and_v1_only_when_it_grades_strictly_better():
    assert best.choose([cand("new", 88), cand("good", 97), cand("v1", 60)])["served"] == "good"
    assert best.choose([cand("new", 97), cand("good", 97)])["served"] == "new"              # equal scores: the newer build
    assert best.choose([cand("new", 97), cand("v1", 97)])["served"] == "new"               # v1 only when it grades better
    got = best.choose([cand("new", 91), cand("v1", 98)])
    assert got["served"] == "v1" and not got["urgent"] and "v1's deck has no P0 and the highest score" in got["why"]
    got = best.choose([cand("new", 99, p0=1), cand("good", 70), cand("v1", 100, p0=2)])
    assert got["served"] == "good" and not got["urgent"]                                    # a P0 loses to any score without one


def test_when_every_candidate_has_a_p0_nothing_is_served_and_the_theme_is_urgent():
    # (changed on purpose, rm199, the owner: "scrap the old one fully"): a version with a P0 is never served; with none passing, nothing is
    # (the caller answers "not ready"), the theme is urgent and why names the fewest P0
    got = best.choose([cand("new", 90, p0=2), cand("good", 95, p0=3), cand("v1", 40, p0=6)])
    assert got["served"] is None and got["urgent"] and not got["legacy"] and "the new build the fewest, 2" in got["why"]
    got = best.choose([cand("new", 90, p0=1), cand("good", 92, p0=1)])
    assert got["served"] is None and not got["legacy"] and got["urgent"] and "no build passes" in got["why"]
    assert best.choose([])["served"] is None and best.choose([])["urgent"]


# ---------- the notice ----------
NAMES = {"companies": {"ACME": "Acme Batteries Ltd", "BOLT": "Bolt Cells Ltd"}, "layers": {"cells": "Cell makers"}}


def test_the_notice_lists_each_p0_in_plain_words_with_where_it_is_and_p1_or_p2_never_make_one():
    summ = {"counts": {"P0": 4, "P1": 3}, "findings": [
        {"code": "M8", "severity": "P0", "subject": "ACME", "message": "a supplier counted in totals"},
        {"code": "M8", "severity": "P0", "subject": "BOLT", "message": "a customer counted in totals"},
        {"code": "M5", "severity": "P0", "subject": "cells", "message": "2 members, under its floor of 3"},
        {"code": "C1", "severity": "P0", "subject": "analysis:page 4", "message": "'14%' is printed with no model id"},
        {"code": "L4", "severity": "P1", "subject": "analysis:page 2", "message": "half empty"}]}
    n = known_issues.notice(summ, NAMES, "v2")
    assert n["count"] == 3 and n["p0"] == 4 and n["line"] == "Under review: 3 known issues, listed on the last page"
    whats = [x["what"] for x in n["items"]]
    assert whats[0] == known_issues.PLAIN["M8"] and n["items"][0]["where"] == "Acme Batteries Ltd and Bolt Cells Ltd"
    assert n["items"][1]["where"] == "The “Cell makers” part of the value chain" and n["items"][1]["find"] == ["Cell makers"]
    assert n["items"][2]["where"] == "The analysis deck"
    for x in n["items"]:                                        # plain words: never a check's code, never a raw symbol
        assert not any(code in x["what"].split() for code in ("M8", "M5", "C1")) and "ACME" not in x["where"]
    assert known_issues.notice({"counts": {"P0": 0, "P1": 5, "P2": 9}, "findings": [{"code": "L4", "severity": "P1"}]}) is None
    assert known_issues.notice(None) is None
    # v1's deck, graded by the reviewer on its own pages: the page each is on
    v1n = known_issues.notice({"counts": {"P0": 3}, "findings": [{"code": "L3 wrapped-number", "severity": "P0", "subject": "page 7"},
                                                                {"code": "L3 wrapped-number", "severity": "P0", "subject": "page 3"},
                                                                {"code": "C4 count-mismatch", "severity": "P0", "subject": "whole deck"}]}, None, "v1")
    assert [(x["what"], x["where"]) for x in v1n["items"]] == [(known_issues.PLAIN["L3"], "Pages 3 and 7 of the analysis deck"),
                                                              (known_issues.PLAIN["C4"], "Throughout the analysis deck")]
    # P0s counted whose findings were not kept are still said, never left out
    assert known_issues.notice({"counts": {"P0": 2}, "findings": []})["items"][0]["what"] == known_issues.OTHER


# ---------- the store: one last good build a theme, grades kept bounded ----------
def test_the_last_good_build_is_one_pointer_a_theme_and_market_and_the_grades_kept_are_bounded():
    st = store.Store(store.MemoryBackend())
    assert st.good("IN", "batteries") is None
    best.note_good(st, "IN", "batteries", "m1", {"grade": "A", "score": 97, "counts": {"P0": 0}})
    best.note_good(st, "IN", "batteries", "m2", {"grade": "F", "score": 97, "counts": {"P0": 1}})        # a P0: never the last good
    assert st.good("IN", "batteries")["model_key"] == "m1"
    best.note_good(st, "IN", "batteries", "m3", {"grade": "B", "score": 88, "counts": {"P0": 0}})
    assert st.good("IN", "batteries")["model_key"] == "m3" and st.good("IN", "other") is None
    assert len([k for k in st.backend._d if k[0] == store.PUBLISH_KIND]) == 1                           # overwritten in place
    for i in range(best.GRADES_KEPT + 3):
        best.remember(st, "IN", "batteries", f"k{i}", {"grade": "B", "score": 90 - i, "counts": {"P0": 0}})
    got = st.get(best.STAGE, ["serve-grades", "IN", "batteries"])["items"]
    assert len(got) == best.GRADES_KEPT and got[-1]["model_key"] == f"k{best.GRADES_KEPT + 2}"
    assert best.graded(st, "IN", "batteries", "k0") is None and best.graded(st, "IN", "batteries", f"k{best.GRADES_KEPT + 2}")["score"] == 84


# ---------- serving ----------
def readers_for(monkeypatch, mem=None):
    m_, comps, pages = theme()
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem or m_, comps))
    return m_, comps, (D.Sources(TODAY, facts=pages.get), pages.get, None)


def bad_of(mem):
    """The theme with a counted member with no evidence (M1, a P0)."""
    return mem.model_copy(update={"decisions": [d.model_copy(update={"evidence": []}) if d.symbol == "CE0" else d for d in mem.decisions]})


def served_row():
    switch.forget()
    return (switch.states().get("IN:batteries") or {}).get("serve") or {}


def test_a_passing_build_is_served_and_kept_as_the_last_good_one_then_a_failing_one_gives_way_to_it(kept, monkeypatch):
    mem, comps, readers = readers_for(monkeypatch)
    monkeypatch.setattr(switch, "doc_gate", gate_of(grade="A"))
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)
    assert got["engine_served"] == "new" and "known_issues" not in got and "engine_fallback" not in got and got["members"] == 6
    first = got["engine_key"]
    assert st.good("IN", "batteries")["model_key"] == first
    row = served_row()
    assert row["served"] == "new" and not row["urgent"] and row["known_issues"] == 0 and row["mode"] == "v2data" and not row["would"]
    # the next build has a P0: the last good build is served, with no notice (it has none)
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (bad_of(mem), comps))
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)
    assert got["engine_served"] == "good" and got["engine_fallback"] == "last_known_good" and got["engine_key"] == first
    assert "known_issues" not in got
    row = served_row()
    assert row["served"] == "good" and not row["urgent"] and [c["id"] for c in row["candidates"]] == ["new", "good"]
    assert serve.deck_key_part("IN", "Batteries", M, got, ENV) == ("engine", "v2data", first)
    # a version graded once is not graded again (the grade is kept)
    calls = []
    monkeypatch.setattr(switch, "whole_gate", lambda *a, **k: calls.append(1) / 0)
    assert serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)["engine_served"] == "good" and calls == []


def test_v1_is_never_served_by_the_engine_whatever_its_grade(kept, monkeypatch):
    # (changed on purpose, rm199: v1's deck is no candidate any more; it was served when it graded better)
    mem, comps, readers = readers_for(monkeypatch)
    monkeypatch.setattr(switch, "doc_gate", gate_of(grade="B", p1=3))           # the engine's build: B (91)
    st = store.Store(store.MemoryBackend())
    switch._keep_findings(st, "IN", "batteries", "v1", switch.summary(v1("B")()))   # v1's deck graded B, score 40: worse
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)
    assert got["engine_served"] == "new"
    st2 = store.Store(store.MemoryBackend())
    switch._keep_findings(st2, "IN", "batteries", "v1", {"grade": "A", "score": 100, "counts": {"P0": 0, "P1": 0, "P2": 0}, "findings": []})
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st2, readers, ENV)
    assert got["engine_served"] == "new" and "engine_fallback" not in got and "known_issues" not in got
    assert served_row()["served"] == "new" and [c["id"] for c in served_row()["candidates"]] == ["new"]


def test_when_every_version_has_a_p0_none_is_served_the_theme_is_not_ready_and_urgent_in_admin(kept, monkeypatch):
    # (changed on purpose, rm199, the owner: "scrap the old one fully"): the version with the fewest P0 was served with its notice; now none
    # is: the theme's own dive marked "not_ready" (its decks then answer "not ready"), and Admin lists it as urgent
    from app import admin, main
    mem, comps, readers = readers_for(monkeypatch)
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (bad_of(mem), comps))
    monkeypatch.setattr(switch, "doc_gate", gate_of(grade="A"))
    st = store.Store(store.MemoryBackend())
    switch._keep_findings(st, "IN", "batteries", "v1", switch.summary(v1("F")()))   # v1's deck: 3 P0
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)
    assert got["marker"] == "v1" and got["engine_fallback"] == "not_ready" and got["engine_served"] == "none" and "engine_key" not in got
    assert "no build passes" in got["engine_not_ready"] and "known_issues" not in got
    row = served_row()
    assert row["urgent"] and row["known_issues"] == 1 and row["served"] == "none" and [c["id"] for c in row["candidates"]] == ["new"]
    assert serve.deck_key_part("IN", "Batteries", M, got, ENV) == ("engine", "v2data", "fallback:not_ready")
    monkeypatch.setenv("THEME_ENGINE_THEMES", ENV["THEME_ENGINE_THEMES"])       # Admin reads the mode as served, from the environment here
    c = TestClient(main.app)
    assert c.get("/admin/theme-engine/known-issues").status_code in (401, 403)
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "ad", "email": "owner@example.com"}
    try:
        listed = c.get("/admin/theme-engine/known-issues").json()
        assert [(x["theme_id"], x["known_issues"], x["urgent"], x["served"]) for x in listed["themes"]] == [("batteries", 1, True, "none")]
        one = c.get("/admin/theme-engine/switch/IN/batteries").json()
        assert one["serve"]["served"] == "none" and one["urgent"] is True
    finally:
        main.app.dependency_overrides.pop(admin.admin_profile, None)
    # a passing build served: the theme leaves Admin's list
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, ENV)
    assert got["engine_served"] == "new" and "known_issues" not in got and not served_row()["urgent"]
    assert switch.known_issues_list()["themes"] == []


def test_the_worst_themes_come_first_in_admin(kept):
    kept[switch.SETTING] = json.dumps({"themes": {f"IN:{t}": {"mode": "v2"} for t in ("a", "b", "c")} | {"IN:d": {"mode": "shadow"}}})
    sv = lambda n, score, urgent=True, would=False: {"served": "new", "known_issues": n, "score": score, "urgent": urgent, "would": would}  # noqa: E731
    kept[switch.STATE] = json.dumps({"IN:a": {"serve": sv(1, 90)}, "IN:b": {"serve": sv(3, 95)}, "IN:c": {"serve": sv(1, 70)},
                                     "IN:d": {"serve": sv(2, 80, would=True)}})
    got = switch.known_issues_list({})
    assert [x["theme_id"] for x in got["themes"]] == ["b", "c", "a"] and [x["theme_id"] for x in got["shadow"]] == ["d"]


def test_shadow_still_serves_v1_exactly_and_records_only_what_would_be_served(kept, monkeypatch):
    st = store.Store(store.MemoryBackend())
    switch.set_mode("theme", "shadow", "IN", "batteries")
    rec = run(st, "m1", gate=gate_of(grade="F", p0=2), rebuild=lambda *a: (_ for _ in ()).throw(RuntimeError("x")))
    sv = rec["serve"]
    assert sv["would"] and sv["mode"] == "shadow" and sv["served"] == "new" and sv["urgent"] and sv["known_issues"] == 2   # v1 F has 3
    rec = run(st, "m2", gate=gate_of(grade="A"))
    sv = rec["serve"]
    assert sv["would"] and sv["served"] == "new" and not sv["urgent"] and st.good("IN", "batteries")["model_key"] == "m2"
    from app.theme_engine.contracts import to_json
    from tests.theme_engine.test_r1b_engine import built
    st.put_model("m2", to_json(built(*theme()).model))                             # the last good build's model, kept as serve.keep keeps it
    rec = run(st, "m3", gate=gate_of(grade="F", p0=1))
    assert rec["serve"]["served"] == "good" and rec["serve"]["model_key"] == "m2"
    from app.intel import theme_routes
    monkeypatch.setattr(theme_routes, "later", lambda key, work, wait=None: {"state": "done"})
    assert serve.dive_for("IN", "Batteries", M, V1_DIVE, st, None, {}) is V1_DIVE          # what readers get is unchanged
    assert switch.known_issues_list({})["themes"] == []                                  # nothing served with issues


# ---------- the decks ----------
ISSUES = {"count": 2, "p0": 2, "line": "x", "intro": known_issues.INTRO, "more": 0, "source": "v2",
          "items": [{"what": known_issues.PLAIN["C1"], "where": "The analysis deck", "find": [], "pages": []},
                    {"what": known_issues.PLAIN["M8"], "where": "Mine A", "find": ["Mine A"], "pages": []}]}


def _texts(sl):
    from app import deck
    return " ".join(deck.slide_texts(sl))


def test_the_analysis_deck_and_the_guide_say_it_on_the_cover_and_list_it_on_the_last_page_in_pdf_and_pptx():
    from pptx import Presentation

    from app import deck, guide_deck
    from tests.test_deck_look import full_view
    v = full_view()
    plain, _ = deck.theme_plan(v)
    slides = deck.with_known_issues(deck.theme_plan(v)[0], ISSUES, "Test · Known issues")
    assert len(slides) == len(plain) + 1 and slides[-1].title == "Known issues"
    assert "Under review: 2 known issues, listed on the last page" in _texts(slides[0])
    last = slides[-1]
    rows = next(b for b in last.blocks if b["kind"] == "table")["rows"]
    assert rows[0] == [known_issues.PLAIN["C1"], "The analysis deck"]
    assert rows[1][0] == known_issues.PLAIN["M8"] and rows[1][1].startswith("Mine A: page")       # the pages of this file that print it
    # nothing without known issues: the deck is as it was
    assert [s.title for s in deck.with_known_issues(deck.theme_plan(v)[0], None)] == [s.title for s in plain]
    assert "Under review" not in _texts(deck.with_known_issues(deck.theme_plan(v)[0], {"count": 0, "items": []})[0])
    for pdf in (True, False):
        body, gate = deck.build_theme_gated({**v, "known_issues": ISSUES}, pdf=pdf)
        assert not (gate or {}).get("printed")                                                 # nothing cut with an ellipsis
        if not pdf:
            prs = Presentation(io.BytesIO(body))
            texts = [" ".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame) for s in prs.slides]
            assert "Under review: 2 known issues, listed on the last page" in texts[0] and "Known issues" in texts[-1]
        else:
            assert body[:4] == b"%PDF"
    gv = {**v, "primer": {}, "known_issues": ISSUES}
    g_slides, _ = guide_deck.guide_plan(gv)
    g = deck.with_known_issues(g_slides, ISSUES, "Test · Known issues")
    assert g[-1].title == "Known issues" and "Under review: 2 known issues" in _texts(g[0])
    for pdf in (True, False):
        body, _gate = guide_deck.build_guide_gated(gv, pdf=pdf)
        if not pdf:
            prs = Presentation(io.BytesIO(body))
            assert len(prs.slides) == len(guide_deck.guide_plan({**v, "primer": {}})[0]) + 1


def test_the_deck_view_carries_the_notice_only_when_the_dive_has_one():
    from app.intel import theme_routes as T
    assert "known_issues" not in T.deck_view("IN", M, {"layers": []})
    assert T.deck_view("IN", M, {"layers": [], "known_issues": ISSUES})["known_issues"] == ISSUES


@pytest.mark.parametrize("code", sorted(known_issues.PLAIN))
def test_every_plain_sentence_is_calm_and_names_no_code(code):
    text = known_issues.PLAIN[code]
    assert text.endswith(".") and code not in text.split() and not any(w in text.lower() for w in ("error", "wrong!", "fraud", "danger", "urgent"))
