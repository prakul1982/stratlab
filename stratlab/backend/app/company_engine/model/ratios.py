"""C: every ratio and growth rate of one company, worked out once (company plan 3.3 "Ratios", gate K4).

This module is the only writer of a ratio or a growth rate in the company engine, as theme_engine/model/aggregates.py is of an aggregate:
the figures stage (a quarter's change on the year, the seasonality strip) and the model call the helpers here, and gate K4 works every
ratio out again from the statements with `compute` and requires the same answer. No renderer and no section works a ratio out.

The rules, each said in the figure's flags so a reader sees how it was made:
- Growth over 3, 5 and 10 years is compounded between the latest year and the year that many columns before it, the columns counted as
  they stand (deepdive._cagr's rule: a blank year is a gap, never a shorter window). It is "unavailable" when the statements hold too few
  years, "not_meaningful" when either end is a loss or nil or the base is tiny (deepdive.tiny_base: the latest figure 20 times the base or
  more at 100% a year or faster, and for a profit a base under 3% of that year's sales), and "not_comparable" when either end is a part
  year (K3) or the window spans a demerger or merger (K10).
- A year's ratio is "n.a." where it does not apply (a lender's EBITDA margin, debt to equity, debt to EBITDA, interest cover, cash
  conversion and capex: theme_engine figures/rows.NOT_FOR_LENDERS and the plan's K7), "unavailable" when an input is not stated, and
  "not_meaningful" on a nil or negative denominator. Never a zero for a missing figure.
- Ratios the source states and the company engine never re-derives (ROCE and working-capital days from the Ratios table, the tax rate,
  the dividend payout, a lender's return on assets) are passed through as stated, flagged so.
- Values are rounded to 4 decimal places so two builds of the same statements are byte-identical (the leak test)."""
from __future__ import annotations

from datetime import date

from ...theme_engine.contracts import FigureValue, Period, SourceRef
from ..contracts import CompanyQuarter, Ratios, Seasonality, Statements

ROUND = 4
CAGR_YEARS = (3, 5, 10)
CUMULATIVE_YEARS = (5, 10)
LENDER_NA = ("ebitda_margin", "operating_margin", "debt_equity", "debt_ebitda", "interest_cover", "cfo_to_profit", "cfo_to_profit_5y", "cfo_to_profit_10y",
             "capex_to_dep", "fcf_margin", "roce", "cwip_share")

UNITS = {"sales_cagr_3y": "%", "sales_cagr_5y": "%", "sales_cagr_10y": "%", "profit_cagr_3y": "%", "profit_cagr_5y": "%",
         "profit_cagr_10y": "%", "ebitda_margin": "%", "operating_margin": "%", "net_margin": "%", "roe": "%", "roce": "%", "roa": "%", "cfo_to_profit": "%",
         "cfo_to_profit_5y": "%", "cfo_to_profit_10y": "%", "capex_to_dep": "x", "fcf_margin": "%", "debt_equity": "x", "debt_ebitda": "x",
         "interest_cover": "x", "cwip_share": "%", "other_income_share_of_pbt": "%", "effective_tax": "%", "share_count_growth_5y": "%",
         "dividend_payout": "%"}
HOW = {
    "ebitda_margin": "worked out: EBITDA over sales",
    "operating_margin": "worked out: the filed operating income (after depreciation) over sales",
    "net_margin": "worked out: net profit over sales",
    "roe": "worked out: the shareholders' profit over the average of the year's and the year before's net worth (the year's own in the first year)",
    "roce": "as the source's Ratios table states it",
    "roa": "as the stored page states it (a lender's return on assets)",
    "cfo_to_profit": "worked out: cash from operations over net profit",
    "cfo_to_profit_5y": "worked out: the last 5 years' cash from operations over their net profit, added up; none with a loss in the years",
    "cfo_to_profit_10y": "worked out: the last 10 years' cash from operations over their net profit, added up; none with a loss in the years",
    "capex_to_dep": "worked out: capex over depreciation",
    "fcf_margin": "worked out: free cash flow (cash from operations less capex) over sales",
    "debt_equity": "worked out: borrowings over net worth at the year's end",
    "debt_ebitda": "worked out: borrowings at the year's end over the year's EBITDA",
    "interest_cover": "worked out: profit before tax and interest over interest",
    "cwip_share": "worked out: capital work in progress over fixed assets",
    "other_income_share_of_pbt": "worked out: other income over profit before tax",
    "effective_tax": "as the source states the tax rate",
    "dividend_payout": "as the source states the dividend payout",
    "share_count_growth_5y": "worked out: the yearly growth of the share count (net profit over EPS) over 5 years",
}


def r(x: float | None) -> float | None:
    """The one rounding every ratio gets (ROUND places; -0.0 as 0.0)."""
    if x is None:
        return None
    v = round(float(x), ROUND)
    return 0.0 if v == 0 else v


# ---------- the arithmetic (pure, hand-checked in tests/company_engine/test_cdeck1a_ratios.py) ----------
def cagr(new: float | None, old: float | None, years: int) -> float | None:
    """Yearly compound growth from `old` to `new` over `years` years, in %; None when either is missing, nil or negative."""
    if new is None or old is None or old <= 0 or new <= 0 or years <= 0:
        return None
    return r(((new / old) ** (1 / years) - 1) * 100)


def ratio(a: float | None, b: float | None, scale: float = 100.0) -> float | None:
    """a over b (times `scale`); None when either is missing or b is nil."""
    if a is None or b is None or b == 0:
        return None
    return r(a / b * scale)


def yoy(now: float | None, before: float | None) -> float | None:
    """The change on the same period a year before, in %; None when the base is missing, nil or negative (a change from a loss is not a
    growth rate)."""
    if now is None or before is None or before <= 0:
        return None
    return r((now / before - 1) * 100)


def year_apart(older: Period, newer: Period) -> bool:
    """Release 265: whether two columns are twelve months each and a year apart: a change between any others is no year's growth (year_ends.apart, by
    the day each ends on)."""
    from ... import year_ends
    return older.months in (None, 12) and newer.months in (None, 12) and year_ends.apart(older.end, newer.end)


def yearly(xs: list[FigureValue], leave: set[str] | None = None) -> list[tuple[float | None, FigureValue]]:
    """Each year's change on the year before it with the later year's figure, oldest first; None where the two aren't a year apart (year_apart), one isn't
    usable or is a year growth leaves out (`leave`: Statements.not_comparable)."""
    out = []
    for a, b in zip(xs, xs[1:]):
        sound = a.usable() and b.usable() and year_apart(a.period, b.period) and not {a.period.label, b.period.label} & (leave or set())
        out.append((yoy(b.value, a.value) if sound else None, b))
    return out


def no_change(now: float | None, before: float | None, stated: float | None = None) -> bool:
    """ov r35 (Avidbank: revenue "$30 m, +60,640.0% on a year before", of a quarter of $0.05 m): whether the change on the period before says nothing
    (n.m.): both are held and the one before is a loss or nil, or the change is beyond the ±1,000% at which the public pages stop
    (stock_pages.NOT_MEANINGFUL). `stated`: the source's own change, where the period before isn't held."""
    from ... import stock_pages
    if before is not None and before <= 0:
        return now is not None
    v = stated if stated is not None else yoy(now, before)
    return v is not None and abs(v) > stock_pages.NOT_MEANINGFUL


def tiny_base(vals: list, years: int, sales: list | None = None) -> bool:
    """deepdive.tiny_base's rule on the window ending at the last value (called, not copied, where the app has it)."""
    from ... import deepdive
    return deepdive.tiny_base(list(vals), years, list(sales) if sales is not None else None) is not None


# ---------- one figure ----------
def _src(st: Statements, rid: str, inputs: str) -> SourceRef:
    s = st.source
    return SourceRef(kind="ratios", ref=f"ratios:{rid}:{inputs}", hash=s.hash if s else "", as_of=s.as_of if s else None)


def _fv(rid: str, value, period: Period, st: Statements, inputs: str, state: str = "ok", why: str = "") -> FigureValue:
    flags = [HOW[rid]] if rid in HOW else []
    if why:
        flags.append(why)
    if state != "ok":
        value = None
    elif value is None:
        state = "unavailable"
        flags.append("an input is not stated for the period")
    return FigureValue(key=rid, value=r(value) if value is not None else None, unit=UNITS.get(rid, ""), period=period, state=state,
                       flags=flags, basis=st.basis, source=_src(st, rid, inputs))


def _vals(st: Statements, line: str) -> list[float | None]:
    """A statement line's usable values in year order (None where the year's figure is not usable)."""
    fvs = st.lines.get(line) or []
    out = [fv.value if fv.usable() else None for fv in fvs]
    return out + [None] * (len(st.years) - len(out))


def _ends(st: Statements) -> list[str]:
    return [y.end or "" for y in st.years]


def _nc(st: Statements) -> set[str]:
    return {n.year for n in st.not_comparable}


def _span_period(st: Statements, i_old: int, i_new: int) -> Period:
    a, b = st.years[i_old], st.years[i_new]
    months = 12 * (i_new - i_old)
    return Period(label=f"{a.label} to {b.label}", end=b.end, months=months)


SHARE_JUMP = 15.0          # deep206deck: a year's share count up this much (%) on the year before is new shares issued (a merger, a large issue)


def share_jumps(st: Statements) -> list[str]:
    """deep206deck (HDFC Bank's book value "+22.8% a year over five years" holds the July 2023 merger, paid in new shares): the years whose
    share count rose SHARE_JUMP% or more on the year before (the stored counts are adjusted for splits and bonuses), oldest first."""
    sh = _vals(st, "shares")
    return [st.years[i].label for i in range(1, len(sh)) if sh[i] and sh[i - 1] and sh[i - 1] > 0 and (sh[i] / sh[i - 1] - 1) * 100 >= SHARE_JUMP]


MOVED = 45                     # days beyond whole years between two year ends from which a rate over them isn't a yearly one (Release 263)


def growth(st: Statements, line: str, years: int, rid: str, breaks: list[str] | None = None, per_share: bool = False) -> FigureValue:
    """A line's compound growth over `years` years to the latest year (the rules in the module's note). `breaks`: ISO dates that break
    a series (a demerger or merger, K10). deep206deck: `per_share`, the line over the year's share count (book value or profit a share):
    unavailable where a count is not stated."""
    vals, n = _vals(st, line), len(st.years)
    if per_share:
        sh = _vals(st, "shares")
        vals = [v / c if v is not None and c else None for v, c in zip(vals, sh)]
    inputs = f"{line}{'/shares' if per_share else ''}:{years}y"
    if n <= years:
        per = Period(label=f"{years} years to {st.years[-1].label}" if n else f"{years} years", end=st.years[-1].end if n else None)
        return _fv(rid, None, per, st, inputs, "unavailable", f"{n} year{'s' if n != 1 else ''} stored: a {years}-year rate needs {years + 1}")
    i_new, i_old = n - 1, n - 1 - years
    per = _span_period(st, i_old, i_new)
    nc = _nc(st)
    if st.years[i_new].label in nc or st.years[i_old].label in nc:
        bad = st.years[i_new].label if st.years[i_new].label in nc else st.years[i_old].label
        return _fv(rid, None, per, st, inputs, "not_comparable", f"{bad} is not comparable (a part year or a demerger year): kept out of growth")
    ends = _ends(st)
    if ends[i_old] and ends[i_new] and round((date.fromisoformat(ends[i_new][:10]) - date.fromisoformat(ends[i_old][:10])).days / 365.25) != years:
        return _fv(rid, None, per, st, inputs, "unavailable", f"years between {st.years[i_old].label} and {st.years[i_new].label} are not stored")   # R217
    if ends[i_old] and ends[i_new] and abs((date.fromisoformat(ends[i_new][:10]) - date.fromisoformat(ends[i_old][:10])).days - 365.25 * years) > MOVED:
        return _fv(rid, None, per, st, inputs, "unavailable", f"the company moved its year end between {st.years[i_old].label} and {st.years[i_new].label}: not {years} whole years")
    for b in breaks or []:
        if ends[i_old] and ends[i_new] and ends[i_old] < b <= ends[i_new]:
            return _fv(rid, None, per, st, inputs, "not_comparable", f"the window spans the {b} demerger or merger: not one business")
    new, old = vals[i_new], vals[i_old]
    if new is None or old is None:
        return _fv(rid, None, per, st, inputs, "unavailable", "an end of the window is not stated")
    if new <= 0 or old <= 0:
        return _fv(rid, None, per, st, inputs, "not_meaningful", "a loss or nil at one end of the window")
    sales = _vals(st, "sales") if line == "profit" else None
    if tiny_base(vals, years, sales):
        return _fv(rid, None, per, st, inputs, "not_meaningful", "n.m.: grown from a tiny base, the rate says more about the base than the business")
    return _fv(rid, cagr(new, old, years), per, st, inputs)


def _year_period(st: Statements, i: int) -> Period:
    y = st.years[i]
    return Period(label=y.label, end=y.end, months=y.months)


def _per_year(st: Statements, rid: str, fn, lender: bool) -> list[FigureValue]:
    out = []
    for i in range(len(st.years)):
        per = _year_period(st, i)
        if lender and rid in LENDER_NA:
            out.append(_fv(rid, None, per, st, f"{rid}:{per.label}", "n.a.", "a lender: does not apply (K7)"))
            continue
        state, value, why = fn(i)
        out.append(_fv(rid, value, per, st, f"{rid}:{per.label}", state, why))
    return out


MARGIN_MAX = 100.0          # deep206deck: a net margin above this (profit larger than sales) is not meaningful
LOSS_MAX = 200.0            # ov252: a loss of more than twice the sales is none either; a smaller one (−150%) still says how much was lost on each sale
TIMES_PROFIT = 1000.0       # ov252 (Wolfspeed: "Cash from operations to net income −4,618.0%"; "Other income, share of profit 1,150.0%"): an amount of more than
#                             ten times the profit is no share of it, the profit is too small to measure by; one rule for every ratio over a year's profit


def no_margin(v) -> bool:
    """Whether a margin says nothing: a profit above the sales, or a loss of more than twice them (a company's own and its peers')."""
    return v is not None and (v > MARGIN_MAX or v < -LOSS_MAX)


def _div(a, b, scale=100.0, nm_if_not_positive=True, b_name="the denominator"):
    if a is None or b is None:
        return "unavailable", None, "an input is not stated for the year"
    if b == 0 or (nm_if_not_positive and b < 0):
        return "not_meaningful", None, f"n.m.: {b_name} is nil or negative"
    return "ok", ratio(a, b, scale), ""


def compute(st: Statements, lender: bool = False, breaks: list[str] | None = None, stated: dict | None = None) -> Ratios:
    """Every ratio of one company's statements (pure). `lender`: a bank, a lender or an insurer (K7). `breaks`: demerger or merger dates
    (K10). `stated`: ratios the stored page states and nothing here re-derives ({"roa": FigureValue}, a lender's return on assets)."""
    values: dict[str, FigureValue] = {}
    series: dict[str, list[FigureValue]] = {}
    n = len(st.years)
    if not n:
        return Ratios()
    for line, base in (("sales", "sales"), ("profit", "profit")):
        for y in CAGR_YEARS:
            values[f"{base}_cagr_{y}y"] = growth(st, line, y, f"{base}_cagr_{y}y", breaks)
    values["share_count_growth_5y"] = growth(st, "shares", 5, "share_count_growth_5y", breaks)

    S = {k: _vals(st, k) for k in ("sales", "ebitda", "profit", "net_worth", "borrowings", "interest", "pbt", "cfo", "capex", "dep", "fcf",
                                   "cwip", "fixed_assets", "other_income", "tax_pct", "dividend_payout", "roce", "profit_owners", "operating_income")}
    ends = _ends(st)

    def a_year_before(i):
        """Whether the column before is the year before (a table can skip years)."""
        if i <= 0 or not ends[i] or not ends[i - 1]:
            return i > 0
        return 300 <= (date.fromisoformat(ends[i][:10]) - date.fromisoformat(ends[i - 1][:10])).days <= 430

    def roe(i):
        if st.years[i].months not in (None, 12):
            return "not_comparable", None, f"{st.years[i].label} is a {st.years[i].months}-month year: no return on equity for it"
        # rel225: the one return on equity (screener.return_on_equity): the profit that belongs to the shareholders whose equity it is divided by
        profit = S["profit_owners"][i] if S["profit_owners"][i] is not None else S["profit"][i]
        base = [w for w in (S["net_worth"][i], S["net_worth"][i - 1] if a_year_before(i) else None) if w is not None]
        if profit is None or S["net_worth"][i] is None:
            return "unavailable", None, "an input is not stated for the year"
        if any(w <= 0 for w in base):
            return "not_meaningful", None, "n.m.: net worth is nil or negative"
        return "ok", ratio(profit, sum(base) / len(base)), ""

    def stated_line(k):
        return lambda i: ("ok", S[k][i], "") if S[k][i] is not None else ("unavailable", None, "not stated for the year")

    def effective_tax(i):
        # ov252 (InterGlobe Aviation: "Effective tax rate 22.0%" beside a loss before tax): tax on a loss is no share of a profit
        if S["pbt"][i] is not None and S["pbt"][i] <= 0:
            return "not_meaningful", None, "n.m.: a loss before tax"
        return stated_line("tax_pct")(i)

    def interest_cover(i):
        pbt, it = S["pbt"][i], S["interest"][i]
        if pbt is None or it is None:
            return "unavailable", None, "an input is not stated for the year"
        if it == 0:
            return "n.a.", None, "no interest paid in the year"
        return "ok", ratio(pbt + it, it, 1.0), ""

    def net_margin(i):
        # deep206deck (Bajaj Holdings' deck: "on a net margin of 873.2%"): a profit larger than the year's sales is mostly income that is
        # not sales (associates' profits, dividends, gains), so profit over sales measures nothing: n.m., never a margin over 100%
        got = _div(S["profit"][i], S["sales"][i], b_name="sales")
        if got[0] == "ok" and got[1] is not None and got[1] > MARGIN_MAX:
            return "not_meaningful", None, "n.m.: net profit is larger than sales (most of it is income other than sales)"
        return no_loss_beyond(got)

    def no_loss_beyond(got):
        # ov252 (AgomAb: "The EBITDA margin was −5,509.0%"): the two amounts are printed, not their ratio
        if got[0] == "ok" and got[1] is not None and got[1] < -LOSS_MAX:
            return "not_meaningful", None, "n.m.: the loss is more than twice the sales"
        return got

    def fcf_margin(i):
        f = S["fcf"][i]
        if f is None and S["cfo"][i] is not None and S["capex"][i] is not None:
            f = S["cfo"][i] - S["capex"][i]
        return no_loss_beyond(_div(f, S["sales"][i], b_name="sales"))

    def of_profit(got, what):
        if got[0] == "ok" and got[1] is not None and abs(got[1]) > TIMES_PROFIT:
            return "not_meaningful", None, f"n.m.: the profit is under a tenth of {what}"
        return got

    def cash_of_profit(i):
        return of_profit(_div(S["cfo"][i], S["profit"][i], b_name="net profit"), "the cash from operations")

    def other_of_profit(i):
        return of_profit(_div(S["other_income"][i], S["pbt"][i], b_name="profit before tax"), "the other income")

    makers = {
        "ebitda_margin": lambda i: no_loss_beyond(_div(S["ebitda"][i], S["sales"][i], b_name="sales")),
        "net_margin": net_margin,
        "roe": roe,
        "roce": stated_line("roce"),
        "cfo_to_profit": cash_of_profit,
        "capex_to_dep": lambda i: _div(S["capex"][i], S["dep"][i], 1.0, b_name="depreciation"),
        "fcf_margin": fcf_margin,
        "debt_equity": lambda i: _div(S["borrowings"][i], S["net_worth"][i], 1.0, b_name="net worth"),
        "debt_ebitda": lambda i: _div(S["borrowings"][i], S["ebitda"][i], 1.0, b_name="EBITDA"),
        "interest_cover": interest_cover,
        "cwip_share": lambda i: _div(S["cwip"][i], S["fixed_assets"][i], b_name="fixed assets"),
        "other_income_share_of_pbt": other_of_profit,
        "effective_tax": effective_tax,
        "dividend_payout": stated_line("dividend_payout"),
    }
    if any(v is not None for v in S["operating_income"]):          # rel225: only a company that files the line (a US one) has the ratio
        makers["operating_margin"] = lambda i: no_loss_beyond(_div(S["operating_income"][i], S["sales"][i], b_name="sales"))
    for rid, fn in makers.items():
        series[rid] = _per_year(st, rid, fn, lender)

    for y in CUMULATIVE_YEARS:
        rid = f"cfo_to_profit_{y}y"
        per = _span_period(st, max(0, n - y), n - 1)
        per = per.model_copy(update={"label": f"{y} years to {st.years[-1].label}", "months": 12 * y})
        if lender:
            values[rid] = _fv(rid, None, per, st, f"{rid}", "n.a.", "a lender: does not apply (K7)")
        elif n < y:
            values[rid] = _fv(rid, None, per, st, rid, "unavailable", f"{n} years stored: {y} needed")
        else:
            c, p = S["cfo"][n - y:], S["profit"][n - y:]
            if any(v is None for v in c + p):
                values[rid] = _fv(rid, None, per, st, rid, "unavailable", "a year's cash from operations or net profit is not stated")
            else:
                state, v, why = _div(sum(c), sum(p), b_name="the years' net profit")
                if state == "ok" and any(x < 0 for x in p):
                    # rel247 (IndiGo: "Cash from operations was 1,273.7% of net profit over five years"): two years' losses took off most of
                    # three years' profit, so the sum is small and the percentage says nothing; the two amounts are said instead (refs "sum:")
                    state, v, why = "not_meaningful", None, "a loss in one or more of the years: the two amounts are said instead"
                values[rid] = _fv(rid, v, per, st, rid, state, why)

    roa = (stated or {}).get("roa") if lender else None
    series["roa"] = [roa.model_copy(update={"key": "roa", "flags": [HOW["roa"], *[f for f in roa.flags if f != HOW["roa"]]]})] if roa else []
    return Ratios(values=dict(sorted(values.items())), series=dict(sorted(series.items())))


# ---------- quarters ----------
def _months_back(end: str, months: int) -> str | None:
    """The period end `months` before `end` (month ends)."""
    from calendar import monthrange
    try:
        d = date.fromisoformat(end)
    except (TypeError, ValueError):
        return None
    y, m = d.year, d.month - months
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, monthrange(y, m)[1]).isoformat()


def year_before(q: CompanyQuarter, quarters: list[CompanyQuarter]) -> CompanyQuarter | None:
    """The same quarter a year before, by its period end."""
    end = _months_back(q.period_end, 12) if q.period_end else None
    return next((x for x in quarters if x.period_end == end), None) if end else None


def quarter_changes(quarters: list[CompanyQuarter]) -> list[CompanyQuarter]:
    """Each quarter's sales and profit change on the same quarter a year before, matched by period end, never by position (R10C-003).
    A change the source states (the page's own `sales_yoy`) is kept when no year-before quarter is held."""
    by_end = {q.period_end: q for q in quarters if q.period_end}
    out = []
    for q in quarters:
        prev = by_end.get(_months_back(q.period_end, 12)) if q.period_end else None
        upd = {"profit_yoy": yoy(q.profit, prev.profit) if prev else None}
        if prev is not None:
            upd["sales_yoy"] = None if q.sales is not None and q.sales < 0 else yoy(q.sales, prev.sales)          # (data_rules.sales_change)
        out.append(q.model_copy(update=upd))
    return out


def seasonality(quarters: list[CompanyQuarter], fye_month: int = 3) -> Seasonality:
    """Each fiscal quarter's share of its year's sales (Q1 the quarter after the year-end month), averaged over the whole fiscal years
    the quarters cover (all four quarters held and positive). None when no whole year is held."""
    def fy(end: date) -> int:
        return end.year + (1 if end.month > fye_month else 0)

    def qn(end: date) -> int:
        return ((end.month - fye_month - 1) % 12) // 3 + 1
    years: dict[int, dict[int, float]] = {}
    for q in quarters:
        if not q.period_end or q.sales is None or q.state != "ok":
            continue
        d = date.fromisoformat(q.period_end)
        if (d.month - fye_month) % 3:
            continue                                     # not on the fiscal year's quarter ends
        years.setdefault(fy(d), {})[qn(d)] = q.sales
    whole = [v for v in years.values() if len(v) == 4 and all(x > 0 for x in v.values())]
    if not whole:
        return Seasonality()
    shares = {f"Q{i}": r(sum(v[i] / sum(v.values()) * 100 for v in whole) / len(whole)) for i in (1, 2, 3, 4)}
    return Seasonality(shares=shares, years=len(whole))
