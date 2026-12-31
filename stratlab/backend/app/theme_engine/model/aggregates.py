"""C: the only place counts, medians, sums, shares, weighted margins, growth and series are computed (plan principle 1, D1).

Every function takes the values of the members it is over (only counted members reach here: model/build.py decides who) and returns an
Aggregate or Series naming its members and every member left out with why. Only a FigureValue in state "ok" enters; a member with another
state is listed in `excluded` with its state as the reason. Medians are rounded to 2 places, as v1's stat() did, so a value printed from
an aggregate is the same number on every surface (C2)."""
from __future__ import annotations

from collections import Counter
from statistics import median as _median

from ...intel.theme_data import MARGIN_MAX
from ..contracts import Aggregate, Excluded, FigureValue, Quarter, Series, SeriesPoint
from ..figures.rows import period_end

PCT_MIN = 10                 # a median's 10th and 90th percentiles from this many values (v1 stat_mid)
GROWTH_COVER = 70            # an aggregate growth over less than this share of the members' revenue is not computed (v1 AGG_COVER)
SERIES_MIN = 2               # members a series point needs


def agg_id(scope: str, metric: str, method: str) -> str:
    """"theme:ebitda:median", "layer:<id>:revenue:sum"."""
    return f"{scope}:{metric}:{method}"


def _why(fv: FigureValue | None) -> str:
    if fv is None:
        return "no figures stored"
    if fv.state == "ok" and fv.value is None:
        return "no value"
    return fv.state + (f" ({fv.flags[0]})" if fv.flags else "")


def _split(values: dict[str, FigureValue | None]) -> tuple[dict[str, float], list[Excluded]]:
    ok, out = {}, []
    for s in sorted(values):
        fv = values[s]
        if fv is not None and fv.usable():
            ok[s] = float(fv.value)
        else:
            out.append(Excluded(symbol=s, why=_why(fv)))
    return ok, out


def _two(v: float) -> float:
    """Two decimals, unless they would print another figure at one: ov r1 (IRB Infrastructure: a peer's 12.8467 printed "12.8x" and the median that is that peer's
    "12.9x", rounded once to 12.85 and once more). Nor nil where it isn't one: ov r43 (US Gold miners: a median debt to equity of 0.0014 kept as 0.00 and
    printed "0.0x", as if the middle company owed nothing; it prints "<0.01x")."""
    from ..docs.fmt import _half_up
    r = round(v, 2)
    return r if _half_up(r, 1) == _half_up(v, 1) and (r or not v) else round(v, 6)


def _pct(xs: list[float], q: float) -> float:
    k = (len(xs) - 1) * q
    lo = int(k)
    return _two(xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (k - lo))


def median(scope: str, metric: str, values: dict[str, FigureValue | None], unit: str = "") -> Aggregate:
    ok, out = _split(values)
    xs = sorted(ok.values())
    extra = {}
    if xs:
        extra = {"min": _two(xs[0]), "max": _two(xs[-1])}
        if len(xs) >= PCT_MIN:
            extra.update({"p10": _pct(xs, 0.10), "p90": _pct(xs, 0.90)})
    return Aggregate(id=agg_id(scope, metric, "median"), metric=metric, method="median", value=_two(_median(xs)) if xs else None,
                     n=len(xs), of=len(values), members=sorted(ok), excluded=out, scope=scope, unit=unit or _unit(values), extra=extra)


MEDIAN_SIZE_COVER = 1 / 3      # Release 236: a median of under half the companies speaks for the group only when they are this much of its revenue


def size_cover(have, group, sizes: dict[str, float | None]) -> float | None:
    """The share of a group's size (`sizes`: each company's revenue) that the companies with a figure hold: 0 to 1, or None when no size of
    the group is known."""
    known = {s: float(v) for s in {*have, *group} if (v := sizes.get(s)) is not None and v > 0}
    whole = sum(known.values())
    return sum(v for s, v in known.items() if s in set(have)) / whole if whole else None


def speaks_for_few(have, group, sizes: dict[str, float | None]) -> bool:
    """Release 236 (the live Defence theme led with "median order book ₹1,724 crore (of the 3 capital goods that disclose it)" while the two
    companies with most of the group's orders were not among the three): a median of a minority of the companies that is also a minor part of
    the group by size is no median of the group. One rule for every measure, theme and company deck; it prints as "few" everywhere."""
    if not have or len(set(have)) * 2 >= len({*have, *group}):
        return False
    c = size_cover(have, group, sizes)
    return c is not None and c < MEDIAN_SIZE_COVER


def _unit(values) -> str:
    us = {fv.unit for fv in values.values() if fv is not None and fv.usable()}
    return us.pop() if len(us) == 1 else ""


def total(scope: str, metric: str, values: dict[str, float | None], of: int | None = None, unit: str = "", complete: bool = True,
          excluded: list[Excluded] | None = None, extra: dict | None = None) -> Aggregate:
    """A sum of plain numbers already netted and attributed by the caller (build.py); a None is left out, said in `excluded`."""
    ok = {s: float(v) for s, v in values.items() if v is not None}
    out = list(excluded or []) + [Excluded(symbol=s, why="no value") for s in sorted(values) if values[s] is None
                                  and s not in {e.symbol for e in excluded or []}]
    return Aggregate(id=agg_id(scope, metric, "sum"), metric=metric, method="sum", value=round(sum(ok.values()), 4) if ok else None,
                     n=len(ok), of=len(values) if of is None else of, members=sorted(ok), excluded=out, complete=complete and bool(ok),
                     scope=scope, unit=unit, extra=extra or {})


def count(scope: str, metric: str, members, of: int | None = None) -> Aggregate:
    ms = sorted(set(members))
    return Aggregate(id=agg_id(scope, metric, "count"), metric=metric, method="count", value=float(len(ms)), n=len(ms),
                     of=len(ms) if of is None else of, members=ms, scope=scope)


def share(scope: str, metric: str, part: Aggregate, whole: Aggregate) -> Aggregate:
    """part / whole in %, complete only when both are."""
    v = round(part.value / whole.value * 100, 1) if part.value is not None and whole.value else None
    return Aggregate(id=agg_id(scope, metric, "share"), metric=metric, method="share", value=v, n=part.n, of=whole.n, members=part.members,
                     complete=part.complete and whole.complete, scope=scope, unit="%", extra={"part": part.id, "whole": whole.id})


def top_share(scope: str, metric: str, values: dict[str, float | None], k: int = 3, complete: bool = True) -> Aggregate:
    """The k largest members' share of the members' total (in %): None with fewer than k values."""
    ok = sorted(((v, s) for s, v in values.items() if v is not None), key=lambda t: (-t[0], t[1]))
    tot = sum(v for v, _ in ok)
    v = round(sum(v for v, _ in ok[:k]) / tot * 100, 1) if tot > 0 and len(ok) >= k else None
    return Aggregate(id=f"{scope}:{metric}:top{k}", metric=metric, method="share", value=v,
                     n=min(k, len(ok)), of=len(ok), members=[s for _, s in ok[:k]], complete=complete, scope=scope, unit="%")


def weighted(scope: str, metric: str, weights: dict[str, float | None], values: dict[str, FigureValue | None]) -> Aggregate:
    """A margin of members together: sum(weight x value) / sum(weight) over the members with both (v1 `together`: EBITDA over revenue)."""
    ok, out = _split(values)
    pairs = {s: (weights[s], v) for s, v in ok.items() if weights.get(s) and weights[s] > 0}
    out += [Excluded(symbol=s, why="no revenue") for s in sorted(ok) if s not in pairs]
    tot = sum(w for w, _ in pairs.values())
    v = round(sum(w * x for w, x in pairs.values()) / tot, 1) if pairs and tot > 0 else None
    return Aggregate(id=agg_id(scope, metric, "weighted"), metric=metric, method="weighted", value=v, n=len(pairs), of=len(values),
                     members=sorted(pairs), excluded=out, scope=scope, unit="%")


BRIDGE = ("bridge_revenue", "bridge_costs", "bridge_ebitda", "bridge_below", "bridge_net")


def bridge(scope: str, weights: dict[str, float | None], ebitda: dict[str, FigureValue | None], net: dict[str, FigureValue | None]
           ) -> list[Aggregate]:
    """design round 2: the margin bridge of members together, of each 100 of revenue: operating costs, EBITDA, what lies between EBITDA and
    net profit (depreciation, interest and tax, net of other income) and net profit, each weighted by revenue over the same members (those
    with revenue, a usable EBITDA margin and a usable net margin), so the steps add up: 100 - costs = EBITDA, EBITDA - below = net (revenue
    itself, 100, is an aggregate too, so the chart's first bar prints a model figure)."""
    e_ok, _ = _split(ebitda)
    n_ok, _ = _split(net)
    both = sorted(s for s in e_ok if s in n_ok and weights.get(s) and weights[s] > 0)
    out = [Excluded(symbol=s, why="no revenue, EBITDA margin or net margin") for s in sorted(set(ebitda) | set(net)) if s not in both]
    tot = sum(weights[s] for s in both)
    e = round(sum(weights[s] * e_ok[s] for s in both) / tot, 1) if both and tot > 0 else None
    n = round(sum(weights[s] * n_ok[s] for s in both) / tot, 1) if both and tot > 0 else None
    vals = dict(zip(BRIDGE, (100.0, round(100 - e, 1), e, round(e - n, 1), n) if e is not None and n is not None else (None,) * 5))
    return [Aggregate(id=agg_id(scope, k, "weighted"), metric=k, method="weighted", value=v, n=len(both), of=len(set(ebitda) | set(net)),
                      members=both, excluded=out, scope=scope, unit="%") for k, v in vals.items()]


def _year_n(label: str) -> int | None:
    e = period_end(label)
    return int(e[:4]) * 12 + int(e[5:7]) if e else None


def growth(scope: str, metric: str, history: dict[str, list[FigureValue]], back: int) -> Aggregate:
    """Growth of the members together over `back` years, each on its own latest year against the year `back` before it (consecutive years
    only), the members that report both ends; computed only when they hold GROWTH_COVER% of the members' latest revenue (v1
    aggregate_growth)."""
    pairs, out, latest = {}, [], {}
    for s in sorted(history):
        hs = [h for h in history[s] if h.value is not None and _year_n(h.period.label) is not None]
        if hs:
            latest[s] = hs[-1].value if hs[-1].value > 0 else 0.0
        if len(hs) <= back:
            out.append(Excluded(symbol=s, why=f"fewer than {back + 1} years"))
            continue
        a, b = hs[-1 - back], hs[-1]
        if _year_n(b.period.label) - _year_n(a.period.label) != 12 * back or not (a.value > 0 and b.value > 0):
            out.append(Excluded(symbol=s, why="years not consecutive or not positive"))
            continue
        pairs[s] = (a.value, b.value, b.period.label)
    tot = sum(v for v in latest.values() if v > 0)
    cover = round(sum(latest.get(s, 0) for s in pairs) / tot * 100) if tot else 0
    v = None
    if len(pairs) >= 2 and cover >= GROWTH_COVER:
        a, b = sum(p[0] for p in pairs.values()), sum(p[1] for p in pairs.values())
        v = round(((b / a) ** (1 / back) - 1) * 100, 1)
    year = Counter(p[2] for p in pairs.values()).most_common(1)[0][0] if pairs else None
    return Aggregate(id=agg_id(scope, f"{metric}_{back}y", "growth"), metric=f"{metric}_{back}y", method="growth", value=v, n=len(pairs),
                     of=len(history), members=sorted(pairs), excluded=out, complete=cover >= GROWTH_COVER, scope=scope, unit="%",
                     extra={"cover": cover, "year": year})


def margin_series(scope: str, metric: str, sales: dict[str, list[FigureValue]], margins: dict[str, list[FigureValue]]) -> Series:
    """The members' margin together for each year (the same companies every year: v1 layer_history), as sum(sales x margin) / sum(sales);
    design round 2: the years are the latest fiscal years most members report (`same_companies`), a member's year matched by its fiscal
    year (a year to Mar 2026 and one to Dec 2025 are the same year)."""
    by: dict[str, dict[str, tuple[float, float]]] = {}
    for s in sorted(margins):
        sv = {h.period.label: h.value for h in sales.get(s) or [] if h.value is not None and h.value > 0}
        for h in margins[s]:
            if h.value is not None and h.period.label in sv:
                by.setdefault(s, {})[h.period.label] = (sv[h.period.label], h.value)
    members, years, at = same_companies(by)
    if len(members) < SERIES_MIN:
        return Series(id=f"{scope}:{metric}:series", metric=metric, scope=scope, unit="%")
    pts = []
    for k, lab in years:
        tot = sum(at[s][k][0] for s in members)
        pts.append(SeriesPoint(label=lab, end=period_end(lab),
                               value=round(sum(at[s][k][0] * at[s][k][1] for s in members) / tot, 1) if tot else None))
    if any(p.value is not None and abs(p.value) > MARGIN_MAX for p in pts):         # ov252: a year beyond ±100% of sales is not a margin (n.m. in every
        pts, members = [], []                                                        # table): no line, never an axis to −6,000% (Biotech's before-sales years)
    return Series(id=f"{scope}:{metric}:series", metric=metric, points=pts, n=len(members), members=members, scope=scope, unit="%")


def sum_series(scope: str, metric: str, values: dict[str, list[FigureValue]]) -> Series:
    """The members' yearly sum for each of the latest fiscal years most members report (the same companies every year), e.g. their revenue
    over five years (design round 2: the trend pages' small multiples); its unit is the model's amount unit."""
    by: dict[str, dict[str, float]] = {}
    for s in sorted(values):
        for h in values[s] or []:
            if h.value is not None and h.value > 0 and h.period is not None:
                by.setdefault(s, {})[h.period.label] = h.value
    members, years, at = same_companies(by)
    if len(members) < SERIES_MIN:
        return Series(id=f"{scope}:{metric}:series", metric=metric, scope=scope)
    pts = [SeriesPoint(label=lab, end=period_end(lab), value=round(sum(at[s][k] for s in members), 4)) for k, lab in years]
    return Series(id=f"{scope}:{metric}:series", metric=metric, points=pts, n=len(members), members=members, scope=scope)


WINDOW_COVER = 0.5           # a trend's years: the longest run of latest fiscal years that at least this share of the members report


def fiscal_year(label: str) -> int | None:
    """The fiscal year a period label belongs to: the calendar year holding most of its twelve months (Mar 2026 and Dec 2025 are 2025)."""
    n = _year_n(label)
    return (n - 7) // 12 if n else None


def year_heads(labels: dict[int, dict[str, int]]) -> dict[int, str]:
    """ov r1 (US Telecom's workbook: columns "Jun 2023, Jun 2024, Jun 2025, Dec 2025, Sep 2026", each the commonest label of its own column): {fiscal year:
    its column's name}, the years named by the one month most labels of all of them end in; a year no company closed in that month by its commonest label."""
    months: dict[str, int] = {}
    for d in labels.values():
        for lab, n in d.items():
            months[lab.split(" ")[0]] = months.get(lab.split(" ")[0], 0) + n
    most = max(sorted(months), key=lambda k: months[k]) if months else ""
    pick = lambda d: max(sorted(d), key=lambda t: d[t])          # noqa: E731
    return {y: pick({t: n for t, n in d.items() if t.split(" ")[0] == most} or d) for y, d in labels.items()}


def same_companies(by: dict[str, dict[str, object]]) -> tuple[list[str], list[tuple[int, str]], dict[str, dict[int, object]]]:
    """(members, [(fiscal year, label)], {member: {fiscal year: value}}) of a same-companies series (design round 2): the latest fiscal
    years, as many as at least WINDOW_COVER of the members report every one of (from five down to two), and the members that do; a year's
    label is the one most of them file it under; a member short of a year is left out, never filled in."""
    at: dict[str, dict[int, object]] = {}
    labs: dict[int, dict[str, int]] = {}
    for s, d in by.items():
        for lab, v in d.items():
            k = fiscal_year(lab)
            if k is None:
                continue
            at.setdefault(s, {})[k] = v
            labs.setdefault(k, {})[lab] = labs.setdefault(k, {}).get(lab, 0) + 1
    if not at:
        return [], [], {}
    keys = sorted(labs)
    need = max(SERIES_MIN, int(WINDOW_COVER * len(at) + 0.999))
    for end in keys[::-1][:2]:            # ending on the latest fiscal year, else the one before (a few early filers of the next)
        for n in range(5, 1, -1):
            win = list(range(end - n + 1, end + 1))
            if not all(k in labs for k in win):
                continue
            mem = sorted(s for s, d in at.items() if all(y in d for y in win))
            if len(mem) >= need:
                return mem, sorted(year_heads({k: labs[k] for k in win}).items()), at
    return [], [], {}


def quarter_series(scope: str, metric: str, quarters: dict[str, list[Quarter]], key: str = "sales") -> Series:
    """The members' quarterly sum for each period end that every member with quarters reports (labelled from the period end, F8)."""
    by = {s: {q.period_end: getattr(q, key) for q in qs if q.state == "ok" and q.period_end and getattr(q, key) is not None}
          for s, qs in quarters.items()}
    members = sorted(s for s, d in by.items() if d)
    if len(members) < SERIES_MIN:
        return Series(id=f"{scope}:{metric}:series", metric=metric, scope=scope)
    ends = sorted(set.intersection(*(set(by[s]) for s in members)))
    from datetime import date
    pts = [SeriesPoint(label=date.fromisoformat(e).strftime("%b %Y"), end=e, value=round(sum(by[s][e] for s in members), 4)) for e in ends]
    return Series(id=f"{scope}:{metric}:series", metric=metric, points=pts, n=len(members), members=members, scope=scope)


def seasonality(quarters: dict[str, list[Quarter]]) -> dict:
    """Each calendar quarter's median share of its company's sales over the last four quarters (members with four consecutive quarters):
    {"Q1": %, ..., "n": members}; {} with fewer than 2."""
    shares: dict[str, list[float]] = {}
    n = 0
    for s in sorted(quarters):
        qs = [q for q in quarters[s] if q.state == "ok" and q.period_end and q.sales is not None and q.sales > 0][-4:]
        if len(qs) < 4:
            continue
        months = [int(q.period_end[:4]) * 12 + int(q.period_end[5:7]) for q in qs]
        if any(b - a != 3 for a, b in zip(months, months[1:])):
            continue
        tot = sum(q.sales for q in qs)
        n += 1
        for q in qs:
            shares.setdefault(f"Q{(int(q.period_end[5:7]) - 1) // 3 + 1}", []).append(q.sales / tot * 100)
    if n < 2:
        return {}
    return {**{k: round(_median(v), 1) for k, v in sorted(shares.items())}, "n": n}
