"""deck241: the figures the large pictures print that the model holds only as their parts (docs/refs.py resolves them like any other id, so
the reproduce check C1 reads them too). Every one is arithmetic over the model's own figures, or over the prices attached to the model at
document time (theme_engine/market.py), never a new reading.

- "pic:capshare:<layer>": a part's market value, of the theme's (only when the theme's total is complete);
- "pic:opsales:<layer>": the sales of a part's companies that file both sales and an EBITDA margin; "pic:op:<layer>": their operating
  profit (each one's sales times its margin, added up); "pic:opmargin:<layer>": that profit, of those sales; "pic:opshare:<layer>": it, of the
  operating profit of every part that made one; "pic:optop2": the two largest parts' share together; "pic:opn", "pic:opof": how many companies
  file both, of how many counted;
- "pic:others:<layer>": a part's companies with a revenue but its largest; "pic:capn": the companies with a market value;
- "pic:hundred": a note of 100 in the theme's money; "pic:of100:<bridge step>": a step of the margin bridge, of that note;
- "pic:level": a quarter's share of a year with no season;
- "mkt:ret:<SYM>", "mkt:bench:ret", "mkt:bench:name", "mkt:n", "mkt:beat", "mkt:median": the past year's price changes, "mkt:day"
  the day they run to;
- "mkt:last:<SYM>", "mkt:last_on:<SYM>", "mkt:high:<SYM>", "mkt:high_on:<SYM>": a company's latest and highest close on its page's years,
  "mkt:from:<SYM>": the first of those year ends, "mkt:px_x:<SYM>" and "mkt:np_x:<SYM>": how many times its close and its net profit of then
  they are now."""
from __future__ import annotations

import re
import statistics
from datetime import date

PREFIXES = ("pic:", "mkt:")
YEARS_SHOWN = 5
NEAR_DAYS = 21             # a close this near a year's end is that year end's
_MONTHS = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1)}


def fig(model, sym: str, key: str) -> float | None:
    """One company's figure, only when it prints as a plain number."""
    from . import refs
    ref = f"co:{sym}:{key}"
    if not refs.usable(model, ref):
        return None
    v = refs.value(model, ref)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def layer_of(model, lid: str):
    return next((x for x in model.layers if x.def_.id == lid), None)


def pool(model, lid: str) -> tuple[float, float, int] | None:
    """(sales, operating profit, companies) of a part's companies with both figures; None when it has none."""
    x = layer_of(model, lid)
    sales = profit = 0.0
    n = 0
    for s in (x.members if x else []):
        r, m = fig(model, s, "revenue"), fig(model, s, "ebitda")
        if model.companies[s].decision.role == "conglomerate_segment":
            continue          # a group counted by one business files no margin of it: its whole sales were drawn in a part they aren't in
        if r is None or m is None or r <= 0:
            continue
        sales, profit, n = sales + r, profit + r * m / 100.0, n + 1
    return (sales, profit, n) if n else None


def pools(model) -> dict[str, tuple[float, float, int]]:
    return {x.def_.id: p for x in model.layers if x.members and (p := pool(model, x.def_.id)) is not None}


def year_end(label: str) -> str | None:
    """The last day of a year's label ("Mar 2026" -> "2026-03-31"); None for a part year or another label."""
    m = re.match(r"^([A-Z][a-z]{2}) (\d{4})$", str(label or "").strip())
    if not m or m[1] not in _MONTHS:
        return None
    y, mo = int(m[2]), _MONTHS[m[1]]
    nxt = date(y + (mo == 12), mo % 12 + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1).isoformat()


def profit_years(model, sym: str) -> list:
    """A company's yearly net profits on its page (figures.history "profit"): the last YEARS_SHOWN whole years."""
    mc = model.companies.get(sym)
    h = (mc.figures.history or {}).get("profit") if mc is not None and mc.figures else None
    got = [x for x in h or [] if x.value is not None and x.period is not None and x.state == "ok" and year_end(x.period.label)]
    got.sort(key=lambda x: year_end(x.period.label))
    return got[-YEARS_SHOWN:]


def market(model) -> dict:
    return getattr(model, "market", None) or {}


def shown_closes(model, sym: str) -> list[tuple[str, float]]:
    """A company's kept closes over the years its page shows: from a year before its first yearly profit's end."""
    px = (market(model).get("px") or {}).get(sym) or []
    ys = profit_years(model, sym)
    if not px or not ys:
        return []
    first = date.fromisoformat(year_end(ys[0].period.label))
    start = date(first.year - 1, first.month, min(first.day, 28)).isoformat()
    return [(d, v) for d, v in px if d >= start]


def _from(model, sym: str) -> tuple[str, float, float | None] | None:
    """(year label, the close then, the profit then) at the first year end of the page that has a close; None when none does."""
    px = [(date.fromisoformat(d).toordinal(), v) for d, v in shown_closes(model, sym)]
    for y in profit_years(model, sym)[:-1]:
        end = date.fromisoformat(year_end(y.period.label)).toordinal()
        near = min((p for p in px if abs(p[0] - end) <= NEAR_DAYS), key=lambda p: abs(p[0] - end), default=None)
        if near:
            return y.period.label, near[1], float(y.value)
    return None


def returns(model) -> dict[str, float]:
    return {s: v for s, v in (market(model).get("ret") or {}).items() if isinstance(v, (int, float))}


def resolve(model, ref: str):
    from . import refs
    R, Unknown = refs.Resolved, refs.UnknownRef
    head, _, rest = ref.partition(":")
    what, _, arg = rest.partition(":")
    if head == "mkt":
        return _market(model, ref, what, arg, R, Unknown)
    if what == "capshare":
        cap = model.aggregates.get("theme:cap:sum")
        own = model.aggregates.get(f"layer:{arg}:cap:sum")
        if cap is None or own is None:
            raise Unknown(ref)
        ok = cap.complete and cap.value and own.value is not None
        return R(100.0 * own.value / cap.value if ok else None, "pct", "ok" if ok else "unavailable")
    if what in ("opsales", "op", "opmargin", "opshare"):
        p = pool(model, arg)
        if p is None:
            raise Unknown(ref)
        if what == "opsales":
            return R(p[0], "amt")
        if what == "op":
            return R(p[1], "amt")
        if what == "opmargin":
            return R(100.0 * p[1] / p[0], "pct")
        tot = sum(q[1] for q in pools(model).values() if q[1] > 0)
        return R(100.0 * p[1] / tot if tot > 0 and p[1] > 0 else None, "pct", "ok" if tot > 0 and p[1] > 0 else "not_meaningful")
    if what == "optop2":
        es = sorted((q[1] for q in pools(model).values() if q[1] > 0), reverse=True)
        return R(100.0 * sum(es[:2]) / sum(es) if len(es) > 2 else None, "pct", "ok" if len(es) > 2 else "unavailable")
    if what in ("opn", "opof"):
        return R(sum(q[2] for q in pools(model).values()) if what == "opn" else sum(len(x.members) for x in model.layers), "count")
    if what == "others":
        x = layer_of(model, arg)
        if x is None:
            raise Unknown(ref)
        # ov r1 (Building materials: "the other 13 companies" of 14, one with no revenue filed): the ring is drawn from the sales of those that have them
        # (Biotech: "130 have a revenue figure" over "the other 130 companies": one whose revenue is another's here is in the ring once, as in the total)
        total = model.aggregates.get(f"layer:{arg}:revenue:sum")
        inside = {n["symbol"] for n in (total.extra.get("netted") if total is not None else None) or []}
        return R(max(0, sum(1 for s in x.members if s not in inside and (fig(model, s, "revenue") or 0) > 0) - 1), "count")
    if what == "capn":
        return R(sum(1 for x in model.layers for s in x.members if (fig(model, s, refs.in_part(model, s, "cap").split(":", 2)[2]) or 0) > 0), "count")
    sign = "$" if model.header.region == "US" else "₹"
    if what == "hundred":
        return R(f"{sign}100", "text")
    if what == "of100":
        base = refs.resolve(model, f"theme:{arg}:weighted")
        return R(base.value, "price", base.state, sign)
    if what == "level":
        return R(25.0, "pct", whole=True)
    raise Unknown(ref)


def _market(model, ref, what, arg, R, Unknown):
    mk = market(model)
    if not mk:
        raise Unknown(ref)
    ret, bench = returns(model), mk.get("bench") or {}
    if what == "ret":
        if arg not in model.companies:
            raise Unknown(ref)
        return R(ret.get(arg), "chg", "ok" if arg in ret else "unavailable")
    if what == "bench" and arg == "ret" and bench.get("ret") is not None:
        return R(bench["ret"], "chg")
    if what == "bench" and arg == "name" and bench.get("name"):
        return R(bench["name"], "text")
    if what == "day" and mk.get("day"):
        return R(mk["day"], "date")
    shown = [v for s, v in ret.items() if s in model.companies and (fig(model, s, "cap") or 0) > 0]
    if what == "n":
        return R(len(shown), "count")
    if what == "median" and shown:
        return R(statistics.median(shown), "chg")
    if what == "beat" and bench.get("ret") is not None:
        return R(sum(1 for v in shown if v > bench["ret"]), "count")
    if arg and arg in model.companies:
        px = shown_closes(model, arg)
        unit = "$" if model.companies[arg].company.region == "US" else "₹"
        if not px:
            raise Unknown(ref)
        hi = max(px, key=lambda p: (p[1], p[0]))
        if what in ("last", "high"):
            return R(px[-1][1] if what == "last" else hi[1], "price", unit=unit)
        if what in ("last_on", "high_on"):
            return R(px[-1][0] if what == "last_on" else hi[0], "date" if what == "last_on" else "month")
        at = _from(model, arg)
        if at is None:
            raise Unknown(ref)
        if what == "from":
            return R(year_end(at[0]), "month")
        if what == "px_x":
            return R(px[-1][1] / at[1] if at[1] else None, "num", "ok" if at[1] else "unavailable")
        if what == "np_x":
            last = float(profit_years(model, arg)[-1].value)
            ok = bool(at[2]) and at[2] > 0 and last > 0
            return R(last / at[2] if ok else None, "num", "ok" if ok else "not_meaningful")
    raise Unknown(ref)
