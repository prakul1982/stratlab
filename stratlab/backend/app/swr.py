"""Answer at once from the last read, and read again behind it ("stale while revalidate").

A company page's exchange lists (deals, business updates) took 3 to 9 seconds whenever their hour-long cache had run
out (R46-004: company pages and /research slow on a first visit). Here an answer up to `keep` seconds old is returned
straight away; one older than `fresh` also starts a read in the background for the next visit. Only a page with no
answer kept, or one older than `keep`, waits for the read. A background read that fails keeps the old answer."""
import threading
import time
from typing import Callable

from .intel.net import SizedDict

MAX_KEYS = 2000
MAX_BYTES = 48 * 1024 * 1024
# mem252: 2,000 answers with no limit in bytes sat outside the caches' one budget (memguard.CACHE_BUDGET); now they are bounded and counted in it
_kept = SizedDict(MAX_KEYS, MAX_BYTES)       # key -> (time read, value)
_busy: set = set()               # keys being read in the background
_lock = threading.Lock()


class Pending(Exception):
    """No answer kept and the first read is not back within the caller's `wait`: it goes on behind, ask again in a moment."""


_flights: dict = {}              # key -> the Future of a first read under way (callers with a `wait` share it)


def get(key, read: Callable, fresh: float = 3600, keep: float = 86400, now: float | None = None, wait: float | None = None):
    """`read()`'s answer for `key`: the kept one when it is younger than `keep` (read again behind it once it is older
    than `fresh`), else read now (its error raised, as without this). `wait`: with nothing kept, the read is waited for at most
    this many seconds, then Pending is raised while it goes on (LIVE4-022: a cold read of the exchange's list outlasted the
    host's patience and the browser saw a reply with no CORS headers); callers asking meanwhile share that one read."""
    now = time.time() if now is None else now
    with _lock:
        hit = _kept.get(key)
    if hit is not None and now - hit[0] < keep:
        if now - hit[0] >= fresh:
            _behind(key, read)
        return hit[1]
    if wait is None:
        value = read()
        _put(key, value)
        return value
    from concurrent.futures import Future
    from concurrent.futures import TimeoutError as FutureTimeout
    with _lock:
        fut = _flights.get(key)
        mine = fut is None
        if mine:
            fut = _flights[key] = Future()
    if mine:
        def run():
            try:
                value = read()
                _put(key, value)
                fut.set_result(value)
            except BaseException as e:                              # handed to whoever waits; nothing kept
                fut.set_exception(e)
            finally:
                with _lock:
                    _flights.pop(key, None)
        threading.Thread(target=run, daemon=True).start()
    try:
        return fut.result(timeout=wait)
    except FutureTimeout:
        raise Pending(str(key)) from None


def _put(key, value) -> None:
    with _lock:
        _kept.pop(key, None)                                        # read again: the newest, so the last to go
        _kept[key] = (time.time(), value)


def _behind(key, read: Callable) -> None:
    with _lock:
        if key in _busy:
            return
        _busy.add(key)

    def run():
        try:
            _put(key, read())
        except Exception as e:                                     # the old answer stays
            print("background re-read failed:", key, str(e)[:120])
        finally:
            with _lock:
                _busy.discard(key)
    threading.Thread(target=run, daemon=True).start()


def drop(key) -> None:
    """Forget one kept answer (no error when there is none)."""
    with _lock:
        _kept.pop(key, None)


def clear() -> None:
    with _lock:
        _kept.clear()
