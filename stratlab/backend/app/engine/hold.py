"""Buying and holding, the yardstick the luck checks use (bt114, report finding 026): the return of holding over a stretch of the
test, with the dividends stored for the instrument added (cash, not reinvested), and the exposure-matched line (the same
average share of the account that the strategy had invested)."""
from __future__ import annotations

MAX_DIV_OF_CLOSE = 0.5          # a stored dividend over half of that day's close is a units mismatch (a split the prices don't share): left out


def _day(t) -> str:
    return str(t)[:10]


def cumulative(view: list[dict], dividends: list | None) -> list[float]:
    """For each bar of `view`, the dividends per share paid from the day after the first bar to this bar's day (ex-dates)."""
    out = [0.0] * len(view)
    if not dividends or not view:
        return out
    rows = sorted((str(d)[:10], float(a)) for d, a in dividends if a and a > 0)
    first, total, k = _day(view[0]["t"]), 0.0, 0
    rows = [r for r in rows if r[0] > first]
    for i, b in enumerate(view):
        day = _day(b["t"])
        while k < len(rows) and rows[k][0] <= day:
            if rows[k][1] <= MAX_DIV_OF_CLOSE * b["c"]:
                total += rows[k][1]
            k += 1
        out[i] = total
    return out


def span_return(view: list[dict], cum: list[float], a: int, b: int) -> float:
    """Buying at bar `a` and holding to bar `b` of `view`, in %, dividends in the span included."""
    base = view[a]["c"]
    if not base:
        return 0.0
    return ((view[b]["c"] + cum[b] - cum[a]) / base - 1) * 100


def exposure(values: list[float], equity: list[float]) -> float:
    """The average share of the account held in a position, 0 to 1: the position's value over the account's value at each candle."""
    if not values:
        return 0.0
    got = [min(1.0, max(0.0, v / e)) if e and e > 0 else 0.0 for v, e in zip(values, equity)]
    return sum(got) / len(got)


def worst_fall(values: list[float]) -> float:
    """The deepest fall of a line from its peak, in %, as `stats` measures the strategy's own ("mdd"): 0 or below. Buying and holding's is
    shown beside the strategy's, so "+49.1% with a -3.5% fall" can be read against "+80.1%" and what that fell (Release 226)."""
    peak, worst = 0.0, 0.0
    for v in values:
        peak = max(peak, v)
        if peak > 0:
            worst = min(worst, v / peak - 1)
    return worst * 100
