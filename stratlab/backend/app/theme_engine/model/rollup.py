"""C (cdeck4a, company plan 5.4, phase 4): the theme roll-up, "which companies in this theme carry these", and the theme's hidden trends,
as aggregates over the theme's counted members' stored company flag sets (company_engine/flagsets.py), never a filing.

- `overlay(model, sets)`: a copy of the theme model with the roll-up's aggregates added (ids "rollup:..."), so the documents print every
  count and figure through refs like any other (C1, C2, C4); the model itself, its hash and its key are untouched: the served documents
  of every theme are built from the model alone, exactly as before.
- Counts: the counted members with a company deck built (a published company model) and those carrying a check that stands out (the
  company deck's own headline rule, flags/rules.stands_out): theme-wide, by part (layer), by check, and by check and part; the
  positives that fired, by positive; each company's checks that stand out.
- Trends: lens/insights.member_trends (capacity coming on stream, margin pressure showing first in the smaller companies, where working
  capital is stretching), each a fact with its figures.
- Who sees it: COMPANY_FLAGS_AUDIENCE (company_engine/docs/sections/flags.allowed: admin only until the owner widens it after a lawyer's
  read). `documents` builds the admin variant of the analysis deck and the web page; nothing here is on the served path.
Pure: `sets` is handed in ({symbol: flag set}); `read_sets` is the one reader of the store."""
from __future__ import annotations

from typing import Any, Callable

from ..contracts import Aggregate, ThemeModel

PREFIX = "rollup:"


def _count(aid: str, members: list[str], of: int, scope: str = "theme", **extra) -> Aggregate:
    return Aggregate(id=aid, metric="rollup", method="count", value=float(len(members)), n=len(members), of=of, members=sorted(members),
                     scope=scope, extra=extra)


def counted(model: ThemeModel) -> dict[str, str]:
    from ..lens.insights import counted_of
    return counted_of(model)


def carried(fs: dict) -> list[dict]:
    """The checks of a company's flag set that stand out, in its order."""
    return [f for f in (fs or {}).get("flags") or [] if f.get("stands_out")]


def aggregates(model: ThemeModel, sets: dict[str, dict]) -> dict[str, Aggregate]:
    """The roll-up's counts over the counted members' flag sets (`sets`: {symbol: flag set}; members without one have no deck built)."""
    where = counted(model)
    sets = {s: fs for s, fs in (sets or {}).items() if s in where and isinstance(fs, dict)}
    out: dict[str, Aggregate] = {}
    decks = sorted(sets)
    carry = sorted(s for s in decks if carried(sets[s]))
    out["rollup:decks"] = _count("rollup:decks", decks, len(where))
    out["rollup:carry"] = _count("rollup:carry", carry, len(decks))
    layers: dict[str, list[str]] = {}
    for s in decks:
        layers.setdefault(where[s], []).append(s)
    by_check: dict[str, list[str]] = {}
    by_check_layer: dict[tuple[str, str], list[str]] = {}
    names: dict[str, str] = {}
    for s in decks:
        for f in carried(sets[s]):
            by_check.setdefault(f["id"], []).append(s)
            by_check_layer.setdefault((f["id"], where[s]), []).append(s)
            names.setdefault(f["id"], f.get("name") or f["id"])
        n = len(carried(sets[s]))
        out[f"rollup:co:{s}:checks:count"] = Aggregate(id=f"rollup:co:{s}:checks:count", metric="rollup", method="count", value=float(n), n=1,
                                                  of=len(sets[s].get("flags") or []), members=[s], scope="theme",
                                                  extra={"checks": [f["id"] for f in carried(sets[s])]})
    for lid, syms in layers.items():
        out[f"rollup:layer:{lid}:decks"] = _count(f"rollup:layer:{lid}:decks", syms, len([s for s in where if where[s] == lid]), f"layer:{lid}")
        out[f"rollup:layer:{lid}:carry"] = _count(f"rollup:layer:{lid}:carry", [s for s in syms if carried(sets[s])], len(syms), f"layer:{lid}")
    for cid, syms in by_check.items():
        out[f"rollup:check:{cid}:companies:count"] = _count(f"rollup:check:{cid}:companies:count", syms, len(decks), name=names[cid])
    for (cid, lid), syms in by_check_layer.items():
        out[f"rollup:check:{cid}:layer:{lid}"] = _count(f"rollup:check:{cid}:layer:{lid}", syms, len(layers[lid]), f"layer:{lid}")
    pos: dict[str, list[str]] = {}
    pnames: dict[str, str] = {}
    for s in decks:
        for p in sets[s].get("positives") or []:
            pos.setdefault(p["id"], []).append(s)
            pnames.setdefault(p["id"], p.get("name") or p["id"])
    for pid, syms in pos.items():
        out[f"rollup:positive:{pid}:companies:count"] = _count(f"rollup:positive:{pid}:companies:count", syms, len(decks), name=pnames[pid])
    return out


def overlay(model: ThemeModel, sets: dict[str, dict]):
    """(the model with the roll-up's and the trends' aggregates added, the trends (lens/insights.MemberTrends)). Pure."""
    from ..lens.insights import member_trends
    aggs = aggregates(model, sets)
    trends = member_trends(model, sets)
    added = {**aggs, **trends.aggregates}
    clash = sorted(k for k in added if k in model.aggregates or not k.startswith(PREFIX))
    if clash:
        raise ValueError(f"roll-up ids clash with the model's: {', '.join(clash[:5])}")
    return model.model_copy(update={"aggregates": {**model.aggregates, **added}}), trends


def documents(model: ThemeModel, sets: dict[str, dict], about: dict | None = None, primer: dict | None = None,
              audience: str = "admin", env: dict | None = None) -> dict[str, Any]:
    """The admin variant: {"model": the overlaid model, "analysis": DocSpec, "web": DocSpec, "trends": MemberTrends}, the roll-up's
    sections in both; for a reader outside COMPANY_FLAGS_AUDIENCE the documents as served (no roll-up). The guide is not changed."""
    from ...company_engine.docs.sections import flags as flags_page
    from ..docs import analysis, web
    from ..docs.sections.base import Ctx, ctx_for
    if not flags_page.allowed(audience, env):
        base = ctx_for(model, "analysis", about, None, primer)
        fresh = lambda kind: Ctx(model, kind, base.blurbs, base.layer_text, base.insights, base.primer, [], base.lines)   # noqa: E731
        return {"model": model, "analysis": analysis.build(model, ctx=fresh("analysis")), "web": web.build(model, ctx=fresh("web")),
                "trends": None}
    over, trends = overlay(model, sets)
    base = ctx_for(over, "analysis", about, None, primer)
    roll = {"sets": {s: fs for s, fs in (sets or {}).items() if s in counted(over)}, "region": over.header.region}

    def fresh(kind):
        c = Ctx(over, kind, base.blurbs, base.layer_text, base.insights, base.primer, [], base.lines)
        c.rollup = roll
        c.trends = trends
        return c
    return {"model": over, "analysis": analysis.build(over, ctx=fresh("analysis")), "web": web.build(over, ctx=fresh("web")), "trends": trends}


def read_sets(model: ThemeModel, reader: Callable[[str, str], dict | None] | None = None, store=None) -> dict[str, dict]:
    """{symbol: flag set} of the theme's counted members that have one, from the store (company_engine/flagsets.stored) or `reader`."""
    region = model.header.region
    syms = sorted(counted(model))
    if reader is None:
        from ...company_engine import flagsets
        return flagsets.many(region, syms, store)
    out = {}
    for s in syms:
        got = reader(region, s)
        if isinstance(got, dict):
            out[s] = got
    return out
