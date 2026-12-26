"""Backtests in worker processes. A backtest holds the CPU for up to a second; run in the web server's own process it
would slow every other page while it runs (Python runs one thread at a time). Worker processes keep pages quick.

BACKTEST_PROCESSES sets how many (default 2; 0 runs everything in the server's process, as the tests do). If a worker
can't be used for any reason, the backtest runs in the server's process instead: never a failure.

The workers' memory (ops104): each worker is a whole Python with the backtest's libraries, about 130 MB, and Railway counts it beside the
server's own (Railway's figure sat ~300 MB above the server's, with two workers started by the first backtests and kept for good, where
the memory guard, which sees only the server's process, never reached them). So a worker hands its freed memory back after each backtest
(malloc_trim), is replaced after TASKS_PER_WORKER backtests (a long-lived heap only grows), and the pool is shut once no backtest has
asked for IDLE_AFTER seconds (the memory janitor's round checks it: no work of its own). The next backtest starts a worker again, about a
second."""
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

_pool: ProcessPoolExecutor | None = None
_lock = threading.Lock()
_last_use = [0.0]            # monotonic time of the last backtest sent to a worker
_busy = [0]                  # backtests in a worker now
TASKS_PER_WORKER = 100       # backtests a worker runs before a fresh one replaces it
IDLE_AFTER = float(os.environ.get("BACKTEST_IDLE_S", str(15 * 60)))      # seconds without a backtest before the workers are shut


def processes() -> int:
    try:
        return max(0, min(8, int(os.environ.get("BACKTEST_PROCESSES", "2"))))
    except ValueError:
        return 2


def _work(strategy: dict, data: dict, fees: dict | None = None) -> dict:
    from . import owner_rates, research
    owner_rates.put_fees(fees)               # a fee rate the owner took up from Admin: this process has only the typed one
    from .models import Strategy
    try:
        return research.run(Strategy(**strategy), data)
    finally:
        from . import memguard
        memguard.malloc_trim()               # the backtest's frames are freed: the worker hands the pages back (ops104)


def _get() -> ProcessPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            import multiprocessing as mp
            _pool = ProcessPoolExecutor(max_workers=processes(), mp_context=mp.get_context("spawn"), max_tasks_per_child=TASKS_PER_WORKER)
        return _pool


def _reset():
    global _pool
    with _lock:
        old, _pool = _pool, None
    if old is not None:
        old.shutdown(wait=False, cancel_futures=True)


def workers_mb() -> list[float]:
    """Each running worker's resident memory in MB (Linux; Admin → /admin/memory): Railway counts it beside the server's own."""
    with _lock:
        pids = list(getattr(_pool, "_processes", None) or {}) if _pool is not None else []
    out = []
    for pid in pids:
        try:
            with open(f"/proc/{pid}/statm") as f:
                out.append(round(int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576, 1))
        except (OSError, ValueError, IndexError):
            continue
    return out


def release_idle(now: float | None = None) -> bool:
    """Shut the workers when no backtest has asked for IDLE_AFTER seconds and none runs (called by the memory janitor's round).
    True when it shut them."""
    global _pool
    now = time.monotonic() if now is None else now
    with _lock:                              # checked and let go under one hold: a backtest starting meanwhile gets a new pool
        if _pool is None or _busy[0] or now - _last_use[0] < IDLE_AFTER:
            return False
        old, _pool = _pool, None
    old.shutdown(wait=False, cancel_futures=True)
    return True


def run(strategy, data: dict) -> dict:
    """research.run(strategy, data), in a worker process when there are any."""
    from . import owner_rates, research
    if "dividends" not in data:               # read here, where the stored rows are, and sent with the data (bt114)
        data = {**data, "dividends": research.stored_dividends(data.get("inst"))}
    if processes() == 0:
        return research.run(strategy, data)
    with _lock:
        _busy[0] += 1
        _last_use[0] = time.monotonic()
    try:
        return _get().submit(_work, strategy.model_dump(), data, owner_rates.fees()).result(timeout=600)
    except BrokenProcessPool:
        _reset()                           # a worker died (out of memory?): start fresh next time, answer now
    except (TypeError, AttributeError, OSError, RuntimeError) as e:     # couldn't be sent to a worker
        print("backtest worker unavailable, running in-process:", e.__class__.__name__, str(e)[:120])
    finally:
        with _lock:
            _busy[0] -= 1
            _last_use[0] = time.monotonic()
    return research.run(strategy, data)
