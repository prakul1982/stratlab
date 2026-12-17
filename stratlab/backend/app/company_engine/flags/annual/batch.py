"""D: the annual reports read for the company decks' checks (company plan section 5, 10 and phase 5), one report a turn in the idle turn.

Called by the theme re-check job's idle turn (intel/theme_recheck.Job.tick: leader only, inside the memory guard's turn), `tick` takes at
most one Indian company a turn and at most AR_PER_DAY companies a day:
- which: the companies whose deck was opened first (`opened`: a kept long piece or a published deck version touched within
  keep.SWEEP_DAYS, newest first), then the NIFTY 500 (doc_index.annual_universe), each once;
- when: never looked at; or its located report was filed more than FRESH_DAYS ago (the next year's is due) and it was not looked at in
  LOOK_DAYS; or nothing was found and it was not looked at in NONE_DAYS; or the exchange turned the read away more than LEFT_AGAIN ago;
  or the finder's rules changed since (FINDER) — that one is located again from the search index's copy, with no download, and is not
  counted against the day's cap;
- what (`fill`): the search index's copy of its newest report when it holds one (doc_store, kind "annual_report"); else the exchange's
  list of its filings (one list call), then at most AR_CANDIDATES annual report filings, newest first, each downloaded and read through
  the pdf child process (doc_index.AnnualReader and read_annual: up to 600 pages and 30 MB, no OCR), one document at a time inside the
  memory guard's turn. The report is stored in the search index with its pages (its older reports dropped), and the finder's located
  sections (finder.locate) are kept in the shared store: kind KIND, key [region, symbol], the newest report only, bounded by
  finder.TOTAL_CHARS of text.
- a filing that holds no report (a notice, a letter, a scan, no auditor's report and no notes found) is remembered and never read again.

No AI here (builder B's extract.py reads the kept sections). Nothing always-on, nothing on a page view. State is one settings row
(STATE_KEY): the day's count, each company's last look, the filings tried, and the weekly sweep's time. Nothing raises."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from . import finder

KIND = "company:ar_sections"
STATE_KEY = "company:ar_batch"
AR_PER_DAY = 10                      # companies a day (the owner's start: NIFTY 500 first, deck-opened companies first of all)
FRESH_DAYS = 330                     # a located report filed within this long is the year's: the next is not looked for before
LOOK_DAYS = 7                        # ...then the company's filings are looked at weekly until the new report is filed
NONE_DAYS = 30                       # no report filed (or none readable): looked at again after this
LEFT_AGAIN = timedelta(hours=24)     # the exchange turned the read away: tried again after this
COMPANIES_MAX = 1500                 # companies remembered in the state (the oldest looked at dropped first)
TRIED_MAX = 8                        # filings remembered a company as holding no report
SWEEP_EVERY_DAYS = 7
STORED_CHARS = 4_000_000             # a report's text read back from the search index at most


def _db():
    from .... import db
    return db


def _load() -> dict:
    try:
        v = json.loads(_db().get_setting(STATE_KEY) or "null")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, dict) else {}


def _save(st: dict) -> None:
    _db().set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def _age(at: str | None, now: datetime) -> timedelta | None:
    try:
        t = datetime.fromisoformat(str(at))
    except (TypeError, ValueError):
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return now - t


# ---------- the store ----------
def stored(region: str, symbol: str) -> dict | None:
    """The located sections of the company's newest annual report (finder's SCHEMA), or None. A plain read: no network, no AI."""
    from .... import computed
    hit = computed.get(KIND, [region, symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def _put(region: str, symbol: str, value: dict) -> bool:
    from .... import computed
    return computed.put(KIND, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


# ---------- which companies ----------
def opened(now: datetime | None = None) -> list[str]:
    """India's companies whose deck was opened within keep.SWEEP_DAYS (a kept long piece read or written, or a published deck version),
    newest first."""
    from .... import computed
    from ...figures import keep
    now = _now(now)
    cut = (now - timedelta(days=keep.SWEEP_DAYS)).timestamp()
    seen: dict[str, float] = {}
    for kind in (keep.KIND, "company:versions"):
        for e in (computed.index(kind).get("entries") or {}).values():
            label = str(e.get("label") or "")
            t = max(float(e.get("at") or 0), float(e.get("last") or 0))
            if label.startswith("IN:") and len(label) > 3 and t >= cut:
                sym = label[3:]
                seen[sym] = max(seen.get(sym, 0.0), t)
    return [s for s, _ in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]


def is_due(co: dict | None, now: datetime) -> bool:
    """A company's report is due for a look (see the module's note); `co` is its state."""
    if not co:
        return True
    looked = _age(co.get("looked"), now)
    if looked is None:
        return True
    if co.get("status") == "refused":
        return looked >= LEFT_AGAIN
    if co.get("status") == "located" and int(co.get("finder") or 0) < finder.FINDER:
        return True
    filed = _age(co.get("filed"), now)
    if co.get("status") in ("located", "current") and filed is not None and filed < timedelta(days=FRESH_DAYS):
        return False
    if co.get("status") in ("located", "current"):
        return looked >= timedelta(days=LOOK_DAYS)
    return looked >= timedelta(days=NONE_DAYS)


def candidate(now: datetime, st: dict, order: list[str]) -> str | None:
    cos = st.get("co") or {}
    for sym in order:
        if is_due(cos.get(sym), now):
            return sym
    return None


# ---------- one company ----------
def _doc_of(item: dict, meta: dict) -> dict:
    return {"doc_id": None, "url": item["url"], "link": meta.get("link") or item["url"], "title": str(item.get("title") or "")[:200],
            "filed_at": str(item.get("filed_at") or "")[:10], "pages": meta.get("pages"), "sha1": meta.get("sha1"), "year_end": None}


def _is_report(value: dict) -> bool:
    """The text is an annual report's: an independent auditor's report was found, or three notes of the statements were."""
    kinds = {s["kind"] for s in value.get("sections") or []}
    return "auditor_report" in kinds or len(kinds & set(finder.NOTE_KINDS)) >= 3


def _from_index(store, sym: str, doc: dict, now: datetime, region: str = "IN") -> dict | None:
    """Locate the sections from the search index's stored copy (no download)."""
    chunks = store.pages_of(int(doc["id"]), STORED_CHARS)
    d = {"doc_id": int(doc["id"]), "url": doc["url"], "link": doc.get("link") or doc["url"], "title": str(doc.get("title") or "")[:200],
         "filed_at": str(doc.get("filed_at") or "")[:10], "pages": doc.get("pages"), "sha1": None, "year_end": None}
    value = finder.locate(chunks, d, region, sym, now.isoformat(timespec="minutes"))
    return value if _is_report(value) else None


def fill(sym: str, co: dict | None = None, now: datetime | None = None, feed=None, docs=None, store="default", info: dict | None = None,
         put=None) -> dict:
    """One company's newest annual report located (see the module's note). Returns its new state: {"looked", "status" (located | current |
    none | refused | unread), "url", "filed", "finder", "tried", "why", "counted"}. Never raises."""
    from .... import doc_index, doc_store, memguard
    now = _now(now)
    co = dict(co or {})
    tried = list(co.get("tried") or [])
    out = {"looked": now.isoformat(timespec="minutes"), "status": "none", "url": co.get("url"), "filed": co.get("filed"),
           "finder": co.get("finder"), "tried": tried, "why": "", "counted": True}
    put = put or _put
    try:
        store = doc_store.store() if store == "default" else store
        since = (now - timedelta(days=doc_index.AR_DAYS)).date().isoformat()
        # 1. the search index's copy, when it is newer than what is located or the finder's rules changed
        if store is not None:
            doc = store.latest("IN", sym, [doc_index.AR_KIND], since)
            if doc and (doc["url"] != co.get("url") or int(co.get("finder") or 0) < finder.FINDER or co.get("status") != "located"):
                value = _from_index(store, sym, doc, now)
                if value is not None and put("IN", sym, value):
                    out.update(status="located", url=doc["url"], filed=value["doc"]["filed_at"], finder=finder.FINDER, counted=False,
                               why=f"{len(value['sections'])} sections from the search index's copy")
                    return out
        # 2. the exchange's list of the company's filings
        feed = feed if feed is not None else doc_index._feed("filings")
        docs = docs if docs is not None else doc_index._feed("docs")
        if feed is None or docs is None:
            out.update(status="refused", why="no filings reader or document reader is set up")
            return out
        try:
            items = feed.announcements(sym, doc_index.AR_DAYS)
        except Exception as e:
            out.update(status="refused", why=f"the filings list was not read: {str(e)[:100]}")
            return out
        cands = [c for c in doc_index.annual_filings(items, today=now.date().isoformat()) if c["url"] not in tried]
        if not cands:
            out.update(status="none", why="no annual report filed in the last %d days" % doc_index.AR_DAYS)
            return out
        if cands[0]["url"] == co.get("url") and co.get("status") in ("located", "current") and int(co.get("finder") or 0) >= finder.FINDER:
            out.update(status="current", why="the newest report is the one located")
            return out
        reader = doc_index.AnnualReader(docs)
        for c in cands[:doc_index.AR_CANDIDATES]:
            item = {"url": c["url"], "filed_at": str(c["at"])[:10], "title": c.get("title"), "kind": doc_index.AR_KIND}
            reader.refusals = 0
            with memguard.heavy("company annual report"):
                got = doc_index.read_annual(reader, item)
                if got is not None:
                    meta, chunks = got
                    value = finder.locate(chunks, _doc_of(item, meta), "IN", sym, now.isoformat(timespec="minutes"))
                    if _is_report(value):
                        if store is not None:
                            try:
                                doc_id = store.save({**item, **meta, "region": "IN", "symbol": sym, "kind": doc_index.AR_KIND,
                                                     "company": (info or {}).get("company"), "sector": (info or {}).get("sector")}, chunks)
                                value["doc"]["doc_id"] = int(doc_id)
                                doc_index.keep_newest_annual(store, sym, item["url"])
                            except Exception as e:
                                print("company annual report: not stored in the search index:", sym, str(e)[:120])
                    del chunks
            if got is None:
                if reader.refusals:
                    out.update(status="refused", why="the exchange turned the report's download away")
                    return out
                tried.append(c["url"])
                out["why"] = "a filing held no readable report (a letter, a notice or a scan)"
                continue
            if not _is_report(value):
                tried.append(c["url"])
                out["why"] = "a filing's document is not an annual report (no auditor's report or notes found)"
                continue
            if not put("IN", sym, value):
                out.update(status="unread", why="the located sections could not be kept")
                return out
            out.update(status="located", url=c["url"], filed=value["doc"]["filed_at"], finder=finder.FINDER,
                       why=f"{len(value['sections'])} sections located on {value['doc'].get('pages')} pages")
            return out
        out["status"] = "none" if not out["why"] else "unread"
        return out
    except Exception as e:
        out.update(status="unread", why=f"{type(e).__name__}: {str(e)[:100]}")
        return out
    finally:
        out["tried"] = tried[-TRIED_MAX:]


# ---------- the idle turn ----------
def sweep(now: datetime, keep_set: set[str], store="default") -> int:
    """Remove the located sections (and the search index's copy of the report) of companies outside `keep_set` ("IN:TCS") not written
    for keep.SWEEP_DAYS; how many were removed."""
    from .... import computed, doc_index, doc_store
    from ...figures import keep
    cut = (now - timedelta(days=keep.SWEEP_DAYS)).timestamp()
    store = doc_store.store() if store == "default" else store
    gone = 0
    for hk, e in list((computed.index(KIND).get("entries") or {}).items()):
        label = str(e.get("label") or "")
        if label in keep_set or max(float(e.get("at") or 0), float(e.get("last") or 0)) >= cut:
            continue
        if computed.remove(KIND, hk):
            gone += 1
            if store is not None and label.startswith("IN:"):
                doc_index.keep_newest_annual(store, label[3:], "")
    return gone


def due(now: datetime | None = None) -> bool:
    """Something to do this turn: the day's cap is not spent (a located report whose rules changed is not counted, but waits for a
    turn under the cap too, so a finder change never runs past the day's turns)."""
    now = _now(now)
    return int((_load().get("day") or {}).get(now.date().isoformat(), 0)) < AR_PER_DAY


def tick(now: datetime | None = None, order: list[str] | None = None, fill_fn=None, keep_set: set[str] | None = None) -> dict:
    """One idle turn's work: {"annual": "TCS", "status", "why"} or {}. Leader only."""
    from .... import leader
    now = _now(now)
    try:
        if not leader.leading():
            return {}
        st = _load()
        day = now.date().isoformat()
        used = int((st.get("day") or {}).get(day, 0))
        if used >= AR_PER_DAY:
            return {}
        swept = _age(st.get("swept_at"), now)
        changed = False
        if swept is None or swept >= timedelta(days=SWEEP_EVERY_DAYS):
            from ...figures import upkeep
            ks = keep_set if keep_set is not None else upkeep.nifty500() | {f"IN:{s}" for s in opened(now)}
            if ks:                                   # never sweep on an empty NIFTY 500 read
                gone = sweep(now, ks)
                if gone:
                    print(f"company annual reports: {gone} companies' located sections swept")
            st["swept_at"] = now.isoformat(timespec="minutes")
            changed = True
        info: dict[str, dict] = {}
        if order is None:
            from .... import doc_index
            try:
                cos = doc_index.universe("IN")
            except Exception:
                cos = []
            info = {c["symbol"]: c for c in cos}
            order = doc_index.annual_universe(opened(now), cos)
        sym = candidate(now, st, order)
        if not sym:
            if changed:                              # nothing due: the settings row is written only when the sweep ran
                _save(st)
            return {}
        cos = dict(st.get("co") or {})
        got = (fill_fn or fill)(sym, cos.get(sym), now, info=info.get(sym))
        counted = bool(got.pop("counted", True))
        cos[sym] = got
        st["co"] = dict(sorted(cos.items(), key=lambda kv: str(kv[1].get("looked") or ""))[-COMPANIES_MAX:])
        st["day"] = {day: used + (1 if counted else 0)}
        _save(st)
        return {"annual": sym, "status": got.get("status"), "why": got.get("why")}
    except Exception as e:
        print("company annual reports: not done:", type(e).__name__, str(e)[:100])
        return {}
