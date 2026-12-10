"""seo161 (owner, 10 Dec): the sitemaps as last built (app/sitemap_cache.py), so a crawler never waits on a rebuild (/sitemap.xml timed
out at 60 s on 10 Dec; /sitemaps/themes.xml took up to 23 s)."""
import time

import pytest

from app import main, sitemap_cache


@pytest.fixture
def cache():
    sitemap_cache.ENABLED = True
    sitemap_cache.forget()
    yield sitemap_cache
    sitemap_cache.forget()


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_a_fresh_copy_is_served_without_building_again(cache):
    calls, clock = [], Clock()
    build = lambda: calls.append(1) or f"<x>{len(calls)}</x>"
    assert cache.get("index", build, now=clock) == "<x>1</x>"
    clock.t += cache.FRESH - 1
    assert cache.get("index", build, now=clock) == "<x>1</x>"
    assert len(calls) == 1


def test_an_old_copy_is_served_at_once_and_built_again_behind_it_once(cache):
    calls, clock, spawned = [], Clock(), []
    build = lambda: calls.append(1) or f"<x>{len(calls)}</x>"
    cache.get("index", build, now=clock)
    clock.t += cache.FRESH + 1
    assert cache.get("index", build, now=clock, spawn=spawned.append) == "<x>1</x>"      # the old copy, at once
    assert cache.get("index", build, now=clock, spawn=spawned.append) == "<x>1</x>"      # one rebuild at a time
    assert len(spawned) == 1 and len(calls) == 1
    spawned[0]()
    assert cache.get("index", build, now=clock) == "<x>2</x>"


def test_a_failed_rebuild_keeps_the_copy_and_tries_again_later(cache):
    clock, spawned = Clock(), []
    cache.get("themes", lambda: "<ok/>", now=clock)
    clock.t += cache.FRESH + 1
    def boom():
        raise RuntimeError("store down")
    assert cache.get("themes", boom, now=clock, spawn=spawned.append) == "<ok/>"
    spawned[0]()
    assert cache.get("themes", boom, now=clock, spawn=spawned.append) == "<ok/>"
    assert len(spawned) == 2                      # not stuck as "building"


def test_a_name_with_no_file_is_not_kept(cache):
    assert cache.get("nope", lambda: None) is None
    assert "nope" not in cache._kept


def test_the_routes_serve_through_it(cache, monkeypatch):
    calls = []
    monkeypatch.setattr(main.stock_pages, "sitemap_index", lambda: calls.append("i") or "<sitemapindex/>")
    monkeypatch.setattr(main.stock_pages, "sitemap", lambda n: calls.append(n) or ("<urlset/>" if n == "pages" else None))
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    for _ in range(3):
        assert c.get("/sitemap.xml").text == "<sitemapindex/>"
        assert c.get("/sitemaps/pages.xml").text == "<urlset/>"
    assert calls.count("i") == 1 and calls.count("pages") == 1
    assert c.get("/sitemaps/zzz.xml").status_code == 404


def test_public_pages_get_the_address_allowance_not_the_anonymous_one():
    from app import guard
    def scope(path, method="GET", auth=None):
        h = [(b"x-forwarded-for", b"66.249.66.1")] + ([(b"authorization", auth)] if auth else [])
        return {"type": "http", "path": path, "method": method, "headers": h}
    for p in ("/stocks/in/TCS", "/stocks/us/PRU", "/themes/ev", "/investors", "/blog/x", "/sitemap.xml", "/sitemaps/stocks-in-1.xml"):
        assert guard.caller(scope(p)) == ("pg:66.249.66.1", guard.PER_MINUTE_PAGES)
    assert guard.PER_MINUTE_PAGES > guard.PER_MINUTE_ANON
    # everything else anonymous keeps the tighter allowance, and so does a page asked for with any other method
    assert guard.caller(scope("/strategies"))[1] == guard.PER_MINUTE_ANON
    assert guard.caller(scope("/stocks/in/TCS", "POST"))[1] == guard.PER_MINUTE_ANON
    assert guard.caller(scope("/sitemaps/a/b"))[1] == guard.PER_MINUTE_ANON
    assert guard.caller(scope("/stocks/in/TCS", auth=b"Bearer t"))[0].startswith("u:")


def test_a_crawler_reading_300_pages_a_minute_is_not_turned_away():
    from app import guard
    w = guard.Window()
    s = {"type": "http", "path": "/stocks/in/TCS", "method": "GET", "headers": [(b"x-forwarded-for", b"76.76.21.9")]}
    key, limit = guard.caller(s)
    assert all(w.hit(key, limit, now=1000.0) for _ in range(300))


def test_a_page_served_noindex_is_marked_so_the_sitemap_drops_it(monkeypatch):
    from app import stock_pages as sp
    marked = []
    monkeypatch.setattr(sp, "_mark_thin", lambda r, s, thin: marked.append((r, s, thin)))
    monkeypatch.setattr(sp, "indexable", lambda f, newest=None: False)
    html = sp.render({"symbol": "OLDCO", "name": "Old Co", "price": 10.0, "price_at": "2026-09-01"}, "IN", "OLDCO", "Old Co")
    assert 'content="noindex,follow"' in html
    assert ("IN", "OLDCO", True) in marked
    marked.clear()
    monkeypatch.setattr(sp, "indexable", lambda f, newest=None: True)
    sp.render({"symbol": "NEWCO", "name": "New Co", "price": 10.0}, "IN", "NEWCO", "New Co")
    assert not marked                           # an indexable page costs no write


def test_a_slow_first_build_gives_the_stand_in_then_the_real_file(cache):
    import threading
    go = threading.Event()
    def slow():
        go.wait(5)
        return "<dated/>"
    assert cache.get("index", slow, fallback=lambda: "<plain/>", wait=0.05) == "<plain/>"
    assert cache.get("index", slow, fallback=lambda: "<plain/>", wait=0.05) == "<plain/>"   # one build, not two
    go.set()
    deadline = time.time() + 5
    while "index" not in cache._kept and time.time() < deadline:
        time.sleep(0.01)
    assert cache.get("index", slow, fallback=lambda: "<plain/>") == "<dated/>"


def test_a_quick_first_build_is_served_at_once(cache):
    assert cache.get("index", lambda: "<dated/>", fallback=lambda: "<plain/>") == "<dated/>"


def test_the_stand_in_index_lists_the_same_files_without_dates(monkeypatch):
    from app import stock_pages as sp
    monkeypatch.setattr(sp, "companies", lambda R: [{"symbol": "A"}])
    plain = sp.sitemap_index(dated=False)
    assert "<lastmod>" not in plain and "/sitemaps/themes.xml" in plain and "/sitemaps/stocks-in-1.xml" in plain
