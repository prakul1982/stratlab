"""Results against analysts' estimates: the one rule for when a beat or a miss may be said, used by the company page, its AI read and that read's
checks. A quarter's result and its estimate are compared only when both count earnings the same way:

- the estimates source's own result is the GAAP diluted figure the company filed: the source counts GAAP for that quarter, so its estimate does;
- the source counts this company's earnings adjusted (most of its results are not the filed figures): result and estimate are both adjusted, and
  the filed GAAP figure stands apart.

A quarter that fits neither (Costco's to Aug 2026: the source counts 6.60, the company filed 6.75, the estimate was 6.66) shows the filed figure and
the estimate, no percentage, and why. So does one with no filed quarter to check it against. (invest236: that 6.60 was called a miss under a note
saying the figures were GAAP from the filings.)"""
from datetime import date, timedelta

QUARTER_OF = {3: 1, 6: 2, 9: 3, 0: 4}       # months after the fiscal year's end -> the quarter it closes
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
UNCHECKED = "The filings we read don't give this quarter's figure, so we can't tell whether the result and the estimate count the same things."


def surprise_shown(actual, estimate) -> float | None:
    """The earnings surprise in percent from the two figures to two decimals as printed (1.62 against 1.56 is +3.8%); None against an estimate of 0."""
    from .net import num
    a, e = num(actual), num(estimate)
    if a is None or e is None:
        return None
    a, e = round(a, 2), round(e, 2)
    return round((a - e) / abs(e) * 100, 1) if e else None


def fiscal_quarter(end: str, fye_month: int) -> str | None:
    """"Q2 FY27" for a quarter ending on `end` (ISO) in a fiscal year ending in month `fye_month`, named by the calendar year
    it ends in (NVIDIA's quarter to 26 Jul 2026 is Q2 FY27; Apple's to 27 Jun 2026, Q3 FY26). A 52/53-week quarter
    ending a few days into a month counts as the month before."""
    try:
        d = date.fromisoformat(end[:10]) - timedelta(days=15)
    except ValueError:
        return None
    for m in (fye_month, (fye_month - 2) % 12 + 1):            # a fiscal year "ending" a few days into the next month
        k = (d.month - m) % 12
        if k % 3 == 0:
            fy = d.year + (1 if d.month > m else 0)
            return f"Q{QUARTER_OF[k]} FY{fy % 100:02d}"
    return None


def same_figure(a: float, b: float) -> bool:
    """The source's result and the filed one are one figure, to its rounding."""
    return abs(a - b) <= max(0.02, 0.01 * abs(b))


def apart(source: float, filed: float) -> str:
    return (f"The company filed {filed:,.2f}; the estimates' source counts {source:,.2f}, which leaves something out or in. "
            "Its estimate may do the same, so the two aren't compared.")


def against_filings(rows: list[dict], eps_q: dict[str, float] | None, fye_month: int | None = None) -> tuple[list[dict], str | None]:
    """The results-versus-estimates rows dated and checked by the company's filings (DD-030, DD-031): each row is matched to the filed quarter it is
    of (the estimates source dates a quarter by the calendar quarter it falls in: NVIDIA's quarter to 26 Jul 2026 came as "Sep 2026"), dated by that
    quarter's end, named by its fiscal quarter, with the filings' GAAP diluted EPS beside it. Every row says whether it is `compared`, and `why` when
    it isn't (then with no percentage). Returns (rows, what the source's EPS counts: "gaap" | "adjusted" | None when nothing could be checked)."""
    ends = sorted(e for e, v in (eps_q or {}).items() if v is not None)
    used, out = set(), []
    for r in rows:
        r = {k: v for k, v in r.items() if k not in ("compared", "why")}
        try:
            day = date.fromisoformat(str(r.get("period") or "")[:10])
        except ValueError:
            out.append(r)
            continue
        cand = [e for e in ends if -7 <= (day - date.fromisoformat(e)).days <= 100 and e not in used]
        if not cand:
            out.append(r)
            continue
        e = cand[-1]
        used.add(e)
        out.append({**r, "period": e, "gaap": eps_q[e], **({"fiscal": fq} if fye_month and (fq := fiscal_quarter(e, fye_month)) else {})})
    matched = [r for r in out if r.get("gaap") is not None]
    gaap = bool(matched) and sum(1 for r in matched if same_figure(r["actual"], r["gaap"])) * 2 > len(matched)
    basis = "gaap" if gaap else "adjusted" if matched else None
    done = []
    for r in out:
        if r.get("gaap") is None:
            r = {**r, "surprise_pct": None, "compared": False, "why": UNCHECKED}
        elif gaap and not same_figure(r["actual"], r["gaap"]):
            r = {**r, "actual": r["gaap"], "source_actual": r["actual"], "surprise_pct": None, "from_filing": True, "compared": False,
                 "why": apart(r["actual"], r["gaap"])}
        else:
            r = {**r, "surprise_pct": surprise_shown(r["actual"], r.get("estimate")), "compared": True}
        done.append(r)
    return done, basis


def compared(rows: list[dict] | None) -> list[dict]:
    """The rows a beat, a miss or a count of them may be made from."""
    return [r for r in rows or [] if isinstance(r, dict) and r.get("compared", True) and r.get("actual") is not None and r.get("estimate") is not None]


def left_out(rows: list[dict] | None) -> list[dict]:
    """The quarters no beat or miss is said of, each with its reason."""
    return [{"period": r.get("period"), "why": r.get("why") or UNCHECKED} for r in rows or [] if isinstance(r, dict) and r.get("compared") is False]
