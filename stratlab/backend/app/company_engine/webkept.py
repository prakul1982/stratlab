"""S8 (Release 225): a company's finished analysis page kept in the shared store, so the first reader of each company after a release gets it as it
was and no longer waits 6 to 8 seconds while it is worked out again (it was kept in the process's memory alone, and a release is a new process).

One row a company, market and kind of reader (serve.v2_web's `wide`), written over in place, with what it was made from beside it (`of`): the
model's key, the notice of known issues and the readers' extra pages, with the code that draws the page (`code`: the engines' own source, so a
release that touches neither engine keeps every page and one that does keeps none). A page made from anything else, or more than MAX_AGE ago,
is not served. It passed its checks before it was kept; a page still waiting for a read is never kept.

Bounded: KEEP_MOST rows of some 100 to 150 KB each (compressed), the oldest removed first; the nightly cleaner takes the ones nobody opened
(storage_clean.UNREAD_KINDS). Nothing runs on its own: a page is kept when a reader opens it."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

from .. import computed

KIND = "engine:company_page"
KEEP_MOST = 400
DROP = 40                           # removed together once past KEEP_MOST, so the kind's index isn't written on every page after it
MAX_AGE = 7 * 86400.0
EARLIER_AGE = 3 * 86400.0           # an earlier page shown while the newer one is made
_code: list[str] = []


def code() -> str:
    """The code a page is made by: the source of both engines and of the decks' shared words and figures, hashed once a process."""
    if not _code:
        app = Path(__file__).resolve().parent.parent
        h = hashlib.sha256()
        for folder in ("company_engine", "theme_engine", "deckkit"):
            for p in sorted((app / folder).rglob("*.py")):
                h.update(str(p.relative_to(app)).encode())
                h.update(p.read_bytes())
        _code.append(h.hexdigest()[:24])
    return _code[0]


def _of(made_from) -> str:
    from .. import engine_door
    return hashlib.sha256(json.dumps([list(made_from), code(), engine_door.check_key()], default=str).encode()).hexdigest()      # ov252: today's checks


def _by() -> str:
    """The code and the checks alone, whatever the page was made from."""
    from .. import engine_door
    return hashlib.sha256(json.dumps([code(), engine_door.check_key()], default=str).encode()).hexdigest()


def _key(r: str, sym: str, wide: str) -> str:
    return f"{r}:{sym}:{wide}"


def get(r: str, sym: str, wide: str, made_from, store, now: float | None = None) -> bytes | None:
    """The kept page as v2_web keeps it in memory, made from exactly this; None when there is none. Never raises."""
    from ..theme_engine.store import _unpack
    try:
        got = _unpack(store.backend.get(KIND, _key(r, sym, wide)))
        now = time.time() if now is None else now
        if not isinstance(got, dict) or got.get("of") != _of(made_from) or not 0 <= now - float(got.get("at") or 0) + 60 < MAX_AGE:
            return None
        return str(got["page"]).encode("utf-8")
    except Exception as e:
        print("company engine: kept page not read:", r, sym, type(e).__name__, str(e)[:100])
        return None


def earlier(r: str, sym: str, wide: str, store, now: float | None = None) -> tuple[float, bytes] | None:
    """Release 266: the page as it was last finished, (when, the page), made by today's code under today's checks from figures that may since have
    changed: what a reader sees while the newer one is made. None past EARLIER_AGE, or when another release made it. Never raises."""
    from ..theme_engine.store import _unpack
    try:
        got = _unpack(store.backend.get(KIND, _key(r, sym, wide)))
        now = time.time() if now is None else now
        if not isinstance(got, dict) or got.get("by") != _by() or not 0 <= now - float(got.get("at") or 0) + 60 < EARLIER_AGE:
            return None
        return float(got["at"]), str(got["page"]).encode("utf-8")
    except Exception as e:
        print("company engine: earlier page not read:", r, sym, type(e).__name__, str(e)[:100])
        return None


def put(r: str, sym: str, wide: str, made_from, body: bytes, store, now: float | None = None) -> None:
    """Keep a page that passed its checks. Never raises: a page not kept is worked out again, as before."""
    from ..theme_engine.store import _pack
    try:
        entry = {"of": _of(made_from), "by": _by(), "at": time.time() if now is None else now, "page": body.decode("utf-8")}
        store.backend.put(KIND, _key(r, sym, wide), _pack(entry), label=sym, region=r)
        trim()
    except Exception as e:
        print("company engine: page not kept:", r, sym, type(e).__name__, str(e)[:100])


def trim() -> int:
    """The oldest rows past KEEP_MOST removed, DROP at a time. How many went."""
    es = computed.index(KIND).get("entries") or {}
    if len(es) <= KEEP_MOST:
        return 0
    gone = sorted(es, key=lambda hk: float((es[hk] or {}).get("at") or 0))[:len(es) - KEEP_MOST + DROP]
    computed.remove_many(KIND, gone)
    return len(gone)
