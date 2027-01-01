"""Shared plumbing for the research sources: a small TTL cache and a polite HTTP client.

Every source is called from the server, so users never need their own keys and the
browser never hits a third-party site directly."""
import contextvars
import json
import pickle
import sys
import threading
import time
import weakref
import zlib
from array import array
from collections import OrderedDict

import httpx

from ..columns import Columns

from ..flight import Flights
from ..http_retry import real_transport

UA = "Mozilla/5.0 (compatible; StratLab/1.0; +https://stratlab.studio)"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/128.0 Safari/537.36")


class SourceError(Exception):
    """A source couldn't answer. `source` names it for the connection check."""

    def __init__(self, source: str, message: str, busy: bool = False):
        super().__init__(message)
        self.source, self.busy = source, busy


class NotFound(SourceError):
    """The sources answered, and there is no such company or ticker: a wrong name, not a fault (answered as a 404)."""


class NoNumbers(SourceError):
    """The company is there, but its annual results can't be shown (no structured data, a home-country filer, a fund, accounts that are another
    business's...): the message says why in plain words. Its share price can still be (R10V-004: ICICI Bank's 20-F is filed without XBRL, and its
    public page showed no price at all). An answer, not a fault (answered as a 404 with its own code)."""


def answered(e: SourceError) -> tuple[int, str]:
    """(status, code) a source's error is answered with, one rule for every route: a wrong name is a 404 "not_found"; a company whose figures are left out
    for a reason a 404 "no_figures", so nothing retries it or counts it as a fault (Release 264: HOS's statements answered 502); a busy source a 503; and
    any other failure a 502."""
    if isinstance(e, NotFound):
        return 404, "not_found"
    if isinstance(e, NoNumbers):
        return 404, "no_figures"
    return (503 if getattr(e, "busy", False) else 502), "source_error"


def approx_size(value, _budget: list | None = None) -> int:
    """A rough byte count of a cached value (strings, bytes, dicts, lists, numbers), cheap enough to run on every
    set: it walks at most 20,000 nodes. Counted generously, since parsed JSON takes several times its text size in memory.

    mem100: a value past that walk (a company's SEC facts, five years of candles, a theme's map) is estimated from a sample of each of its
    containers instead (_sampled): scaling the part walked by how much of the walk was still waiting counted such a value at a quarter of
    what it holds (a 6.5 MB tree of filings counted as 1.7 MB), so the caches holding them (the SEC's built companies, the broker's candles)
    held several times their bound and the caches' one budget never saw it."""
    budget = _budget if _budget is not None else [20000]
    size, stack = 0, [value]
    while stack:
        v = stack.pop()
        if budget[0] <= 0:
            return _sampled(value)
        budget[0] -= 1
        if isinstance(v, (str, bytes, bytearray, array)):
            size += sys.getsizeof(v)         # exact, and O(1): a page with one ₹ in it is two bytes a character, one with an emoji four (MEM-3)
        elif isinstance(v, dict):
            size += 100 + 50 * len(v)
            stack.extend(v.keys())
            stack.extend(v.values())
        elif isinstance(v, (list, tuple, set, frozenset)):
            size += 60 + 8 * len(v)
            stack.extend(v)
        elif hasattr(type(v), "held"):       # one that says its own size: Columns, Packed, a packed index
            size += v.held()
        else:
            size += 32
    return size


# mem257 (live 30-31 Dec: the caches at their whole 256 MB most of the day): a page or a data answer from a source is kept as its own text,
# deflated, and read out of it again when it is asked for. A company page of 230 KB is then 25 KB, a year of candles as JSON (four times its
# text once parsed) a fifteenth of what it was, and reading it back takes a millisecond or two of a page that took a second to fetch
PACK_FROM = 8 * 1024         # a shorter one is kept as it is


class Packed:
    """A cached value in packed form: `open()` gives a new copy of it each time, equal to the one that went in."""
    __slots__ = ("kind", "z")

    def __init__(self, kind: str, z: bytes):
        self.kind, self.z = kind, z

    @classmethod
    def text(cls, text: str) -> "Packed":
        return cls("text", zlib.compress(text.encode("utf-8", "surrogatepass"), 1))

    @classmethod
    def json(cls, sent: bytes) -> "Packed":
        """A data answer, from the bytes the source sent."""
        return cls("json", zlib.compress(sent, 1))

    @classmethod
    def value(cls, value) -> "Packed":
        """Plain values (dicts, lists, texts, numbers, dates) of our own making."""
        return cls("value", zlib.compress(pickle.dumps(value, 5), 1))

    def open(self):
        raw = zlib.decompress(self.z)
        if self.kind == "text":
            return raw.decode("utf-8", "surrogatepass")
        return json.loads(raw) if self.kind == "json" else pickle.loads(raw)

    def held(self) -> int:
        return len(self.z) + 120


SAMPLE = 24                  # children of a container measured to estimate the rest (_sampled)


def _sampled(value, nodes: int = 40000) -> int:
    """mem100: a large value's size estimated by the same counts as approx_size, measuring at most SAMPLE children of each container (evenly
    spaced) and scaling by its length, within `nodes` measured in all (a container measured once the walk is spent counts its own slots and
    its children as numbers). Parsed JSON is regular (a list of filings, of candles, of companies), so the sample stands for the rest."""
    left = [nodes]

    def est(v) -> float:
        left[0] -= 1
        if isinstance(v, (str, bytes, bytearray, array)):
            return sys.getsizeof(v)
        if hasattr(type(v), "held"):
            return v.held()
        if isinstance(v, dict):
            n, own = len(v), 100 + 50 * len(v)
            items = list(v.items()) if n <= SAMPLE else [x for i, x in enumerate(v.items()) if i % max(1, n // SAMPLE) == 0][:SAMPLE]
            parts = [p for k, x in items for p in (k, x)]
        elif isinstance(v, (list, tuple)):
            n, own = len(v), 60 + 8 * len(v)
            parts = list(v) if n <= SAMPLE else [v[i * n // SAMPLE] for i in range(SAMPLE)]
            items = parts
        elif isinstance(v, (set, frozenset)):
            n, own = len(v), 60 + 8 * len(v)
            parts = [x for i, x in zip(range(SAMPLE), v)]
            items = parts
        else:
            return 32
        if not parts:
            return own
        done, got = 0, 0.0
        for x in parts:
            if left[0] <= 0 and done:
                break
            got += est(x) if left[0] > 0 else 32
            done += 1
        return own + got * (len(parts) / done) * (n / max(1, len(items)))
    return int(est(value))


# Every cache below, so memguard can sweep the expired entries and keep their total under one budget (MEM-001): a cache
# only forgot an expired entry when it was asked for it, and a dozen caches at their own 48 MB limit are half a gigabyte.
_REGISTRY: "weakref.WeakSet" = weakref.WeakSet()


def caches() -> list:
    return list(_REGISTRY)


def sweep_caches() -> int:
    """Drop every expired entry from every cache; the bytes given back (approximate)."""
    return sum(c.sweep() for c in caches() if hasattr(c, "sweep"))


def cache_bytes() -> int:
    return sum(c.bytes for c in caches())


# mem100: the caches' one budget (memguard.CACHE_BUDGET, the same setting) is also kept between the janitor's rounds: a cache that takes a new
# value while all of them together hold a quarter more than the budget brings them back under it at once, not up to five minutes later
# (a crawl or a market-wide read filled them several times over in between)
# ov257: 128 MB, not 256: what the largest caches keep is packed now (Packed, Columns), a fifth of its size or less, so half the room holds more
BUDGET = int(float(__import__("os").environ.get("CACHE_BUDGET_MB", "128")) * 1024 * 1024)
OVER = 1.25
_policing = threading.Lock()


def police(budget: int | None = None) -> int:
    """Past OVER times the budget in all, the caches shrunk to it (shrink_caches); the bytes dropped (0: under it, or another thread is at it)."""
    budget = BUDGET if budget is None else budget
    if not budget or cache_bytes() <= budget * OVER or not _policing.acquire(blocking=False):
        return 0
    try:
        return shrink_caches(budget)
    finally:
        _policing.release()


def shrink_caches(budget: int) -> int:
    """Past `budget` bytes in all, drop the least recently used entries of the fattest caches until it is met; the bytes
    dropped. Nothing is lost but a repeat read."""
    freed, total = 0, cache_bytes()
    while total > budget:
        fat = max(caches(), key=lambda c: c.bytes, default=None)
        if fat is None or fat.bytes <= 0:
            break
        got = fat.shrink(max(0, fat.bytes - max(256 * 1024, (total - budget) // 2)))
        if got <= 0:
            break
        freed += got
        total -= got
    return freed


class TTLCache:
    """Least-recently-used with a time to live, bounded by both an item count and an approximate memory size, so a
    long walk over every company (the whole-market audit) can't fill memory with large responses. A value may be given
    Packed (mem257): it is opened, a new copy, each time it is asked for. `packs`: long texts are packed as they come."""

    def __init__(self, max_items: int = 3000, max_bytes: int = 48 * 1024 * 1024, packs: bool = False):
        _REGISTRY.add(self)
        self._d: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self.packs = packs
        self.max = max_items
        self.max_bytes = max_bytes
        self.bytes = 0

    def get(self, key, max_age: float | None = None):
        """The value, unless it has expired; with `max_age`, also None when it was stored longer ago than that (a copy
        another caller kept for longer than this one may use: R7V-005, a chart read in the minutes after the close,
        before the day's close was final, kept for a day and handed to the page that asked for one read after it)."""
        with self._lock:
            hit = self._d.get(key)
            if not hit:
                return None
            now = time.time()
            if hit[0] < now:
                self._drop(key)
                return None
            if max_age is not None and len(hit) > 3 and now - hit[3] > max_age:
                return None
            self._d.move_to_end(key)
        return hit[1].open() if isinstance(hit[1], Packed) else hit[1]

    def _drop(self, key):
        old = self._d.pop(key, None)
        if old:
            self.bytes -= old[2]

    def set(self, key, value, ttl: float, size: int | None = None):
        if self.packs and isinstance(value, str) and len(value) >= PACK_FROM:
            value = Packed.text(value)
        n = value.held() if isinstance(value, Packed) else approx_size(value) if size is None else int(size)
        if n > self.max_bytes // 4 and size is None and not isinstance(value, Packed):
            # ov257 (live 24-31 Dec: a 23 MB index, a 19 MB list of meetings and a market's 4 MB of closes, each "not kept, too big" and read
            # again on every ask): one value bigger than a quarter of the cache is kept packed, and only a packed one still too big is not kept
            try:
                value = Packed.value(value)
                n = value.held()
            except Exception:                # nothing pickle can write (a live object): as before
                pass
        if n > self.max_bytes // 4:
            with self._lock:
                self._drop(key)
            # mem100: said in the log (at most hourly a cache), so a value read again on every ask for being too big is seen
            if time.time() - getattr(self, "_refused_said", 0.0) > 3600:
                self._refused_said = time.time()
                print(f"cache: not kept, too big: {str(key)[:80]} about {n / 1048576:.1f} MB in a {self.max_bytes / 1048576:.0f} MB cache")
            return
        with self._lock:
            self._drop(key)
            self._d[key] = (time.time() + ttl, value, n, time.time())
            self.bytes += n
            while self._d and (len(self._d) > self.max or self.bytes > self.max_bytes):
                _, old = self._d.popitem(last=False)
                self.bytes -= old[2]
        police()

    def stored_at(self, key) -> float | None:
        """When an entry was stored (None when there is none)."""
        with self._lock:
            hit = self._d.get(key)
            return hit[3] if hit and len(hit) > 3 else None

    def pop(self, key):
        """Forget one entry (no error when it isn't there)."""
        with self._lock:
            self._drop(key)

    def clear(self):
        with self._lock:
            self._d.clear()
            self.bytes = 0

    def sweep(self) -> int:
        """Forget every expired entry (they otherwise stay until asked for, or pushed out); the bytes freed."""
        now = time.time()
        with self._lock:
            dead = [k for k, v in self._d.items() if v[0] < now]
            before = self.bytes
            for k in dead:
                self._drop(k)
            return before - self.bytes

    def shrink(self, to_bytes: int) -> int:
        """Drop the least recently used entries until at most `to_bytes` are held; the bytes freed."""
        with self._lock:
            before = self.bytes
            while self._d and self.bytes > to_bytes:
                _, old = self._d.popitem(last=False)
                self.bytes -= old[2]
            return before - self.bytes


class SizedDict:
    """A plain dict-like store (get, [key] = value, pop, len, iter) that drops its oldest entries past a memory size
    or item count. For caches written as dicts of (time, value)."""

    def __init__(self, max_items: int = 300, max_bytes: int = 64 * 1024 * 1024):
        _REGISTRY.add(self)
        self._d: OrderedDict = OrderedDict()
        self._sizes: dict = {}
        self._lock = threading.Lock()
        self.max, self.max_bytes, self.bytes = max_items, max_bytes, 0

    def get(self, key, default=None):
        with self._lock:
            return self._d.get(key, default)

    def __setitem__(self, key, value):
        n = approx_size(value)
        with self._lock:
            self.pop(key, None, _locked=True)
            self._d[key] = value
            self._sizes[key] = n
            self.bytes += n
            while self._d and (len(self._d) > self.max or self.bytes > self.max_bytes):
                k, _ = self._d.popitem(last=False)
                self.bytes -= self._sizes.pop(k, 0)
        police()

    def pop(self, key, default=None, _locked: bool = False):
        if not _locked:
            with self._lock:
                return self.pop(key, default, _locked=True)
        if key in self._d:
            self.bytes -= self._sizes.pop(key, 0)
            return self._d.pop(key)
        return default

    def clear(self):
        with self._lock:
            self._d.clear()
            self._sizes.clear()
            self.bytes = 0

    def shrink(self, to_bytes: int) -> int:
        """Drop the oldest entries until at most `to_bytes` are held; the bytes freed."""
        with self._lock:
            before = self.bytes
            while self._d and self.bytes > to_bytes:
                k, _ = self._d.popitem(last=False)
                self.bytes -= self._sizes.pop(k, 0)
            return before - self.bytes

    def __len__(self):
        return len(self._d)

    def __iter__(self):
        return iter(list(self._d))

    def __contains__(self, key):
        return key in self._d


class RateLimit:
    """Token bucket: `per_minute` calls a minute, with short bursts up to `burst`.

    People's requests come first (rel1, CX1 problem 3): a request that finds the bucket empty may still take up to `reserve` turns
    ahead, which the background jobs then wait out before their next turn. A job reading hundreds of companies in a row can no longer
    leave a paying user's deep dive with "the source is busy", and with no requests about the jobs run exactly as before."""

    def __init__(self, per_minute: float, burst: int, reserve: int | None = None):
        self.rate, self.cap = per_minute / 60.0, float(burst)
        self.tokens, self.at = float(burst), time.time()
        self.reserve = (burst // 2 if burst >= 2 else 0) if reserve is None else max(0, int(reserve))
        self._lock = threading.Lock()

    def take(self, max_wait: float = 8.0, job: bool | None = None) -> bool:
        """A turn, waiting up to `max_wait` seconds for one. `job`: whether a background job asks (by default, as in_job() says)."""
        deadline = time.time() + max_wait
        floor = 1.0 if (in_job() if job is None else job) else 1.0 - self.reserve
        while True:
            with self._lock:
                now = time.time()
                self.tokens = min(self.cap, self.tokens + (now - self.at) * self.rate)
                self.at = now
                if self.tokens >= floor:
                    self.tokens -= 1
                    return True
                wait = (floor - self.tokens) / self.rate
            if time.time() + wait > deadline:
                return False
            time.sleep(min(wait, 0.5))


# How long a call may wait for the rate limit's next turn. A job can wait its turn (8 s); someone's request answers
# from the last copy, or says the source is busy, after a short wait instead (R11E: two cold pages emptied the bucket
# and every page after them slept up to 8 s on the shared pool's threads).
JOB_WAIT, REQUEST_WAIT = 8.0, 1.0
_rate_wait: contextvars.ContextVar = contextvars.ContextVar("rate_wait", default=JOB_WAIT)


def rate_wait() -> float:
    return _rate_wait.get()


def in_job() -> bool:
    """Whether this call is a background job's, not someone's request: a request's waits are REQUEST_WAIT (see RequestWaits),
    or a longer wait a page asked for on purpose (with_rate_wait); a job's are JOB_WAIT."""
    return _rate_wait.get() == JOB_WAIT


def with_rate_wait(wait: float, fn):
    """fn, to run on another thread (a pool's) with the rate-limit wait of the thread that handed it over."""
    def run():
        token = _rate_wait.set(wait)
        try:
            return fn()
        finally:
            _rate_wait.reset(token)
    return run


class RequestWaits:
    """ASGI middleware: within a request, the sources' rate limit waits REQUEST_WAIT at most (see JOB_WAIT)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        token = _rate_wait.set(REQUEST_WAIT)
        try:
            await self.app(scope, receive, send)
        finally:
            _rate_wait.reset(token)


def _health(name: str, ok: bool, error: str | None = None) -> None:
    """One upstream call of a research source, for Admin's Data sources card (source_health). Never raises."""
    try:
        from .. import source_health
        source_health.record(name, ok, None if ok else error)
    except Exception:
        pass


class Source:
    """An HTTP source with its own cache, rate limit and friendly errors."""
    name = "source"
    # The last good answer is kept STALE_FOR times its ttl, and served only when the source can't be asked right now
    # (our rate limit, an outage, a busy reply), with the time it was sent; 0: never. Normal answers are as fresh as before.
    STALE_FOR = 10

    def __init__(self, base: str, per_minute: float = 120, burst: int = 20, headers: dict | None = None,
                 transport: httpx.BaseTransport | None = None, timeout: float = 15):
        self.http = httpx.Client(base_url=base, timeout=timeout, transport=transport or real_transport(), follow_redirects=True,
                                 headers={"User-Agent": UA, **(headers or {})})
        self.limit = RateLimit(per_minute, burst)
        self.cache = TTLCache(max_bytes=24 * 1024 * 1024, packs=True)
        # the last good answer per key, for when the source can't be asked: a fallback only, so far smaller than the cache (MEM-001)
        self.stale = TTLCache(max_items=1000, max_bytes=8 * 1024 * 1024, packs=True)
        self._flights = Flights()            # one upstream call per key at a time; the others wait and share it
        self._fails, self._down_until = 0, 0.0
        self._lock = threading.Lock()

    def _said(self) -> str:
        """The source's name inside a sentence ("Couldn't reach the US market calendar")."""
        return self.name[0].lower() + self.name[1:] if self.name.startswith("The ") else self.name

    BREAK_AFTER, BREAK_FOR = 3, 60.0     # failures in a row, then seconds treated as down

    def fetch(self, path: str, params: dict | None = None, ttl: float = 300, kind: str = "json", with_time: bool = False):
        """The answer, from the cache when a copy is no older than `ttl` seconds (whoever stored it); `with_time`: also
        when the source sent it, (value, time)."""
        key = (path, tuple(sorted((params or {}).items())), kind)
        hit = self.cache.get(key, max_age=ttl)
        if hit is not None:
            return (hit, self.cache.stored_at(key) or time.time()) if with_time else hit
        arrived = time.monotonic()
        with self._flights.hold(key) as shared:      # callers asking for the same thing at once: one upstream call
            if shared.get("done", -1.0) >= arrived:  # the call that was under way when this one arrived: its outcome
                if "error" in shared:
                    raise shared["error"]
                value, at = shared["value"]
                return (value, at) if with_time else value
            hit = self.cache.get(key, max_age=ttl)
            if hit is not None:
                return (hit, self.cache.stored_at(key) or time.time()) if with_time else hit
            shared.pop("error", None)
            try:
                value = self._get(key, path, params, ttl, kind)
                at = time.time()
            except SourceError as e:
                old = self._stale(key, e)
                if old is None:
                    shared.update(error=e, done=time.monotonic())
                    raise
                value, at = old
            shared.update(value=(value, at), done=time.monotonic())
            return (value, at) if with_time else value

    def peek(self, path: str, params: dict | None = None, ttl: float = 300, kind: str = "json"):
        """The cached answer `fetch` would give, or None: never a call upstream."""
        return self.cache.get((path, tuple(sorted((params or {}).items())), kind), max_age=ttl)

    def _stale(self, key, e: SourceError) -> tuple | None:
        """The last good answer and when it was sent, for a call that failed because the source can't be asked right
        now; None for a real answer such as "no such thing", or when there's no copy."""
        if not self.STALE_FOR or not e.busy:
            return None
        hit = self.stale.get(key)
        return (hit, self.stale.stored_at(key) or time.time()) if hit is not None else None

    def _get(self, key, path: str, params: dict | None, ttl: float, kind: str):
        """One upstream call, into the cache."""
        if time.time() < self._down_until:   # down a moment ago: answer now instead of queueing behind the outage
            raise SourceError(self.name, f"{self.name} isn't answering right now. Try again in a minute.", busy=True)
        if not self.limit.take(max_wait=rate_wait()):
            raise SourceError(self.name, f"{self.name} is busy (our rate limit). Try again in a minute.", busy=True)
        try:
            try:
                r = self.http.get(path, params=params)
            except httpx.HTTPError as e:
                raise SourceError(self.name, f"Couldn't reach {self._said()} ({e.__class__.__name__}).", busy=True) from None
            self.check(r)
            if kind == "json":
                try:
                    value = r.json()
                except ValueError:
                    raise SourceError(self.name, f"{self.name} sent something that isn't data.", busy=True) from None
            else:
                value = r.text
        except SourceError as e:
            self._failed(e.busy)
            _health(self.name, not e.busy, str(e))      # an answer such as "nothing for that" is the source working (admin100)
            raise
        self._failed(False, ok=True)
        _health(self.name, True)
        # parsed JSON takes several times its text size in memory; a page is held as the string it is (MEM-3: the bytes on the wire
        # understate a page with a ₹ or a curly quote in it by half, one with an emoji by three quarters). A long one is packed (mem257),
        # once: the fallback copy is the same one
        size = len(r.content) * 4 + 200 if kind == "json" else sys.getsizeof(value) + 200
        kept = value
        if ttl > 0 and len(r.content) >= PACK_FROM:
            kept = Packed.json(r.content) if kind == "json" else Packed.text(value)
        self.cache.set(key, kept, ttl, size=size)
        if self.STALE_FOR:
            self.stale.set(key, kept, ttl * self.STALE_FOR, size=size)
        return value

    def _failed(self, outage: bool, ok: bool = False):
        """Count outages (unreachable, 5xx, 429, a page instead of data); a normal answer, even a 404, resets it."""
        with self._lock:
            if ok or not outage:
                self._fails = 0
                return
            self._fails += 1
            if self._fails >= self.BREAK_AFTER:
                self._down_until, self._fails = time.time() + self.BREAK_FOR, 0

    def check(self, r: httpx.Response):
        if r.status_code == 429:
            raise SourceError(self.name, f"{self.name} is rate limiting us right now. Try again in a minute.", busy=True)
        if r.status_code >= 500:
            raise SourceError(self.name, f"{self.name} is having trouble ({r.status_code}).", busy=True)
        if r.status_code in (401, 403):
            raise SourceError(self.name, f"{self.name} isn't answering us right now ({r.status_code}). Try again in a minute.", busy=True)
        if r.status_code == 404:
            raise SourceError(self.name, f"{self.name} has nothing for that.")
        if r.status_code >= 400:
            raise SourceError(self.name, f"{self.name} returned an error ({r.status_code}).")


def num(v) -> float | None:
    """A float from anything numeric-looking: 1,23,456.7 · "12.5 %" · None. An accountant's "(12.5)" and a figure signed
    with any dash ("−5", "–5", "—5") are negative; "nan" and "inf" are no number."""
    import math
    import re
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    s = str(v).replace(",", "").replace("₹", "").replace("%", "").strip()
    s = re.sub(r"^[−–—]", "-", s)
    if s in ("", "-", "--"):
        return None
    m = re.fullmatch(r"\(\s*([^()]*?)\s*\)", s)
    if m:
        inner = num(m.group(1))
        return -abs(inner) if inner is not None else None
    try:
        f = float(s)
        return f if math.isfinite(f) else None
    except ValueError:
        m = re.search(r"-?\d+(?:\.\d+)?", s.replace("−", "-"))
        return float(m.group()) if m else None
