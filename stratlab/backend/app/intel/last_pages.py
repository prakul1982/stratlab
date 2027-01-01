"""Release 266: an Indian company's last whole read of its figures, kept in the shared store, so a page opened for the first time in hours, or first
after a release, shows them at once and reads the source again behind it (live, 1 Jan: TCS, L&T, Asian Paints and Wipro took 3 to 6 seconds each to open for
the first reader of the day, two pages of the source read and parsed while they waited). The reported figures change four times a year; the price is never
from here. A page says when its figures were read ("fetched_at"), and that stays the read's own time.

Kept on a person's opens alone (a job that walks every company writes nothing), one row a company written over in place, KEEP_MOST rows of some 20 KB, the
oldest removed first; the nightly cleaner takes the ones nobody opened."""
from __future__ import annotations

import base64
import json
import time
import zlib

from .. import computed

KIND = "company:last_page"
MAX_AGE = 3 * 86400.0
KEEP_MOST, DROP = 600, 40


def get(sym: str, now: float | None = None) -> dict | None:
    """The company's last whole read, at most MAX_AGE old. Never raises."""
    try:
        got = (computed.get(KIND, sym) or {}).get("value") or {}
        now = time.time() if now is None else now
        if not got or not 0 <= now - float(got.get("read") or 0) + 60 < MAX_AGE:
            return None
        return json.loads(zlib.decompress(base64.b64decode(got["z"])))
    except Exception as e:
        print("last company page not read:", sym, type(e).__name__, str(e)[:100])
        return None


def put(sym: str, page: dict, now: float | None = None) -> None:
    """Keep a read that came whole. Never raises; a page JSON can't say as it is (a key or a value of another kind) is not kept."""
    try:
        text = json.dumps(page, ensure_ascii=False)
        if json.loads(text) != page:
            return
        z = base64.b64encode(zlib.compress(text.encode("utf-8"), 6)).decode("ascii")
        computed.put(KIND, sym, {"read": time.time() if now is None else now, "z": z}, label=sym, region="IN")
        es = computed.index(KIND).get("entries") or {}
        if len(es) > KEEP_MOST:
            computed.remove_many(KIND, sorted(es, key=lambda hk: float((es[hk] or {}).get("at") or 0))[:len(es) - KEEP_MOST + DROP])
    except Exception as e:
        print("last company page not kept:", sym, type(e).__name__, str(e)[:100])
