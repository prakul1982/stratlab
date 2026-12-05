"""Who makes StratLab (LIVE20B-010, owner through the coordinator, 2 Dec): a short block on the landing page and on About with the maker's name,
one or two lines of background, and where to write. Owner: no photo for now (a slot is kept behind the setting, hidden while empty), and the
business address as the contact (settings.REPLY_TO_EMAIL, the one place it is written).

- The name and background are the owner's own words, typed in Admin (app_settings site:maker). Nothing is invented: while the name is empty
  the whole block is hidden.
- Under it, one real usage figure: how many backtests have been run on StratLab, counted from the database (usage events of kind
  "backtest"), less the owner's and the test accounts' own. Kept in memory for TTL seconds (one number), and shown only from FLOOR up, so a
  small number is never put on the page. Facts only.

Kept in app_settings: site:maker -> {"name", "background", "photo"}."""
from __future__ import annotations

import json
import re
import threading
import time

from . import db
from .config import settings

KEY = "site:maker"
FLOOR = 500                       # the usage figure shows from this many backtests up
TTL = 3600.0                      # the figure is counted again after an hour
NAME_MAX, BACKGROUND_MAX = 80, 300
PHOTO = re.compile(r"^https://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]{1,400}$")

_count: dict = {"at": -1e9, "n": None}
_lock = threading.Lock()


def maker() -> dict:
    """{"name", "background", "photo"} as the owner typed them (empty strings when nothing is set)."""
    try:
        v = db.json_value(db.get_setting(KEY), {})
    except Exception:
        v = {}
    out = {k: str(v.get(k) or "").strip() for k in ("name", "background", "photo")}
    if not out["name"] and settings.MAKER_NAME:                     # rel114: the owner's words from the service's settings, Admin unset
        out["name"], out["background"] = settings.MAKER_NAME[:NAME_MAX], (settings.MAKER_BACKGROUND or "")[:BACKGROUND_MAX]
    return out


def save(name: str, background: str, photo: str = "") -> dict:
    """The owner's words, cleaned: plain text, folded spaces, cut to size; a photo only as an https address (none for now)."""
    def clean(s, n):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", str(s or ""))).strip()[:n]
    photo = str(photo or "").strip()
    if photo and not PHOTO.match(photo):
        raise ValueError("A photo must be an https:// address.")
    row = {"name": clean(name, NAME_MAX), "background": clean(background, BACKGROUND_MAX), "photo": photo}
    db.set_setting(KEY, json.dumps(row, ensure_ascii=False))
    return row


def _own_ids() -> set[str]:
    """The owner's and the test accounts' ids: their own backtests aren't usage."""
    from . import admin
    ids: set[str] = set()
    try:
        ids |= set(admin._owner_map())
    except Exception:
        pass
    try:
        ids |= set(admin.recorded_tests())
    except Exception:
        pass
    return ids


def backtests_run(now: float | None = None) -> int | None:
    """Backtests run on StratLab, the owner's and test accounts' left out; counted once an hour. None when it can't be read."""
    now = time.monotonic() if now is None else now
    with _lock:
        if now - _count["at"] < TTL:
            return _count["n"]
    try:
        t = db.sb().table("usage_events")
        n = t.select("id", count="exact").eq("kind", "backtest").limit(1).execute().count or 0
        own = _own_ids()
        if own:
            n -= db.sb().table("usage_events").select("id", count="exact").eq("kind", "backtest").in_("user_id", sorted(own)).limit(1).execute().count or 0
        n = max(0, int(n))
    except Exception as e:
        print("site maker: backtests not counted:", str(e)[:120])
        n = None
    with _lock:
        _count.update(at=now, n=n)
    return n


def forget() -> None:
    with _lock:
        _count.update(at=-1e9, n=None)


def public() -> dict | None:
    """The block as the pages show it, or None while the owner hasn't typed a name (the block is hidden then)."""
    m = maker()
    if not m["name"]:
        return None
    n = backtests_run()
    return {"name": m["name"], "background": m["background"], "photo": m["photo"] or None,
            "contact": settings.REPLY_TO_EMAIL,
            "usage": f"{n:,} backtests run on StratLab so far" if isinstance(n, int) and n >= FLOOR else None}
