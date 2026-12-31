"""The medians of a theme from one making to the next (ov r32): the companies and the price date behind each are kept, and one that moved is listed for Admin.

A part's median is what a reader compares a company with, and it can move for a reason nobody looked at: a company joined the part, a source sent one figure
otherwise, a rule changed. The model of a build holds the companies in each median, the ones left out with why, and the date of its prices; a compact copy of
the last passing build's is kept beside the theme's last-good pointer (Store.keep_medians: one record a theme, written over), so two makings can be set side by
side after the older model is gone. A median over MOVED apart is listed with what changed: the companies in it, the prices' date, or neither, which is the one
to look at first. Listed only (engine_watch.moved): the page prints today's median, which passed every check. Nothing here raises into a build."""
from __future__ import annotations

from .docs import fmt

MOVED = 0.05                    # of the earlier median
POINTS = 1.0                    # ...and for a percentage at least a point: a growth of 0.4% that becomes 0.5% is no move
PRICED = frozenset({"cap", "pe", "pb", "ps", "ev_ebitda", "div_yield"})
LISTED = 12                     # medians said a theme, those nobody can explain first


def of(model, key: str = "") -> dict:
    """What is kept of a model: {"model_key", "prices", "at", "m": {aggregate id: [the median, the companies in it]}}, for the theme and its parts."""
    h = model.header
    return {"model_key": key, "prices": h.prices_as_of, "at": h.built_at,
            "m": {a.id: [a.value, list(a.members)] for a in model.aggregates.values()
                  if a.method == "median" and a.value is not None and (a.scope == "theme" or a.scope.startswith("layer:"))}}


def moved(was: dict, now: dict, model) -> list[dict]:
    """The medians of both makings that are over MOVED apart: {"id", "part", "measure", "was", "now", "joined", "left", "why"}, the unexplained first."""
    parts = {f"layer:{x.def_.id}": x.def_.name for x in model.layers}
    out = []
    for i, (new, members) in now["m"].items():
        if i not in was["m"]:
            continue
        (old, before), a = was["m"][i], model.aggregates[i]
        kind = fmt.kind_of(a.metric, "", a.unit)
        gap = abs(new - old)
        if gap <= MOVED * abs(old) or (kind in ("pct", "chg") and gap < POINTS):
            continue
        joined, left = sorted(set(members) - set(before)), sorted(set(before) - set(members))
        redated = a.metric in PRICED and was.get("prices") != now.get("prices")
        why = "the companies in it changed" if joined or left else "the prices are of another day" if redated else "the same companies" + (
            " and the same prices" if a.metric in PRICED else "") + ": their figures changed"
        out.append({"id": i, "part": parts.get(a.scope) or "The whole theme", "measure": fmt.label(a.metric), "was": fmt.show(old, kind, "ok", a.unit),
                    "now": fmt.show(new, kind, "ok", a.unit), "joined": joined, "left": left, "why": why, "by": round(gap / abs(old), 3) if old else None,
                    "plain": not (joined or left or redated)})
    return sorted(out, key=lambda x: (not x["plain"], -(x["by"] or 9e9), x["id"]))


def note(store, r: str, tid: str, name: str, model, key: str) -> list[dict]:
    """A passing build's medians set against the last passing build's, the moves listed for Admin, and this build's kept in its place. Never raises."""
    try:
        was = store.medians(r, tid)
        if was and was.get("model_key") == key:
            return []
        now = of(model, key)
        got = moved(was, now, model) if was else []
        if got:
            from .. import engine_watch
            engine_watch.moved(r, tid, name, got[:LISTED], len(got), str(was.get("prices") or ""), str(now.get("prices") or ""))
        store.keep_medians(r, tid, now)
        return got
    except Exception as e:
        print("theme engine: medians not compared:", type(e).__name__, str(e)[:120])
        return []
