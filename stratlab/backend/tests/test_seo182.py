"""seo182: two follow-ups of seo172.

1. An investor person page (/investors/in/<slug>) read the whole holders' index again (20.8 MB live, larger than its cache keeps: about
   19 s a page). The list of people now keeps each person's companies (a few thousand symbols at most) and their page reads only those, the
   same lines as before; a list older than its ten minutes answers while one thread works it out again behind it.
2. stock_pages._sized raised "bad operand type for unary -: 'NoneType'" (a 500 on a company page, 14 Dec) when a row's market value was
   gone by the time the list was sorted (the price job changes index rows in place). A row is ordered by the value it was checked with and a
   row with no value now is left out of the list by size."""
import gc
import json
import threading
import time
import tracemalloc

import pytest

from app import investors, shareholders, stock_pages


# ---------- 1. investor pages read their own companies ----------
def _co(names, filed, n=0):
    rows = lambda pct: [[x, "Individual", "public", 100 + n, pct] for x in names]          # noqa: E731
    return {"name": f"Company {n}", "q": {"2026-03-31": {"rows": rows(1.2), "filed": "2026-04-20"},
                                         "2026-06-30": {"rows": rows(1.5), "filed": filed},
                                         "2026-09-30": {"rows": rows(1.8), "filed": filed}}}


@pytest.fixture
def store(monkeypatch):
    stored = {f"{shareholders.KEY}A": _co(["Ashish Kacholia", "Vijay Kedia"], "2026-10-20", 1),
              f"{shareholders.KEY}B": _co(["Ashish Kacholia"], "2026-10-21", 2),
              f"{shareholders.KEY}C": _co(["Vijay Kedia", "Ashish R Kacholia"], "2026-10-22", 3),
              f"{shareholders.KEY}D": _co(["Someone Else"], "2026-10-23", 4),
              f"{shareholders.KEY}E": _co(["Vijay Kedia"], "2026-10-24", 5)}
    # Ashish Kacholia dropped out of E's latest quarter: still on his page as "no longer above 1%"
    stored[f"{shareholders.KEY}E"]["q"]["2026-06-30"]["rows"].append(["Ashish Kacholia", "Individual", "public", 90, 1.1])
    reads = {"all": 0, "one": []}

    def every(prefix):
        reads["all"] += 1
        return sorted((k, json.dumps(v)) for k, v in stored.items() if k.startswith(prefix))

    def one(key):
        if key.startswith(shareholders.KEY):
            reads["one"].append(key)
        return json.dumps(stored[key]) if key in stored else None
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix", every)
    monkeypatch.setattr(shareholders.db, "get_setting", one)
    monkeypatch.setattr(shareholders._cache, "set", lambda *a, **k: None)          # live: the index is larger than the cache keeps
    shareholders.forget()
    investors.forget()
    yield {"stored": stored, "reads": reads}
    shareholders.forget()
    investors.forget()


def test_a_person_page_reads_only_their_companies_and_shows_the_same_lines(store):
    reads = store["reads"]
    by = {p["name"]: p for p in investors.people()}
    assert reads["all"] == 1
    ashish = by["Ashish Kacholia"]
    got = investors.holdings_of(ashish)
    assert reads["all"] == 1, "a person page read the whole holders' index again"
    assert sorted(k[len(shareholders.KEY):] for k in reads["one"]) == ["A", "B", "C", "E"]     # his four companies, not D
    whole = shareholders.holdings(ashish["keys"])                                       # the lines as the whole index gives them
    assert reads["all"] == 2
    line = lambda r: (r["symbol"], r["pct"], r["prev_pct"], r["change"], r["shares"], r["names"])          # noqa: E731
    assert sorted(map(line, got["rows"])) == sorted(map(line, whole["rows"]))
    assert got["held"] == 3 and got["exited"] == 1 and {r["symbol"] for r in got["rows"]} == {"A", "B", "C", "E"}
    n = len(reads["one"])
    investors.holdings_of(by["Vijay Kedia"])
    assert reads["all"] == 2 and sorted(k[len(shareholders.KEY):] for k in reads["one"][n:]) == ["A", "C", "E"]


def test_a_person_the_list_has_no_companies_for_reads_the_whole_index(store):
    investors.people()
    person = {"slug": "nobody-listed", "name": "Vijay Kedia", "keys": ["vijay kedia"]}
    got = investors.holdings_of(person)
    assert store["reads"]["all"] == 2 and {r["symbol"] for r in got["rows"]} == {"A", "C", "E"}


def test_a_failed_read_of_one_company_falls_back_to_the_whole_index(store, monkeypatch):
    ashish = {p["name"]: p for p in investors.people()}["Ashish Kacholia"]

    def down(key):
        raise RuntimeError("storage down")
    monkeypatch.setattr(shareholders.db, "get_setting", down)
    got = investors.holdings_of(ashish)
    assert store["reads"]["all"] == 2 and got["held"] == 3


def test_an_old_list_answers_at_once_and_is_worked_out_again_behind_it(store):
    first = investors.people()
    with investors._lock:
        at, rows = investors._memo["list"]
        investors._memo["list"] = (at - investors.FOR - 1, rows)
    t0 = time.perf_counter()
    again = investors.people()
    assert again is rows and time.perf_counter() - t0 < 0.5
    with investors._working:                    # the working out behind it has finished
        pass
    with investors._lock:
        new_at, new_rows = investors._memo["list"]
    assert new_at > at and new_rows is not rows and [r["slug"] for r in new_rows] == [r["slug"] for r in first]
    assert store["reads"]["all"] == 2
    with investors._lock:                       # older than STALE: worked out in the ask, as before
        investors._memo["list"] = (time.time() - investors.STALE - 1, new_rows)
    assert investors.people() is not new_rows and store["reads"]["all"] == 3


def test_the_companies_kept_per_person_are_small(monkeypatch):
    """The live list: 50 people, each named in up to a few hundred companies. What the slices add, measured with tracemalloc."""
    stored = {}
    people = [f"Person{i} Middle Surname{i}" for i in range(60)]
    for n in range(1200):
        names = [people[(n * 7 + j) % 60] for j in range(3)]
        stored[f"{shareholders.KEY}SYM{n:05d}"] = _co(names, "2026-10-20", n)
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix",
                        lambda p: sorted((k, json.dumps(v)) for k, v in stored.items() if k.startswith(p)))
    monkeypatch.setattr(shareholders._cache, "set", lambda *a, **k: None)
    shareholders.forget()
    investors.forget()
    try:
        rows = investors.people()
        assert len(rows) == investors.TOP
        with investors._lock:
            slices = investors._memo["slices"]
        assert set(slices) == {r["slug"] for r in rows} and sum(len(v[1]) for v in slices.values()) >= 2500
        gc.collect()
        tracemalloc.start()
        try:
            base = tracemalloc.get_traced_memory()[0]
            copy = {slug: (tuple(keys), frozenset(s.encode().decode() for s in cos)) for slug, (keys, cos) in slices.items()}  # own strings
            held = tracemalloc.get_traced_memory()[0] - base
        finally:
            tracemalloc.stop()
        assert copy == slices
        print(f"seo182 slices: {len(slices)} people, {sum(len(v[1]) for v in slices.values())} company links, {held / 1024:.0f} KB")
        assert held < 512 * 1024, held
    finally:
        shareholders.forget()
        investors.forget()


def test_the_page_answers_through_the_app(store):
    from fastapi.testclient import TestClient
    from app import main
    c = TestClient(main.app)
    r = c.get("/investors/in/ashish-kacholia")
    assert r.status_code == 200 and "Company 1" in r.text and "No longer above 1%" in r.text
    assert store["reads"]["all"] == 1


# ---------- 2. a market value gone while the list by size is worked out ----------
def _sized_world(monkeypatch, region="IN"):
    rows = [{"symbol": s, "name": f"{s} Ltd", "market_cap": cap, "price": 100.0, "cap_checked": True, "industry": "Cement",
             "sector": "Materials", "price_at": "2026-12-15"} for s, cap in (("A", 9000.0), ("B", 50000.0), ("C", 2000.0), ("D", None))]
    monkeypatch.setattr(stock_pages, "_index_rows", lambda r: rows)
    cos = {r["symbol"]: {"name": r["name"]} for r in rows}
    monkeypatch.setattr(stock_pages, "companies", lambda r, _c=cos: _c)
    stock_pages._SIZED.clear(), stock_pages._VIEWS.clear()
    return rows


@pytest.mark.parametrize("region", ["IN", "US"])
def test_a_market_value_gone_after_its_check_is_no_type_error(monkeypatch, region):
    rows = _sized_world(monkeypatch, region)
    checked = stock_pages._row_cap

    def check_then_moved(reg, r):
        cap = checked(reg, r)
        if r.get("symbol") == "B":           # the price job moves B's page to a close with no market value, in place, right after its check
            r.update({"market_cap": None})
        return cap
    monkeypatch.setattr(stock_pages, "_row_cap", check_then_moved)
    try:
        got = stock_pages._sized(region)
    finally:
        stock_pages._SIZED.clear(), stock_pages._VIEWS.clear()
    assert [r["symbol"] for r in got] == ["A", "C"]          # largest first; B (no value now) and D (none ever) left out, never guessed
    assert rows[1]["market_cap"] is None


def test_a_company_with_no_market_value_has_no_place_by_size(monkeypatch):
    _sized_world(monkeypatch)
    try:
        assert [r["symbol"] for r in stock_pages._sized("IN")] == ["B", "A", "C"]
        f = {"industry": ["Materials", "Cement"], "market_cap": None, "price": 100.0, "price_at": "2026-12-15", "region": "IN"}
        assert stock_pages.industry_rank("IN", "D", f) is None                    # no "3rd of 3 by market value" for a company with none
        sections = stock_pages.peer_sections("IN", "D", ["Materials", "Cement"])
        assert sections and [s for s, _ in sections[0]["rows"]] == ["B", "A", "C"] and "by market value" in sections[0]["caption"]
        table = stock_pages._peer_table({"market_cap": None, "region": "IN", "name": "D Ltd"}, "IN", "D", sections[0])
        assert "D Ltd" not in table                      # the company with no value isn't set in the table by size
    finally:
        stock_pages._SIZED.clear(), stock_pages._VIEWS.clear()


def test_the_list_by_size_is_safe_while_the_price_job_changes_rows(monkeypatch):
    rows = _sized_world(monkeypatch)
    rows += [{"symbol": f"X{i}", "name": f"X{i}", "market_cap": float(i + 1), "price": 100.0, "industry": "Cement", "price_at": "2026-12-15"}
             for i in range(3000)]
    cos = {r["symbol"]: {"name": r["name"]} for r in rows}
    monkeypatch.setattr(stock_pages, "companies", lambda r, _c=cos: _c)
    stop, errors = threading.Event(), []

    def price_job():
        i = 0
        while not stop.is_set():
            r = rows[4 + i % 3000]
            r["market_cap"] = None if r["market_cap"] else float(i % 3000 + 1)
            i += 1

    t = threading.Thread(target=price_job, daemon=True)
    t.start()
    try:
        for _ in range(30):
            stock_pages._SIZED.clear()
            try:
                got = stock_pages._sized("IN")
            except TypeError as e:
                errors.append(e)
                continue
            caps = [stock_pages._num(r.get("market_cap")) for r in got]
            assert all(c is None or c > 0 for c in caps)
    finally:
        stop.set()
        t.join()
        stock_pages._SIZED.clear(), stock_pages._VIEWS.clear()
    assert not errors


def test_a_first_holder_opened_reads_the_index_once_and_a_failed_read_is_not_kept(store, monkeypatch):
    # Release 244: with nothing in memory, the read that works the names out also answers the holder (it was read twice)
    got = shareholders.holdings(["vijay kedia"])
    assert store["reads"]["all"] == 1 and {r["symbol"] for r in got["rows"]} == {"A", "C", "E"}
    kept = {}
    monkeypatch.setattr(shareholders._cache, "set", lambda k, v, *a, **kw: kept.__setitem__(k, v))
    whole = shareholders.db.all_settings_with_prefix

    def down(prefix):
        raise RuntimeError("storage down")
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix", down)
    shareholders._all_keys()
    assert shareholders.popular() == [] and "keys" not in kept and "popular" not in kept
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix", whole)
    assert "VIJAY KEDIA" in shareholders._all_keys() and "keys" in kept
