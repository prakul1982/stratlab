"""Release 225, speed (review of 24 Dec 2026):

- S8: GET /research/deep/<symbol>/web took 6.0 to 7.9 s for the first reader of each company after a release (its finished page was kept in the
  process's memory only); it is kept in the shared store under what it was made from, bounded;
- S9: GET /research/theme-dive/prices (Biotech) took 5.5 s, the request reading candles for its time limit though most companies had a stored daily
  row: it answers from those at once and the candles are read behind it;
- S4: the theme page asks for its figures beside its map; for a theme that isn't mapped yet that answers "preparing", with nothing mapped."""
import time
from datetime import date

import pytest

from app import computed, storage_clean
from app.company_engine import serve, webkept
from app.intel import theme_routes as T
from app.theme_engine.store import MemoryBackend, Store
from tests.company_engine.test_cdeck1b_serve import built, settings  # noqa: F401  (settings is a fixture)
from tests.company_engine.test_cdeck4b_changes import older_and_newer


# ---------- S8 ----------
def _a_new_process():
    serve._clicks.clear()
    serve._files.clear()


def test_a_finished_analysis_page_is_served_after_a_restart_without_being_worked_out_again(settings, monkeypatch):  # noqa: F811
    store = Store(MemoryBackend())
    _old, new = older_and_newer()
    make = lambda r, s, st: built(new)      # noqa: E731
    first = serve.v2_web("IN", "HOSPX", store=store, builder=make, wait=30, audience="pro")
    assert first["docspec_web"]["kind"] == "company_web"
    _a_new_process()
    real, drawn = serve.web_page, []
    monkeypatch.setattr(serve, "web_page", lambda *a, **k: drawn.append(1) or real(*a, **k))
    again = serve.v2_web("IN", "HOSPX", store=store, builder=make, wait=30, audience="pro")
    assert again == first and drawn == []
    # another kind of reader (page 13 is for its audience only) never gets this one's page
    _a_new_process()
    monkeypatch.setenv("COMPANY_ASSUMES_AUDIENCE", "admin")
    serve.v2_web("IN", "HOSPX", store=store, builder=make, wait=30, audience="admin")
    assert drawn == [1]
    # a release that changes the engines' code draws every page again
    _a_new_process()
    monkeypatch.setattr(webkept, "code", lambda: "another release")
    serve.v2_web("IN", "HOSPX", store=store, builder=make, wait=30, audience="pro")
    assert drawn == [1, 1]


def test_a_page_that_waits_for_a_read_is_not_kept_and_an_old_or_other_one_is_not_served(settings, monkeypatch):  # noqa: F811
    from app.company_engine import reads
    store = Store(MemoryBackend())
    _old, new = older_and_newer()
    monkeypatch.setattr(reads, "not_read", lambda r, s: ["the annual report"])
    serve.v2_web("IN", "HOSPX", store=store, builder=lambda r, s, st: built(new), wait=30, audience="pro")
    assert not [k for k in store.backend._d if k[0] == webkept.KIND]
    made = ("web", "IN", "ITC", "model-1", "", "")
    webkept.put("IN", "ITC", "", made, b'{"a": "\xe2\x82\xb91"}', store, now=1000.0)
    assert webkept.get("IN", "ITC", "", made, store, now=1000.0 + 86400) == b'{"a": "\xe2\x82\xb91"}'
    assert webkept.get("IN", "ITC", "", (*made[:3], "model-2", "", ""), store, now=1000.0 + 86400) is None
    assert webkept.get("IN", "ITC", "", made, store, now=1000.0 + webkept.MAX_AGE + 120) is None


def test_the_kept_pages_are_bounded_one_row_a_company_and_the_cleaner_knows_them(monkeypatch):
    kv: dict = {}
    monkeypatch.setattr(computed.db, "get_setting", lambda k: kv.get(k))
    monkeypatch.setattr(computed.db, "set_setting", lambda k, v: kv.__setitem__(k, v))
    monkeypatch.setattr(computed.db, "update_setting", lambda k, f, tries=10: kv.__setitem__(k, f(kv.get(k)) or kv.get(k)))
    monkeypatch.setattr(computed.db, "delete_settings", lambda ks: [kv.pop(k, None) for k in ks])
    monkeypatch.setattr(webkept, "KEEP_MOST", 10)
    monkeypatch.setattr(webkept, "DROP", 3)
    clock = [1_800_000_000.0]
    monkeypatch.setattr(computed, "_now", lambda: clock.__setitem__(0, clock[0] + 1) or clock[0])
    store = Store()
    for i in range(11):
        for model in ("m1", "m2"):          # built again: its row is written over
            webkept.put("IN", f"C{i}", "", ("web", "IN", f"C{i}", model), b"{}", store)
    rows = [k for k in kv if k.startswith(f"cres:{webkept.KIND}:")]
    assert len(rows) == len(computed.index(webkept.KIND)["entries"]) == 7          # 11 past 10: the 4 oldest went together
    assert webkept.get("IN", "C0", "", ("web", "IN", "C0", "m2"), store) is None
    assert webkept.get("IN", "C10", "", ("web", "IN", "C10", "m2"), store) == b"{}"
    assert webkept.KIND in storage_clean.UNREAD_KINDS and webkept.KIND in computed.ENGINE_LABELS and webkept.KIND in storage_clean.WORDS


# ---------- S9 ----------
@pytest.fixture
def prices(monkeypatch):
    T.PRICE_CACHE.clear()
    T._behind.clear()
    monkeypatch.setattr(T, "PRICE_BEHIND", True)
    monkeypatch.setattr(T.price_reads, "hit", lambda *a, **k: True)
    hist = {f"2026-{m:02d}-{d:02d}": [None] * 5 + [1000 + 30 * m + d] for m in range(1, 13) for d in range(1, 24)}
    from app import breadth
    monkeypatch.setattr(breadth, "load_hist", lambda g: hist)
    yield
    deadline = time.monotonic() + 20
    while T._behind_running[0] and time.monotonic() < deadline:
        time.sleep(0.05)
    T.PRICE_CACHE.clear()


def test_theme_prices_answer_at_once_from_the_stored_rows_and_fill_in_behind(prices):
    rows = {f"S{i}": [100.0 + i, 0.5, 1.0, 2.0 + i, 5.0, 8.0, 10.0 + i, 1000.0, 900.0] for i in range(12)}
    members = [(s, s) for s in rows]
    read, benched = [], []

    def slow(sym):
        read.append(sym)
        time.sleep(0.05)
        return [{"t": f"2026-12-{d:02d}", "c": 100.0 + d} for d in range(1, 24)]

    def slow_bench():
        benched.append(1)
        time.sleep(1.0)
        return "SPY", [{"t": f"2026-12-{d:02d}", "c": 400.0 + d} for d in range(1, 24)]
    assert T.stored_first("US", list(rows), rows)
    t0 = time.monotonic()
    out = T.gather_prices("US", members, slow, slow_bench, daily=(rows, date(2026, 12, 23).isoformat(), {}), now=False)
    assert time.monotonic() - t0 < 0.5
    assert out["pending"] == 12 and out["median"]["1Y"]["n"] == 12 and out["returns"]["1M"]["bench"] is not None
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and (len(read) < 12 or not benched or T._behind_running[0]):
        time.sleep(0.05)
    assert sorted(read) == sorted(rows) and benched == [1]
    after = T.gather_prices("US", members, slow, slow_bench, daily=(rows, "2026-12-23", {}), now=False)
    assert after["pending"] == 0 and after["benchmark"] == "SPY"


def test_a_theme_with_few_stored_rows_still_reads_what_it_can_in_the_request(prices, monkeypatch):
    rows = {"A": [1.0] * 9}
    assert not T.stored_first("US", ["A", "B", "C"], rows)
    assert T.stored_first("US", ["A", "B"], rows)
    monkeypatch.setattr(T, "PRICE_BEHIND", False)
    assert not T.stored_first("US", ["A"], rows)


# ---------- S4 ----------
def test_a_themes_figures_asked_beside_its_map_never_map_it(monkeypatch):
    R = T._routes()
    monkeypatch.setattr(T.theme_library, "stored", lambda r, q: None)
    monkeypatch.setattr(T.theme_library, "older", lambda r, q: None)
    monkeypatch.setattr(R, "theme_map", lambda *a, **k: pytest.fail("mapped"))
    got = T.theme_dive(q="A new theme", region="US", kept=True, profile={"id": "u"})
    assert got.status_code == 202 and b'"preparing"' in got.body.replace(b" ", b"")
    monkeypatch.setattr(T.theme_library, "stored", lambda r, q: {"payload": {}, "name": q})
    monkeypatch.setattr(R, "theme_map", lambda *a, **k: (_ for _ in ()).throw(LookupError("asked for its figures")))
    with pytest.raises(LookupError):
        T.theme_dive(q="Biotech", region="US", kept=True, profile={"id": "u"})


# ---------- Release 266: the last finished page while a newer one is made ----------
@pytest.mark.parametrize("again", ["a read landed", "another process"])
def test_the_last_finished_page_is_served_at_once_while_a_newer_one_is_made(settings, monkeypatch, again):  # noqa: F811
    """1 Jan, live: Infosys's page took 3 minutes to make, and 17 minutes later said "preparing" again because a read it had started had landed."""
    import threading
    from app.company_engine import reads
    store = Store(MemoryBackend())
    _old, new = older_and_newer()
    if again == "a read landed":             # a page that still names a read under way is this process's alone
        monkeypatch.setattr(reads, "not_read", lambda r, s: ["the annual report"])
    first = serve.v2_web("IN", "HOSPX", store=store, builder=lambda r, s, st: built(new), wait=30, audience="pro")
    assert first["docspec_web"] and "newer_coming" not in first
    gate = threading.Event()

    def slow(r, s, st):
        gate.wait(20)
        return built(new)
    if again == "a read landed":
        monkeypatch.setattr(reads, "landed_at", lambda r, s: time.time() + 1)
    else:
        _a_new_process()
        serve._last.clear()
    t = time.time()
    try:
        got = serve.v2_web("IN", "HOSPX", store=store, builder=slow, wait=15, audience="pro")
        assert time.time() - t < 5 and got["newer_coming"] is True and abs(got["made_at"] - time.time()) < 60
        assert got["docspec_web"] == first["docspec_web"] and "preparing" not in got
        # another kind of reader has no earlier page of its own, and is told it is being prepared
        monkeypatch.setenv("COMPANY_ASSUMES_AUDIENCE", "admin")
        other = serve.v2_web("IN", "HOSPX", store=store, builder=slow, wait=0, audience="admin")
        assert other.get("preparing") or "newer_coming" not in other
    finally:
        gate.set()
    monkeypatch.setattr(reads, "landed_at", lambda r, s: 0.0)
    for _ in range(100):
        if serve._clicks[("IN", "HOSPX")]["state"] != "running":
            break
        time.sleep(0.05)
    done = serve.v2_web("IN", "HOSPX", store=store, builder=slow, wait=30, audience="pro")
    assert "newer_coming" not in done


def test_an_earlier_page_of_another_release_or_of_days_ago_is_not_shown(monkeypatch):
    store = Store(MemoryBackend())
    webkept.put("US", "AAPL", "", ("web", "m1"), b"{}", store, now=1000.0)
    assert webkept.earlier("US", "AAPL", "", store, now=1000.0 + 86400) == (1000.0, b"{}")
    assert webkept.earlier("US", "AAPL", "", store, now=1000.0 + webkept.EARLIER_AGE + 120) is None
    monkeypatch.setattr(webkept, "code", lambda: "another release")
    assert webkept.earlier("US", "AAPL", "", store, now=1000.0 + 60) is None
