"""us211: a US company's peers (Apple's were IBM, Palo Alto Networks, Fortinet, Seagate, Western Digital and Sandisk). India's exchange
files each company under its own line of business, so India's peers are the companies of that industry (company_tables.peer_set). The SEC's
industry is a 1987 list ("Electronic Computers"), so for the US a peer is chosen by business and by size, in this order, until ENOUGH are
found, the nearest in market value first within a step:

1. the companies in the same part of a theme the company is listed in, then those of the same SEC industry, then those of the same group of
   SEC industries (us_industry; two members of the S&P 500 must share its sector too), each within NEAR times its market value;
2. the same three within WIDE times its market value;
3. the S&P 500's companies of its sector within NEAR times its market value (a company so large that no one of its own industry is near it);
4. the same industry, then the group, of any size.

Always: listed companies with a market value, foreign filers beside foreign filers only, one line a company (its other share classes and
its own are left out). At most KEEP."""
from __future__ import annotations

import math
import re

NEAR, WIDE = 10.0, 20.0
ENOUGH = 5
KEEP = 10


def _cap(r: dict) -> float:
    v = r.get("market_cap")
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else 0.0


def _name(r: dict) -> str:
    """A company's name with its share class and legal form off, so its two lines ("Class A", "Class C") read as one company."""
    t = re.sub(r"[^a-z0-9 ]+", " ", str(r.get("name") or r.get("symbol") or "").lower())
    t = re.sub(r"\b(?:class|cl|series|ser) [a-z]\b|\b(?:inc|corp|corporation|co|company|ltd|plc|the|holdings?|group|de|new)\b", " ", t)
    return " ".join(t.split()) or str(r.get("symbol") or "")


def layer_mates(symbol: str, links: dict) -> set[str]:
    """The companies in the same part of any theme `symbol` is listed in. `links`: {symbol: [(theme page, theme, part)]} (public_themes)."""
    mine = {(h, layer) for h, _t, layer in links.get(symbol) or []}
    return {s for s, rows in links.items() if s != symbol and any((h, layer) in mine for h, _t, layer in rows)} if mine else set()


def choose(symbol: str, rows: list[dict], links: dict | None = None, sectors: dict[str, str] | None = None) -> tuple[list[dict], str]:
    """(the peers' index rows, nearest in market value first, what the last step taken was: "layer" | "industry" | "sector" | "none")."""
    sectors = sectors or {}
    own = next((r for r in rows if r.get("symbol") == symbol), None)
    cap = _cap(own or {})
    if own is None or not cap:
        return [], "none"
    best: dict[str, dict] = {}
    for r in rows:
        if not _cap(r) or bool(r.get("foreign")) != bool(own.get("foreign")) or r.get("symbol") == symbol:
            continue
        n = _name(r)
        if n != _name(own) and (n not in best or _cap(r) > _cap(best[n])):
            best[n] = r
    pool = sorted(best.values(), key=lambda r: (abs(math.log(_cap(r) / cap)), str(r.get("symbol"))))
    mates = layer_mates(symbol, links or {})
    sec = sectors.get(symbol)
    apart = lambda r: bool(sec and sectors.get(r["symbol"]) and sectors[r["symbol"]] != sec)      # noqa: E731
    same = {"layer": lambda r: r["symbol"] in mates,
            "industry": lambda r: bool(own.get("industry")) and r.get("industry") == own["industry"],
            "group": lambda r: bool(own.get("sector")) and r.get("sector") == own["sector"] and not apart(r),
            "sector": lambda r: bool(sec) and sectors.get(r["symbol"]) == sec}
    steps = [(k, NEAR) for k in ("layer", "industry", "group")] + [(k, WIDE) for k in ("layer", "industry", "group")]
    steps += [("sector", NEAR), ("industry", math.inf), ("group", math.inf)]
    got: dict[str, dict] = {}
    by = "none"
    for kind, band in steps:
        new = [r for r in pool if r["symbol"] not in got and cap / band <= _cap(r) <= cap * band and same[kind](r)]
        if new:
            got.update({r["symbol"]: r for r in new[:KEEP - len(got)]})
            by = max(by, {"layer": "layer", "industry": "industry", "group": "industry", "sector": "sector"}[kind],
                     key=("none", "layer", "industry", "sector").index)
        if len(got) >= ENOUGH:
            break
    return sorted(got.values(), key=lambda r: (abs(math.log(_cap(r) / cap)), str(r["symbol"]))), by


def stored(symbol: str) -> dict | None:
    """The peers' identities for a US company's deck, from what is stored (the screens' index, the themes' pages, the S&P 500 list)."""
    from ... import company_tables, public_themes, universes
    from ...stock_pages import proper_name
    ix = company_tables._index("US")
    try:
        links = public_themes.themes_of("US")
    except Exception as e:                      # the themes' pages can't be read: the industry's companies stand
        print("company peers: themes not read:", type(e).__name__, str(e)[:100])
        links = {}
    try:
        sectors = {r[0]: r[2] for r in universes.sp500_doc()["rows"]}
    except Exception:
        sectors = {}
    got, by = choose(symbol, ix.get("rows") or [], links, sectors)
    if not got:
        return None
    return {"members": [{"symbol": r["symbol"], "name": proper_name(r.get("name"), r["symbol"]) or r["symbol"]} for r in got],
            "basis": f"near:{by}", "basis_words": None, "lender": None, "as_of": ix.get("at")}
