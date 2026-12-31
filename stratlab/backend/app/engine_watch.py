"""What the deck engines refused or could not build (the overhaul, "The engine, once and for all", 1: see it).

Gold miners (US) was served an old copy for days: its new build was refused by the checks, or crashed, and the reason was kept only in the
choice of version (best.decision), where nobody read it. Now every new build that is refused (a P0 finding) or that crashes says so once in
the server's log, in one line that names the kind (theme, company, comparison), the market, the subject, the codes with what they are about,
or the exception's type and place; and it is listed for Admin: one line under Needs your attention for all of them (autofix, mailed at most
once a day), and each with its findings in GET /admin/theme-engine/known-issues ("refused").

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
KEEP = 80                       # subjects kept, the ones seen last
KEEP_DAYS = 14
SAY_AGAIN = 6 * 3600.0
LISTED = 8                      # findings kept an entry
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
        d[k] = {"kind": kind, "region": region, "id": sid, "name": name or sid, "part": part, "how": how, "words": words[:600], "at": at,
                "since": was.get("since") or at, "times": int(was.get("times") or 0) + 1, **extra}
    _change(fn)


def refused(kind: str, region: str, sid: str, name: str, graded: dict | None, part: str = "build") -> None:
    """A new build whose checks found a P0: said and listed with its codes. `graded`: the switch's summary (counts, findings). Never raises."""
    try:
        fs = [f for f in (graded or {}).get("findings") or [] if isinstance(f, dict) and f.get("severity") == "P0"]
        n = int(((graded or {}).get("counts") or {}).get("P0") or len(fs))
        words = f"{n} P0: " + ("; ".join(f"{f.get('code')} {f.get('subject') or '-'}: {str(f.get('message') or '')[:160]}" for f in fs[:LISTED])
                               or "no finding listed")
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
    return sorted((v for v in stored(fresh=True).values() if isinstance(v, dict)), key=lambda x: str(x.get("at") or ""), reverse=True)


def _no_line_check() -> autofix.Check:
    """Listed, never mailed: the decks are right, only silent."""
    d = no_lines()
    names = ", ".join(sorted(f"{v.get('name')} ({k.split(':', 1)[-1]}, {k[:2]})" for k, v in d.items() if isinstance(v, dict))[:12])
    return autofix.Check(id="engine-no-line", name="Decks: no line on what the company does", owner_only=True, mail=False, to="/admin/decks",
                         problem=f"{len(d)} {'company' if len(d) == 1 else 'companies'}: {names}{f'; and {len(d) - 12} more' if len(d) > 12 else ''}" if d else None,
                         action="No industry, no segments and no whole sentence of its own is stored for them, so their decks say nothing there. An industry in the "
                                "company's record gives the line at its next build.")


@autofix.source
def checks() -> list[autofix.Check]:
    """One check for all of them: listed at once, mailed at most once a day while any is open."""
    rs = rows()
    said = "; ".join(f"{x.get('name')} ({x.get('region')}) {x.get('how')}: {', '.join(x.get('codes') or []) or '?'}" for x in rs[:6])
    n = len(rs)
    return [autofix.Check(id="engine-refused", name="Decks: new builds refused or crashed", owner_only=True, remind=1, to="/admin/decks",
                          problem=f"{n} {'subject' if n == 1 else 'subjects'}: {said}{f'; and {n - 6} more' if n > 6 else ''}" if rs else None,
                          action="The last version that passed is served meanwhile, or the page says the deck isn't ready. The server's log has a line "
                                 "\"engine: ... refused\" or \"engine: ... crashed\" for each; the engine's rule needs a developer's look."),
            _no_line_check()]
