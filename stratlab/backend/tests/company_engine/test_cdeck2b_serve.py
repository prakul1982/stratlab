"""cdeck2b (company plan 6.3 and 6.4, phase 2): one click and the switch.

- (changed on purpose, rm199: there is no shadow and no automatic promotion out of it; every company is on v2) each build is graded and
  its streak of passing and clean builds recorded for Admin; the owner's rollback and own mode are kept, and the automatic switch is
  stored and shown, serving nothing;
- one click: the reads a deck is missing start with the click (within a daily budget counted per company), the click answers 202 while
  they run, the build waits for them, and a read that has not landed is named on the method page;
- page 13 is in the served file only for its audience."""
import threading
import time

import pytest

from app.company_engine import reads, serve, switch
from app.company_engine.docs import deck
from app.theme_engine.contracts import GateReport
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine import fake_company as F
from tests.company_engine import fake_company2 as F2
from tests.company_engine.test_cdeck1b_serve import built, settings  # noqa: F401  (settings is a fixture)


def gate(grade: str, p0: int = 0):
    score = {"A": 97, "B": 88, "C": 75, "F": 60}[grade]
    return lambda b: GateReport(stage="whole", grade=grade, score=score, passed=not p0, counts={"P0": p0, "P1": 1, "P2": 0})


def build_n(store, n: int, grade: str = "A", p0: int = 0, start: int = 0, sym: str = "ACME"):
    rec = None
    for i in range(start, start + n):
        b = built()
        b.model_key = f"engine:company:model:{sym.lower()}{i}"
        rec = switch.after_build("IN", sym, b, store, name="Acme Cement Ltd", gate=gate(grade, p0))
    return rec


@pytest.fixture
def shadow_acme(settings, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COMPANY_ENGINE_COMPANIES", "IN:ACME=shadow")
    for k in ("COMPANY_ENGINE_AUTO_PROMOTE", "COMPANY_ENGINE_PROMOTE_N", "COMPANY_ENGINE_GOLDEN_GATE"):
        monkeypatch.delenv(k, raising=False)
    switch.forget()
    return Store(MemoryBackend())


def test_builds_are_counted_and_nothing_is_promoted_a_company_stored_in_shadow_is_on_v2(shadow_acme, monkeypatch):
    # (changed on purpose, rm199: three clean builds switched a shadow company to v2 with the rule on; there is no shadow any more)
    monkeypatch.setenv("COMPANY_ENGINE_AUTO_PROMOTE", "on")
    monkeypatch.setenv("COMPANY_ENGINE_GOLDEN_GATE", "off")
    rec = build_n(shadow_acme, 3)
    assert rec["clean_streak"] == 3 and rec["streak"] == 3 and "v1" not in rec
    assert switch.resolve("IN", "ACME") == ("v2", "env_company")
    assert not [x for x in switch.audit_log() if x.get("action") in ("promoted", "demoted")]
    row = next(r for r in switch.overview()["companies"] if r["symbol"] == "ACME")
    assert row["promoted"] is False and row["clean_streak"] == 3 and row["need"] == 3 and row["v1"] is None
    b = built()
    b.model_key = "engine:company:model:acme2"
    assert switch.after_build("IN", "ACME", b, shadow_acme, gate=gate("A"))["clean_streak"] == 3     # the same build counted twice: nothing
    rec = build_n(shadow_acme, 1, grade="B", start=3)
    assert rec["streak"] == 4 and rec["clean_streak"] == 0
    rec = build_n(shadow_acme, 1, grade="F", p0=1, start=4)
    assert rec["streak"] == 0 and rec["last_ok"] is False


def test_rollback_and_the_owners_own_mode(shadow_acme, monkeypatch):
    # (changed on purpose, rm199: the rollback serves the last passing build only, and a retired mode set by hand is stored as v2)
    build_n(shadow_acme, 3)
    switch.rollback("all", by="owner", reason="test")
    assert switch.resolve("IN", "ACME") == ("last_good", "rollback_all")
    switch.lift(by="owner")
    switch.set_mode("company", "v1", "IN", "ACME", by="owner")
    assert switch.resolve("IN", "ACME") == ("v2", "company")
    switch.set_mode("company", "last_good", "IN", "ACME", by="owner")
    # a company's mode changed by hand starts its streak again
    assert switch.states()["IN:ACME"]["clean_streak"] == 0 and switch.resolve("IN", "ACME") == ("last_good", "company")


def test_the_owners_stored_automatic_switch_is_kept_and_shown_and_serves_nothing(shadow_acme, monkeypatch):
    # (changed on purpose, rm199: it promoted shadow companies; there are none)
    build_n(shadow_acme, 3)
    switch.set_auto(False, 3, by="owner", reason="hold")
    assert switch.auto_rule()[:2] == (False, 3) and switch.served_mode("IN", "ACME") == "v2"
    switch.set_auto(True, 4, by="owner")
    assert switch.auto_rule()[:2] == (True, 4) and switch.served_mode("IN", "ACME") == "v2"
    assert switch.overview()["auto"]["on"] is True and switch.golden_ready()[0] is False


# ---------- one click ----------
@pytest.fixture
def clean_reads():
    reads.forget()
    yield
    reads.forget()


def test_the_reads_a_deck_is_missing(monkeypatch):
    from app import deepdive, report_card
    docs = [{"kind": "presentation", "filed_at": "2026-11-05"}, {"kind": "transcript", "filed_at": "2026-11-06"}]
    monkeypatch.setattr(deepdive, "stored", lambda k: None)
    monkeypatch.setattr(report_card, "stored", lambda k: None)
    assert reads.missing("IN", "ACME", docs) == ["documents", "card"]
    assert reads.missing("IN", "ACME", docs[:1]) == ["documents"]
    assert reads.missing("IN", "ACME", []) == []
    monkeypatch.setattr(deepdive, "current", lambda v, d: True)
    assert reads.missing("IN", "ACME", docs) == []


def test_reads_start_once_within_the_days_budget_and_land(clean_reads, monkeypatch):
    monkeypatch.setenv("COMPANY_READS_PER_DAY", "1")
    go = threading.Event()
    got = []
    assert reads.start("IN", "ACME", {"documents": lambda: (go.wait(5), got.append("documents")), "card": lambda: got.append("card")}) == "started"
    assert reads.pending("IN", "ACME") and reads.start("IN", "ACME", {"card": lambda: None}) == "running"
    assert reads.start("IN", "OTHER", {"card": lambda: None}) == "over the day's budget"
    assert reads.not_read("IN", "ACME") == [reads.WORDS["documents"], reads.WORDS["card"]]
    go.set()
    assert reads.wait("IN", "ACME", 5) and got == ["documents", "card"]
    assert reads.status("IN", "ACME")["state"] == "done" and reads.landed_at("IN", "ACME") > 0 and reads.not_read("IN", "ACME") == []
    assert reads.start("IN", "ACME", {"card": lambda: None}) == "read recently"


def test_a_failed_read_is_named_and_never_raises(clean_reads):
    def boom():
        raise RuntimeError("no documents")
    reads.start("IN", "ACME", {"documents": boom, "card": lambda: None})
    assert reads.wait("IN", "ACME", 5)
    st = reads.status("IN", "ACME")
    assert st["state"] == "partly" and st["done"] == ["card"] and reads.not_read("IN", "ACME") == [reads.WORDS["documents"]]


def test_a_read_not_landed_is_named_on_the_method_page():
    spec = deck.build(F.cement(), unread=[reads.WORDS["card"]])
    method = next(s for s in spec.sections if s.kind == "method")
    gaps = next(b for b in method.blocks if b.id == "gaps")
    said = [c.get("text") for row in gaps.rows for c in row["cells"].values()]
    assert "Not read yet: the promises from its calls (the management report card); the next deck has it." in said


def test_the_click_answers_202_while_its_reads_run_and_then_builds_with_them(settings, clean_reads):  # noqa: F811
    go = threading.Event()
    store = Store(MemoryBackend())
    serve.start_reads("IN", "ACME", {"documents": lambda: go.wait(5)})
    calls = []

    def builder(r, s, st):
        calls.append(time.time())
        return built()
    got = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=builder, wait=0.05)
    assert got == serve.preparing("Acme Cement Ltd") and calls == []
    go.set()
    assert reads.wait("IN", "ACME", 5)
    body = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=builder, wait=30)
    assert isinstance(body, bytes) and body[:4] == b"%PDF" and len(calls) == 1


def test_page_thirteen_is_in_the_served_file_only_for_its_audience(settings, monkeypatch):  # noqa: F811
    monkeypatch.delenv("COMPANY_ASSUMES_AUDIENCE", raising=False)
    store = Store(MemoryBackend())
    drawn = []
    real = serve.draw
    monkeypatch.setattr(serve, "draw", lambda js, fmt, title, note=None: (drawn.append([s["kind"] for s in js["sections"]]), real(js, fmt, title, note))[1])
    rich = lambda r, s, st: built(F2.cement_full())          # noqa: E731
    plain = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=rich, wait=30)
    wide = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=rich, wait=0, audience="admin")
    pro = serve.v2_file("IN", "ACME", "pdf", "Acme Cement Ltd", store=store, builder=rich, wait=0, audience="pro")
    assert isinstance(plain, bytes) and isinstance(wide, bytes) and plain != wide and pro == plain
    assert len(drawn) == 2 and "assumes" not in drawn[0] and "assumes" in drawn[1]
    assert serve.wide("admin") and not serve.wide("pro") and not serve.wide("")


# ---------- today's deck reviewed from memory ----------
def test_todays_deck_is_reviewed_from_memory_with_the_same_result_and_no_file(monkeypatch):
    import tempfile

    from app.company_engine import v1_grade
    from app.theme_engine.contracts import to_json
    from app.theme_engine.v1_grade import review_pdf as theme_review
    pdf = serve.draw(to_json(deck.build(F.cement())), "pdf", "Acme")
    want = theme_review(pdf, "acme")

    def no_files(*a, **k):
        raise AssertionError("a file was asked for")
    for fn in ("TemporaryDirectory", "NamedTemporaryFile", "mkdtemp", "mkstemp"):
        monkeypatch.setattr(tempfile, fn, no_files)
    got = v1_grade.review_pdf(pdf, "acme")
    assert got == want and got["pages"] > 10
    monkeypatch.setattr(v1_grade, "PDF_MAX_BYTES", 10)
    assert v1_grade.review_pdf(pdf, "acme")["grade"] == "incomplete"


def test_builder_as_spellings_of_the_ids_read_the_same_fields():
    from app.company_engine.docs import refs as R
    m = F2.cement_full()
    assert R.display(m, "seg:2:0:share_pct") == R.display(m, "seg:share@2.0") == "78.0%"
    assert R.display(m, "band:ev_ebitda:median") == R.display(m, "val:ev_ebitda:median")
    assert R.display(m, "band:ev_ebitda#months") == "0"
    lab = m.valuation.history["ev_ebitda"].series[-1].period.label
    assert R.display(m, f"band:ev_ebitda@{lab}") == R.display(m, f"val:ev_ebitda@{lab}")
    assert R.display(m, "trade:0:value") == R.display(m, "trade:value@0")
    assert R.display(m, "trades:promoter_net") == R.display(m, "trades:promoter_net_value")
    assert R.display(m, "assume:hist:5y") == R.display(m, "assume:history@5y")
    assert R.display(m, "assume:family") == R.display(m, "assume:family_median")
    with pytest.raises(R.UnknownRef):
        R.resolve(m, "band:nope:median")
