"""31 Dec 2026: a public company page asked for before the warm-up (live, the first minute after a restart: 18 s for the first Indian page and
12 s for the first US one, then 0.4 s).

- the page reads its own row and a few single rows, never the whole store of company pages, and never waits for another thread reading it;
- what it says of other companies (peers, rank, A to Z, themes) comes from the market's lists: one thread reads them, the page waits a second
  at most, goes out without them, is not kept, and has them on the next view;
- while the old container still runs (mem100) no list is read for it at all."""
import threading
import time

import pytest

from app import company_subpages, corp_actions, db, main, public_themes, screens, seo_kit, stock_pages
from tests import world

SLOW = 4.0                       # seconds for a whole read of the slow store
PAGES = [("IN", "/stocks/in/RELIANCE"), ("US", "/stocks/us/AAPL")]
WHOLE = ("screens:index:", "cres:idx:theme", "heatmap:rows:")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    for _ in range(400):         # the lists' threads end before the world is taken down
        if not stock_pages._lists_flight:
            break
        time.sleep(0.02)
    built["close"]()


def _restart():
    db.forget_mirror()
    main.stock_page_store.mem._d.clear()
    seo_kit.forget()
    screens._mem.clear()
    public_themes._THEMES_OF.clear()
    for kept in (stock_pages._SIZED, stock_pages._VIEWS, stock_pages._dir, stock_pages._dir_index, stock_pages._no_page_kept):
        kept.clear()


def _slow_store(monkeypatch, slow=SLOW):
    """Every whole read takes `slow` seconds; what each kind of read asked for, and on which thread."""
    seen = {"whole": [], "rows": []}
    pages, one = db._pages_from_db, db._read_setting

    def pages_(prefix, page):
        seen["whole"].append((prefix, threading.current_thread().name))
        if prefix in db.MIRRORED or prefix.startswith("stocks:page"):
            time.sleep(slow)
        yield from pages(prefix, page)

    def one_(key, *a, **k):
        seen["rows"].append((key, threading.current_thread().name))
        if key.startswith(WHOLE):
            time.sleep(slow / 2)
        return one(key, *a, **k)
    monkeypatch.setattr(db, "_pages_from_db", pages_)
    monkeypatch.setattr(db, "_read_setting", one_)
    return seen


def _get(w, path):
    t = time.monotonic()
    r = w["client"].get(path)
    return r, time.monotonic() - t


@pytest.mark.parametrize("region,path", PAGES)
def test_the_first_page_never_reads_or_waits_for_the_whole_store(w, monkeypatch, region, path):
    whole = w["client"].get(path)
    assert whole.status_code == 200 and "A to Z" in whole.text
    _restart()
    monkeypatch.setattr(stock_pages, "LISTS_WAIT", 0.3)
    seen = _slow_store(monkeypatch)
    r, took = _get(w, path)
    assert r.status_code == 200 and took < SLOW / 2
    assert not [p for p, _ in seen["whole"] if p in db.MIRRORED or p.startswith("stocks:page")]      # the store of pages: not read
    assert not [k for k, t in seen["rows"] if k.startswith(WHOLE) and not t.startswith("page-lists")]        # the lists: not by the request
    sym = path.rsplit("/", 1)[1]
    assert [k for k, _ in seen["rows"] if k.startswith("stocks:page:")] == [f"stocks:page:{region}:{sym}"]
    # its own facts are all there; the A to Z place is not yet, so the copy isn't kept, here or for more than a minute in the site's cache
    assert whole.text.count("<table") - r.text.count("<table") <= 1 and "A to Z:" not in r.text
    assert r.headers["cache-control"] == stock_pages.BEHIND_CACHE
    for _ in range(600):
        if not stock_pages._lists_flight:
            break
        time.sleep(0.02)
    again, took = _get(w, path)
    assert took < SLOW / 2 and again.text == whole.text and again.headers["cache-control"].split("s-maxage")[0] == whole.headers["cache-control"].split("s-maxage")[0]


@pytest.mark.parametrize("region,path", PAGES)
def test_a_page_asked_for_while_the_whole_store_is_being_read_does_not_wait_for_it(w, monkeypatch, region, path):
    w["client"].get(path)
    _restart()
    monkeypatch.setattr(stock_pages, "LISTS_WAIT", 0.3)
    _slow_store(monkeypatch)
    warm = threading.Thread(target=db.warm_mirror)
    warm.start()
    time.sleep(0.1)
    r, took = _get(w, path)
    assert r.status_code == 200 and took < SLOW / 2 and warm.is_alive()
    warm.join(20)


def test_no_list_is_read_while_the_old_container_still_runs(w, monkeypatch):
    for _, path in PAGES:
        w["client"].get(path)
    _restart()
    seen = _slow_store(monkeypatch)
    monkeypatch.setattr(stock_pages, "LISTS_WAIT", 0.3)
    monkeypatch.setattr(main, "_started_at", [time.monotonic()])          # on the host, before the old container has gone
    monkeypatch.setattr(main, "_warm_now", threading.Event())
    monkeypatch.setattr(main, "_alone", threading.Event())
    monkeypatch.setattr(main, "warm_caches", lambda: None)
    for _, path in PAGES:
        r, took = _get(w, path)
        assert r.status_code == 200 and took < 1.5
    assert not seen["whole"] and not [k for k, _ in seen["rows"] if k.startswith(WHOLE)] and not screens._mem
    main._alone.set()                                                      # it has: the caches warm, and a page's lists may be read
    main.warm_when_alone(1)
    assert stock_pages.lists_may_load()


def test_a_sub_page_before_the_lists_is_the_same_and_the_peers_page_says_it_is_being_prepared(w, monkeypatch):
    f = main.stock_page_store.get("IN", "RELIANCE", stock_pages.find("IN", "RELIANCE")[1])
    have = company_subpages.available("RELIANCE", f, corp_actions.actions("RELIANCE") if hasattr(corp_actions, "actions") else None)
    _restart()
    _slow_store(monkeypatch)
    monkeypatch.setattr(stock_pages, "LISTS_WAIT", 0.2)
    r, took = _get(w, "/stocks/in/RELIANCE/peers")
    assert took < SLOW / 2 and r.status_code == 503 and r.headers["cache-control"] == "no-store" and "being prepared" in r.text
    for sub in [s for s in have if s != "peers"]:
        r, took = _get(w, f"/stocks/in/RELIANCE/{sub}")
        assert took < SLOW / 2 and r.status_code == 200 and r.headers["cache-control"] == stock_pages.BEHIND_CACHE


def test_the_warm_up_reads_the_lists_after_the_pages_store(monkeypatch):
    import inspect
    text = inspect.getsource(main.warm_caches)
    assert text.index("warm_mirror") < text.index("load_lists")


def test_small_settings_of_the_store_are_read_by_themselves_until_there_is_a_copy(w, monkeypatch):
    db.set_setting("stocks:thin:IN:ZZTHIN", "1")
    _restart()
    seen = _slow_store(monkeypatch, 0)
    assert "ZZTHIN" in stock_pages.thin_symbols("IN")
    assert [p for p, _ in seen["whole"]] == ["stocks:thin:IN:"]
    db.warm_mirror()
    assert "ZZTHIN" in stock_pages.thin_symbols("IN")
    assert [p for p, _ in seen["whole"]] == ["stocks:thin:IN:", "stocks:"]                    # then from the copy
