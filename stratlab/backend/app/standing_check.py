"""Release 263: the questions asked of every US company's figures each time its page is built: cheap sums over the lines just read (no read of its own), a line in the log for a
person to look at. A hit is a question, never a fault by itself: real growth and mergers stay as they are, and nothing on a page changes by it.
- newest year: no sales in the newest year, beside a year before that has them and a net profit of its own (L3Harris, NatWest, Namib Minerals);
- a quarter: one over ONE times each quarter beside it, which with the three before it makes a year over SUM times the last reported (L3Harris' Dec 2025: a year's sales)."""
from __future__ import annotations

ONE, SUM = 2.5, 1.5
LEAST = 10.0                     # millions: under it a research company's one payment asks too much


def asked(p: dict | None) -> list[str]:
    """The questions a US company's figures (intel/sec.build) raise, in words; [] for none."""
    p = p or {}
    out: list[str] = []
    pl, qs = p.get("pl") or {}, p.get("quarters") or {}
    rows = [(c, s, n) for c, s, n in zip(pl.get("cols") or [], (pl.get("rows") or {}).get("Sales") or [], (pl.get("rows") or {}).get("Net Profit") or []) if c != "TTM"]
    if len(rows) > 1 and rows[-1][1] is None and rows[-1][2] is not None and rows[-2][1] and rows[-1][0] not in (p.get("no_revenue") or []):
        out.append(f"no sales for {rows[-1][0]}, {rows[-2][1]:,.0f} the year before")
    years = [s for _, s, _ in rows if s]
    cols, sales = qs.get("cols") or [], (qs.get("rows") or {}).get("Sales") or []
    for i, v in enumerate(sales):
        beside = [x for x in (sales[i - 1] if i else None, sales[i + 1] if i + 1 < len(sales) else None) if x is not None]
        four = sales[max(0, i - 3):i + 1]
        if v and v >= LEAST and years and len(beside) == 2 and all(v > ONE * x for x in beside) and len(four) == 4 and None not in four and sum(four) > SUM * years[-1]:
            out.append(f"{cols[i]} sales {v:,.0f} beside {beside[0]:,.0f} and {beside[1]:,.0f}")
    return out
