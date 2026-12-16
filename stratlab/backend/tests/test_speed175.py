"""speed175: crawled company pages answer fast (Search Console: 13,113 pages "Discovered, currently not indexed", a young slow site crawled
sparingly).

- a crawler is served a page's stored copy at once even while a job or a person waits on that page's build (the page's lock was held through
  the wait, so a crawler waited behind it);
- what every company page reads from the market's whole index, the 52-week report and the theme links is answered from the copy there is
  when its time is over, read again behind the request; a job, or a first ask with nothing kept, reads as before;
- the checks of an index row's market value and the page's lists of peers are the same as before, worked out once per list."""
import json
import random
import threading
import time

import pytest

from app import db, official_close, public_themes, screens, stock_pages
from tests import world

GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


def _stored(region, symbol, facts, ts=0):
    db.set_setting(f"stocks:page:{region}:{symbol}", json.dumps({"ts": ts, "facts": facts}))


# ---------- 1. a crawler never waits on a build ----------
def test_a_crawler_gets_the_stored_copy_while_a_job_waits_on_the_same_pages_build(w, monkeypatch):
    monkeypatch.setattr(stock_pages, "BUILD_WAIT", 2.0)                       # production's (the tests' world waits for every build)
    go, calls = threading.Event(), []

    def gather(region, co):
        calls.append(co["sym"])
        go.wait(10)
        return {"name": co["name"], "price": 9.0, "v": stock_pages.FACTS_VERSION}
    store = stock_pages.Pages(gather, per_minute=10)
    _stored("IN", "SBIN", {"name": "State Bank of India", "price": 7.0, "v": stock_pages.FACTS_VERSION})       # a day old: due a build
    co = {"sym": "SBIN", "bse": None, "name": "State Bank of India"}
    job = threading.Thread(target=store.get, args=("IN", "SBIN", co))         # the screens' indexer: no request, waits for the build
    job.start()
    for _ in range(100):
        if calls:
            break
        time.sleep(0.02)
    assert calls == ["SBIN"]
    token, seen = db._in_request.set(True), stock_pages.crawler_visit(GOOGLEBOT)
    try:
        t0 = time.monotonic()
        got = store.get("IN", "SBIN", co)
        assert got["price"] == 7.0                    # the stored copy, at once
        assert time.monotonic() - t0 < 0.5
    finally:
        stock_pages._crawler_visit.reset(seen)
        db._in_request.reset(token)
    assert calls == ["SBIN"]                                                   # one build, shared
    go.set()
    job.join(10)
    assert store.get("IN", "SBIN", co)["price"] == 9.0


def test_a_crawler_is_not_kept_behind_a_persons_wait_for_the_build(w, monkeypatch):
    monkeypatch.setattr(stock_pages, "BUILD_WAIT", 1.5)
    go = threading.Event()
    store = stock_pages.Pages(lambda r, co: go.wait(10) and {"name": co["name"], "price": 9.0, "v": stock_pages.FACTS_VERSION}, per_minute=10)
    _stored("IN", "SBIN", {"name": "State Bank of India", "price": 7.0, "v": stock_pages.FACTS_VERSION})
    co = {"sym": "SBIN", "bse": None, "name": "State Bank of India"}
    got = {}

    def person():
        token = db._in_request.set(True)
        try:
            got["person"] = store.get("IN", "SBIN", co)["price"]
        finally:
            db._in_request.reset(token)
    p = threading.Thread(target=person)
    p.start()
    time.sleep(0.2)                                                            # the person is waiting on the build
    token, seen = db._in_request.set(True), stock_pages.crawler_visit(GOOGLEBOT)
    try:
        t0 = time.monotonic()
        assert store.get("IN", "SBIN", co)["price"] == 7.0
        assert time.monotonic() - t0 < 0.5
    finally:
        stock_pages._crawler_visit.reset(seen)
        db._in_request.reset(token)
    p.join(5)
    assert got["person"] == 7.0                                                # the person had the stored copy after BUILD_WAIT
    go.set()


def test_googlebot_gets_a_stored_page_from_the_site_without_a_rebuild(w, monkeypatch):
    from app import main
    monkeypatch.setattr(stock_pages, "BUILD_WAIT", 2.0)
    c = w["client"]
    assert c.get("/stocks/in/RELIANCE").status_code == 200
    old = json.loads(db.get_setting("stocks:page:IN:RELIANCE"))
    db.set_setting("stocks:page:IN:RELIANCE", json.dumps({**old, "ts": 0}))   # due a rebuild
    go, calls = threading.Event(), []
    store = stock_pages.Pages(lambda r, co: calls.append(co["sym"]) or go.wait(10) and None, per_minute=10)
    monkeypatch.setattr(main, "stock_page_store", store)
    t0 = time.monotonic()
    r = c.get("/stocks/in/RELIANCE", headers={"user-agent": GOOGLEBOT})
    assert r.status_code == 200 and "Reliance Industries" in r.text and 'content="index,follow"' in r.text
    assert time.monotonic() - t0 < 1.0 and calls == ["RELIANCE"]              # the build started behind it, not waited for
    go.set()


# ---------- 2. the whole-market reads are never a crawled page's ----------
def test_an_expired_index_is_served_to_a_request_and_read_again_behind_it(w, monkeypatch):
    index = {"region": "IN", "at": "2026-12-15T06:00:00+00:00", "rows": [{"symbol": "TCS", "name": "TCS", "market_cap": 1.0}]}
    with screens._mem_lock:
        screens._mem["IN"] = (time.time() - screens.MEMORY - 5, index)
    db.set_setting(screens.INDEX_KEY + "IN", json.dumps({**index, "rows": [{"symbol": "INFY", "name": "Infosys", "market_cap": 2.0}]}))
    reads, real = [], screens._read_index
    monkeypatch.setattr(screens, "_read_index", lambda region: reads.append(threading.current_thread().name) or real(region))
    token = db._in_request.set(True)
    try:
        assert [r["symbol"] for r in screens.load_index("IN")["rows"]] == ["TCS"]       # the copy there is, at once
    finally:
        db._in_request.reset(token)
    for _ in range(100):
        if not screens._rereading:
            break
        time.sleep(0.02)
    assert reads == ["screens-index"]                                          # read again on its own thread, not the request's
    assert [r["symbol"] for r in screens.load_index("IN")["rows"]] == ["INFY"]
    with screens._mem_lock:                                                    # a job past the ten minutes reads it itself
        screens._mem["IN"] = (time.time() - screens.MEMORY - 5, index)
    assert [r["symbol"] for r in screens.load_index("IN")["rows"]] == ["INFY"] and reads[-1] != "screens-index"


def test_the_52_week_report_is_kept_when_too_big_for_the_cache_and_read_again_behind_a_request(w, monkeypatch):
    official_close._mem.clear()
    official_close.save_ranges("2026-12-15", {"TCS": [1.0, "2026-01-01", 0.5, "2026-06-01"]})
    official_close._mem.pop(("w52",))                                          # as when the report is too big to keep there
    reads, real = [], db.get_setting
    monkeypatch.setattr(db, "get_setting", lambda k: (reads.append(k) if k == official_close.RANGE_KEY else None) or real(k))
    token = db._in_request.set(True)
    try:
        assert official_close.ranges()["rows"]["TCS"][0] == 1.0
        assert reads == []                                                     # one copy kept, not read and parsed on every page
        official_close._w52["until"] = 0                                       # its ten minutes over
        assert official_close.ranges()["rows"]["TCS"][0] == 1.0               # the copy there is, at once
    finally:
        db._in_request.reset(token)
    for th in threading.enumerate():
        if th.name == "w52":
            th.join(5)
    assert reads == [official_close.RANGE_KEY]
    official_close._mem.clear()                                                # a cleared cache: read again at once
    db.set_setting(official_close.RANGE_KEY, json.dumps({"day": "2026-12-16", "rows": {"TCS": [2.0, "2026-01-01", 0.5, "2026-06-01"]}}))
    token = db._in_request.set(True)
    try:
        assert official_close.ranges()["rows"]["TCS"][0] == 2.0
    finally:
        db._in_request.reset(token)


def test_the_theme_links_an_hour_old_are_served_and_worked_out_again_behind_a_request(w, monkeypatch):
    public_themes._THEMES_OF["IN"] = (time.time() - public_themes.THEMES_OF_FOR - 5, {"TCS": [("/themes/in/it", "IT", "Services")]})
    done = threading.Event()
    monkeypatch.setattr(public_themes, "entries", lambda region=None: done.set() or [])
    token = db._in_request.set(True)
    try:
        assert public_themes.themes_of("IN") == {"TCS": [("/themes/in/it", "IT", "Services")]}
    finally:
        db._in_request.reset(token)
    assert done.wait(5)
    for _ in range(100):
        if public_themes._THEMES_OF["IN"][1] == {}:
            break
        time.sleep(0.02)
    assert public_themes.themes_of("IN") == {}


# ---------- 3. the same answers, worked out once ----------
def test_an_index_rows_value_check_is_cap_problems(w):
    rng = random.Random(7)
    for _ in range(3000):
        region = rng.choice(["IN", "US"])
        r = {"symbol": "X", "market_cap": rng.choice([None, -1.0, 0.0, rng.uniform(1, 2e7), "12.5", "x"]),
             "price": rng.choice([None, 0.0, -3.0, rng.uniform(0.001, 5000), "7"])}
        cap = stock_pages._num(r.get("market_cap"))
        want = None if cap is None or cap <= 0 or stock_pages.cap_problem({"region": region, "market_cap": cap, "price": r.get("price")}) else cap
        assert stock_pages._row_cap(region, r) == want, (region, r)


def _rows(n, newest="2026-12-15"):
    rng = random.Random(11)
    days = [newest, "2026-12-14", "2026-12-01", "2026-11-20", None]
    return [{"symbol": f"S{i:03d}", "name": f"Company {i}", "market_cap": rng.uniform(1, 5e5), "price": 100.0, "cap_checked": True,
             "industry": rng.choice(["Hospital", "Banks", "IT Services", "Cement"]), "sector": rng.choice(["Health Care", "Financials", "Tech"]),
             "price_at": rng.choice(days)} for i in range(n)]


@pytest.mark.parametrize("region", ["IN", "US"])
def test_the_peer_lists_are_the_same_as_worked_out_page_by_page(w, monkeypatch, region):
    rows = _rows(400)
    rows[5]["price_at"] = "2026-12-16"                                         # one company alone at the newest close
    monkeypatch.setattr(stock_pages, "_index_rows", lambda r: rows)
    cos = {r["symbol"]: {"name": r["name"]} for r in rows}
    monkeypatch.setattr(stock_pages, "companies", lambda r, _c=cos: _c)
    stock_pages._SIZED.clear(), stock_pages._VIEWS.clear()
    for r in rows[:60]:
        ind = [r["sector"], r["industry"]]
        fast = stock_pages.peer_sections(region, r["symbol"], ind)
        with monkeypatch.context() as m:                                       # page by page, as before
            m.setattr(stock_pages, "_fresh_without", lambda view, symbol: None)
            slow = stock_pages.peer_sections(region, r["symbol"], ind)
        assert fast == slow, r["symbol"]
        f = {"industry": ind, "market_cap": r["market_cap"], "price": 100.0, "price_at": "2026-12-15", "region": region}
        rank = stock_pages.industry_rank(region, r["symbol"], f)
        fresh = stock_pages._fresh_rows(stock_pages._sized(region))
        same = [x for x in fresh if str(x.get("industry") or "").lower() == r["industry"].lower()]
        place = next((i + 1 for i, x in enumerate(same) if x["symbol"] == r["symbol"]), None)
        say = stock_pages.plain_industry if region == "US" else str
        want = None if stock_pages.cap_text(f) == "–" or place is None or len(same) < stock_pages.RANK_MIN else (place, len(same), say(r["industry"]))
        assert rank == want, r["symbol"]
    assert any(stock_pages.industry_rank(region, r["symbol"], {"industry": [r["sector"], r["industry"]], "market_cap": r["market_cap"],
                                                                "price": 100.0, "price_at": "2026-12-15", "region": region}) for r in rows[:60])


# ---------- 4. the company sitemaps lead with the pages with full figures ----------
def _page_like(base: dict, sym: str, cap, years=("Mar 2024", "Mar 2025", "Mar 2026"), **kw) -> dict:
    ys = [{**(base["years"][-1]), "year": y} for y in years]
    return {**base, "symbol": sym, "name": f"{sym.title()} Ltd", "market_cap": cap, "years": ys, **kw}


def _sitemap_world(c):
    import xml.etree.ElementTree as ET
    assert c.get("/stocks/in/RELIANCE").status_code == 200
    base = json.loads(db.get_setting("stocks:page:IN:RELIANCE"))["facts"]
    pages = {"ADANIENT": _page_like(base, "ADANIENT", 300_000.0),            # full figures, the larger
             "ALKEM": _page_like(base, "ALKEM", 60_000.0),                   # full figures, the smaller
             "AMBER": _page_like(base, "AMBER", 9_000.0, years=("Mar 2026",)),   # one year only: listed, not among the full ones
             "ANANTRAJ": _page_like(base, "ANANTRAJ", 5_000.0, price=None)}  # no price: noindex, never listed
    for sym, f in pages.items():
        db.set_setting(f"stocks:page:IN:{sym}", json.dumps({"ts": time.time(), "facts": f}))
    screens.build_index("IN")
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    root = ET.fromstring(stock_pages.sitemap("stocks-in-1"))
    return [(u.find(ns + "loc").text.rsplit("/", 1)[1], (u.find(ns + "lastmod").text if u.find(ns + "lastmod") is not None else None)) for u in root]


def test_a_page_with_full_figures_is_told_from_a_thin_one(w):
    c = w["client"]
    _sitemap_world(c)
    got = {s: stock_pages.full_figures(json.loads(db.get_setting(f"stocks:page:IN:{s}"))["facts"])
           for s in ("ADANIENT", "ALKEM", "AMBER", "ANANTRAJ", "RELIANCE")}
    # RELIANCE's own table ends Mar 2025 beside an Oct 2026 price in the test world: its key figures are n/a (figures_stale)
    assert got == {"ADANIENT": True, "ALKEM": True, "AMBER": False, "ANANTRAJ": False, "RELIANCE": False}
    base = json.loads(db.get_setting("stocks:page:IN:ADANIENT"))["facts"]
    assert not stock_pages.full_figures({**base, "type_unread": True})        # not listable at all
    assert not stock_pages.full_figures({**base, "market_cap": 9e9})           # a value no company has: no value shown
    assert not stock_pages.full_figures(None)


def test_the_company_sitemap_leads_with_full_pages_by_value_and_leaves_out_noindex_ones(w):
    c = w["client"]
    listed = _sitemap_world(c)
    syms = [s for s, _ in listed]
    assert syms[:2] == ["ADANIENT", "ALKEM"]                                   # full figures, the largest first
    assert "AMBER" in syms and "RELIANCE" in syms and "ANANTRAJ" not in syms   # listed after them; a noindex page never
    rest = syms[2:]
    assert rest == sorted(rest)                                                # every other listable page A to Z, as before
    built = json.loads(db.get_setting(stock_pages.BUILT_KEY + "IN"))
    assert built["full"] == ["ADANIENT", "ALKEM"]
    days = stock_pages.content_days("IN")
    assert all(d == days[s] for s, d in listed)                                # each the day its reported content last changed
    assert 'content="noindex,follow"' in c.get("/stocks/in/ANANTRAJ").text      # what the sitemap leaves out is what the page says


def test_the_index_names_only_the_company_files_the_listable_pages_fill(w, monkeypatch):
    import re
    c = w["client"]
    listed = _sitemap_world(c)
    monkeypatch.setattr(stock_pages, "CHUNK", 2)
    names = re.findall(r"/sitemaps/(stocks-in-\d+)\.xml", stock_pages.sitemap_index())
    assert len(names) == -(-len(listed) // 2)                                  # not one a listed company (200 of them here)
    first = stock_pages.sitemap("stocks-in-1")
    assert "/stocks/in/ADANIENT" in first and "/stocks/in/ALKEM" in first      # the strongest pages in the first file
    past = stock_pages.sitemap(f"stocks-in-{len(names) + 1}")                  # within the companies' count: an empty file, not a 404
    assert past is not None and "<url>" not in past
    assert stock_pages.sitemap("stocks-in-101") is None                        # beyond it: none, as before
    plain = re.findall(r"/sitemaps/(stocks-in-\d+)\.xml", stock_pages.sitemap_index(dated=False))
    assert len(plain) == 100                                                   # the quick stand-in counts the companies, as before


# ---------- 5. links between themes, companies and their peers ----------
def _co(t, name):
    return {"ticker": t, "name": name, "what": "makes it", "verified": True}


def _theme(sector, layers):
    return {"sector": sector, "generated_at": 5, "ai": None, "placements": {"checked": True}, "summary": f"Companies in {sector.lower()}.",
            "value_chain": [{"layer": n, "companies": [_co(t, f"{t.title()} Ltd") for t in ts]} for n, ts in layers], "sub_themes": []}


@pytest.fixture
def themes(w):
    from app import computed
    from app.intel import theme_library
    computed.reset_for_tests()
    theme_library._refreshing.clear()
    keep = lambda q, p: theme_library.keep("IN", q, json.loads(json.dumps(p)))      # noqa: E731
    assert keep("defence", _theme("Defence", [("Shipyards", ["BDL", "BEML", "BEL", "RELIANCE"]),
                                              ("Electronics", ["BHARATFORG", "BOSCHLTD", "ASTRAMICRO", "APLAPOLLO"])]))
    assert keep("shipbuilding", _theme("Shipbuilding", [("Yards", ["BDL", "BEML", "BEL", "RELIANCE"]), ("Steel", ["APLAPOLLO", "ADANIENT", "AMBUJACEM",
                                                                                                       "ASHOKLEY", "ALKEM"])]))
    assert keep("cement", _theme("Cement", [("Makers", ["AMBUJACEM", "ACC", "BIRLACORP", "DALBHARAT"]), ("Inputs", ["AARTIIND", "ADANIPOWER",
                                                                                                                 "ADANIGREEN", "ANANTRAJ"])]))
    public_themes._THEMES_OF.clear()
    return w


def test_a_theme_page_links_the_theme_pages_that_share_its_companies(themes):
    c = themes["client"]
    t = c.get("/themes/in/defence").text
    related = t.split("data-related>", 1)[1].split("</section>", 1)[0]
    assert '<a href="/themes/in/shipbuilding">Shipbuilding <span class="muted small">(5 shared)</span></a>' in related
    assert "/themes/in/cement" not in related and "/themes/in/defence" not in related       # nothing shared; never itself
    assert t.count("<table") == len(__import__("re").findall(r"data-layer>", t))                # no layout of its own: links only
    assert '<a href="/stocks/in/BDL">' in t                                                    # members link to their company pages
    s = c.get("/themes/in/shipbuilding").text
    assert '<a href="/themes/in/defence">Defence' in s and '<a href="/themes/in/cement">Cement' in s    # Ambuja in both
    s_rel = s.split("data-related>", 1)[1]
    assert s_rel.index("/themes/in/defence") < s_rel.index("/themes/in/cement")               # most shared first


def test_a_company_page_links_its_themes_and_its_industry_peers(themes, monkeypatch):
    c = themes["client"]
    index = {"region": "IN", "at": "2026-12-15T06:00:00+00:00", "rows": [
        {"symbol": s, "name": f"{s.title()} Ltd", "market_cap": cap, "price": 100.0, "price_at": "2026-10-27", "industry": "Refineries",
         "sector": "Oil & Gas"} for s, cap in (("RELIANCE", 5_000.0), ("BEL", 300_000.0), ("BEML", 15_000.0), ("ASTRAMICRO", 8_000.0))]}
    with screens._mem_lock:
        screens._mem["IN"] = (time.time(), index)
        screens._changed("IN")
    monkeypatch.setattr(stock_pages, "_dedupe", lambda parts: ["Oil & Gas", "Refineries"])     # the test world's RELIANCE in that industry
    t = c.get("/stocks/in/RELIANCE").text
    nav = t.split('aria-label="Themes that list this company"', 1)[1].split("</nav>", 1)[0]
    assert '<a href="/themes/in/defence">Defence: Shipyards</a>' in nav and '<a href="/themes/in/shipbuilding">Shipbuilding: Yards</a>' in nav
    # its industry's companies by value (a company of Reliance's size: those of its own size under "Same industry", the rest of its
    # sector after them), each a plain link to its page
    peers = t.split("<h2>Same industry</h2>", 1)[1].split("<h2>Themes</h2>", 1)[0]
    links = __import__("re").findall(r'<div class="links">(.*?)</div>', peers)
    assert __import__("re").findall(r'<a href="/stocks/in/([A-Z]+)">', "".join(links)) == ["BEL", "BEML", "ASTRAMICRO"]
