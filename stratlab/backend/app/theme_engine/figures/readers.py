"""Release 3 (builder A): the stored readers the sector KPIs and segment splits are read from in production, attached to a theme's sources
(theme_routes.sources' object) for the engine's build only.

- `business(symbol)`: the company's business-update row as the deck's section reads it (theme_routes.business_reader: biz_updates' stored
  reads, India only); `business.prime(symbols)` reads the members' stored reads in one database call first.
- `documents(symbol)`: the company's stored document read (deepdive.stored(...)["business"]: its segments and industry measures).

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
    business.prime = lambda syms: biz_updates.prime(list(syms))           # noqa: E731
    return business


def documents_reader(region: str):
    from ... import db, deepdive

    def documents(sym):
        got = deepdive.stored(f"US:{sym}" if region == "US" else sym) or {}
        b = got.get("business")
        return b if isinstance(b, dict) else None

    def prime(syms):
        try:
            db.prefetch_settings([deepdive._key(f"US:{s}" if region == "US" else s) for s in syms])
        except Exception as e:
            print("theme engine: document reads not prefetched:", type(e).__name__, str(e)[:100])
    documents.prime = prime
    return documents


def attach(src, region: str):
    """`src` with `business` and `documents` readers where it has none (a test's or a capture's own readers are kept)."""
    if src is None:
        return src
    for name, make in (("business", business_reader), ("documents", documents_reader)):
        if not callable(getattr(src, name, None)):
            try:
                setattr(src, name, make(region))
            except Exception as e:              # a reader that can't be set up is a data gap, never a failed build
                print("theme engine: reader not attached:", name, type(e).__name__, str(e)[:100])
    return src
