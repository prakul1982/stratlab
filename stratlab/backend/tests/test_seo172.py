"""seo172 (Search Console, 14 Dec: "Not found (404)" for 170 company pages, 127 of them in the sitemap, all 200 again since): a read of the
stored lists of companies that failed was taken for "nothing stored", and the short list it left was kept an hour, every other company's
page a 404 meanwhile. Now a failed read is told apart: the last good list is kept, the lists are read again within a minute, and a symbol
not found while they can't be read is a 503 that asks again. Also: every sitemap file answers within a few seconds of its first ask."""
import threading
import time

import pytest

from app import db, investors, main, shareholders, sitemap_cache, stock_pages
from tests import world

LIST_KEYS = ("stocks:list:IN", "audit:market:list", "audit:bse-only")


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    rows = [{"symbol": "KTIL", "name": "Kesar Terminals and Infrastructure Ltd"}] + [{"symbol": f"CO{i:03d}", "name": f"Company {i} Ltd"} for i in range(120)]
    stock_pages.save_list("IN", rows)
    stock_pages._companies.clear()
    yield built
    stock_pages._companies.clear()
    built["close"]()


def storage_down(monkeypatch, keys=LIST_KEYS) -> dict:
    """The lists' reads fail until the returned switch's "down" is set False."""
    real, switch = db.get_setting, {"down": True}
    def get(key):
        if switch["down"] and key in keys:
            raise RuntimeError("storage down")
        return real(key)
    monkeypatch.setattr(db, "get_setting", get)
    return switch


def test_a_healthy_list_finds_a_stored_company_and_404s_an_unknown_symbol(w):
    assert stock_pages.find("IN", "KTIL")[0] == "KTIL"
    assert not stock_pages.list_degraded("IN") and not stock_pages.list_partial("IN")
    r = w["client"].get("/stocks/in/NOSUCHCO")
    assert r.status_code == 404 and "No company page for" in r.text
    assert w["client"].get("/public/company/IN/NOSUCHCO").status_code == 404


def test_a_failed_read_with_no_list_before_is_a_503_never_a_404(w, monkeypatch, capsys):
    storage_down(monkeypatch)
    assert stock_pages.find("IN", "KTIL") is None              # only StratLab's own lists: the stored one couldn't be read
    assert stock_pages.list_degraded("IN") and stock_pages.list_partial("IN")
    assert "stock pages: company list degraded: IN" in capsys.readouterr().out
    c = w["client"]
    for u in ("/stocks/in/KTIL", "/stocks/in/KTIL/", "/stocks/KTIL"):
        r = c.get(u, follow_redirects=False)
        assert r.status_code == 503, u
        assert r.headers["retry-after"] and r.headers["cache-control"] == "no-store", u
        assert "briefly unavailable" in r.text and "noindex" in r.text and "No company page" not in r.text, u
    r = c.get("/public/company/IN/KTIL")
    assert r.status_code == 503 and r.headers["retry-after"] and r.json()["detail"]["code"] == "busy"
    assert c.get("/stocks/in/KTIL/prices.json").status_code == 503
    assert c.get("/embed/price/in/KTIL").status_code == 503
    # a directory page isn't built from the short list either
    assert c.get("/stocks/in/browse/k").status_code == 503


def test_a_degraded_list_is_not_kept_for_an_hour(w, monkeypatch):
    switch = storage_down(monkeypatch)
    stock_pages.companies("IN")
    until = stock_pages._companies["IN"][0]
    assert until - time.time() <= stock_pages.LIST_RETRY + 1          # read again within the minute, not the hour
    assert stock_pages.find("IN", "KTIL") is None
    switch["down"] = False                                               # storage back
    hit = stock_pages._companies["IN"]
    stock_pages._companies["IN"] = (0.0, hit[1], hit[2])               # the minute has passed
    assert stock_pages.find("IN", "KTIL")[0] == "KTIL"
    assert not stock_pages.list_degraded("IN") and not stock_pages.list_partial("IN")
    assert stock_pages._companies["IN"][0] - time.time() > stock_pages.LIST_RETRY * 10


def test_a_failed_read_keeps_the_last_good_list(w, monkeypatch):
    good = stock_pages.companies("IN")
    assert "KTIL" in good
    hit = stock_pages._companies["IN"]
    stock_pages._companies["IN"] = (0.0, hit[1], hit[2])               # due a fresh read
    storage_down(monkeypatch, ("audit:market:list",))                   # one of the lists unreadable (14 Dec: the small companies went)
    assert stock_pages.companies("IN") is good
    assert stock_pages.find("IN", "KTIL")[0] == "KTIL"
    assert stock_pages.list_degraded("IN") and not stock_pages.list_partial("IN")
    assert stock_pages._companies["IN"][0] - time.time() <= stock_pages.LIST_RETRY + 1
    r = w["client"].get("/stocks/in/NOSUCHCO")
    assert r.status_code == 503 and r.headers["cache-control"] == "no-store"      # maybe a company the unread list holds


def test_stored_lists_empty_after_a_good_list_count_as_degraded(w, monkeypatch):
    good = stock_pages.companies("IN")
    hit = stock_pages._companies["IN"]
    stock_pages._companies["IN"] = (0.0, hit[1], hit[2])
    real = db.get_setting
    monkeypatch.setattr(db, "get_setting", lambda key: None if key in LIST_KEYS else real(key))
    assert stock_pages.companies("IN") is good and stock_pages.list_degraded("IN")


def test_nothing_ever_stored_is_not_degraded(monkeypatch):
    built = world.build(monkeypatch)
    try:
        stock_pages._companies.clear()
        stock_pages.companies("IN")
        assert not stock_pages.list_degraded("IN")
        assert built["client"].get("/stocks/in/NOSUCHCO").status_code == 404
    finally:
        stock_pages._companies.clear()
        built["close"]()


def test_a_sitemap_of_companies_is_not_built_from_a_short_list(w, monkeypatch):
    storage_down(monkeypatch)
    with pytest.raises(stock_pages.Busy):
        stock_pages.sitemap("stocks-in-1")
    with pytest.raises(stock_pages.Busy):
        stock_pages.sitemap_index()
    r = w["client"].get("/sitemaps/stocks-in-1.xml")
    assert r.status_code == 503 and r.headers["retry-after"] and r.headers["cache-control"] == "no-store"
    assert w["client"].get("/sitemap.xml").status_code == 200           # the undated stand-in


# ---------- the sitemap files answer within a few seconds ----------
@pytest.fixture
def cache():
    sitemap_cache.ENABLED = True
    sitemap_cache.forget()
    yield sitemap_cache
    sitemap_cache.forget()
    sitemap_cache.ENABLED = False


def test_a_slow_first_build_of_a_file_gives_its_stand_in_at_once(cache, monkeypatch):
    go = threading.Event()
    def slow(name):
        go.wait(5)
        return "<urlset>full</urlset>"
    monkeypatch.setattr(main.stock_pages, "sitemap", slow)
    monkeypatch.setattr(cache, "FILE_WAIT", 0.05)
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    t = time.time()
    r = c.get("/sitemaps/investors.xml")
    assert time.time() - t < 3
    assert r.status_code == 200 and "/investors/in</loc>" in r.text and r.headers["cache-control"] == "no-store"
    r = c.get("/sitemaps/themes.xml")                       # no stand-in: ask again
    assert r.status_code == 503 and r.headers["retry-after"] and r.headers["cache-control"] == "no-store"
    go.set()
    deadline = time.time() + 5
    while not {"investors", "themes"} <= set(cache._kept) and time.time() < deadline:
        time.sleep(0.01)
    r = c.get("/sitemaps/investors.xml")
    assert r.text == "<urlset>full</urlset>" and r.headers["cache-control"] == main.SEO_HEADERS["Cache-Control"]


def test_a_name_that_cannot_be_a_sitemap_is_404_without_a_build(cache, monkeypatch):
    built = []
    monkeypatch.setattr(main.stock_pages, "sitemap", lambda n: built.append(n))
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    for n in ("nope", "stocks-xx-1", "stocks-in-1234567", "stocks-in-a"):
        assert c.get(f"/sitemaps/{n}.xml").status_code == 404, n
    assert not built
    assert c.get("/sitemaps/stocks-in-99.xml").status_code == 404     # a valid name that builds to nothing
    assert built == ["stocks-in-99"]


# ---------- the investors' list reads the holders' index once ----------
def test_the_investor_list_reads_the_holders_index_once(monkeypatch):
    def co(names, filed):
        return {"name": "Co", "q": {"2026-06-30": {"rows": [[n, "Individual", "public", 100, 1.5] for n in names], "filed": filed},
                                    "2026-09-30": {"rows": [[n, "Individual", "public", 120, 1.8] for n in names], "filed": filed}}}
    stored = {f"{shareholders.KEY}A": co(["Ashish Kacholia", "Vijay Kedia"], "2026-10-20"),
              f"{shareholders.KEY}B": co(["Ashish Kacholia"], "2026-10-21"),
              f"{shareholders.KEY}C": co(["Vijay Kedia", "Ashish Kacholia"], "2026-10-22"),
              f"{shareholders.KEY}D": co(["Someone Else"], "2026-10-23")}
    reads = []
    import json as _json
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix", lambda p: reads.append(p) or [(k, _json.dumps(v)) for k, v in stored.items()])
    monkeypatch.setattr(shareholders._cache, "set", lambda *a, **k: None)          # live: the index is larger than the cache keeps
    shareholders.forget()
    investors.forget()
    try:
        got = investors.people()
        assert len(reads) == 1
        by = {p["name"]: p for p in got}
        assert by["Ashish Kacholia"]["companies"] == 3 and by["Vijay Kedia"]["companies"] == 2
        assert by["Ashish Kacholia"]["moves"]["up"] == 3
        assert "Someone Else" not in by
        assert shareholders.holdings(by["Ashish Kacholia"]["keys"])["count"] == 3      # outside the list's work: the whole index again
    finally:
        shareholders.forget()
        investors.forget()
