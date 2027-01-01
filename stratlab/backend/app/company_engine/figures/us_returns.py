"""us211: what a US company returned to its shareholders, out of the SEC's company facts (the document figures/us_lines reads: no read of
its own): each fiscal year's dividends paid, shares bought back and shares issued for cash, its cash from operations and capital spending
(free cash flow is the first less the second), and the year's diluted share count on today's share basis. Kept beside the filed lines
(kind "company:filed", `returns`), at most KEEP years, in $ million and million shares.

A line is taken as sec.py reads it (the first of its names with a value for the year, the latest filing's); a line a year's report does not
tag is left unstated, never zero. A share count far from the others (a filing in thousands) is left out.

India's stored statements hold cash from financing as one line, so no such page is drawn for an Indian company."""
from __future__ import annotations

import statistics

from ..contracts import ReturnYear, Returns

KEEP = 10
MILLION = 1e6
BUYBACKS = ("PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity", "PaymentsToAcquireOrRedeemEntitysShares")
ISSUED = ("ProceedsFromIssuanceOfCommonStock", "ProceedsFromIssuanceOrSaleOfEquity", "ProceedsFromStockOptionsExercised")
DILUTED = ("WeightedAverageNumberOfDilutedSharesOutstanding", "AdjustedWeightedAverageShares", "WeightedAverageNumberOfSharesOutstandingBasic")
FAR = 5.0                       # a year's share count this many times the median (or a fraction as small) is another scale's


def share_counts(facts: dict) -> dict[str, float]:
    """{year end: diluted shares}, each on the newest share basis (sec.split_adjusted, a split seen as an earlier year restated)."""
    from ...intel import sec
    out: dict[str, float] = {}
    per_share = [r for c in sec.EPS for u in ((facts.get("us-gaap") or {}).get(c) or {}).get("units", {}).values() for r in u]
    for concept in DILUTED:
        rows = sec.facts_rows(facts, concept, "shares")
        best: dict[str, tuple[str, float]] = {}
        for f in rows:
            if f["end"] not in best or (f.get("filed") or "") > best[f["end"]][0]:
                best[f["end"]] = (f.get("filed") or "", float(f["val"]))
        best = sec.split_since_year(facts, rows, per_share, sec.split_adjusted(rows, best), shares=True)
        for end, (_, v) in best.items():
            if v > 0:
                out.setdefault(end, v)
    if not out:
        return {}
    mid = statistics.median(sorted(out.values())[-KEEP:])
    return {e: v for e, v in out.items() if mid / FAR <= v <= mid * FAR}


def years_from(facts: dict) -> list[dict]:
    """[{"end", "dividends", "buybacks", "issued", "cfo", "capex", "profit", "shares"}] oldest first (pure); [] for a filer in another currency or
    with neither a dividend nor a buyback in its reports."""
    from ...intel import sec, us_cash
    facts = sec.drop_scale_slips(facts.get("facts") or {}) if "facts" in facts else facts
    if (sec.currency(facts) or "USD") != "USD":
        return []
    flow = lambda names: sec.flows(facts, names, "annual")                     # noqa: E731
    lines = {"dividends": us_cash.dividends(facts), "buybacks": flow(BUYBACKS), "issued": flow(ISSUED), "cfo": us_cash.totals(facts)[0], "capex": us_cash.capital_spending(facts),
             "profit": flow(sec.NET_INCOME)}
    if not lines["dividends"] and not lines["buybacks"]:
        return []
    shares = share_counts(facts)
    ends = sorted(lines["cfo"])[-KEEP:]
    out = []
    for e in ends:
        row = {k: (v[e] if k in ("cfo", "profit") else abs(v[e])) for k, v in lines.items() if e in v}
        row = {k: round(v / MILLION, 2) for k, v in row.items()}
        if e in shares:
            row["shares"] = round(shares[e] / MILLION, 3)
        out.append({"end": e, **row})
    return out


def _label(end: str, labels: dict[str, str]) -> str:
    from datetime import date
    return labels.get(end[:7]) or date.fromisoformat(end).strftime("%b %Y")


def returns(inputs: dict) -> Returns:
    """The model's part from the kept lines: each year with its total returned, free cash flow and the share of it returned."""
    piece = inputs.get("filed") if isinstance(inputs.get("filed"), dict) else {}
    rows = [r for r in piece.get("returns") or [] if isinstance(r, dict) and r.get("end")]
    n = lambda r, k: float(r[k]) if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool) else None      # noqa: E731
    out = []
    for r in sorted(rows, key=lambda r: str(r["end"]))[-KEEP:]:
        div, buy, cfo, capex = n(r, "dividends"), n(r, "buybacks"), n(r, "cfo"), n(r, "capex")
        paid = [v for v in (div, buy) if v is not None]
        total = round(sum(paid), 2) if paid else None
        profit = n(r, "profit")
        fcf = round(cfo - capex, 2) if cfo is not None and capex is not None else None
        out.append(ReturnYear(end=str(r["end"])[:10], label=_label(str(r["end"])[:10], {}), dividends=div, buybacks=buy, issued=n(r, "issued"),
                              total=total, cfo=cfo, capex=capex, fcf=fcf, shares=n(r, "shares"), profit=profit,
                              of_profit=round(total / profit * 100, 1) if total is not None and profit and profit > 0 else None,
                              of_fcf=round(total / fcf * 100, 1) if total is not None and fcf and fcf > 0 else None))
    if not any(y.total for y in out):
        return Returns()
    counts = [y for y in out if y.shares]
    chg = round((counts[-1].shares / counts[0].shares - 1) * 100, 1) if len(counts) >= 2 else None
    return Returns(years=out, unit=str(inputs.get("region") == "US" and "$ million" or ""), share_change=chg,
                   shares_from=counts[0].label if chg is not None else "", shares_to=counts[-1].label if chg is not None else "")
