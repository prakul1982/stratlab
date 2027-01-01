"""What the deck engines refused or could not build (the overhaul, "The engine, once and for all", 1: see it).

Gold miners (US) was served an old copy for days: its new build was refused by the checks, or crashed, and the reason was kept only in the
choice of version (best.decision), where nobody read it. Now every new build that is refused (a P0 finding) or that crashes says so once in
the server's log, in one line that names the kind (theme, company, comparison), the market, the subject, the codes with what they are about,
or the exception's type and place; and it is listed for Admin: one line for all of them, each deck once (autofix; not the owner's to do, never
mailed), and each with its findings in GET /admin/theme-engine/known-issues ("refused").

An entry closes when a build of the same subject passes, or KEEP_DAYS after it was last seen. The same failure again is counted, not said
again, for SAY_AGAIN seconds: a theme's page looks at its build every quarter of an hour. Nothing here raises into a build."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timedelta, timezone

from . import autofix

KEY = "engine:refused"
NO_LINE = "engine:no_line"      # companies whose deck says nothing of what they do
NO_LINE_KEEP, NO_LINE_DAYS = 400, 90
MOVED = "engine:medians"        # themes whose medians moved from one making to the next (theme_engine/median_watch.py)
MOVED_KEEP = 60
KEEP = 80                       # subjects kept, the ones seen last
KEEP_DAYS = 14
SAY_AGAIN = 6 * 3600.0
LISTED = 8                      # findings kept an entry
WORDS = 1200                    # characters of its words
TTL = 60.0
_lock = threading.Lock()
_said: dict = {}                # (id, what failed) -> when it was last said in this process
_open: dict = {"at": 0.0, "d": None}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def place(e: BaseException) -> str:
    """Where an exception was raised: "file.py:line function" of the last frame that is ours, else of the last frame."""
    import os
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    if not tb:
        return ""
    here = os.path.dirname(os.path.abspath(__file__))
    f = next((x for x in reversed(tb) if os.path.abspath(x.filename).startswith(here)), tb[-1])
    return f"{os.path.basename(f.filename)}:{f.lineno} {f.name}"


def stored(fresh: bool = False) -> dict:
    """{"<kind>:<market>:<id>:<part>": entry}; {} when it can't be read."""
    from . import db
    now = time.monotonic()
    with _lock:
        if not fresh and _open["d"] is not None and now - _open["at"] < TTL:
            return _open["d"]
    try:
        got = db.json_value(db.get_setting(KEY), {}) or {}
    except Exception:
        got = {}
    got = got if isinstance(got, dict) else {}
    with _lock:
        _open.update(at=now, d=got)
    return got


def _change(fn) -> None:
    from . import db

    def text(cur):
        d = db.json_value(cur, {}) or {}
        d = d if isinstance(d, dict) else {}
        fn(d)
        old = (_now() - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
        d = dict(sorted(((k, v) for k, v in d.items() if isinstance(v, dict) and str(v.get("at") or "") >= old),
                        key=lambda kv: str(kv[1].get("at") or ""))[-KEEP:])
        return json.dumps(d, ensure_ascii=False, sort_keys=True)
    db.update_setting(KEY, text)
    with _lock:
        _open["d"] = None


def _note(kind: str, region: str, sid: str, part: str, name: str, how: str, words: str, extra: dict) -> None:
    k = f"{kind}:{region}:{sid}:{part}"
    sig = f"{how} {words}"
    now = time.monotonic()
    with _lock:
        if len(_said) > 500:
            _said.clear()
        again = now - _said.get((k, sig), -SAY_AGAIN) < SAY_AGAIN
        _said[(k, sig)] = _said[(k, sig)] if again else now
    if again:
        return
    who = f"{name} ({sid}, {region})" if name and name != sid else f"{sid} ({region})"
    print(f"engine: {kind} {part} {how}: {who}: {words}")
    at = _now().isoformat(timespec="seconds")

    def fn(d):
        was = d.get(k) if isinstance(d.get(k), dict) else {}
        d[k] = {"kind": kind, "region": region, "id": sid, "name": name or sid, "part": part, "how": how, "words": words[:WORDS], "at": at,
                "since": was.get("since") or at, "times": int(was.get("times") or 0) + 1, **extra}
    _change(fn)


def p0_words(graded: dict | None, most: int = LISTED, each: int = 240) -> str:
    """A grade's P0 findings in words, each with its code and its place ("N3 company:flags.flags.rows[2]: ends on a joining word: at (…)"), bounded; "" with none."""
    fs = [f for f in (graded or {}).get("findings") or [] if isinstance(f, dict) and f.get("severity") == "P0"]
    more = max(int(((graded or {}).get("counts") or {}).get("P0") or 0), len(fs)) - len(fs[:most])
    return "; ".join([f"{f.get('code')} {f.get('subject') or '-'}: {str(f.get('message') or '')[:each]}" for f in fs[:most]] + ([f"{more} more"] if more > 0 and fs else []))


def refused(kind: str, region: str, sid: str, name: str, graded: dict | None, part: str = "build") -> None:
    """A new build whose checks found a P0: said and listed with its codes. `graded`: the switch's summary (counts, findings). Never raises."""
    try:
        fs = [f for f in (graded or {}).get("findings") or [] if isinstance(f, dict) and f.get("severity") == "P0"]
        n = int(((graded or {}).get("counts") or {}).get("P0") or len(fs))
        words = f"{n} P0: " + (p0_words(graded) or "no finding listed")
        _note(kind, region, sid, part, name, "refused", words,
              {"codes": sorted({str(f.get("code")) for f in fs}), "model_key": str((graded or {}).get("model_key") or "")[:40]})
    except Exception as e:
        print("engine watch: refusal not noted:", type(e).__name__, str(e)[:120])


def crashed(kind: str, region: str, sid: str, name: str, e: BaseException, part: str = "build") -> None:
    """A build or a file that ended in an exception: its type, words and place. Never raises."""
    try:
        err = f"{type(e).__name__}: {str(e)[:200]}"
        at = place(e)
        _note(kind, region, sid, part, name, "crashed", f"{err}{f' at {at}' if at else ''}", {"codes": [type(e).__name__], "place": at})
    except Exception as x:
        print("engine watch: crash not noted:", type(x).__name__, str(x)[:120])


def missing(kind: str, region: str, sid: str, name: str, words: str, part: str = "build") -> None:
    """A file that could not be made or given out though nothing crashed: said and listed with why. Never raises."""
    try:
        _note(kind, region, sid, part, name, "not made", words, {"codes": ["not made"]})
    except Exception as x:
        print("engine watch: missing file not noted:", type(x).__name__, str(x)[:120])


def passed(kind: str, region: str, sid: str, part: str = "build") -> None:
    """A build of the subject passed: its entry, if any, is closed. Costs one kept read when there is none. Never raises."""
    k = f"{kind}:{region}:{sid}:{part}"
    try:
        with _lock:
            for x in [x for x in _said if x[0] == k]:
                _said.pop(x, None)
        if k not in stored():
            return
        _change(lambda d: d.pop(k, None))
        print(f"engine: {kind} {part} passes again: {sid} ({region})")
    except Exception as e:
        print("engine watch: pass not noted:", type(e).__name__, str(e)[:120])


def settled(kind: str, region: str, sid: str, but: tuple = ()) -> None:
    """The night's look made the subject's files again and found nothing: what else is open on it is closed, except the parts it did not make (`but`:
    how they begin). Before, a line left out of a file once stood for KEEP_DAYS unless someone downloaded that very file again. Never raises."""
    head = f"{kind}:{region}:{sid}:"
    for k in [k for k in stored(fresh=True) if k.startswith(head) and not k[len(head):].startswith(but or ("\0",))]:
        passed(kind, region, sid, k[len(head):])


def no_lines() -> dict:
    """{"<market>:<symbol>": {"name", "at"}}: the companies whose newest deck prints no line on what they do; {} when it can't be read."""
    from . import db
    try:
        got = db.json_value(db.get_setting(NO_LINE), {}) or {}
        return got if isinstance(got, dict) else {}
    except Exception:
        return {}


def line_said(region: str, sym: str, name: str, said: bool) -> None:
    """A new company deck says what the company does, or nothing: with no sentence of its own that proves itself, no industry and no segments the deck is
    silent (it never says what we lack), and the company is listed for Admin instead. Never raises."""
    from . import db
    k = f"{region}:{sym}"
    try:
        if said == (k not in no_lines()):
            return

        def fn(cur):
            d = db.json_value(cur, {}) or {}
            d = d if isinstance(d, dict) else {}
            d.pop(k, None)
            if not said:
                d[k] = {"name": name or sym, "at": _now().isoformat(timespec="seconds")}
            old = (_now() - timedelta(days=NO_LINE_DAYS)).isoformat(timespec="seconds")
            rows = sorted(((x, v) for x, v in d.items() if isinstance(v, dict) and str(v.get("at") or "") >= old), key=lambda y: str(y[1].get("at") or ""))
            return json.dumps(dict(rows[-NO_LINE_KEEP:]), ensure_ascii=False, sort_keys=True)
        db.update_setting(NO_LINE, fn)
    except Exception as e:
        print("engine watch: no line not noted:", type(e).__name__, str(e)[:120])


def moved(region: str, tid: str, name: str, rows: list[dict], n: int, was: str, now: str) -> None:
    """A theme's medians that moved since its last passing build: listed for Admin with what changed, for KEEP_DAYS or until they move again. Never raises."""
    from . import db
    try:
        plain = sum(1 for x in rows if x.get("plain"))
        print(f"engine: theme medians moved: {name} ({tid}, {region}): {n}, {plain} of the {len(rows)} listed with the same companies")

        def fn(cur):
            d = db.json_value(cur, {}) or {}
            d = d if isinstance(d, dict) else {}
            d[f"{region}:{tid}"] = {"name": name, "region": region, "id": tid, "at": _now().isoformat(timespec="seconds"), "n": n, "prices_was": was, "prices": now,
                                    "rows": rows}
            old = (_now() - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
            kept = sorted(((k, v) for k, v in d.items() if isinstance(v, dict) and str(v.get("at") or "") >= old), key=lambda y: str(y[1].get("at") or ""))
            return json.dumps(dict(kept[-MOVED_KEEP:]), ensure_ascii=False, sort_keys=True)
        db.update_setting(MOVED, fn)
    except Exception as e:
        print("engine watch: moved medians not noted:", type(e).__name__, str(e)[:120])


def moves() -> list[dict]:
    """The themes whose medians moved, the newest first; [] when it can't be read."""
    from . import db
    try:
        got = db.json_value(db.get_setting(MOVED), {}) or {}
    except Exception:
        return []
    old = (_now() - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
    rs = [v for v in (got if isinstance(got, dict) else {}).values() if isinstance(v, dict) and str(v.get("at") or "") >= old]
    return sorted(rs, key=lambda x: str(x.get("at") or ""), reverse=True)


def _moved_check() -> autofix.Check:
    """Listed, never mailed: each page prints today's median, which passed its checks. Only a move the companies and the prices' day don't explain is said here."""
    rs = [(v, x) for v in moves() for x in v.get("rows") or [] if x.get("plain")]
    said = "; ".join(f"{v.get('name')} ({v.get('region')}), {x.get('part')}, {x.get('measure')}: {x.get('was')} to {x.get('now')}" for v, x in rs[:6])
    n = len({(v.get("region"), v.get("id")) for v, _x in rs})
    return autofix.Check(id="engine-medians", name="Decks: a median moved with the same companies in it", owner_only=True, ours=True, mail=False, to="/admin/decks",
                         problem=f"{n} {'theme' if n == 1 else 'themes'}: {said}{f'; and {len(rs) - 6} more' if len(rs) > 6 else ''}" if rs else None,
                         action="New results move a median like this. Without any, a source sent a company's figure otherwise: open the theme's workbook and look at "
                                "that measure's column.")


def graded(kind: str, region: str, sid: str, name: str, summ: dict | None, part: str = "build") -> None:
    """A new build's grade: refused when it holds a P0, else passed."""
    n = int(((summ or {}).get("counts") or {}).get("P0") or 0)
    if n or (summ or {}).get("passed") is False:
        refused(kind, region, sid, name, summ, part)
    else:
        passed(kind, region, sid, part)


def of_findings(fs) -> dict:
    """The gates' findings as `refused` takes them."""
    p0 = [f for f in fs if f.severity == "P0"]
    return {"counts": {"P0": len(p0)}, "findings": [{"code": f.code, "severity": "P0", "subject": f.subject, "message": str(f.message)[:240]}
                                                    for f in p0[:LISTED]]}


def rows() -> list[dict]:
    """What Admin lists, the newest first."""
    # (a kept page that no longer meets the newest rules is only built again: the new build speaks for itself, Release 266)
    return sorted((v for v in stored(fresh=True).values() if isinstance(v, dict) and v.get("part") != "kept page"), key=lambda x: str(x.get("at") or ""), reverse=True)


def _no_line_check() -> autofix.Check:
    """Listed, never mailed: the decks are right, only silent."""
    d = no_lines()
    names = ", ".join(sorted(f"{v.get('name')} ({k.split(':', 1)[-1]}, {k[:2]})" for k, v in d.items() if isinstance(v, dict))[:12])
    return autofix.Check(id="engine-no-line", name="Decks: no line on what the company does", owner_only=True, ours=True, mail=False, to="/admin/decks",
                         problem=f"{len(d)} {'company' if len(d) == 1 else 'companies'}: {names}{f'; and {len(d) - 12} more' if len(d) > 12 else ''}" if d else None,
                         action="No industry, no segments and no whole sentence of its own is stored for them, so their decks say nothing there. An industry in the "
                                "company's record gives the line at its next build.")


def decks() -> list[dict]:
    """The decks with something open, each once (Release 266: one deck's page, PDF and Excel were counted one by one, "49 subjects" for 27 decks): {"name",
    "region", "none"}, the ones no version of which can be opened first, then the newest."""
    out: dict[tuple, dict] = {}
    for x in rows():
        d = out.setdefault((x.get("kind"), x.get("region"), x.get("id")), {"name": x.get("name"), "region": x.get("region"), "none": False})
        d["none"] = d["none"] or x.get("part") == "served" and str(x.get("words") or "").startswith("no version passes")
    return sorted(out.values(), key=lambda d: not d["none"])


@autofix.source
def checks() -> list[autofix.Check]:
    """One check for all of them: listed at once, never mailed: a deck is put right by its next build or in the engine, not by the owner."""
    ds = decks()
    said = ", ".join(f"{d['name']} ({d['region']})" + (", which can't be opened yet" if d["none"] else "") for d in ds[:6])
    n = len(ds)
    return [autofix.Check(id="engine-refused", name="Decks being put right", owner_only=True, ours=True, mail=False, to="/admin/decks",
                          problem=f"{n} {'deck' if n == 1 else 'decks'}: {said}{f'; and {n - 6} more' if n > 6 else ''}" if n else None,
                          action="A check stopped part of a new version. Readers get it without that part, or the last version that passed. Each is looked at again at night "
                                 "and leaves this list when it passes."),
            _no_line_check(), _moved_check()]
