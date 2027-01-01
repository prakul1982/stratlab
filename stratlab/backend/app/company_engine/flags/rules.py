"""D: "What most investors miss", v1 (company plan 5.1-5.3): every check of rules.json evaluated on the company model, each a Flag with its
measure, its facts (worded by template, flags/wording.py), their sources, the family's standing and the two plain readings.

How a check is made (plan 5.3):
1. `check(rule, model, ...)` works the rule's measure out of the model alone (statements, ratios, quarters, ownership and trades, events,
   ratings, management changes, the lens measures' history, the company's own documents), with the facts it states and their sources.
   A check whose inputs are not stored is not run (None) and not counted. `statement_measures` is the one place a compared measure is
   worked out of statements, for the company and for its family's companies alike (model/baselines.py calls it), so the comparison is
   on the same basis (X4).
2. `standing` compares the measure with the family's baseline (median, p10, p90 of n companies, model/baselines.py): fewer than
   rules.json's baseline_min_n companies, or a baseline of another period, is "no_comparison" with no industry figure (X4).
3. `stands_out`: a check is headlined only when one of its facts meets the rule's own threshold (wording's `fired` templates) and either it
   is a filed event (kind event, or an event fact of a measure rule with event_also), or the company against itself (kind own), or its
   measure is in the family's far tail on the rule's "bad" side (beyond p90 / below p10). Everything else is listed in the appendix as
   within range, no comparison or history. Positives (kind positive) go to page 20.
4. `apply` runs gate X on each flag (gates/flags.check_flag): a flag failing a P0 check is held, with why, never printed (X9); the owner's
   holds (flags/holds.py) are held too, with the owner's reason. Held flags leave the model (CompanyModel refuses them) and are returned for
   the gate report and Admin.

Nothing here reads a store or the network; `today` is the model's own date (its prices' or its build's). Facts older than history_years are
"history" (X5), dated, never headlined."""
from __future__ import annotations

import json
import re
import statistics
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from ... import year_ends
from ...theme_engine.contracts import FigureValue, Period, SourceRef
from ..contracts import (CompanyModel, CompanySaid, Flag, FlagFact, FlagRule, FlagSource, IndustryStanding, Readings, Statements)
from . import wording as W

RULES_FILE = Path(__file__).with_name("rules.json")
UNIT_KIND = {"%": "pct", "days": "whole", "pts": "pts", "x": "x", "count": "count", "% a year": "chg", "₹ crore": "amt", "$ million": "amt"}
SAME_BASIS_DAYS = 456                  # a baseline's period end within 15 months of the company's (X4)
STORED_KINDS = frozenset({"statement", "shareholding", "results", "quarters", "lens", "document"})
INVOKED = re.compile(r"invo(?:k|c)", re.I)


@lru_cache(maxsize=1)
def _load_text() -> str:
    return RULES_FILE.read_text(encoding="utf-8")


def load() -> dict:
    """rules.json (data, owner-tunable)."""
    return json.loads(_load_text())


def by_id() -> dict[str, dict]:
    return {r["id"]: r for r in load()["rules"]}


# ---------- small helpers ----------
def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" else None


def today_of(model: CompanyModel) -> str:
    """The model's own date: its prices', else its build's, else its latest filing's, else its latest year's end."""
    h = model.header
    for v in (h.prices_as_of, h.built_at, h.latest_filing_at, h.figures_as_of):
        if _day(v):
            return _day(v)
    ends = [y.end for y in model.statements.years if _day(y.end)]
    return max(ends) if ends else "2000-01-01"


def _years_back(d: str, years: int) -> str:
    x = date.fromisoformat(d)
    try:
        return x.replace(year=x.year - years).isoformat()
    except ValueError:
        return (x - timedelta(days=365 * years)).isoformat()


def _r(x: float | None, nd: int = 2) -> float | None:
    return None if x is None else round(float(x), nd)


@dataclass
class Point:
    label: str
    end: str | None
    value: float


def series(st: Statements, line: str, standalone: bool = False) -> list[Point | None]:
    """A statement line as points in `years` order: a plain value of a comparable year, else None (a part year, a demerger year)."""
    nc = {n.year for n in st.not_comparable}
    src = st.standalone if standalone else st.lines
    xs = src.get(line) or []
    out: list[Point | None] = []
    for i, y in enumerate(st.years):
        fv = xs[i] if i < len(xs) else None
        ok = fv is not None and fv.usable() and y.label not in nc and (y.months in (None, 12))
        out.append(Point(y.label, y.end, float(fv.value)) if ok else None)
    return out


def ratio_series(ratios, rid: str, st: Statements) -> list[Point | None]:
    xs = (ratios.series.get(rid) if ratios is not None else None) or []
    nc = {n.year for n in st.not_comparable}
    out = []
    for i, y in enumerate(st.years):
        fv = xs[i] if i < len(xs) else None
        out.append(Point(y.label, y.end, float(fv.value)) if fv is not None and fv.usable() and y.label not in nc else None)
    return out


@dataclass
class Measure:
    """One compared measure of a company's statements: its value, the window it covers, and the details its facts print."""
    value: float
    unit: str
    start: str
    end: str
    end_date: str | None
    detail: dict = field(default_factory=dict)


def _last(xs: list[Point | None], n: int) -> list[Point] | None:
    """The last n points, all stated (a blank year is a gap, never a shorter window)."""
    if len(xs) < n:
        return None
    got = xs[-n:]
    return got if all(p is not None for p in got) else None


def statement_measures(st: Statements, ratios, lender: bool = False) -> dict[str, Measure]:
    """Every compared measure the statements and ratios give (the company's and, through model/baselines.py, each family company's):
    cfo_to_profit_5y, receivable_days_change_3y, inventory_days_change_3y, other_income_share_5y, tax_rate_5y, cwip_share,
    share_count_growth_5y and the debt movement over three years. Pure; a measure whose inputs are not all stated is left out."""
    from ..model import ratios as R
    out: dict[str, Measure] = {}
    if not st.years:
        return out
    cfo, profit = series(st, "cfo"), series(st, "profit")
    if not lender:
        c5, p5 = _last(cfo, 5), _last(profit, 5)
        if c5 and p5 and sum(p.value for p in p5) > 0:
            conv = R.ratio(sum(p.value for p in c5), sum(p.value for p in p5))
            neg = [c.label for c, p in zip(c5, p5) if c.value < 0 < p.value]
            det = {"negative_years": neg}
            if any(p.value < 0 for p in p5):          # rel247: a loss among the years makes their sum small and the percentage says nothing
                det["amounts_5y"] = (sum(p.value for p in c5), sum(p.value for p in p5))
            c10, p10 = _last(cfo, 10), _last(profit, 10)
            if c10 and p10 and sum(p.value for p in p10) > 0:
                det.update(conv_10y=R.ratio(sum(p.value for p in c10), sum(p.value for p in p10)), start_10y=c10[0].label)
                if any(p.value < 0 for p in p10):
                    det["amounts_10y"] = (sum(p.value for p in c10), sum(p.value for p in p10))
            out["cfo_to_profit_5y"] = Measure(conv, "%", c5[0].label, c5[-1].label, c5[-1].end, det)
        sales = series(st, "sales")
        for line, mid in (("receivable_days", "receivable_days_change_3y"), ("inventory_days", "inventory_days_change_3y")):
            d = series(st, line)
            if len(d) >= 4 and d[-1] is not None and d[-4] is not None and d[-1].value >= 0 and d[-4].value >= 0:
                det = {"from_days": d[-4].value, "to_days": d[-1].value}
                if len(sales) >= 5 and all(sales[k] is not None for k in (-1, -2, -4, -5)):
                    g = [R.yoy(y.value, x.value) if year_ends.apart(x.end, y.end) else None for x, y in ((sales[-5], sales[-4]), (sales[-2], sales[-1]))]
                    det.update(g_start=g[0], g_end=g[1])          # (Release 265: over a year, never over the fifteen months of a moved year end)
                out[mid] = Measure(_r(d[-1].value - d[-4].value), "days", d[-4].label, d[-1].label, d[-1].end, det)
        oi, pbt = _last(series(st, "other_income"), 5), _last(series(st, "pbt"), 5)
        if oi and pbt and sum(p.value for p in pbt) > 0:
            shares = _last(ratio_series(ratios, "other_income_share_of_pbt", st), 5)
            above = [p.label for p in (shares or []) if p.value > 30]
            out["other_income_share_5y"] = Measure(R.ratio(sum(p.value for p in oi), sum(p.value for p in pbt)), "%", oi[0].label, oi[-1].label,
                                                   oi[-1].end, {"years_above": above if shares else None})
        cw = ratio_series(ratios, "cwip_share", st)
        if cw and cw[-1] is not None:
            run = []
            for p in reversed(cw):
                if p is None or p.value <= 25:
                    break
                run.append(p)
            amounts = [p.value for p in series(st, "cwip")[-len(run):] if p is not None] if run else []
            still = (len(amounts) == len(run) and run and min(amounts) > 0 and (max(amounts) - min(amounts)) / max(amounts) * 100 <= 15)
            out["cwip_share"] = Measure(cw[-1].value, "%", cw[-1].label, cw[-1].label, cw[-1].end, {"run": len(run), "little_change": bool(still)})
    tax = _last(ratio_series(ratios, "effective_tax", st), 5)
    pbt5 = _last(series(st, "pbt"), 5)
    if tax and pbt5:
        with_profit = [(t, p) for t, p in zip(tax, pbt5) if p.value > 0]
        if len(with_profit) >= 3:
            far = [t.label for t, _p in with_profit if t.value < 15 or t.value > 40]
            out["tax_rate_5y"] = Measure(_r(statistics.median(t.value for t, _p in with_profit)), "%", tax[0].label, tax[-1].label, tax[-1].end,
                                         {"far_years": far, "n": len(with_profit)})
    scg = ratios.values.get("share_count_growth_5y") if ratios is not None else None
    if scg is not None and scg.usable():
        out["share_count_growth_5y"] = Measure(float(scg.value), "% a year", (scg.period.label or "").split(" to ")[0], st.years[-1].label,
                                               scg.period.end, {})
    debt = series(st, "borrowings")
    nw = series(st, "net_worth")
    if len(debt) >= 4 and debt[-1] is not None and debt[-4] is not None and debt[-4].value > 0:
        det = {"from_amt": debt[-4].value, "to_amt": debt[-1].value, "start_nw": nw[-4].value if nw[-4] is not None else None}
        out["debt_change_3y"] = Measure(_r((debt[-1].value / debt[-4].value - 1) * 100), "%", debt[-4].label, debt[-1].label, debt[-1].end, det)
    return out


# ---------- sources ----------
def statement_source(st: Statements, start: str, end: str) -> FlagSource:
    src = st.source
    return FlagSource(kind="statement", ref=f"{src.ref}@{start}:{end}" if src and src.ref else "",
                      title=f"Filed statements, {st.basis}, {start} to {end}" if start != end else f"Filed statements, {st.basis}, {end}",
                      filed_at=(src.as_of if src else None), hash=(src.hash if src else ""))


def event_source(e) -> FlagSource:
    s = e.source
    return FlagSource(kind="filing", ref=(s.ref if s else ""), title=(e.text or e.label or ""), filed_at=e.date, hash=(s.hash if s else ""))


def _src_ref(sr: SourceRef | None, title: str, d: str | None, kind: str = "filing") -> FlagSource:
    return FlagSource(kind=(sr.kind if sr and sr.kind else kind), ref=(sr.ref if sr else ""), title=title, filed_at=d or (sr.as_of if sr else None),
                      hash=(sr.hash if sr else ""))


def _fact(tid: str, slots: dict, source: FlagSource, value: FigureValue | None = None) -> FlagFact:
    return FlagFact(text_template_id=tid, slots={k: v for k, v in slots.items() if v is not None}, value=value, source=source)


def _fv(key: str, value: float, unit: str, label: str, end: str | None, source: SourceRef | None, basis: str = "consolidated") -> FigureValue:
    return FigureValue(key=key, value=_r(value, 4), unit=unit, period=Period(label=label, end=end), state="ok",
                       basis=basis if basis in ("consolidated", "standalone") else "consolidated", source=source or SourceRef(kind="model"))


# ---------- the checks ----------
@dataclass
class Result:
    measure: FigureValue | None
    period: Period
    facts: list[FlagFact]
    company_said: CompanySaid | None = None
    compare_value: float | None = None
    compare_end: str | None = None
    compare_key: str | None = None             # cdeck5b: the measure compared when it is not the rule's own (cwip_stuck's v2 ageing)


def _events(model: CompanyModel, cats, since: str) -> list:
    cats = set(cats or [])
    return sorted([e for e in model.events if (e.category in cats) and e.date and e.date >= since],
                  key=lambda e: (e.date, e.source.ref if e.source else ""), reverse=True)


SAID_MIN = 60                          # a filing's own words quoted beside a check: a sentence, never a bare subject line
RED_FLAG_DAYS = 400                    # the market's stored red-flag filings (redflags.py) cover about this many days


def window_since(model: CompanyModel, since: str, today: str) -> str:
    """The first day the stored filings cover for a "none filed" fact: the look-back's own start where kept, else the red-flag store's
    (about a year), never before the check's window."""
    cov = model.events_coverage
    red = (date.fromisoformat(today) - timedelta(days=RED_FLAG_DAYS)).isoformat()
    start = min(cov.since, red) if cov is not None and _day(cov.since) else red
    return max(since, start)


def _window_facts(rid: str, model: CompanyModel, evs: list, tid: str, since: str, until: str) -> list[FlagFact]:
    if evs:
        return [_fact(tid, {"date": e.date, "title": e.text or e.label}, event_source(e)) for e in evs[:6]]
    cov = model.events_coverage
    src = FlagSource(kind="filings", ref=f"announcements:{model.header.region}:{model.header.symbol}", title="The company's stored "
                     "announcements and red-flag filings", filed_at=until)
    if cov is None and not model.events:
        return []
    return [_fact(f"{rid}.none", {"since": window_since(model, since, until), "until": until}, src)]


def _c_cfo(rule, model, ms, **_):
    m = ms.get("cfo_to_profit_5y")
    if m is None:
        return None
    th = rule["threshold"]
    st = model.statements
    src = statement_source(st, m.start, m.end)
    neg = m.detail.get("negative_years") or []
    low = m.value < th["conversion_below"]
    def added(n, conv, key, tid, src):
        """The years added up as a percentage, or as their two amounts where a loss is among them."""
        two = m.detail.get(key)
        return _fact("cfo_to_profit.amounts", {"cfo": two[0], "profit": two[1], "n": n, "end": m.end}, src) if two and not (low and n == 5) else \
            _fact(tid, {"conv": conv, "n": n, "end": m.end}, src)
    facts = [added(5, m.value, "amounts_5y", "cfo_to_profit.low" if low else "cfo_to_profit.cumulative", src)]
    if len(neg) >= th["negative_years"]:
        facts.append(_fact("cfo_to_profit.negative", {"k": len(neg), "years": neg}, src))
    if m.detail.get("conv_10y") is not None:
        facts.append(added(10, m.detail["conv_10y"], "amounts_10y", "cfo_to_profit.longer", statement_source(st, m.detail["start_10y"], m.end)))
    return Result(_fv("cfo_to_profit_5y", m.value, "%", f"5 years to {m.end}", m.end_date, st.source, st.basis), Period(label=m.end, end=m.end_date),
                  facts, compare_value=m.value, compare_end=m.end_date)


def _c_days(rule, model, ms, line: str, **_):
    m = ms.get(f"{line}_days_change_3y")
    if m is None:
        return None
    th = rule["threshold"]
    d = m.detail
    vs_sales = rule["id"].endswith("_vs_sales")
    if vs_sales and (d.get("g_start") is None or d.get("g_end") is None):
        return None
    rose = m.value >= th["rise_days"] and (not vs_sales or d["g_end"] < d["g_start"])
    slots = {"from_days": d["from_days"], "to_days": d["to_days"], "start": m.start, "end": m.end}
    if vs_sales:
        slots.update(g_start=d["g_start"], g_end=d["g_end"])
    st = model.statements
    facts = [_fact(f"{rule['id']}.{'rose' if rose else 'moved'}", slots, statement_source(st, m.start, m.end))]
    return Result(_fv(f"{line}_days_change_3y", m.value, "days", f"{m.start} to {m.end}", m.end_date, st.source, st.basis),
                  Period(label=m.end, end=m.end_date), facts, compare_value=m.value, compare_end=m.end_date)


def _c_other_income(rule, model, ms, **_):
    m = ms.get("other_income_share_5y")
    if m is None:
        return None
    th = rule["threshold"]
    above = m.detail.get("years_above")
    st = model.statements
    src = statement_source(st, m.start, m.end)
    k_need, n = th["years_of"]
    if above is not None and len(above) >= k_need:
        f = _fact("other_income_share.high", {"k": len(above), "n": n, "end": m.end, "share": m.value}, src)
    else:
        f = _fact("other_income_share.share", {"share": m.value, "n": n, "end": m.end}, src)
    return Result(_fv("other_income_share_5y", m.value, "%", f"5 years to {m.end}", m.end_date, st.source, st.basis),
                  Period(label=m.end, end=m.end_date), [f], compare_value=m.value, compare_end=m.end_date)


def _c_tax(rule, model, ms, **_):
    m = ms.get("tax_rate_5y")
    if m is None:
        return None
    th = rule["threshold"]
    far = m.detail.get("far_years") or []
    st = model.statements
    src = statement_source(st, m.start, m.end)
    if len(far) >= th["years_of"][0]:
        f = _fact("tax_rate.far", {"k": len(far), "n": m.detail.get("n") or 5, "end": m.end, "median": m.value}, src)
    else:
        f = _fact("tax_rate.median", {"n": m.detail.get("n") or 5, "end": m.end, "median": m.value}, src)
    return Result(_fv("tax_rate_5y", m.value, "%", f"5 years to {m.end}", m.end_date, st.source, st.basis), Period(label=m.end, end=m.end_date),
                  [f], compare_value=m.value, compare_end=m.end_date)


def _c_cwip(rule, model, ms, **_):
    v2 = _c_cwip_aged(rule, model, ms)                 # cdeck5b: the annual report's ageing schedule, when read, in place of the v1 proxy
    if v2 is not None:
        return v2
    m = ms.get("cwip_share")
    if m is None:
        return None
    th = rule["threshold"]
    st = model.statements
    run = int(m.detail.get("run") or 0)
    stuck = m.value > th["share"] and run >= th["years"] and m.detail.get("little_change")
    first = st.years[-run].label if run else m.end
    f = (_fact("cwip_stuck.stuck", {"share": m.value, "end": m.end, "k": run}, statement_source(st, first, m.end)) if stuck else
         _fact("cwip_stuck.share", {"share": m.value, "end": m.end}, statement_source(st, m.end, m.end)))
    return Result(_fv("cwip_share", m.value, "%", m.end, m.end_date, st.source, st.basis), Period(label=m.end, end=m.end_date), [f],
                  compare_value=m.value, compare_end=m.end_date)


def _c_dilution(rule, model, ms, since: str, **_):
    th = rule["threshold"]
    m = ms.get("share_count_growth_5y")
    facts, res_measure, cmp_v, cmp_e, per = [], None, None, None, None
    st = model.statements
    if m is not None:
        grew = m.value >= th["growth_pct"]
        # R211: a count that fell (a buy-back) is said to fall, never to grow by a minus
        facts.append(_fact("dilution.grew" if grew else "dilution.fewer" if round(m.value, 1) < 0 else "dilution.count", {"growth": m.value, "n": 5, "end": m.end},
                           statement_source(st, m.start or m.end, m.end)))
        res_measure = _fv("share_count_growth_5y", m.value, "% a year", f"5 years to {m.end}", m.end_date, st.source, st.basis)
        cmp_v, cmp_e, per = m.value, m.end_date, Period(label=m.end, end=m.end_date)
    evs = _events(model, th["listed_categories"], since)
    for e in evs[:6]:
        facts.append(_fact(f"dilution.{e.category}", {"date": e.date, "title": e.text or e.label}, event_source(e)))
    if not facts:
        return None
    if per is None:
        per = Period(label=evs[0].date, end=evs[0].date)
    return Result(res_measure, per, facts, compare_value=cmp_v, compare_end=cmp_e)


def _c_standalone(rule, model, **_):
    st = model.statements
    if st.basis != "consolidated":
        return None
    k_need = rule["threshold"]["years_of"][0]
    gap = getattr(st, "vs_standalone", None)
    if gap is not None and gap.state == "ok" and gap.of_last5 >= 3:
        both = [y for y in gap.years if y.consolidated is not None and y.standalone is not None and y.consolidated.usable() and y.standalone.usable()]
        if both:
            last = both[-1]
            first = both[-gap.of_last5] if len(both) >= gap.of_last5 else both[0]
            src = statement_source(st, first.label, last.label)
            src = src.model_copy(update={"title": f"Filed statements, consolidated and standalone, {first.label} to {last.label}"})
            if gap.below_last5 >= k_need:
                f = _fact("standalone_vs_consolidated.below", {"k": gap.below_last5, "n": gap.of_last5, "end": last.label,
                                                               "cons": float(last.consolidated.value), "stand": float(last.standalone.value)}, src)
            else:
                f = _fact("standalone_vs_consolidated.gap", {"cons": float(last.consolidated.value), "end": last.label,
                                                             "stand": float(last.standalone.value)}, src)
            return Result(_fv("consolidated_below_standalone", gap.below_last5, "count", f"{gap.of_last5} years to {last.label}", last.end,
                              st.source), Period(label=last.label, end=last.end), [f])
    if not st.standalone:
        return None
    cons, stand = series(st, "profit"), series(st, "profit", standalone=True)
    pairs = [(c, s) for c, s in zip(cons, stand) if c is not None and s is not None][-5:]
    if len(pairs) < 3:
        return None
    below = [c.label for c, s in pairs if c.value < s.value]
    c, s = pairs[-1]
    src = statement_source(st, pairs[0][0].label, c.label)
    if len(below) >= k_need:
        f = _fact("standalone_vs_consolidated.below", {"k": len(below), "n": len(pairs), "end": c.label, "cons": c.value, "stand": s.value}, src)
    else:
        f = _fact("standalone_vs_consolidated.gap", {"cons": c.value, "end": c.label, "stand": s.value}, src)
    return Result(_fv("consolidated_below_standalone", len(below), "count", f"{len(pairs)} years to {c.label}", c.end, st.source),
                  Period(label=c.label, end=c.end), [f])


def _c_exceptional(rule, model, **_):
    k_need, n_of = rule["threshold"]["quarters_of"]
    rf = getattr(model, "results_filed", None)
    if rf is not None and rf.state == "ok" and rf.exceptional_of:
        basis = model.statements.basis
        qs = sorted([q for q in rf.quarters if q.months == 3 and q.basis == basis], key=lambda q: q.period_end)[-rf.exceptional_of:]
        hit = [q.label for q in qs if (q.lines.get("exceptional") is not None and q.lines["exceptional"].value not in (None, 0))]
        if qs and len(hit) == rf.exceptional_quarters:
            last = qs[-1]
            src = FlagSource(kind="results", ref=(last.source_ref.ref if last.source_ref else ""), title=f"Results filed in XBRL, {qs[0].label} "
                             f"to {last.label}", filed_at=_day(last.filed) or last.period_end, hash=(last.source_ref.hash if last.source_ref else ""))
            if len(hit) >= k_need:
                f = _fact("exceptional_recurring.recurring", {"k": len(hit), "n": len(qs), "end": last.label, "quarters": hit}, src)
            else:
                f = _fact("exceptional_recurring.count", {"k": len(hit), "n": len(qs), "end": last.label}, src)
            return Result(_fv("exceptional_quarters", len(hit), "count", f"{len(qs)} quarters to {last.label}", last.period_end, last.source_ref),
                          Period(label=last.label, end=last.period_end), [f])
    qs = [q for q in model.quarterly.quarters if q.period_end and model.quarterly.months == 3][-n_of:]          # (a rule of quarters: ov r32)
    if len(qs) < 4 or all(q.exceptional is None for q in qs):
        return None
    hit = [q.label for q in qs if q.exceptional not in (None, 0)]
    src = model.quarterly.source
    fs = FlagSource(kind="quarters", ref=(f"{src.ref}@{qs[0].label}:{qs[-1].label}" if src and src.ref else ""),
                    title=f"Quarterly results, {qs[0].label} to {qs[-1].label}", filed_at=(src.as_of if src else None), hash=(src.hash if src else ""))
    if len(hit) >= k_need:
        f = _fact("exceptional_recurring.recurring", {"k": len(hit), "n": len(qs), "end": qs[-1].label, "quarters": hit}, fs)
    else:
        f = _fact("exceptional_recurring.count", {"k": len(hit), "n": len(qs), "end": qs[-1].label}, fs)
    return Result(_fv("exceptional_quarters", len(hit), "count", f"{len(qs)} quarters to {qs[-1].label}", qs[-1].period_end, src),
                  Period(label=qs[-1].label, end=qs[-1].period_end), [f])


def _hold_label(q) -> str:
    from ...theme_engine.docs import fmt
    return fmt.month(q.period_end)


def _shp_source(model: CompanyModel, q) -> FlagSource:
    h = model.header
    return FlagSource(kind="shareholding", ref=f"shareholding:{h.region}:{h.symbol}@{q.period_end}",
                      title=f"Shareholding pattern filed with the exchange, quarter to {_hold_label(q)}", filed_at=q.period_end)


def _pledge_rows(model: CompanyModel) -> list[tuple[str, str, float, FlagSource]]:
    """(period end, label, pledge %, source) of the quarters read for pledges, oldest first: builder A's PledgeQuarter rows (state "ok",
    with the filing's link), else the holding quarters' pledge_pct (the stored shareholding pattern)."""
    h = model.header
    rows = [(q.period_end, q.label or _hold_label(q), float(q.pledge_pct),
             FlagSource(kind="shareholding", ref=q.url or f"shareholding:{h.region}:{h.symbol}@{q.period_end}",
                        title=f"Shareholding pattern filed with the exchange, quarter to {q.label or _hold_label(q)}", filed_at=_day(q.filed) or q.period_end))
            for q in getattr(model.ownership, "pledge", []) or [] if q.state == "ok" and q.pledge_pct is not None and q.period_end]
    if rows:
        return sorted(rows, key=lambda r: r[0])
    return [(q.period_end, _hold_label(q), float(q.pledge_pct), _shp_source(model, q)) for q in model.ownership.quarters
            if q.period_end and q.pledge_pct is not None]


def _c_pledge(rule, model, since: str, **_):
    th = rule["threshold"]
    if getattr(model.ownership, "pledge_state", "") == "not_filed":
        return None
    rows = _pledge_rows(model)
    facts, measure, cmp_v, cmp_e, per = [], None, None, None, None
    if rows:
        end, lab, pct, src = rows[-1]
        q_back = th["quarters"]
        before = rows[-(q_back + 1)] if len(rows) > q_back else None          # four quarters before the latest
        rise = (pct - before[2]) if before is not None else None
        high = pct >= th["pledged_pct"] or (rise is not None and rise >= th["rise_pts"])
        level = (rule.get("absolute") or {}).get("level_pct")
        if level is not None and pct >= level:          # the owner's fixed level: stands out with no family figure
            facts.append(_fact("pledge.extreme" if before is not None else "pledge.extreme_one",
                               {"pct": pct, "end": lab, "level": float(level), "before": before[2] if before is not None else None}, src))
        elif before is not None:
            facts.append(_fact("pledge.high" if high else "pledge.level", {"pct": pct, "end": lab, "before": before[2]}, src))
        else:
            facts.append(_fact("pledge.high_one" if high else "pledge.level_one", {"pct": pct, "end": lab}, src))
        measure = _fv("pledge_pct", pct, "%", lab, end, SourceRef(kind="shareholding", ref=src.ref))
        cmp_v, cmp_e, per = pct, end, Period(label=lab, end=end)
    for t in model.ownership.trades:
        if t.side == "invoked" and t.date >= since:
            facts.append(_fact("pledge.invoked_trade", {"who": t.who or "a promoter", "date": t.date},
                               FlagSource(kind="filing", ref=t.url, title=f"Disclosure of {t.who or 'a promoter'}'s encumbrance", filed_at=t.filed or t.date)))
    for e in _events(model, ["pledge"], since)[:6]:
        tid = "pledge.invoked" if INVOKED.search(e.text or "") or INVOKED.search(e.label or "") else "pledge.filed"
        facts.append(_fact(tid, {"date": e.date, "title": e.text or e.label}, event_source(e)))
    if not facts:
        return None
    if per is None:
        d = max(f.source.filed_at or "" for f in facts)
        per = Period(label=d, end=d)
    return Result(measure, per, facts, compare_value=cmp_v, compare_end=cmp_e)


def _c_promoter(rule, model, since: str, today: str, **_):
    th = rule["threshold"]
    qs = [q for q in model.ownership.quarters if q.period_end and q.promoter is not None]
    if len(qs) < 2:
        return None
    last = qs[-1]
    first = qs[-(th["quarters"] + 1)] if len(qs) > th["quarters"] else qs[0]
    chg = round(last.promoter - first.promoter, 2)
    fell = chg <= -th["stake_drop_pts"]
    facts = [_fact("promoter_selling.fell" if fell else "promoter_selling.moved", {"from_pct": first.promoter, "start": _hold_label(first),
                                                                                    "to_pct": last.promoter, "end": _hold_label(last)},
                   _shp_source(model, last))]
    year_ago = _years_back(today, 1)
    sold = [t for t in model.ownership.trades if t.side == "sold" and "promoter" in (t.category or "").lower() and t.date >= year_ago
            and t.value is not None and (t.mode or "market") == "market"]
    if sold:
        facts.append(_fact("promoter_selling.sold", {"value": round(sum(t.value for t in sold), 2), "end": today},
                           FlagSource(kind="filing", ref=sold[0].url, title="Insider-trading and takeover disclosures of the promoter group",
                                      filed_at=max(t.filed or t.date for t in sold))))
    return Result(_fv("promoter_stake_change_8q", chg, "pts", f"{_hold_label(first)} to {_hold_label(last)}", last.period_end,
                      SourceRef(kind="shareholding", ref=facts[0].source.ref)), Period(label=_hold_label(last), end=last.period_end), facts,
                  compare_value=chg, compare_end=last.period_end)


def _said_of_change(model: CompanyModel, url: str, d: str) -> CompanySaid | None:
    for c in model.management.changes:
        if c.reason_quote and ((url and c.url == url) or c.date == d):
            return CompanySaid(quote=c.reason_quote, source=SourceRef(kind="filing", ref=c.url, as_of=c.date))
    return None


def _c_auditor(rule, model, since: str, today: str, **_):
    th = rule["threshold"]
    evs = _events(model, th["categories"], since)
    facts = [_fact("auditor_change.filed", {"date": e.date, "title": e.text or e.label}, event_source(e)) for e in evs[:6]]
    seen = {f.source.ref for f in facts}
    for c in model.management.changes:
        if c.role == "auditor" and c.kind == "resigned" and c.date >= since and c.url not in seen:
            facts.append(_fact("auditor_change.resigned", {"role": "auditor", "date": c.date},
                               FlagSource(kind="filing", ref=c.url, title=c.subject or "Auditor's resignation filed with the exchange", filed_at=c.date)))
    said = next((s_ for s_ in (_said_of_change(model, f.source.ref, f.source.filed_at or "") for f in facts) if s_), None)
    rf = getattr(model, "results_filed", None)
    for a in (rf.audit if rf is not None else []):
        d = _day(a.filed) or a.period_end
        if a.opinion == "modified" and d >= since:
            src = _src_ref(a.source_ref, f"Results filed for the year to {a.label}, with the statement on the audit opinion", d, "results")
            facts.append(_fact("auditor_change.modified", {"end": a.label, "kind_words": a.kind if a.kind in W.LABELS["opinion"] else "",
                                                           "date": d}, src))
            if said is None and a.quote and a.source_ref is not None:
                said = CompanySaid(quote=a.quote, source=a.source_ref)
    if not facts:
        facts = _window_facts("auditor_change", model, [], "", since, today)
        if not facts:
            return None
    return Result(None, Period(label=facts[0].source.filed_at or today, end=facts[0].source.filed_at or today), facts, company_said=said)


def _c_exits(rule, model, since: str, today: str, **_):
    th = rule["threshold"]
    roles = set(th["roles"])
    exits = []                                         # (date, url, role, move, title)
    unnamed = []
    seen = set()
    for c in model.management.changes:
        if c.role in roles and c.kind in ("resigned", "term_ended") and c.date >= since:
            exits.append((c.date, c.url, c.role, c.kind, getattr(c, "subject", "") or ""))
            seen.add((c.date, c.url))
    from ..figures.business import KINDS, ROLES
    for e in _events(model, th["categories"], since):
        k = (e.date, e.source.ref if e.source else "")
        if k in seen or any(x[0] == e.date and x[1] and x[1] == k[1] for x in exits):
            continue
        words = f"{e.text or ''} {e.label or ''}"
        role = next((r for r, rx in ROLES if rx.search(words)), None)
        move = next((m for m, rx in KINDS if rx.search(words)), None)
        seen.add(k)
        if role not in roles or move not in ("resigned", "term_ended"):
            unnamed.append(e)                          # an exit that names no such role (a "Director/KMP/SMP" form): listed, not counted
            continue
        exits.append((e.date, k[1], role, move, e.text or e.label))
    exits.sort(key=lambda x: x[0], reverse=True)
    if not exits and model.events_coverage is None and not model.events:
        return None
    src_all = FlagSource(kind="filings", ref=f"announcements:{model.header.region}:{model.header.symbol}",
                         title="The company's stored announcements and red-flag filings", filed_at=today)
    more = [_fact("management_exits.changed" if model.header.region == "US" else "management_exits.unnamed", {"date": e.date, "title": e.text or e.label}, event_source(e)) for e in unnamed[:4]]
    if not exits:
        cov = getattr(model, "changes_coverage", None)
        start = max(since, cov.since) if cov is not None and _day(cov.since) else window_since(model, since, today)
        return Result(None, Period(label=today, end=today), [_fact("management_exits.none", {"since": start, "until": today}, src_all)] + more)
    k = len(exits)
    first_d = min(x[0] for x in exits)
    lead_src = FlagSource(kind="filing", ref=exits[0][1], title="Exits filed with the exchange", filed_at=exits[0][0])
    if k >= th["exits"]:
        facts = [_fact("management_exits.exits", {"k": k, "since": first_d, "until": exits[0][0]}, lead_src)]
    else:
        facts = [_fact("management_exits.few", {"k": k, "date": exits[0][0]}, lead_src)]
    said = None
    for d, url, role, move, title in exits[:6]:
        if role not in W.LABELS["role"]:
            facts.append(_fact("management_exits.filed", {"date": d, "title": title}, FlagSource(kind="filing", ref=url, title=title, filed_at=d)))
        elif title:
            facts.append(_fact("management_exits.change_filed", {"role": role, "move": move, "date": d, "title": title},
                               FlagSource(kind="filing", ref=url, title=title, filed_at=d)))
        else:
            facts.append(_fact("management_exits.change", {"role": role, "move": move, "date": d},
                               FlagSource(kind="filing", ref=url, title=f"{W.LABELS['role'].get(role, role)} {W.LABELS['move'].get(move, move)}",
                                          filed_at=d)))
        said = said or _said_of_change(model, url, d)
    facts += more
    return Result(_fv("management_exits_3y", k, "count", f"{first_d} to {exits[0][0]}", exits[0][0], None), Period(label=exits[0][0], end=exits[0][0]),
                  facts, company_said=said)


def _rating_fact(r) -> tuple[str, dict] | None:
    neg_watch = (r.watch or "").lower() == "negative"
    neg_outlook = "negative" in (r.outlook or "").lower()
    if r.action == "downgrade":
        if not r.rating:
            return "rating_action.downgrade_bare", {"agency": r.agency, "date": r.date}
        if r.previous:
            return ("rating_action.downgrade_from" if r.instrument else "rating_action.downgrade_any_from",
                    {"agency": r.agency, "instrument": r.instrument or None, "previous": r.previous, "rating": r.rating or None, "date": r.date})
        return ("rating_action.downgrade" if r.instrument else "rating_action.downgrade_any",
                {"agency": r.agency, "instrument": r.instrument or None, "rating": r.rating or None, "date": r.date})
    if r.action == "not_cooperating":
        if r.rating:
            return "rating_action.not_cooperating_rated", {"agency": r.agency, "rating": r.rating, "date": r.date}
        return "rating_action.not_cooperating", {"agency": r.agency, "date": r.date}
    if r.action == "withdrawn":
        return "rating_action.withdrawn", {"agency": r.agency, "date": r.date}
    if (r.action == "watch" or neg_watch) and r.rating and (neg_watch or r.action == "watch"):
        return "rating_action.watch", {"agency": r.agency, "rating": r.rating, "date": r.date}
    if neg_outlook and r.rating and r.action in ("reaffirm", "assigned"):
        return "rating_action.outlook", {"agency": r.agency, "rating": r.rating, "date": r.date}
    return None


def _c_rating(rule, model, since: str, today: str, **_):
    th = rule["threshold"]
    facts, said = [], None
    for r in sorted(model.ratings, key=lambda r: r.date, reverse=True):
        if r.date < since:
            continue
        got = _rating_fact(r)
        if got is None or not r.agency:
            continue
        tid, slots = got
        facts.append(_fact(tid, slots, _src_ref(r.source_ref, r.subject or f"{r.agency}: rating action on the company", r.date)))
        q = r.rationale_quote or (r.quote if len(r.quote or "") >= SAID_MIN else "")       # the filing's own sentence, not a bare subject
        if q and said is None and r.source_ref is not None:
            said = CompanySaid(quote=q, source=r.source_ref)
    refs = {f.source.ref for f in facts}
    for e in _events(model, th["categories"], since)[:6]:
        if e.source and e.source.ref in refs:
            continue
        facts.append(_fact("rating_action.filed", {"date": e.date, "title": e.text or e.label}, event_source(e)))
    cov = getattr(model, "ratings_coverage", None)
    if cov is not None:
        for nr in cov.not_read[:3]:                    # a rating filing whose action is not stored: listed with its link, never guessed
            if _day(nr.date) and nr.date >= since and nr.url not in refs:
                facts.append(_fact("rating_action.unread", {"date": nr.date, "title": nr.subject or "Credit rating"},
                                   FlagSource(kind="filing", ref=nr.url, title=nr.subject or "Credit rating", filed_at=nr.date)))
    if not any(W.fired(f.text_template_id) for f in facts):
        if cov is not None and cov.state == "not_filed" and model.header.region == "IN":
            facts.insert(0, _fact("rating_action.none", {"since": max(since, cov.since or since), "until": cov.until or today},
                                  FlagSource(kind="ratings", ref=f"ratings:{model.header.region}:{model.header.symbol}",
                                             title="The rating filings stored", filed_at=cov.until or today)))
        elif cov is None and not model.ratings:
            facts = _window_facts("rating_action", model, [], "", since, today) + facts
        elif not facts:
            return None                                # the rating filings are not read: no claim either way
    if not facts:
        return None
    facts = facts[:8]
    d = facts[0].source.filed_at or today
    return Result(None, Period(label=d, end=d), facts, company_said=said)


def _c_event(rule, model, since: str, today: str, **_):
    th = rule["threshold"]
    evs = _events(model, th["categories"], since)
    rid = rule["id"]
    if evs:
        facts = [_fact(f"{rid}.insolvency" if (rid == "default" and e.category == "insolvency") else f"{rid}.filed",
                       {"date": e.date, "title": e.text or e.label}, event_source(e)) for e in evs[:6]]
    else:
        facts = _window_facts(rid, model, [], "", since, today)
        if not facts:
            return None
    d = facts[0].source.filed_at or today
    return Result(None, Period(label=d, end=d), facts)


def _c_kpi(rule, model, **_):
    th = rule["threshold"]
    k = next((k for k in model.lens.kpis if k.id == th["kpi"]), None)
    if k is None:
        return None
    pts = sorted({fv.period.end: fv for fv in list(k.history) + list(k.values) if fv.usable() and _day(fv.period.end)}.values(),
                 key=lambda fv: fv.period.end)                  # one point a period end
    if len(pts) < 2:
        return None
    a, b = pts[0], pts[-1]
    chg = round(float(b.value) - float(a.value), 4)
    bad = chg >= th["by"] if th["move"] == "rise" else chg <= -th["by"]
    kind = UNIT_KIND.get(k.unit, "num") if k.unit != "% chg" else "chg"
    src = FlagSource(kind="lens", ref=(b.source.ref or f"lens:{model.header.symbol}:{k.id}"), title=f"{k.name or k.id}, as filed, {a.period.label} to "
                     f"{b.period.label}", filed_at=b.source.as_of or b.period.end, hash=b.source.hash)
    from ...theme_engine.docs import fmt
    la, lb = fmt.month(a.period.end), fmt.month(b.period.end)          # labelled by their period ends (X3)
    f = _fact("kpi.moved_far" if bad else "kpi.moved", {"name": rule["name"], "a": float(a.value), "start": la, "b": float(b.value), "end": lb,
                                                         "kind": kind}, src)
    unit = "pts" if k.unit == "%" else k.unit
    return Result(_fv(f"kpi_change:{k.id}", chg, unit, f"{la} to {lb}", b.period.end, b.source), Period(label=lb, end=b.period.end), [f],
                  compare_value=chg, compare_end=b.period.end)


PCT_IN = re.compile(r"(\d{1,3}(?:\.\d+)?)\s?(?:%|per ?cent)", re.I)
WHO = re.compile(r"\b(customer|client|government|top (?:five|ten|5|10)|largest)\b", re.I)


def _c_concentration(rule, model, **_):
    v2 = _c_concentration_annual(rule, model)          # cdeck5b: the annual report's stated shares, when read, beside the documents'
    v1 = _c_concentration_v1(rule, model)
    if v2 is None:
        return v1
    if v1 is not None:
        v2.facts.extend(v1.facts)
        if v1.measure is not None and (v2.measure is None or float(v1.measure.value) > float(v2.measure.value)):
            v2.measure, v2.period = v1.measure, v1.period
    return v2


def _c_concentration_v1(rule, model):
    best = None
    for q in model.business.customers:
        words = q.quote or ""
        if not WHO.search(words):
            continue
        for m in PCT_IN.finditer(words):
            v = float(m.group(1))
            if v <= 100 and (best is None or v > best[0]):
                best = (v, q)
    if best is None:
        return None
    v, q = best
    if v < rule["threshold"]["share"]:
        return None
    sr = q.source_ref
    src = _src_ref(sr, "The company's own documents", sr.as_of if sr else None, "document")
    return Result(_fv("concentration_stated", v, "%", sr.as_of if sr else "", sr.as_of if sr else None, sr), Period(label=(sr.as_of if sr else "") or "",
                  end=sr.as_of if sr else None), [_fact("concentration.stated", {"quote": q.quote}, src)])


# positives
def _c_upgrade(rule, model, since: str, **_):
    ups = [r for r in model.ratings if r.action == "upgrade" and r.date >= since]
    if not ups:
        return None
    facts = [_fact("rating_upgrade.upgrade", {"agency": r.agency, "rating": r.rating or None, "date": r.date},
                   _src_ref(r.source_ref, f"{r.agency}: rating action on the company", r.date)) for r in sorted(ups, key=lambda r: r.date, reverse=True)[:4]]
    return Result(None, Period(label=facts[0].source.filed_at, end=facts[0].source.filed_at), facts)


def _c_debt(rule, model, ms, **_):
    m = ms.get("debt_change_3y")
    th = rule["threshold"]
    if m is None:
        return None
    d = m.detail
    if not (m.value <= -th["fall_pct"] and d.get("start_nw") and d["from_amt"] >= d["start_nw"] * th["start_share_of_net_worth"] / 100):
        return None
    st = model.statements
    f = _fact("debt_repaid.fell", {"from_amt": d["from_amt"], "start": m.start, "to_amt": d["to_amt"], "end": m.end}, statement_source(st, m.start, m.end))
    return Result(_fv("debt_change_3y", m.value, "%", f"{m.start} to {m.end}", m.end_date, st.source, st.basis), Period(label=m.end, end=m.end_date), [f])


def _c_buying(rule, model, today: str, **_):
    year_ago = _years_back(today, 1)
    rows = [t for t in model.ownership.trades if "promoter" in (t.category or "").lower() and t.date >= year_ago and t.value is not None
            and (t.mode or "market") == "market" and t.side in ("bought", "sold")]
    bought = round(sum(t.value for t in rows if t.side == "bought"), 2)
    sold = round(sum(t.value for t in rows if t.side == "sold"), 2)
    if bought <= 0 or bought <= sold:
        return None
    first = next(t for t in rows if t.side == "bought")
    f = _fact("promoter_buying.bought", {"bought": bought, "end": today, "sold": sold},
              FlagSource(kind="filing", ref=first.url, title="Insider-trading and takeover disclosures of the promoter group",
                         filed_at=max(t.filed or t.date for t in rows)))
    return Result(None, Period(label=today, end=today), [f])


def _c_words(rule, model, since: str, **_):
    th = rule["threshold"]
    rx = re.compile(th["words"], re.I)
    nx = re.compile(th["not_words"], re.I) if th.get("not_words") else None
    hits = [e for e in model.events if e.date and e.date >= since and e.category not in ("results", "agm", "board", "concall", "presentation")
            and rx.search(e.text or "") and not (nx and nx.search(e.text or ""))]
    if not hits:
        return None
    hits.sort(key=lambda e: e.date, reverse=True)
    facts = [_fact(f"{rule['id']}.filed", {"date": e.date, "title": e.text}, event_source(e)) for e in hits[:4]]
    return Result(None, Period(label=hits[0].date, end=hits[0].date), facts)


def _rpt_of(model: CompanyModel) -> dict | None:
    """Builder A's related-party half-years (CompanyModel.related_party, figures/rpt.py) in this module's half-year shape: the total
    against the half-year's revenue, and what was given to the promoter group against the latest net worth."""
    rp = getattr(model, "related_party", None)
    if rp is None or rp.state != "ok" or not rp.periods:
        return None
    nw = series(model.statements, "net_worth")
    nw_last = next((p.value for p in reversed(nw) if p is not None), None)

    def v(fv):
        return float(fv.value) if fv is not None and fv.usable() else None
    return {"halves": [{"label": p.label, "end": p.period_end, "total": v(p.total), "sales": v(p.revenue),
                        "loans": v(p.given_promoter_group), "net_worth": nw_last,
                        "url": (p.source_ref.ref if p.source_ref else ""), "filed": p.filed} for p in rp.periods]}


def _c_rpt(rule, model, extra: dict, **_):
    """Related-party transactions (Reg 23(9) XBRL, builder A's figures/rpt.py). Until the model carries them, `extra["rpt"]`:
    {"halves": [{"label", "end", "total", "sales", "loans", "net_worth", "url", "filed"}], oldest first} (amounts in the model's unit)."""
    rpt = _rpt_of(model) or (extra or {}).get("rpt")
    hs = [h for h in (rpt or {}).get("halves") or [] if isinstance(h, dict) and _day(h.get("end"))]
    if not hs:
        return None
    hs.sort(key=lambda h: h["end"])
    last = hs[-1]
    src = FlagSource(kind="filing", ref=str(last.get("url") or ""), title=f"Related-party transactions filed for the half-year to {last.get('label')}",
                     filed_at=_day(last.get("filed")) or last["end"])
    th = rule["threshold"]
    if rule["id"] == "rpt_growth":
        if not last.get("total") or not last.get("sales"):
            return None
        share = round(last["total"] / last["sales"] * 100, 2)
        faster = 0
        for a, b in zip(hs, hs[1:]):
            if all(x.get(k) for x in (a, b) for k in ("total", "sales")) and b["total"] / a["total"] > b["sales"] / a["sales"]:
                faster += 1
        n = len(hs) - 1
        if faster >= th["halves"]:
            f = _fact("rpt_growth.grew", {"share": share, "end": last["label"], "k": faster, "n": n}, src)
        elif share >= th["share_of_sales"]:
            f = _fact("rpt_growth.high", {"share": share, "end": last["label"]}, src)
        else:
            f = _fact("rpt_growth.share", {"share": share, "end": last["label"]}, src)
        return Result(_fv("rpt_share_of_sales", share, "%", last["label"], last["end"], SourceRef(kind="filing", ref=src.ref)),
                      Period(label=last["label"], end=last["end"]), [f], compare_value=share, compare_end=last["end"])
    if not last.get("loans") or not last.get("net_worth"):
        return None
    share = round(last["loans"] / last["net_worth"] * 100, 2)
    level = (rule.get("absolute") or {}).get("level_pct")
    if level is not None and share >= level:            # the owner's fixed level: stands out with no family figure
        f = _fact("rpt_loans.extreme", {"amount": last["loans"], "end": last["label"], "share": share, "level": float(level)}, src)
        return Result(_fv("rpt_loans_share_of_net_worth", share, "%", last["label"], last["end"], SourceRef(kind="filing", ref=src.ref)),
                      Period(label=last["label"], end=last["end"]), [f], compare_value=share, compare_end=last["end"])
    f = _fact("rpt_loans.high" if share >= th["share_of_net_worth"] else "rpt_loans.share", {"amount": last["loans"], "end": last["label"],
                                                                                            "share": share}, src)
    return Result(_fv("rpt_loans_share_of_net_worth", share, "%", last["label"], last["end"], SourceRef(kind="filing", ref=src.ref)),
                  Period(label=last["label"], end=last["end"]), [f], compare_value=share, compare_end=last["end"])


# ---------- v2: the annual report (cdeck5b, plan 5.1 and 11 phase 5: flags/annual/extract.py's facts on CompanyModel.annual_report) ----------
def annual_of(model: CompanyModel):
    """The model's annual report read (CompanyModel.annual_report), or None: with none, every v2 check is not run and cwip_stuck and
    concentration keep their v1 behaviour."""
    ar = getattr(model, "annual_report", None)
    return ar if ar is not None and _day(ar.year_end) and _day(ar.filed_at) else None


def section_read(ar, section: str) -> bool:
    return any(s.section == section and s.state == "read" for s in ar.sections)


def _ar_facts(ar, check: str, kinds: tuple[str, ...] | None = None) -> list:
    return [f for f in ar.facts if f.check == check and (kinds is None or f.kind in kinds)]


def annual_source(ar, page: int) -> FlagSource:
    """An annual report's fact's source: the report's link, title and filing date, and the page its quote stands on (X1: a v2 fact needs
    its page)."""
    return FlagSource(kind="annual_report", ref=ar.url, title=ar.title or f"Annual report for the year to {ar.year_label}", filed_at=_day(ar.filed_at),
                      page=int(page), hash=ar.hash)


def _ar_fact(tid: str, slots: dict, ar, f) -> FlagFact:
    """An annual report's fact: its template's slots, and its quote kept beside them (printed as the report's own words, never ours)."""
    return _fact(tid, {**slots, "quote": f.quote}, annual_source(ar, f.page))


def _ar_ref(ar) -> SourceRef:
    return SourceRef(kind="annual_report", ref=ar.url, as_of=_day(ar.filed_at), hash=ar.hash)


def _year_value(st: Statements, line: str, year_end: str, basis: str) -> tuple[float, str] | None:
    """A statement line's value in the annual report's year on the fact's own basis (the model's lines, or its standalone ones), or None
    (the basis not said, or not stored)."""
    if not basis:
        return None
    if basis == st.basis:
        xs = series(st, line)
    elif basis == "standalone" and st.standalone:
        xs = series(st, line, standalone=True)
    else:
        return None
    for p in xs:
        if p is not None and p.end and p.end[:7] == year_end[:7]:
            return p.value, p.label
    return None


def annual_measures(ar, st: Statements) -> dict[str, Measure]:
    """The compared measures the annual report gives (the company's, and through model/baselines.py each family company's, so both are
    measured alike, X4): contingent_share_of_net_worth, capitalised_share_of_borrowing_costs and cwip_over_3y_share. Pure."""
    out: dict[str, Measure] = {}
    if ar is None:
        return out
    ye, lab = ar.year_end, ar.year_label
    tot = next(iter(_ar_facts(ar, "contingent_liabilities", ("total",))), None)
    if tot is not None and tot.value is not None:
        nw = _year_value(st, "net_worth", ye, tot.basis)
        if nw is not None and nw[0] > 0:
            out["contingent_share_of_net_worth"] = Measure(_r(tot.value / nw[0] * 100), "%", lab, lab, ye,
                                                           {"amount": tot.value, "net_worth": nw[0], "page": tot.page, "basis": tot.basis})
    cap = next(iter(_ar_facts(ar, "capitalised_costs", ("capitalised",))), None)
    if cap is not None and cap.value is not None and cap.value > 0:
        fin = next(iter(_ar_facts(ar, "capitalised_costs", ("finance_costs",))), None)
        exp, from_st = (fin.value, False) if fin is not None and fin.value is not None and fin.basis == cap.basis else (None, False)
        if exp is None:
            got = _year_value(st, "interest", ye, cap.basis)
            exp, from_st = (got[0], True) if got is not None else (None, False)
        if exp is not None and exp >= 0:
            out["capitalised_share_of_borrowing_costs"] = Measure(_r(cap.value / (cap.value + exp) * 100), "%", lab, lab, ye,
                                                                  {"cap": cap.value, "exp": exp, "page": cap.page, "from_statements": from_st,
                                                                   "fin_page": fin.page if fin is not None and not from_st else None})
    tot_c = _ar_facts(ar, "cwip_stuck", ("cwip_total",))
    over = _ar_facts(ar, "cwip_stuck", ("cwip_over_3y",))
    if tot_c and over:
        t = next((x for x in tot_c if x.page == over[0].page), tot_c[0])
        o = over[0]
        if t.value and t.value > 0 and o.value is not None and o.value <= t.value:
            out["cwip_over_3y_share"] = Measure(_r(o.value / t.value * 100), "%", lab, lab, ye, {"over": o.value, "total": t.value, "page": o.page})
    return out


AUDITOR_ORDER = ("modified", "going_concern", "emphasis", "caro_default", "caro_dues", "caro_loans", "kam")
AUDITOR_MOST = {"caro_dues": 3, "kam": 3}


def _c_auditor_remarks(rule, model, **_):
    ar = annual_of(model)
    if ar is None or not section_read(ar, "auditor"):
        return None
    got = _ar_facts(ar, "auditor_remarks")
    facts = []
    for kind in AUDITOR_ORDER:
        xs = [f for f in got if f.kind == kind]
        if kind == "caro_dues":
            xs = sorted(xs, key=lambda f: -(f.value or 0))
        for f in xs[:AUDITOR_MOST.get(kind, 2)]:
            slots = {"end": ar.year_label, "page": f.page, "quote": f.quote}
            if kind == "caro_dues":
                slots["amount"] = f.value
            facts.append(_ar_fact(f"auditor_remarks.{kind}", slots, ar, f))
    if not any(W.fired(x.text_template_id) for x in facts):
        pages = next((s.pages for s in ar.sections if s.section == "auditor"), [])
        if pages:
            facts.insert(0, _fact("auditor_remarks.read", {"end": ar.year_label, "page": min(pages)}, annual_source(ar, min(pages))))
    if not facts:
        return None
    return Result(None, Period(label=ar.year_label, end=ar.year_end), facts)


def _c_contingent(rule, model, **_):
    ar = annual_of(model)
    if ar is None or not section_read(ar, "contingent"):
        return None
    st = model.statements
    m = annual_measures(ar, st).get("contingent_share_of_net_worth")
    tot = next(iter(_ar_facts(ar, "contingent_liabilities", ("total",))), None)
    facts = []
    if tot is None:                                    # no total stated: its parts are listed, never added up into one
        pass
    elif m is not None:
        high = m.value >= rule["threshold"]["share_of_net_worth"]
        facts.append(_ar_fact("contingent_liabilities.high" if high else "contingent_liabilities.share",
                              {"amount": tot.value, "end": ar.year_label, "share": m.value, "page": tot.page}, ar, tot))
    else:
        facts.append(_ar_fact("contingent_liabilities.amount", {"amount": tot.value, "end": ar.year_label, "page": tot.page}, ar, tot))
    for g in _ar_facts(ar, "contingent_liabilities", ("guarantees",))[:1]:
        facts.append(_ar_fact("contingent_liabilities.guarantees", {"amount": g.value, "end": ar.year_label, "page": g.page}, ar, g))
    for d in sorted(_ar_facts(ar, "contingent_liabilities", ("dispute",)), key=lambda f: -(f.value or 0))[:3]:
        facts.append(_ar_fact("contingent_liabilities.dispute", {"amount": d.value, "page": d.page}, ar, d))
    if not facts:
        return None
    if m is None:
        return Result(None, Period(label=ar.year_label, end=ar.year_end), facts)
    return Result(_fv("contingent_share_of_net_worth", m.value, "%", ar.year_label, ar.year_end, _ar_ref(ar), tot.basis or st.basis),
                  Period(label=ar.year_label, end=ar.year_end), facts, compare_value=m.value, compare_end=ar.year_end)


def _c_capitalised(rule, model, **_):
    ar = annual_of(model)
    if ar is None or not section_read(ar, "capex"):
        return None
    cap = next(iter(_ar_facts(ar, "capitalised_costs", ("capitalised",))), None)
    if cap is None or not cap.value:
        return None
    st = model.statements
    m = annual_measures(ar, st).get("capitalised_share_of_borrowing_costs")
    if m is None:
        return Result(None, Period(label=ar.year_label, end=ar.year_end),
                      [_ar_fact("capitalised_costs.amount", {"cap": cap.value, "end": ar.year_label, "page": cap.page}, ar, cap)])
    d = m.detail
    high = m.value >= rule["threshold"]["share"]
    facts = [_ar_fact("capitalised_costs.high" if high else "capitalised_costs.share",
                      {"cap": d["cap"], "end": ar.year_label, "page": cap.page, "exp": d["exp"], "share": m.value}, ar, cap)]
    if d.get("from_statements"):
        facts.append(_fact("capitalised_costs.expensed", {"exp": d["exp"], "end": ar.year_label}, statement_source(st, ar.year_label, ar.year_label)))
    elif d.get("fin_page"):
        fin = next(iter(_ar_facts(ar, "capitalised_costs", ("finance_costs",))))
        facts.append(_ar_fact("capitalised_costs.finance", {"exp": d["exp"], "end": ar.year_label, "page": fin.page}, ar, fin))
    return Result(_fv("capitalised_share_of_borrowing_costs", m.value, "%", ar.year_label, ar.year_end, _ar_ref(ar), cap.basis or st.basis),
                  Period(label=ar.year_label, end=ar.year_end), facts, compare_value=m.value, compare_end=ar.year_end)


def _c_cwip_aged(rule, model, ms):
    """cwip_stuck v2: the share of capital work in progress open for more than three years in the annual report's ageing schedule; the
    statements' share of fixed assets is listed beside it, never fired (the exact schedule replaces the proxy)."""
    ar = annual_of(model)
    if ar is None or not section_read(ar, "capex"):
        return None
    m = annual_measures(ar, model.statements).get("cwip_over_3y_share")
    if m is None:
        return None
    d = m.detail
    aged = m.value >= rule["threshold"]["over_3y_share"]
    o = _ar_facts(ar, "cwip_stuck", ("cwip_over_3y",))[0]
    facts = [_ar_fact("cwip_stuck.aged" if aged else "cwip_stuck.ageing", {"over": d["over"], "total": d["total"], "end": ar.year_label,
                                                                            "share": m.value, "page": d["page"]}, ar, o)]
    v1 = ms.get("cwip_share")
    st = model.statements
    if v1 is not None:
        facts.append(_fact("cwip_stuck.share", {"share": v1.value, "end": v1.end}, statement_source(st, v1.end, v1.end)))
    return Result(_fv("cwip_over_3y_share", m.value, "%", ar.year_label, ar.year_end, _ar_ref(ar)), Period(label=ar.year_label, end=ar.year_end),
                  facts, compare_value=m.value, compare_end=ar.year_end, compare_key="cwip_over_3y_share")


def _c_concentration_annual(rule, model):
    ar = annual_of(model)
    if ar is None or not section_read(ar, "concentration"):
        return None
    xs = sorted(_ar_facts(ar, "concentration"), key=lambda f: (f.kind == "segment", -(f.value or 0)))
    if not xs:
        return None
    th = rule["threshold"]["share"]
    facts = []
    for f in xs[:3]:
        fired_ = f.kind in ("customer", "government") and (f.value or 0) >= th
        facts.append(_ar_fact("concentration.annual" if fired_ else "concentration.annual_listed", {"end": ar.year_label, "page": f.page}, ar, f))
    top = next((f for f in xs if f.kind in ("customer", "government")), None)
    if top is None:
        return Result(None, Period(label=ar.year_label, end=ar.year_end), facts)
    return Result(_fv("concentration_stated", top.value, "%", ar.year_label, ar.year_end, _ar_ref(ar)), Period(label=ar.year_label, end=ar.year_end), facts)


CHECKS = {
    "cfo_to_profit": _c_cfo,
    "receivable_days_vs_sales": lambda *a, **k: _c_days(*a, line="receivable", **k),
    "inventory_days_vs_sales": lambda *a, **k: _c_days(*a, line="inventory", **k),
    "receivable_days_rise": lambda *a, **k: _c_days(*a, line="receivable", **k),
    "inventory_days_rise": lambda *a, **k: _c_days(*a, line="inventory", **k),
    "rpt_growth": _c_rpt, "rpt_loans": _c_rpt,
    "pledge": _c_pledge, "promoter_selling": _c_promoter, "dilution": _c_dilution, "cwip_stuck": _c_cwip,
    "other_income_share": _c_other_income, "exceptional_recurring": _c_exceptional, "standalone_vs_consolidated": _c_standalone,
    "tax_rate": _c_tax, "auditor_change": _c_auditor, "management_exits": _c_exits, "rating_action": _c_rating,
    "default": _c_event, "regulator_action": _c_event,
    "gnpa_rise": _c_kpi, "credit_cost_rise": _c_kpi, "stage2_rise": _c_kpi, "solvency_fall": _c_kpi, "persistency_fall": _c_kpi,
    "sbc_share_rise": _c_kpi, "concentration": _c_concentration,
    "auditor_remarks": _c_auditor_remarks, "contingent_liabilities": _c_contingent, "capitalised_costs": _c_capitalised,
    "rating_upgrade": _c_upgrade, "debt_repaid": _c_debt, "promoter_buying": _c_buying, "capacity_commissioned": _c_words,
    "approvals": _c_words,
}


def applies(rule: dict, model: CompanyModel) -> bool:
    """Whether a check runs for this company: its market, and its family's lens block (flags_skip; an "extra" check only in flags_extra)."""
    if model.header.region and model.header.region not in rule.get("markets", ["IN", "US"]):
        return False
    skip, extra = set(model.lens.flags_skip or []), set(model.lens.flags_extra or [])
    if not skip and not extra:
        try:
            from ...theme_engine.lens import library
            blk = library.company_block(model.header.family or model.lens.family, model.header.region) or {}
            skip, extra = set(blk.get("flags_skip") or []), set(blk.get("flags_extra") or [])
        except Exception:
            pass
    if rule["id"] in skip:
        return False
    if (model.header.family or model.lens.family) in set(rule.get("skip_families") or []):     # cdeck5b: lenders' and insurers'
        return False
    if rule.get("scope") == "extra" and rule["id"] not in extra:
        return False
    return True


def _lender(model: CompanyModel) -> bool:
    from .. import family as F
    return F.is_lender(model.header.family or model.lens.family)


def measures_of(model: CompanyModel) -> dict[str, Measure]:
    return statement_measures(model.statements, model.ratios, _lender(model))


def check(rule: dict, model: CompanyModel, extra: dict | None = None, today: str | None = None,
          ms: dict[str, Measure] | None = None) -> Result | None:
    """One check's result on the model (None: not run, its inputs are not stored)."""
    today = today or today_of(model)
    since = _years_back(today, int(load().get("look_back_years") or 3))
    fn = CHECKS.get(rule["id"])
    if fn is None:
        return None
    ms = ms if ms is not None else measures_of(model)
    return fn(rule, model, ms=ms, since=since, today=today, extra=extra or {})


# ---------- standing against the family ----------
def baseline_of(baselines: dict | None, region: str, family: str, measure: str) -> dict | None:
    fams = ((baselines or {}).get("families") or {}) if isinstance(baselines, dict) else {}
    got = ((fams.get(family) or {}).get("measures") or {}).get(measure)
    return got if isinstance(got, dict) else None


def _days_apart(a: str | None, b: str | None) -> int | None:
    if not (_day(a) and _day(b)):
        return None
    return abs((date.fromisoformat(_day(a)) - date.fromisoformat(_day(b))).days)


def standing(value: float | None, end: str | None, base: dict | None, family: str, min_n: int) -> tuple[str, IndustryStanding | None]:
    """(standing, industry) of a compared value against the family's baseline (X4: n of min_n or more, the same period basis)."""
    if value is None or not base:
        return "no_comparison", None
    n = int(base.get("n") or 0)
    apart = _days_apart(end, base.get("end"))
    if n < min_n or apart is None or apart > SAME_BASIS_DAYS or None in (base.get("median"), base.get("p10"), base.get("p90")):
        return "no_comparison", None
    ind = IndustryStanding(family=family, median=base["median"], p10=base["p10"], p90=base["p90"], n=n,
                           scope=f"family:{family}/{base.get('measure') or ''}/{base.get('end_label') or base.get('end')}/{base.get('source') or 'page'}")
    if value > base["p90"]:
        return "beyond_p90", ind
    if value < base["p10"]:
        return "below_p10", ind
    if value > base["median"]:
        return "above_median", ind
    return "within_range", ind


def in_tail(standing_: str, bad: str | None) -> bool:
    if bad == "high":
        return standing_ == "beyond_p90"
    if bad == "low":
        return standing_ == "below_p10"
    if bad == "both":
        return standing_ in ("beyond_p90", "below_p10")
    return False


def fired(flag: Flag) -> bool:
    return any(W.fired(f.text_template_id) for f in flag.facts)


def event_fired(flag: Flag) -> bool:
    """A fired fact that is a filed event (a dated filing: a pledge invoked, a preferential issue)."""
    return any(W.fired(f.text_template_id) and "date" in W.TEMPLATES[f.text_template_id][1] for f in flag.facts)


def absolute_fired(flag: Flag) -> bool:
    """A fact at or above the rule's fixed level (rules.json "absolute", the owner's: no family figure needed)."""
    return any(f.text_template_id in W.ABSOLUTE for f in flag.facts)


def stands_out(flag: Flag, rule: dict | None = None) -> bool:
    """Headlined (plan 5.3 step 2): see the module's note."""
    rule = rule or by_id().get(flag.id) or {}
    if flag.state != "shown" or not fired(flag):
        return False
    kind = rule.get("kind")
    if kind in ("event", "own", "positive"):
        return True
    return (in_tail(flag.standing, rule.get("bad")) or (bool(rule.get("event_also")) and event_fired(flag))
            or (bool(rule.get("absolute")) and absolute_fired(flag)))


def latest_fact(flag: Flag) -> str | None:
    ds = [d for f in flag.facts for d in (_day(f.source.filed_at), _day(f.slots.get("date")) if isinstance(f.slots.get("date"), str) else None) if d]
    ds += [_day(flag.period.end)] if _day(flag.period.end) else []
    return max(ds) if ds else None


def make_flag(rule: dict, res: Result, model: CompanyModel, baselines: dict | None, today: str) -> Flag:
    cfg = load()
    family = model.header.family or model.lens.family
    key = res.compare_key or rule.get("compare")
    base = baseline_of(baselines, model.header.region, family, key or "") if key else None
    st, ind = standing(res.compare_value, res.compare_end, base, family, int(cfg.get("baseline_min_n") or 8))
    one, other = W.READINGS[rule["id"]]
    latest = None
    f = Flag(id=rule["id"], group=rule["group"], direction="positive" if rule["kind"] == "positive" else "check", period=res.period,
             measure=res.measure, facts=res.facts, industry=ind, standing=st,
             rule=FlagRule(id=rule["id"], version=int(rule.get("version") or 1), threshold_text=rule.get("threshold_text") or ""),
             readings=Readings(one=one, other=other), company_said=res.company_said, state="shown")
    latest = latest_fact(f)
    hist_cut = _years_back(today, int(cfg.get("history_years") or 3))
    if latest and latest < hist_cut:
        f = f.model_copy(update={"state": "history"})
    return f.model_copy(update={"first_seen": latest, "last_seen": latest})


def evaluate(model: CompanyModel, baselines: dict | None = None, extra: dict | None = None, today: str | None = None) -> list[Flag]:
    """Every check run on the company, in rules.json's order (positives included): not held yet (see `apply`)."""
    today = today or today_of(model)
    ms = measures_of(model)
    out = []
    for rule in load()["rules"]:
        if not applies(rule, model):
            continue
        try:
            res = check(rule, model, extra, today, ms)
        except Exception as e:                       # a check that cannot be worked out is not run, never a failed build
            print("company flags: check not run:", model.header.symbol, rule["id"], type(e).__name__, str(e)[:100])
            continue
        if res is None or not res.facts:
            continue
        out.append(make_flag(rule, res, model, baselines, today))
    return out


@dataclass
class Applied:
    model: CompanyModel
    held: list[Flag]
    run: int


def apply(model: CompanyModel, baselines: dict | None = None, holds: dict | None = None, extra: dict | None = None,
          today: str | None = None) -> Applied:
    """The model with its checks (model.flags: every check run and printable, shown or history; model.positives: the positives that
    fired), and the held ones (gate X failed, or held by the owner: `holds` {flag id: reason}), never in the model (X9)."""
    from ..gates import flags as GX
    today = today or today_of(model)
    flags = evaluate(model, baselines, extra, today)
    shown, positives, held = [], [], []
    for f in flags:
        why = (holds or {}).get(f.id)
        if why:
            held.append(f.model_copy(update={"state": "held", "held_why": f"held by the owner: {why}"}))
            continue
        bad = [x for x in GX.check_flag(f, model, extra=extra, today=today, baselines=baselines) if x.severity == "P0"]
        if bad:
            held.append(f.model_copy(update={"state": "held", "held_why": "; ".join(f"{x.code} {x.message}" for x in bad)[:300]}))
            continue
        if f.direction == "positive":
            positives.append(f)
        else:
            shown.append(f)
    h = dict(model.header.input_hashes or {})
    from ...theme_engine import hashing
    h["flags"] = hashing.content_hash({"rules": _load_text(), "templates": sorted(W.TEMPLATES), "baselines": _fam_base(baselines, model),
                                       "holds": sorted((holds or {}).items()), "extra": extra or {}})
    m = model.model_copy(update={"flags": shown, "positives": positives, "header": model.header.model_copy(update={"input_hashes": h})})
    return Applied(m, held, len(flags))


def _fam_base(baselines: dict | None, model: CompanyModel) -> dict:
    fam = model.header.family or model.lens.family
    return ((baselines or {}).get("families") or {}).get(fam) or {} if isinstance(baselines, dict) else {}


SEVERITY = ("default", "rating_action", "pledge", "auditor_change", "auditor_remarks", "regulator_action", "management_exits", "dilution", "promoter_selling",
            "rpt_loans", "rpt_growth", "contingent_liabilities", "standalone_vs_consolidated", "exceptional_recurring", "concentration",
            "capitalised_costs")


def headlined(model: CompanyModel, most: int | None = None) -> list[Flag]:
    """The checks that stand out, most telling first: filed events in SEVERITY's order (a default, a rating action, a pledge invoked, an
    auditor leaving, ...), then the company against itself, then the family's far tail; at most rules.json's headline_most."""
    most = most or int(load().get("headline_most") or 5)
    rules = by_id()
    out = [f for f in model.flags if stands_out(f, rules.get(f.id))]
    kinds = {"event": 0, "own": 1, "measure": 2}

    def key(f):
        k = 0 if event_fired(f) else kinds.get(rules.get(f.id, {}).get("kind"), 3)
        return (k, SEVERITY.index(f.id) if f.id in SEVERITY else len(SEVERITY), f.id)
    out.sort(key=key)
    return out[:most]


def standouts(model: CompanyModel) -> list[Flag]:
    rules = by_id()
    return [f for f in model.flags if stands_out(f, rules.get(f.id))]
