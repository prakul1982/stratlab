"""mem253: the server holds less between jobs, and every answer is what it was.

- the stored company pages are kept packed and read back as the same text; a full read takes over what hasn't changed;
- a market's index whose stored text is the same isn't read into new rows, and what was worked out from an index goes when it is replaced;
- the broker's instrument lists are kept by column and answer as the lists of dicts did;
- a page or PDF read into a tree is let go at once, without a collection;
- the whole pass over memory never runs in India's market hours while people are on the site, unless memory is near the danger mark;
- memory held over a mark for an hour is a Problem in Admin;
- the sizes line counts a shared thing once."""
import gc
import io
import json
import random
import threading
import time
import weakref
from datetime import date, datetime, timezone

import pytest

from app import db, html_tree, job_status, job_watch, kept_texts, market_store, memguard, screens, stock_pages
from app.columns import Columns
from app.intel import screener, sec
from app.kite_service import KiteService
from app.options.data import OptionsData
from tests import world
from tests.fake_db import FakeSupabase


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    yield built
    built["close"]()


# ---------- the stored pages, packed ----------
def _page(i: int) -> str:
    r = random.Random(i)
    return json.dumps({"ts": i, "facts": {"name": f"Company {i} ₹ é 😀", "rows": [{"label": f"Row {k}", "values": [round(r.random() * 1e4, 2) for _ in range(12)]}
                                                                                for k in range(40)]}}, ensure_ascii=i % 2 == 0)


def test_packed_texts_read_back_as_they_were_and_take_less():
    t, want = kept_texts.Texts(), {f"stocks:page:IN:S{i:03d}": _page(i) for i in range(80)}
    want |= {"stocks:thin:IN:X": "1", "stocks:odd": "half a pair \ud83d" + "x" * 400, "stocks:none": ""}
    for k, v in want.items():
        t[k] = v
    assert dict(t.items()) == want and len(t) == len(want) and all(t.get(k) == v for k, v in want.items())
    assert t.get("nope") is None and "nope" not in t
    assert t.held() < sum(len(v.encode("utf-8", "replace")) for v in want.values()) / 2


def test_the_rows_under_a_prefix_are_as_they_were_when_asked_for():
    t = kept_texts.Texts()
    for i in range(20):
        t[f"a:{i:02d}"] = _page(i)
    t["b:1"] = "other"
    rows = t.pairs("a:")
    t["a:03"], t["a:99"] = "changed", "new"
    t.pop("a:04")
    assert rows == [(f"a:{i:02d}", _page(i)) for i in range(20)] and rows[4] == ("a:04", _page(4)) and rows[-1][0] == "a:19"
    assert [k for k, _ in t.pairs("a:")] == sorted([f"a:{i:02d}" for i in range(20) if i != 4] + ["a:99"])


def test_a_full_read_takes_over_the_packed_copy_of_a_text_that_has_not_changed(monkeypatch):
    f = FakeSupabase()
    monkeypatch.setattr(db, "_client", f)
    for i in range(30):
        db.set_setting(f"stocks:page:IN:S{i:02d}", _page(i))
    first = db._load_mirror("stocks:", time.monotonic())
    f.table("app_settings").update({"value": _page(77)}).eq("key", "stocks:page:IN:S07").execute()
    again = db._load_mirror("stocks:", time.monotonic())
    assert again is not first and again.get("stocks:page:IN:S07") == _page(77)
    same = [k for k in again if again._d[k] is first._d[k]]
    assert len(same) == 29 and "stocks:page:IN:S07" not in same
    assert db.all_settings_with_prefix("stocks:page:") == [(f"stocks:page:IN:S{i:02d}", _page(77 if i == 7 else i)) for i in range(30)]


def test_the_second_databases_prefix_is_read_a_page_of_rows_at_a_time():
    data = {f"stocks:page:IN:S{i:03d}": str(i) for i in range(23)} | {"stocks_other": "x", "stockz": "y"}
    asked = []

    class S(market_store.Store):
        def __init__(self):
            pass

        def _run(self, sql, args=(), fetch=False):
            like, *after, limit = args
            assert "order by key limit" in sql and like.endswith("%")
            asked.append(limit)
            head = like[:-1].replace("\\", "")
            return [(k, v) for k, v in sorted(data.items()) if k.startswith(head) and (not after or k > after[0])][:limit]
    got = list(S().pages_with_prefix("stocks:", 10))
    assert [len(p) for p in got] == [10, 10, 3] and asked == [10, 10, 10]
    assert [kv for p in got for kv in p] == sorted((k, v) for k, v in data.items() if k.startswith("stocks:"))


# ---------- the market's index and what is worked out from it ----------
def _store_index(prices: dict, at="2026-10-27T06:00:00+00:00"):
    rows = [{"symbol": s, "name": s, "market_cap": 1e5 - i, "price": p, "price_at": "2026-10-27", "industry": "IT", "sector": "Tech", "red_flags": 0, "cap_checked": True}
            for i, (s, p) in enumerate(prices.items())]
    db.set_setting(screens.INDEX_KEY + "IN", json.dumps({"region": "IN", "at": at, "rows": rows}))


@pytest.fixture
def index(w, monkeypatch):
    moves = {"TCS": 1.0}

    def with_moves(region, rows):
        for r in rows:
            r.update(chg_1m=moves.get(r["symbol"]), chg_3m=None, chg_1y=None, vol_x=None)
        return rows
    monkeypatch.setattr(screens, "with_moves", with_moves)
    monkeypatch.setattr(stock_pages, "nse_twins", lambda: {})
    monkeypatch.setattr(stock_pages, "companies", lambda region, _c={"TCS": {}, "INFY": {}, "WIPRO": {}}: _c)
    with screens._mem_lock:
        screens._mem.pop("IN", None)
        screens._changed("IN")
    _store_index({"TCS": 10.0, "INFY": 20.0})
    yield moves
    with screens._mem_lock:
        screens._mem.pop("IN", None)
        screens._changed("IN")


def _plain(got: dict) -> dict:
    return {k: v for k, v in got.items() if k != "_read"}


def test_an_index_stored_as_it_was_is_not_read_into_new_rows(index):
    first = screens._read_index("IN")
    view, version = stock_pages._sized_view("IN"), screens.version("IN")
    again = screens._read_index("IN")
    assert again is first and screens.version("IN") == version and stock_pages._sized_view("IN") is view
    # the same answer as a read from nothing
    was = json.dumps(_plain(first), sort_keys=True, default=str)
    with screens._mem_lock:
        screens._mem.pop("IN")
    assert json.dumps(_plain(screens._read_index("IN")), sort_keys=True, default=str) == was


def test_the_figures_put_in_at_a_read_are_still_read_again(index):
    first = screens._read_index("IN")
    version = screens.version("IN")
    index.update(TCS=2.5)
    again = screens._read_index("IN")
    assert again is first and next(r for r in again["rows"] if r["symbol"] == "TCS")["chg_1m"] == 2.5 and screens.version("IN") > version


def test_a_changed_index_is_read_and_nothing_keeps_the_old_one(index):
    class Rows(list):
        pass
    first = screens._read_index("IN")
    first["rows"] = Rows(first["rows"])                    # (a plain list can't be watched)
    gone = weakref.ref(first["rows"])
    stock_pages._sized_view("IN"), stock_pages.market_newest("IN")
    assert "IN" in stock_pages._VIEWS and "IN" in stock_pages._NEWEST
    _store_index({"TCS": 11.0, "INFY": 20.0, "WIPRO": 30.0})
    del first
    now = screens._read_index("IN")
    gc.collect()
    assert gone() is None and [r["symbol"] for r in now["rows"]] == ["TCS", "INFY", "WIPRO"] and now["rows"][0]["price"] == 11.0
    assert not any("IN" in s for s in (stock_pages._VIEWS, stock_pages._SIZED, stock_pages._NEWEST))
    assert [r["symbol"] for r in stock_pages._sized("IN")] == ["TCS", "INFY", "WIPRO"]


def test_a_view_of_an_index_replaced_while_it_was_made_is_answered_and_not_kept(index, monkeypatch):
    screens._read_index("IN")
    real, once = stock_pages._row_cap, []

    def check(region, r):
        if not once:
            once.append(1)
            screens._changed("IN")
        return real(region, r)
    monkeypatch.setattr(stock_pages, "_row_cap", check)
    assert [r["symbol"] for r in stock_pages._sized("IN")] == ["TCS", "INFY"] and "IN" not in stock_pages._SIZED


# ---------- the broker's lists, by column ----------
def test_columns_give_back_the_rows_as_they_were():
    r = random.Random(1)
    rows = [{"token": i * 7, "symbol": f"S{i}", "name": f"Compañía {i}", "kind": r.choice(["CE", "PE"]), "strike": r.choice([None, 5.0, 5, 0.05]),
             "price": r.random(), "day": date(2026, 1, 1 + i % 28), "fno": i % 2 == 0, "one": 1 if i % 2 else True, "mixed": i if i % 3 else str(i)} for i in range(500)]
    c = Columns.of(rows)
    assert isinstance(c, Columns) and list(c) == rows and [c[i] for i in range(500)] == rows and c[-1] == rows[-1] and c[3:9] == rows[3:9] and c == rows
    assert all([type(v) for v in a.values()] == [type(v) for v in b.values()] for a, b in zip(c, rows))       # 5 and 5.0, 1 and True, told apart
    assert c.where("kind", "CE") == [x for x in rows if x["kind"] == "CE"] and c.where("kind", "FUT") == []
    assert c.find("token", 21) == rows[3] and c.find("token", 22) is None and c.find("symbol", "S42") == rows[42]
    assert list(c.starting("symbol", "S4", ("token",))) == sorted((x for x in rows if x["symbol"].startswith("S4")), key=lambda x: (x["symbol"], x["token"]))
    with pytest.raises(IndexError):
        c[500]
    assert Columns.of([{"a": 1}, {"b": 2}] * 50) == [{"a": 1}, {"b": 2}] * 50              # rows that aren't alike stay a list


def _raw(exch: str) -> list[dict]:
    base = {"NSE": 10 ** 6, "NFO": 2 * 10 ** 6, "BSE": 3 * 10 ** 6, "BFO": 4 * 10 ** 6, "MCX": 5 * 10 ** 6, "CDS": 6 * 10 ** 6}[exch]
    out = []

    def row(sym, name, itype, seg, expiry="", strike=0.0, lot=1):
        out.append({"instrument_token": base + len(out), "exchange_token": str(500000 + len(out)), "tradingsymbol": sym, "name": name, "last_price": 0.0,
                    "expiry": expiry, "strike": strike, "tick_size": 0.05, "lot_size": lot, "instrument_type": itype, "segment": seg, "exchange": exch})
    if exch in ("NSE", "BSE"):
        if exch == "NSE":
            row("NIFTY 50", "NIFTY 50", "EQ", "INDICES")
        for i in range(80 if exch == "NSE" else 120):
            row(f"S{i:03d}", f"MAKER {i} LTD", "EQ", exch)
        return out
    names = {"NFO": ["NIFTY", "S001", "S002"], "BFO": ["SENSEX"], "MCX": ["CRUDEOIL"], "CDS": ["USDINR", "EURUSD"]}[exch]
    for n in names:
        for m in (1, 2):
            d = date(date.today().year + 1, m, 26)
            row(f"{n}{d:%y%b}FUT".upper(), n, "FUT", exch + "-FUT", d, 0.0, 75)
            for k in range(20):
                for t in ("CE", "PE"):
                    row(f"{n}{d:%y%b}{100 + 5 * k}{t}".upper(), n, t, exch + "-OPT", d, 100.0 + 5 * k, 75)
    return out


@pytest.fixture
def kite(monkeypatch):
    k = KiteService()
    k.kite = type("C", (), {"instruments": staticmethod(_raw)})()
    monkeypatch.setattr(k, "_require", lambda: None)
    monkeypatch.setattr(k, "ready", lambda: True)
    monkeypatch.setattr(k, "_throttle", lambda: None)
    return k


def test_the_brokers_list_by_column_answers_as_the_list_of_dicts_did(kite):
    kite._load_instruments()
    rows = list(kite._inst)                              # the list as it was: the exchanges in turn, each in its own order
    fno = [r for r in rows if r["fno"]]
    assert [r["exchange"] for r in rows] == ["NSE"] * 81 + ["NFO"] * len(_raw("NFO")) + ["BSE"] * 40 and len(kite._inst) == len(rows)
    assert isinstance(kite._inst.fno, Columns) and fno[5] == {
        "id": "IN:2000005", "token": 2000005, "symbol": fno[5]["symbol"], "name": "NIFTY", "exchange": "NFO", "type": "CE", "lot": 75, "step": 75,
        "expiry": f"{date.today().year + 1}-01-26", "strike": 110.0, "fno": True, "market": "IN", "currency": "INR", "tz": "Asia/Kolkata"}
    for r in rows:
        assert kite.instrument(r["token"]) == r and kite.kept_instrument(r["token"]) == r
        assert kite.by_symbol(r["symbol"].lower(), r["exchange"]) == r
    assert kite.instrument(9) is None and kite.by_symbol("NOPE", "NFO") is None
    assert kite.derivative_names() == {"NIFTY", "S001", "S002"}
    # what is typed: a contract by its symbol, and the contracts of the stock named, futures first, then by expiry and symbol
    order = lambda r: ({"FUT": 2}.get(r["type"], 3), r["expiry"], r["symbol"])      # noqa: E731
    got = kite.search("S001", True, 200)
    assert got[0]["symbol"] == "S001" and [r["token"] for r in got if r["fno"]] == [r["token"] for r in sorted((r for r in fno if r["name"] == "S001"), key=order)]
    assert not any(r["fno"] for r in kite.search("S001", False, 200))
    assert kite.instruments_of("BSE") == _raw("BSE") and kite.instruments_cached("BSE") == _raw("BSE")


def test_the_option_contracts_by_column_answer_as_the_lists_did(kite):
    by_col, plain = OptionsData(kite), OptionsData(kite)
    by_col._load()
    plain._rows, plain._day = {e: [dict(r) for r in rows] for e, rows in by_col._rows.items()}, by_col._day
    assert isinstance(by_col._rows["NFO"], Columns)
    assert by_col.underlyings() == plain.underlyings() and len(by_col.underlyings()) == 6
    for u in plain.underlyings():
        e, n = u["exchange"], u["name"]
        assert by_col.expiries(e, n) == plain.expiries(e, n) and by_col.spot_key(e, n) == plain.spot_key(e, n)
        for choice in ("current", "next", "month"):
            a, b = by_col.contracts(e, n, choice), plain.contracts(e, n, choice)
            assert (a and vars(a)) == (b and vars(b))


# ---------- a tree let go at once ----------
HTML = "<html><body><h1>Tata</h1><ul id='top-ratios'><li><span class='name'>ROCE</span><span class='value'>12 %</span></li></ul>" + "<p>Some <b>words</b></p>" * 200 + "</body></html>"


def test_a_page_read_is_gone_without_a_collection():
    gc.collect()
    gc.disable()
    try:
        with html_tree.tree(HTML) as soup:
            nodes = [weakref.ref(p) for p in soup.find_all("p")]
            assert soup.h1.get_text() == "Tata"
        del soup
        assert len(nodes) == 200 and not any(n() is not None for n in nodes)
        with pytest.raises(ValueError):
            with html_tree.tree(HTML) as soup:
                node = weakref.ref(soup.p)
                raise ValueError
        del soup
        assert node() is None
    finally:
        gc.enable()


def test_the_readers_give_what_they_gave():
    got = screener.parse(HTML)
    assert got["name"] == "Tata" and got["ratios"] == {"ROCE": "12 %"}
    assert sec.html_text("<style>x{}</style><p>One  two</p>\n\n\n<p>three</p>") == "One two\n\nthree"


def test_a_pdf_read_is_gone_without_a_collection():
    from pypdf import PdfReader, PdfWriter

    from app import concalls, pdf_proc
    out = PdfWriter()
    for _ in range(3):
        out.add_blank_page(200, 200)
    buf = io.BytesIO()
    out.write(buf)
    assert pdf_proc.page_texts(buf.getvalue(), 2) == (["", ""], 3) and concalls.pdf_read(buf.getvalue()) == ("\n\n", [])
    gc.collect()
    gc.disable()
    try:
        with PdfReader(io.BytesIO(buf.getvalue())) as r:
            page = weakref.ref(r.pages[1])
        del r
        assert page() is None
    finally:
        gc.enable()


# ---------- collections ----------
def test_python_collects_by_itself_less_often():
    was = gc.get_threshold()
    try:
        assert memguard.tune_gc() and gc.get_threshold() == memguard.GC_THRESHOLDS and memguard.GC_THRESHOLDS[0] > 700
    finally:
        gc.set_threshold(*was)


@pytest.mark.parametrize("at, open_", [("2026-12-30T03:44", False), ("2026-12-30T03:45", True), ("2026-12-30T09:59", True), ("2026-12-30T10:00", False),
                                       ("2026-12-26T06:00", False), ("2026-12-27T06:00", False)])
def test_indias_market_hours(at, open_):
    assert memguard.market_hours(datetime.fromisoformat(at).replace(tzinfo=timezone.utc)) is open_


def test_the_whole_pass_waits_in_market_hours_while_people_are_on_the_site(monkeypatch):
    m = memguard
    monkeypatch.setattr(m, "_gc_state", {"frozen": True, "deep_at": 0.0, "full_s": 0.0, "slowest_s": 0.0, "deep_s": None})
    now = 10 * m.DEEP_LATEST
    grown = m.SOFT_MB + m.GROWN_MB + 1
    assert grown < m.DANGER_MB
    monkeypatch.setattr(m, "market_hours", lambda at=None: True)
    monkeypatch.setattr(m, "_last_person", [now])
    assert not m.deep_due(now, grown) and not m.deep_due(now, None)              # however long it has waited
    assert m.deep_due(now, m.DANGER_MB) and m.deep_due(m.GROWN_EVERY + 1, max(m.DANGER_MB, grown)) and not m.deep_due(m.GROWN_EVERY - 1, m.DANGER_MB)
    monkeypatch.setattr(m, "_last_person", [now - m.PEOPLE_FOR])
    assert m.deep_due(now, grown)                                               # nobody is on the site
    monkeypatch.setattr(m, "_last_person", [now])
    monkeypatch.setattr(m, "market_hours", lambda at=None: False)
    assert m.deep_due(now, grown)


def test_a_workbooks_formulas_are_let_go_when_no_workbook_is_made(monkeypatch):
    from app import xlsx_book
    monkeypatch.setattr(memguard, "_while_used", {xlsx_book.parse: (0, 0.0)})
    xlsx_book.parse.cache_clear()
    tree = xlsx_book.parse("SUM(A1:A3)*2")
    now = 50_000.0
    assert not memguard.drop_idle(now) and not memguard.drop_idle(now + memguard.IDLE_FOR - 1)
    assert xlsx_book.parse("SUM(A1:A3)*2") is tree and not memguard.drop_idle(now + memguard.IDLE_FOR + 1)       # used since
    assert memguard.drop_idle(now + 3 * memguard.IDLE_FOR) == 1 and xlsx_book.parse.cache_info().currsize == 0
    assert xlsx_book.parse("SUM(A1:A3)*2") == tree


# ---------- memory held over a mark ----------
def test_memory_held_over_the_mark_for_an_hour_is_a_problem_in_admin(monkeypatch, capsys):
    from app import main
    m = memguard
    monkeypatch.setattr(m, "_held", {"since": None, "least": None, "mb": None})
    clock = [10_000.0]
    monkeypatch.setattr(m.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(job_status, "passes", lambda key: {"ok_at": 1.79e9})
    monkeypatch.setattr(job_status, "kept", lambda key, st: st)
    loop = next(x for x in job_watch.LOOPS if x.rows[0] == "memory")

    def look(mb, after=300.0):
        clock[0] += after
        return m.note_held(mb=mb)
    assert look(m.HELD_MB + 50) is None and look(m.HELD_MB + 400, m.HELD_FOR - 1) is None and job_watch.row(loop, main)["state"] == "ok"
    assert look(m.HELD_MB + 100) and look(m.HELD_MB + 100)
    row = job_watch.row(loop, main)
    assert row["state"] == "bad" and "1,300 MB now, never under 1,250 MB" in row["error"] and row["last_run"]
    assert capsys.readouterr().out.count("held more than 1,200 MB") == 1            # said once in the log
    assert look(m.HELD_MB - 1) is None and job_watch.row(loop, main)["state"] == "ok" and "back under 1200 MB" in capsys.readouterr().out
    assert look(m.HELD_MB + 50) is None                                             # a new hour begins


# ---------- the sizes line ----------
def test_a_thing_held_twice_is_counted_once_and_for_what_it_was_made_from(monkeypatch):
    rows = [{"symbol": f"S{i}", "words": f"{i:0400d}", "values": [i * 1.5, i * 2.5]} for i in range(3000)]
    alone = memguard._Scales().weigh(rows) / 1048576
    assert 1.2 < alone < 4
    view = memguard.goes_with("mem253 test", {})
    view["IN"] = (rows, {"all": list(rows), "own": {r["symbol"]: r for r in rows}})
    monkeypatch.setattr(memguard, "_a_mem253_view", view, raising=False)              # first by its name, last by what it is
    monkeypatch.setattr(memguard, "_z_mem253_rows", {"IN": rows}, raising=False)
    got = {n: mb for n, _, mb in memguard.module_sizes(top=10_000)}
    memguard._GOES_WITH.pop("mem253 test")
    assert got["memguard._z_mem253_rows"] == pytest.approx(alone, abs=0.4)
    assert got["memguard._a_mem253_view"] < 0.4


def test_what_an_object_and_an_lru_cache_hold_is_counted_too(monkeypatch, kite):
    from functools import lru_cache

    @lru_cache(maxsize=500)
    def made(i):
        return f"{i:010000d}"
    for i in range(300):
        made(i)
    kite._load_instruments()
    monkeypatch.setattr(memguard, "_mem253_lru", made, raising=False)
    monkeypatch.setattr(memguard, "_mem253_kite", kite, raising=False)
    whole = {}
    got = {n: (c, mb) for n, c, mb in memguard.module_sizes(top=10_000, rest=whole)}
    assert got["memguard._mem253_lru"][0] == 300 and 2.5 < got["memguard._mem253_lru"][1] < 3.5
    assert "memguard._mem253_kite._raw" in got and whole["all_mb"] >= 2.5


def test_an_lru_caches_answers_are_counted_the_same_at_every_length():
    """Fails without the pairs: a sample of questions and answers in one flat list is a fifth to a half off at some lengths (GitHub, 31 Dec: 2.4 MB of 2.9)."""
    from functools import lru_cache
    for n in range(100, 420, 7):
        @lru_cache(maxsize=1000)
        def made(i):
            return f"{i:010000d}"
        for i in range(n):
            made(i)
        assert memguard._Scales().weigh(memguard._kept_by(made)) == pytest.approx(n * 10_049, rel=0.05), n


def test_the_sizes_are_counted_quickly_and_let_the_site_through(monkeypatch):
    big = {i: {"k": i, "rows": [{"a": j * 0.5, "b": str(j)} for j in range(20)]} for i in range(20_000)}
    monkeypatch.setattr(memguard, "_mem253_big", big, raising=False)
    longest, stop = [0.0], threading.Event()

    def beat():
        last = time.perf_counter()
        while not stop.is_set():
            time.sleep(0.001)
            now = time.perf_counter()
            longest[0], last = max(longest[0], now - last), now
    t = threading.Thread(target=beat)
    t.start()
    began = time.perf_counter()
    try:
        got = {n: mb for n, _, mb in memguard.module_sizes(top=10_000)}
    finally:
        stop.set()
        t.join()
    assert got["memguard._mem253_big"] > 60 and time.perf_counter() - began < 10 and longest[0] < 1.5


def test_the_line_says_what_is_in_no_store(monkeypatch, capsys):
    monkeypatch.setattr(memguard, "_sizes_at", [0.0])
    monkeypatch.setattr(memguard, "_start_mb", [100.0])
    assert memguard.say_sizes(now=memguard.SIZES_EVERY + 1)
    out = capsys.readouterr().out
    assert "100 MB as the jobs started" in out and "in the app's stores" in out and "in neither; held by" in out
