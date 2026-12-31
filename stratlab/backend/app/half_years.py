"""Half-years told from quarters, in one place (ov r32). A small company listed on the exchanges' platforms for them files its results twice a year, and the
source keeps them in the same table as everyone's quarters: Naturewings Holidays' page and deck said "Sales in the Sep 2026 quarter were ₹22 cr" beside a
whole year of ₹30 cr, a theme added such a half to the others' quarters under "revenue in the quarter to Sep 2026", and one that moved to the main list had
its first quarters set against the halves of a year before. 230 of 2,730 Indian companies, Dec 2026.

The rule, India alone (a US company's quarters are read from the filing's own dates). Every company of the main list files each quarter, and its first
results after listing carry the quarter before: so a company with no two columns a quarter apart, all of them on its half-years' ends, files by halves.
For the others a column is a quarter, but for those before its first one with a quarter before it: two of them that are all a fiscal year has and add up
to its sales are its halves, as the ones around them are. A half printed again under the next quarter's month (Systematic Industries' "Jun 2026" is its March half,
sales and all) is no column of its own. A page, a deck or a theme says a half as six months and never sets one beside a quarter.

A page's tables and facts come through `tables` and `facts` (called by old_quarters, where every read of them passes): the columns that cover another number of
months than the newest are left out, and what is left says 6 where it is halves ("months", "quarter_months"), so every line under them asks `per` for its words."""
from __future__ import annotations

from .old_quarters import _at

WHOLE = 0.85          # two columns this much of the year's sales or more are its two halves


def _n(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def months(quarters: list, years: list, region: str = "IN") -> dict[str, int]:
    """{column's label: 3 or 6}, the months each column of a results table covers (0: the half before it printed again). `quarters` and `years`: [(label, sales)] in
    any order."""
    labels = [str(lab or "") for lab, _v in quarters or []]
    if str(region or "IN").upper() == "US":
        return {lab: 3 for lab in labels}
    at = {a: _n(v) for lab, v in quarters or [] if (a := _at(lab))}
    whole = {a: _n(v) for lab, v in years or [] if (a := _at(lab))}
    fye = max(whole) % 12 if whole else 3
    off = {a for a in at if (a - fye) % 6}
    halved = any((whole.get(a) or 0) > 0 and at.get(a) and at.get(a - 6) and (at[a] + at[a - 6]) / whole[a] >= WHOLE for a in at)
    again = off if off and halved and all(at[a] and at[a] == at.get(a - 3) for a in off) else set()
    if again or not any(a - 3 in at for a in at):
        n = 6 if at and off == again else 3
        return {lab: 0 if _at(lab) in again else n if _at(lab) else 3 for lab in labels}
    first = min(a for a in at if a - 3 in at)          # from here on it files every quarter
    old = sorted(a for a in at if a < first and (a - fye) % 6 == 0)
    pairs = [a for a in old if (a - fye) % 12 == 0 and a - 6 in old and {k for k in at if a - 12 < k <= a} == {a, a - 6}]
    halves = any((at[a] is not None and at[a - 6] is not None and (whole.get(a) or 0) > 0 and (at[a] + at[a - 6]) / whole[a] >= WHOLE) for a in pairs)
    return {lab: 6 if halves and _at(lab) in old else 3 for lab in labels}


def newest(spans: dict[str, int]) -> int:
    """The months the newest column covers: what stands in one line with it covers as many."""
    dated = [lab for lab, n in spans.items() if n and _at(lab)]
    return spans[max(dated, key=_at)] if dated else 3


def mixed(label, spans: dict[str, int]) -> bool:
    """Whether the column a year before `label`'s covers another number of months: a change on it, the source's own too, is of nothing."""
    a = _at(label)
    return any(_at(lab) == a - 12 and n != spans.get(str(label or "")) for lab, n in spans.items()) if a else False


def word(months: int) -> str:
    return "half-year" if months == 6 else "quarter"


def the(months: int, *labels: str) -> str:
    """"the Sep 2026 quarter", "the half-year to Sep 2026", "the half-years to Mar 2026 and Sep 2026"."""
    of, s = " and ".join(labels), "s" if len(labels) > 1 else ""
    return f"the half-year{s} to {of}" if months == 6 else f"the {of} quarter{s}"


def per(x: dict | None) -> int:
    """The months one column covers in a page's quarters table, its facts, its figures (deepdive.numbers) or a company's whole tables: 3, or 6."""
    x = x or {}
    q = x.get("quarters") if isinstance(x.get("quarters"), dict) else {}
    return 6 if 6 in (x.get("months"), x.get("quarter_months"), q.get("months")) else 3


def last_year(months: int) -> str:
    """What the last twelve months are made of."""
    return "last two reported half-years" if months == 6 else "last four reported quarters"


def _row(table: dict, *starts: str) -> list:
    return next((v for k, v in (table.get("rows") or {}).items() if str(k).lower().startswith(starts)), None) or []


def tables(p: dict | None) -> dict | None:
    """A company in the deep dive's shape (screener.parse): its quarters' table with the columns as long as its newest alone, and "months" 6 when they are halves.
    `p` itself when every column is a quarter."""
    q, pl = (p or {}).get("quarters"), (p or {}).get("pl") or {}
    if not isinstance(q, dict) or not q.get("cols") or p.get("region") == "US":
        return p
    cols, sales = [str(c).strip() for c in q["cols"]], _row(q, "sales", "revenue")
    spans = months([(c, sales[i] if i < len(sales) else None) for i, c in enumerate(cols)], list(zip(pl.get("cols") or [], _row(pl, "sales", "revenue"))))
    n = newest(spans)
    keep = [i for i, c in enumerate(cols) if spans.get(c, n) == n]
    if n == 3 and len(keep) == len(cols):
        return p
    return {**p, "quarters": {**q, "cols": [q["cols"][i] for i in keep], "rows": {k: [v[i] if i < len(v) else None for i in keep] for k, v in (q.get("rows") or {}).items()},
                              **({"months": 6} if n == 6 else {})}}


def facts(f: dict | None) -> dict | None:
    """A page's stored facts, the same: "quarter_months" 6 for halves, the newest one's change on a year before said to be a half-year's ("basis": "half"), and no
    change measured on a column of another length. `f` itself when every column is a quarter."""
    qs = [x for x in (f or {}).get("quarters") or [] if isinstance(x, dict)]
    if not qs or f.get("region") == "US":
        return f
    lab = lambda x: str(x.get("quarter") or "").strip()          # noqa: E731
    spans = months([(lab(x), x.get("sales")) for x in qs], [(y.get("year"), y.get("sales")) for y in f.get("years") or [] if isinstance(y, dict)])
    n = newest(spans)
    out = {a for a, m in spans.items() if m != n}
    if n == 3 and not out:
        return f
    before = lambda a: any(_at(b) == (_at(a) or 0) - 12 for b in out)          # noqa: E731
    new = {**f, "quarters": [{**x, "sales_yoy": None} if before(lab(x)) and x.get("sales_yoy") is not None else x for x in qs if lab(x) not in out]}
    for k in ("q", "latest_yoy"):
        v = f.get(k)
        if isinstance(v, dict) and (v.get("basis") or "quarter") == "quarter":
            new[k] = None if any(a in out for a in str(v.get("of") or "").split(" vs ")) else {**v, "basis": "half"} if n == 6 else v
    return {**new, **({"quarter_months": 6} if n == 6 else {})}
