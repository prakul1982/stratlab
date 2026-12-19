"""D: "What changed since the last deck" and the results-day note (company plan section 4 row 21, phase 4; research-picks pick 2).

A diff of the company's two latest published versions, never a new read (theme intel/theme_changes.py's pattern: a compact snapshot of
the version before, the new one set against it, the last few kept, bounded):
- new results: the latest quarter against the quarter before it and the same quarter a year before, when the newer version holds a
  quarter the older one did not (the stored page's quarters, or the results filing in XBRL when it holds a later quarter on the same
  basis: then all three quarters are the filing's);
- promises settled: a promise of the management report card pending or not checked before, met or missed now (counts and rows, never a
  score);
- checks of the filings that stand out now and did not, or stood out and do not any more (for COMPANY_FLAGS_AUDIENCE only: `for_audience`);
- the holding by category and the promoter pledge, when a later shareholding quarter is stored;
- rating actions filed since;
- the industry's own measures (business updates, sector figures) with a later period;
- the results filing since the older version (its date, title and link).
No AI in the diff. A results-day note may carry one short AI line (`summary_line`): no figure and none of the advice line's banned words,
within the deck reads' daily budget; it is the note's only, never the deck's.

What is kept (the shared store, app/computed.py; bounded, nothing always-on):
- VERSIONS_KIND [region, symbol]: the last VERSIONS_KEEP published versions, newest first, each {"key", "base", "at", "grade", "snapshot"}
  (`note_published`, from serve.keep when the publish pointer moves); a model kept under a version's key that falls off the list is
  removed from the store unless the good or the publish pointer names it (`_drop_model`), so a company keeps at most a few models;
- KIND [region, symbol]: {"schema", "card": the latest published version's card, "notes": the last NOTES_KEEP results-day notes}: what
  builder A's Portfolio X-ray and a later sender read (`latest_card`, `latest_note`, `note_text`).

A build (serve.build) picks the version to diff against (`previous`: the newest kept version whose inputs differ from the build's), sets
`model.changes` to the card and names the version in `header.input_hashes["changes"]`, so a new card is a new model key and nothing stale
is served. A company with no earlier version has no card and no page.

Results day (`results_tick`, the theme re-check's idle turn, leader only, inside the memory guard's turn): a company with a published
version whose results filing the results calendar has seen (results.py: the row's "out", stored by its own refresh) since its last note
gets its results XBRL read (figures/results_xbrl.refresh, the reader the filings upkeep already runs, its own caps) and a build from what
is stored; the card of that build against its last published version is kept as the dated note, at most NOTES_PER_DAY a day. When the
build does not hold the new quarter yet, the note is kept "waiting" and tried again RETRY_HOURS later, for NOTE_DAYS. Nothing is sent:
`note_text` gives the words a sender (email, Telegram) would send once the owner allows it."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

SCHEMA = "company-changes/1"
STORE_SCHEMA = "company-changes-store/1"
NOTE_SCHEMA = "company-results-note/1"
KIND = "company:changes"
VERSIONS_KIND = "company:versions"
VERSIONS_KEEP = 2
NOTES_KEEP = 2
SNAP_QUARTERS = 5
PROMISES_MAX = 80
RATINGS_MAX = 40
ROWS_MAX = 8                    # rows of a list a card keeps (its counts stay whole)
HOLD_MIN_PTS = 0.1              # a category's holding counted as changed: a tenth of a point or more (the promoter's always shown)
RATING_SLACK_DAYS = 7           # a rating filed up to this long before the older version and read only since is still new
CATEGORIES = ("promoter", "fii", "dii", "govt", "public")
CAT_WORDS = {"promoter": "Promoter group", "fii": "Foreign institutions", "dii": "Domestic institutions", "govt": "Government",
             "public": "Public"}
RESULT_LINES = (("sales", "Sales", "amt"), ("profit", "Net profit", "amt"), ("opm", "Operating margin", "pct"), ("eps", "EPS", "price"))
SETTLED = ("met", "missed")
OPEN = ("pending", "unchecked")
# results day
NOTES_PER_DAY = 20
NOTE_DAYS = 3                   # a results filing looked for this many days after its day
RETRY_HOURS = 3
SCAN = 400                      # companies with a kept version looked at a turn
STATE_KEY = "company:results_notes"
BUILD_WAIT = 60.0               # seconds a note's build waits for another build to end
SUMMARY_WORDS = 28
SUMMARY_CHARS = 200


# ---------- the snapshot (pure) ----------
def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float("inf") else None


def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" else None


def results_quarters(model) -> tuple[str, str, list[dict]]:
    """(source, basis, quarters oldest first, each {"label", "end", "sales", "profit", "opm", "eps"}): the stored page's quarters, or the
    results filing's (XBRL) when it holds a later quarter on the same basis (then only the filing's, so one source is set against itself)."""
    qs = model.quarterly
    page = [{"label": q.label, "end": q.period_end, "sales": _num(q.sales), "profit": _num(q.profit), "opm": _num(q.opm), "eps": _num(q.eps)}
            for q in qs.quarters if q.period_end and q.state == "ok"]
    last = page[-1]["end"] if page else ""
    filed = []
    rf = model.results_filed
    for f in (rf.quarters if rf is not None else []):
        if f.months != 3 or f.basis != qs.basis or not f.period_end:
            continue

        def v(*lines):
            for ln in lines:
                fv = f.lines.get(ln)
                if fv is not None and fv.usable():
                    return _num(fv.value)
            return None
        from ..theme_engine.docs import fmt
        filed.append({"label": f.label or fmt.month(f.period_end), "end": f.period_end, "sales": v("revenue"),
                      "profit": v("profit_owners", "profit"), "opm": None, "eps": v("eps")})
    filed.sort(key=lambda q: q["end"])
    if filed and filed[-1]["end"] > last and filed[-1]["sales"] is not None:
        return "results_filing", qs.basis, filed
    return "page", qs.basis, page


def _latest_holding(model) -> dict | None:
    xs = [q for q in model.ownership.quarters if q.period_end]
    if not xs:
        return None
    q = max(xs, key=lambda q: q.period_end)
    from ..theme_engine.docs import fmt
    return {"end": q.period_end, "label": fmt.month(q.period_end), **{c: _num(getattr(q, c)) for c in CATEGORIES}}


def _latest_pledge(model) -> dict | None:
    xs = [p for p in model.ownership.pledge if p.period_end and p.state == "ok" and p.pledge_pct is not None]
    if not xs:
        return None
    p = max(xs, key=lambda p: p.period_end)
    from ..theme_engine.docs import fmt
    return {"end": p.period_end, "label": p.label or fmt.month(p.period_end), "pct": _num(p.pledge_pct)}


def _lens_latest(model) -> list[dict]:
    out = []
    for k in model.lens.kpis:
        vals = [fv for fv in k.values if fv.usable() and fv.period.end]
        if not vals:
            continue
        fv = max(vals, key=lambda x: x.period.end)
        from ..theme_engine.docs import fmt
        out.append({"id": k.id, "name": k.name or k.id, "unit": k.unit or fv.unit, "end": fv.period.end,
                    "label": fmt.month(fv.period.end), "value": _num(fv.value), "source": fv.source.kind})
    return out


def _rating_key(r) -> str:
    return "|".join(str(x or "") for x in (r.get("date"), r.get("agency"), r.get("instrument"), r.get("action"), r.get("rating")))


def snapshot(model) -> dict:
    """The compact facts of one version the next one is set against (a few KB; pure in the model)."""
    from .flags import rules as RL
    h = model.header
    src, basis, qs = results_quarters(model)
    rules = RL.by_id()
    return {
        "v": 1, "name": h.name, "date": _day(h.built_at), "figures_as_of": _day(h.figures_as_of),
        "quarter_end": qs[-1]["end"] if qs else None, "quarters": qs[-SNAP_QUARTERS:], "results_source": src, "basis": basis,
        "promises": [{"what": p.what[:200], "said_on": p.said_on, "period": p.period, "result": p.result}
                     for p in model.management.promises][:PROMISES_MAX],
        "flags": [{"id": f.id, "group": f.group, "period": f.period.label, "out": RL.stands_out(f, rules.get(f.id)),
                   "name": (rules.get(f.id) or {}).get("name") or f.id.replace("_", " ").capitalize()} for f in model.flags],
        "holding": _latest_holding(model), "pledge": _latest_pledge(model),
        "ratings": [_rating_key({"date": r.date, "agency": r.agency, "instrument": r.instrument, "action": r.action, "rating": r.rating})
                    for r in model.ratings][:RATINGS_MAX],
        "lens": _lens_latest(model),
    }


# ---------- the diff (pure) ----------
def _chg(now, then, kind: str):
    if now is None or then is None:
        return None
    if kind == "pts":
        return round(now - then, 6)
    if then == 0 or (then < 0 < now) or (now < 0 < then) or then < 0:
        return None                     # a change on a negative or nil base is not meaningful (printed as a dash)
    return round((now / then - 1) * 100, 6)


def _year_before(end: str) -> str:
    d = date.fromisoformat(end)
    try:
        return d.replace(year=d.year - 1).isoformat()
    except ValueError:                  # 29 Feb
        return (d.replace(day=28, year=d.year - 1)).isoformat()


def _results(model, prev: dict) -> dict | None:
    src, basis, qs = results_quarters(model)
    if not qs:
        return None
    now = qs[-1]
    if prev.get("quarter_end") and now["end"] <= prev["quarter_end"]:
        return None
    before = qs[-2] if len(qs) >= 2 else None
    ya_end = _year_before(now["end"])
    ago = next((q for q in qs if q["end"][:7] == ya_end[:7]), None)
    rows = []
    unit = _amount_unit(model)
    for line, name, kind in RESULT_LINES:
        v = now.get(line)
        if v is None:
            continue
        ck = "pts" if kind == "pct" else "pct"
        p, a = (before or {}).get(line), (ago or {}).get(line)
        rows.append({"line": line, "name": name, "unit": "%" if kind == "pct" else unit if kind == "amt" else _price_unit(model),
                     "now": v, "prev": p, "year_ago": a, "qoq": _chg(v, p, ck), "yoy": _chg(v, a, ck), "change_kind": ck})
    if not rows:
        return None
    return {"quarter": now["label"], "end": now["end"], "prev_quarter": before["label"] if before else None,
            "year_ago_quarter": ago["label"] if ago else None, "source": src, "basis": basis, "rows": rows}


def _amount_unit(model) -> str:
    from .docs import refs as R
    return R.amount_unit(model)


def _price_unit(model) -> str:
    from .docs import refs as R
    return R.price_unit(model)


def _promises(model, prev: dict) -> list[dict]:
    before = {(p.get("what"), p.get("said_on"), p.get("period")): p.get("result") for p in prev.get("promises") or []}
    out = []
    for p in model.management.promises:
        if p.result not in SETTLED:
            continue
        was = before.get((p.what[:200], p.said_on, p.period))
        if was in SETTLED:
            continue
        if was is None and not before:
            continue                    # the report card first read since the older version: nothing to set it against
        out.append({"what": p.what, "said_on": p.said_on, "period": p.period, "target": p.target, "actual": p.actual,
                    "result": p.result, "was": was or "new"})
    return out


def _flags(model, prev: dict) -> dict:
    from .flags import rules as RL
    rules = RL.by_id()
    before = {f["id"]: f for f in prev.get("flags") or []}
    now = {f.id: f for f in model.flags}
    new, cleared = [], []
    for f in model.flags:
        if RL.stands_out(f, rules.get(f.id)) and not (before.get(f.id) or {}).get("out"):
            new.append({"id": f.id, "name": (rules.get(f.id) or {}).get("name") or f.id.replace("_", " ").capitalize(), "group": f.group,
                        "period": f.period.label})
    for fid, b in before.items():
        f = now.get(fid)
        if b.get("out") and f is not None and not RL.stands_out(f, rules.get(fid)):
            cleared.append({"id": fid, "name": b.get("name") or fid, "group": b.get("group") or f.group})
    return {"new": new, "cleared": cleared}


def _holding(model, prev: dict) -> dict | None:
    now, then = _latest_holding(model), prev.get("holding")
    if not now or not then or now["end"] <= (then.get("end") or ""):
        return None
    rows = []
    for c in CATEGORIES:
        a, b = then.get(c), now.get(c)
        if a is None or b is None:
            continue
        pts = round(b - a, 6)
        if c == "promoter" or abs(pts) >= HOLD_MIN_PTS:
            rows.append({"category": c, "name": CAT_WORDS[c], "from": a, "to": b, "pts": pts})
    return {"quarter": now["label"], "since_quarter": then.get("label"), "rows": rows} if rows else None


def _pledge(model, prev: dict) -> dict | None:
    now, then = _latest_pledge(model), prev.get("pledge")
    if not now or not then or now["end"] <= (then.get("end") or ""):
        return None
    pts = round(now["pct"] - then["pct"], 6)
    if abs(pts) < 0.01:
        return None
    return {"quarter": now["label"], "since_quarter": then.get("label"), "from": then["pct"], "to": now["pct"], "pts": pts}


def _ratings(model, prev: dict) -> list[dict]:
    had = set(prev.get("ratings") or [])
    since = _day(prev.get("date"))
    floor = (date.fromisoformat(since) - timedelta(days=RATING_SLACK_DAYS)).isoformat() if since else ""
    out = []
    for r in model.ratings:
        d = {"date": r.date, "agency": r.agency, "instrument": r.instrument, "action": r.action, "rating": r.rating}
        if _rating_key(d) in had or (floor and str(r.date or "") < floor):
            continue
        url = r.source_ref.ref if r.source_ref is not None and str(r.source_ref.ref or "").startswith("http") else ""
        out.append({**d, "previous": r.previous, "outlook": r.outlook, "url": url})
    out.sort(key=lambda x: str(x["date"] or ""), reverse=True)
    return out


def _business(model, prev: dict) -> list[dict]:
    before = {k["id"]: k for k in prev.get("lens") or []}
    out = []
    from .model.build import VALUATION_NAMES
    for k in _lens_latest(model):
        b = before.get(k["id"])
        if not b or k["end"] <= (b.get("end") or ""):
            continue
        # chg197: a market multiple (P/E, P/B, EV/EBITDA, dividend yield) is dated by each day's close, so a later day is never a later
        # figure of the industry's own measures (HDFCBANK's 19 Dec deck: "P/B 2.2x in Dec 2026; the last deck had 2.2x in Dec 2026");
        # and a measure whose reading and period read the same as the last deck's has nothing for the reader to see
        if k["id"] in VALUATION_NAMES or (k["label"] == b.get("label") and _num(b.get("value")) == k["value"]):
            continue
        ck = "pts" if k["unit"] in ("%",) else "pct"
        out.append({"id": k["id"], "name": k["name"], "unit": k["unit"], "period": k["label"], "end": k["end"], "value": k["value"],
                    "since_period": b.get("label"), "since_value": b.get("value"), "change": _chg(k["value"], _num(b.get("value")), ck),
                    "change_kind": ck, "source": k["source"]})
    return out


def _filing(model, since: str | None) -> dict | None:
    got = [e for e in model.events if (e.category == "results" or e.kind == "results_filed") and _day(e.date)
           and (not since or _day(e.date) > since)]
    if not got:
        return None
    e = max(got, key=lambda e: e.date)
    url = e.source.ref if e.source is not None and str(e.source.ref or "").startswith("http") else ""
    return {"date": _day(e.date), "title": e.label or e.text or "Financial results", "url": url}


def card(model, prev: dict, prev_key: str = "", kind: str = "deck", to_key: str = "", on: str | None = None) -> dict:
    """The card of `model` against the older version's snapshot `prev` (see the module's note). Pure: the same model and snapshot give the
    same card. `on`: the card's date (a results-day note: the filing's day); else the newer version's latest filing or figures date, never
    before the older version's."""
    h = model.header
    since = _day(prev.get("date"))
    res = _results(model, prev)
    prom = _promises(model, prev)
    fl = _flags(model, prev)
    hold = _holding(model, prev)
    pl = _pledge(model, prev)
    rat = _ratings(model, prev)
    biz = _business(model, prev)
    fil = _filing(model, since)
    if on:
        when = on
    else:
        ds = [d for d in (_day(h.latest_filing_at), _day(h.figures_as_of), since) if d]
        when = max(ds) if ds else None
    counts = {"results": 1 if res else 0, "promises_met": sum(1 for p in prom if p["result"] == "met"),
              "promises_missed": sum(1 for p in prom if p["result"] == "missed"), "flags_new": len(fl["new"]),
              "flags_cleared": len(fl["cleared"]), "holding": len((hold or {}).get("rows") or []), "pledge": 1 if pl else 0,
              "ratings": len(rat), "business": len(biz)}
    counts["total"] = sum(counts.values())
    return {"schema": SCHEMA, "region": h.region, "symbol": h.symbol, "name": h.name, "kind": kind, "date": when, "since": since,
            "from_key": prev_key, "to_key": to_key, "results": res, "promises": prom[:ROWS_MAX],
            "flags": {"new": fl["new"][:ROWS_MAX], "cleared": fl["cleared"][:ROWS_MAX]}, "holding": hold, "pledge": pl,
            "ratings": rat[:ROWS_MAX], "business": biz[:ROWS_MAX], "filing": fil, "counts": counts, "summary": None}


def empty(c: dict | None, audience: str = "") -> bool:
    """Whether a card says nothing a reader of `audience` is shown (its flags count only for COMPANY_FLAGS_AUDIENCE)."""
    if not c:
        return True
    k = dict(c.get("counts") or {})
    if not _flags_allowed(audience):
        k["flags_new"] = k["flags_cleared"] = 0
    return not any(v for n, v in k.items() if n != "total")


def _flags_allowed(audience: str) -> bool:
    from .docs.sections import flags as FLP
    return FLP.allowed(audience)


def for_audience(c: dict | None, audience: str = "") -> dict | None:
    """The card as a reader of `audience` sees it: the checks of the filings (new or cleared) only for COMPANY_FLAGS_AUDIENCE."""
    if not c or _flags_allowed(audience):
        return c
    out = dict(c)
    out["flags"] = {"new": [], "cleared": []}
    k = dict(out.get("counts") or {})
    k["total"] = int(k.get("total") or 0) - int(k.get("flags_new") or 0) - int(k.get("flags_cleared") or 0)
    k["flags_new"] = k["flags_cleared"] = 0
    out["counts"] = k
    return out


# ---------- the versions kept, and the build's previous one ----------
def _get(kind: str, r: str, sym: str, store=None) -> dict | None:
    if store is not None and hasattr(store, "backend") and not _computed_backend(store):
        got = store.backend.get(kind, f"{r}:{sym}")
        return got.get("v") if isinstance(got, dict) and isinstance(got.get("v"), dict) else None
    from .. import computed
    hit = computed.get(kind, [r, sym], count=False)
    v = hit.get("value") if isinstance(hit, dict) else None
    return v if isinstance(v, dict) else None


def _put(kind: str, r: str, sym: str, value: dict, store=None) -> None:
    if store is not None and hasattr(store, "backend") and not _computed_backend(store):
        store.backend.put(kind, f"{r}:{sym}", {"v": value}, label=f"{r}:{sym}", region=r)
        return
    from .. import computed
    computed.put(kind, [r, sym], value, label=f"{r}:{sym}", region=r)


def _computed_backend(store) -> bool:
    from ..theme_engine.store import ComputedBackend
    return isinstance(getattr(store, "backend", None), ComputedBackend)


def versions(r: str, sym: str, store=None) -> list[dict]:
    got = _get(VERSIONS_KIND, r, sym, store) or {}
    return [v for v in got.get("versions") or [] if isinstance(v, dict) and v.get("key")][:VERSIONS_KEEP]


def previous(kept: list[dict], base: str) -> dict | None:
    """The version a build of inputs `base` is set against: the newest kept one made from other inputs (a rebuild of the same inputs gives
    the same card)."""
    return next((v for v in kept if v.get("base") and v.get("base") != base and isinstance(v.get("snapshot"), dict)), None)


def attach(model, prev: dict | None, base: str):
    """The model with its card (`changes`) against the version `prev`, and that version named in its input hashes (a new card is a new model
    key). The model as it is when there is no earlier version."""
    if not prev:
        return model
    from ..theme_engine import hashing
    c = card(model, prev["snapshot"], prev.get("key") or "", to_key=base)
    hs = dict(model.header.input_hashes or {})
    hs["changes"] = hashing.content_hash({"prev": prev.get("key") or "", "base": prev.get("base") or "", "v": SCHEMA})
    return model.model_copy(update={"changes": c, "header": model.header.model_copy(update={"input_hashes": hs})})


def base_key(model) -> str:
    """The model's key without its card (the inputs' key: a version is told apart from another by it)."""
    hs = {k: v for k, v in (model.header.input_hashes or {}).items() if k != "changes"}
    from . import versions as V
    from ..theme_engine import hashing
    if hs:
        return V.key("model", sorted(str(v) for v in hs.values()))
    bare = model.model_copy(update={"changes": None, "header": model.header.model_copy(update={"input_hashes": {}})})
    return V.key("model", [hashing.model_hash(bare)])


def note_published(r: str, sym: str, built, store=None, now: float | None = None) -> list[dict]:
    """Keep the version a passing build published (serve.keep) at the head of the company's last VERSIONS_KEEP, with its card as the
    company's latest; a model that falls off the list is removed from the store unless a pointer names it. Never raises."""
    import time
    try:
        model = built.model
        base = base_key(model)
        grade = getattr(getattr(built, "report", None), "grade", "") or ""
        entry = {"key": built.model_key, "base": base, "at": time.time() if now is None else now, "grade": grade, "snapshot": snapshot(model)}
        kept = versions(r, sym, store)
        if kept and kept[0].get("key") == built.model_key:
            return kept
        rest = [v for v in kept if v.get("base") != base]
        dropped = [v for v in kept if v not in rest] + rest[VERSIONS_KEEP - 1:]
        new = [entry] + rest[:VERSIONS_KEEP - 1]
        _put(VERSIONS_KIND, r, sym, {"versions": new}, store)
        st = _get(KIND, r, sym, store) or {}
        _put(KIND, r, sym, {"schema": STORE_SCHEMA, "card": model.changes or None, "notes": list(st.get("notes") or [])[:NOTES_KEEP]}, store)
        for v in dropped:
            if v.get("key") not in {x.get("key") for x in new}:
                _drop_model(store, r, sym, v.get("key"))
        return new
    except Exception as e:
        print("company changes: version not kept:", r, sym, type(e).__name__, str(e)[:120])
        return []


def _drop_model(store, r: str, sym: str, key: str | None) -> bool:
    """Remove a model no kept version, no good pointer and no publish pointer names (the shared store only)."""
    if not key or store is None or not _computed_backend(store):
        return False
    try:
        from ..theme_engine import best
        sid = best._sid(sym, "company")
        named = {(store.good(r, sid) or {}).get("model_key"), (store.published(r, sid) or {}).get("model_key")}
        if key in named:
            return False
        from .. import computed
        from ..theme_engine.store import KIND_PREFIX
        computed.remove(KIND_PREFIX + "gates", computed.hkey([store.key("gates", [key])]))      # its report, kept beside it (serve.keep)
        return computed.remove(KIND_PREFIX + "model", computed.hkey([key]))
    except Exception as e:
        print("company changes: old model not removed:", r, sym, type(e).__name__, str(e)[:100])
        return False


def stored(r: str, sym: str, store=None) -> dict | None:
    return _get(KIND, r, sym, store)


def _served(r: str, sym: str) -> bool:
    from . import serve
    return serve.served_mode(r, sym) in ("v2", "last_good")          # rm199: every mode serves the engine's deck


def latest_card(r: str, sym: str, audience: str = "", store=None, served_only: bool = True) -> dict | None:
    """The company's latest published card, as a reader of `audience` sees it (builder A's Portfolio X-ray reads it); None when none, or
    (`served_only`) while the company is not on the engine's v2 mode (its users still see today's deck, so nothing of the engine's)."""
    if served_only and not _served(r, sym):
        return None
    c = (stored(r, sym, store) or {}).get("card")
    return for_audience(c, audience) if isinstance(c, dict) else None


def latest_note(r: str, sym: str, audience: str = "", store=None, served_only: bool = True) -> dict | None:
    """The company's latest results-day note, as a reader of `audience` sees it; None when none, or (`served_only`) off v2."""
    if served_only and not _served(r, sym):
        return None
    notes = [n for n in (stored(r, sym, store) or {}).get("notes") or [] if isinstance(n, dict)]
    if not notes:
        return None
    n = dict(notes[0])
    n["card"] = for_audience(n.get("card"), audience)
    if not _flags_allowed(audience):
        n["lines"] = [x for x in n.get("lines") or [] if not str(x).startswith(FLAG_LINE)]
    return n


# ---------- the card in words (a note's lines, a later sender's text) ----------
FLAG_LINE = "Checks of the filings"


def lines(model) -> list[str]:
    """The card of `model` (model.changes) as plain lines, every figure printed by the deck's own ids (docs/refs "chg:*"), so the note says
    what the page says."""
    from .docs import refs as R
    c = model.changes or {}
    if not c:
        return []
    d = lambda ref: R.display(model, ref)          # noqa: E731
    out = []
    res = c.get("results")
    if res:
        for row in res["rows"]:
            ln = row["line"]
            s = f"{row['name']}: {d(f'chg:now@{ln}')} in {res['quarter']}"
            parts = []
            if R.usable(model, f"chg:qoq@{ln}"):
                parts.append(f"{d(f'chg:qoq@{ln}')} on {res['prev_quarter']}")
            if R.usable(model, f"chg:yoy@{ln}"):
                parts.append(f"{d(f'chg:yoy@{ln}')} on {res['year_ago_quarter']}")
            out.append(s + (" (" + "; ".join(parts) + ")" if parts else ""))
    for i, p in enumerate(c.get("promises") or []):
        out.append(f"Promise {'met' if p['result'] == 'met' else 'missed'}: {p['what']}" + (f" (said on {d(f'chg:promise_on@{i}')})"
                                                                                           if R.usable(model, f"chg:promise_on@{i}") else ""))
    hold = c.get("holding")
    if hold:
        for row in hold["rows"]:
            cat = row["category"]
            out.append(f"{row['name']} holding: {d(f'chg:hold_from@{cat}')} in {hold['since_quarter']} to {d(f'chg:hold_to@{cat}')} in "
                       f"{hold['quarter']} ({d(f'chg:hold_pts@{cat}')})")
    if c.get("pledge"):
        p = c["pledge"]
        out.append(f"Promoter shares pledged: {d('chg:pledge_from')} in {p['since_quarter']} to {d('chg:pledge_to')} in {p['quarter']}")
    for i, r in enumerate(c.get("ratings") or []):
        what = " ".join(x for x in (r.get("agency"), str(r.get("action") or "").replace("_", " "), r.get("rating")) if x)
        out.append(f"Rating: {what} on {d(f'chg:rating_date@{i}')}")
    for b in c.get("business") or []:
        k = b["id"]
        s = f"{b['name']}: {d(f'chg:biz_now@{k}')} in {b['period']}"
        if R.usable(model, f"chg:biz_since@{k}"):
            s += f", {d(f'chg:biz_since@{k}')} in {b['since_period']}"
        out.append(s)
    fl = c.get("flags") or {}
    for f in fl.get("new") or []:
        out.append(f"{FLAG_LINE}: {f['name']} stands out now")
    for f in fl.get("cleared") or []:
        out.append(f"{FLAG_LINE}: {f['name']} no longer stands out")
    return out


def note_text(note: dict) -> str:
    """A note as the words a sender would send (one fact a line, the filing's link, the small print). Nothing here sends anything."""
    if not note:
        return ""
    c = note.get("card") or {}
    from ..theme_engine.docs import fmt
    since = fmt.show(c.get("since"), "date") if c.get("since") else "its last version"
    head = f"{c.get('name') or c.get('symbol') or ''}: what changed since the deck of {since}"
    f = note.get("filing") or c.get("filing") or {}
    body = list(note.get("lines") or [])
    s = (c.get("summary") or {}).get("text") if isinstance(c.get("summary"), dict) else None
    out = [head, *([f"In short (written by AI from the facts below): {s}"] if s else []), *body]
    if f.get("url"):
        out.append(f"Results filing of {fmt.show(f['date'], 'date') if f.get('date') else 'its day'}: {f['url']}")
    out.append("From the company's filings and stored figures. Not investment advice.")
    return "\n".join(x for x in out if x)


# ---------- one short AI line (results-day notes only) ----------
SYSTEM = ("You write one plain sentence, at most 25 words, saying what changed for a listed company, from the facts given. Use no number, "
          "no digit and no percentage. Say no opinion, no forecast and nothing about buying, selling, prices or targets. Reply with the "
          "sentence only.")


def check_summary(text: str) -> str | None:
    """The AI line kept only when it is one short sentence with no figure (N1) and none of the advice line's banned words (S1)."""
    from ..theme_engine.narrative.text import figures_in
    from .gates.advice import banned_in
    t = " ".join(str(text or "").split()).strip().strip('"')
    if not t or len(t) > SUMMARY_CHARS or len(t.split()) > SUMMARY_WORDS or any(ch.isdigit() for ch in t) or "%" in t:
        return None
    if figures_in(t) or banned_in(t) or t.count(".") > 1:
        return None
    return t if t[-1:] in ".!" else t + "."


def summary_line(lines_: list[str], name: str, ask=None, spend=None, region: str = "", sym: str = "") -> dict | None:
    """At most one short AI line from the note's own lines (their figures taken out), within the deck reads' budget (`spend`); None when
    the line fails its checks, the budget is spent or no AI is set up. Never raises."""
    if not lines_:
        return None
    try:
        if spend is not None and not spend(region, sym):
            return None
        import re
        facts = "\n".join(re.sub(r"[−\-+]?[₹$]?\d[\d,.]*\s*(?:%|pts|cr|crore|x)?", "", ln).strip() for ln in lines_[:12])
        got = (ask or _default_ask)(SYSTEM, f"Company: {name}\nFacts:\n{facts}")
        t = check_summary(got)
        return {"text": t, "ai": True} if t else None
    except Exception as e:
        print("company changes: no AI line:", type(e).__name__, str(e)[:100])
        return None


def _default_ask(system: str, text: str) -> str:
    from .. import ai_providers
    return ai_providers.complete(system, text, max_tokens=120, kind="quick", bulk=True)


# ---------- results day ----------
def _state_load() -> dict:
    from .. import db
    try:
        v = json.loads(db.get_setting(STATE_KEY) or "null")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, dict) else {}


def _state_save(st: dict) -> None:
    from .. import db
    db.set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def kept_companies(entries: list[dict] | None = None) -> list[str]:
    """"IN:TCS" for each company with a kept published version, newest first (the versions kind's index)."""
    if entries is None:
        from .. import computed
        entries = list((computed.index(VERSIONS_KIND).get("entries") or {}).values())
    es = sorted(entries, key=lambda e: -float(e.get("at") or 0))[:SCAN]
    return [str(e.get("label")) for e in es if ":" in str(e.get("label") or "")]


def filed_results(region: str, sym: str, cal: dict | None = None, today: date | None = None) -> dict | None:
    """The company's results filing the results calendar has seen (its row's "out": when, title, link), within NOTE_DAYS of its day."""
    from .. import results
    try:
        row = results.lookup(region, sym, today, cal).get("last") or {}
    except Exception:
        return None
    out = row.get("out") if isinstance(row.get("out"), dict) else None
    if not out:
        return None
    day = _day(out.get("at")) or _day(row.get("date"))
    if not day:
        return None
    t = today or date.today()
    if (t - date.fromisoformat(day)).days > NOTE_DAYS:
        return None
    return {"date": day, "title": str(out.get("title") or "Financial results")[:200], "url": str(out.get("url") or ""),
            "said": [f"{n.get('label')}: {n.get('value')}" for n in out.get("numbers") or [] if isinstance(n, dict)][:3]}


def due_note(label: str, filing: dict, st: dict, now: datetime) -> bool:
    """Whether a company's results filing wants a note now: none made for this filing yet, or one waiting tried RETRY_HOURS ago or more."""
    got = (st.get("done") or {}).get(label) or {}
    if got.get("filing") != filing["date"]:
        return True
    if got.get("state") == "ok":
        return False
    try:
        at = datetime.fromisoformat(got.get("at") or "")
    except ValueError:
        return True
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return now - at >= timedelta(hours=RETRY_HOURS)


def make_note(r: str, sym: str, filing: dict, store=None, builder=None, refresh=None, ask=None, spend=None, now: datetime | None = None) -> dict:
    """One company's results-day note: its results XBRL read (`refresh`), a build from what is stored (`builder`: serve.build), kept (serve.keep:
    its version published when its gates pass), and its card against the last published version kept as the dated note. "ok" when the
    build holds a quarter later than that version's; else "waiting" (tried again later). Never raises."""
    now = _now(now)
    try:
        from . import serve
        if refresh is None:
            from .figures import results_xbrl
            refresh = lambda: results_xbrl.refresh(r, sym)          # noqa: E731
        try:
            refresh()
        except Exception as e:
            print("company results note: filing not read:", r, sym, type(e).__name__, str(e)[:100])
        if store is None:
            from ..theme_engine.store import Store
            store = Store()
        kept = versions(r, sym, store)
        if not serve._build_sem.acquire(timeout=BUILD_WAIT):     # one engine build at a time in the process (a click's may be running)
            return {"state": "busy"}
        try:
            b = (builder or serve.build)(r, sym, store)
        finally:
            serve._build_sem.release()
        model = b.model
        prev = kept[0] if kept and isinstance(kept[0].get("snapshot"), dict) else None    # against the latest published version, always
        if prev is None:
            return {"state": "no_version"}
        c = card(model, prev["snapshot"], prev.get("key") or "", kind="results_day", to_key=base_key(model), on=filing["date"])
        c["filing"] = c.get("filing") or {k: filing.get(k) for k in ("date", "title", "url")}
        m2 = model.model_copy(update={"changes": c})
        ls = lines(m2)
        state = "ok" if c.get("results") else "waiting"
        if state == "ok":
            c["summary"] = summary_line(ls, model.header.name or sym, ask, spend if spend is not None else _deck_spend, r, sym)
            serve.keep(b, store, r, sym)
        note = {"schema": NOTE_SCHEMA, "date": filing["date"], "at": now.isoformat(timespec="minutes"), "state": state,
                "filing": {k: filing.get(k) for k in ("date", "title", "url")}, "said": list(filing.get("said") or []), "card": c,
                "lines": ls}
        st = _get(KIND, r, sym, store) or {}
        notes = [n for n in st.get("notes") or [] if isinstance(n, dict) and n.get("date") != filing["date"]]
        _put(KIND, r, sym, {"schema": STORE_SCHEMA, "card": st.get("card"), "notes": ([note] + notes)[:NOTES_KEEP]}, store)
        return {"state": state, "note": note}
    except Exception as e:
        print("company results note: not made:", r, sym, type(e).__name__, str(e)[:160])
        return {"state": "failed", "why": f"{type(e).__name__}: {str(e)[:100]}"}


def _deck_spend(region: str, symbol: str) -> bool:
    from .figures import ratings
    return ratings.deck_spend(region, symbol)


def results_due(now: datetime | None = None) -> bool:
    now = _now(now)
    return int((_state_load().get("day") or {}).get(now.date().isoformat(), 0)) < NOTES_PER_DAY


def results_tick(now: datetime | None = None, entries: list[dict] | None = None, maker=None, cal_of=None, mode_of=None) -> dict:
    """One idle turn: the first company on the engine's v2 mode with a published version whose results filing wants a note gets it (see
    the module's note); {"note": "IN:TCS", "state": ...} or {}. Never raises."""
    now = _now(now)
    try:
        st = _state_load()
        day = now.date().isoformat()
        used = int((st.get("day") or {}).get(day, 0))
        if used >= NOTES_PER_DAY:
            return {}
        cals: dict = {}
        for label in kept_companies(entries):
            r, sym = label.split(":", 1)
            if (mode_of(r, sym) if mode_of is not None else ("v2" if _served(r, sym) else "")) != "v2":
                continue                      # a note is shown only under v2: no build for a company whose readers see today's deck
            if r not in cals:
                from .. import results
                cals[r] = (cal_of or results.load)(r)
            filing = filed_results(r, sym, cals[r], now.date())
            if not filing or not due_note(label, filing, st, now):
                continue
            got = (maker or make_note)(r, sym, filing, now=now)
            done = dict(st.get("done") or {})
            done[label] = {"filing": filing["date"], "state": got.get("state"), "at": now.isoformat(timespec="minutes")}
            if done[label]["state"] == "waiting" and (now.date() - date.fromisoformat(filing["date"])).days >= NOTE_DAYS:
                done[label]["state"] = "ok"            # looked for long enough: the note stays as it was made
            st["done"] = dict(sorted(done.items(), key=lambda kv: kv[1]["at"])[-SCAN:])
            st["day"] = {day: used + 1}
            _state_save(st)
            return {"note": label, "state": got.get("state")}
        return {}
    except Exception as e:
        print("company results notes: not done:", type(e).__name__, str(e)[:120])
        return {}


def as_json(x: Any) -> Any:
    return json.loads(json.dumps(x, default=str))
