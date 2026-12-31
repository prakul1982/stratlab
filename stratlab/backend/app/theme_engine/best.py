"""The best version served (serve170, the owner, 13 Dec): whenever a theme or a company is served by its engine, the version served is
chosen among candidates graded with the same checks (the switch's: switch.summary of the whole gate):

1. "new": the build just made;
2. "good": the last good build kept in the store (store.good: the last build whose whole grade had no P0; before the first such build
   since this rule, the publish pointer's model, graded the same way).

(rm199: v1's deck is gone, and with it the third candidate, "v1", and the earlier rule, `legacy`, that could fall back to it.)

- The new build is served whenever it has no P0 (rel247, the owner: "I want everything to be new"). Until then the higher score won, so a
  build kept before a fix was served over every fresh one a point under it (the owner's IndiGo deck and Excel model of 26 Dec: the copy of
  25 Dec, with no market value, a day after the value was put right). The last good build is served only where the new one has a P0 or crashed.
- depth210: a grade carries the version of the checks that made it (switch.summary's "gates_v"): grades of two versions are not compared
  (a build kept as A 100 before a check existed would be served for good over every newer build the check marks), the newer checks' first;
  a kept grade of an earlier version is worked out again when its build is the one being served.
- rm199 (the owner: "scrap the old one fully"): a candidate with a P0 is never served. When every candidate has a P0 (or there is none),
  nothing is served (`served` None): the caller answers "not ready" and records it (served "none", urgent), and Admin lists it.

A build's grade is worked out once and kept (at most GRADES_KEPT a theme and market, the newest kept, under one store key), so a page view
grades a model only the first time it is served. The choice is recorded on the theme's switch row ("serve"), written only when it
changes.

cdeck0 (company plan 3.2 and 6.2, additive): every function takes a `subject`, "theme" (the default: everything exactly as before, the same
store keys) or "company" (the company engine's decks, `tid` its symbol). A company's store keys carry the subject as a prefix
("company:<SYM>"), so no theme key changes; its switch (the grades kept, the switch row) and its model contract are the company
engine's own (SWITCHES, MODELS), imported only when a company is served."""
from __future__ import annotations

import importlib
from types import SimpleNamespace

from .. import refigured

STAGE = "gates"
GRADES_KEPT = 4
REFUSED = 4                        # findings of a refused new build the choice keeps in words
LISTED = 8                         # findings each candidate keeps in the switch row (the served one keeps its P0s for the notice)
PRIO = {"new": 2, "good": 1}
WORDS = {"new": "the new build", "good": "the last good build"}
SUBJECTS = ("theme", "company")
SWITCHES = {"theme": "app.theme_engine.switch", "company": "app.company_engine.switch"}          # the company's from phase 1
MODELS = {"theme": ("app.theme_engine.contracts", "ThemeModel"), "company": ("app.company_engine.contracts", "CompanyModel")}


def _sid(tid: str, subject: str = "theme") -> str:
    """The id a subject's keys are kept under: a theme's own id (unchanged), else "<subject>:<id>" ("company:TCS")."""
    if subject not in SUBJECTS:
        raise ValueError(f"not a subject: {subject}")
    return tid if subject == "theme" else f"{subject}:{tid}"


def _switch(subject: str = "theme"):
    """The subject's switch module (summary, whole_gate, kept_findings, states, _change, STATE)."""
    if subject == "theme":
        from . import switch
        return switch
    return importlib.import_module(SWITCHES[subject])


def _model_cls(subject: str = "theme"):
    if subject == "theme":
        from .contracts import ThemeModel
        return ThemeModel
    mod, name = MODELS[subject]
    return getattr(importlib.import_module(mod), name)


def p0(c: dict | None) -> int:
    return int(((c or {}).get("counts") or {}).get("P0") or 0)


def score(c: dict | None) -> int:
    try:
        return int((c or {}).get("score") or 0)
    except (TypeError, ValueError):
        return 0


# ---------- grades kept (bounded: one key a theme and market) ----------
def _memo_key(r: str, tid: str, subject: str = "theme") -> list[str]:
    return ["serve-grades", r, _sid(tid, subject)]


def graded(store, r: str, tid: str, model_key: str, subject: str = "theme") -> dict | None:
    try:
        got = store.get(STAGE, _memo_key(r, tid, subject)) or {}
    except Exception:
        return None
    for x in got.get("items") or []:
        if isinstance(x, dict) and x.get("model_key") == model_key:
            return x.get("graded") if gates_v(x.get("graded")) >= _gates_now(subject) or not gates_v(x.get("graded")) else None
    return None


def gates_v(c: dict | None) -> int:
    """The version of the checks a kept grade was made by; 0 for one kept before grades said it."""
    try:
        return int((c or {}).get("gates_v") or 0)
    except (TypeError, ValueError):
        return 0


def _gates_now(subject: str = "theme") -> int:
    if subject == "theme":
        from . import versions
        return versions.version("gates")
    from ..company_engine import versions as CV
    return CV.version("gates")


def remember(store, r: str, tid: str, model_key: str, summ: dict, subject: str = "theme") -> None:
    """Keep a build's grade (switch.summary) for the theme, the newest GRADES_KEPT."""
    if not model_key or not isinstance(summ, dict):
        return
    try:
        got = store.get(STAGE, _memo_key(r, tid, subject)) or {}
        items = [x for x in got.get("items") or [] if isinstance(x, dict) and x.get("model_key") != model_key]
        items = (items + [{"model_key": model_key, "graded": summ}])[-GRADES_KEPT:]
        store.put(STAGE, _memo_key(r, tid, subject), {"items": items}, label=tid, region=r)
    except Exception as e:
        print("theme engine: build grade not kept:", type(e).__name__, str(e)[:120])


def grade_build(store, r: str, tid: str, built, words=None, gate=None, subject: str = "theme") -> dict:
    """The whole grade of one build (switch.summary of switch.whole_gate), worked out once and kept."""
    switch = _switch(subject)
    got = graded(store, r, tid, built.model_key, subject)
    if got is not None:
        return got
    summ = switch.summary(switch.whole_gate(built, words, gate))
    remember(store, r, tid, built.model_key, summ, subject)
    return summ


# ---------- the candidates ----------
def note_good(store, r: str, tid: str, model_key: str, summ: dict, subject: str = "theme") -> None:
    """A build whose whole grade has no P0 becomes the last good build (written only when it is another model)."""
    if p0(summ) or summ.get("passed") is False:
        return
    try:
        sid = _sid(tid, subject)
        cur = store.good(r, sid)
        if cur and cur.get("model_key") == model_key and (r != "US" or (cur.get("graded") or {}).get(refigured.RULE_KEY) == refigured.rule()):
            return
        store.keep_good(r, sid, model_key, {**_brief(summ), refigured.RULE_KEY: refigured.rule()})
    except Exception as e:
        print("theme engine: last good build not kept:", type(e).__name__, str(e)[:120])


def _brief(summ: dict, n: int = LISTED) -> dict:
    return {**{k: v for k, v in summ.items() if k not in ("findings", "id", "model_key")}, "findings": list(summ.get("findings") or [])[:n]}


def _again(store, r: str, tid: str, key: str, model, words, gate, subject: str) -> dict:
    """ov252: an older build graded by today's checks (its model's own and its documents'), kept, and said on the good pointer when it passes."""
    from .contracts import GateReport
    if subject == "theme":
        from .gates import figures as F
        from .gates.run import _sorted, grade
        rep = grade(_sorted(F.check(model, {}))) if hasattr(model, "aggregates") else GateReport(stage="model")
    else:
        from ..company_engine.gates.company import report
        rep = report(model)
    switch = _switch(subject)
    summ = switch.summary(switch.whole_gate(SimpleNamespace(model=model, report=rep, model_key=key), words(model) if callable(words) else words, gate))
    remember(store, r, tid, key, summ, subject)
    if not p0(summ) and summ.get("passed") is not False:
        was = ((store.good(r, _sid(tid, subject)) or {}).get("graded") or {}).get(refigured.RULE_KEY)          # graded again, made from the same figures
        store.keep_good(r, _sid(tid, subject), key, {**_brief(summ), refigured.RULE_KEY: was})
    return summ


def good_candidate(store, r: str, tid: str, new_key: str, words=None, gate=None, subject: str = "theme", again: bool = True) -> tuple[dict | None, object | None]:
    """(the last good build as a candidate, its model) or (None, None). ov252: a grade made by earlier checks is worked out again (`again` False: the
    new build passes and this one is not served, so its old grade will do). Before any good build is kept, the publish pointer's model, graded
    the same way (its model's kept gate report and its documents). `words`: the documents' words, or a function of the model giving them
    (read only when that model must be graded)."""
    from .contracts import GateReport, from_json
    try:
        Model = _model_cls(subject)
        sid = _sid(tid, subject)
        ptr = store.good(r, sid)
        if ptr and ptr.get("model_key") and ptr["model_key"] != new_key:
            got = store.get_model(ptr["model_key"])
            if got is not None:
                model, summ = from_json(Model, got), ptr.get("graded") or {}
                if refigured.outdated(r, summ.get(refigured.RULE_KEY), getattr(model, "companies", None) or [tid]):
                    return None, None              # Release 260: it passed on figures today's rules read otherwise
                if again and gates_v(summ) < _gates_now(subject):
                    summ = _again(store, r, tid, ptr["model_key"], model, words, gate, subject)
                return {**summ, "id": "good", "model_key": ptr["model_key"]}, model
        pub = store.published(r, sid)
        if not ptr and pub and pub.get("model_key") and pub["model_key"] != new_key:
            got = store.get_model(pub["model_key"])
            rep = store.get(STAGE, [pub["model_key"]])
            if got is not None and rep is not None:
                model = from_json(Model, got)
                if refigured.outdated(r, None, getattr(model, "companies", None) or [tid]):
                    return None, None
                b = SimpleNamespace(model=model, report=GateReport.model_validate(rep), model_key=pub["model_key"])
                summ = graded(store, r, tid, pub["model_key"], subject)
                if summ is None:
                    summ = grade_build(store, r, tid, b, words(model) if callable(words) else words, gate, subject)
                note_good(store, r, tid, pub["model_key"], summ, subject)
                return {**summ, "id": "good", "model_key": pub["model_key"]}, model
    except Exception as e:
        print("theme engine: last good build not read:", type(e).__name__, str(e)[:120])
    return None, None


# ---------- the rule ----------
def choose(cands: list[dict]) -> dict:
    """{"served": id or None, "urgent", "why", "legacy"} from graded candidates (see the module's note). `served` None: no candidate passes
    (rm199: the caller answers "not ready", never a version with a P0)."""
    cands = [c for c in cands if isinstance(c, dict) and c.get("id") in PRIO]
    if not cands:
        return {"served": None, "urgent": True, "legacy": False, "why": "no build has a grade yet"}
    clean = [c for c in cands if not p0(c)]
    if clean:
        new = next((c for c in clean if c["id"] == "new"), None)
        best = new or max(clean, key=lambda c: (gates_v(c), score(c), PRIO[c["id"]]))
        others = [c for c in cands if c is not best]
        beat = "; ".join(f"{WORDS[c['id']]} {c.get('grade') or '?'} ({score(c)}{', ' + str(p0(c)) + ' P0' if p0(c) else ''})" for c in others)
        by = "is the newest data" if new else "the highest score of those kept"
        why = f"{WORDS[best['id']]} has no P0 and {by} ({best.get('grade') or '?'}, {score(best)})" + (f"; against {beat}" if beat else "")
        return {"served": best["id"], "urgent": False, "legacy": False, "why": why}
    least = min(cands, key=lambda c: (p0(c), -score(c), -PRIO[c["id"]]))
    return {"served": None, "urgent": True, "legacy": False,
            "why": f"no build passes: every one graded has a P0 ({WORDS[least['id']]} the fewest, {p0(least)}, score {score(least)})"}


def decision(cands: list[dict], pick: dict, served: str, mode: str, would: bool, served_summary: dict | None) -> dict:
    """What the switch row keeps: the candidate served and why, each candidate's grade, and whether it is urgent."""
    from datetime import datetime, timezone

    from .. import engine_watch
    return {"served": served, "why": pick["why"] if not pick.get("legacy") else f"{pick['why']}: {WORDS.get(served, served)}",
            "urgent": bool(pick.get("urgent")), "legacy": bool(pick.get("legacy")), "mode": mode, "would": bool(would),
            "known_issues": p0(served_summary),
            "grade": (served_summary or {}).get("grade"), "score": (served_summary or {}).get("score"),
            "model_key": next((c.get("model_key") for c in cands if c.get("id") == served), "") or "",
            # ov r32 (Gold miners and JK Paper: "F (58, 2 P0)", and nowhere which two): what refused the new build, each with its code and place
            "refused": next((engine_watch.p0_words(c, REFUSED, 200) for c in cands if c.get("id") == "new" and p0(c)), "") if served != "new" else "",
            "candidates": [{"id": c["id"], "model_key": str(c.get("model_key") or c.get("key") or "")[:40], "grade": c.get("grade"),
                            "score": c.get("score"), "counts": c.get("counts")} for c in cands],
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def _same(a: dict | None, b: dict | None) -> bool:
    keys = ("served", "urgent", "legacy", "mode", "would", "known_issues", "model_key", "score")
    return bool(a) and bool(b) and all(a.get(k) == b.get(k) for k in keys)


def record(r: str, tid: str, dec: dict, theme: str = "", subject: str = "theme") -> None:
    """Keep the decision on the theme's switch row ("serve"), only when it changed (the same version, refused for another reason: since the day it was first served).
    Never raises."""
    k = f"{r}:{tid}"
    known = lambda was: _same(was, dec) and (was.get("refused") or "") == (dec.get("refused") or "")          # noqa: E731
    try:
        switch = _switch(subject)
        if known((switch.states().get(k) or {}).get("serve")):
            return

        def fn(d):
            rec = d.get(k) if isinstance(d.get(k), dict) else {"region": r, "theme_id": tid, "theme": theme or tid}
            was = rec.get("serve")
            if known(was):
                return None
            rec["serve"] = {**dec, "at": was.get("at") or dec.get("at")} if _same(was, dec) else dec
            d[k] = rec
            return None
        switch._change(switch.STATE, fn)
    except Exception as e:
        print("theme engine: served version not recorded:", type(e).__name__, str(e)[:120])


# ---------- Admin ----------
from fastapi import APIRouter, Depends  # noqa: E402

router = APIRouter(prefix="/admin/theme-engine", tags=["admin"])


def _admin():
    from ..admin import admin_profile
    return admin_profile


@router.get("/known-issues")
def known_issues_route(_=Depends(_admin())):
    """The themes being served with known issues, worst first (switch.known_issues_list), and the shadow themes whose would-be version has them;
    "refused": every subject whose newest build was refused or crashed, both engines, with its codes and place (engine_watch); "medians": the themes
    whose medians moved from one making to the next, with what changed (median_watch)."""
    from .. import engine_watch
    from . import switch
    return {**switch.known_issues_list(), "refused": engine_watch.rows(), "medians": engine_watch.moves()}
