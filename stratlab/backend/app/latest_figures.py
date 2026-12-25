"""rel225 (the analyst's F10 and F18): a company's newest filed balance sheet and last four quarters, one reading for the page's calculator, the Excel model
and the price to book. Microsoft's calculator took off borrowings of $40.3 bn less cash of $20.9 bn and left out $55.9 bn of short-term investments;
NVIDIA's began from sales eleven months old while its last four quarters were 68% larger; its price to book was 12.1 on one page (the latest
quarter's equity) and 21.5 on another (January's). Figures as filed, never an estimate. Pure: `p` is a company's read (sec.SEC.company, the Indian
source's page) or its kept ten-year piece, which hold the same tables."""
from __future__ import annotations

import re


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _row(t: dict | None, *starts: str) -> list:
    return next((list(v or []) for k, v in ((t or {}).get("rows") or {}).items() if str(k).lower().startswith(starts)), [])


def balance_now(p: dict | None) -> dict | None:
    """{"at": the balance sheet's period ("Sep 2026"), "debt", "cash", "short_term_investments", "equity"} of the newest one that states borrowings
    and cash, all of one date: a US company's latest quarter (sec.build), an Indian one's latest column. None without one."""
    p = p or {}
    if isinstance(p.get("balance_now"), dict):
        return p["balance_now"]
    t = (p.get("tables") or {}).get("balance") if isinstance(p.get("tables"), dict) else p.get("balance")
    cols = [str(c).strip() for c in (t or {}).get("cols") or []]
    debt, cash = _row(t, "borrowing"), _row(t, "cash equivalents", "cash")
    cap, res = _row(t, "equity capital"), _row(t, "reserves")
    eq = [a + b if _num(a) is not None and _num(b) is not None else None for a, b in zip(cap, res)] if cap and res else _row(t, "equity")
    at = lambda xs, i: _num(xs[i]) if i < len(xs) else None            # noqa: E731
    for i in range(len(cols) - 1, max(-1, len(cols) - 3), -1):          # the latest column or the one before it, never an older year's
        if at(debt, i) is not None and at(cash, i) is not None:
            # Release 236: and the investments it holds, which its source doesn't split into those it could sell at once and the rest
            other = at(_row(t, "investments"), i)
            return {"at": cols[i], "debt": at(debt, i), "cash": at(cash, i), "short_term_investments": None, "equity": at(eq, i),
                    **({"other_investments": other} if other else {})}
    return None


def cash_in_hand(b: dict | None) -> float | None:
    """The balance sheet's cash with its short-term investments."""
    if not b or _num(b.get("cash")) is None:
        return None
    return b["cash"] + (_num(b.get("short_term_investments")) or 0.0)


def twelve_months(p: dict | None) -> dict | None:
    """{"sales", "ebitda", "to": the last quarter ("Sep 2026")} of the last four quarters, the results table's own TTM column; None without one, or
    when the newest quarter is the year's own last (the year is the last four quarters then)."""
    p = p or {}
    tables = p.get("tables") if isinstance(p.get("tables"), dict) else p
    pl, q = tables.get("pl") or {}, tables.get("quarters") or {}
    cols, qcols = [str(c).strip() for c in pl.get("cols") or []], [str(c).strip() for c in q.get("cols") or []]
    if len(cols) < 2 or cols[-1].upper() != "TTM" or not qcols or not re.fullmatch(r"[A-Za-z]{3} \d{4}", qcols[-1]) or qcols[-1] == cols[-2]:
        return None
    last = lambda *s: (lambda r: _num(r[-1]) if len(r) == len(cols) else None)(_row(pl, *s))          # noqa: E731
    sales = last("sales", "revenue")
    return {"sales": sales, "ebitda": last("operating profit"), "to": qcols[-1]} if sales and sales > 0 else None
