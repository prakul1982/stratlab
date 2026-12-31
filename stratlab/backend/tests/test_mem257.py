"""mem257: what the caches keep is packed, bounded and counted, and every answer is what it was.

- a long page or data answer is kept deflated and comes back equal, a new copy each time; the last good answer shares it;
- the newest candles of each company, the US charts and the sector charts are kept by column, within a limit in bytes;
- every long-lived client checks against one set of certificates;
- a name one typo away is found among the words of its first letter, as the larger index found it;
- the funds' cost history is kept as text and read out a scheme at a time;
- the price pass does not read again a page that needed nothing at this close;
- the sizes line names the stores inside an object of an object."""
import json
import random
import threading
import time
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from app import http_retry, kept_texts, memguard, money_mf_ter, name_search, rotation, shareholders, stock_pages
from app.columns import Columns
from app.intel import net
from app.intel.net import Packed, Source, TTLCache
from app.kite_service import KiteService


def _bars(n: int, seed: int = 1) -> list[dict]:
    r = random.Random(seed)
    t0 = datetime(2024, 1, 1)
    return [{"t": (t0 + timedelta(days=i)).isoformat(), "o": r.random() * 900, "h": r.random() * 900, "l": r.random() * 900, "c": r.random() * 900,
             "v": r.randrange(10 ** 7)} for i in range(n)]


# ---------- packed values ----------
@pytest.mark.parametrize("made,want", [
    (lambda: Packed.text("₹ crore 😀 \ud800 " * 4000), "₹ crore 😀 \ud800 " * 4000),
    (lambda: Packed.json(json.dumps({"a": [1, 2.5, None, "é"] * 3000}).encode()), {"a": [1, 2.5, None, "é"] * 3000}),
    (lambda: Packed.value({"d": date(2026, 12, 31), "rows": [(1, "x")] * 3000}), {"d": date(2026, 12, 31), "rows": [(1, "x")] * 3000})])
def test_a_packed_value_comes_back_equal_and_new_each_time(made, want):
    p = made()
    assert p.open() == want and p.open() is not p.open()
    assert p.held() < net.approx_size(want) / 5


def test_a_cache_that_packs_gives_long_texts_back_and_counts_what_it_holds():
    c, page = TTLCache(packs=True), "<td>1,234.50</td>" * 5000
    c.set("page", page, 60)
    c.set("short", "x" * 100, 60)
    assert c.get("page") == page and c.get("short") == "x" * 100
    assert c.bytes < len(page) / 5


def test_a_source_keeps_one_packed_copy_for_now_and_for_when_the_source_is_down():
    calls = []

    def answer(req):
        calls.append(1)
        return httpx.Response(200, json={"rows": [{"k": i, "v": "text"} for i in range(3000)]}) if len(calls) == 1 else httpx.Response(503)
    s = Source("https://x.test", transport=httpx.MockTransport(answer))
    first = s.fetch("/a", ttl=600)
    first["rows"].clear()                                       # a caller that changes its answer changes only its own
    again = s.fetch("/a", ttl=600)
    assert len(again["rows"]) == 3000 and len(calls) == 1
    held = [v[1] for c in (s.cache, s.stale) for v in c._d.values()]
    assert held and all(isinstance(v, Packed) for v in held) and len({id(v) for v in held}) == 1


# ---------- candles ----------
def test_the_newest_candles_of_every_company_stay_within_their_limit():
    k = KiteService()
    for token in range(2500):
        k._with_tail(token, "1d", _bars(60, token), note=True)
    assert len(k._tails._d) <= 2000 and k._tails.bytes <= k._tails.max_bytes and k._tails in net.caches()
    bars = _bars(60, 2499)
    older = bars[:-3]
    assert k._with_tail(2499, "1d", older) == bars               # an answer that ends early still ends on the newest day seen
    assert len(older) == 57


def test_a_sector_chart_is_kept_by_column_and_given_as_it_was():
    bars, asked = _bars(500), []

    class P:
        def history(self, inst, tf, days):
            asked.append(inst)
            return [dict(b) for b in bars]

    class R:
        def resolve(self, iid):
            return P(), iid
    rotation._cache.clear()
    load = rotation.load_daily(R())
    try:
        first, second = load("mem257", 700), load("mem257", 700)
        assert first == second == bars and isinstance(second, list) and asked == ["mem257"]
        assert isinstance(rotation._cache.get(("mem257", 700)), Columns)
    finally:
        rotation._cache.clear()


def test_lists_with_the_same_days_hold_the_days_once():
    a, b = Columns(_bars(300, 1)), Columns(_bars(300, 2))
    assert a.column("t") is b.column("t") and list(a) == _bars(300, 1) and list(b) == _bars(300, 2)


# ---------- one set of certificates ----------
def test_every_long_lived_client_checks_against_the_same_certificates():
    import ssl
    ctx = http_retry.ssl_context()
    assert ctx is http_retry.ssl_context() and ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname
    a, b = http_retry.real_transport(), http_retry.real_transport()
    assert a is not b and a.inner._pool._ssl_context is b.inner._pool._ssl_context is ctx


# ---------- names ----------
def test_a_word_one_typo_away_is_found_as_before():
    r = random.Random(5)
    words = {"".join(r.choice("abcde") for _ in range(r.randrange(3, 9))) for _ in range(1500)}
    ix = name_search.NameIndex([{"symbol": f"S{i}", "name": w} for i, w in enumerate(sorted(words))])

    def slow(w):                                                 # the rule itself, over every word
        return {c for c in ix._vocab if len(c) >= 4 and c[0] == w[0] and (len(w) > 4 or len(c) == 4) and name_search._osa1(w, c)}
    asked = [w[:i] + "e" + w[i + 1:] for w in list(words)[:300] if len(w) >= 4 for i in (1, len(w) - 1)]
    assert any(slow(w) for w in asked)
    assert all(ix._close_words(w) == slow(w) for w in asked)


# ---------- the funds' costs ----------
def test_a_schemes_cost_history_is_kept_as_its_text_and_stored_as_before():
    h = {"A ₹ Fund": {"t": [["2026-01-01", 1.9, 0.5]], "c": [["2026-01-01", "Equity"]]}, "B Fund": {"t": [], "c": []}}
    kept = money_mf_ter._Hist(h)
    assert kept.stored() == json.dumps(h, separators=(",", ":")) and kept.get("A ₹ Fund") == h["A ₹ Fund"]
    assert kept.get("C") is None and "B Fund" in kept and len(kept) == 2


# ---------- the price pass ----------
def _pass(monkeypatch, official=None):
    now = datetime(2026, 10, 9, 0, 30, tzinfo=timezone.utc)
    day = stock_pages.last_close("US", now)[0].isoformat()
    texts = kept_texts.Texts()

    def page(sym, at, **more):
        texts[f"stocks:page:US:{sym}"] = json.dumps({"ts": 1, "facts": {"symbol": sym, "price": 5.0, "price_at": at, "market_cap": 10.0, "pad": "x" * 400}, **more})
    for i in range(20):
        page(f"DONE{i}", "2026-10-07", price_ts=now.timestamp())
    page("LATE", "2026-10-06")
    read = []
    monkeypatch.setattr(stock_pages.db, "all_settings_with_prefix", lambda p, page=1000: texts.pairs(p))
    monkeypatch.setattr(stock_pages.db, "json_value", lambda raw, d: read.append(json.loads(raw)["facts"]["symbol"]) or json.loads(raw))
    monkeypatch.setattr(stock_pages, "_put", lambda k, v: texts.__setitem__(k, json.dumps(v)))
    pages = stock_pages.Pages(lambda r, c: None)
    return now, day, page, read, lambda: pages.refresh_prices("US", lambda r, s: [], gap=0, now=now)


def test_a_page_that_needed_nothing_at_this_close_is_not_read_again_until_it_changes(monkeypatch):
    now, day, page, read, go = _pass(monkeypatch)
    first = go()
    assert len(set(read)) == 21
    read.clear()
    second = go()
    assert {"LATE"} == set(read) and {k: first[k] for k in ("refreshed", "left")} == {k: second[k] for k in ("refreshed", "left")}
    read.clear()
    page("DONE3", "2026-10-06")                                  # built again since, a close behind: due like any other
    go()
    assert {"LATE", "DONE3"} == set(read)


# ---------- the budget and the log ----------
def test_the_caches_budget_and_the_line_past_it():
    assert memguard.CACHE_BUDGET == net.BUDGET == 128 * 1024 * 1024
    assert memguard.SOFT_MB + memguard.GROWN_MB < memguard.DANGER_MB and memguard.SOFT_MB < memguard.HELD_MB


def test_the_sizes_line_names_the_store_inside_an_objects_object(monkeypatch):
    from app.intel import routes, yahoo
    y = yahoo.Yahoo()
    y._recent.set(("MEM257", "1d"), (time.time(), 9, {"candles": Columns(_bars(200))}), 60)

    class Hub:
        def __init__(self):
            self.yahoo = y
    Hub.__module__ = "app.intel.routes"
    monkeypatch.setattr(routes, "hub", Hub())
    assert any(n.endswith("hub.yahoo._recent") for n, _, _ in memguard._stores())


# ---------- a value too big for its cache ----------
def test_a_value_too_big_to_keep_plain_is_kept_packed(capsys):
    c = TTLCache(max_bytes=4 * 1024 * 1024)
    rows = [{"company": f"Company {i}", "day": "2026-12-31", "purpose": "Quarterly results", "n": i} for i in range(20000)]
    assert net.approx_size(rows) > c.max_bytes
    c.set("meetings", rows, 60)
    assert c.get("meetings") == rows and c.bytes < c.max_bytes // 4 and "not kept" not in capsys.readouterr().out
    c.set("noise", [random.Random(i).randbytes(400) for i in range(9000)], 60)              # still too big once packed: refused and said, as before
    assert c.get("noise") is None and "not kept, too big: noise" in capsys.readouterr().out
    c.set("live", [threading.Lock() for _ in range(60000)], 60)                             # nothing pickle can write
    assert c.get("live") is None


def test_the_holders_index_is_read_from_the_database_once_however_large(monkeypatch):
    def co(sym, name, q="2026-09-30"):
        return {"name": sym, "q": {q: {"filed": "2026-10-10", "rows": [[name, "individual", "public", 5, 1.5], *[[f"P{i} {sym}", "x", "promoter", i, 1.0] for i in range(40)]]}}}
    stored = {f"{shareholders.KEY}S{i}": json.dumps(co(f"S{i}", "Asha Rao" if i % 50 == 0 else f"N{i}")) for i in range(1500)}
    reads = []
    monkeypatch.setattr(shareholders.db, "all_settings_with_prefix", lambda p: reads.append(p) or sorted(stored.items()))
    monkeypatch.setattr(shareholders.db, "get_setting", lambda k: stored.get(k))
    monkeypatch.setattr(shareholders.db, "set_setting", lambda k, v: stored.__setitem__(k, v))
    monkeypatch.setattr(shareholders._cache, "max_bytes", 4 * 1024 * 1024)
    shareholders.forget()
    try:
        for _ in range(3):
            assert len(shareholders._index()) == 1500 and len(shareholders.holdings(["Asha Rao"])["rows"]) == 30
        assert dict(shareholders._index().items())["S7"] == shareholders._entry("S7", co("S7", "N7"))
        assert len(reads) == 1 and shareholders._cache.bytes < 1024 * 1024
        # a filing stored since: its company's row is the new one, with no other company read again
        shareholders.store("S7", {"quarter": "2026-12-31", "rec": "1", "filed": "2026-12-31", "url": "u"},
                           {"name": "S7", "holders": [{"name": "Asha Rao", "kind": "individual", "group": "public", "shares": 9, "pct": 2.0}]})
        assert len(shareholders.holdings(["Asha Rao"])["rows"]) == 31 and len(reads) == 1
    finally:
        shareholders.forget()
