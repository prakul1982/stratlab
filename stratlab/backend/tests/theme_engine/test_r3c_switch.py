"""r3c (release 3, builder C): the switch-over machinery. The default stays v1 everywhere; a theme's mode is the owner's stored choice over
the environment's (per theme and for all themes, with a global rollback); shadow serves v1 exactly and grades the engine's build against v1
(the whole gate, v1's deck reviewed); automatic promotion (off by default) after N passing builds; one stricter rebuild on a failure and an
admin alert when that fails too; one-click rollback per theme and for all. Fake builds and a dict for the settings table: no network."""
import contextlib
import io
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import db
from app.theme_engine import compare_view as V
from app.theme_engine import nightly, pipeline, serve, store, strict, switch, v1_grade
from app.theme_engine.contracts import Company, Finding, GateReport, LayerDef, Membership, MembershipDecision
from tests.theme_engine.test_r1b_engine import built, theme

V1_DIVE = {"layers": [], "sector": "Batteries", "marker": "v1"}
M = {"sector": "Batteries"}


@pytest.fixture
def kept(monkeypatch):
    """The settings table as a dict (get, set and the compare-and-set update), and the switch's cache cleared before and after."""
    d: dict = {}
    monkeypatch.setattr(db, "get_setting", d.get)
    monkeypatch.setattr(db, "set_setting", d.__setitem__)

    def update(key, fn, tries=10):
        new = fn(d.get(key))
        if new is None:
            return d.get(key)
        if new is db.REMOVE:
            d.pop(key, None)
            return None
        d[key] = new
        return new
    monkeypatch.setattr(db, "update_setting", update)
    switch.forget()
    yield d
    switch.forget()


def report(grade="B", p0=0, p1=0, incomplete=()):
    fs = [Finding(code="L1", severity="P0", subject="x", message="cut off")] * p0 + [Finding(code="L4", severity="P1", subject="p", message="half empty")] * p1
    return GateReport(stage="docs", findings=fs, counts={"P0": p0, "P1": p1, "P2": 0}, score=100 - 3 * p1, grade="F" if p0 else grade,
                      passed=not p0, incomplete=list(incomplete))


def fake_built(key, grade="A", p0=0):
    return SimpleNamespace(model=SimpleNamespace(key=key), report=report(grade, p0), model_key=key)


def v1(grade="F", key="v1:a"):
    return lambda *a, **k: {"grade": grade, "score": 40, "counts": {"P0": 3 if grade == "F" else 0, "P1": 5, "P2": 0}, "key": key,
                            "source": "kept", "findings": [{"code": "C4", "severity": "P0", "subject": "page 3", "message": "claim count"}]}


def gate_of(**kw):
    return lambda model, about=None, primer=None: report(**kw)


def run(st, key, *, base="shadow", gate=None, v1g=None, rebuild=None, alert=None, kept_fn=None):
    return switch.after_build("IN", "Batteries", M, V1_DIVE, fake_built(key), st, None, base=base, env={}, gate=gate or gate_of(grade="B", p1=3),
                              v1_grader=v1g or v1(), rebuild=rebuild, words=({}, None), alert=alert or (lambda s, t: None),
                              keep=kept_fn or (lambda *a: None))


# ---------- the served mode ----------
def test_the_default_is_v1_everywhere_and_a_v1_theme_is_served_v1s_own_dive_untouched(kept):
    assert switch.resolve("IN", "batteries", {}) == ("v1", "default", "v1")
    assert serve.served_mode("IN", "batteries", {}) == "v1"
    assert serve.dive_for("IN", "Batteries", M, V1_DIVE, None, None, {}) is V1_DIVE
    assert serve.deck_key_part("IN", "Batteries", M, {"engine_key": "k"}, {}) == ()
    assert switch.auto_rule({}, {}) == (False, switch.PROMOTE_N, "default")          # automatic promotion is off by default


def test_where_a_mode_comes_from_the_owners_choice_over_the_environment_and_a_global_rollback_over_everything(kept):
    env = {"THEME_ENGINE": "shadow", "THEME_ENGINE_THEMES": "IN:batteries=v2data"}
    assert switch.resolve("IN", "other", env)[:2] == ("shadow", "env")
    assert switch.resolve("IN", "batteries", env)[:2] == ("v2data", "env_theme")
    switch.set_mode("all", "v2data", by="owner@example.com")
    assert switch.resolve("IN", "other", env)[:2] == ("v2data", "all")          # the stored global over the environment's
    assert switch.resolve("IN", "batteries", env)[:2] == ("v2data", "env_theme")     # the environment's per theme over a global
    switch.set_mode("theme", "shadow", "in", "batteries", by="owner@example.com")
    assert switch.resolve("IN", "batteries", env)[:2] == ("shadow", "theme")      # the owner's per theme over everything but a rollback
    switch.rollback("all", by="owner@example.com", reason="something looks off")
    assert switch.resolve("IN", "batteries", env)[:2] == ("v1", "rollback_all") and switch.resolve("US", "x", env)[0] == "v1"
    assert serve.dive_for("IN", "Batteries", M, V1_DIVE, None, None, env) is V1_DIVE
    switch.lift(by="owner@example.com")
    assert switch.resolve("IN", "batteries", env)[:2] == ("shadow", "theme")
    switch.rollback("all", by="owner@example.com")
    switch.set_mode("all", "shadow", by="owner@example.com")                    # choosing a global mode lifts the rollback too
    assert switch.resolve("US", "x", {})[:2] == ("shadow", "all")
    switch.set_mode("theme", "default", "IN", "batteries")
    switch.set_mode("all", "default")
    assert switch.resolve("IN", "batteries", {})[:2] == ("v1", "default")
    with pytest.raises(ValueError):
        switch.set_mode("theme", "v2", "EU", "batteries")
    with pytest.raises(ValueError):
        switch.set_mode("theme", "fast", "IN", "batteries")


def test_every_change_is_audited_with_who_what_and_why(kept):
    switch.set_mode("theme", "shadow", "IN", "batteries", by="owner@example.com", reason="try the engine")
    switch.rollback("theme", "IN", "batteries", by="owner@example.com")
    switch.set_auto(True, 2, by="owner@example.com", reason="golden set passes")
    log = json.loads(kept[switch.AUDIT])
    assert [(x["action"], x.get("to")) for x in log] == [("mode", "shadow"), ("rollback", "v1"), ("auto_promotion", {"on": True, "n": 2})]
    assert all(x["by"] == "owner@example.com" and x["at"] for x in log)
    assert log[0]["reason"] == "try the engine" and log[0]["from"] is None and log[1]["from"] == "shadow" and log[1]["theme_id"] == "batteries"
    assert switch.audit_log(2)[0]["action"] == "auto_promotion"                  # newest first


# ---------- the rule ----------
def test_a_build_passes_when_v2_has_no_p0_every_check_ran_and_it_grades_b_or_better_and_at_least_v1():
    s = switch.summary
    assert switch.judge({"grade": "F"}, s(report("B", p1=3)))[0] is True
    assert switch.judge({"grade": "A"}, s(report("A")))[0] is True
    no, why = switch.judge({"grade": "A"}, s(report("B", p1=3)))
    assert no is False and "below v1's A" in why
    no, why = switch.judge({"grade": "F"}, s(report("C", p1=8)))
    assert no is False and "below B" in why
    no, why = switch.judge({"grade": "F"}, s(report(p0=1)))
    assert no is False and "1 P0" in why
    assert switch.judge(None, s(report("A")))[0] is None                       # no v1 grade yet: undecided
    assert switch.judge({"grade": "F"}, s(report("incomplete", incomplete=["documents: not built"])))[0] is None


# ---------- grading shadow builds ----------
def test_shadow_builds_count_towards_v2_and_with_the_rule_on_a_theme_is_promoted_after_n(kept):
    st = store.Store(store.MemoryBackend())
    switch.set_mode("theme", "shadow", "IN", "batteries", by="owner@example.com")
    for k in ("m1", "m2"):
        rec = run(st, k)
    assert rec["streak"] == 2 and rec["v1"]["grade"] == "F" and rec["v2"]["grade"] == "B" and rec["last_ok"] is True
    assert run(st, "m2")["streak"] == 2 and len(json.loads(kept[switch.STATE])["IN:batteries"]["builds"]) == 2   # the same model: once
    rec = run(st, "m3")
    assert rec["streak"] == 3
    assert switch.resolve("IN", "batteries", {})[:2] == ("shadow", "theme")      # the rule is off: still shadow, v1 served
    switch.set_auto(True, 3, by="owner@example.com")
    assert switch.resolve("IN", "batteries", {}) == ("v2", "promoted", "shadow")
    assert serve.deck_key_part("IN", "Batteries", M, {"engine_key": "k"}, {}) == ("engine", "v2", "k")
    # a rollback of the theme: v1, its streak cleared
    switch.rollback("theme", "IN", "batteries", by="owner@example.com")
    assert switch.resolve("IN", "batteries", {})[:2] == ("v1", "theme")
    assert json.loads(kept[switch.STATE])["IN:batteries"]["streak"] == 0
    # the findings of each side are kept for Admin
    assert switch.kept_findings(st, "IN", "batteries", "v1")["findings"][0]["code"] == "C4"
    assert [f["code"] for f in switch.kept_findings(st, "IN", "batteries", "v2")["findings"]] == ["L4"] * 3


def test_promotion_by_a_build_is_audited_and_a_global_rollback_clears_every_streak(kept):
    st = store.Store(store.MemoryBackend())
    switch.set_auto(True, 2, by="owner@example.com")
    switch.set_mode("all", "shadow", by="owner@example.com")
    run(st, "m1")
    run(st, "m2")
    assert switch.resolve("IN", "batteries", {})[0] == "v2"
    assert switch.audit_log(1)[0] | {"at": ""} == {"at": "", "by": "auto", "action": "promoted", "scope": "theme", "region": "IN",
                                                    "theme_id": "batteries", "from": "shadow", "to": "v2",
                                                    "reason": "2 builds in a row graded B with v1 at F"}
    switch.rollback("all", by="owner@example.com")
    assert switch.resolve("IN", "batteries", {})[0] == "v1" and json.loads(kept[switch.STATE])["IN:batteries"]["streak"] == 0
    switch.lift(by="owner@example.com")
    assert switch.resolve("IN", "batteries", {})[0] == "shadow"                  # it must pass 2 builds again


def test_a_failed_build_gets_one_stricter_rebuild_and_passing_it_builds_the_theme_strictly(kept):
    st = store.Store(store.MemoryBackend())
    switch.set_mode("theme", "shadow", "IN", "batteries")
    asked, kept_b = [], []

    def rebuild(r, theme_, m, dive, store_, readers):
        asked.append(theme_)
        return fake_built("strict1")
    gates = iter([report(p0=2), report("A")])          # the default build fails; its stricter rebuild passes
    rec = run(st, "m1", gate=lambda *a: next(gates), rebuild=rebuild, kept_fn=lambda b, *a: kept_b.append(b.model_key))
    assert asked == ["Batteries"] and kept_b == ["strict1"]
    assert rec["last_ok"] is True and rec["strict"] and rec["streak"] == 1 and rec["v2"]["grade"] == "A" and "stricter rebuild" in rec["last_why"]
    switch.forget()
    assert switch.is_strict("IN", "batteries")


def test_when_the_stricter_rebuild_fails_too_the_theme_stays_on_v1_and_the_admins_are_told_once(kept):
    st = store.Store(store.MemoryBackend())
    switch.set_mode("theme", "shadow", "IN", "batteries")
    switch.set_auto(True, 1)
    told, asked = [], []
    alert = lambda s, t: told.append((s, t))           # noqa: E731
    rebuild = lambda *a: asked.append(1) or fake_built("strict")     # noqa: E731
    rec = run(st, "m1", gate=gate_of(grade="F", p0=1), rebuild=rebuild, alert=alert)
    assert asked == [1] and rec["held"] and rec["alerted"] and rec["streak"] == 0 and not rec["strict"]
    assert told[0][0] == "Theme engine: Batteries (IN) stays on v1" and "stricter rebuild (industry layers only)" in told[0][1]
    assert switch.resolve("IN", "batteries", {})[0] == "shadow"
    rec = run(st, "m2", gate=gate_of(grade="F", p0=1), rebuild=rebuild, alert=alert)
    assert asked == [1] and len(told) == 1 and rec["held"]                       # one rebuild and one alert in an episode
    rec = run(st, "m3", gate=gate_of(grade="A"), rebuild=rebuild, alert=alert)
    assert rec["held"] is None and not rec["alerted"] and rec["streak"] == 1      # a build that passes ends the episode
    switch.forget()
    assert switch.resolve("IN", "batteries", {})[0] == "v2"


def test_a_v2_grade_below_v1s_fails_and_with_no_v1_grade_a_build_is_undecided(kept):
    st = store.Store(store.MemoryBackend())
    told = []
    rec = run(st, "m1", v1g=v1("A"), gate=gate_of(grade="B", p1=3), rebuild=lambda *a: fake_built("s", "B"), alert=lambda s, t: told.append(s))
    assert rec["last_ok"] is False and "below v1's A" in rec["last_why"] and rec["held"] and told
    rec = run(st, "m2", v1g=lambda *a, **k: None, gate=gate_of(grade="A"))
    assert rec["last_ok"] is None and rec["last_why"] == "no v1 grade yet" and rec["streak"] == 0 and rec["v1"]["grade"] == "A"


def test_outside_shadow_a_build_is_graded_but_never_rebuilt_or_alerted(kept):
    st = store.Store(store.MemoryBackend())
    asked, told = [], []
    rec = run(st, "m1", base="v2data", gate=gate_of(p0=1), rebuild=lambda *a: asked.append(1), alert=lambda s, t: told.append(s))
    assert rec["last_ok"] is False and not rec["held"] and asked == [] and told == []


def test_a_grading_error_never_breaks_the_shadow_build(kept):
    def boom(*a, **k):
        raise RuntimeError("no pdf")
    assert run(store.Store(store.MemoryBackend()), "m1", v1g=boom) is None


def test_data_coverage_caveats_grade_by_score_and_any_other_incomplete_check_leaves_a_build_undecided():
    cav = report("incomplete", p1=2, incomplete=["must-lists: no must-consider list was read", "segments: 1 conglomerate member(s) (ITC)"])
    s = switch.summary(cav)
    assert s["grade"] == "B" and s["incomplete"] == [] and len(s["caveats"]) == 2 and switch.judge({"grade": "F"}, s)[0] is True
    s = switch.summary(report("incomplete", p1=6, incomplete=["must-lists: none", "figures: none of the 6 counted members has stored figures"]))
    assert s["grade"] == "incomplete" and s["incomplete"] == ["figures: none of the 6 counted members has stored figures"]
    assert switch.judge({"grade": "F"}, s)[0] is None
    assert switch.summary(report("incomplete", p1=6, incomplete=["segments: x"]))["grade"] == "C"


def test_a_documents_build_that_fails_is_an_incomplete_check_never_a_pass():
    def boom(model, about=None, primer=None):
        raise RuntimeError("layout")
    r = switch.whole_gate(fake_built("m", "A"), ({}, None), boom)
    assert r.grade == "incomplete" and "documents: not built (RuntimeError: layout)" in r.incomplete


# ---------- serving ----------
def setup_pages(monkeypatch):
    from app.intel import theme_data as D
    from tests.test_theme1 import TODAY
    mem, comps, pages = theme()
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    return (D.Sources(TODAY, facts=pages.get), pages.get, None)


def test_shadow_serves_v1s_dive_untouched_and_builds_and_grades_the_engine_behind_it(kept, monkeypatch):
    from app.intel import theme_routes
    readers = setup_pages(monkeypatch)
    monkeypatch.setattr(serve, "_shadow_runs", [])
    monkeypatch.setattr(theme_routes, "later", lambda key, work, wait=None: work())
    monkeypatch.setattr(switch, "doc_gate", gate_of(grade="A"))
    monkeypatch.setattr(v1_grade, "grade", v1("F"))
    switch.set_mode("theme", "shadow", "IN", "batteries")
    st = store.Store(store.MemoryBackend())
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, st, readers, {})
    assert got is V1_DIVE                                                          # v1 exactly as today
    switch.forget()
    rec = switch.states()["IN:batteries"]
    # the hand-made theme reads no must-consider list: a caveat (M7 tests nothing), so the build is graded by its score and passes
    assert rec["v1"]["grade"] == "F" and rec["v2"]["grade"] == "A" and rec["last_ok"] is True and rec["builds"][0]["model_key"]
    assert [x.split(":")[0] for x in rec["v2"]["caveats"]] == ["must-lists"] and rec["v2"]["incomplete"] == [] and rec["streak"] == 1
    assert st.get("gates", ["shadow:IN:batteries"])["model_key"] == rec["builds"][0]["model_key"]


def test_a_promoted_theme_is_served_the_engines_dive_and_rolling_it_back_serves_v1_again(kept, monkeypatch):
    readers = setup_pages(monkeypatch)
    monkeypatch.setattr(serve, "shadow", lambda *a, **k: None)
    switch.set_mode("theme", "shadow", "IN", "batteries")
    switch.set_auto(True, 1)
    kept[switch.STATE] = json.dumps({"IN:batteries": {"streak": 1, "held": None}})
    switch.forget()
    got = serve.dive_for("IN", "Batteries", M, V1_DIVE, store.Store(store.MemoryBackend()), readers, {})
    assert got is not V1_DIVE and got["members"] == 6 and got.get("engine_key")
    switch.rollback("theme", "IN", "batteries", by="owner@example.com")
    assert serve.dive_for("IN", "Batteries", M, V1_DIVE, store.Store(store.MemoryBackend()), readers, {}) is V1_DIVE


def test_the_nightly_index_runs_for_a_market_with_a_stored_engine_theme(kept):
    assert nightly.regions({}) == []
    switch.set_mode("theme", "shadow", "US", "reits")
    assert nightly.regions({}) == ["US"]
    switch.set_mode("all", "shadow")
    assert nightly.regions({}) == ["IN", "US"]


# ---------- the stricter rebuild ----------
def strict_theme():
    def d(s, role="core", layer="a", conf="high"):
        return MembershipDecision(symbol=s, role=role, layer_id=layer, confidence=conf)
    ind = {"A1": "Batteries", "A2": "Batteries", "A3": "Batteries", "B1": "Auto Parts", "B2": "Auto Parts", "B3": "Auto Parts",
           "C1": "Chemicals", "G1": "Diversified", "J1": "Batteries", "N1": ""}
    comps = {s: Company(symbol=s, region="IN", name=s, industry_path=["Industrials", i] if i else []) for s, i in ind.items()}
    decs = [d(s) for s in ("A1", "A2", "A3", "B1", "B2", "B3", "C1", "N1")] + [d("G1", "conglomerate_segment"), d("J1", "adjacent", "b")]
    mem = Membership(theme_id="batteries", region="IN", name="Batteries", decisions=decs,
                     layers=[LayerDef(id="a", name="Cell and pack makers", family="manufacturing"), LayerDef(id="b", name="Other", family="")])
    return mem, comps


def test_industry_layers_only_makes_one_layer_per_official_industry_and_lists_the_rest_with_reasons():
    mem, comps = strict_theme()
    s = strict.industry_layers_only(mem, comps)
    assert [(x.id, x.name, x.family, x.order) for x in s.layers] == [("industry-auto-parts", "Auto Parts", "manufacturing", 0),
                                                                     ("industry-batteries", "Batteries", "manufacturing", 1)]
    by = {d.symbol: d for d in s.decisions}
    assert by["A1"].layer_id == "industry-batteries" and by["A1"].counted() and strict.WHY_PLACED in by["A1"].reasons
    assert by["C1"].role == "unconfirmed" and not by["C1"].counted() and "(Chemicals) has fewer than 3" in by["C1"].reasons[-1]
    assert by["N1"].role == "unconfirmed" and "no official industry" in by["N1"].reasons[-1]
    assert by["G1"].role == "unconfirmed"                                        # a conglomerate's segment: counted only in a layer of its own
    assert by["J1"].role == "adjacent" and by["J1"].layer_id == "industry-batteries"
    assert s.hash and s.hash != mem.hash and strict.industry_layers_only(mem, comps) == s        # pure


def test_a_strict_build_uses_industry_layers_and_its_gates_find_no_membership_p0(monkeypatch):
    mem, comps, pages = theme()
    comps = {s: c.model_copy(update={"industry_path": ["Batteries"]}) for s, c in comps.items()}
    readers = setup_pages(monkeypatch)
    monkeypatch.setattr(pipeline, "membership_for", lambda *a, **k: (mem, comps))
    b = serve.build("IN", "Batteries", M, None, store.Store(store.MemoryBackend()), readers, strict=True)
    assert [x.id for x in b.membership.layers] == ["industry-batteries"] and b.model.aggregates["theme:members:count"].value == 6
    assert not [f for f in b.report.findings if f.code.startswith("M") and f.severity == "P0"]
    normal = built(mem, comps, pages)
    assert normal.model_key != b.model_key


# ---------- v1's grade ----------
def pdf(lines):
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=landscape(letter))
    for page in lines:
        y = 560
        for t in page:
            c.drawString(40, y, t)
            y -= 20
        c.showPage()
    c.save()
    return buf.getvalue()


DECK = pdf([["Batteries theme", "Cell makers and pack makers"], ["Cell makers", "3 companies counted"]])


def test_v1s_grade_is_the_reviewers_deterministic_pass_on_its_deck_pdf():
    got = v1_grade.review_pdf(DECK)
    assert got["grade"] in ("A", "B", "C", "D", "F") and got["pages"] == 2 and set(got["counts"]) == {"P0", "P1", "P2"}
    assert got["score"] == 100 - 3 * got["counts"]["P1"] - got["counts"]["P2"]
    assert all(set(f) == {"code", "severity", "subject", "message"} for f in got["findings"])


def test_a_kept_v1_deck_is_graded_once_and_otherwise_one_is_made_within_its_budget(monkeypatch):
    st = store.Store(store.MemoryBackend())
    reviewed = []
    monkeypatch.setattr(v1_grade, "review_pdf", lambda body, name="v1_deck": reviewed.append(body) or {"grade": "D", "score": 60,
                                                                                                         "counts": {"P0": 0, "P1": 13, "P2": 1}, "findings": []})
    kept_ = lambda r, t: ("hk1", "2026-12-12T01:00:00+00:00", DECK)          # noqa: E731
    a = v1_grade.grade("IN", "Batteries", M, V1_DIVE, st, kept_reader=kept_)
    b = v1_grade.grade("IN", "Batteries", M, V1_DIVE, st, kept_reader=kept_)
    assert a == b and a["source"] == "kept" and a["grade"] == "D" and len(reviewed) == 1
    # none kept: made from v1's dive, in an idle turn, at most V1_BUILDS_PER_HOUR an hour
    monkeypatch.setattr(v1_grade, "_builds", [])
    made = []
    builder = lambda r, t, m, d: made.append(t) or DECK                     # noqa: E731
    yes = lambda: contextlib.nullcontext(True)                               # noqa: E731
    dive = {**V1_DIVE, "as_of": "2026-12-11"}
    for i in range(v1_grade.V1_BUILDS_PER_HOUR):
        got = v1_grade.grade("IN", "Batteries", {**M, "generated_at": i}, dive, st, kept_reader=lambda r, t: None, builder=builder, turn=yes, now=1000.0)
        assert got["source"] == "built"
    assert v1_grade.grade("IN", "Batteries", {**M, "generated_at": 99}, dive, st, kept_reader=lambda r, t: None, builder=builder, turn=yes,
                          now=1000.0) is None                                 # over the hour's budget
    assert v1_grade.grade("IN", "Batteries", {**M, "generated_at": 0}, dive, st, kept_reader=lambda r, t: None, builder=builder, turn=yes,
                          now=1000.0)["source"] == "built"                    # kept for that read: not made again
    assert len(made) == v1_grade.V1_BUILDS_PER_HOUR
    monkeypatch.setattr(v1_grade, "_builds", [])
    assert v1_grade.grade("IN", "Batteries", {**M, "generated_at": 7}, dive, st, kept_reader=lambda r, t: None, builder=builder,
                          turn=lambda: contextlib.nullcontext(False)) is None   # no idle turn: no deck made


def test_the_kept_deck_is_the_newest_current_pdf_of_the_theme(monkeypatch):
    import base64

    from app import computed, sample_deck
    rows = [{"id": "x1", "label": "Batteries (PPTX, 2026-12-12)", "at": "3"}, {"id": "x2", "label": "Solar (PDF, 2026-12-12)", "at": "2"},
            {"id": "x3", "label": "Batteries (PDF, 2026-12-11)", "at": "1", "meta": {"old": True}},
            {"id": "x4", "label": "batteries  (PDF, 2026-12-10)", "at": "0"}]
    monkeypatch.setattr(computed, "entries", lambda kind, q="", region="", limit=500: rows)
    monkeypatch.setattr(sample_deck, "current", lambda row, versions=None: not (row.get("meta") or {}).get("old"))
    monkeypatch.setattr(computed, "get_hk", lambda kind, hk: {"value": base64.b64encode(DECK).decode()})
    assert v1_grade.kept_deck("IN", "Batteries") == ("x4", "0", DECK)


# ---------- Admin ----------
def test_the_admin_routes_are_the_owners_only_and_list_every_theme_with_both_grades(kept):
    from app import admin, main
    c = TestClient(main.app)
    assert c.get("/admin/theme-engine/modes").status_code in (401, 403)
    assert c.put("/admin/theme-engine/mode", json={"scope": "all", "mode": "shadow"}).status_code in (401, 403)
    assert c.post("/admin/theme-engine/rollback", json={"scope": "all"}).status_code in (401, 403)
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "ad", "email": "owner@example.com"}
    try:
        assert c.put("/admin/theme-engine/mode", json={"scope": "theme", "mode": "shadow", "region": "XX", "theme_id": "b"}).status_code == 400
        assert c.put("/admin/theme-engine/mode", json={"scope": "theme", "mode": "fast", "region": "IN", "theme_id": "b"}).status_code == 422
        ok = c.put("/admin/theme-engine/mode", json={"scope": "theme", "mode": "shadow", "region": "IN", "theme_id": "batteries",
                                                     "reason": "try it"}).json()
        assert ok["ok"] and ok["change"]["by"] == "owner@example.com" and ok["change"]["to"] == "shadow"
        run(store.Store(store.MemoryBackend()), "m1")
        got = c.get("/admin/theme-engine/modes").json()
        row = next(x for x in got["themes"] if x["theme_id"] == "batteries")
        assert (row["mode"], row["why"], row["stored"], row["streak"], row["need"]) == ("shadow", "theme", "shadow", 1, switch.PROMOTE_N)
        assert row["v1"]["grade"] == "F" and row["v2"]["grade"] == "B" and row["v2"]["findings"][0]["code"] == "L4" and row["builds"]
        assert got["auto"] == {"on": False, "n": switch.PROMOTE_N, "from": "default"} and got["audit"][0]["action"] == "mode"
        assert c.put("/admin/theme-engine/auto", json={"on": True, "n": 1}).json()["change"]["to"] == {"on": True, "n": 1}
        assert c.get("/admin/theme-engine/modes").json()["themes"][0]["mode"] == "v2"
        one = c.get("/admin/theme-engine/switch/IN/batteries").json()
        assert one["promoted"] and one["v2"]["grade"] == "B" and set(one["findings"]) == {"v1", "v2"}     # (the shared store's lists)
        assert c.post("/admin/theme-engine/rollback", json={"scope": "all", "reason": "bad page"}).json()["ok"]
        assert c.get("/admin/theme-engine/modes").json()["rollback_all"]["by"] == "owner@example.com"
        assert serve.served_mode("IN", "batteries", {}) == "v1"
        assert c.delete("/admin/theme-engine/rollback").json()["change"]["lifted"] is True
        # a library theme named, its id made as the page's (serve.theme_id)
        assert c.put("/admin/theme-engine/mode", json={"scope": "theme", "mode": "shadow", "region": "US", "q": "Semiconductors (US)"}).json()["change"]["theme_id"] == "semiconductors-us"
        assert c.post("/admin/theme-engine/rollback", json={"scope": "theme", "region": "IN", "theme_id": "batteries"}).json()["change"]["to"] == "v1"
        assert [x["action"] for x in json.loads(kept[switch.AUDIT])] == ["mode", "auto_promotion", "rollback", "lift_rollback", "mode", "rollback"]
    finally:
        main.app.dependency_overrides.pop(admin.admin_profile, None)
    assert {r.path for r in switch.router.routes} == {"/admin/theme-engine/modes", "/admin/theme-engine/mode", "/admin/theme-engine/rollback",
                                                      "/admin/theme-engine/auto", "/admin/theme-engine/switch/{region}/{theme_id}"}


def test_the_comparison_carries_the_themes_switch_line_with_its_full_findings(kept):
    st = store.Store(store.MemoryBackend())
    switch.set_mode("theme", "shadow", "IN", "batteries")
    run(st, "m1", gate=gate_of(grade="B", p1=3))
    switch.forget()
    got = V.view("IN", "Batteries", "", st, v1_reader=lambda *a: None, builders={})
    sw = got["switch"]
    assert got["mode"] == "shadow" and sw["mode"] == "shadow" and sw["v1"]["grade"] == "F" and sw["v2"]["grade"] == "B"
    assert len(sw["v2"]["findings"]) == 3 and sw["v1"]["findings"][0]["subject"] == "page 3"
