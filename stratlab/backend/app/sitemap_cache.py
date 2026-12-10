"""seo161 (owner, 10 Dec: Search Console's warnings): the sitemaps as last built, so a crawler never waits on a rebuild.

/sitemap.xml timed out (no answer in 60 s) three times running on 10 Dec while /health answered in under a second: building the index
reads every market's company list and change log, and waits while the daily list refresh holds them; /sitemaps/themes.xml took 13 to
23 s (it opens each theme's stored payload to decide which pages are offered). A sitemap that doesn't answer is one Google stops
reading. Here each file is kept as last built: a copy younger than FRESH is served as it is; an older one is served at once and built
again in the background (one rebuild per file at a time); only the first ask after a restart waits for a build. A build that fails
keeps the copy there was. Only files that exist are kept (a name that builds to None isn't), so this holds at most the dozen or so
sitemap files: a few MB."""
from __future__ import annotations

import threading
import time
from typing import Callable

FRESH = 3600                       # seconds a built copy is served without a rebuild (the files' lastmod is a day)
ENABLED = True                     # the test suite turns it off (tests/conftest.py), so a test reads what it just stored

_lock = threading.Lock()
_kept: dict[str, tuple[float, str]] = {}
_building: set[str] = set()


def _spawn(f: Callable[[], None]) -> None:
    threading.Thread(target=f, daemon=True, name="sitemap-rebuild").start()


def get(name: str, build: Callable[[], str | None], now: Callable[[], float] = time.time,
        spawn: Callable[[Callable[[], None]], None] = _spawn) -> str | None:
    """The sitemap file `name`, as last built by `build` (None: no such file)."""
    if not ENABLED:
        return build()
    t = now()
    with _lock:
        hit = _kept.get(name)
        if hit and t - hit[0] < FRESH:
            return hit[1]
        rebuild = bool(hit) and name not in _building
        if rebuild:
            _building.add(name)
    if hit:
        if rebuild:
            spawn(lambda: _refresh(name, build, now))
        return hit[1]
    xml = build()
    if xml is not None:
        with _lock:
            _kept[name] = (now(), xml)
    return xml


def _refresh(name: str, build: Callable[[], str | None], now: Callable[[], float]) -> None:
    try:
        xml = build()
        with _lock:
            if xml is None:
                _kept.pop(name, None)
            else:
                _kept[name] = (now(), xml)
    except Exception as ex:            # the copy there was stays; the next ask after FRESH tries again
        print("sitemap: rebuilding", name, "failed:", str(ex)[:160])
    finally:
        with _lock:
            _building.discard(name)


def forget() -> None:
    """Drop every kept copy (tests)."""
    with _lock:
        _kept.clear()
        _building.clear()
