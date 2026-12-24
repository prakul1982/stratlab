"""r1c (theme engine rebuild, release 1, builder C): for the site's owner only, every stored input a theme's dive is built from, so the golden
set (tests/golden/<theme>/inputs.json.gz, tools/golden_capture.py) can replay a theme offline with no AI and no outside read.

GET /admin/theme-engine/golden-inputs?q=<theme>&region=IN|US

It is the placement inputs (theme_routes.placement_inputs: the checked map, the kept answer, descriptions, stored facts and figures) extended
with what the figures stage reads: each member's stored public page facts (its years and its kept quarters), its index row (the newest
close and market value), its stored sector-metrics piece, its stored business segments, the theme's kept dive (the shared store's, never
worked out here) and the industry primer kept for the map. Read-only: nothing is built, asked of the AI or read from a source; a value that
is not stored is null (a data gap, never a zero).

int163: also the theme's business-update figures (`business`: theme_routes.business_of on the checked map, the stored reads exactly as
GET /research/theme-dive/business answers an allowed plan; null for a US theme, as the public capture kept it), so an admin capture holds what
the public capture held. The company pages (`companies`) and the review's names (`named`) are read by tools/golden_capture.py through the
public route, as before: a company page reads its sources, which this route never does."""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends

from .admin import admin_profile


router = APIRouter(tags=["admin"])

SCHEMA = "golden-inputs/1"


def _quiet(fn, *a):
    try:
        return fn(*a)
    except Exception as e:                      # a stored value that can't be read is a gap in the capture, never a failed capture
        print("golden inputs: not read:", getattr(fn, "__name__", "?"), type(e).__name__, str(e)[:100])
        return None


def _segments(region: str, sym: str):
    if region != "IN":                  # rel216: as theme_routes' reader: a bare symbol's read is an Indian company's
        return None
    from . import deepdive
    return (((deepdive.stored(sym) or {}).get("business") or {}).get("segments")) or None


def _documents(region: str, sym: str):
    """design round 2: the company's whole stored document read (deepdive.stored(...)["business"]: its segments and its industry measures,
    beds, occupancy, ARPOB, capacity...), exactly as the engine's documents reader (figures/readers.documents_reader) reads it in production."""
    from . import deepdive
    b = ((deepdive.stored(f"US:{sym}" if region == "US" else sym) or {}).get("business")) or None
    if region == "IN":                  # data lane: with the collector's figures beside the read's own, as the engine's reader merges them
        from .intel import kpi_collect
        try:
            b = kpi_collect.with_collected(b, kpi_collect.stored(sym))
        except Exception as e:          # the collected figures unread are a gap in the capture, never the document read lost
            print("golden inputs: collected figures not read:", sym, type(e).__name__, str(e)[:100])
    return b


def collect(q: str, region: str, profile: dict) -> dict:
    from . import computed
    from .deckkit import primer as guide_primer
    from .intel import sector_metrics, theme_library, theme_routes
    R = theme_routes._routes()
    base = json.loads(theme_routes.placement_inputs(q, region, profile).body)
    r, theme, m, rows = R.theme_map(profile, region, q)
    m_ = theme_routes.with_descriptions(r, theme_routes.checked(r, theme, m))
    syms = sorted({c["ticker"] for v in (m_.get("value_chain") or []) + (m_.get("sub_themes") or [])
                   for c in v.get("companies") or [] if c.get("ticker")} | set(base.get("evidence") or {}))
    idx = {x["symbol"]: x for x in rows or [] if isinstance(x, dict) and x.get("symbol")}
    kept = _quiet(computed.get, theme_library.DIVE, theme_routes.dive_key(r, theme, m_))
    facts = {s: _quiet(R.public_facts, r, s) if callable(R.public_facts) else None for s in syms}
    return {"schema": SCHEMA, "source": "admin", "region": r, "theme": m.get("_library") or theme, "q": q,
            "map": m_, "dive": ((kept or {}).get("value") or {}).get("dive"), "dive_at": (kept or {}).get("at"),
            "placement": base,
            "page_facts": facts,
            "quarters": {s: (f or {}).get("quarters") for s, f in facts.items()},
            "closes": {s: {"price": (idx.get(s) or {}).get("price"), "date": str((idx.get(s) or {}).get("price_at") or "")[:10] or None,
                           "market_cap": (idx.get(s) or {}).get("market_cap")} for s in syms},
            "index_rows": {s: idx.get(s) for s in syms},
            "metrics": {s: _quiet(sector_metrics.stored, r, s) for s in syms},
            "segments": {s: _quiet(_segments, r, s) for s in syms},
            "documents": {s: _quiet(_documents, r, s) for s in syms},
            "facts": base.get("facts") or {}, "figures": base.get("figures") or {}, "evidence": base.get("evidence") or {},
            "primer": _quiet(guide_primer.stored, r, theme, m_),
            "business": _quiet(_business, r, theme, m) if r == "IN" else None}


def _business(r: str, theme: str, m: dict) -> dict:
    """The theme's business-update figures as GET /research/theme-dive/business gives them to an allowed plan (stored reads only)."""
    from .intel import theme_routes
    return theme_routes.business_of(r, theme_routes.checked(r, theme, m))


@router.get("/admin/theme-engine/golden-inputs")
def golden_inputs(q: str, region: str = "IN", profile=Depends(admin_profile)):
    # rel159 (CI: test_every_admin_route_requires_the_admin_profile): the owner check is admin.admin_profile, as on every /admin route
    from .intel import theme_routes
    return theme_routes._routes().ok(collect(q, region, profile))
