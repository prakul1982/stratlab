"""The best version served (serve170, the owner, 13 Dec): whenever a theme is served by the engine (v2data, v2), and as the decision recorded
for each shadow build, the version served is chosen among candidates graded with the same checks (the switch's: switch.summary of the
whole gate for an engine build, v1_grade's review of v1's deck for v1):

1. "new": the build just made;
2. "good": the last good build kept in the store (store.good: the last build whose whole grade had no P0; before the first such build
   since this rule, the publish pointer's model, graded the same way);
3. "v1": v1's deck as v1_grade graded it (the switch's kept findings, else its record), never graded here.

- The candidate with no P0 and the highest score is served; on equal scores the newer build, and v1 only when it grades strictly better.
- When every candidate has a P0, the one with the fewest P0, then the highest score, and the theme is flagged urgent (Admin).
- When every graded candidate has a P0 and v1 has no grade yet (so nothing says v1 is better or worse), the earlier rule stands (`legacy`:
  the new build when its model's gates pass, else the publish pointer's, else v1), and the theme is flagged urgent.

Nothing here runs unless a theme is on the engine. A build's grade is worked out once and kept (at most GRADES_KEPT a theme and market,
the newest kept, under one store key), so a page view grades a model only the first time it is served. The choice is recorded on the
theme's switch row ("serve"), written only when it changes; under shadow it is what WOULD be served ("would": true) and v1 is served
exactly as before.

cdeck0 (company plan 3.2 and 6.2, additive): every function takes a `subject`, "theme" (the default: everything exactly as before, the same
store keys) or "company" (the company engine's decks, `tid` its symbol). A company's store keys carry the subject as a prefix
("company:<SYM>"), so no theme key changes; its switch (the grades kept, v1's grade, the switch row) and its model contract are the company
engine's own (SWITCHES, MODELS), imported only when a company is served."""
from __future__ import annotations

import importlib
from types import SimpleNamespace

STAGE = "gates"
GRADES_KEPT = 4
LISTED = 8                         # findings each candidate keeps in the switch row (the served one keeps its P0s for the notice)
PRIO = {"new": 2, "good": 1, "v1": 0}
WORDS = {"new": "the new build", "good": "the last good build", "v1": "v1's deck"}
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
            return x.get("graded")
    return None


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
        if cur and cur.get("model_key") == model_key:
            return
        store.keep_good(r, sid, model_key, _brief(summ))
    except Exception as e:
        print("theme engine: last good build not kept:", type(e).__name__, str(e)[:120])


def _brief(summ: dict, n: int = LISTED) -> dict:
    return {**{k: v for k, v in summ.items() if k not in ("findings", "id", "model_key")}, "findings": list(summ.get("findings") or [])[:n]}


def good_candidate(store, r: str, tid: str, new_key: str, words=None, gate=None, subject: str = "theme") -> tuple[dict | None, object | None]:
    """(the last good build as a candidate, its model) or (None, None). Before any good build is kept, the publish pointer's model, graded
    the same way (its model's kept gate report and its documents). `words`: the documents' words, or a function of the model giving them
    (read only when that model must be graded)."""
    from .contracts import GateReport
    try:
        Model = _model_cls(subject)
        sid = _sid(tid, subject)
        ptr = store.good(r, sid)
        if ptr and ptr.get("model_key") and ptr["model_key"] != new_key:
            got = store.get_model(ptr["model_key"])
            if got is not None:
                return {**(ptr.get("graded") or {}), "id": "good", "model_key": ptr["model_key"]}, Model.model_validate(got)
        pub = store.published(r, sid)
        if not ptr and pub and pub.get("model_key") and pub["model_key"] != new_key:
            got = store.get_model(pub["model_key"])
            rep = store.get(STAGE, [pub["model_key"]])
            if got is not None and rep is not None:
                model = Model.model_validate(got)
                b = SimpleNamespace(model=model, report=GateReport.model_validate(rep), model_key=pub["model_key"])
                summ = graded(store, r, tid, pub["model_key"], subject)
                if summ is None:
                    summ = grade_build(store, r, tid, b, words(model) if callable(words) else words, gate, subject)
                note_good(store, r, tid, pub["model_key"], summ, subject)
                return {**summ, "id": "good", "model_key": pub["model_key"]}, model
    except Exception as e:
        print("theme engine: last good build not read:", type(e).__name__, str(e)[:120])
    return None, None


def v1_candidate(store, r: str, tid: str, subject: str = "theme") -> dict | None:
    """v1's deck as v1_grade graded it (the switch's kept findings, else its record), or None when it has no grade yet."""
    got = None
    try:
        switch = _switch(subject)
        got = switch.kept_findings(store, r, tid, "v1")
    except Exception:
        got = None
    if not got:
        try:
            got = (_switch(subject).states().get(f"{r}:{tid}") or {}).get("v1")
        except Exception:
            got = None
    if not isinstance(got, dict) or got.get("grade") is None:
        return None
    return {**got, "id": "v1"}


# ---------- the rule ----------
def choose(cands: list[dict]) -> dict:
    """{"served": id or None, "urgent", "why", "legacy"} from graded candidates (see the module's note). `served` None with `legacy` True:
    every candidate has a P0 and v1 has no grade, so the caller applies the earlier rule."""
    cands = [c for c in cands if isinstance(c, dict) and c.get("id") in PRIO]
    if not cands:
        return {"served": None, "urgent": True, "legacy": True, "why": "no candidate has a grade yet"}
    clean = [c for c in cands if not p0(c)]
    if clean:
        best = max(clean, key=lambda c: (score(c), PRIO[c["id"]]))
        others = [c for c in cands if c is not best]
        beat = "; ".join(f"{WORDS[c['id']]} {c.get('grade') or '?'} ({score(c)}{', ' + str(p0(c)) + ' P0' if p0(c) else ''})" for c in others)
        why = f"{WORDS[best['id']]} has no P0 and the highest score ({best.get('grade') or '?'}, {score(best)})" + (f"; against {beat}" if beat else "")
        return {"served": best["id"], "urgent": False, "legacy": False, "why": why}
    if not any(c["id"] == "v1" for c in cands):
        return {"served": None, "urgent": True, "legacy": True,
                "why": "every engine build graded has a P0 and v1's deck has no grade yet, so the earlier rule chose"}
    best = min(cands, key=lambda c: (p0(c), -score(c), -PRIO[c["id"]]))
    return {"served": best["id"], "urgent": True, "legacy": False,
            "why": f"every candidate has a P0: {WORDS[best['id']]} has the fewest ({p0(best)}), score {score(best)}"}


def legacy(new_passed: bool, has_pointer: bool) -> str:
    """The earlier rule: the new build when its model's gates pass, else the publish pointer's model, else v1."""
    return "new" if new_passed else "good" if has_pointer else "v1"


def decision(cands: list[dict], pick: dict, served: str, mode: str, would: bool, served_summary: dict | None) -> dict:
    """What the switch row keeps: the candidate served and why, each candidate's grade, and whether it is urgent."""
    from datetime import datetime, timezone
    return {"served": served, "why": pick["why"] if not pick.get("legacy") else f"{pick['why']}: {WORDS.get(served, served)}",
            "urgent": bool(pick.get("urgent")), "legacy": bool(pick.get("legacy")), "mode": mode, "would": bool(would),
            "known_issues": p0(served_summary),
            "grade": (served_summary or {}).get("grade"), "score": (served_summary or {}).get("score"),
            "model_key": next((c.get("model_key") for c in cands if c.get("id") == served), "") or "",
            "candidates": [{"id": c["id"], "model_key": str(c.get("model_key") or c.get("key") or "")[:40], "grade": c.get("grade"),
                            "score": c.get("score"), "counts": c.get("counts")} for c in cands],
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def _same(a: dict | None, b: dict | None) -> bool:
    keys = ("served", "urgent", "legacy", "mode", "would", "known_issues", "model_key", "score")
    return bool(a) and bool(b) and all(a.get(k) == b.get(k) for k in keys)


def record(r: str, tid: str, dec: dict, theme: str = "", subject: str = "theme") -> None:
    """Keep the decision on the theme's switch row ("serve"), only when it changed. Never raises."""
    k = f"{r}:{tid}"
    try:
        switch = _switch(subject)
        if _same((switch.states().get(k) or {}).get("serve"), dec):
            return

        def fn(d):
            rec = d.get(k) if isinstance(d.get(k), dict) else {"region": r, "theme_id": tid, "theme": theme or tid}
            if _same(rec.get("serve"), dec):
                return None
            rec["serve"] = dec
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
    """The themes being served with known issues, worst first (switch.known_issues_list), and the shadow themes whose would-be version has them."""
    from . import switch
    return switch.known_issues_list()
