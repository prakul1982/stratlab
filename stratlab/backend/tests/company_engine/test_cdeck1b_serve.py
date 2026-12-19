"""cdeck1b (company plan 6.1-6.4, phase 1): serving a company's deck by its mode.

- v1 (the default): today's deck, exactly as before; nothing of the engine runs;
- shadow: today's deck is served unchanged and the engine's build is queued behind it (bounded an hour), graded beside today's deck and
  recorded with the version that would be served;
- v2: the best graded version, 202 while it builds;
- rollback flips a company, or every company, back to today's deck (tested on the route: the mode flips what is served);
- today's deck is graded once a company a day."""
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
    serve._runs.clear()
    serve._pending.clear()
    serve._last.clear()
    serve._clicks.clear()
    serve._files.clear()
    yield kv
    switch.forget()
    serve._runs.clear()
    serve._pending.clear()
    serve._last.clear()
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
def test_the_mode_is_v1_unless_the_environment_or_the_owner_says_otherwise(settings, monkeypatch):
    assert serve.served_mode("IN", "TCS") == "v1"
    monkeypatch.setenv("COMPANY_ENGINE_COMPANIES", "IN:TCS=shadow, us:msft=v2, IN:BAD=v9")
    assert (switch.served_mode("IN", "TCS"), switch.served_mode("US", "MSFT"), switch.served_mode("IN", "BAD")) == ("shadow", "v2", "v1")
    monkeypatch.setenv("COMPANY_ENGINE", "shadow")
    assert switch.resolve("IN", "INFY") == ("shadow", "env")
    switch.set_mode("company", "v2", "IN", "infy", by="owner", reason="try it")
    assert switch.resolve("IN", "INFY") == ("v2", "company")
    switch.set_mode("all", "v1", by="owner")
    assert switch.resolve("IN", "HDFCBANK") == ("v1", "all") and switch.resolve("IN", "TCS") == ("shadow", "env_company")
    with pytest.raises(ValueError):
        switch.set_mode("company", "v2", "UK", "TCS")
    with pytest.raises(ValueError):
        switch.set_mode("company", "v3", "IN", "TCS")
    log = switch.audit_log()
    assert [x["to"] for x in log[:2]] == ["v1", "v2"] and log[1]["symbol"] == "INFY" and log[1]["by"] == "owner"


def test_rollback_flips_a_company_and_every_company_back_to_todays_deck(settings, monkeypatch):
    monkeypatch.setenv("COMPANY_ENGINE", "v2")
    switch.set_mode("company", "shadow", "IN", "TCS")
    assert switch.served_mode("IN", "TCS") == "shadow" and switch.served_mode("IN", "ITC") == "v2"
    switch.rollback("company", "IN", "TCS", by="owner", reason="a wrong figure")
    assert switch.resolve("IN", "TCS") == ("v1", "company") and switch.served_mode("IN", "ITC") == "v2"
    switch.set_mode("company", "v2", "IN", "TCS")
    switch.rollback("all", by="owner")
    assert switch.resolve("IN", "TCS") == ("v1", "rollback_all") and switch.resolve("IN", "ITC") == ("v1", "rollback_all")
    switch.lift(by="owner")
    assert switch.served_mode("IN", "TCS") == "v2" and switch.served_mode("IN", "ITC") == "v2"


# ---------- the route ----------
@pytest.fixture
def route(api, settings, monkeypatch):  # noqa: F811
    from app import main
    c, who, _calls, usage = api
    who["p"] = {"id": "u1", "plan": "pro", "_plan": "pro"}
    monkeypatch.setattr(main, "deep_base", lambda sym, region="IN", years=2, trades=True: {"sym": sym, "p": {"name": "Acme Cement Ltd"}})
    monkeypatch.setattr(main, "deep_view", lambda sym, base: {"symbol": sym})
    monkeypatch.setattr(main, "deck_cover", lambda sym, base: {})
    monkeypatch.setattr(main.company_deck, "gather", lambda sym, region, base: {})
    monkeypatch.setattr(main.deck, "build", lambda view: b"PK-today")
    monkeypatch.setattr(main.deck, "build_pdf", lambda view: b"%PDF-today")
    queued, clicked = [], []
    monkeypatch.setattr(main.company_serve, "shadow", lambda r, sym, name="", pdf=None, view=None: queued.append((r, sym, name, pdf, view)))

    def v2(r, sym, fmt, name=""):
        clicked.append((r, sym, fmt))
        return clicked_answer[0]
    clicked_answer = [None]
    monkeypatch.setattr(main.company_serve, "v2_file", v2)
    return c, queued, clicked, clicked_answer


def test_under_v1_the_download_is_todays_deck_and_nothing_of_the_engine_runs(route):
    c, queued, clicked, _ = route
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200 and r.content == b"%PDF-today" and r.headers["content-type"] == "application/pdf"
    r = c.get("/research/deep/ACME/deck")
    assert r.status_code == 200 and r.content == b"PK-today"
    assert queued == [] and clicked == []


def test_under_shadow_todays_deck_is_served_unchanged_and_the_build_is_queued_behind_it(route, monkeypatch):
    c, queued, clicked, _ = route
    monkeypatch.setenv("COMPANY_ENGINE_COMPANIES", "IN:ACME=shadow")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200 and r.content == b"%PDF-today"
    assert queued == [("IN", "ACME", "Acme Cement Ltd", b"%PDF-today", {"symbol": "ACME", "cover": {}, "company": {}})]
    assert c.get("/research/deep/ACME/deck").content == b"PK-today" and queued[-1][3] is None and clicked == []


def test_under_v2_the_click_answers_202_while_building_then_the_engines_file(route, monkeypatch):
    c, queued, clicked, answer = route
    monkeypatch.setenv("COMPANY_ENGINE", "v2")
    answer[0] = serve.preparing("Acme Cement Ltd")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 202 and r.json() == {"preparing": True, "retry_after": 10,
                                                 "message": "Preparing Acme Cement Ltd's deck: reading its filings."}
    assert r.headers["retry-after"] == "10"
    answer[0] = b"%PDF-engine"
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 200 and r.content == b"%PDF-engine"
    # (changed on purpose, rm199: under v2 today's deck is never served) nothing passes: 503 "not ready" in plain words, nothing counted
    answer[0] = serve.not_ready("Acme Cement Ltd", "ACME")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 503 and r.json()["detail"]["code"] == "deck_not_ready" and "isn't ready" in r.json()["detail"]["message"]
    answer[0] = serve.not_stored("Acme Cement Ltd", "ACME")
    r = c.get("/research/deep/ACME/deck?format=pdf")
    assert r.status_code == 404 and r.json()["detail"] == {"code": "figures_not_stored",
                                                           "message": "Acme Cement Ltd's figures aren't stored yet, so there is no deck for it yet."}
    assert clicked == [("IN", "ACME", "pdf")] * 4 and queued == []


def test_rollback_on_the_route_flips_what_is_served(route, monkeypatch):
    c, queued, clicked, answer = route
    answer[0] = b"%PDF-engine"
    switch.set_mode("company", "v2", "IN", "ACME", by="owner")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-engine"
    switch.rollback("company", "IN", "ACME", by="owner", reason="test")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-today"
    switch.set_mode("all", "shadow", by="owner")
    switch.set_mode("company", "default", "IN", "ACME", by="owner")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-today" and len(queued) == 1
    switch.rollback("all", by="owner")
    assert c.get("/research/deep/ACME/deck?format=pdf").content == b"%PDF-today" and len(queued) == 1


# ---------- shadow builds ----------
def test_a_shadow_build_is_graded_beside_todays_deck_and_what_would_be_served_is_recorded(settings, monkeypatch):
    monkeypatch.setenv("COMPANY_ENGINE", "shadow")
    store = Store(MemoryBackend())
    assert serve.shadow("IN", "ACME", "Acme Cement Ltd", pdf=b"%PDF", store=store, builder=lambda r, s, st: built(),
                        v1_grader=v1_said(), turn=free_turn, start=False) == "queued"
    assert serve.drain() == 1
    switch.forget()
    rec = switch.states()["IN:ACME"]
    assert rec["v1"]["grade"] == "C" and rec["v2"]["grade"] in ("A", "B") and rec["last_ok"] is True and rec["streak"] == 1
    assert rec["serve"]["would"] is True and rec["serve"]["served"] == "new" and rec["serve"]["mode"] == "shadow"
    assert switch.kept_findings(store, "IN", "ACME", "v2")["counts"]["P0"] == 0
    assert store.published("IN", "company:ACME")["model_key"] == "engine:company:model:acme1"
    assert serve.shadow_status("IN", "ACME")["outcome"] == "built"
    # built within SHADOW_AGAIN: not built again
    assert serve.shadow("IN", "ACME", store=store, start=False).startswith("skipped")
    row = switch.overview()["companies"][0]
    assert (row["symbol"], row["mode"], row["streak"]) == ("ACME", "shadow", 1)


def test_shadow_builds_are_bounded_an_hour(settings):
    now = time.time()
    got = [serve.shadow("IN", f"C{i}", start=False, now=now) for i in range(serve.COMPANY_SHADOW_PER_HOUR + 1)]
    assert got[:-1] == ["queued"] * serve.COMPANY_SHADOW_PER_HOUR and got[-1].startswith("skipped: ")
    assert len(serve._pending) == serve.COMPANY_SHADOW_PER_HOUR


def test_a_failed_build_is_said_and_never_breaks_anything(settings):
    def boom(r, s, st):
        raise serve.NotReady("no pipeline")
    serve.shadow("IN", "ACME", store=Store(MemoryBackend()), builder=boom, v1_grader=v1_said(), turn=free_turn, start=False)
    assert serve.drain() == 1 and serve.shadow_status("IN", "ACME")["outcome"] == "failed"
    assert "NotReady" in serve.shadow_status("IN", "ACME")["line"]


def test_a_build_with_a_p0_is_not_published_and_does_not_pass(settings, monkeypatch):
    monkeypatch.setenv("COMPANY_ENGINE", "shadow")
    store = Store(MemoryBackend())
    rec = serve.run_shadow("IN", "ACME", store=store, builder=lambda r, s, st: built(p0=True), v1_grader=v1_said(), turn=free_turn)
    assert rec["last_ok"] is False and rec["streak"] == 0 and store.published("IN", "company:ACME") is None
    assert rec["serve"]["served"] == "v1" and rec["serve"]["would"] is True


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
