"""cdeck4b (company plan 2.1, 6.1, phase 4; research-picks pick 2): the results-day note and the company's web page.

- results day: a company with a published version whose results filing the results calendar has seen (its row's "out") gets the dated
  card within hours, kept as its note (bounded, a few a day); a build that does not hold the new quarter yet keeps the note "waiting" and
  is tried again later; at most one short AI line, with no figure and no advice word, within the reads budget; nothing is sent anywhere
  (`note_text` gives a later sender its words);
- the web page: the deck's own sections from the same model (parity P1: one id, one string; every fact of the deck on the page), in the
  deck's order, page 13 and its grid only for COMPANY_ASSUMES_AUDIENCE; served only under v2 and only when its gates pass;
- the route: today's page unless the company is on v2; a plan without company decks gets nothing; a capped plan is asked before its
  month's deck is counted."""
from datetime import datetime, timezone

import pytest

from app.company_engine import changes as CH
from app.company_engine import serve
from app.company_engine.docs import deck, web
from app.company_engine.gates import run
from app.theme_engine.contracts import GateReport, to_json
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine import fake_company as F
from tests.company_engine.test_cdeck1b_serve import built, settings  # noqa: F401  (settings is a fixture)
from tests.company_engine.test_cdeck4b_changes import older_and_newer

NOW = datetime(2026, 11, 6, 9, 0, tzinfo=timezone.utc)


# ---------- the web page ----------
@pytest.fixture(scope="module")
def changed():
    old, new = older_and_newer()
    return CH.attach(new, {"key": "k-old", "base": "b-old", "snapshot": CH.snapshot(old)}, "b-new")


def test_the_web_page_is_the_decks_sections_in_its_order(changed):
    both = web.both(changed)
    d, w = both["company"], both["company_web"]
    assert w.kind == "company_web" and [s.kind for s in w.sections][:2] == ["cover", "findings"]      # R210: no "what changed" page
    assert [s.id for s in w.sections] == [s.id for s in d.sections] and w.counts == d.counts
    assert run.parity(changed, {"company": d, "company_web": w}) == []


def test_parity_finds_a_differing_string_and_a_fact_the_page_leaves_out(changed):
    both = web.both(changed)
    js = to_json(both["company_web"])
    cover = next(s for s in js["sections"] if s["kind"] == "cover")
    tile = cover["blocks"][0]["meta"]["tiles"][0]["value"]
    tile["text"] = "₹1 cr"
    got = run.parity(changed, {"company": both["company"], "company_web": js})
    assert any(f.severity == "P0" and f.subject == tile["ref"] for f in got)
    js2 = to_json(both["company_web"])
    js2["sections"] = [s for s in js2["sections"] if s["kind"] != "ownership"]
    gaps = run.parity(changed, {"company": both["company"], "company_web": js2})
    assert gaps and all(f.severity == "P1" and "parity gap" in f.message for f in gaps)


def test_page_13_and_its_grid_are_on_the_web_page_only_for_its_audience(monkeypatch):
    from tests.company_engine import fake_company2 as F2
    monkeypatch.delenv("COMPANY_ASSUMES_AUDIENCE", raising=False)
    m = F2.cement_full()
    assert m.valuation.assumes.grid
    kinds = lambda a: [s.kind for s in web.build(m, audience=a).sections]      # noqa: E731
    assert "assumes" in kinds("admin") and "assumes" not in kinds("pro") and "assumes" not in kinds("")


def test_the_web_page_of_a_model_passes_its_gates_and_carries_its_scenes(changed):
    page = serve.web_page(changed, "admin")
    assert page["report"].counts["P0"] == 0 and page["parity"] == []
    js = page["docspec_web"]
    visuals = [b["id"] for s in js["sections"] for b in s["blocks"] if b.get("visual")]
    assert visuals and set(page["scenes"]) <= set(visuals) and page["scenes"]
    assert all(set(x) == {"wide", "narrow"} for x in page["scenes"].values()) and "input_hashes" not in page["header"]


def test_v2_web_serves_the_page_and_the_note_and_says_why_when_it_does_not(settings):  # noqa: F811
    store = Store(MemoryBackend())
    _old, new = older_and_newer()
    got = serve.v2_web("IN", "HOSPX", "Hospx", store=store, builder=lambda r, s, st: built(new), wait=30, audience="pro")
    assert got["engine_mode"] == "v2" and got["docspec_web"]["kind"] == "company_web" and got["scenes"] and "report" not in got
    assert "results_note" not in got
    note = {"schema": CH.NOTE_SCHEMA, "date": "2026-11-05", "state": "ok", "card": {"counts": {"total": 0}}, "lines": ["Sales: x"]}
    CH._put(CH.KIND, "IN", "HOSPX", {"schema": CH.STORE_SCHEMA, "card": None, "notes": [note]}, store)
    again = serve.v2_web("IN", "HOSPX", store=store, builder=lambda r, s, st: pytest.fail("built twice"), wait=0, audience="pro")
    assert again["results_note"]["lines"] == ["Sales: x"] and again["docspec_web"] == got["docspec_web"]
    serve._clicks.clear()
    serve._files.clear()
    bad = built(new)
    bad.spec = None
    from app.company_engine.docs import web as W
    orig = W.build

    def broken(model, audience="", unread=None, spec=None):
        out = orig(model, audience, unread, spec)
        js = to_json(out)
        js["sections"][0]["headline_spans"] = [{"text": "Sales were "}, {"text": "₹9,999 cr"}]
        return W.DocSpec.model_validate(js)
    W.build = broken
    try:
        got = serve.v2_web("IN", "HOSPX", store=Store(MemoryBackend()), builder=lambda r, s, st: bad, wait=30)
    finally:
        W.build = orig
    assert got == {"engine_mode": "v2", "engine_web_fallback": "gates", "web_grade": got.get("web_grade")}


# ---------- results day ----------
def cal(out: dict | None, day: str = "2026-11-05") -> dict:
    row = {"symbol": "HOSPX", "date": day, "purpose": "Quarterly results"}
    if out:
        row["out"] = out
    return {"rows": [row]}


def test_the_results_calendars_filing_is_what_starts_a_note():
    out = {"at": "2026-11-05T18:10", "title": "Financial results for Sep 2026", "url": "https://nsearchives.nseindia.com/res.pdf",
           "numbers": [{"label": "Revenue", "value": "₹7,200 crore"}]}
    got = CH.filed_results("IN", "HOSPX", cal(out), NOW.date())
    assert got == {"date": "2026-11-05", "title": "Financial results for Sep 2026", "url": "https://nsearchives.nseindia.com/res.pdf",
                   "said": ["Revenue: ₹7,200 crore"]}
    assert CH.filed_results("IN", "HOSPX", cal(None), NOW.date()) is None                          # the meeting, no filing yet
    assert CH.filed_results("IN", "HOSPX", cal(out), datetime(2026, 11, 20).date()) is None        # too long after its day
    st = {"done": {"IN:HOSPX": {"filing": "2026-11-05", "state": "waiting", "at": "2026-11-06T08:00"}}}
    assert not CH.due_note("IN:HOSPX", got, st, NOW) and CH.due_note("IN:HOSPX", got, st, NOW.replace(hour=11))
    assert not CH.due_note("IN:HOSPX", got, {"done": {"IN:HOSPX": {"filing": "2026-11-05", "state": "ok", "at": "x"}}}, NOW)
    assert CH.due_note("IN:HOSPX", got, {"done": {"IN:HOSPX": {"filing": "2026-08-12", "state": "ok", "at": "x"}}}, NOW)


@pytest.fixture
def published():
    store = Store(MemoryBackend())
    old, new = older_and_newer()
    CH.note_published("IN", "HOSPX", serve.Built(model=old, report=GateReport(stage="whole", grade="A", passed=True), model_key="k1"), store)
    return store, new


def test_a_note_is_the_dated_card_of_the_new_build_against_the_last_published_version(settings, published):  # noqa: F811
    store, new = published
    asked = []
    filing = {"date": "2026-11-05", "title": "Financial results", "url": "https://nsearchives.nseindia.com/res.pdf", "said": []}
    got = CH.make_note("IN", "HOSPX", filing, store=store, builder=lambda r, s, st: built(new), refresh=lambda: None,
                       ask=lambda sys_, text: asked.append(text) or "Hospx filed its September results and a rating upgrade.",
                       spend=lambda r, s: True, now=NOW)
    assert got["state"] == "ok"
    note = CH.latest_note("IN", "HOSPX", store=store, served_only=False)
    c = note["card"]
    assert c["kind"] == "results_day" and c["date"] == "2026-11-05" and c["results"]["quarter"] == "Sep 2026"
    assert note["lines"][0].startswith("Sales: ₹7,200 cr in Sep 2026 (+1.4% on Jun 2026; +5.9% on Sep 2025)")
    assert c["summary"] == {"text": "Hospx filed its September results and a rating upgrade.", "ai": True}
    assert "7,200" not in asked[0] and "₹" not in asked[0] and "%" not in asked[0]          # the AI is given no figure
    text = CH.note_text(note)
    assert text.startswith("Hospx Hospitals Ltd: what changed since the deck of 2 Nov 2026") and "Not investment advice." in text
    assert "https://nsearchives.nseindia.com/res.pdf" in text and "In short (written by AI from the facts below)" in text
    # the build that published is now the latest version: the deck's own card is the same diff
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)][0] != "k1"


def test_a_build_without_the_new_quarter_keeps_the_note_waiting_and_makes_no_ai_line(settings, published):  # noqa: F811
    store, _new = published
    old, _ = older_and_newer()
    asked = []
    got = CH.make_note("IN", "HOSPX", {"date": "2026-11-05", "title": "Results", "url": ""}, store=store,
                       builder=lambda r, s, st: built(old), refresh=lambda: None, ask=lambda *a: asked.append(a) or "x",
                       spend=lambda r, s: True, now=NOW)
    assert got["state"] == "waiting" and asked == [] and got["note"]["card"]["results"] is None
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)] == ["k1"]         # nothing new published


def test_the_ai_line_has_no_figure_no_advice_and_keeps_to_the_budget():
    assert CH.check_summary("Sales rose and a rating was upgraded.") == "Sales rose and a rating was upgraded."
    for bad in ("Sales rose 5%.", "Sales rose by five per cent to 7,200.", "A good time to buy.", "", "x " * 40,
                "Sales rose. Profit fell. Margins held."):
        assert CH.check_summary(bad) is None, bad
    assert CH.summary_line(["Sales: ₹7,200 cr"], "Hospx", ask=lambda *a: "Results were filed.", spend=lambda r, s: False) is None
    assert CH.summary_line(["Sales: ₹7,200 cr"], "Hospx", ask=lambda *a: 1 / 0, spend=lambda r, s: True) is None
    assert CH.summary_line([], "Hospx", ask=lambda *a: "Results were filed.") is None


def test_the_idle_turn_makes_one_note_a_turn_within_the_days_cap(settings, monkeypatch):  # noqa: F811
    from app import db
    monkeypatch.setattr(db, "set_setting", lambda k, v: settings.__setitem__(k, v))
    made = []
    out = {"at": "2026-11-05T18:10", "title": "Financial results", "url": "https://nsearchives.nseindia.com/res.pdf"}
    entries = [{"label": "IN:HOSPX", "at": 2.0}, {"label": "IN:ACME", "at": 1.0}]
    maker = lambda r, s, filing, now=None: made.append((r, s, filing["date"])) or {"state": "ok"}       # noqa: E731
    got = CH.results_tick(NOW, entries, maker, cal_of=lambda r: cal(out), mode_of=lambda r, s: "v2")
    assert got == {"note": "IN:HOSPX", "state": "ok"} and made == [("IN", "HOSPX", "2026-11-05")]
    assert CH.results_tick(NOW, entries, maker, cal_of=lambda r: cal(out), mode_of=lambda r, s: "v2") == {}                    # made once for this filing
    monkeypatch.setattr(CH, "NOTES_PER_DAY", 1)
    assert not CH.results_due(NOW)


def test_nothing_in_the_note_path_sends_anything():
    import inspect
    src = inspect.getsource(CH)
    for word in ("send_message", "telegram.send", "mailer", "smtp", "results.send", "alerts.send"):
        assert word not in src, word


# ---------- the route ----------
@pytest.fixture
def web_route(api, settings, monkeypatch):  # noqa: F811
    from app import main
    c, who, _calls, usage = api
    asked = []
    monkeypatch.setattr(main.company_serve, "v2_web", lambda r, sym, name="", audience="", last_good=False: asked.append((r, sym, audience)) or
                        {"engine_mode": "v2", "docspec_web": {"kind": "company_web", "sections": []}})
    return c, who, usage, asked


from tests.test_deepdive import api  # noqa: E402,F401  (api is a fixture)


def test_the_route_serves_the_engines_page_by_default(web_route, monkeypatch):
    # (changed on purpose, rm199: off v2, the old default, the route served today's page; every company is on the engine now)
    c, who, usage, asked = web_route
    who["p"] = {"id": "u1", "plan": "pro", "_plan": "pro"}
    got = c.get("/research/deep/ACME/web").json()
    assert got["engine_mode"] == "v2" and got["docspec_web"]["kind"] == "company_web" and asked == [("IN", "ACME", "pro")]


def test_the_route_follows_the_decks_plan_rules(web_route, monkeypatch):
    c, who, usage, asked = web_route
    monkeypatch.setenv("COMPANY_ENGINE", "v2")
    who["p"] = {"id": "u1", "plan": "free", "_plan": "free"}
    assert c.get("/research/deep/ACME/web").json() == {"engine_mode": "v2", "locked": True} and asked == []
    who["p"] = {"id": "u1", "plan": "basic", "_plan": "basic"}
    assert c.get("/research/deep/ACME/web").json() == {"engine_mode": "v2", "ask": True} and usage == [] and asked == []
    assert c.get("/research/deep/ACME/web?open=1").json()["engine_mode"] == "v2"
    assert usage == ["deck", "deck:IN:ACME"] and len(asked) == 1
    assert c.get("/research/deep/ACME/web").json()["engine_mode"] == "v2" and usage == ["deck", "deck:IN:ACME"]   # counted once a month


def test_off_v2_no_note_is_built_and_no_card_or_note_is_read(settings, monkeypatch):  # noqa: F811
    from app import db
    monkeypatch.setattr(db, "set_setting", lambda k, v: settings.__setitem__(k, v))
    made = []
    out = {"at": "2026-11-05T18:10", "title": "Financial results", "url": ""}
    got = CH.results_tick(NOW, [{"label": "IN:HOSPX", "at": 1.0}], lambda *a, **k: made.append(a) or {"state": "ok"},
                          cal_of=lambda r: cal(out), mode_of=lambda r, s: "shadow")
    assert got == {} and made == []
    store = Store(MemoryBackend())
    CH._put(CH.KIND, "IN", "HOSPX", {"schema": CH.STORE_SCHEMA, "card": {"schema": CH.SCHEMA, "counts": {}}, "notes": [{"date": "x"}]}, store)
    # (changed on purpose, rm199: every company is on the engine by default, so its card and note are served; they were not under v1)
    assert CH.latest_card("IN", "HOSPX", store=store) is not None and CH.latest_note("IN", "HOSPX", store=store) is not None
    assert CH.latest_card("IN", "HOSPX", store=store, served_only=False) is not None


def test_a_version_that_falls_off_has_its_model_removed_unless_a_pointer_names_it(settings, monkeypatch):  # noqa: F811
    from app import computed, db
    from app.theme_engine import best
    from app.theme_engine.store import ComputedBackend
    monkeypatch.setattr(db, "set_setting", lambda k, v: settings.__setitem__(k, v))
    monkeypatch.setattr(db, "delete_setting", lambda k: settings.pop(k, None))
    removed = []
    monkeypatch.setattr(computed, "remove", lambda kind, hk: removed.append((kind, hk)) or True)
    store = Store(ComputedBackend())
    m = F.hospital()

    def b(i):
        mi = m.model_copy(update={"header": m.header.model_copy(update={"input_hashes": {"page": f"sha256:{i}"}})})
        return serve.Built(model=mi, report=GateReport(stage="whole", grade="A", passed=True), model_key=f"k{i}")
    CH.note_published("IN", "HOSPX", b(1), store)
    CH.note_published("IN", "HOSPX", b(2), store)
    assert removed == []
    CH.note_published("IN", "HOSPX", b(3), store)
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)] == ["k3", "k2"]
    assert ("engine:model", computed.hkey(["k1"])) in removed and any(k == "engine:gates" for k, _h in removed)
    removed.clear()
    store.publish("IN", best._sid("HOSPX", "company"), "k2", "h", "A")          # a pointer names k2: it stays
    CH.note_published("IN", "HOSPX", b(4), store)
    assert [v["key"] for v in CH.versions("IN", "HOSPX", store)] == ["k4", "k3"] and removed == []
