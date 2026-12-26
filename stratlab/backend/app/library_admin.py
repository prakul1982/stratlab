"""/admin/stored: Admin → Decks and library (R19, owner 7 Nov: "make a tab in admin too where i can see all the data").

Everything kept once for every user in one view: the shared store's kinds (computed.py: counts, sizes, hits, hit rate, refreshes and by
which plans, oldest and newest, the work the hits saved), the theme library row by row (search, market, members, last read, times
searched, size; Refresh now and Remove), the other shared data the app already keeps in the database (company pages, deep dives,
results, ...: counts and sizes by prefix), and how many saved searches people keep, by kind (counts only, nobody's content)."""
import re
import threading
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import admin, computed, db, market_store
from .kite_service import IST
from .responses import err

router = APIRouter(prefix="/admin/stored", tags=["admin"])       # (/admin/library is the strategy library's moderation queue)

# the shared data kept before the store, by app_settings prefix: what it is, for the table
STORED = (("stocks:", "Company pages"), ("deep:", "Company analyses"), ("audit:", "Company checks"), ("results:", "Results calendar and past results"),
          ("bizupd:", "Business updates"), ("deals:", "Bulk and block deals"), ("corpact:", "Corporate actions"), ("shp:", "Shareholding"),
          ("redflags:", "Red flags"), ("screens:index:", "Screener index"), ("ipo:", "IPOs"), ("breadth:", "Market breadth"),
          ("theme:evidence:", "Company descriptions (themes)"), ("theme:hist:", "Theme valuation history"), ("mfnav:", "Mutual fund NAVs"),
          ("mfsch:", "Mutual fund schemes (AMFI's lists)"), ("mfport:", "Fund houses' monthly portfolios"), ("mfbook:", "Fund houses' files, everything else in them"), ("mfter:", "Mutual fund costs (TER)"))


class RowReq(BaseModel):
    kind: str = Field(..., max_length=40)
    id: str = Field(..., min_length=6, max_length=40)


def _prefix_stats(prefix: str) -> dict:
    """Count, size, oldest and newest of one prefix: on the market database in one query; on the main one, keys and dates only."""
    ms = market_store.store()
    if ms is not None and market_store.covers_prefix(prefix):
        try:
            return ms.prefix_stats(prefix)
        except Exception as e:
            print("library: prefix not counted:", prefix, type(e).__name__, str(e)[:100])
            return {"entries": None, "bytes": None, "oldest": None, "newest": None}
    rows, after = [], ""
    try:
        while True:                 # by key, a page at a time (the server caps one read); no values read
            qy = db.sb().table("app_settings").select("key,updated_at").like("key", prefix + "%")
            got = (qy.gt("key", after) if after else qy).order("key").limit(1000).execute().data or []
            rows += got
            if len(got) < 1000:
                break
            after = got[-1]["key"]
    except Exception:
        rows = []
    dates = sorted(str(r.get("updated_at") or "") for r in rows if r.get("updated_at"))
    return {"entries": len(rows), "bytes": None, "oldest": dates[0] if dates else None, "newest": dates[-1] if dates else None}


def saved_counts() -> list[dict] | None:
    """People's saved searches by kind (counts only), from the saved-searches feature when it is there; None before."""
    for name in ("saved_searches", "saved"):
        try:
            mod = __import__(f"app.{name}", fromlist=["counts_by_kind"])
        except Exception:
            continue
        fn = getattr(mod, "counts_by_kind", None)
        if callable(fn):
            try:
                got = fn() or {}
                got = got.get("kinds") if isinstance(got.get("kinds"), dict) else got      # (live, 23 Dec: "not counted: int() argument ... not 'dict'")
                return [{"kind": k, "count": int(v)} for k, v in sorted(got.items())]
            except Exception as e:
                print("library: saved searches not counted:", type(e).__name__, str(e)[:100])
                return None
    return None


def _themes(q: str = "", region: str = "") -> list[dict]:
    """The theme library's rows. `current`: kept under today's membership rules, so a search can be served it; a row kept under older rules
    is never served (theme_library.find reads only the current rules' rows) and says so, instead of reading as one people get (lane upd1)."""
    from .intel import theme_base, theme_library
    rows = computed.entries(theme_library.KIND, q, region)
    for r in rows:
        m = r.get("meta") or {}
        r.update(q=m.get("q"), aliases=m.get("aliases") or [], members=m.get("members"), searched=r.get("hits") or 0,
                 refreshing=bool(theme_library.refreshing(r.get("region") or "", m.get("q") or "")),
                 current=m.get("rules") == theme_base.RULES)
    rows.sort(key=lambda r: not r["current"])            # the rows people are served first, each group newest first
    return rows


def flagged_placements(region: str = "") -> list[dict]:
    """deck105 (owner, 2 Dec): the placements the AI map made that the company's own business words don't fit (theme_data.off_layer), kept
    out of their layer's figures until the theme is re-mapped: one row per company, with the library row to re-map it (the same "Refresh now"
    the theme's row has). Read from the newest kept dive's small `flagged` list (no dive is opened); bounded by the library."""
    from .intel import theme_library
    ents = computed.index(theme_library.DIVE).get("entries") or {}
    newest: dict[tuple, dict] = {}
    for e in (x for x in ents.values() if isinstance(x, dict)):
        m = e.get("meta") or {}
        if not m.get("flagged") or (region and e.get("region") != region):
            continue
        k = (e.get("region"), m.get("q"))
        if k not in newest or float(e.get("at") or 0) > float(newest[k].get("at") or 0):
            newest[k] = e
    themes = {(t.get("region"), (t.get("meta") or {}).get("q")): t for t in computed.entries(theme_library.KIND, "", region)}
    out = []
    for (reg, q), e in newest.items():
        t = themes.get((reg, q))
        for x in e["meta"]["flagged"]:
            out.append({"theme": e.get("label") or q, "region": reg, "theme_id": (t or {}).get("id"), "symbol": x.get("symbol"), "name": x.get("name"),
                        "layer": x.get("layer"), "why": x.get("why")})
    out.sort(key=lambda r: (str(r["theme"]).lower(), str(r["symbol"])))
    return out[:200]


def description_strangers(region: str = "", limit: int = 200) -> list[dict]:
    """acc123 (owner, 3 Dec: Jupiter Wagons' stored description was another company's, CEBBCO): the companies whose stored description opens on
    another, fully named company (theme_base.names_stranger: no word of the company's own name, no change of name said). Read from the
    stored descriptions (the theme:evidence store) with the names of the stored index; the description's own words are as stored, so this
    lists what was kept before the rule too. One row per company: market, symbol, name, the company the words name."""
    import json as _json
    from .intel import theme_base, theme_routes
    out = []
    for reg in ([region] if region in ("IN", "US") else ["IN", "US"]):
        for key, val in db.all_settings_with_prefix(f"theme:evidence:{reg}:"):
            try:
                rec = _json.loads(val)
            except (TypeError, ValueError):
                continue
            about = " ".join(str((rec or {}).get("about") or "").split()) if isinstance(rec, dict) else ""
            sym = key.rsplit(":", 1)[-1]
            if not about or about.startswith("From its own filings:"):
                continue
            nm = theme_routes._index_name(reg, sym)
            first = re.split(theme_base._NOT_END + r"(?<=[.;!?])\s+(?=[A-Z“\"(])", about, maxsplit=1)[0]
            named = theme_base.names_stranger(first, nm) if nm else ""
            if named:
                out.append({"region": reg, "symbol": sym, "name": nm, "names": named, "opening": theme_routes.opening_of(about)})
    out.sort(key=lambda r: (r["region"], r["symbol"]))
    return out[:limit]


def missing_must_consider(region: str = "") -> list[dict]:
    """deck119 (LIVE20A-011): the must-consider companies (stored index/ETF lists, a quarter of revenue in the theme's segment) that a theme's
    newest kept dive does not hold in its map: one row per company and theme, from the dive's small `missing` list (no dive is opened). The
    deck pipeline adds each as a candidate on the theme's next run (must_consider.with_must), so a row leaves this list once it has been read."""
    from .intel import theme_library
    ents = computed.index(theme_library.DIVE).get("entries") or {}
    newest: dict[tuple, dict] = {}
    for e in (x for x in ents.values() if isinstance(x, dict)):
        m = e.get("meta") or {}
        if not m.get("missing") or (region and e.get("region") != region):
            continue
        k = (e.get("region"), m.get("q"))
        if k not in newest or float(e.get("at") or 0) > float(newest[k].get("at") or 0):
            newest[k] = e
    themes = {(t.get("region"), (t.get("meta") or {}).get("q")): t for t in computed.entries(theme_library.KIND, "", region)}
    out = []
    for (reg, q), e in newest.items():
        t = themes.get((reg, q))
        for x in e["meta"]["missing"]:
            out.append({"theme": e.get("label") or q, "region": reg, "theme_id": (t or {}).get("id"), "symbol": x.get("symbol"), "name": x.get("name"),
                        "source": x.get("source"), "why": x.get("why")})
    out.sort(key=lambda r: (str(r["theme"]).lower(), str(r["symbol"])))
    return out[:200]


DECKS_SHOWN = 60                 # the newest kept theme decks listed with their publication check


def deck_served(meta: dict, at_iso: str | None, now: datetime | None = None) -> str | None:
    """Why a kept theme deck is no longer the file people get, or None when it is: a deck is kept for the India day it was made on, under the
    versions of the rules, the deck, the dive's sentences and the sector figures it was made with (theme_routes.theme_dive_deck's key and
    computed.VERSIONS), so a deck from an earlier day or older code is only a record of what was sent (lane upd1: Admin listed them all alike)."""
    if (meta or {}).get("versions") != computed.versions("deck:theme"):
        return "older version"
    try:
        made = datetime.fromisoformat(str(at_iso)).astimezone(IST).date()
    except (TypeError, ValueError):
        return "older version"
    return None if made == (now or datetime.now(IST)).astimezone(IST).date() else "earlier day"


def _decks(q: str = "", region: str = "") -> list[dict]:
    """The kept theme decks, newest first, each with its publication gate's result (R27: pass or fail per item, what was dropped); a deck
    kept before the gate existed says so (no result). `stale`: why it is no longer the file people get (deck_served), None when it is."""
    rows = []
    for r in computed.entries("deck:theme", q, region)[:DECKS_SHOWN]:
        g = (r.get("meta") or {}).get("gate") or None
        rows.append({"id": r["id"], "label": r.get("label"), "region": r.get("region"), "at": r.get("at"), "size": r.get("size"), "hits": r.get("hits") or 0,
                     "gate": g if isinstance(g, dict) and g.get("items") else None, "stale": deck_served(r.get("meta") or {}, r.get("at"))})
    return rows


def old_decks() -> list[str]:
    """The kept theme decks nobody is served any more (deck_served: an earlier day's, or made by older code), by id: a deck is kept for
    the India day it was made on, so each day's leaves one behind for good (storage_clean removes them at night). Never the sample deck every visitor
    is offered, however old (Release 229, 25 Dec 2026: the cleaner took the last one, and /sample-deck had none for nine hours)."""
    from . import sample_deck
    offered = (sample_deck.chosen() or {}).get("id")
    return [hk for hk, e in computed.index("deck:theme")["entries"].items() if hk != offered and deck_served(e.get("meta") or {}, computed._iso(e.get("at")))]


@router.get("")
def library_view(q: str = "", region: str = "", _=Depends(admin.admin_profile)):
    stored = [{"prefix": p, "label": label, **_prefix_stats(p)} for p, label in STORED]
    reg = region if region in ("IN", "US") else ""
    decks = computed.entries("deck:theme", q[:80], reg, limit=100_000)
    return {"stores": computed.stats(), "themes": _themes(q[:80], reg), "flagged": flagged_placements(reg), "missing": missing_must_consider(reg), "decks": _decks(q[:80], reg), "stored": stored,
            "saved": saved_counts(),
            # admin90: the list shows the newest DECKS_SHOWN; how many match in all, and how many of every kept deck nobody gets any more
            "decks_total": len(decks), "decks_old": len(old_decks())}


@router.get("/description-strangers")
def library_description_strangers(region: str = "", _=Depends(admin.admin_profile)):
    """acc123: the companies whose stored description names a different company (description_strangers); a read of every stored description,
    so its own request, not part of the library's view."""
    rows = description_strangers(region if region in ("IN", "US") else "")
    return {"rows": rows, "n": len(rows)}


@router.post("/remove-old-decks")
def library_remove_old_decks(_=Depends(admin.admin_profile)):
    """Admin's "Remove old decks" (admin90): every kept theme deck that is no longer the file people get (old_decks) is removed; the
    decks people are served now stay. Bounded by what is kept; pressed by the owner, no job of its own."""
    ids = old_decks()
    removed = sum(1 for hk in ids if computed.remove("deck:theme", hk))
    return {"removed": removed, "of": len(ids)}


class KindReq(BaseModel):
    kind: str = Field(..., max_length=40)


@router.post("/remove-kind")
def library_remove_kind(req: KindReq, _=Depends(admin.admin_profile)):
    """admin209: Admin's "Remove all" for a kind that is no longer used (computed.RETIRED only): one bounded batch a request
    (computed.REMOVE_BATCH), its index written once; the page asks again until nothing is left. The nightly cleaner removes them too (storage_clean)."""
    if req.kind not in computed.RETIRED:
        err(400, "bad_kind", "Only a kind that is no longer used can be removed whole.")
    try:
        return computed.remove_batch(req.kind)
    except Exception as e:
        print("library: kind not removed:", req.kind, type(e).__name__, str(e)[:120])
        err(503, "not_removed", "The store didn't answer. What was removed so far stays removed; press Remove all again to carry on.")


@router.get("/entries")
def library_entries(kind: str, q: str = "", region: str = "", _=Depends(admin.admin_profile)):
    if kind not in computed.LABELS:
        err(400, "bad_kind", "That isn't one of the stored kinds.")
    return {"kind": kind, "rows": computed.entries(kind, q[:80], region if region in ("IN", "US") else "")}


def _refresh_theme(profile: dict, region: str, name: str, q: str) -> None:
    """Admin's Refresh now for a stored theme, behind the request: the AI map written again, checked, described and kept for everyone.
    If anything fails, the stored read stays as it was."""
    from .intel import routes as R, theme_library, theme_routes
    theme_library.mark_refreshing(region, name, by="admin")
    try:
        R.sector_map(profile, region, q, refresh=True)
        j = theme_routes.job_of(("map", region, " ".join(q.split())[:80].lower()))
        if j is not None:
            j["done"].wait(180)
        if not theme_library.keep(region, q, R.sector_payload(profile, region, q, False, wait=True), by="admin"):
            theme_library.mark_refreshing(region, name, False)
    except Exception as e:
        print("library: theme not refreshed:", name, type(e).__name__, str(e)[:120])
        theme_library.mark_refreshing(region, name, False)


@router.post("/refresh")
def library_refresh(req: RowReq, profile=Depends(admin.admin_profile)):
    """Refresh now: a theme is written again behind the request (the row says "Refreshing" until it's in); any other stored result is
    removed, so the next person who opens it gets it worked out afresh and kept again."""
    if req.kind not in computed.LABELS:
        err(400, "bad_kind", "That isn't one of the stored kinds.")
    if req.kind != "theme":
        return {"ok": computed.remove(req.kind, req.id), "refreshing": False}
    e = computed.index("theme")["entries"].get(req.id)
    if e is None:
        err(404, "not_found", "That theme isn't in the library any more.")
    stored = computed.get_hk("theme", req.id) or {}
    q = (stored.get("value") or {}).get("q") or (e.get("meta") or {}).get("q") or e.get("label") or ""
    threading.Thread(target=_refresh_theme, args=(profile, e.get("region") or "IN", (e.get("meta") or {}).get("q") or "", q),
                     name="library-refresh", daemon=True).start()
    return {"ok": True, "refreshing": True}


@router.post("/remove")
def library_remove(req: RowReq, _=Depends(admin.admin_profile)):
    if req.kind not in computed.LABELS:
        err(400, "bad_kind", "That isn't one of the stored kinds.")
    return {"ok": computed.remove(req.kind, req.id)}
