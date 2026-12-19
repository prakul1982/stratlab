"""cdeck1b (company plan 6.1-6.4, phase 1): serving a company's deck by its mode.

(changed on purpose, rm199, the owner: "scrap the old one fully and let the new one take over everything"): today's deck is gone, and with
it the "v1" and "shadow" modes and the shadow builds graded beside it. Now:
- v2 (the default): the best graded version, 202 while it builds;
- a retired mode ("v1", "shadow"), stored or set, reads as v2;
- rollback flips a company, or every company, to its last passing build only ("last_good"; tested on the route: the mode flips what is
  served);
- today's deck is graded once a company a day (v1_grade.py, until it goes)."""
import contextlib
import time

import pytest

from app import db
from app.company_engine import serve, switch, v1_grade
from app.company_engine.docs import deck
from app.theme_engine.contracts import Finding, GateReport
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine import fake_company as F
from tests.test_deepdive import api  # noqa: F401  (api is a fixture)


@pytest.fixture
def settings(monkeypatch):
    kv = {}

    def update(key, fn, tries=10):
        new = fn(kv.get(key))
        if new is not None:
            kv[key] = new
        return kv.get(key)
    monkeypatch.setattr(db, "get_setting", lambda k: kv.get(k))
    monkeypatch.setattr(db, "update_setting", update)
    for k in ("COMPANY_ENGINE", "COMPANY_ENGINE_COMPANIES"):
        monkeypatch.delenv(k, raising=False)
    switch.forget()
    serve._clicks.clear()
    serve._files.clear()
    yield kv
    switch.forget()
    serve._clicks.clear()
    serve._files.clear()


@contextlib.contextmanager
def free_turn(_name=""):
    yield True


def built(model=None, p0: bool = False) -> serve.Built:
    m = model or F.cement()
    k1 = [Finding(code="K1", severity="P0", subject="statements", message="sales of Mar 2026 differ from the stored page")] if p0 else []
    rep = GateReport(stage="model", grade="F" if p0 else "A", score=100, passed=not p0, counts={"P0": int(p0), "P1": 0, "P2": 0},
                     findings=k1)
    return serve.Built(model=m, report=rep, model_key=f"engine:company:model:{m.header.symbol.lower()}1", spec=deck.build(m))


def v1_said(grade="C", score=75):
    return lambda r, sym, store, pdf=None, view=None: {"grade": grade, "score": score, "counts": {"P0": 0, "P1": 8, "P2": 1},
                                                       "findings": [], "source": "downloaded", "key": f"company-v1:{r}:{sym}"}


# ---------- the mode ----------
def test_the_mode_is_v2_unless_the_owner_rolls_back_and_the_retired_modes_read_as_v2(settings, monkeypatch):
    # (changed on purpose, rm199: the default was v1; v1 and shadow were modes)
    assert serve.served_mode("IN", "TCS") == "v2" and switch.resolve("IN", "TCS") == ("v2", "default")
    monkeypatch.setenv("COMPANY_ENGINE_COMPANIES", "IN:TCS=shadow, us:msft=last_good, IN:BAD=v9, IN:OLD=v1")
    assert (switch.served_mode("IN", "TCS"), switch.served_mode("US", "MSFT"), switch.served_mode("IN", "BAD"),
            switch.served_mode("IN", "OLD")) == ("v2", "last_good", "v2", "v2")
    monkeypatch.setenv("COMPANY_ENGINE", "shadow")
    assert switch.resolve("IN", "INFY") == ("v2", "env")
    switch.set_mode("company", "last_good", "IN", "infy", by="owner", reason="hold it")
    assert switch.resolve("IN", "INFY") == ("last_good", "company")
    switch.set_mode("all", "v1", by="owner")                       # a retired mode is stored as v2
    assert switch.resolve("IN", "HDFCBANK") == ("v2", "all") and switch.resolve("IN", "MSFT") == ("v2", "all")
    db_cfg = switch.stored()
    assert db_cfg["all"]["mode"] == "v2"
    settings[switch.SETTING] = '{"companies": {"IN:ITC": {"mode": "shadow"}}, "all": {"mode": "v1"}}'
    switch.forget()
    assert switch.resolve("IN", "ITC") == ("v2", "company") and switch.resolve("IN", "X") == ("v2", "all")
    with pytest.raises(ValueError):
        switch.set_mode("company", "v2", "UK", "TCS")
    with pytest.raises(ValueError):
        switch.set_mode("company", "v3", "IN", "TCS")
    log = switch.audit_log()
    assert [x["to"] for x in log[:2]] == ["v2", "last_good"] and log[1]["symbol"] == "INFY" and log[1]["by"] == "owner"


def test_rollback_flips_a_company_and_every_company_to_the_last_passing_build(settings, monkeypatch):
    # (changed on purpose, rm199: the rollback was to today's deck, "v1")
    switch.rollback("company", "IN", "TCS", by="owner", reason="a wrong figure")
    assert switch.resolve("IN", "TCS") == ("last_good", "company") and switch.served_mode("IN", "ITC") == "v2"
    switch.set_mode("company", "v2", "IN", "TCS")
    switch.rollback("all", by="owner")
    assert switch.resolve("IN", "TCS") == ("last_good", "rollback_all") and switch.resolve("IN", "ITC") == ("last_good", "rollback_all")
    switch.lift(by="owner")
    assert switch.served_mode("IN", "TCS") == "v2" and switch.served_mode("IN", "ITC") == "v2"


# ---------- the route ----------
@pytest.fixture
def route(api, settings, monkeypatch):  # noqa: F811
    from app import main
    c, who, _calls, usage = api
    who["p"] = {"id": "u1", "plan": "pro", "_plan": "pro"}
    monkeypatch.setattr(main, "deep_base", lambda sym, region="IN", years=2, trades=True: {"sym": sym, "p": {"name": "Acme Cement Ltd"}})
    clicked = []

    def v2(r, sym, fmt, name="", last_good=False, **k):
        clicked.append((r, sym, fmt, last_good))
        return clicked_answer[0]
    clicked_answer = [None]
    monkeypatch.setattr(main.company_serve, "v2_file", v2)
    return c, clicked, clicked_answer


def test_the_download_is_the_engines_by_default_never_todays_deck(route):
    # (changed on purpose, rm199: under the old default, v1, the download was today's deck and nothing of the engine ran)
    c, clicked, answer = route
    answer[0] = b"%PDF-engine"
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200 and r.content == b"%PDF-engine" and r.headers["content-type"] == "application/pdf"
    answer[0] = b"PK-engine"
    r = c.get("/research/deep/ACME/deck")
    assert r.status_code == 200 and r.content == b"PK-engine"
    assert clicked == [("IN", "ACME", "pdf", False), ("IN", "ACME", "pptx", False)]


def test_under_v2_the_click_answers_202_while_building_then_the_engines_file(route, monkeypatch):
    c, clicked, answer = route
    answer[0] = serve.preparing("Acme Cement Ltd")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 202 and r.json() == {"preparing": True, "retry_after": 10,
                                                 "message": "Preparing Acme Cement Ltd's deck: reading its filings."}
    assert r.headers["retry-after"] == "10"
    answer[0] = b"%PDF-engine"
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200 and r.content == b"%PDF-engine"
    # (changed on purpose, rm199: today's deck is never served) nothing passes: 503 "not ready" in plain words, nothing counted
    answer[0] = serve.not_ready("Acme Cement Ltd", "ACME")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 503 and r.json()["detail"]["code"] == "deck_not_ready" and "isn't ready" in r.json()["detail"]["message"]
    answer[0] = serve.not_stored("Acme Cement Ltd", "ACME")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 404 and r.json()["detail"] == {"code": "figures_not_stored",
                                                           "message": "Acme Cement Ltd's figures aren't stored yet, so there is no deck for it yet."}
    assert clicked == [("IN", "ACME", "pdf", False)] * 4


def test_rollback_on_the_route_flips_what_is_served(route, monkeypatch):
    # (changed on purpose, rm199: a rollback serves the last passing build only, never today's deck)
    c, clicked, answer = route
    answer[0] = b"%PDF-engine"
    switch.set_mode("company", "v2", "IN", "ACME", by="owner")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-engine" and clicked[-1][-1] is False
    switch.rollback("company", "IN", "ACME", by="owner", reason="test")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-engine" and clicked[-1][-1] is True
    switch.set_mode("company", "default", "IN", "ACME", by="owner")
    c.get("/research/deep/ACME/deck?format=pdf")
    assert clicked[-1][-1] is False
    switch.rollback("all", by="owner")
    c.get("/research/deep/ACME/deck?format=pdf")
    assert clicked[-1][-1] is True


def test_the_rollback_serves_the_last_passing_build_only_and_builds_nothing(settings):
    store = Store(MemoryBackend())
    first = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(), wait=30)
    assert isinstance(first, bytes)
    serve._clicks.clear()
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda *a: pytest.fail("built"), wait=0, last_good=True)
    assert got == first
    none = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=Store(MemoryBackend()), builder=lambda *a: pytest.fail("built"),
                         wait=0, last_good=True)
    assert isinstance(none, serve.Final) and none.status == 503


# ---------- each click build graded for Admin ----------
def test_each_click_build_is_graded_once_and_recorded_for_admin_and_a_p0_build_is_never_published(settings):
    # (changed on purpose, rm199: was the shadow build graded beside today's deck)
    store = Store(MemoryBackend())
    assert isinstance(serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(), wait=30), bytes)
    switch.forget()
    rec = switch.states()["IN:ACME"]
    assert "v1" not in rec and rec["v2"]["grade"] in ("A", "B") and rec["last_ok"] is True and rec["streak"] == 1
    assert rec["serve"]["served"] == "new" and rec["serve"]["mode"] == "v2" and not rec["serve"]["would"]
    assert store.published("IN", "company:ACME")["model_key"] == "engine:company:model:acme1"
    serve.v2_file("IN", "ACME", "pptx", "Acme Cement Ltd", store=store, builder=lambda *a: pytest.fail("built twice"), wait=0)
    switch.forget()
    assert len(switch.states()["IN:ACME"]["builds"]) == 1                 # once a build
    row = switch.overview()["companies"][0]
    assert (row["symbol"], row["mode"], row["streak"]) == ("ACME", "v2", 1)
    assert switch.overview()["queue"] == {"pending": [], "this_hour": 0, "per_hour": 0, "running": False}
    st2 = Store(MemoryBackend())
    b = built(p0=True)
    b.model_key = "engine:company:model:acme-p0"
    serve.keep(b, st2, "IN", "ACME")
    rec = switch.after_build("IN", "ACME", b, st2, gate=lambda b_: b_.report)
    assert rec["last_ok"] is False and st2.published("IN", "company:ACME") is None


# ---------- v2 ----------
def test_v2_draws_the_engines_own_document(settings):
    store = Store(MemoryBackend())
    body = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(), wait=30)
    assert isinstance(body, bytes) and body[:4] == b"%PDF"
    switch.forget()
    assert switch.states()["IN:ACME"]["serve"]["served"] == "new"
    assert serve.v2_file("IN", "ACME", "pdf", store=store, builder=lambda r, s, st: pytest.fail("built twice"), wait=0) == body


def test_v2_answers_202_while_the_build_runs(settings):
    import threading
    go = threading.Event()

    def slow(r, s, st):
        go.wait(10)
        return built()
    store = Store(MemoryBackend())
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=slow, wait=0.05)
    assert got == serve.preparing("Acme Cement Ltd")
    go.set()
    for _ in range(200):
        if serve._clicks[("IN", "ACME")]["state"] != "running":
            break
        time.sleep(0.05)
    assert isinstance(serve.v2_file("IN", "ACME", "pdf", store=store, builder=slow, wait=0), bytes)


# ---------- today's deck graded ----------
def test_todays_deck_is_graded_once_a_company_a_day(settings):
    store = Store(MemoryBackend())
    seen = []

    def reviewer(pdf, name):
        seen.append(pdf)
        return {"grade": "B", "score": 88, "counts": {"P0": 0, "P1": 4, "P2": 0}, "findings": [], "pages": 20}
    probe = [{"code": "V1 cut", "severity": "P1", "subject": "page 3", "message": "cut: a long title"}]
    g = v1_grade.grade("IN", "ACME", store, b"%PDF", {"v": 1}, reviewer=reviewer, prober=lambda v: probe)
    assert (g["grade"], g["score"], g["counts"], g["source"]) == ("B", 85, {"P0": 0, "P1": 5, "P2": 0}, "downloaded")
    assert v1_grade.grade("IN", "ACME", store, b"%PDF-2", reviewer=reviewer) == g and seen == [b"%PDF"]
    assert v1_grade.grade("IN", "OTHER", store, None, None, reviewer=reviewer) is None
    drawn = v1_grade.grade("IN", "OTHER", store, None, {"v": 1}, reviewer=reviewer, prober=lambda v: [], drawer=lambda v: b"%PDF-drawn")
    assert drawn["source"] == "drawn" and seen[-1] == b"%PDF-drawn"
