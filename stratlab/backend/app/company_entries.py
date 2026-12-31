"""The encyclopedia entry of a company, kept, for the line on what it does (what_it_does): asked for only where none of the company's own words prove
themselves, so a page and a deck of a large company never fall to a bare class name.

Once a night, when both markets are closed, in the theme re-check job's idle turn (leader only, no thread or clock of its own), up to PER_NIGHT
companies are read, those of both markets in turn, the largest first, A_PASS at a time: the free request the company page makes already
(intel/news.Wikipedia: its own pace, its own check that the article is this company's), never an AI call. What is kept: the entry's title, address and
opening, or that there is none; read again after FRESH_DAYS (none: NONE_DAYS). With the site away nothing is kept, and the next night goes on.
A sentence of it is printed only with the entry's address and its licence (CC BY-SA)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db

IST = timezone(timedelta(hours=5, minutes=30))
RUN_AT, RUN_UNTIL = "03:30", "07:30"          # IST: after New York's close and before India's morning
KEY = "entries:"                # in the market store, not under "stocks:", which is held in memory whole
STATUS = "entries-nightly"
PER_NIGHT, A_PASS = 160, 12
LARGEST = 1200                  # of each market, by market value
FRESH_DAYS, NONE_DAYS = 180, 45
CHARS = 1500
_running = threading.Lock()


def _row(raw) -> dict | None:
    got = db.json_value(raw, {})
    return got if got.get("at") else None


def kept(region: str, sym: str) -> dict | None:
    """The kept entry of a company, {"title", "url", "extract"}, or None. Never a call to the site."""
    return kept_many(region, [sym]).get(sym)


def kept_many(region: str, syms) -> dict[str, dict]:
    """`kept` of many companies, read in one call; those with none left out. Never raises."""
    try:
        got = db.get_settings([f"{KEY}{region}:{s}" for s in syms])
    except Exception as e:
        print("company entries: not read:", type(e).__name__, str(e)[:100])
        return {}
    out = {k[len(KEY) + len(region) + 1:]: _row(v) for k, v in got.items()}
    return {s: x for s, x in out.items() if x and x.get("extract") and x.get("url")}


def keep(region: str, sym: str, entry: dict | None, now: datetime | None = None) -> None:
    e = entry or {}
    row = {"at": (now or datetime.now(timezone.utc)).date().isoformat(), **({"title": e.get("title"), "url": e.get("url"), "extract": str(e["extract"])[:CHARS]} if e.get("extract") and e.get("url") else {})}
    db.set_setting(f"{KEY}{region}:{sym}", json.dumps(row, separators=(",", ":"), ensure_ascii=False))


# ---------- the night ----------
def status() -> dict:
    return db.json_value(db.get_setting(STATUS), {})


def due(now: datetime | None = None, st: dict | None = None) -> bool:
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not RUN_AT <= local.strftime("%H:%M") < RUN_UNTIL:
        return False
    st = status() if st is None else st
    return st.get("day") != local.date().isoformat() or bool(st.get("todo"))


def _old(row: dict | None, day: str) -> bool:
    if row is None:
        return True
    limit = FRESH_DAYS if row.get("extract") else NONE_DAYS
    return str(row["at"]) < (datetime.fromisoformat(day) - timedelta(days=limit)).date().isoformat()


def wanted(region: str, day: str, most: int, listed=None, says=None) -> list[list[str]]:
    """The largest companies of a market with no line of their own and no entry read lately: [region, symbol, name]. `listed`: [(symbol, name)] largest
    first; `says(symbol, name)`: whether its own words give a line."""
    from . import stock_pages
    if listed is None:
        listed = [(r["symbol"], str(r.get("name") or r["symbol"])) for r in stock_pages._sized(region)[:LARGEST]]
    if says is None:
        from .intel import theme_routes
        from .what_it_does import own
        about = theme_routes.kept_about(region)
        says = lambda s, n: bool(own(about(s), region, n, s))          # noqa: E731
    out: list[list[str]] = []
    for i in range(0, len(listed), 200):
        part = listed[i:i + 200]
        rows = {k: _row(v) for k, v in db.get_settings([f"{KEY}{region}:{s}" for s, _ in part]).items()}
        for s, n in part:
            if _old(rows.get(f"{KEY}{region}:{s}"), day) and not says(s, n):
                out.append([region, s, n])
                if len(out) >= most:
                    return out
    return out


def _wiki():
    from .intel import routes
    return getattr(routes.hub, "wiki", None) if routes.hub is not None else None


def tick(now: datetime | None = None, wiki=None, regions=("IN", "US"), listed=None, says=None) -> dict | None:
    """One pass of the night: the list made once, then A_PASS companies of it read and kept. None when nothing is due."""
    now = now or datetime.now(timezone.utc)
    st = status()
    if not due(now, st) or not _running.acquire(blocking=False):
        return None
    try:
        wiki = wiki or _wiki()
        if wiki is None:
            return None
        day = now.astimezone(IST).date().isoformat()
        if st.get("day") != day:
            by = [wanted(r, day, PER_NIGHT, (listed or {}).get(r) if listed is not None else None, says) for r in regions]
            both = [x for i in range(PER_NIGHT) for xs in by for x in xs[i:i + 1]][:PER_NIGHT]
            st = {"day": day, "todo": both, "read": 0, "found": 0}
        for _ in range(min(A_PASS, len(st["todo"]))):
            region, sym, name = st["todo"][0]
            got = wiki.company(name)
            if got is None and getattr(wiki, "_down_until", 0) > time.time():
                st["todo"] = []          # the site can't be asked now: nobody is kept as having no entry, the next night goes on
                break
            keep(region, sym, got, now)
            st["todo"].pop(0)
            st["read"] += 1
            st["found"] += bool(got)
        db.set_setting(STATUS, json.dumps(st, separators=(",", ":"), ensure_ascii=False))
        if not st["todo"]:
            print("company entries:", words(st))
        return st
    finally:
        _running.release()


def words(st: dict | None = None) -> str:
    st = status() if st is None else st
    if not st.get("day"):
        return "Encyclopedia entries: not read yet"
    left = f", {len(st['todo'])} to go" if st.get("todo") else ""
    return f"Encyclopedia entries, for companies whose own words give no line: {st.get('read') or 0} asked for, {st.get('found') or 0} found{left} ({st['day']})"
