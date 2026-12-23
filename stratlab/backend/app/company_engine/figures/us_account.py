"""us211: a US company's account line by line. Its stored statements name sales, EBITDA, depreciation and net profit, never the costs between
them, so its page "The business and how it earns" drew three bars (Deere, Coca-Cola, Delta) where an Indian company's draws where each rupee
of sales went. The two lines between them are those lines' own differences, worked out here once and marked so: operating costs (sales less
EBITDA) and what is left between EBITDA after depreciation and net profit: interest, tax and other items, in one line (a gain shows as a
minus). A lender or an insurer has neither."""
from __future__ import annotations

from ..contracts import Statements

AFTER = "after_ebitda"


def derived(st: Statements, region: str, lender: bool) -> Statements:
    """The statements with the two lines where the filed ones allow them (pure); unchanged for another market, a lender or an insurer."""
    if region != "US" or lender or not st.years:
        return st
    line = lambda k: list(st.lines.get(k) or [None] * len(st.years))          # noqa: E731
    sales, costs, ebitda, dep, profit = (line(k) for k in ("sales", "expenses", "ebitda", "dep", "profit"))
    after = []
    for i in range(len(st.years)):
        s, e, d, p = sales[i], ebitda[i], dep[i], profit[i]
        ok = lambda x: x is not None and x.usable()                           # noqa: E731
        like = s or e or p
        if like is None:
            after.append(None)
            continue
        if not ok(costs[i]) and ok(s) and ok(e):
            costs[i] = s.model_copy(update={"key": "expenses", "value": round(s.value - e.value, 4), "flags": ["worked out: sales less EBITDA"]})
        have = ok(e) and ok(d) and ok(p)
        after.append(like.model_copy(update={"key": AFTER, "value": round(e.value - d.value - p.value, 4) if have else None,
                                             "state": "ok" if have else "unavailable",
                                             "flags": ["worked out: EBITDA less depreciation and net profit"] if have else ["a line it is worked out from is not stated"]}))
    lines = dict(st.lines)
    if any(x is not None and x.usable() for x in costs):
        lines["expenses"] = [x if x is not None else a for x, a in zip(costs, line("expenses"))]
    if all(x is not None for x in after) and any(x.usable() for x in after):
        lines[AFTER] = after
    if any(v is None for v in lines.get("expenses") or []):
        lines["expenses"] = st.lines.get("expenses") or []
        if not lines["expenses"]:
            lines.pop("expenses")
    return st.model_copy(update={"lines": dict(sorted(lines.items()))})
