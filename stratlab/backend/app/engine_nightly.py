"""A changing sample of the finished decks, looked at again every night (the overhaul, "The engine, once and for all", 6: keep it).

A deck is checked when it is made. What this adds: a rule or a data source that changes afterwards, and a company nobody has opened since, are seen
before a reader sees them. Once a night, when both markets are closed, in the theme re-check job's idle turn (leader only, no thread or clock of its
own), up to THEMES themes and COMPANIES companies are taken, those looked at longest ago first, so the sample changes every night and comes round to
every deck served:

- a theme: the version its readers are served, checked by today's rules (its totals worked out again from its companies: gates F10), its deck, its
  guide and its workbook made and read back (engine_door);
- a company: built from what is stored, as a click would, its deck, web page and workbook made and read back. Up to half of them are companies of the
  night's themes, whose own deck may never have been opened;
- every deck still served from an older version after OLD_DAYS days, because its newer builds don't pass (the Gold miners theme, for days in December).

A fault goes the way every refused build goes (engine_watch): a line in the log, Admin's Needs your attention and one email a day; it closes when the
same check passes. Nothing is stored for readers, no page is changed, no source is read and AI is never asked, so a night costs no AI at all. Bounded: one
subject at a time in the memory guard's turn, its files dropped before the next, and no new one once CPU seconds of work are spent."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import db

IST = timezone(timedelta(hours=5, minutes=30))
RUN_AT, RUN_UNTIL = "03:30", "07:30"          # IST: after New York's close, after the description index, before India's morning
KEY = "engine:nightly"
THEMES, COMPANIES, MEMBERS = 4, 12, 2      # a night; MEMBERS: companies of each theme taken with it
CPU = 180.0                     # seconds of one core a night, at the most
OLD_DAYS = 3
SEEN_KEEP = 1200                # subjects whose last look is remembered
FOUND_KEEP = 20
PART = "nightly check"
_running = threading.Lock()


def status() -> dict:
    v = db.json_value(db.get_setting(KEY), {})
    return v if isinstance(v, dict) else {}


def _save(st: dict) -> None:
    seen = st.get("seen") or {}
    st["seen"] = dict(sorted(seen.items(), key=lambda kv: kv[1])[-SEEN_KEEP:])
    db.set_setting(KEY, json.dumps(st, separators=(",", ":"), ensure_ascii=False))


def due(now: datetime | None = None, st: dict | None = None) -> bool:
    local = (now or datetime.now(timezone.utc)).astimezone(IST)
    if not RUN_AT <= local.strftime("%H:%M") < RUN_UNTIL:
        return False
    st = status() if st is None else st
    return st.get("day") != local.date().isoformat() or not st.get("done")


# ---------- tonight's sample ----------
def served() -> list[dict]:
    """Every theme and company a deck was served for: {"kind", "region", "id", "name", "key", "served", "since", "why"}."""
    from .company_engine import switch as CS
    from .theme_engine import switch as TS
    out = []
    for kind, states in (("theme", TS.states()), ("company", CS.states())):
        for k, rec in (states or {}).items():
            s = rec.get("serve") if isinstance(rec, dict) else None
            region, _, sid = str(k).partition(":")
            if isinstance(s, dict) and sid:
                out.append({"kind": kind, "region": region, "id": sid, "name": str(rec.get("theme") or rec.get("name") or sid), "key": s.get("model_key") or "",
                            "served": s.get("served"), "since": str(s.get("at") or ""), "why": str(s.get("why") or ""),
                            "refused": str(s.get("refused") or ""), "new": next((str(c.get("model_key") or "") for c in s.get("candidates") or [] if isinstance(c, dict) and c.get("id") == "new"), "")})
    return out


def _id(x: dict) -> str:
    return f"{x['kind']}:{x['region']}:{x['id']}"


def sample(rows: list[dict], seen: dict, kind: str, most: int, listed: frozenset = frozenset()) -> list[dict]:
    """Up to `most` of a kind, both markets in turn, the ones looked at longest ago first (never looked at before all). `listed`: the subjects Admin lists as
    being put right; they take up to half the places, so each is looked at again within days and leaves the list when it passes."""
    if listed:
        first = sample([x for x in rows if _id(x) in listed], seen, kind, max(1, most // 2))
        had = {_id(x) for x in first}
        return first + sample([x for x in rows if _id(x) not in had], seen, kind, most - len(first))
    by: dict[str, list] = {}
    for x in rows:
        if x["kind"] == kind:
            by.setdefault(x["region"], []).append(x)
    for v in by.values():
        v.sort(key=lambda x: (seen.get(_id(x)) or "", _id(x)))
    out: list[dict] = []
    while len(out) < most and any(by.values()):
        for r in sorted(by):
            if by[r] and len(out) < most:
                out.append(by[r].pop(0))
    return out


def _refused(x: dict, store) -> str:
    """What refused a subject's new build, each finding with its code and place: as its choice of version kept it, else from the build's kept grade (a choice made
    before ov r32 kept the count alone)."""
    from . import engine_watch
    if x.get("refused") or not x.get("new") or store is None:
        return x.get("refused") or ""
    try:
        from .theme_engine import best
        items = (store.get(best.STAGE, best._memo_key(x["region"], x["id"], x["kind"])) or {}).get("items") or []
        return next((engine_watch.p0_words(i.get("graded"), best.REFUSED, 200) for i in items if str(i.get("model_key") or "").startswith(x["new"])), "")
    except Exception as e:
        print("engine night: a refusal's reasons not read:", type(e).__name__, str(e)[:120])
        return ""


def old_ones(rows: list[dict], now: datetime, store=None) -> None:
    """The decks whose readers have been given an older version, or none, for days: listed, with what refused the new one; the others' entry closed."""
    from . import engine_watch
    since = (now - timedelta(days=OLD_DAYS)).isoformat(timespec="seconds")
    for x in rows:
        if x["served"] != "new" and x["since"] and x["since"] < since:
            what = "no version passes" if not x["key"] else "an older version is served"
            engine_watch.missing(x["kind"], x["region"], x["id"], x["name"], f"{what} since {x['since'][:10]}: {x['why'][:300]}"
                                 + (f". The new build: {got}" if (got := _refused(x, store)) else ""), part="served")
        else:
            engine_watch.passed(x["kind"], x["region"], x["id"], part="served")


# ---------- one subject ----------
def _theme(x: dict, store) -> tuple[list, list[tuple[str, str]]]:
    """(findings, the companies counted) of the version a theme's readers are served; ([], []) when it isn't kept any more."""
    from . import engine_door as D
    from .intel.theme_routes import kept_about
    from .theme_engine import files
    from .theme_engine.contracts import model_from_json
    from .theme_engine.gates import figures as F
    raw = store.get_model(x["key"]) if x["key"] else None
    if raw is None:
        return [], []
    model = model_from_json(raw)
    about_of = kept_about(x["region"])
    about = {s: t for s in model.companies if (t := about_of(s))}
    out = [f for f in F.check(model, {}) if D.blocks(f)]
    from . import what_it_does
    about = what_it_does.with_entries(about, x["region"], {s: mc.company.name or s for s, mc in model.companies.items()})
    left, bad = files.look(model, about, x["name"], datetime.now(IST).date())
    out += [_left(kind, y) for kind, ys in left.items() for y in ys] + bad
    return out, [(s, model.companies[s].company.name or s) for y in model.layers for s in y.members]


def _company(x: dict, store) -> tuple[list, list]:
    from . import engine_door as D
    from .company_engine import inputs as I, serve
    from .company_engine.docs import workbook as W
    from .theme_engine.contracts import to_json
    r, sym = x["region"], x["id"]
    if serve.inputs_empty(r, sym):
        return [], []
    b = serve.build(r, sym, store, inputs=I.collect(r, sym, wants=False))
    out, left = [], []
    try:
        serve.draw(b.model, to_json(b.spec), "pdf", x["name"], None, b.flags, left.extend)
        out += [_left("deck", y) for y in left]
    except D.Refused as e:
        out += e.findings
    page = serve.web_page(b.model, "")
    out += [f for f in [*page["report"].findings, *page["parity"]] if D.blocks(f)]
    out += D.workbook(W.to_bytes(b.model, ""), serve.workbook_holds(b.model))
    return out, []


def _left(kind: str, y: dict):
    from .theme_engine.contracts import Finding
    return Finding(code="Z0", severity="P0", subject=f"{kind}:{y['id']}", message=f"“{y.get('title') or y['id']}”: {y.get('why') or ''}"[:300])


def look(x: dict, store) -> dict:
    """One subject looked at: {"n": findings, "codes", "more": a theme's companies}; its alert opened or closed. Never raises."""
    from . import engine_door as D
    from . import engine_watch
    try:
        found, more = (_theme if x["kind"] == "theme" else _company)(x, store)
    except Exception as e:
        engine_watch.crashed(x["kind"], x["region"], x["id"], x["name"], e, part=PART)
        return {"n": 1, "codes": [type(e).__name__], "more": []}
    if found:
        D.tell(x["kind"], x["region"], x["id"], x["name"], found, PART)
    else:
        engine_watch.passed(x["kind"], x["region"], x["id"], part=PART)
        engine_watch.settled(x["kind"], x["region"], x["id"], but=("served", "web", "figures", "price") if x["kind"] == "theme" else ("served",))
    return {"n": len(found), "codes": sorted({f.code for f in found}), "more": more}


# ---------- the night ----------
def tick(now: datetime | None = None, turn=None, store=None, rows: list[dict] | None = None, looker=None) -> dict | None:
    """The night's looks, or what is left of them. `turn(words)`: a context manager holding the memory guard's turn for one subject; what it raises (another
    job wants the turn) ends this pass, and the next goes on where it stopped."""
    import contextlib
    now = now or datetime.now(timezone.utc)
    st = status()
    if not due(now, st) or not _running.acquire(blocking=False):
        return None
    try:
        day = now.astimezone(IST).date().isoformat()
        turn = turn or (lambda words: contextlib.nullcontext())
        looker = looker or look
        if store is None:
            from .theme_engine.store import Store
            store = Store()
        if st.get("day") != day:
            rows = served() if rows is None else rows
            old_ones(rows, now, store)
            seen = st.get("seen") or {}
            from . import engine_watch
            listed = frozenset(_id(x) for x in engine_watch.rows() if x.get("id"))
            st = {"day": day, "at": now.isoformat(timespec="seconds"), "todo": sample(rows, seen, "theme", THEMES, listed) + sample(rows, seen, "company", COMPANIES, listed),
                  "looked": 0, "cpu": 0.0, "found": [], "seen": seen, "done": False}
            _save(st)
        while st["todo"] and st["cpu"] < CPU:
            x = st["todo"][0]
            with turn(f"nightly look at {x['kind']} {x['id']}"):
                began = time.thread_time()
                st["todo"].pop(0)
                st["seen"][_id(x)] = day
                _save(st)                       # written first: one that ends the process is not taken again tonight
                got = looker(x, store)
                st["cpu"] = round(st["cpu"] + time.thread_time() - began, 1)
            st["looked"] += 1
            if got["n"]:
                st["found"] = (st["found"] + [f"{x['name']} ({x['region']}): {', '.join(got['codes'])}"])[-FOUND_KEEP:]
            if got.get("more"):
                _add_companies(st, x["region"], got["more"], day)
            _save(st)
        st.update(done=True, skipped=len(st["todo"]), todo=[], at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        _save(st)
        print(f"nightly look at the decks: {words(st)}")
        return st
    finally:
        _running.release()


def _add_companies(st: dict, region: str, companies: list[tuple[str, str]], day: str) -> None:
    """Up to MEMBERS companies of the theme just looked at, the ones looked at longest ago, in the place of the last served ones of tonight's list."""
    here = {_id(x) for x in st["todo"]}
    fresh = [{"kind": "company", "region": region, "id": s, "name": n, "key": "", "member": True} for s, n in dict(companies).items()]
    fresh = sorted((x for x in fresh if _id(x) not in here and st["seen"].get(_id(x)) != day), key=lambda x: (st["seen"].get(_id(x)) or "", x["id"]))
    take = fresh[:min(MEMBERS, COMPANIES // 2 - int(st.get("members") or 0))]
    st["members"] = int(st.get("members") or 0) + len(take)
    st["todo"] += take
    over = sum(1 for x in st["todo"] if x["kind"] == "company") - COMPANIES
    for i in reversed([i for i, x in enumerate(st["todo"]) if x["kind"] == "company" and not x.get("member")][-over:] if over > 0 else []):
        st["todo"].pop(i)


def words(st: dict | None = None) -> str:
    st = status() if st is None else st
    if not st.get("day"):
        return "Not run yet: it runs once a night from 3:30 AM IST."
    n = len(st.get("found") or [])
    left = f", {st['skipped']} left for another night (the night's time was spent)" if st.get("skipped") else ""
    return f"{st.get('looked') or 0} decks looked at in {st.get('cpu') or 0:.0f} s, {n or 'none'} with a fault{left}"


def admin_row() -> dict:
    """The job's row on Admin -> Data -> Jobs."""
    from . import company_entries
    from .admin_jobs import _row
    st = status()
    found = st.get("found") or []
    return _row("engine-nightly", "Nightly check of the decks", "Once a night from 3:30 AM IST", st.get("at") if st.get("done") else None, None,
                [words(st), company_entries.words(), *found], running=_running.locked(),
                note="Makes a changing sample of theme and company decks and workbooks again and checks them, with no AI and nothing kept, the ones on Admin's list of "
                     "decks being put right first. What it finds joins that list; the job itself is fine.")
