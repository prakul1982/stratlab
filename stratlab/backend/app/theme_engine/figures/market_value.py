"""B: market value with its fallbacks and completeness (F2; RC3: a missing market value printed "–" while the totals still claimed to be
complete).

A company's market value: its page's at the theme's close (rows: at_close and page_shares), else its screens' index row's at the same or a
newer close, else unavailable (never a zero). A total of market values is complete only when no member that is in the top quartile of the
members by size lacks one; size is the market value where known, else revenue ranked against the members' revenue."""
from __future__ import annotations

from statistics import quantiles

from ..contracts import FigureValue, Period, SourceRef


def with_fallback(fv: FigureValue, index_row: dict | None, symbol: str, region: str) -> FigureValue:
    """The market value, or the index row's where the page gave none (state "ok", flagged as the fallback); unchanged otherwise. A value the
    page's own checks refused (state "check") is never replaced."""
    if fv.state != "unavailable" or not isinstance(index_row, dict):
        return fv
    cap = index_row.get("market_cap")
    if not isinstance(cap, (int, float)) or isinstance(cap, bool) or cap <= 0:
        return fv
    at = str(index_row.get("price_at") or "")[:10] or None
    return fv.model_copy(update={"value": float(cap), "state": "ok", "flags": [*fv.flags, "fallback: the screens' index row"],
                                 "period": Period(label=at or "", end=at),
                                 "source": SourceRef(kind="index", ref=f"{region}:{symbol}", hash=fv.source.hash, as_of=at)})


def top_known(caps: dict[str, float | None], revenue: dict[str, float | None], k: int = 3) -> bool:
    """Whether the k largest can be told: no member without a market value is among the k largest by revenue. ov r1 (Telecom: "three largest, share 98.8%" of Tower
    infrastructure, whose third-largest company by revenue has no market value, beside "a large company has no market value stored")."""
    big = sorted((s for s, v in revenue.items() if v), key=lambda s: -revenue[s])[:k]
    return all(caps.get(s) for s in big)


SPEAKS = 0.5          # the share of the members' revenue that the companies with a market value must have


def speaks(caps: dict[str, float | None], revenue: dict[str, float | None]) -> bool:
    """Whether a part's total market value speaks for it. ov r1 (US insurance brokers: "market value $2.4 m" of three companies, the smallest one's alone; the two
    with 99% of the part's revenue have none stored): the companies with one make at least half of the part's revenue."""
    known = sum(v for s, v in revenue.items() if v and v > 0 and caps.get(s))
    every = sum(v for v in revenue.values() if v and v > 0)
    return every <= 0 or known >= SPEAKS * every


def completeness(caps: dict[str, float | None], revenue: dict[str, float | None]) -> tuple[bool, list[str]]:
    """(complete, the members missing a market value that make the total incomplete). `caps` and `revenue` by symbol, over the members the
    total is of. A member with neither figure is of unknown size: it is listed by the caller, and makes the total incomplete only when the
    total has fewer than 4 members to rank against."""
    known = [v for v in caps.values() if v]
    missing = [s for s, v in caps.items() if not v]
    if not missing:
        return True, []
    out = []
    revs = sorted(v for v in revenue.values() if v)
    q3_rev = quantiles(revs, n=4)[2] if len(revs) >= 4 else (max(revs) if revs else None)
    for s in missing:
        r = revenue.get(s)
        if r and q3_rev is not None and r >= q3_rev:
            out.append(s)
        elif not r and len(known) < 4:
            out.append(s)
    return not out, out
