"""depth210: the industry's own measures a company's stored figures already allow, worked out with the arithmetic said beside them.

Why: Maruti's industry page said "not stored yet" for revenue per vehicle and raw material share while its units, its revenue and its cost
lines were all filed. A measure is worked out here only from figures of one company, one basis and one period, each filed or stored:
- the results filings in XBRL (figures/results_xbrl: the quarter's lines, its cost lines, the half-year's balances and the expenses the
  company itemises by name): gross margin, raw material share, advertising and fuel shares, EBIT margin, days sales outstanding, net debt,
  cost to income, credit to deposits, yield on loans, cost of funds, spread, net interest margin; and, with the volume its documents state
  for the same quarter, a cement maker's realisation, cost, fuel and freight a tonne;
- the monthly or quarterly updates (biz_updates.row_of): a quarter's units from its three months, never from fewer, so an automaker's revenue
  and EBITDA a vehicle; the shares of exports and utility vehicles month by month; a developer's price a square foot (bookings over the area
  booked, one filing);
- the filed sector figures (sector_metrics): a bank's advances over its deposits at the same date;
- a US company's quarters out of the SEC's company facts (figures/us_lines): gross margin, advertising, net debt, days sales outstanding, and a
  bank's cost to income, loans to deposits, net interest income over assets, credit cost and growth.

Rules: a figure the company states comes first (one worked out fills a gap, or replaces one over STATED_DAYS older); a formula one of
whose parts is missing gives nothing; a result outside the measure's plausible range is not a figure (never printed); a rate over a
half-year is annualised and says so. A per-vehicle figure takes the standalone results (the monthly sales are the listed company's own), and
none is made for a company that also files tractors its vehicle total leaves out. `Work.words` and `Work.parts` are the sentence the page
prints, its figures by their ids (never a number in words). Pure: the inputs passed in only."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from ...data_rules import period_label
from ...theme_engine.contracts import CompanyFigures, FigureValue, Period, SourceRef
from ...theme_engine.figures import kpi_catalog as K
from ...theme_engine.figures import measures as M

CR = "₹ crore"


@dataclass
class Point:
    """One period's worked-out figure: its value, the sentence it is said in (`words` around `parts`, one more word than parts)."""
    value: float
    end: str
    months: int | None
    words: tuple[str, ...]
    parts: tuple[tuple[str, float, str], ...]            # (what it is, value, unit)
    source: SourceRef
    basis: str = "consolidated"


@dataclass
class Work:
    """A measure worked out: its periods, oldest first."""
    key: str
    unit: str
    points: list[Point] = field(default_factory=list)


def _label(iso: str, months: int | None = None) -> str:
    t = period_label(iso)
    return {3: f"Quarter to {t}", 6: f"Six months to {t}", 9: f"Nine months to {t}", 12: f"Year to {t}"}.get(months or 0, t)


# ---------- the results filings ----------
class Filing:
    """One stored results filing's figures by their short names, in ₹ crore: the quarter's lines and cost lines (`q`), the year to date's
    (`y`) and the balances at its end (`b`)."""

    def __init__(self, d: dict):
        self.d, self.end, self.basis = d, str(d["end"])[:10], str(d.get("basis") or "consolidated")
        self._q = {**(d.get("cost") or {}), **(d.get("q") or {})}
        self._y = {**(d.get("cost_ytd") or {}), **(d.get("ytd") or {})}
        self._b = d.get("balance") or {}
        s, e = d.get("ytd_start"), self.end
        self.ytd_months = max(1, round((date.fromisoformat(e) - date.fromisoformat(str(s)[:10])).days / 30.44)) if s else None
        self.source = SourceRef(kind="results_xbrl", ref=str(d.get("url") or ""), as_of=str(d.get("filed") or "")[:10] or None)

    def q(self, k: str) -> float | None:
        return _n(self._q.get(k))

    def y(self, k: str) -> float | None:
        return _n(self._y.get(k))

    def b(self, k: str) -> float | None:
        return _n(self._b.get(k))

    def year(self, k: str) -> float | None:
        """A line of the fiscal year ended with this quarter, where only the annual report states it (a US company's advertising)."""
        return _n((self.d.get("year") or {}).get(k))

    @property
    def money(self) -> str:
        return str(self.d.get("unit") or CR)

    def named(self, rx: str, not_rx: str = "") -> float | None:
        got = [x["v"] for x in self.d.get("named") or [] if isinstance(x, dict) and re.search(rx, str(x.get("name") or ""), re.I)
               and not (not_rx and re.search(not_rx, str(x.get("name") or ""), re.I)) and _n(x.get("v")) is not None]
        return float(got[0]) if len(got) == 1 else None


def _n(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def filings(inputs: dict) -> dict[str, dict[str, Filing]]:
    """{basis: {period end: Filing}} of the stored results filings that were read."""
    from . import results_xbrl
    piece = inputs.get("filed") if isinstance(inputs.get("filed"), dict) else None
    out: dict[str, dict[str, Filing]] = {}
    for d in results_xbrl.docs_of(piece):
        f = Filing(d)
        out.setdefault(f.basis, {})[f.end] = f
    return out


def _sum(*xs) -> float | None:
    return sum(xs) if all(x is not None for x in xs) else None


def _materials(f: Filing) -> float | None:
    a, b = f.q("materials"), f.q("purchases")
    if a is None and b is None:
        return None
    t = (a or 0.0) + (b or 0.0)
    return t + (f.q("stock_change") or 0.0) if t > 0 else None


def _ebitda(f: Filing) -> float | None:
    r, e = f.q("revenue"), f.q("expenses")
    return r - (e - (f.q("dep") or 0.0) - (f.q("finance_costs") or 0.0)) if r is not None and e is not None else None


def _pct(a, b, words, parts) -> tuple | None:
    return (a / b * 100, words, parts) if a is not None and b else None


def gross_margin(f: Filing):
    r, m = f.q("revenue"), _materials(f)
    return _pct(r - m, r, ("Revenue ", " less materials and goods bought ", ", over revenue"),
                (("Revenue", r, CR), ("Materials and goods bought", m, CR))) if r and m is not None else None


def rm_share(f: Filing):
    r, m = f.q("revenue"), _materials(f)
    return _pct(m, r, ("Materials and goods bought ", " over revenue ", ""),
                (("Materials and goods bought", m, CR), ("Revenue", r, CR))) if r and m is not None else None


def ad_share(f: Filing):
    r, a = f.q("revenue"), f.named(r"advertis|\bA ?& ?P\b")
    return _pct(a, r, ("Advertising and promotion ", " over revenue ", ""), (("Advertising and promotion", a, CR), ("Revenue", r, CR))) if r and a else None


def fuel_share(f: Filing):
    a, e = f.named(r"\bfuel\b"), f.q("expenses")
    run = e - (f.q("finance_costs") or 0.0) if e is not None else None
    return _pct(a, run, ("Fuel ", " over costs before interest ", ""), (("Fuel", a, CR), ("Costs before interest", run, CR))) if a and run else None


def ebit_margin(f: Filing):
    r, p, i, o = f.q("revenue"), f.q("pbt_before_exceptional"), f.q("finance_costs"), f.q("other_income")
    e = p + i - o if None not in (p, i, o) else None
    return _pct(e, r, ("Profit before interest, tax and other income ", " over revenue ", ""), (("Operating profit", e, CR), ("Revenue", r, CR))) \
        if r and e is not None else None


def dso(f: Filing):
    r, t = f.q("revenue"), f.b("receivables")
    return (t / (r * 4) * 365, ("Receivables ", " over a day of the quarter's revenue ", ""), (("Receivables", t, CR), ("Revenue", r, CR))) \
        if r and t else None


def _borrowed(f: Filing) -> float | None:
    if f.b("borrowings") is not None:                                     # a lender's balance sheet: every borrowing, deposits taken in
        return f.b("borrowings") + sum(f.b(k) or 0.0 for k in ("debt_securities", "subordinated", "deposits"))
    return _sum(f.b("borrowings_long"), f.b("borrowings_short"))


def net_debt(f: Filing):
    d, c = _borrowed(f), f.b("cash")
    if d is None or c is None:
        return None
    liquid = c + (f.b("bank_balances") or 0.0) + (f.b("current_investments") or 0.0)
    return d - liquid, ("Borrowings ", " less cash, bank balances and current investments ", " (leases left out)"), \
        (("Borrowings", d, CR), ("Cash and liquid investments", liquid, CR))


def bank_cost_income(f: Filing):
    o, ie, ix, oi = f.q("operating_expenses"), f.q("interest_earned"), f.q("interest_expended"), f.q("other_income")
    t = ie - ix + oi if None not in (ie, ix, oi) else None
    return _pct(o, t, ("Operating expenses ", " over net interest and other income ", ""), (("Operating expenses", o, CR), ("Net interest and other income", t, CR))) \
        if o and t else None


def nbfc_cost_income(f: Filing):
    e, i, m, t = f.q("expenses"), f.q("finance_costs"), f.q("impairment"), f.q("total_income")
    if None in (e, i, m, t) or not m:                                     # the loan losses must be told apart from the costs
        return None
    return _pct(e - i - m, t - i, ("Costs before interest and loan losses ", " over income less interest paid ", ""),
                (("Operating expenses", e - i - m, CR), ("Income less interest paid", t - i, CR))) if t - i > 0 else None


def firm_cost_income(f: Filing):
    e, i, t = f.q("expenses"), f.q("finance_costs") or 0.0, f.q("total_income")
    return _pct(e - i, t, ("Costs before interest ", " over income ", ""), (("Costs before interest", e - i, CR), ("Total income", t, CR))) if e and t else None


def cd_ratio(f: Filing):
    a, d = f.b("advances"), f.b("deposits")
    return _pct(a, d, ("Advances ", " over deposits ", ""), (("Advances", a, CR), ("Deposits", d, CR))) if a and d else None


# a rate over the average of two balances: the half-year's or the year's flow, annualised, over the opening and closing balance
def _rate(flow, stock, what: str, of: str):
    def fn(f: Filing, opening: Filing | None):
        x, n = flow(f), f.ytd_months
        if opening is None or n not in (6, 12) or x is None:
            return None
        a, b = stock(opening), stock(f)
        if not a or not b:
            return None
        return (x * 12 / n / ((a + b) / 2) * 100, (f"{what} ", f" over average {of} (opening ", ", closing ", "), annualised" if n == 6 else ")"),
                ((what, x, CR), ("Opening balance", a, CR), ("Closing balance", b, CR)))
    return fn


def _interest(f: Filing) -> float | None:
    return f.y("interest_earned")


def _paid(f: Filing) -> float | None:
    return f.y("finance_costs")


def _net_interest(f: Filing) -> float | None:
    a, b = _interest(f), _paid(f)
    return a - b if None not in (a, b) else None


yield_loans = _rate(_interest, lambda f: f.b("loans"), "Interest earned", "loans")
bank_yield = _rate(lambda f: f.y("interest_on_loans"), lambda f: f.b("advances"), "Interest on loans", "advances")
cost_of_funds = _rate(_paid, _borrowed, "Interest paid", "borrowings")
nim = _rate(_net_interest, lambda f: f.b("loans"), "Interest earned less interest paid", "loans")

# family -> (measure, formula over one filing, which results it reads): "main" the consolidated ones where filed, "own" the standalone ones
ONE = {
    "fmcg": (("gross_margin", gross_margin, "main"), ("ad_share", ad_share, "main")),
    "durables": (("gross_margin", gross_margin, "main"), ("ad_share", ad_share, "main")),
    "chemicals": (("gross_margin", gross_margin, "main"),), "pharma": (("gross_margin", gross_margin, "main"),),
    "semiconductors": (("gross_margin", gross_margin, "main"),), "medtech": (("gross_margin", gross_margin, "main"),),
    "autos": (("rm_share", rm_share, "own"),), "auto_components": (("rm_share", rm_share, "main"),),
    "airlines": (("fuel_share", fuel_share, "main"),),
    "it_services": (("ebit_margin", ebit_margin, "main"), ("dso", dso, "main")),
    "banks": (("cost_income", bank_cost_income, "own"), ("cd_ratio", cd_ratio, "own")),
    "nbfc": (("cost_income", nbfc_cost_income, "main"),),
    "asset_managers": (("cost_income", firm_cost_income, "main"),), "capital_markets": (("cost_income", firm_cost_income, "main"),),
}
# ---------- a US company's (figures/us_lines: the same record a quarter, in $ million) ----------
def us_gross_margin(f: Filing):
    r, c, g = f.q("revenue"), f.q("cost_of_sales"), f.q("gross_profit")
    if r and g is not None and (c is None or abs(r - c - g) <= 0.005 * r):
        return _pct(g, r, ("Gross profit ", " over revenue ", ""), (("Gross profit", g, f.money), ("Revenue", r, f.money)))
    return _pct(r - c, r, ("Revenue ", " less cost of sales ", ", over revenue"), (("Revenue", r, f.money), ("Cost of sales", c, f.money))) \
        if r and c is not None and g is None else None


def us_ad_share(f: Filing):
    a, r = f.year("advertising"), f.year("revenue")
    return _pct(a, r, ("The year's advertising ", " over its revenue ", ""), (("Advertising", a, f.money), ("Revenue", r, f.money))) if a and r else None


def us_net_debt(f: Filing):
    d, c = f.b("debt"), f.b("cash")
    if d is None or c is None:
        return None
    liquid = c + (f.b("current_investments") or 0.0)
    return d - liquid, ("Debt ", " less cash and short-term investments ", ""), (("Debt", d, f.money), ("Cash and short-term investments", liquid, f.money))


def us_dso(f: Filing):
    got = dso(f)
    return got and (got[0], got[1], tuple((n, v, f.money) for n, v, _u in got[2]))


def us_cost_income(f: Filing):
    o, n, i = f.q("nonint_expense"), f.q("net_interest"), f.q("other_income_bank")
    return _pct(o, n + i, ("Costs other than interest ", " over net interest and other income ", ""),
                (("Costs other than interest", o, f.money), ("Net interest and other income", n + i, f.money))) if o and None not in (n, i) and n + i > 0 else None


def us_cd_ratio(f: Filing):
    a, d = f.b("advances"), f.b("deposits")
    return _pct(a, d, ("Loans ", " over deposits ", ""), (("Loans", a, f.money), ("Deposits", d, f.money))) if a and d else None


def _quarter_rate(line: str, stock: str, what: str, of: str):
    """A quarter's flow, four times over, over the average of the balance at its two ends."""
    def fn(f: Filing, rows: dict[str, Filing]):
        was = _before(rows, f, 1)
        x, a, b = f.q(line), was.b(stock) if was else None, f.b(stock)
        if x is None or not a or not b:
            return None
        return x * 4 / ((a + b) / 2) * 100, (f"{what} ", f" over average {of} (opening ", ", closing ", "), annualised"), \
            ((what, x, f.money), ("Opening balance", a, f.money), ("Closing balance", b, f.money))
    return fn


def _on_year(read, what: str):
    """A line's or a balance's change on the same quarter a year before."""
    def fn(f: Filing, rows: dict[str, Filing]):
        was = _before(rows, f, 4)
        a, b = read(was) if was else None, read(f)
        if not a or a < 0 or b is None:
            return None
        return (b / a - 1) * 100, (f"{what} ", ", against ", " a year before"), ((what, b, f.money), ("A year before", a, f.money))
    return fn


def _before(rows: dict[str, Filing], f: Filing, n: int) -> Filing | None:
    """The filing `n` quarters before, by the calendar (fiscal quarter ends move a few days)."""
    e = date.fromisoformat(f.end)
    return next((g for k, g in rows.items() if abs((e - date.fromisoformat(k)).days - n * 91.3) <= 12), None)


US_ONE = {
    **{fam: (("gross_margin", us_gross_margin, 3),) for fam in ("durables", "chemicals", "pharma", "semiconductors", "medtech")},
    "fmcg": (("gross_margin", us_gross_margin, 3), ("ad_share", us_ad_share, 12)),
    "it_services": (("dso", us_dso, None),),
    "banks": (("cost_income", us_cost_income, 3), ("cd_ratio", us_cd_ratio, None)),
}
US_ROWS = {
    "banks": (("nii_assets", _quarter_rate("net_interest", "assets", "Net interest income", "assets"), 3),
              ("credit_cost", _quarter_rate("provision", "advances", "Provisions", "loans"), 3),
              ("nii_growth", _on_year(lambda f: f.q("net_interest"), "Net interest income"), 3),
              ("deposit_growth", _on_year(lambda f: f.b("deposits"), "Deposits"), None),
              ("advances_growth", _on_year(lambda f: f.b("advances"), "Loans"), None)),
    "insurance": (("premium_growth", _on_year(lambda f: f.q("premiums"), "Premiums earned"), 3),),
}


def from_sec(family: str, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    out: dict[str, Work] = {}
    rows = _basis(got, "main")
    for key, fn, months in US_ONE.get(family, ()) + ((("net_debt", us_net_debt, None),) if family in NET_DEBT else ()):
        for _end, f in sorted(rows.items()):
            _add(out, key, f, fn(f), months)
    for key, fn, months in US_ROWS.get(family, ()):
        for _end, f in sorted(rows.items()):
            _add(out, key, f, fn(f, rows), months)
    return out


NET_DEBT = tuple(K.BY_KEY["net_debt"].families)
AVERAGED = {"nbfc": (("yield_loans", yield_loans, "main"), ("cost_of_funds", cost_of_funds, "main"), ("nim", nim, "main")),
            "banks": (("yield_loans", bank_yield, "own"),)}


def _basis(got: dict[str, dict[str, Filing]], which: str) -> dict[str, Filing]:
    if which == "own":
        return got.get("standalone") or {}
    return got.get("consolidated") or got.get("standalone") or {}


def _opening(rows: dict[str, Filing], f: Filing) -> Filing | None:
    """The filing whose balances opened `f`'s year to date (the period end the day before it began)."""
    s = f.d.get("ytd_start")
    if not s:
        return None
    from datetime import timedelta
    return rows.get((date.fromisoformat(str(s)[:10]) - timedelta(days=1)).isoformat())


def _add(out: dict[str, Work], key: str, f: Filing, got, months: int | None) -> None:
    if got is None:
        return
    v, words, parts = got
    unit = K.BY_KEY[key].unit if key in K.BY_KEY else "%"
    out.setdefault(key, Work(key, f.money if unit == CR else unit)).points.append(
        Point(v, f.end, months, tuple(words), tuple(parts), f.source, f.basis))


def from_results(family: str, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    out: dict[str, Work] = {}
    table = ONE.get(family, ()) + ((("net_debt", net_debt, "main"),) if family in NET_DEBT else ())
    for key, fn, which in table:
        for _end, f in sorted(_basis(got, which).items()):
            _add(out, key, f, fn(f), None if key in ("net_debt", "cd_ratio", "dso") else 3)
    for key, fn, which in AVERAGED.get(family, ()):
        rows = _basis(got, which)
        for _end, f in sorted(rows.items()):
            _add(out, key, f, fn(f, _opening(rows, f)), f.ytd_months)
    y, c = out.get("yield_loans"), out.get("cost_of_funds")
    if family == "nbfc" and y and c:
        by = {p.end: p for p in c.points}
        pts = [Point(p.value - by[p.end].value, p.end, p.months, ("Yield on loans ", " less the cost of funds ", ""),
                     (("Yield on loans", p.value, "%"), ("Cost of funds", by[p.end].value, "%")), p.source, p.basis) for p in y.points if p.end in by]
        if pts:
            out["spread"] = Work("spread", "%", pts)
    return out


# ---------- a volume of the same quarter: a tonne ----------
def per_tonne(fig: CompanyFigures, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    """A cement maker's realisation, cost, fuel and freight a tonne: the quarter's filed lines over the sales volume its document states for
    the very same quarter."""
    vol = fig.ops.kpis.get("cem_volume")
    rows = _basis(got, "main")
    if vol is None or not vol.usable() or not vol.value or vol.period.months not in (3, None) or (vol.period.end or "") not in rows:
        return {}
    f, t = rows[vol.period.end], float(vol.value)
    cost = f.q("expenses")
    cost = cost - (f.q("dep") or 0.0) - (f.q("finance_costs") or 0.0) if cost is not None else None
    out: dict[str, Work] = {}
    for key, v, what in (("cem_realisation", f.q("revenue"), "Revenue"), ("cem_cost_t", cost, "Operating costs"),
                         ("fuel_t", f.named(r"\bfuel\b"), "Power and fuel"), ("freight_t", f.named(r"freight|forwarding|logistic"), "Freight")):
        if v:
            _add(out, key, f, (v * 1e7 / (t * 1e6), (f"{what} ", " over ", " million tonnes sold"), ((what, v, CR), ("Sales volume", t, "million"))), 3)
            out[key].unit = "₹ a tonne"
    return out


# ---------- the monthly and quarterly updates ----------
def _ym_end(ym: str) -> str:
    return M.month_end(int(ym[:4]), int(ym[5:7])).isoformat()


def quarter_sums(points: dict[str, float]) -> dict[str, float]:
    """{quarter end's month "YYYY-MM": the sum of its three months}, only for a quarter all of whose months are read."""
    out = {}
    for ym in points:
        y, m = int(ym[:4]), int(ym[5:7])
        if m % 3:
            continue
        months = [f"{y:04d}-{m - k:02d}" for k in (2, 1, 0)]
        if all(x in points for x in months):
            out[ym] = sum(points[x] for x in months)
    return out


def _points(x: dict | None) -> dict[str, float]:
    return {str(p.get("period"))[:7]: float(p["value"]) for p in (x or {}).get("points") or [] if _n(p.get("value")) is not None and p.get("period")}


def _src(x: dict) -> SourceRef:
    return SourceRef(kind="business_update", ref=str(x.get("url") or ""), as_of=str(x.get("filed") or "")[:10] or None)


def _joined(row: dict, x: dict) -> dict[str, float]:
    """A measure's points under every name segment the filings gave it ("Total Exports (2-WH + CV)" with four spellings of its segment):
    the measure's own first, then the same metric's in the same unit and span, one figure a month."""
    out = _points(x)
    for y in row.get("series") or []:
        if isinstance(y, dict) and y is not x and y.get("own") is not False and _same(y.get("metric"), x.get("metric")) \
                and str(y.get("unit")) == str(x.get("unit")) and y.get("span") == x.get("span"):
            for ym, v in _points(y).items():
                out.setdefault(ym, v)
    return out


def _same(a, b) -> bool:
    """One measure's name under two filings' wordings of it ("Total monthly sales", "Total sales")."""
    def plain(t):
        return " ".join(re.sub(r"\bmonthly\b", " ", str(t or "").lower()).split())
    return plain(a) == plain(b)


def _is_sales_row(row: dict | None) -> bool:
    from ...theme_engine.figures import sector_reads as SR
    return bool(row and SR._COUNT_UNIT.match(str(row.get("unit") or "units").strip()) and row.get("span") != "quarter"
                and not (SR._PRODUCTION.search(str(row.get("metric") or "")) and not SR._SALES.search(str(row.get("metric") or ""))))


def auto_shares(row: dict | None, fig: CompanyFigures) -> dict[str, Work]:
    """The exports' and utility vehicles' shares of the units month by month (the latest month's as sector_reads reads it: this gives its
    arithmetic and the earlier months', each month's two figures from the filings' own rows)."""
    if not _is_sales_row(row):
        return {}
    out: dict[str, Work] = {}
    series = [x for x in row.get("series") or [] if isinstance(x, dict) and x.get("own") is not False]
    head = next((x for x in series if _same(x.get("metric"), row.get("metric")) and x.get("period") == row.get("period")), row)
    total = _joined(row, head)
    for key, share, what in (("export_units_share", 1, "Exports"), ("uv_share", 0, "Utility vehicles")):
        now = fig.ops.kpis.get(key)
        if now is None or now.value is None or not now.period.end:
            continue
        ym = now.period.end[:7]
        for x in series:
            if x.get("period") != ym or not _n(x.get("value")):
                continue
            # the pair whose share is the figure the reader took: found, never chosen again
            for base in ([head] if share else series):
                b = _n(base.get("value"))
                if base is x or base.get("period") != ym or not b or abs(x["value"] / b * 100 - now.value) > 0.006:
                    continue
                if not re.search(r"export|overseas|international" if share else r"utility|SUV|\bUV", str(x.get("metric")), re.I):
                    continue
                a_pts, b_pts = _joined(row, x), total if share else _joined(row, base)
                if key in out or not a_pts:
                    continue
                pts = [Point(a_pts[p] / b_pts[p] * 100, _ym_end(p), 1, (f"{what} ", " over units sold " if share else " over passenger vehicles sold at home ", ""),
                             ((what, a_pts[p], "units"), ("Units sold", b_pts[p], "units")), _src(x), now.basis)
                       for p in sorted(a_pts) if b_pts.get(p) and a_pts[p] < b_pts[p]]
                out[key] = Work(key, "%", pts)
    return out


TRACTOR = re.compile(r"tractor", re.I)


def per_vehicle(row: dict | None, doc_units: dict[str, float], got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    """Revenue and EBITDA a vehicle: the standalone results of a quarter over the units sold in its three months (or the quarter's units the
    company's document states)."""
    rows = got.get("standalone") or {}
    units = {}
    if _is_sales_row(row):
        if not TRACTOR.search(str(row.get("metric") or "")) and any(TRACTOR.search(str(x.get("metric") or "")) for x in row.get("series") or []
                                                                    if isinstance(x, dict) and x.get("own") is not False):
            return {}                     # tractors sold are in the revenue and not in the vehicle total: no per-vehicle figure
        units = {_ym_end(k): v for k, v in quarter_sums(_joined(row, row)).items()}
        for x in row.get("series") or []:                 # a quarter's own total, filed as one figure
            if isinstance(x, dict) and x.get("span") == "quarter" and x.get("own") is not False and not x.get("segment") and _same(x.get("metric"), row.get("metric")):
                for ym, v in _points(x).items():
                    if int(ym[5:7]) % 3 == 0:
                        units.setdefault(_ym_end(ym), v)
    for e, v in doc_units.items():
        units.setdefault(e, v)
    out: dict[str, Work] = {}
    for end, n in sorted(units.items()):
        f = rows.get(end)
        if f is None or not n:
            continue
        for key, v, what in (("realisation", f.q("revenue"), "Revenue"), ("ebitda_per_vehicle", _ebitda(f), "EBITDA")):
            if v:
                _add(out, key, f, (v * 1e7 / n, (f"{what} ", " over ", " vehicles sold"), ((what, v, CR), ("Vehicles sold", n, "units"))), 3)
    return out


_TONNES_SOLD = re.compile(r"^(?:total )?(?:coal |steel |iron ore |zinc |aluminium |saleable steel )?(?:sales(?: volumes?)?|off-?take|despatch(?:es)?|"
                          r"dispatch(?:es)?|deliver(?:y|ies)(?: volumes?)?)$", re.I)


def metal_tonne(row: dict | None, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    """A miner's or metal maker's EBITDA and realisation a tonne: the quarter's consolidated results over the company's whole sales tonnage in
    it (three months' or the quarter's own; never a country's or an arm's tonnes over the group's results)."""
    x = next((x for x in (row or {}).get("series") or [] if isinstance(x, dict) and x.get("own") is not False and not x.get("segment")
              and _TONNES_SOLD.match(str(x.get("metric") or "").strip())), None)
    if x is None:
        return {}
    k = K.BY_KEY["sales_volume"]
    pts = {ym: t for ym, v in _joined(row, x).items()
           if (t := M.in_unit(k, M.Measure("", None, v, str(x.get("unit") or ""), None, "", _src(x)))) is not None}
    tonnes = pts if x.get("span") == "quarter" else quarter_sums(pts)
    rows, out = _basis(got, "main"), {}
    for ym, t in sorted(tonnes.items()):
        f = rows.get(_ym_end(ym))
        for key, v, what in (("ebitda_t", _ebitda(f), "EBITDA"), ("realisation_t", f.q("revenue"), "Revenue")) if f is not None and t else ():
            if v:
                _add(out, key, f, (v * 1e7 / (t * 1e6), (f"{what} ", " over ", " million tonnes sold"), ((what, v, CR), ("Sales volume", t, "million"))), 3)
    return out


def document_units(ms: list[M.Measure]) -> dict[str, float]:
    """{quarter end: units} the company's document states as its total units sold."""
    from ...theme_engine.figures import sector_reads as SR
    got: dict[str, set] = {}
    for m in ms:
        if m.rank == 2 and m.span == "quarter" and m.end and not m.segment and SR._COUNT_UNIT.match(m.unit.strip() or "-") and SR._TOTAL_UNITS.match(m.name.strip()):
            got.setdefault(m.end.isoformat(), set()).add(m.value)
    return {e: v.pop() for e, v in got.items() if len(v) == 1}


def price_sqft(fig: CompanyFigures) -> dict[str, Work]:
    """A developer's price a square foot: the bookings over the area booked, both of one period and one filing."""
    a, b = fig.ops.kpis.get("presales"), fig.ops.kpis.get("area_sold")
    if a is None or b is None or not a.usable() or not b.usable() or not b.value or a.period.end != b.period.end or a.source.ref != b.source.ref \
            or a.unit not in (CR, "") or not a.period.end:
        return {}
    v = a.value * 1e7 / (b.value * 1e6)
    return {"realisation_sqft": Work("realisation_sqft", "₹ a sq ft", [Point(v, a.period.end, 3, ("Bookings ", " over ", " million square feet booked"),
                                     (("Bookings", a.value, CR), ("Area booked", b.value, "million")), a.source, a.basis)])}


def order_cover(fig: CompanyFigures, inputs: dict, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    """Orders in hand over the four quarters' revenue to the same date."""
    o = fig.ops.kpis.get("orders_held")
    if o is None or not o.usable() or not o.period.end or o.unit not in (CR, ""):
        return {}
    rows = _basis(got, "main")
    ends = sorted(e for e in rows if e <= o.period.end)[-4:]
    rev = [rows[e].q("revenue") for e in ends]
    if len(ends) != 4 or ends[-1] != o.period.end or None in rev or (date.fromisoformat(ends[-1]) - date.fromisoformat(ends[0])).days > 290:
        return {}
    t = sum(rev)
    return {"order_cover": Work("order_cover", "x", [Point(o.value / t, o.period.end, None, ("Orders in hand ", " over four quarters' revenue ", ""),
                                (("Orders in hand", o.value, CR), ("Revenue, four quarters", t, CR)), o.source, o.basis)])} if t else {}


def orders(fig: CompanyFigures, inputs: dict, got: dict[str, dict[str, Filing]]) -> dict[str, Work]:
    """A quarter's orders won (as its presentation states them, each quarter kept) over the quarter's revenue, and against the year before's."""
    kc = inputs.get("kpi_collect") if isinstance(inputs.get("kpi_collect"), dict) else {}
    won: dict[str, tuple[float, SourceRef]] = {}
    for p in ((kc.get("series") or {}).get("orders_won") or []) if isinstance(kc.get("series"), dict) else []:
        if isinstance(p, dict) and p.get("span") == "quarter" and p.get("end") and _n(p.get("v")):
            s = p.get("source") or {}
            won[str(p["end"])[:10]] = (float(p["v"]), SourceRef(kind="document_read", ref=str(s.get("url") or ""), as_of=str(s.get("at") or "")[:10] or None))
    o = fig.ops.kpis.get("orders_won")
    if o is not None and o.usable() and o.period.end and o.period.months == 3 and o.unit in (CR, ""):
        won.setdefault(o.period.end[:10], (float(o.value), o.source))
    rows, bill, grew = _basis(got, "main"), Work("book_to_bill", "x"), Work("inflow_growth", "%")
    for end, (v, src) in sorted(won.items()):
        r = rows[end].q("revenue") if end in rows else None
        if r and v > 0:
            bill.points.append(Point(v / r, end, 3, ("Orders won ", " over the quarter's revenue ", ""), (("Orders won", v, CR), ("Revenue", r, CR)), rows[end].source))
        e = date.fromisoformat(end)
        was = won.get(M.month_end(e.year - 1, e.month).isoformat())
        if was and was[0] > 0:
            grew.points.append(Point((v / was[0] - 1) * 100, end, 3, ("Orders won ", ", against ", " a year before"),
                                     (("Orders won", v, CR), ("Orders won a year before", was[0], CR)), src))
    return {w.key: w for w in (bill, grew) if w.points}


def bank_ratio(piece: dict | None) -> list[Point]:
    """A bank's advances over its deposits at each period end its filed sector figures hold both balances of (each growth's own two)."""
    out: dict[str, Point] = {}
    if not isinstance(piece, dict):
        return []
    for per in [{"end": piece.get("end"), "metrics": piece.get("metrics")}] + [h for h in piece.get("history") or [] if isinstance(h, dict)]:
        ms, end = per.get("metrics") or {}, str(per.get("end") or "")[:10]
        a, d = ((ms.get(k) or {}).get("base") for k in ("advances_growth", "deposit_growth_f"))
        if not (end and isinstance(a, list) and isinstance(d, list) and len(a) == len(d) == 2):
            continue
        e = date.fromisoformat(end)
        for x, y, when in ((a[1], d[1], end), (a[0], d[0], M.month_end(e.year - 1, e.month).isoformat())):
            if _n(x) and _n(y) and when not in out:
                out[when] = Point(x / y * 100, when, None, ("Advances ", " over deposits ", ""), (("Advances", x, CR), ("Deposits", y, CR)),
                                  SourceRef(kind="sector_metrics", ref=str((ms["advances_growth"] or {}).get("source") or ""), as_of=when), "standalone")
    return [out[k] for k in sorted(out)]


# ---------- together ----------
def worked(inputs: dict, family: str, fig: CompanyFigures, row: dict | None = None, ranges: dict | None = None,
           member: bool = False) -> dict[str, Work]:
    """{KPI key: Work} for the family (see the module's note), each point within the measure's plausible range (`ranges`: the lens file's own
    over the catalogue's), worst case none. R211: a US company's own deck has its US lens's measures (us_measures); `member`: a theme's member, read by the
    theme's lens (from_sec). Never raises."""
    try:
        got = filings(inputs)
        if str(inputs.get("region") or "") == "US":
            if member:
                return _bounded(from_sec(family, got), ranges)
            from . import us_measures
            return us_measures.worked(inputs, family)
        out = from_results(family, got)
        if family == "cement":
            out.update(per_tonne(fig, got))
        if family == "metals":
            out.update(metal_tonne(row, got))
        if family == "autos":
            from . import sector as S
            out.update(per_vehicle(row, document_units(M.from_document(S.document(inputs))), got))
            out.update(auto_shares(row, fig))
        if family == "real_estate":
            out.update(price_sqft(fig))
        if family == "capital_goods":
            out.update(order_cover(fig, inputs, got))
            out.update(orders(fig, inputs, got))
        if family == "banks":
            have = {p.end for p in (out.get("cd_ratio") or Work("", "")).points}
            more = [p for p in bank_ratio(inputs.get("sector_metrics")) if p.end not in have]
            if more:
                w = out.setdefault("cd_ratio", Work("cd_ratio", "%"))
                w.points = sorted(w.points + more, key=lambda p: p.end)
    except Exception as e:                      # a measure that can't be worked out is a gap, never a failed build
        print("company sector: measures not worked out:", inputs.get("symbol"), type(e).__name__, str(e)[:120])
        return {}
    return _bounded(out, ranges)


def _bounded(out: dict[str, Work], ranges: dict | None) -> dict[str, Work]:
    """The points within each measure's plausible range; a measure left with none is not one."""
    for k in list(out):
        lo, hi = (ranges or {}).get(k) or ((K.BY_KEY[k].lo, K.BY_KEY[k].hi) if k in K.BY_KEY else (float("-inf"), float("inf")))
        out[k].points = [p for p in out[k].points if lo <= p.value <= hi]
        if not out[k].points:
            del out[k]
    return out


def figure(w: Work, p: Point) -> FigureValue:
    dp = 0 if w.unit.startswith("₹") and p.parts[0][2] == CR else 4
    return FigureValue(key=w.key, value=round(p.value, dp), unit=w.unit, period=Period(label=_label(p.end, p.months), end=p.end, months=p.months), source=p.source,
                       flags=["worked out from the company's filed figures"], basis=p.basis if p.basis in ("standalone", "consolidated") else "consolidated")


STATED_DAYS = 200                # a figure the company states stands against one worked out for a period this much later at most (DLF states a net
                                 # cash of ₹15,200 crore in June, its own definition: September's balance sheet, by ours, does not replace it)


def _stands(have: FigureValue | None, p: Point) -> bool:
    if have is None or have.value is None or have.state != "ok" or have.source.kind == "results_xbrl":
        return False
    try:
        return (date.fromisoformat(p.end) - date.fromisoformat(str(have.period.end)[:10])).days <= STATED_DAYS
    except ValueError:
        return False


def applied(fig: CompanyFigures, work: dict[str, Work], buckets: dict[str, str] | None = None, us: bool = False) -> CompanyFigures:
    """`fig` (its measures' buckets: the catalogue's, else the lens file's, `buckets`) with the worked-out measures in their buckets where the company states none, or one over STATED_DAYS older."""
    from ...theme_engine.figures import sector_reads as SR
    got: dict[str, dict[str, FigureValue]] = {}
    for k, w in work.items():
        bucket = K.BY_KEY[k].bucket if k in K.BY_KEY and not us else (buckets or {}).get(k, "ops")
        have = (fig.ops.kpis if bucket == "ops" else getattr(fig, bucket, None) or {}).get(k)
        if not _stands(have, w.points[-1]):
            got.setdefault(bucket, {})[k] = figure(w, w.points[-1])
    return SR.merged(fig, got)


def of(work: dict[str, Work], keys, current: FigureValue | None) -> tuple[Work, Point] | None:
    """The Work (and its point) the KPI's current figure is, or None when the company states it another way."""
    if current is None or current.value is None:
        return None
    for k in keys:
        w = work.get(k)
        for p in reversed(w.points if w else []):
            if p.end[:7] == str(current.period.end or "")[:7] and abs(p.value - current.value) <= max(0.51 if w.unit.startswith("₹") else 0.006, 0.0):
                return w, p
    return None


def parts(p: Point) -> list[FigureValue]:
    return [FigureValue(key=f"part:{i}", value=round(v, 4), unit=u, currency="INR" if u.startswith("₹") else None, flags=[what],
                        period=Period(label=_label(p.end, p.months), end=p.end, months=p.months), source=p.source) for i, (what, v, u) in enumerate(p.parts)]
