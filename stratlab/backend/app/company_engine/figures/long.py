"""B: the company's 10-year statements on both bases (company plan 3.3 "Statements", 3.4 "The long piece", gates K1-K3, K5, K10).

Where the years come from, in order (the first one held is the one used, never a mix: K1 and K2 check every printed year against it):
1. the stored long piece (kind "company:long", written by figures/keep.py whenever a Screener read comes whole): every year of the P&L,
   balance sheet, cash flow and Ratios tables, and the other basis page's P&L and balance sheet when it was in the source's cache;
2. the whole Screener page the server holds in memory from its last read (the capture's `long.page`), read the same way;
3. the stored page facts' 5 years (stock_pages: the `years` rows and the Ratios table's working-capital rows). The model then says
   "5 years stored" as a data gap, never a padded series.

Each year is labelled from its period end (K3: "Mar 2026", never a filing date). A part year ("Mar 2023 3m", a company's first short
report, or a 15-month year after a change of year end) keeps its months and is "not comparable", as is the year a demerger or merger
falls in (K10); both are kept out of every growth rate (model/ratios.py). A figure the source does not state for a year is "unavailable",
and a line that does not apply to a lender (EBITDA, the working-capital days, ROCE, capex) is "n.a." (K7). Capex is the amount the cash
flow reports and nothing else (Release 236; deepdive.numbers, called not copied), with `capex_reported` saying
which years have it; the stored page keeps capex only as a share of sales rounded to 0.1%, so a model built from the page holds no capex amount.

Pure: everything is read from the inputs passed in (the capture shape, company-inputs/1); nothing here reads a store or the network."""
from __future__ import annotations

import re
from datetime import date

from ...intel.screener import OWNERS_ROW, with_owners_profit
from ...stock_pages import whole_cycles
from ...theme_engine import hashing
from ...theme_engine.contracts import FigureValue, Period, SourceRef
from ...theme_engine.figures.rows import period_end
from ..contracts import ConsolidationGap, ConsolidationYear, DataGap, NotComparable, Restated, Statements, YearCol

YEARS_KEPT = 11                         # 10 years and the year before the first (a 10-year growth rate's base)
LONG_KIND = "company:long"

# statement line -> the source table and the row-label prefixes it is read from (the first label that starts with one, case-insensitive)
TABLE_LINES = {
    "sales": ("pl", ("Sales", "Revenue")),
    "expenses": ("pl", ("Expenses",)),
    "ebitda": ("pl", ("Operating Profit",)),
    "opm": ("pl", ("OPM",)),
    "other_income": ("pl", ("Other Income",)),
    "interest": ("pl", ("Interest",)),
    "dep": ("pl", ("Depreciation",)),
    "operating_income": ("pl", ("Operating Income",)),     # rel225: a US company's, as filed: after depreciation (sec.OPERATING_INCOME)
    "pbt": ("pl", ("Profit before tax",)),
    "tax_pct": ("pl", ("Tax %", "Tax")),
    "profit": ("pl", ("Net Profit",)),
    "profit_owners": ("pl", (OWNERS_ROW,)),       # rel225: the shareholders' part of a group's net profit (screener.owners_profit_row)
    "eps": ("pl", ("EPS",)),
    "dividend_payout": ("pl", ("Dividend Payout",)),
    "equity_capital": ("balance", ("Equity Capital",)),
    "reserves": ("balance", ("Reserves",)),
    "borrowings": ("balance", ("Borrowings", "Borrowing")),
    "other_liabilities": ("balance", ("Other Liabilities",)),
    "fixed_assets": ("balance", ("Fixed Assets", "Net Block")),
    "cwip": ("balance", ("CWIP", "Capital Work")),
    "investments": ("balance", ("Investments",)),
    "other_assets": ("balance", ("Other Assets",)),
    "cash": ("balance", ("Cash Equivalents",)),
    "cfo": ("cashflow", ("Cash from Operating",)),
    "cfi": ("cashflow", ("Cash from Investing",)),
    "cff": ("cashflow", ("Cash from Financing",)),
    "receivable_days": ("ratios_table", ("Debtor Days",)),
    "inventory_days": ("ratios_table", ("Inventory Days",)),
    "payable_days": ("ratios_table", ("Days Payable",)),
    "ccc": ("ratios_table", ("Cash Conversion Cycle",)),
    "wc_days": ("ratios_table", ("Working Capital Days",)),
    "roce": ("ratios_table", ("ROCE",)),
}
# K1's lines: every printed year of these equals the stored source value
K1_LINES = ("sales", "profit", "net_worth", "borrowings", "cfo")
PCT_LINES = ("opm", "tax_pct", "dividend_payout", "roce", "roe")
DAYS_LINES = ("receivable_days", "inventory_days", "payable_days", "ccc", "wc_days")
LENDER_NA_LINES = ("ebitda", "opm", "receivable_days", "inventory_days", "payable_days", "ccc", "wc_days", "roce", "capex", "fcf")
# the page facts' `years` keys -> statement lines (stock_pages.YEAR_KEYS)
PAGE_YEAR_KEYS = (("sales", "sales"), ("profit", "profit"), ("opm", "opm"), ("op", "ebitda"), ("other_income", "other_income"),
                  ("interest", "interest"), ("dep", "dep"), ("pbt", "pbt"), ("tax_pct", "tax_pct"), ("cfo", "cfo"), ("debt", "borrowings"),
                  ("worth", "net_worth"), ("roe", "roe"), ("owners", "profit_owners"))
PAGE_WC_KEYS = ("receivable_days", "inventory_days", "payable_days", "ccc", "wc_days", "fixed_assets")
NO_CAPEX_ON_PAGE = ("the stored page keeps capex only as a share of sales rounded to 0.1%: the amount is not stored, and none is "
                    "worked back from the share")
_COL = re.compile(r"^\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{4})(?:\s+(\d+)m)?\s*$")
# sweep198 (IRFC, JIOFIN in the wide sample): the stored page marks a year of the standalone accounts "Mar 2022 (S)" (a "6m" may follow);
# a company with no consolidated accounts has every year marked, one whose consolidated accounts start later has its first years marked
STANDALONE_MARK = re.compile(r"\s*\(S\)")


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def row(table: dict | None, prefixes) -> tuple[str | None, list]:
    """(the row's label, its values) of the first row whose label starts with one of `prefixes` (case-insensitive); (None, [])."""
    for label, vals in ((table or {}).get("rows") or {}).items():
        if any(str(label).lower().startswith(p.lower()) for p in prefixes):
            return str(label), list(vals or [])
    return None, []


def col_key(col) -> str:
    """A column without its short-period tag ("Mar 2024 3m" -> "Mar 2024"): the key years are matched on across tables."""
    m = _COL.match(str(col or ""))
    return f"{m.group(1).title()} {m.group(2)}" if m else str(col or "").strip()


def year_of(col) -> YearCol | None:
    """A results column as a year: its label from the period end, the end, and the months it covers (12 unless the column says "3m",
    "15m"). None for a column that is not a month and year (TTM)."""
    m = _COL.match(str(col or ""))
    if not m:
        return None
    end = period_end(f"{m.group(1)} {m.group(2)}")
    if not end:
        return None
    label = date.fromisoformat(end).strftime("%b %Y")
    return YearCol(label=label, end=end, months=int(m.group(3)) if m.group(3) else 12)


def _aligned(table: dict | None, prefixes, keys: list[str]) -> tuple[str | None, list]:
    """A row's values at the given year keys (None where the table has no such year)."""
    label, vals = row(table, prefixes)
    if label is None:
        return None, [None] * len(keys)
    at = {col_key(c): _n(v) for c, v in zip((table or {}).get("cols") or [], vals)}
    return label, [at.get(k) for k in keys]


def unmark(col) -> str:
    """A column without the standalone mark ("Mar 2022 (S)" -> "Mar 2022", "Mar 2021 (S) 6m" -> "Mar 2021 6m")."""
    return STANDALONE_MARK.sub("", str(col or "")).strip()


def page_rows(pf: dict) -> tuple[list[dict], str, list[str]]:
    """sweep198: (the stored page's year rows on one basis, that basis, the marked years left out). Never a mix of bases (K2): when every
    year is marked standalone, the rows are the standalone accounts' (their labels unmarked) and the basis is standalone; when only some
    are, those are left out (they are named as a data gap) and the rest stand on the page's basis."""
    rows = [y for y in pf.get("years") or [] if isinstance(y, dict)]
    marked = [y for y in rows if STANDALONE_MARK.search(str(y.get("year") or ""))]
    basis = "standalone" if pf.get("basis") == "standalone" else "consolidated"
    if marked and len(marked) == len(rows):
        out = [{**y, "year": unmark(y.get("year"))} for y in rows]
        return [y for y in out if year_of(y["year"]) is not None], "standalone", []
    return [y for y in rows if year_of(y.get("year")) is not None], basis, [str(y.get("year")) for y in marked]


def page_basis(pf: dict) -> str:
    """The stored page's basis as its year rows stand (page_rows)."""
    return page_rows(pf)[1]


# ---------- the source's tables as lines ----------
def _years_and_keys(pl: dict | None) -> tuple[list[YearCol], list[str], list[str]]:
    cols = [c for c in (pl or {}).get("cols") or [] if year_of(c) is not None][-YEARS_KEPT:]
    return [year_of(c) for c in cols], [col_key(c) for c in cols], list(cols)


def table_values(tables: dict, keys: list[str]) -> tuple[dict[str, list], dict[str, str]]:
    """{line: values at the year keys} and {line: the source row label it was read from}, from the Screener tables."""
    vals, labels = {}, {}
    for line, (tname, prefixes) in TABLE_LINES.items():
        label, v = _aligned(tables.get(tname), prefixes, keys)
        vals[line] = v
        if label:
            labels[line] = f"{tname}:{label}"
    ec, rs = vals["equity_capital"], vals["reserves"]
    nw = [e + r if e is not None and r is not None else None for e, r in zip(ec, rs)]
    if not any(v is not None for v in nw):                  # a US balance sheet files one "Equity" line
        label, nw = _aligned(tables.get("balance"), ("Equity",), keys)
        if label:
            labels["net_worth"] = f"balance:{label}"
    elif "equity_capital" in labels:
        labels["net_worth"] = "balance:Equity Capital + Reserves"
    vals["net_worth"] = nw
    return vals, labels


def _deep_numbers(tables: dict, region: str, lender: bool) -> dict:
    """deepdive.numbers on the tables (the filed capex, free cash flow, ROE): {year key: its row}."""
    from ... import deepdive
    page = {k: v for k, v in tables.items() if isinstance(v, dict)}
    try:
        got = deepdive.numbers({**page, "region": region, "bank": lender})
    except Exception as e:                                   # a table the deep dive can't read: no capex, said per year
        print("company long: deepdive.numbers:", type(e).__name__, str(e)[:100])
        return {}
    return {col_key(y.get("year")): y for y in got.get("years") or [] if isinstance(y, dict)}


# ---------- FigureValues ----------
def accounts_in(unit, region: str, said=None) -> str:
    """The currency a company's accounts are in: the one its figures' unit names ("CNY million"), whatever its page says its share trades in (ov252:
    a stored page's `currency` is its market's, so a filer in yuan was read as one in dollars), else the one said, else its market's."""
    from ...theme_engine.docs.fmt import other_money
    if "$" in str(unit or "") or "₹" in str(unit or ""):
        return "USD" if "$" in str(unit) else "INR"
    return other_money(unit) or str(said or ("USD" if region == "US" else "INR"))


def _unit(line: str, money: str, region: str) -> str:
    if line in PCT_LINES:
        return "%"
    if line in DAYS_LINES:
        return "days"
    if line == "eps":
        from ...theme_engine.docs.fmt import other_money
        return f"{o} " if (o := other_money(money)) else "$" if region == "US" else "₹"
    if line == "shares":
        return "million shares" if region == "US" else "crore shares"
    return money


def _fv(line: str, v, y: YearCol, src: SourceRef, basis: str, money: str, currency: str, region: str, lender: bool,
        flags: list[str] | None = None, why_missing: str = "not stated in the source's table for the year") -> FigureValue:
    per = Period(label=y.label, end=y.end, months=y.months)
    unit = _unit(line, money, region)
    cur = currency if unit == money else None
    if lender and line in LENDER_NA_LINES:
        return FigureValue(key=line, unit=unit, currency=cur, period=per, state="n.a.", basis=basis, source=src,
                           flags=["a lender: does not apply (K7)"])
    if v is None:
        return FigureValue(key=line, unit=unit, currency=cur, period=per, state="unavailable", basis=basis, source=src, flags=[why_missing])
    return FigureValue(key=line, value=float(v), unit=unit, currency=cur, period=per, state="ok", basis=basis, source=src,
                       flags=list(flags or []))


def not_comparable_years(years: list[YearCol], breaks: list[tuple[str, str]]) -> list[NotComparable]:
    """The years kept out of growth rates: a part year (its months), and the year a demerger or merger falls in (`breaks`: [(ISO date,
    what)]), K3 and K10."""
    out = []
    for i, y in enumerate(years):
        if y.months is not None and y.months != 12:
            out.append(NotComparable(year=y.label, why=f"a {y.months}-month year"))
            continue
        if not y.end:
            continue
        start = years[i - 1].end if i > 0 and years[i - 1].end else _year_before(y.end)
        for d, what in breaks:
            if start < d <= y.end:
                out.append(NotComparable(year=y.label, why=f"the year of the {d} {what}"))
                break
    return out


def _year_before(end: str) -> str:
    d = date.fromisoformat(end)
    return d.replace(year=d.year - 1).isoformat()


def _mark_restated(lines: dict[str, list[FigureValue]], restated: list[Restated]) -> dict[str, list[FigureValue]]:
    """K5: a restated year's figure carries both values in its flags."""
    for rs in restated:
        for i, fv in enumerate(lines.get(rs.line) or []):
            if fv.period.label == rs.year:
                lines[rs.line][i] = fv.model_copy(update={"flags": [*fv.flags, f"restated: {rs.before:g} before, {rs.now:g} now"
                                                                    if rs.before is not None and rs.now is not None else "restated"]})
    return lines


def with_owners(piece: dict, tables: dict, region: str) -> dict:
    """The tables with the shareholders' part of the group's net profit (screener.OWNERS_ROW), worked out from the kept standalone page when the
    piece was kept before its source page carried it (rel225)."""
    if region == "US" or piece.get("basis") == "standalone":
        return tables
    for std in (piece.get("other"), piece.get("standalone")):
        if isinstance(std, dict) and std.get("basis") == "standalone" and isinstance(std.get("tables"), dict):
            got = with_owners_profit(tables, std["tables"])
            if got is not tables:
                return got
    return tables


def from_tables(piece: dict, region: str, symbol: str, lender: bool, breaks: list[tuple[str, str]], origin: str) -> Statements:
    """Statements from the Screener tables of a long piece (or the in-memory page, read the same way). `origin`: the source kind
    ("company:long" or "screener:kept")."""
    tables = piece.get("tables") if isinstance(piece.get("tables"), dict) else piece
    tables = with_owners(piece, tables, region)
    basis = "standalone" if piece.get("basis") == "standalone" else "consolidated"
    money = str(piece.get("unit") or ("$ million" if region == "US" else "₹ crore"))
    currency = accounts_in(money, region)
    h = str(piece.get("hash") or hashing.content_hash({k: tables.get(k) for k in ("pl", "balance", "cashflow", "ratios_table")}))
    as_of = str(piece.get("fetched_at") or "")[:10] or None
    years, keys, raw_cols = _years_and_keys(tables.get("pl"))
    vals, labels = table_values(tables, keys)
    vals["ccc"] = whole_cycles(vals)
    deep = _deep_numbers(tables, region, lender)

    def src(line):
        return SourceRef(kind=origin, ref=f"{region}:{symbol}:{basis}:{labels.get(line, line)}", hash=h, as_of=as_of)
    lines: dict[str, list[FigureValue]] = {}
    for line in TABLE_LINES:
        lines[line] = [_fv(line, vals[line][i], y, src(line), basis, money, currency, region, lender) for i, y in enumerate(years)]
    lines["net_worth"] = [_fv("net_worth", vals["net_worth"][i], y, src("net_worth"), basis, money, currency, region, lender,
                              ["equity capital and reserves at the year's end"] if "+" in labels.get("net_worth", "") else [])
                          for i, y in enumerate(years)]
    reported = [deep.get(k, {}).get("capex") is not None for k in keys]
    capex, fcf, roe, shares = [], [], [], []
    for i, (y, k) in enumerate(zip(years, keys)):
        d = deep.get(k) or {}
        how = ["as the cash flow reports it"] if _reported(tables, k) else ["none bought that year: the breakdown of its investing cash flow lists none"]
        miss = ("left out: the purchase of fixed assets held is far out of line with its other years" if d.get("capex_cut")
                else "not held: no filed purchase of fixed assets for the year, and none is worked out from the balance sheet, whose rise also counts "
                     "companies bought, goodwill and leases")
        capex.append(_fv("capex", d.get("capex"), y, src("capex"), basis, money, currency, region, lender, how, miss))
        fcf.append(_fv("fcf", d.get("fcf"), y, src("fcf"), basis, money, currency, region, lender,
                       ["worked out: cash from operations less capex"], "no capex or no cash from operations for the year"))
        roe.append(_fv("roe", d.get("roe"), y, src("roe"), basis, money, currency, region, lender,
                       ["the deep dive's return on equity: net profit over the average of the year's and the year before's net worth"]))
        # rel247: EPS is the shareholders' profit a share, so the count is their part of a group's profit over it, wherever it is known (Tata
        # Power, Mar 2026: 3,749 of the group's 5,118 crore at 11.73 a share is 320 crore shares; the whole profit gave 436)
        own, e = vals["profit_owners"][i], vals["eps"][i]
        count = lambda p, e: round(p / e, 4) if p is not None and e and p / e > 0 else None            # noqa: E731
        sh = count(own if own is not None else vals["profit"][i], e)
        near = [[c for j in js if (c := count(vals["profit_owners"][j], vals["eps"][j])) is not None][:1] for js in (range(i - 1, -1, -1), range(i + 1, len(years)))]
        between = own is None and sh is not None and all(near)            # Bharti Airtel, Mar 2018: 880 by the whole profit, 444 the years either side
        if between:
            sh = round((near[0][0] + near[1][0]) / 2, 4)
        shares.append(_fv("shares", sh, y, src("shares"), basis, money, currency, region, lender,
                          ["worked out: the shareholders' net profit over EPS" if own is not None else
                           "worked out: midway between the counts of the years either side, the shareholders' profit of this one not being known" if between else
                           "worked out: net profit over EPS (a group's minority share makes it approximate)"],
                          "no EPS or no net profit for the year"))
    lines.update(capex=capex, fcf=fcf, roe=roe, shares=shares)
    restated = [Restated(**x) for x in piece.get("restated") or [] if isinstance(x, dict) and x.get("year") and x.get("line")]
    lines = _mark_restated(lines, restated)
    standalone = _standalone(piece, keys, years, region, symbol, money, currency, h, as_of, origin) if basis == "consolidated" else {}
    src_all = SourceRef(kind=origin, ref=f"{region}:{symbol}:{basis}", hash=h, as_of=as_of)
    return Statements(basis=basis, years=years, lines=dict(sorted(lines.items())), capex_reported=reported, standalone=standalone,
                      restated=restated, not_comparable=not_comparable_years(years, breaks), source=src_all)


def _reported(tables: dict, key: str) -> bool:
    _label, vals = _aligned(tables.get("cashflow"), ("Capex",), [key])
    return vals[0] is not None


def _standalone(piece: dict, keys: list[str], years: list[YearCol], region: str, symbol: str, money: str, currency: str, h: str,
                as_of: str | None, origin: str) -> dict[str, list[FigureValue]]:
    """The standalone page's sales, profit, net worth and borrowings at the consolidated years (K2: a series of their own, never mixed):
    from the other page's tables, else (phase 3) the piece's standalone summary (figures/keep.py, carried between reads)."""
    other = piece.get("other") if isinstance(piece.get("other"), dict) else None
    if not other or other.get("basis") != "standalone" or not isinstance(other.get("tables"), dict):
        other = piece.get("standalone") if isinstance(piece.get("standalone"), dict) else None
    if not other or other.get("basis") != "standalone" or not isinstance(other.get("tables"), dict):
        return {}
    vals, labels = table_values(other["tables"], keys)
    out = {}
    for line in ("sales", "profit", "net_worth", "borrowings"):
        src = SourceRef(kind=origin, ref=f"{region}:{symbol}:standalone:{labels.get(line, line)}", hash=h, as_of=as_of)
        out[line] = [_fv(line, vals[line][i], y, src, "standalone", money, currency, region, False) for i, y in enumerate(years)]
    return out


CONSOLIDATION_YEARS = 10


def consolidation(st: Statements) -> ConsolidationGap:
    """Phase 3: the consolidated profit against the standalone profit by year (the latest CONSOLIDATION_YEARS, oldest first), the gap
    (consolidated less standalone, in the statements' unit) and in how many of the latest 5 years with both the consolidated was below
    (pure). "not_filed" for a company whose statements are standalone, "not_read" when no standalone figures are kept."""
    if st.basis == "standalone":
        return ConsolidationGap(state="not_filed", source="the company's statements are standalone (it files no consolidated accounts, "
                                "or they stop earlier)")
    cons, std = st.lines.get("profit") or [], (st.standalone or {}).get("profit") or []
    if not cons or not any(fv.usable() for fv in std):
        return ConsolidationGap(state="not_read", source="the standalone page is not kept with the long piece yet")
    by_std = {fv.period.label: fv for fv in std}
    rows = []
    for c in cons[-CONSOLIDATION_YEARS:]:
        s = by_std.get(c.period.label)
        both = c.usable() and s is not None and s.usable()
        gap = (FigureValue(key="consolidation_gap", value=round(c.value - s.value, 2), unit=c.unit, currency=c.currency, period=c.period,
                           basis="consolidated", source=c.source, flags=["worked out: consolidated less standalone net profit"])
               if both else None)
        rows.append(ConsolidationYear(label=c.period.label, end=c.period.end, consolidated=c, standalone=s, gap=gap,
                                      consolidated_below=(c.value < s.value) if both else None))
    last5 = [r for r in rows if r.consolidated_below is not None][-5:]
    return ConsolidationGap(state="ok", years=rows, below_last5=sum(1 for r in last5 if r.consolidated_below), of_last5=len(last5),
                            source="the stored long piece: the consolidated page's net profit and the standalone page's, by year")


def from_page(pf: dict, region: str, symbol: str, lender: bool, breaks: list[tuple[str, str]]) -> Statements:
    """Statements from the stored page facts' years (5 at most) and its Ratios table rows. No capex amount (NO_CAPEX_ON_PAGE)."""
    money = str(pf.get("unit") or ("$ million" if region == "US" else "₹ crore"))
    currency = accounts_in(money, region, pf.get("currency"))
    h = hashing.content_hash({"region": region, "symbol": symbol, "facts": pf})
    as_of = str(pf.get("built_at") or "")[:10] or None
    rows, basis, _left = page_rows(pf)
    years = [year_of(y["year"]) for y in rows]
    keys = [col_key(y["year"]) for y in rows]
    wc = pf.get("wc_table") if isinstance(pf.get("wc_table"), dict) else {}
    marked_all = basis == "standalone" and pf.get("basis") != "standalone"
    wc_at = {k: {col_key(unmark(c) if marked_all else c): _n(v) for c, v in zip(wc.get("cols") or [], (wc.get("rows") or {}).get(k) or [])}
             for k in PAGE_WC_KEYS}
    cycle = whole_cycles({k: [wc_at[k].get(c) for c in keys] for k in wc_at})
    wc_at["ccc"] = {c: v for c, v in zip(keys, cycle)}

    def src(what):
        return SourceRef(kind="page", ref=f"{region}:{symbol}:{basis}:{what}", hash=h, as_of=as_of)
    lines: dict[str, list[FigureValue]] = {}
    for raw, line in PAGE_YEAR_KEYS:
        flags = ["the stored page's return on equity (the deep dive's)"] if line == "roe" else []
        lines[line] = [_fv(line, _n(r.get(raw)), y, src(f"years:{raw}"), basis, money, currency, region, lender, flags,
                           "not on the stored page for the year") for r, y in zip(rows, years)]
    for k in PAGE_WC_KEYS:
        lines[k] = [_fv(k, wc_at[k].get(key), y, src(f"ratios:{k}"), basis, money, currency, region, lender, [],
                        "not in the stored page's Ratios table rows") for key, y in zip(keys, years)]
    roce = _n(pf.get("roce"))
    lines["roce"] = [_fv("roce", roce if i == len(years) - 1 else None, y, src("roce"), basis, money, currency, region, lender,
                         ["the stored page's ROCE (the source's top ratios: the latest year)"], "the stored page keeps the latest year's ROCE only")
                     for i, y in enumerate(years)]
    for line in ("capex", "fcf"):
        lines[line] = [_fv(line, None, y, src(line), basis, money, currency, region, lender, [], NO_CAPEX_ON_PAGE) for y in years]
    for line in TABLE_LINES:
        if line not in lines:
            lines[line] = [_fv(line, None, y, src(line), basis, money, currency, region, lender, [], "not kept on the stored page")
                           for y in years]
    lines["shares"] = [_fv("shares", None, y, src("shares"), basis, money, currency, region, lender, [], "not kept on the stored page")
                       for y in years]
    return Statements(basis=basis, years=years, lines=dict(sorted(lines.items())), capex_reported=[False] * len(years),
                      not_comparable=not_comparable_years(years, breaks), source=SourceRef(kind="page", ref=f"{region}:{symbol}:{basis}",
                                                                                           hash=h, as_of=as_of))


def _whole(page: dict | None) -> bool:
    tables = (page or {}).get("tables") if isinstance((page or {}).get("tables"), dict) else page
    return bool(isinstance(tables, dict) and ((tables.get("pl") or {}).get("cols")))


def pick(inputs: dict) -> tuple[str, dict | None]:
    """(origin, the long piece or page to read): the stored long piece, else the in-memory page, else ("page", None)."""
    lp = inputs.get("long_piece")
    if isinstance(lp, dict) and _whole(lp):
        return LONG_KIND, lp
    page = (inputs.get("long") or {}).get("page") if isinstance(inputs.get("long"), dict) else None
    if isinstance(page, dict) and _whole(page):
        return "screener:kept", page
    return "page", None


def with_page_roce(st: Statements, pf: dict | None) -> Statements:
    """rel225 (ITC's ROCE 38.9% on its overview and 39.0% in its full analysis): the source's yearly table gives ROCE in whole percents and its top
    ratios give the latest year's to a decimal: that year takes the finer figure when the two are one (within a rounding)."""
    xs = st.lines.get("roce") or []
    v = _n((pf or {}).get("roce"))
    if not xs or v is None or not xs[-1].usable() or not float(xs[-1].value).is_integer() or abs(xs[-1].value - v) > 0.5001:
        return st
    years = [y for y in (pf or {}).get("years") or [] if isinstance(y, dict)]
    if not years or col_key(years[-1].get("year")) != col_key(st.years[-1].label):
        return st
    return st.model_copy(update={"lines": {**st.lines, "roce": [*xs[:-1], xs[-1].model_copy(update={"value": v})]}})


def statements(inputs: dict, lender: bool, breaks: list[tuple[str, str]] | None = None) -> tuple[Statements, list[DataGap]]:
    """The company's statements from its inputs (the order in the module's note) and the data gaps they leave."""
    region, sym = str(inputs.get("region") or "IN"), str(inputs.get("symbol") or "")
    breaks = list(breaks or [])
    origin, piece = pick(inputs)
    gaps: list[DataGap] = []
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else None
    if piece is not None:
        st = with_page_roce(from_tables(piece, region, sym, lender, breaks, origin), pf)
    elif pf:
        st = from_page(pf, region, sym, lender, breaks)
        left = page_rows(pf)[2]
        if left:
            gaps.append(DataGap(section="financials", what=f"{', '.join(left)}: the standalone accounts' years before the consolidated ones "
                                "start, left out so the series stays on one basis", why="source_unavailable"))
        gaps.append(DataGap(section="financials", what=f"{len(st.years)} years stored: the 10-year history is kept from the company's next "
                            "whole read of its figures (the long piece)", why="not_read_yet"))
        if not lender:
            gaps.append(DataGap(section="cash", what="capex and free cash flow amounts: " + NO_CAPEX_ON_PAGE, why="not_read_yet"))
    else:
        st = Statements()
        gaps.append(DataGap(section="financials", what="no stored statements for the company", why="source_unavailable"))
    if st.years and not st.standalone and st.basis == "consolidated" and region != "US":      # a US company files one set of accounts
        gaps.append(DataGap(section="financials", what="standalone statements (kept with the long piece when the standalone page is read)",
                            why="not_read_yet"))
    if st.basis == "standalone":
        gaps.append(DataGap(section="financials", what="consolidated statements: the company files standalone figures only, or its "
                            "consolidated accounts stop earlier", why="not_disclosed"))
    if st.years:
        st = st.model_copy(update={"vs_standalone": consolidation(st)})
    return st, gaps
