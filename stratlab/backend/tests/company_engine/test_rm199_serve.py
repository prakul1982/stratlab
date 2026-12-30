"""rm199 (the owner: "scrap the old one fully and let the new one take over everything"): a company's deck is the engine's, or an honest
answer, never today's deck in its place.

- a company with nothing stored to build from (no page facts, no statements: EMBASSY, LTIM and TATAMOTORS in the sweep, which drew a
  1-page deck) answers 202 while the click's reads run, and then, when they gave nothing, a plain 404 "figures aren't stored yet";
- a build that crashed, or whose whole grade has a P0, gives way to the last passing build; with none, 503 "not ready", recorded on the
  company's switch row (served "none", urgent) where Admin lists the engine's problems;
- the peers' own pages are read with the click when they are not stored (one at a time, the deck's peer set only), so the peers page is
  not lost;
- a deck is counted only when a file is sent."""
import pytest

from app import engine_door, stock_pages
from app.company_engine import inputs as I
from app.company_engine import reads, serve, switch
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine.test_cdeck1b_serve import built, settings  # noqa: F401  (settings: the settings-table fixture)


@pytest.fixture
def no_reads():
    reads.forget()
    yield
    reads.forget()


# ---------- nothing stored ----------
def test_inputs_are_empty_only_when_no_page_no_long_piece_and_no_long_page_is_stored(monkeypatch):
    monkeypatch.setattr(I, "page_facts", lambda r, s: None)
    monkeypatch.setattr(I, "long_piece", lambda r, s: None)
    monkeypatch.setattr(I, "long_page", lambda r, s: None)
    assert serve.inputs_empty("IN", "EMBASSY") is True
    monkeypatch.setattr(I, "long_piece", lambda r, s: {"years": [2025]})
    assert serve.inputs_empty("IN", "EMBASSY") is False
    monkeypatch.setattr(I, "long_piece", lambda r, s: None)
    monkeypatch.setattr(I, "page_facts", lambda r, s: {"name": "Embassy Office Parks REIT"})
    assert serve.inputs_empty("IN", "EMBASSY") is False

    def down(r, s):
        raise RuntimeError("store down")
    monkeypatch.setattr(I, "page_facts", down)
    assert serve.inputs_empty("IN", "EMBASSY") is False            # cannot tell: the build says what it has


def test_nothing_stored_answers_202_while_the_reads_run_then_a_plain_not_stored(settings, no_reads, monkeypatch):  # noqa: F811
    monkeypatch.setattr(serve, "inputs_empty", lambda r, s: True)
    store = Store(MemoryBackend())
    built_ = []
    monkeypatch.setattr(serve, "build", lambda *a, **k: built_.append(1) or pytest.fail("never a 1-page deck"))
    assert reads.start("IN", "EMBASSY", {"page": lambda: None}, run=False) == "started"     # the click's page read, still running
    got = serve.v2_file("IN", "EMBASSY", "pdf", "Embassy Office Parks REIT", store=store, wait=0)
    assert got == serve.preparing("Embassy Office Parks REIT")
    reads._jobs[("IN", "EMBASSY")]["state"] = "done"               # the read landed and gave nothing
    got = serve.v2_file("IN", "EMBASSY", "pdf", "Embassy Office Parks REIT", store=store, wait=0)
    assert isinstance(got, serve.Final) and (got.status, got.code) == (404, "figures_not_stored")
    assert got.message == "Embassy Office Parks REIT's figures aren't stored yet, so there is no deck for it yet."
    web = serve.v2_web("IN", "EMBASSY", "Embassy Office Parks REIT", store=store, wait=0)
    assert web == {"engine_mode": "v2", "engine_web_fallback": "figures_not_stored", "message": got.message}
    assert built_ == []


# ---------- no passing build ----------
def test_a_build_with_a_p0_and_no_earlier_passing_build_is_not_ready_and_admin_is_told(settings, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COMPANY_ENGINE", "v2")
    store = Store(MemoryBackend())
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(p0=True), wait=30)
    assert isinstance(got, serve.Final) and (got.status, got.code) == (503, "deck_not_ready")
    assert "Acme Cement Ltd's deck isn't ready" in got.message
    switch.forget()
    sv = switch.states()["IN:ACME"]["serve"]
    assert sv["served"] == "none" and sv["urgent"] is True and sv["known_issues"] >= 1 and "no build passes" in sv["why"]
    listed = switch.known_issues_list()["companies"]
    assert [(x["symbol"], x["served"], x["urgent"]) for x in listed] == [("ACME", "none", True)]


def test_a_crash_or_a_p0_gives_way_to_the_last_passing_build(settings):  # noqa: F811
    store = Store(MemoryBackend())
    first = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=lambda r, s, st: built(), wait=30)
    assert isinstance(first, bytes) and first[:4] == b"%PDF"
    good = store.good("IN", "company:ACME")["model_key"]

    def boom(r, s, st):
        raise RuntimeError("no figures stage")
    serve._clicks.clear()
    serve._files.clear()
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=boom, wait=30)
    assert isinstance(got, bytes) and got[:4] == b"%PDF"            # the last passing build, drawn
    switch.forget()
    sv = switch.states()["IN:ACME"]["serve"]
    assert sv["served"] == "good" and sv["model_key"] == good and not sv["urgent"]
    # a fresh store with nothing kept and a crash: not ready
    serve._clicks.clear()
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=Store(MemoryBackend()), builder=boom, wait=30)
    assert isinstance(got, serve.Final) and got.status == 503
    switch.forget()
    assert "crashed" in switch.states()["IN:ACME"]["serve"]["why"]


def test_a_file_that_cannot_be_drawn_is_not_ready_never_todays_deck(settings, monkeypatch):  # noqa: F811
    monkeypatch.setattr(serve, "draw", lambda *a, **k: 1 / 0)
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=Store(MemoryBackend()), builder=lambda r, s, st: built(), wait=30)
    assert isinstance(got, serve.Final) and got.code == "deck_not_ready"
    switch.forget()
    assert "could not be drawn" in switch.states()["IN:ACME"]["serve"]["why"]


# ---------- the peers' pages ----------
def test_the_click_reads_the_company_page_and_the_peers_pages_that_are_not_stored(monkeypatch):
    stored = {"TCS": {"name": "TCS"}, "INFY": {"name": "Infosys"}}
    from app.intel import routes
    monkeypatch.setattr(routes, "public_facts", lambda r, s: stored.get(s))
    monkeypatch.setattr(I, "peers", lambda r, s: {"members": [{"symbol": x} for x in ("INFY", "WIPRO", "HCLTECH", "TCS", "LTIM")]})
    assert reads.peers_missing("IN", "TCS") == ["WIPRO", "HCLTECH", "LTIM"]
    assert reads.peers_missing("IN", "TCS", limit=2) == ["WIPRO"]              # the deck's peer set only
    assert set(reads.page_runners("IN", "TCS")) == {"peers"}
    assert set(reads.page_runners("IN", "NEWCO")) == {"page", "peers"}          # the peers are known once its own page is in
    stored.update({"WIPRO": {}, "HCLTECH": {}, "LTIM": {}})
    stored["WIPRO"] = {"name": "Wipro"}
    stored["HCLTECH"] = {"name": "HCL"}
    stored["LTIM"] = {"name": "LTIMindtree"}
    assert reads.page_runners("IN", "TCS") == {}
    assert "page" in reads.KINDS and "peers" in reads.KINDS and reads.KINDS[0] == "page" and reads.KINDS[-2:] == ("peers", "peer_measures")          # (changed on purpose, R211: the measures of a US company's peers after the peers' pages)
    assert reads.WORDS["peers"] and reads.WORDS["page"]


def test_peer_pages_are_read_one_at_a_time_and_a_busy_minute_ends_the_round(monkeypatch):
    stored: dict = {}
    from app.intel import routes
    monkeypatch.setattr(routes, "public_facts", lambda r, s: stored.get(s))
    seen = []

    def build(r, s):
        seen.append(s)
        if s == "C3":
            raise stock_pages.Busy()
        stored[s] = {"name": s}
    got = reads.read_peer_pages("IN", "X", ["C1", "C2", "C3", "C4"], build=build, sleep=lambda t: None)
    assert got == {"read": ["C1", "C2"], "left": ["C3", "C4"]}
    assert seen == ["C1", "C2"] + ["C3"] * reads.BUSY_TRIES                    # a busy minute is waited out, then the round ends
    seen.clear()
    assert reads.read_page("IN", "C4", build=build, sleep=lambda t: None) is True and seen == ["C4"]


# ---------- the route ----------
def test_the_route_counts_a_deck_only_when_a_file_is_sent(settings, monkeypatch):  # noqa: F811
    from fastapi.testclient import TestClient

    from app import db, main
    from app.auth import current_profile
    monkeypatch.setenv("COMPANY_ENGINE", "v2")
    monkeypatch.setattr(main, "deep_base", lambda sym, region="IN", years=2, trades=True: {"sym": sym, "p": {"name": "Acme Cement Ltd"}})
    monkeypatch.setattr(main, "check_deep", lambda profile, kind, sym, region, mark=None: f"{kind}:IN:{sym}")
    monkeypatch.setattr(main, "deck_refusal", lambda profile, kind, fmt: None)
    monkeypatch.setattr(main, "company_deck_reads", lambda sym, region, base: {})
    counted = []
    monkeypatch.setattr(db, "add_usage", lambda uid, k: counted.append(k))
    answer = [serve.not_stored("Acme Cement Ltd", "ACME")]
    monkeypatch.setattr(main.company_serve, "v2_file", lambda *a, **k: answer[0])
    main.app.dependency_overrides[current_profile] = lambda: {"id": "u1", "plan": "pro", "_plan": "pro"}
    try:
        c = TestClient(main.app)
        assert c.get("/research/deep/ACME/deck?format=pdf").status_code == 404 and counted == []
        answer[0] = serve.preparing("Acme Cement Ltd")
        assert c.get("/research/deep/ACME/deck?format=pdf").status_code == 202 and counted == []
        answer[0] = serve.not_ready("Acme Cement Ltd", "ACME")
        assert c.get("/research/deep/ACME/deck?format=pdf").status_code == 503 and counted == []
        answer[0] = engine_door.checked(b"%PDF-engine")          # (changed on purpose, ov252: a file the last check passed)
        r = c.get("/research/deep/ACME/deck?format=pdf")
        assert r.status_code == 200 and r.content == b"%PDF-engine" and sorted(counted) == sorted(["deepdive", "deepdive:IN:ACME",
                                                                                                   "deck", "deck:IN:ACME", "file:deck"])      # (Release 229: a file sent is noted, for refunds)
    finally:
        main.app.dependency_overrides.pop(current_profile, None)
