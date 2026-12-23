"""Release 3 (builder A): the stored readers the sector KPIs and segment splits are read from in production, attached to a theme's sources
(theme_routes.sources' object) for the engine's build only.

- `business(symbol)`: the company's business-update row as the deck's section reads it (theme_routes.business_reader: biz_updates' stored
  reads, India only); `business.prime(symbols)` reads the members' stored reads in one database call first.
- `documents(symbol)`: the company's stored document read (deepdive.stored(...)["business"]: its segments and industry measures), with the
  sector figures the collector read from its latest presentation beside them (intel/kpi_collect.with_collected: India only).
- `filed(symbol)` (depth210): the company's results filings as kept (company_engine/figures/results_xbrl: cost lines, balances, itemised
  expenses), which the measures no source states are worked out from (company_engine/figures/worked), so a company reads the same gross
  margin or net debt in its theme as on its own deck; None for a company whose filings are not kept;
- `with_collected_segments(src, region)`: the sources' segments reader, falling back to the collector's checked segment split for a company
  whose document read stores none (production's sources only: serve._readers).

Both read only what is stored (settings rows); nothing here fetches from a source, asks the AI or writes. Nothing is kept between builds: a
build's readers live as long as its sources object. Plan gating stays where it is today: the figures carry source.kind "business_update" or
"document_read", so a renderer can show them only where the viewer's plan includes business updates and document reads."""
from __future__ import annotations


def business_reader(region: str):
    if region != "IN":                  # business updates are Indian companies' exchange filings
        return None
    from ... import biz_updates
    from ...intel import theme_routes
    read = theme_routes.business_reader()

    def business(sym):
        return read(sym)
    business.prime = lambda syms: biz_updates.prime(list(syms))
    return business


def documents_reader(region: str):
    from ... import db, deepdive
    from ...intel import kpi_collect

    def documents(sym):
        got = deepdive.stored(f"US:{sym}" if region == "US" else sym) or {}
        b = got.get("business")
        b = b if isinstance(b, dict) else None
        if region == "IN":              # data lane: the figures read from its latest presentation (kpi_collect), beside the read's own
            try:
                b = kpi_collect.with_collected(b, kpi_collect.stored(sym))
            except Exception as e:
                print("theme engine: collected figures not read:", sym, type(e).__name__, str(e)[:100])
        return b

    def prime(syms):
        try:
            db.prefetch_settings([deepdive._key(f"US:{s}" if region == "US" else s) for s in syms]
                                 + (kpi_collect.keys_of(syms) if region == "IN" else []))
        except Exception as e:
            print("theme engine: document reads not prefetched:", type(e).__name__, str(e)[:100])
    documents.prime = prime
    return documents


def filed_reader(region: str):
    from ...company_engine.figures import results_xbrl

    def filed(sym):
        return results_xbrl.stored(region, sym)
    return filed


def with_collected_segments(src, region: str):
    """`src` whose segments reader falls back to the collector's checked split (kpi_collect.segments) for a company whose stored document
    read has none: a conglomerate counted by its theme's segment (figures/segments.attribute) is counted once its split is read."""
    seg = getattr(src, "segments", None)
    if src is None or region != "IN" or not callable(seg) or getattr(seg, "collected", False):
        return src
    from ...intel import kpi_collect

    def segments(sym):
        got = seg(sym)
        if got:
            return got
        try:
            return kpi_collect.segments(sym)
        except Exception as e:
            print("theme engine: collected segments not read:", sym, type(e).__name__, str(e)[:100])
            return None
    segments.collected = True
    try:
        src.segments = segments
    except Exception as e:
        print("theme engine: segments reader not wrapped:", type(e).__name__, str(e)[:100])
    return src


def attach(src, region: str):
    """`src` with `business` and `documents` readers where it has none (a test's or a capture's own readers are kept)."""
    if src is None:
        return src
    for name, make in (("business", business_reader), ("documents", documents_reader), ("filed", filed_reader)):
        if not callable(getattr(src, name, None)):
            try:
                setattr(src, name, make(region))
            except Exception as e:              # a reader that can't be set up is a data gap, never a failed build
                print("theme engine: reader not attached:", name, type(e).__name__, str(e)[:100])
    return src
