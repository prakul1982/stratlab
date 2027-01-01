"""Release 266 (live, 1 Jan: TCS, L&T, Asian Paints and Wipro took 3 to 6 seconds each to open for the first reader of the day, and again after every
release): an Indian company's last whole read shows at once, and the source is read again behind it."""
import threading
import time

import httpx
import pytest

from app import computed, db
from app.intel import last_pages
from app.intel.net import REQUEST_WAIT, with_rate_wait
from app.intel.screener import Screener
from tests.fake_intel import SCREENER_HTML


@pytest.fixture
def kept(monkeypatch):
    d: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: d.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: d.__setitem__(k, v))
    monkeypatch.setattr(db, "update_setting", lambda k, fn: d.__setitem__(k, fn(d.get(k))))
    monkeypatch.setattr(db, "delete_settings", lambda ks: [d.pop(k, None) for k in ks])
    computed.reset_for_tests()
    return d


def _person(s, sym="TCS"):
    return with_rate_wait(REQUEST_WAIT, lambda: s.company(sym))()


def _settle(s):
    for _ in range(200):
        if not s._behind:
            return
        time.sleep(0.05)
    raise AssertionError("still reading behind")


def test_the_first_reader_after_a_release_waits_for_nothing(kept):
    first = _person(Screener(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=SCREENER_HTML))))
    gate, asked = threading.Event(), []

    def slow(r):
        asked.append(r.url.path)
        gate.wait(10)
        return httpx.Response(200, text=SCREENER_HTML)
    s = Screener(transport=httpx.MockTransport(slow))           # a new process: nothing in memory
    t = time.time()
    try:
        got = _person(s)
        assert time.time() - t < 1.5 and got == first and "kept_busy" not in got
        assert _person(s) == first                              # a second reader starts no second read
    finally:
        gate.set()
    _settle(s)
    assert len(asked) == 2                                      # the two pages of the source, once
    assert _person(s)["fetched_at"] >= first["fetched_at"] and len(asked) == 2      # from the cache now


def test_a_job_reads_the_source_and_writes_nothing_and_an_old_read_is_not_shown(kept):
    s = Screener(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=SCREENER_HTML)))
    s.company("TCS")                                            # outside a request: a job that may walk every company
    assert last_pages.get("TCS") is None
    page = _person(Screener(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=SCREENER_HTML))))
    assert last_pages.get("TCS") == page
    assert last_pages.get("TCS", now=time.time() + last_pages.MAX_AGE + 120) is None and last_pages.get("INFY") is None


def test_the_store_is_bounded_and_keeps_only_what_it_can_say_exactly(kept, monkeypatch):
    monkeypatch.setattr(last_pages, "KEEP_MOST", 5)
    monkeypatch.setattr(last_pages, "DROP", 2)
    for i in range(6):
        last_pages.put(f"S{i}", {"pl": {"cols": ["Mar 2026"]}})
    assert len(computed.index(last_pages.KIND)["entries"]) == 3
    last_pages.put("ODD", {"rows": {2026: 1}})                 # a number as a key would come back as a text
    assert last_pages.get("ODD") is None
