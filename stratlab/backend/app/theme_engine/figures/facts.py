"""B: a company's stored page facts, read by content hash (plan 3.3: replaces theme_routes.facts_piece and its five special-case re-reads).

The stored page is the one source. It is read as it is now, moved to the newest close its index row has (theme_data.at_close, the v1 rule,
called not copied), and hashed: the hash is the piece's identity (F1), and everything built on it is keyed by it, so a page rebuilt with new
figures, a restated year or a new close is a new hash and nothing older is served. There is no kept copy and no rule for when to read again."""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Callable

from .. import hashing


@dataclass(frozen=True)
class Piece:
    symbol: str
    region: str
    facts: dict | None                  # None: no stored page (a data gap, never a zero)
    hash: str
    close: dict = field(default_factory=dict)       # {"price", "date"} the facts are at


def read_piece(region: str, symbol: str, page_facts: Callable[[str], dict | None], index_row: Callable[[str], dict | None] | None = None) -> Piece:
    """One company's piece. `page_facts(symbol)`: the company's stored page facts (theme_routes' public_facts in production); `index_row
    (symbol)`: its screens' index row (the newest close). Pure in what the two readers return."""
    from ...intel import theme_data
    from ...stock_pages import with_reporting_name
    raw = page_facts(symbol)
    f = copy.deepcopy(raw) if isinstance(raw, dict) and raw else None
    if f is not None:
        f = with_reporting_name(region, symbol, f)
        row = index_row(symbol) if index_row else None
        f = theme_data.at_close(f, row if isinstance(row, dict) else None, region, symbol)
    close = {"price": f.get("price"), "date": str(f.get("price_at") or "")[:10] or None} if f else {}
    return Piece(symbol=symbol, region=region, facts=f, hash=hashing.content_hash({"region": region, "symbol": symbol, "facts": f}), close=close)


def production_readers(region: str):
    """(page_facts, index_row) as the live app has them: the stored public page and the screens' index (no network read)."""
    from ...intel import theme_routes
    R = theme_routes._routes()
    rows: dict = {}

    def index_row(sym):
        if not rows:
            rows.update({r["symbol"]: r for r in R.index_rows(region) or [] if isinstance(r, dict) and r.get("symbol")} or {"": {}})
        return rows.get(sym)
    return (lambda sym: R.public_facts(region, sym) if callable(R.public_facts) else None), index_row
