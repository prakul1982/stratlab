"""The nightly storage cleaner (the owner, 23 Dec: "set up an automator to remove useless stuff and keep the storage free for new stuff").

The shared store (computed.py) removed nothing on its own (owner, 7 Nov), so every day's builds stayed for good. Once a night, in the
theme re-check job's idle turn (leader only, inside the memory guard's turn; no job of its own), what nobody can be served any more goes:

- a kind nothing reads or writes now (computed.RETIRED);
- theme decks of an earlier day or older code (library_admin.old_decks: a deck is only ever served on the day it was made);
- built models of a theme or company past its newest KEEP_MODELS, never one a publish, last-good or "what changed" pointer names;
- a theme's figures (dives) past its newest KEEP_DIVES, and its AI reads past its newest KEEP_READS (the newest one under older rules
  stays: a search finds a renamed theme by it);
- company figures, headlines and pages kept for themes that nobody has opened for UNREAD_DAYS.

Never touched: anybody's own data, payments, filings and their search index, company pages, prices, and any AI read that is still the newest
of its subject. Nothing younger than MIN_DAYS goes, so a build being served or replaced now is never raced. Every removal is worked out
again from stored data if it is ever asked for. A run removes at most MAX_ROWS and carries on the next night. Postgres keeps the freed room in
its own files and fills it with new rows: the database's size stops growing instead of shrinking (Admin → Storage says how much is free)."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone

from . import computed, db

STATE_KEY = "storage:clean"         # {"day", "at", "removed": {kind: n}, "bytes", "left", "error"}
HOUR_IST = 4                        # from 4 AM India time: both markets are closed
MIN_DAYS = 3
KEEP_MODELS = 2
KEEP_DIVES = 2
KEEP_READS = 2
UNREAD_DAYS = 45
UNREAD_KINDS = ("theme:facts", "theme:news", "engine:served", "engine:company_page", "company:last_page")      # us211: a theme's page as served, written over at most twice a day while it is viewed
MAX_ROWS = 5000
MODEL = "engine:model"
WORDS = {MODEL: "older builds", "engine:figures": "unused daily figures", "deck:theme": "old theme decks", "theme:dive": "older theme figures",
         "theme": "older theme reads", "theme:facts": "company figures nobody opened", "theme:news": "headlines nobody opened",
         "engine:served": "theme pages nobody opened", "engine:company_page": "company analysis pages nobody opened", "company:last_page": "company figures as last read that nobody opened"}


def _entries(kind: str) -> dict:
    return {hk: e for hk, e in (computed.index(kind).get("entries") or {}).items() if isinstance(e, dict)}


def _at(e: dict) -> float:
    return float(e.get("at") or 0)


def _old(e: dict, now: float) -> bool:
    return _at(e) < now - MIN_DAYS * 86400


def _unread(e: dict, now: float) -> bool:
    """Neither kept nor served for UNREAD_DAYS."""
    return max(_at(e), float(e.get("last") or 0)) < now - UNREAD_DAYS * 86400


def _past_newest(entries: dict, group, keep: int, now: float, rank=_at) -> list[str]:
    """The entries of each group past its newest `keep`, old enough to go; one with no group is left alone."""
    by: dict = {}
    for hk, e in entries.items():
        g = group(e)
        if g is not None:
            by.setdefault(g, []).append((rank(e), hk))
    out = []
    for rows in by.values():
        out += [hk for _, hk in sorted(rows, reverse=True)[keep:] if _old(entries[hk], now)]
    return out


def _named(region: str, label: str, store) -> set[str] | None:
    """The model entries a pointer names for a theme's id or a company's symbol; None when the pointers couldn't be read (nothing goes)."""
    from .company_engine import changes
    from .theme_engine import best
    keys = set()
    try:
        for sid in (label, best._sid(label, "company")):
            for ptr in (store.published(region, sid), store.good(region, sid)):
                keys.add((ptr or {}).get("model_key"))
        keys |= {v.get("key") for v in changes.versions(region, label, store)}
    except Exception as e:
        print("storage cleaner: pointers not read:", region, label, type(e).__name__, str(e)[:100])
        return None
    return {computed.hkey([k]) for k in keys if k}


def old_models(now: float, store=None) -> list[str]:
    from .theme_engine.store import Store
    store = store or Store()
    entries = _entries(MODEL)
    group = lambda e: (e.get("region") or "", e.get("label")) if e.get("label") else None      # noqa: E731
    gone, named = [], {}
    for hk in _past_newest(entries, group, KEEP_MODELS, now):
        g = group(entries[hk])
        if g not in named:
            if len(named) >= 400:                   # as many subjects a night as their pointers are read for; the rest the next night
                break
            named[g] = _named(*g, store)
        if named[g] is not None and hk not in named[g]:
            gone.append(hk)
    # a model without a label is a plan's cut of a kept one (theme_engine/plan_gate), made again in a moment when it is asked for
    return gone + [hk for hk, e in entries.items() if not e.get("label") and _old(e, now)]


def plan(now: float | None = None, store=None) -> list[tuple[str, list[str]]]:
    """[(kind, the entries to remove)], nothing removed yet. A part that can't be worked out is left out, and said."""
    from . import library_admin
    now = time.time() if now is None else now
    theme = lambda e: (e.get("region"), (e.get("meta") or {}).get("q")) if (e.get("meta") or {}).get("q") else None      # noqa: E731
    rules = lambda e: (int((e.get("meta") or {}).get("rules") or 0), _at(e))      # noqa: E731
    parts = [(k, lambda k=k: list(_entries(k))) for k in computed.RETIRED]
    parts += [("deck:theme", library_admin.old_decks), (MODEL, lambda: old_models(now, store)),
              ("theme:dive", lambda: _past_newest(_entries("theme:dive"), theme, KEEP_DIVES, now)),
              ("theme", lambda: _past_newest(_entries("theme"), theme, KEEP_READS, now, rules))]
    parts += [(k, lambda k=k: [hk for hk, e in _entries(k).items() if _unread(e, now)]) for k in UNREAD_KINDS]
    out = []
    for kind, find in parts:
        try:
            got = find()
        except Exception as e:
            print("storage cleaner: not worked out:", kind, type(e).__name__, str(e)[:120])
            continue
        if got:
            out.append((kind, got))
    return out


def status() -> dict:
    v = db.json_value(db.get_setting(STATE_KEY), {})
    return v if isinstance(v, dict) else {}


def due(now: datetime | None = None) -> bool:
    from .kite_service import IST
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    return local.hour >= HOUR_IST and status().get("day") != local.date().isoformat()


def run(now: datetime | None = None, store=None) -> dict:
    """One clean-up. The day is marked first, so a run that stops is tried again the next night and never in a loop."""
    from .kite_service import IST
    now = now or datetime.now(timezone.utc)
    st: dict = {"day": now.astimezone(IST).date().isoformat(), "at": now.isoformat(timespec="seconds"), "removed": {}, "bytes": 0, "left": 0, "error": None}
    db.set_setting(STATE_KEY, json.dumps(st))
    room = MAX_ROWS
    for kind, hks in plan(now.timestamp(), store):
        sizes = {hk: int(e.get("size") or 0) for hk, e in _entries(kind).items()}
        take, st["left"] = hks[:room], st["left"] + max(0, len(hks) - room)
        for i in range(0, len(take), computed.REMOVE_BATCH):
            part = take[i:i + computed.REMOVE_BATCH]
            try:
                computed.remove_many(kind, part)
            except Exception as e:
                st["error"] = f"{WORDS.get(kind, kind)}: {type(e).__name__}"
                print("storage cleaner: not removed:", kind, type(e).__name__, str(e)[:120])
                break
            room -= len(part)
            st["removed"][kind] = st["removed"].get(kind, 0) + len(part)
            st["bytes"] += sum(sizes.get(hk, 0) for hk in part)
    db.set_setting(STATE_KEY, json.dumps(st))
    return st


_running = threading.Lock()


def start() -> bool:
    """Admin's Run now: a clean-up behind the request; False when one is going."""
    if not _running.acquire(blocking=False):
        return False

    def work():
        from . import memguard
        try:
            with memguard.heavy("storage-clean", force_release=True):
                print(f"storage cleaner: {words(run())}")
        except Exception as e:
            print("storage cleaner: stopped:", type(e).__name__, str(e)[:120])
        finally:
            _running.release()
    threading.Thread(target=work, daemon=True, name="storage-clean").start()
    return True


def words(st: dict | None = None) -> str:
    """What the last run removed, in a line for Admin."""
    st = status() if st is None else st
    if not st.get("at"):
        return "Not run yet: it runs once a night from 4 AM IST."
    n = sum((st.get("removed") or {}).values())
    if not n:
        return "Nothing to remove on the last run."
    parts = ", ".join(f"{v:,} {WORDS.get(k, k)}" for k, v in sorted(st["removed"].items(), key=lambda kv: -kv[1]))
    left = f" {st['left']:,} more go on the next runs." if st.get("left") else ""
    return f"Last run removed {parts}: {int(st.get('bytes') or 0) / 1024 / 1024:,.1f} MB.{left}"


def admin_row() -> dict:
    from .admin_jobs import _row
    st = status()
    return _row("storage-clean", "Storage cleaner", "Once a night from 4 AM IST", st.get("at"), st.get("error"), [words(st)],
                [{"label": "Run now", "path": "/admin/storage/clean"}],
                running=_running.locked(),
                note="Removes stored results nobody can be served any more: old builds, old decks and figures nobody opened. "
                     "It never touches people's own data, payments, filings or company pages.")
