"""F: a company deck's printed number -> its id in the CompanyModel, and the one way from an id to its display string (C1: every number
printed names its id and the id reproduces it; C2: one id prints one string everywhere). The API is the theme engine's docs/refs.py's
(resolve, display, value, usable, UnknownRef), so the theme's docs/spec helpers (ref_cell, safe_cell, check), gates/consistency and C7's
measure reading take this module as their `refs_module`.

Ids (each reads only the model; the measure C7 reads from it in brackets, theme docs/spec.measure_of):
- "header:prices_as_of" | "header:figures_as_of" | "header:latest_filing_at" | "header:built_at" | "header:next_results": dates;
- "co:<SYM>:<key>" (<key>): the company's own figure (SYM is the header's symbol): its valuation ("cap", "pe", "pb", "ev_ebitda",
  "div_yield"), "close" and "close_date", a ratio worked out once (contracts.RATIO_IDS: model.ratios.values); a peer's figure
  (SYM a member of model.peers: its figures[key]);
- "co:peers:<metric>" (<metric>), "co:peers:<metric>#n" | "#of" | "#p10" | "#p90": the peers' aggregate of a metric (model.peers.aggregates:
  its median; a median of fewer than MEDIAN_MIN_N companies prints "few", never a number);
- "st:<line>@<year label>" (st:<line>): one year of a statement line (model.statements.lines), "sa:<line>@<year label>" the standalone's;
- "rs:<ratio>@<year label>" (rs:<ratio>): one year of a ratio's series (model.ratios.series);
- "q:<field>@<quarter label>" (q:<field>): one quarter's sales, profit, opm, other_income, exceptional, eps, sales_yoy or profit_yoy;
- "season:Q1".."Q4" (season), "season:n": the quarters' shares of a year's sales and the years they are read over;
- "hold:<quarter label>@<category>" (hold): a category's share of the shares in a quarter (promoter, fii, dii, govt, public, others,
  pledge_pct); "holders:<quarter label>" (holders): its shareholders' count;
- "named:<i>:pct" | "named:<i>:change_pts": the i-th named 1% holder's stake and its change on the quarter;
- "fund:<year label>@<line>" (fund), "uses:<year label>@<line>" (uses): a balance-sheet line as a part of where the money comes from and
  what it is in, "pl:<year label>@<line>" (pl) a profit-and-loss line as a part of one year's account (each the same statement value
  as "st:<line>@<year>": one measure a chart);
- "kpi:<id>@<label>" (kpi:<id>), "kpi:<id>:median": a lens measure's value in a period, and its family median;
- "restated:<i>:before" | "restated:<i>:now": the i-th restated year's line as first filed and as restated;
- "event:<i>:date": the date of the i-th event of model.events;
- "model:years" | "model:quarters" | "model:peers" | "model:events" | "model:holding_quarters": how many the model holds (counts);
- "px:low52" | "px:high52" | "px:last": the 52-week range.
`resolve` reads only the model, so a reproduce check is: display(model, ref) == the printed text."""
from __future__ import annotations

from dataclasses import dataclass

from ...theme_engine.contracts import FigureValue
from ...theme_engine.docs import fmt
from ..contracts import RATIO_IDS, CompanyModel


@dataclass(frozen=True)
class Resolved:
    value: object
    kind: str
    state: str = "ok"
    unit: str = ""
    whole: bool = False
    mark: str = ""


class UnknownRef(KeyError):
    pass


MEDIAN_MIN_N = 3              # the house rule (theme docs/refs): a median of fewer companies is never printed
COUNT_REFS: dict[str, str] = {}     # the counts every surface prints (C4): a company deck prints its own, each a ref'd cell

AMOUNT_LINES = frozenset({"sales", "expenses", "ebitda", "other_income", "interest", "dep", "pbt", "profit", "equity_capital", "reserves",
                          "net_worth", "borrowings", "other_liabilities", "fixed_assets", "cwip", "investments", "other_assets", "cash",
                          "cfo", "cfi", "cff", "capex", "fcf"})
PCT_LINES = frozenset({"opm", "tax_pct", "dividend_payout", "roce", "roe"})
DAY_LINES = frozenset({"receivable_days", "inventory_days", "payable_days", "ccc", "wc_days"})
CHG_RATIOS = frozenset({"sales_cagr_3y", "sales_cagr_5y", "sales_cagr_10y", "profit_cagr_3y", "profit_cagr_5y", "profit_cagr_10y",
                        "share_count_growth_5y"})
X_RATIOS = frozenset({"cfo_to_profit", "cfo_to_profit_5y", "cfo_to_profit_10y", "capex_to_dep", "debt_equity", "debt_ebitda",
                      "interest_cover"})
VALUATION = {"cap": "amt", "pe": "x", "pb": "x", "ev_ebitda": "x", "div_yield": "pct"}
QUARTER_FIELDS = {"sales": "amt", "profit": "amt", "other_income": "amt", "exceptional": "amt", "opm": "pct", "eps": "price",
                  "sales_yoy": "chg", "profit_yoy": "chg"}
HOLD_FIELDS = ("promoter", "fii", "dii", "govt", "public", "others", "pledge_pct")
HEADER_DATES = ("prices_as_of", "figures_as_of", "latest_filing_at", "built_at")
PEERS = "peers"


def amount_unit(model: CompanyModel) -> str:
    u = model.header.unit
    return u or ("$ million" if model.header.region == "US" else "₹ crore")


def price_unit(model: CompanyModel) -> str:
    return "$" if model.header.region == "US" or "$" in (model.header.unit or "") else "₹"


def kind_of_figure(key: str, unit: str = "") -> str:
    """How a company figure or a ratio of `key` prints."""
    if key in VALUATION:
        return VALUATION[key]
    if key in CHG_RATIOS or key.endswith("_growth") or key.startswith("sales_cagr") or key.startswith("profit_cagr"):
        return "chg"
    if key in X_RATIOS:
        return "x"
    if key in RATIO_IDS or key in PCT_LINES:
        return "pct"
    if key in AMOUNT_LINES or key in ("revenue",):
        return "amt"
    if key in DAY_LINES:
        return "whole"
    return fmt.kind_of(key, unit=unit)


def line_kind(line: str) -> str:
    if line in AMOUNT_LINES:
        return "amt"
    if line in PCT_LINES:
        return "pct"
    if line in DAY_LINES:
        return "whole"
    if line == "eps":
        return "price"
    return "num"


def _fv(fv: FigureValue | None, kind: str, unit: str = "") -> Resolved:
    """A figure as printed: its state (n.m., n.a., –) in place of a value that is not a plain one, its mark after it."""
    from ...theme_engine.figures import marks
    if fv is None:
        return Resolved(None, kind, "unavailable", unit)
    code = marks.mark_of(fv)
    state = fv.state if fv.state in fmt.STATE_TEXT else "ok"
    if fv.value is None and state == "ok":
        state = "unavailable"
    return Resolved(fv.value, kind, state, unit, mark=marks.glyph(code))


def year_index(model: CompanyModel, label: str) -> int:
    for i, y in enumerate(model.statements.years):
        if y.label == label:
            return i
    raise UnknownRef(label)


def _at(xs: list, i: int):
    return xs[i] if 0 <= i < len(xs) else None


def statement(model: CompanyModel, line: str, label: str, standalone: bool = False) -> FigureValue | None:
    src = model.statements.standalone if standalone else model.statements.lines
    if line not in src:
        raise UnknownRef(f"{line}@{label}")
    i = year_index(model, label)
    return _at(src[line], i)


def own_figure(model: CompanyModel, key: str) -> FigureValue | None:
    v = model.valuation
    if key in VALUATION:
        return getattr(v, key)
    if key in model.ratios.values:
        return model.ratios.values[key]
    if key in RATIO_IDS:
        return None
    raise UnknownRef(key)


def peer(model: CompanyModel, sym: str):
    return next((m for m in model.peers.members if m.symbol == sym), None)


def peer_aggregate(model: CompanyModel, metric: str):
    """The peers' aggregate of a metric: kept under the metric's id, "<metric>:median" or as a median of that metric."""
    aggs = model.peers.aggregates or {}
    for k in (metric, f"{metric}:median", f"peers:{metric}:median"):
        if k in aggs:
            return aggs[k]
    return next((a for a in aggs.values() if a.metric == metric and a.method == "median"), None)


def quarter(model: CompanyModel, label: str):
    q = next((q for q in model.quarterly.quarters if q.label == label), None)
    if q is None:
        raise UnknownRef(label)
    return q


def holding_label(period_end: str) -> str:
    return fmt.month(period_end)


def holding(model: CompanyModel, label: str):
    q = next((q for q in model.ownership.quarters if holding_label(q.period_end) == label), None)
    if q is None:
        raise UnknownRef(label)
    return q


def _kpi(model: CompanyModel, kid: str):
    k = next((k for k in model.lens.kpis if k.id == kid), None)
    if k is None:
        raise UnknownRef(kid)
    return k


def _company(model: CompanyModel, sym: str, key: str) -> Resolved:
    h = model.header
    if sym == PEERS:
        base, _, part = key.partition("#")
        a = peer_aggregate(model, base)
        if a is None:
            raise UnknownRef(f"co:peers:{key}")
        if part in ("n", "of"):
            return Resolved(getattr(a, part), "count")
        kind = kind_of_figure(base, a.unit)
        unit = a.unit if kind != "amt" else (a.unit or amount_unit(model))
        if part:
            if part not in (a.extra or {}):
                raise UnknownRef(f"co:peers:{key}")
            return Resolved(a.extra[part], kind, unit=unit)
        if a.value is None:
            return Resolved(None, kind, "unavailable", unit)
        if a.method == "median" and int(a.n or 0) < MEDIAN_MIN_N:
            return Resolved(None, kind, "too_few", unit)
        return Resolved(a.value, kind, unit=unit)
    if sym == h.symbol:
        if key == "close":
            return Resolved(model.valuation.close.price, "price", unit=price_unit(model))
        if key == "close_date":
            return Resolved(model.valuation.close.date, "date")
        fv = own_figure(model, key)
        kind = kind_of_figure(key, fv.unit if fv else "")
        return _fv(fv, kind, amount_unit(model) if kind == "amt" else (fv.unit if fv else ""))
    p = peer(model, sym)
    if p is None:
        raise UnknownRef(f"co:{sym}:{key}")
    fv = p.figures.get(key)
    kind = kind_of_figure(key, fv.unit if fv else "")
    return _fv(fv, kind, amount_unit(model) if kind == "amt" else (fv.unit if fv else ""))


def resolve(model: CompanyModel, ref: str) -> Resolved:
    if not isinstance(ref, str) or not ref:
        raise UnknownRef(ref)
    if ref.startswith("header:"):
        k = ref.split(":", 1)[1]
        if k in HEADER_DATES:
            return Resolved(getattr(model.header, k, None), "date")
        if k == "next_results":
            return Resolved((model.next_results.date if model.next_results else None), "date")
        raise UnknownRef(ref)
    if ref.startswith("co:"):
        parts = ref.split(":", 2)
        if len(parts) != 3:
            raise UnknownRef(ref)
        return _company(model, parts[1], parts[2])
    if ref.startswith(("st:", "sa:")) and "@" in ref:
        line, _, lab = ref[3:].partition("@")
        fv = statement(model, line, lab, standalone=ref.startswith("sa:"))
        kind = line_kind(line)
        unit = amount_unit(model) if kind == "amt" else price_unit(model) if kind == "price" else ""
        return _fv(fv, kind, unit)
    if ref.startswith(("fund:", "uses:", "pl:")) and "@" in ref:
        lab, _, line = ref.split(":", 1)[1].partition("@")
        if line not in AMOUNT_LINES:
            raise UnknownRef(ref)
        return _fv(statement(model, line, lab), "amt", amount_unit(model))
    if ref.startswith("rs:") and "@" in ref:
        rid, _, lab = ref[3:].partition("@")
        xs = model.ratios.series.get(rid)
        if xs is None:
            raise UnknownRef(ref)
        i = year_index(model, lab)
        fv = _at(xs, i)
        if fv is not None and fv.period.label and fv.period.label != lab:          # a series kept on its own periods: read by label
            fv = next((x for x in xs if x.period.label == lab), None)
        return _fv(fv, kind_of_figure(rid))
    if ref.startswith("q:") and "@" in ref:
        field, _, lab = ref[2:].partition("@")
        if field not in QUARTER_FIELDS:
            raise UnknownRef(ref)
        q = quarter(model, lab)
        kind = QUARTER_FIELDS[field]
        v = getattr(q, field, None)
        unit = amount_unit(model) if kind == "amt" else price_unit(model) if kind == "price" else ""
        st = "ok" if v is not None else "unavailable"
        if field in ("sales", "profit") and q.state != "ok" and q.state in fmt.STATE_TEXT:
            st = q.state
        return Resolved(v, kind, st, unit)
    if ref.startswith("season:"):
        k = ref.split(":", 1)[1]
        s = model.quarterly.seasonality
        if k == "n":
            return Resolved(s.years, "count")
        if k not in s.shares:
            raise UnknownRef(ref)
        return Resolved(s.shares[k], "pct")
    if ref.startswith("hold:") and "@" in ref:
        lab, _, cat = ref[5:].partition("@")
        if cat not in HOLD_FIELDS:
            raise UnknownRef(ref)
        v = getattr(holding(model, lab), cat)
        return Resolved(v, "pct", "ok" if v is not None else "unavailable")
    if ref.startswith("holders:"):
        v = holding(model, ref.split(":", 1)[1]).holders_count
        return Resolved(v, "count", "ok" if v is not None else "unavailable")
    if ref.startswith("named:"):
        _, i, field = (ref.split(":") + ["", ""])[:3]
        xs = model.ownership.named
        if not i.isdigit() or int(i) >= len(xs) or field not in ("pct", "change_pts"):
            raise UnknownRef(ref)
        v = getattr(xs[int(i)], field)
        return Resolved(v, "pct" if field == "pct" else "pts", "ok" if v is not None else "unavailable")
    if ref.startswith("kpi:"):
        body = ref[4:]
        if "@" in body:
            kid, _, lab = body.partition("@")
            k = _kpi(model, kid)
            fv = next((x for x in k.values if x.period.label == lab), None)
            if fv is None:
                raise UnknownRef(ref)
            return _fv(fv, fmt.kind_of(kid, unit=k.unit), k.unit)
        kid, _, part = body.partition(":")
        k = _kpi(model, kid)
        if part != "median":
            raise UnknownRef(ref)
        return _fv(k.family_median, fmt.kind_of(kid, unit=k.unit), k.unit)
    if ref.startswith("restated:"):
        _, i, field = (ref.split(":") + ["", ""])[:3]
        xs = model.statements.restated
        if not i.isdigit() or int(i) >= len(xs) or field not in ("before", "now"):
            raise UnknownRef(ref)
        r = xs[int(i)]
        kind = line_kind(r.line)
        v = getattr(r, field)
        unit = amount_unit(model) if kind == "amt" else price_unit(model) if kind == "price" else ""
        return Resolved(v, kind, "ok" if v is not None else "unavailable", unit)
    if ref.startswith("event:"):
        _, i, field = (ref.split(":") + ["", ""])[:3]
        if not i.isdigit() or int(i) >= len(model.events) or field != "date":
            raise UnknownRef(ref)
        return Resolved(model.events[int(i)].date, "date")
    if ref.startswith("model:"):
        k = ref.split(":", 1)[1]
        got = {"years": len(model.statements.years), "quarters": len(model.quarterly.quarters), "peers": len(model.peers.members),
               "events": len(model.events), "holding_quarters": len(model.ownership.quarters)}
        if k not in got:
            raise UnknownRef(ref)
        return Resolved(got[k], "count")
    if ref.startswith("px:"):
        k = ref.split(":", 1)[1]
        r = model.price.range_52w
        got = {"low52": r.low, "high52": r.high, "last": r.last}
        if k not in got:
            raise UnknownRef(ref)
        return Resolved(got[k], "price", "ok" if got[k] is not None else "unavailable", price_unit(model))
    raise UnknownRef(ref)


def display(model: CompanyModel, ref: str) -> str:
    r = resolve(model, ref)
    return fmt.show(r.value, r.kind, r.state, r.unit or (amount_unit(model) if r.kind == "amt" else ""), r.whole, r.mark)


def value(model: CompanyModel, ref: str):
    try:
        return resolve(model, ref).value
    except UnknownRef:
        return None


def usable(model: CompanyModel, ref: str) -> bool:
    """Whether the id resolves to a plain value (a section or a headline built on it may be shown)."""
    try:
        r = resolve(model, ref)
    except UnknownRef:
        return False
    return r.value is not None and r.state == "ok"


def model_count(model: CompanyModel, key: str, v) -> int | None:
    """C4 (gates/consistency): the model's value of a count the document prints (its spec.counts), read through the count's own ref."""
    ref = v.get("ref") if isinstance(v, dict) else None
    if not ref:
        return None
    got = value(model, ref)
    try:
        return None if got is None else int(got)
    except (TypeError, ValueError):
        return None
