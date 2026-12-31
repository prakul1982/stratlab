"""Memory discipline for the one server process (MEM-001).

The server's cost is its memory. Three habits keep the peaks down without cutting a feature:

- the malloc library is told to give freed memory back (`tune_malloc`): with ~40 background threads every one gets its
  own arena, and big lists, pages and documents freed by a job stayed with the process (measured: 385 MB kept after
  eight threads built and dropped 100 MB each, 44 MB with these settings);
- the heavy background jobs take turns (`heavy`): at most one of them builds its big structures at a time, so two jobs'
  peaks never stack, and each hands its memory back when it is through (`release_memory`);
- the caches stay under one budget (`app.intel.net.shrink_caches`), with expired entries swept out, not kept until asked for.

- the small Python objects live in malloc's heap, not in Python's own 1 MB arenas (PYTHONMALLOC=malloc, set in the start
  command; MEM-3): an arena goes back to the system only when every object in it is gone, and a heap kept alive by a few
  long-lived entries between the temporary ones is what held ~300 MB after the day's peaks (measured on the replay of the
  day's jobs: freeing 250 MB of cache gave back 75 MB with Python's arenas, 220 MB with malloc; `python_heap` below tells which is in use).

Nothing here changes a result: a job that waits too long for its turn runs anyway, and a cache entry dropped is read again."""
import contextlib
import ctypes
import gc
import itertools
import os
import re
import sys
import tempfile
import threading
import time
from array import array
from collections import deque
from datetime import datetime, timezone

CACHE_BUDGET = int(float(os.environ.get("CACHE_BUDGET_MB", "128")) * 1024 * 1024)   # all caches together (approximate bytes)
WAIT = float(os.environ.get("HEAVY_JOB_WAIT", str(45 * 60)))       # seconds a job waits for its turn before running anyway
TRIM_EVERY = 120.0           # seconds between two non-forced collections (a job that runs a small step every few seconds)

_libc = None


def _glibc():
    global _libc
    if _libc is None:
        try:
            _libc = ctypes.CDLL("libc.so.6") if sys.platform.startswith("linux") else False
        except OSError:
            _libc = False
    return _libc or None


def tune_malloc() -> bool:
    """Tell glibc malloc to keep two arenas, not one per thread, and to serve blocks of 1 MB and more from their own
    mappings, so freeing a big list, a PDF or a page hands the memory straight back. Call it before the threads start;
    MALLOC_TUNE=0 turns it off, and an explicit MALLOC_ARENA_MAX in the environment is left as it is."""
    if os.environ.get("MALLOC_TUNE") == "0":
        return False
    libc = _glibc()
    if libc is None:
        return False
    try:
        if "MALLOC_ARENA_MAX" not in os.environ:
            libc.mallopt(-8, 2)              # M_ARENA_MAX
        if "MALLOC_MMAP_THRESHOLD_" not in os.environ:
            libc.mallopt(-3, 1 << 20)        # M_MMAP_THRESHOLD (a fixed one also stops it growing to 32 MB with use)
        return True
    except Exception:
        return False


# mem253: Python's own collections came with every 700 new objects and a whole one with some 70,000: 219 whole ones, 36.6 s with the interpreter
# held, in the two hours after a start. They come some ten times more seldom; what they are for (objects that point at each other) is let go
# by its user where it is large (a read page's tree: screener.let_go), and the janitor collects every five minutes as before.
GC_THRESHOLDS = (10000, 10, 10)


def tune_gc() -> bool:
    """Set how often Python collects by itself; GC_TUNE=0 leaves its own setting."""
    if os.environ.get("GC_TUNE") == "0":
        return False
    gc.set_threshold(*GC_THRESHOLDS)
    return True


# speed260: a thread that only computes (a job, a whole market's index read) holds the interpreter for this long before another gets it. A page
# asks for it some fifty times (each read from the database gives it up), so with three jobs at work a page's own tenth of a second took a second
# and more, most of all in the minutes after a start. Measured with three such jobs: a theme's page 2.7 s with Python's 5 ms, 2.1 s with 1 ms, the
# IPO list 1.0 s and 0.2 s; the jobs lose about one hundredth of their pace.
SWITCH_EVERY = 0.001


def tune_switching() -> bool:
    """Set how long one thread holds the interpreter; SWITCH_TUNE=0 leaves Python's own."""
    if os.environ.get("SWITCH_TUNE") == "0":
        return False
    sys.setswitchinterval(SWITCH_EVERY)
    return True


def malloc_trim() -> bool:
    libc = _glibc()
    if libc is None:
        return False
    try:
        libc.malloc_trim(0)
        return True
    except Exception:
        return False


def python_heap() -> dict | None:
    """What Python's own small-object allocator holds (MEM-3): `arenas_mb` taken from the system, `used_mb` of it in live
    objects, `wasted_mb` the rest (free, but kept: an arena goes back only when every block in it is free). None when it is
    not in use (PYTHONMALLOC=malloc: those objects are malloc's, and what malloc keeps shows in `rss_split`). The numbers
    are CPython's own report, written to stderr; it is caught for the moment through a temporary file."""
    if os.environ.get("PYTHONMALLOC", "").lower() in ("malloc", "malloc_debug") or not hasattr(sys, "_debugmallocstats"):
        return None
    try:
        fd = os.dup(2)
    except OSError:
        return None
    try:
        with tempfile.TemporaryFile() as t:
            sys.stderr.flush()
            os.dup2(t.fileno(), 2)
            try:
                sys._debugmallocstats()
            finally:
                os.dup2(fd, 2)
            t.seek(0)
            text = t.read().decode("ascii", "replace")
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        def n(pattern: str) -> int:
            return int(re.search(pattern + r"\s*=\s*([\d,]+)", text).group(1).replace(",", ""))
        arenas, used = n(r"\d+ arenas \* \d+ bytes/arena"), n("# bytes in allocated blocks")
    except (AttributeError, ValueError):
        return None
    return {"arenas_mb": round(arenas / 1048576, 1), "used_mb": round(used / 1048576, 1), "wasted_mb": round((arenas - used) / 1048576, 1)}


def rss_split() -> dict:
    """The resident memory as the kernel counts it: anonymous (the heap, Python's arenas, mappings made by malloc) and
    file-backed (the program, libraries, mapped files), in MB (Linux; {} elsewhere)."""
    out = {}
    try:
        with open("/proc/self/smaps_rollup") as f:
            for line in f:
                key, _, rest = line.partition(":")
                if key in ("Rss", "Anonymous"):
                    out["rss_mb" if key == "Rss" else "anon_mb"] = round(int(rest.split()[0]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        return {}
    if len(out) == 2:
        out["file_mb"] = round(out["rss_mb"] - out["anon_mb"], 1)
    return out


def allocators() -> dict:
    """Which allocators this process runs on, to be read from Admin (MEM-3): the C library's malloc (glibc, or jemalloc when
    preloaded) and whether Python's own small-object allocator is in use (`pymalloc`), with the settings that apply."""
    malloc = "glibc"
    try:
        with open("/proc/self/maps") as f:
            if "jemalloc" in f.read():
                malloc = "jemalloc"
    except OSError:
        malloc = "unknown"
    return {"malloc": malloc, "pymalloc": os.environ.get("PYTHONMALLOC", "").lower() not in ("malloc", "malloc_debug"),
            "arena_max": os.environ.get("MALLOC_ARENA_MAX") or ("2 (mallopt)" if os.environ.get("MALLOC_TUNE") != "0" else "default"),
            "malloc_conf": os.environ.get("MALLOC_CONF") or None}


def rss_mb() -> float | None:
    """This process's resident memory, in MB (Linux; None elsewhere)."""
    try:
        with open("/proc/self/statm") as f:
            return round(int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / (1024 * 1024), 1)
    except (OSError, ValueError, IndexError):
        return None


# mem253: stores of what was worked out from something larger (the screens' index of a market), by its name: when that is replaced they are let
# go with it, so an old copy is never held by what was once made from it
_GOES_WITH: dict[str, list] = {}


def goes_with(what: str, store: dict) -> dict:
    """`store` ({key: value worked out from `what`}), emptied of a key when `what` is let go for it (let_go)."""
    _GOES_WITH.setdefault(what, []).append(store)
    return store


def let_go(what: str, key) -> None:
    for store in _GOES_WITH.get(what, ()):
        store.pop(key, None)


# mem253: an lru_cache of one kind of work (a workbook's formulas) kept its answers for the rest of the day after the last such work
IDLE_FOR = 30 * 60.0
_while_used: dict = {}                      # the lru_cache -> (its hits and misses at the last look that found it used, when that was)


def while_used(fn):
    """Decorator over an lru_cache: emptied once nobody has asked it anything for IDLE_FOR (the janitor looks)."""
    _while_used[fn] = (0, 0.0)
    return fn


def drop_idle(now: float | None = None) -> int:
    """Empty the lru_caches nobody has used lately; how many."""
    now, n = time.monotonic() if now is None else now, 0
    for fn, (asked, at) in list(_while_used.items()):
        info = fn.cache_info()
        if info.hits + info.misses != asked:
            _while_used[fn] = (info.hits + info.misses, now)
        elif info.currsize and now - at >= IDLE_FOR:
            fn.cache_clear()
            _while_used[fn] = (0, now)
            n += 1
    return n


_last_release = 0.0
_release_lock = threading.Lock()


# rel220 (live 23-24 Dec: every thread stopped 4-6 s, 21 of a day's 58 stall dumps inside this collection): a full collection walks every
# object the process holds with the interpreter held, so a 1.3 GB heap stopped the site for seconds after each heavy job and every five
# minutes past SOFT_MB. What outlives a slow collection (the indexes, the caches) is set aside (gc.freeze): the next ones walk only what came
# since. Plain data set aside is still freed the moment nothing uses it; only reference cycles wait for the whole pass below.
SLOW_COLLECT_S = 0.3
DEEP_EVERY = 6 * 3600.0         # seconds between two whole passes, taken while nobody is on the site...
DEEP_LATEST = 24 * 3600.0       # ...or at the latest after this long (the server restarts daily after the broker's login anyway)
# Release 242 (25 Dec, 20:36 to 22:56 UTC: 0.9 GB to 2.2 GB in a run too short for a whole pass; none had run since 23 Dec): what is set aside
# includes whatever is being read at that moment, and a parsed page is all cycles, so each slow pass kept some 10 MB a page for good. Memory
# grown by GROWN_MB since the last whole pass (SOFT_MB before the first) makes one due: when nobody is about, or in the end regardless.
GROWN_MB = 300.0
GROWN_EVERY = 30 * 60.0
GROWN_LATEST = 2 * 3600.0
_gc_state = {"frozen": False, "deep_at": time.monotonic(), "full_s": 0.0, "slowest_s": 0.0, "deep_s": None}
_gc_lock = threading.Lock()


# rel223 (24 Dec 17:11 UTC, the minute after a deploy: every request 6-30 s, an idle one too, the processor half idle): Python collects by itself
# as the heap grows, and while the indexes load each such pass walks everything loaded so far. They are timed here, and a slow one's survivors set
# aside like a collection of ours. The callback runs inside the collection, in whatever thread met it: it only notes; stall_watch acts and prints.
_auto = {"began": None, "n": 0, "total_s": 0.0, "slowest_s": 0.0, "due": False, "said_s": 0.0}


def _on_gc(phase: str, info: dict) -> None:
    if info.get("generation") != 2:
        return
    if phase == "start":
        _auto["began"] = time.perf_counter()
    elif _auto["began"] is not None:
        took, _auto["began"] = time.perf_counter() - _auto["began"], None
        _auto["n"] += 1
        _auto["total_s"] += took
        _auto["slowest_s"] = max(_auto["slowest_s"], took)
        if took > SLOW_COLLECT_S:
            _auto["due"] = True


def watch_gc() -> None:
    if _on_gc not in gc.callbacks:
        gc.callbacks.append(_on_gc)


def settle_gc() -> bool:
    """After a slow pass: its survivors set aside, and the seconds spent collecting said in the log each time they grow by two."""
    if not _auto["due"]:
        return False
    _auto["due"] = False
    with _gc_lock:
        gc.freeze()
        _gc_state["frozen"] = True
    if _auto["total_s"] - _auto["said_s"] >= 2:
        _auto["said_s"] = _auto["total_s"]
        print(f"memguard: {_auto['total_s']:.1f}s spent in {_auto['n']} whole collections since the start (slowest {_auto['slowest_s']:.1f}s)")
    return True


def collect(full: bool = True) -> float:
    """A garbage collection that doesn't stop the site: the seconds it took. `full`: every generation, but only what came since the last slow
    one (see above); else the young ones."""
    if not full:
        gc.collect(1)
        return 0.0
    with _gc_lock:
        began = time.perf_counter()
        gc.collect()
        took = time.perf_counter() - began
        _gc_state.update(full_s=round(took, 2), slowest_s=max(_gc_state["slowest_s"], round(took, 2)))
        if took > SLOW_COLLECT_S:
            gc.freeze()
            _gc_state["frozen"] = True
        return took


# mem253: the whole pass stopped the site for 7 to 24 s. While India's market is open it waits for a moment with nobody on the site however
# long that takes, unless memory is near the line where the server would be stopped from outside
DANGER_MB = float(os.environ.get("MEMORY_DANGER_MB", "1800"))
MARKET_UTC = (3 * 60 + 45, 10 * 60)                 # 9:15 AM to 3:30 PM in India, in minutes of the day


def market_hours(at: datetime | None = None) -> bool:
    """Whether it is the hours of India's stock market (Monday to Friday; an exchange holiday counts as open)."""
    at = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return at.weekday() < 5 and MARKET_UTC[0] <= at.hour * 60 + at.minute < MARKET_UTC[1]


def deep_due(now: float, rss: float | None) -> bool:
    """Whether the whole pass is due: by the clock, or by how much memory has grown since the last one; in market hours only while nobody is
    on the site, or past DANGER_MB."""
    since, quiet = now - _gc_state["deep_at"], now - _last_person[0] >= PEOPLE_FOR
    danger = rss is not None and rss >= DANGER_MB
    if not quiet and not danger and market_hours():
        return False
    grown = rss is not None and rss > _gc_state.get("deep_rss", SOFT_MB) + GROWN_MB
    every, latest = (GROWN_EVERY, GROWN_LATEST) if grown else (DEEP_EVERY, DEEP_LATEST)
    return _gc_state["frozen"] and since >= every and (quiet or danger or since >= latest)


def deep_collect(now: float | None = None, rss: float | None = None) -> float | None:
    """The whole pass over everything set aside, when one is due (deep_due), and what it freed handed back; None when it isn't."""
    now = time.monotonic() if now is None else now
    before = rss_mb() if rss is None else rss
    if not deep_due(now, before):
        return None
    _gc_state["deep_at"] = now
    with _gc_lock:
        gc.unfreeze()
        _gc_state["frozen"] = False
    took = collect()
    malloc_trim()
    after = rss_mb()
    _gc_state["deep_s"] = round(took, 2)
    _gc_state["deep_rss"] = max(SOFT_MB, after or 0.0)
    print(f"memguard: the whole heap collected in {took:.1f}s, {before} MB to {after} MB")
    return took


def release_memory(force: bool = False, full: bool = True) -> dict:
    """Give memory back after heavy work: expired cache entries out, the caches under their budget, a garbage collection
    and a trim of the malloc heap. Without `force` it runs at most every TRIM_EVERY seconds. `full`: collect every
    generation (what came since the last slow pass: `collect`), else only the young ones.
    Returns what it measured."""
    global _last_release
    now = time.monotonic()
    if not force and now - _last_release < TRIM_EVERY:
        return {}
    if not _release_lock.acquire(blocking=False):      # one at a time
        return {}
    try:
        _last_release = now
        before = rss_mb()
        freed = 0
        try:
            from .intel import net
            freed = net.sweep_caches() + net.shrink_caches(CACHE_BUDGET)
        except Exception as e:
            print("memguard: cache sweep failed:", str(e)[:120])
        collect(full)
        malloc_trim()
        return {"rss_before_mb": before, "rss_after_mb": rss_mb(), "cache_freed_mb": round(freed / 1048576, 1)}
    finally:
        _release_lock.release()


class _Turns:
    """A fair lock the heavy jobs queue on: first come, first served (a job that runs again at once goes to the back),
    held by one thread at a time but re-entrant for it. A wait that runs out returns False and the job runs anyway, so
    a stuck job can never stop the others for good."""

    def __init__(self):
        self._cond = threading.Condition()
        self._queue: deque = deque()
        self._owner = None
        self._depth = 0
        self.name: str | None = None
        self.since: float | None = None

    def acquire(self, name: str, timeout: float, first: bool = False) -> bool:
        """`first` (us211): work a person's page is waiting for goes before the background jobs in the queue, never before the one at work."""
        me = threading.get_ident()
        with self._cond:
            if self._owner == me:
                self._depth += 1
                return True
            ticket = object()
            if first:
                self._queue.appendleft(ticket)
            else:
                self._queue.append(ticket)
            deadline = time.monotonic() + timeout
            try:
                while not (self._owner is None and self._queue[0] is ticket):
                    left = deadline - time.monotonic()
                    if left <= 0:
                        return False
                    self._cond.wait(left)
                self._owner, self._depth, self.name, self.since = me, 1, name, time.time()
                return True
            finally:
                self._queue.remove(ticket)
                self._cond.notify_all()

    def acquire_idle(self, name: str, timeout: float) -> bool:
        """r69e (live R68 logs: page-prices, stock-desks, screens-index and corp-actions waited 20-129 s behind the theme re-check): the turn
        taken only when no job holds it and none waits for it, so a background job of low priority never stands in front of another; False
        when that did not happen within `timeout` (the caller does its work later; it never runs without the turn)."""
        me = threading.get_ident()
        with self._cond:
            if self._owner == me:
                self._depth += 1
                return True
            deadline = time.monotonic() + timeout
            while not (self._owner is None and not self._queue):
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                self._cond.wait(min(left, 1.0))
            self._owner, self._depth, self.name, self.since = me, 1, name, time.time()
            return True

    def release(self) -> bool:
        """One level out; True when this was the outermost (the lock is free again after it)."""
        with self._cond:
            self._depth -= 1
            if self._depth > 0:
                return False
            self._owner = self.name = self.since = None
            self._cond.notify_all()
            return True

    def waiting(self) -> int:
        with self._cond:
            return len(self._queue)

    def holds(self) -> bool:
        return self._owner == threading.get_ident()


TURNS = _Turns()
_local = threading.local()


REQUEST_WAIT = 20.0          # a person's request waits for the turn no longer than this, then runs (the page is not held for a job)


def _wait() -> float:
    try:
        from . import db
        return REQUEST_WAIT if db.in_request() else WAIT
    except Exception:
        return WAIT


@contextlib.contextmanager
def heavy(name: str, force_release: bool = False, first: bool = False):
    """Run a heavy piece of background work (a whole-market read, an index build, a document read) with the lock held,
    so no other heavy job builds its big structures meanwhile; the memory is handed back afterwards. Put the lock around
    the work itself, not around the pauses between steps, so the others get their turn. `force_release`: always
    collect afterwards (a long job), else at most every couple of minutes (a short step run every few seconds)."""
    began, holder = time.monotonic(), TURNS.name
    got = TURNS.acquire(name, _wait(), first)
    if time.monotonic() - began > 5:
        print(f"memguard: {name} waited {time.monotonic() - began:.0f}s for {holder}" + ("" if got else " and ran without its turn"))
    try:
        yield got
    finally:
        outer = TURNS.release() if got else True
        if outer:
            try:
                release_memory(force=force_release)
            except Exception as e:
                print("memguard: release failed:", str(e)[:120])


@contextlib.contextmanager
def heavy_idle(name: str, timeout: float, force_release: bool = True):
    """r69e: a heavy piece of background work of low priority (the theme re-check): it takes the turn only when no other job holds or waits
    for it (TURNS.acquire_idle) and yields False, running nothing, when it could not within `timeout`; memory handed back afterwards."""
    got = TURNS.acquire_idle(name, timeout)
    try:
        yield got
    finally:
        if got and TURNS.release():
            try:
                release_memory(force=force_release)
            except Exception as e:
                print("memguard: release failed:", str(e)[:120])


def status() -> dict:
    """Which heavy job has the turn, how many wait, the process's memory and the caches' size (Admin)."""
    from .intel import net
    from . import compute
    return {"running": TURNS.name, "since": TURNS.since, "waiting": TURNS.waiting(), "rss_mb": rss_mb(),
            # the backtest workers' own memory, outside this process but in Railway's figure (ops104)
            "workers_mb": compute.workers_mb(),
            "cache_mb": round(net.cache_bytes() / 1048576, 1), "cache_budget_mb": round(CACHE_BUDGET / 1048576),
            # the collections: the last full one, the slowest since the start and the last whole pass, in seconds (rel220)
            "collections": {**{k: _gc_state[k] for k in ("full_s", "slowest_s", "deep_s", "frozen")},
                            "all": {"n": _auto["n"], "total_s": round(_auto["total_s"], 1), "slowest_s": round(_auto["slowest_s"], 2)}},
            "allocators": allocators()}


def named_caches(top: int = 15) -> list[dict]:
    """The caches by name, largest first: where each is held (a module's variable, or a field of an object it holds, such
    as a data source's), its items and its bytes as the budget counts them (MEM-3: the cache total is most of what grows
    through a day, and a total with no names says nothing about which cache it is). Walks the app's modules once."""
    from .intel import net
    kinds = (net.TTLCache, net.SizedDict)
    found: dict[int, tuple] = {}
    seen: set[int] = set()

    def look(path: str, obj, depth: int):
        if id(obj) in seen or depth > 5:
            return
        seen.add(id(obj))
        if isinstance(obj, kinds):
            found.setdefault(id(obj), (path, obj))
        elif depth < 5 and isinstance(obj, dict) and len(obj) <= 200:       # a registry of sources, by market or name
            for k, v in list(obj.items()):
                if isinstance(v, kinds) or hasattr(v, "__dict__"):
                    look(f"{path}[{str(k)[:20]}]", v, depth + 1)
        elif depth < 5 and not isinstance(obj, (type, str, bytes, int, float, list, tuple, set)) and hasattr(obj, "__dict__"):
            for k, v in list(vars(obj).items()):
                if isinstance(v, kinds) or (not k.startswith("__") and (hasattr(v, "__dict__") or isinstance(v, dict))):
                    look(f"{path}.{k}", v, depth + 1)
    for name, mod in list(sys.modules.items()):
        if name.startswith("app") and mod is not None:
            for attr, v in list(vars(mod).items()):
                if isinstance(v, kinds) or (not attr.startswith("__") and hasattr(v, "__dict__") and not isinstance(v, type)
                                            and type(v).__name__ != "module"):
                    look(f"{name}.{attr}", v, 1)
    for c in net.caches():       # any not reached above (held in a list or a dict), listed by type
        found.setdefault(id(c), (f"({type(c).__name__})", c))
    rows = [{"name": path, "items": len(c._d), "mb": round(c.bytes / 1048576, 1)} for path, c in found.values() if c._d or c.bytes]
    rows.sort(key=lambda r: -r["mb"])
    return rows[:top]


def census(top: int = 25) -> dict:
    """What the Python heap holds, by type: the object count and the shallow bytes of the `top` types by bytes, and the
    largest module-level dicts, lists and sets by length (MEM-002: after a restart the process grew ~20 MB an hour with the
    caches at a steady size; two of these an hour apart show which kind of object it is). Admin only, on demand: one pass
    over the tracked objects (about a second), nothing kept."""
    counts: dict[str, list[int]] = {}
    # what was set aside isn't listed: back in for the census (the next slow collection sets it aside again). Listed under the same lock, so
    # stall_watch can't set it aside again in between (Release 235: a run of the tests met exactly that)
    with _gc_lock:
        if _gc_state["frozen"]:
            gc.unfreeze()
            _gc_state["frozen"] = False
        objects = gc.get_objects()
    for o in objects:
        t = type(o).__name__
        c = counts.get(t)
        size = sys.getsizeof(o, 0)
        if c is None:
            counts[t] = [1, size]
        else:
            c[0] += 1
            c[1] += size
    del objects        # it holds every object the process has
    types = sorted(((t, n, b) for t, (n, b) in counts.items()), key=lambda x: -x[2])[:top]
    held = []
    for name, mod in list(sys.modules.items()):
        if not name.startswith("app"):
            continue
        for attr, v in list(vars(mod).items()):
            if isinstance(v, (dict, list, set, deque)) and len(v) >= 100:
                held.append((f"{name}.{attr}", type(v).__name__, len(v)))
    held.sort(key=lambda x: -x[2])
    tracked = sum(b for _, b in counts.values())
    # `types` and `held` see only what the garbage collector tracks: containers, with their own slots. The strings, numbers
    # and bytes inside them are not counted (a page's JSON, parsed, measured 10 MB here for 66 MB held: MEM-3), so the true
    # size of the Python heap is `python_heap` (or, with PYTHONMALLOC=malloc, `rss_split` less the libraries) and the
    # caches' own size is `caches`.
    return {"objects": sum(n for n, _ in counts.values()), "types": [{"type": t, "count": n, "mb": round(b / 1048576, 1)} for t, n, b in types],
            "held": [{"name": n, "kind": k, "len": ln} for n, k, ln in held[:top]], "rss_mb": rss_mb(),
            "tracked_mb": round(tracked / 1048576, 1), "python_heap": python_heap(), "rss_split": rss_split(), "caches": named_caches(top)}


# mem100 (live 27-28 Nov: 1.0 GB at 18:14 UTC to 1.69 GB at 00:14 with no deploy, ~0.1 GB an hour toward the 2.0 GB restart): past SOFT_MB of
# resident memory the janitor cuts the caches to a quarter of their budget and collects every generation before trimming, so what the caches
# and the heap hold can't carry the process to the restart line; a cache entry dropped is read again when asked for
SOFT_MB = float(os.environ.get("MEMORY_SOFT_MB", "900"))      # the old container at a deploy plus a new one (~0.3 GB) stays under 1.5 GB
_soft_said = [0.0]


def over_soft(rss: float | None = None) -> dict:
    """Past SOFT_MB: the caches cut to a quarter of the budget, a full collection and a trim; what it measured ({} when under)."""
    rss = rss_mb() if rss is None else rss
    if rss is None or rss <= SOFT_MB:
        return {}
    freed = 0
    try:
        from .intel import net
        freed = net.sweep_caches() + net.shrink_caches(CACHE_BUDGET // 4)
    except Exception as e:
        print("memguard: caches not cut:", str(e)[:120])
    collect()
    malloc_trim()
    out = {"rss_before_mb": rss, "rss_after_mb": rss_mb(), "cache_freed_mb": round(freed / 1048576, 1)}
    if time.time() - _soft_said[0] > 3600:
        _soft_said[0] = time.time()
        print(f"memguard: {rss:.0f} MB is past {SOFT_MB:.0f} MB: caches cut to a quarter of their budget "
              f"({out['cache_freed_mb']} MB), now {out['rss_after_mb']} MB")
    return out


# mem253: memory held over a mark is money each hour (the server is billed by it), and nobody saw it but in the log. Over HELD_MB at each of
# the janitor's looks for HELD_FOR, it is a Problem of the memory cleaner's own row in Admin (job_watch), so Needs your attention names it,
# until a look finds it under the mark again
HELD_MB = float(os.environ.get("MEMORY_ALERT_MB", "1200"))
HELD_FOR = 3600.0
_held: dict = {"since": None, "least": None, "mb": None}


def note_held(now: float | None = None, mb: float | None = None) -> str | None:
    """The janitor's look: what the server and its helpers hold now; the problem when it has been over the mark long enough."""
    now = time.monotonic() if now is None else now
    if mb is None:
        from . import compute
        mb = (rss_mb() or 0.0) + sum(compute.workers_mb())
    if mb <= HELD_MB:
        if held_problem(now):
            print(f"memguard: memory is back under {HELD_MB:.0f} MB ({mb:.0f} MB)")
        _held.update(since=None, least=None, mb=mb)
        return None
    was = held_problem(_held.get("at") or now)
    _held.update(since=now if _held["since"] is None else _held["since"], least=min(mb, _held["least"] or mb), mb=mb, at=now)
    why = held_problem(now)
    if why and not was:
        print("memguard: " + why)
    return why


def held_problem(now: float | None = None) -> str | None:
    now = time.monotonic() if now is None else now
    if _held["since"] is None or now - _held["since"] < HELD_FOR:
        return None
    h = int((now - _held["since"]) // 3600)
    return (f"The server has held more than {HELD_MB:,.0f} MB for {h} hour{'' if h == 1 else 's'} ({_held['mb']:,.0f} MB now, never under {_held['least']:,.0f} MB). "
            "Memory is billed by the hour: a restart brings it down, and Admin, System, Memory says what fills it.")


SIZES_EVERY = 6 * 3600.0
_sizes_at = [time.monotonic() - SIZES_EVERY + 1800.0]        # the first one half an hour after the start, then every six hours


_start_mb: list = [None]                    # what the process held as its jobs started
SIZE_SAMPLE = 60                            # of a long store's entries measured to estimate the rest...
SIZE_NODES = 6000                           # ...and values looked at for one store: the whole walk is a few seconds of a background thread


class _Scales:
    """mem253: what the stores hold, each thing counted once, for the first store it is met in. The line said 1.4 GB of a process of 1.06:
    a market's index was counted again in each view made from it, and the names of a row's fields again in each row. A long store is
    estimated from SIZE_SAMPLE of the entries no store before it held."""

    def __init__(self):
        from .columns import Columns
        from .intel import net
        from .kept_texts import Texts
        self.seen: set[int] = set()
        self.kinds, self.whole = (net.TTLCache, net.SizedDict), (Columns, Texts)
        self.left = 0

    def weigh(self, v) -> float:
        self.left = SIZE_NODES
        return self._of(v, 0)

    def _of(self, v, depth: int) -> float:
        if v is None or isinstance(v, (bool, type)) or id(v) in self.seen:
            return 0
        if isinstance(v, (int, float)):
            return 32 if isinstance(v, float) or not -5 <= v <= 256 else 0          # (not noted: two rows seldom share a number)
        self.left -= 1
        self.seen.add(id(v))
        if isinstance(v, (str, bytes, bytearray, array)):
            return sys.getsizeof(v) + 8
        if isinstance(v, self.kinds):
            return v.bytes                              # the budget's own count
        if isinstance(v, self.whole):
            return v.held()
        if isinstance(v, dict):
            return sys.getsizeof(v) + 8 + self._all(v.items(), depth, pairs=True)
        if isinstance(v, (list, tuple, set, frozenset, deque)):
            return sys.getsizeof(v) + 8 + self._all(v, depth)
        n = getattr(v, "nbytes", None)                  # a table of numbers
        if isinstance(n, int):
            return n
        if type(v).__module__.startswith("app.") and hasattr(v, "__dict__"):
            return 64 + self._of(vars(v), depth)
        return 64

    def _key(self, k) -> float:
        """What an entry is kept under. mem257: the quotes are kept under (their source, a symbol), and the whole of the broker's store was
        counted as theirs: an object of ours in a key is held by its own name."""
        if isinstance(k, tuple):
            return sys.getsizeof(k) + 8 + sum(self._key(x) for x in k)
        return self._of(k, 13) if isinstance(k, (str, bytes, int, float)) else 0

    def _all(self, items, depth: int, pairs: bool = False) -> float:
        for _ in range(3):
            try:
                new = [x for x in items if id(x[1] if pairs else x) not in self.seen]
                break
            except RuntimeError:                        # changed while it was read
                continue
        else:
            return 0
        if depth > 12 or self.left <= 0:
            return 60 * len(new)
        n, k = len(new), SIZE_SAMPLE if depth == 0 else 12
        some = new if n <= k else [new[i * n // k + i % (n // k)] for i in range(k)]      # (spread: a store may alternate two kinds of thing)
        got = [self._key(x[0]) + self._of(x[1], depth + 1) if pairs else self._of(x, depth + 1) for x in some]
        if n > k:                                       # the rest are of the same kind: noted as this store's, not measured
            self.seen.update(id(x[1] if pairs else x) for x in new)
            return got[0] + sum(got[1:]) / (k - 1) * (n - 1)      # (the first one also pays for what they all share)
        return sum(got)


def _kept_by(fn) -> list:
    """An lru_cache's answers, each with what it was asked with (the collector's own view of it is the only one Python gives). Two and two: as one flat
    list a sample of it held more questions than answers at some lengths, and 2.9 MB of answers were counted as 2.4 (31 Dec 2026)."""
    own, flat, linked = vars(fn), [], []
    for x in gc.get_referents(fn):
        if x is own or isinstance(x, type) or x is own.get("__wrapped__"):
            continue
        if type(x) is dict and any(type(v).__name__ == "_lru_list_elem" for v in itertools.islice(x.values(), 1)):
            linked += [tuple(y for y in gc.get_referents(link) if not isinstance(y, type)) for link in list(x.values())]      # (none before Python 3.12: they are in `fn`'s own)
        else:
            flat.append(x)
    n = 0 if any(linked) else 2 * fn.cache_info().currsize        # before 3.12: question, answer, question, answer ..., then the cache's own few
    return [x for x in linked if x] + list(zip(flat[:n:2], flat[1:n:2])) + flat[n:]


def _stores():
    """Every store the app's modules hold: (name, entries, value): a module's own dicts, lists, caches and lru_caches, and those held by an
    object of ours it keeps (the broker's instrument lists). What was made from another store comes last, so what they share is that one's."""
    from functools import _lru_cache_wrapper

    from .columns import Columns
    from .intel import net
    from .kept_texts import Texts
    made, met = {id(s) for stores in _GOES_WITH.values() for s in stores}, {id(_GOES_WITH), id(_while_used)}
    first, last = [], []

    def add(name, v):
        if id(v) in met:
            return
        if isinstance(v, _lru_cache_wrapper):
            met.add(id(v))
            if n := v.cache_info().currsize:
                first.append((name, n, _kept_by(v)))
        elif isinstance(v, (dict, list, set, deque, Texts, Columns, net.TTLCache, net.SizedDict)):
            met.add(id(v))
            if n := len(v._d) if isinstance(v, (net.TTLCache, net.SizedDict)) else len(v):
                (last if id(v) in made else first).append((name, n, v))
    ours = []
    for name, mod in sorted(sys.modules.items()):
        if mod is None or not (name == "app" or name.startswith("app.")):
            continue
        for attr, v in list(vars(mod).items()):
            if attr.startswith("__"):
                continue
            add(f"{name[4:] or 'app'}.{attr}", v)
            if type(v).__module__.startswith("app.") and hasattr(v, "__dict__") and not isinstance(v, (type, net.TTLCache, net.SizedDict)):
                ours.append((f"{name[4:]}.{attr}", v))
    for name, obj in ours:
        if id(obj) not in met:
            met.add(id(obj))
            for field, v in list(vars(obj).items()):
                add(f"{name}.{field}", v)
                if type(v).__module__.startswith("app.") and hasattr(v, "__dict__") and id(v) not in met:       # one holding only others
                    for part, x in list(vars(v).items()):                       # (mem257: its own stores by their names, then what is left of it)
                        add(f"{name}.{field}.{part}", x)
                    first.append((f"{name}.{field}", 1, v))
    return first + last


def module_sizes(top: int = 15, rest: dict | None = None) -> list[tuple[str, int, float]]:
    """What the app's own modules hold between requests, the largest first: (name, entries, MB, about), each thing counted once (_Scales).
    `rest` is given the MB of all of them together. mem252: live held some 0.7 GB more a day after its restart than the morning after, the
    budgeted caches were already cut to a quarter, and nothing said what the rest was."""
    scales, rows = _Scales(), []
    for name, n, v in _stores():
        try:
            mb = scales.weigh(v) / 1048576
        except Exception:                   # changed while it was read: the next round has it
            continue
        rows.append((name, n, round(mb, 1)))
        if scales.left < SIZE_NODES - 500:
            time.sleep(0.002)               # a large one: the site's threads go first
    if rest is not None:
        rest["all_mb"] = round(sum(r[2] for r in rows), 1)
    return sorted(rows, key=lambda r: -r[2])[:top]


def say_sizes(now: float | None = None) -> bool:
    now = time.monotonic() if now is None else now
    if now - _sizes_at[0] < SIZES_EVERY:
        return False
    _sizes_at[0] = now
    from .intel import net
    whole, began, held, start = {}, time.perf_counter(), rss_mb() or 0.0, _start_mb[0] or 0.0
    rows = module_sizes(rest=whole)
    print(f"memguard: {held} MB: {start:.0f} MB as the jobs started, {whole['all_mb']:.0f} MB in the app's stores ({net.cache_bytes() / 1048576:.0f} MB of it caches), "
          f"{max(0.0, held - start - whole['all_mb']):.0f} MB in neither; held by " + ", ".join(f"{n} {c} ({mb} MB)" for n, c, mb in rows)
          + f"; counted in {time.perf_counter() - began:.1f}s")
    return True


def janitor(every: float = 300.0, sleep=time.sleep):
    """Every few minutes: expired cache entries out, the caches under budget, and the heap trimmed (the jobs do it after
    their own work; this catches what pages and imports left); past SOFT_MB, the caches cut harder (over_soft); idle backtest workers
    shut (compute.release_idle)."""
    from . import job_status, leader
    _start_mb[0] = _start_mb[0] or rss_mb()
    while True:
        leader.beat()                        # it runs on every container, so it never asks leading()
        sleep(every)
        try:
            drop_idle()
            release_memory(force=True, full=False)
            over_soft()
            deep_collect()
            say_sizes()
            from . import compute
            note_held()
            compute.release_idle()           # the backtest workers (~130 MB each, outside this process) shut once idle (ops104)
            job_status.pass_ended("memory")
        except Exception as e:
            job_status.pass_ended("memory", str(e) or type(e).__name__)
            print("memguard: janitor failed:", str(e)[:120])


# ---------- stall watch (deck139, the owner 6 Dec: "the app looks very slow") ----------
# The live logs of 6 Dec 08:19 UTC: /tax and /money/calendar took 20 s and their log lines came out together with "page-prices waited 16s
# for screens-index", one CPU core full: the whole process stood still while one piece of work held the interpreter. A thread that can't
# run can't say what held it, so faulthandler's own watchdog (a C thread that needs no interpreter lock) prints every thread's stack when
# this thread hasn't woken within STALL_S; at most STALL_DUMPS such prints an hour, so the logs stay small.
STALL_S = 4.0
STALL_DUMPS = 4


_stall_started = threading.Event()


def stall_watch(clock=time.monotonic, sleep=time.sleep, runs: int | None = None):
    import faulthandler
    if runs is None:                       # one watch per process: faulthandler keeps one timer, a second loop would cancel the first's
        if _stall_started.is_set():
            return
        _stall_started.set()
    window, dumps, n = clock(), 0, 0
    watch_gc()
    while runs is None or n < runs:
        n += 1
        settle_gc()
        if clock() - window > 3600:
            window, dumps = clock(), 0
        armed = dumps < STALL_DUMPS
        if armed:
            faulthandler.dump_traceback_later(STALL_S, repeat=False, file=sys.stderr, exit=False)
        began = clock()
        sleep(1.0)
        if armed:
            faulthandler.cancel_dump_traceback_later()
        late = clock() - began - 1.0
        if late > STALL_S and armed:
            dumps += 1
            print(f"memguard: the process stood still {late:.1f}s (heavy job: {TURNS.name or 'none'}); the stacks above show what held it")


# ---------- people on the site (rev140, LIVE24 B: signed-in pages 5-10 s while the market audits checked a company every 3 s) ----------
# The time of the last request a person made (a signed-in call, or a page), so background work that can wait (the market audits) slows down
# while people are using the site and runs at its own pace when nobody is.
_last_person = [0.0]
PEOPLE_FOR = 120.0              # seconds after a person's last request that the site counts as in use


def note_person() -> None:
    _last_person[0] = time.monotonic()


def people_active(within: float = PEOPLE_FOR) -> bool:
    return time.monotonic() - _last_person[0] < within
