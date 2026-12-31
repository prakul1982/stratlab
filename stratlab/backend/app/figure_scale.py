"""Figures filed at the wrong scale, held in one place (ov252). Universe Pharmaceuticals' annual report for the year to Sep 2025 gives every amount a
thousand times too large: its page said revenue of $17,859 million beside a market value of $1 million, "grew 663.4% a year", and a loss of $6,581
million two years before on sales of $32 million. Everything a company's figures are read through asks here: the SEC's facts (its page, its deck and
Excel, its filed lines and industry figures: sec.drop_scale_slips, which also leaves out a whole filing whose earlier years are at another scale than the reports they were first filed in), the Indian tables (screener), the ten-year piece kept for a deck, and a page stored before
this rule (stock_pages). Two findings, both read off the company's own other years, never off a guess at what the figure should be:

- a whole year (or quarter): its sales are JUMP times the middle of its other years', and most of its other amounts and of its balance sheet with them,
  AND something says that it did not happen: a market value CAP_OVER times smaller than the sales, or the next year back at the old size. The jump alone
  is no proof: a company that was handed a business in a demerger, or came out of its start-up years, can grow as much.
- one amount: JUMP times the middle of its other years' and more than OVER times the sales and everything on the balance sheet of its own year.
  Borrowings (ov r31, Solitron Devices: $3,765 million beside an equity of $20 million) besides about a thousand or a million times their other years'
  (_thousands) and more than OVER times the market value: a loan for a first project can be JUMP times nearly nothing. An equity is never judged so: a
  small company that sold shares to buy coins had 340 times its own (mF International, 2025).

What is found is left out and said; it is never put right by dividing. What was worked out on it goes with it (WORKED_ON): the ROCE of 0.0% on those
borrowings stood after they were gone."""
from __future__ import annotations

from statistics import median

RULE = 2                        # the rule a stored page was built under (page_due)
JUMP = 200.0
OVER = 10.0
CAP_OVER = 50.0                 # sales over the market value, asked only of a year that JUMPed (Universe Pharmaceuticals: 23,498 times; the next of 2,273 companies read: 154)
SHARE = 0.6                     # of the other amounts that can be compared, the least that jump with the sales
SALES = ("sales", "revenue", "interest earned")
TABLES = ("pl", "balance", "cashflow")                      # the yearly tables of a company in the deep dive's shape (sec.build, screener.parse)
WITH_YEARS = ("ratios_table",)                              # ...and what is worked out on the same years
NOT_AMOUNTS = ("%", "eps", "dividend", "opm", "margin", "tax rate", "days", "roce", "roe", "npa", "shares", "employees")


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def _times(row: dict, at) -> float | None:
    """How many times the middle of its other periods a row's amount is; None with fewer than two others or none that is not nil."""
    v = _n(row.get(at))
    rest = [abs(x) for k, w in row.items() if k != at and (x := _n(w)) is not None and x != 0]
    return abs(v) / median(rest) if v is not None and len(rest) >= 2 else None


def periods_out(sales: dict, rows: dict[str, dict], cap: float | None = None, held: tuple = (), of_year: bool = True) -> set:
    """The periods whose amounts are all at another scale than the company's others. `sales` {period: amount}, oldest first; `rows` {label: {period:
    amount}}; `cap` the market value in the same unit; `held` the labels in `rows` that are of the balance sheet; `of_year`: False for quarters."""
    out, order = set(), [k for k, v in sales.items() if _n(v) is not None]
    for i, at in enumerate(order):
        r = _times(sales, at)
        if r is None or r < JUMP:
            continue
        times = {k: t for k, row in rows.items() if (t := _times(row, at)) is not None and t > 0}
        moved = [k for k, t in times.items() if t >= JUMP]
        stocks = [k for k in times if k in held]
        if len(moved) < 2 or len(moved) < SHARE * len(times) or 2 * sum(1 for k in stocks if k in moved) < len(stocks) or of_year and not stocks:
            continue
        v = abs(_n(sales[at]))
        after = abs(_n(sales[order[i + 1]]) or 0.0) if i + 1 < len(order) else None
        if (cap and cap > 0 and v * (1 if of_year else 4) > CAP_OVER * cap) or (after and str(order[i + 1]).upper() != "TTM" and v / after >= JUMP):
            out.add(at)
    return out


def amounts_out(sales: dict, sizes: list[dict], rows: dict[str, dict], gone=()) -> set[tuple]:
    """The single amounts at another scale: {(label, period)}. `sizes`: the balance sheet's rows. One is judged only where the sales (of a million or
    more) or the balance sheet of its own year is known."""
    out = set()
    for label, row in rows.items():
        kept = {k: v for k, v in row.items() if k not in gone}
        for at, v in kept.items():
            r = _times(kept, at) if _n(v) else None
            if r is None or r < JUMP:
                continue
            sold, own = abs(_n(sales.get(at)) or 0.0), [abs(x) for s in sizes if s is not row and (x := _n(s.get(at)))]
            if (own or sold >= 1) and abs(v) > OVER * max([sold, *own]):
                out.add((label, at))
    return out


def _thousands(r: float) -> bool:
    """Whether a ratio is about a thousand or a million: within three times of it, as a company's borrowings move from year to year."""
    return any(1 / 3 <= r / k <= 3 for k in (1e3, 1e6))


def debt_out(sales: dict, debt: dict, sizes: list[dict], cap: float | None = None, gone=()) -> set:
    """The periods whose borrowings alone are at another scale, each judged against the sales, the other amounts of its own day and the market value."""
    kept = {p: v for p, v in debt.items() if p not in gone}
    return {at for _, at in amounts_out(sales, sizes, {"": kept}) if _thousands(_times(kept, at) or 0.0) and not (cap and cap > 0 and abs(kept[at]) <= OVER * cap)}


def note(years: list[str]) -> str:
    """What a page and a deck say of the periods left out."""
    if not years:
        return ""
    return (f"Figures for {', '.join(years)} aren't shown: every amount in that filing is hundreds of times the company's other years', so the unit it "
            "is filed in looks wrong.")


# the same with no figure in it, for a deck's basis line (each printed number there names its figure)
PLAIN = "A year is left out: every amount in its filing is hundreds of times the company's other years', so the unit it is filed in looks wrong."


# ---------- the tables of a company, India and US ----------
def _rows(table: dict | None) -> dict[str, dict]:
    cols = [str(c) for c in (table or {}).get("cols") or []]
    return {str(k): dict(zip(cols, v or [])) for k, v in ((table or {}).get("rows") or {}).items()
            if not any(w in str(k).lower() for w in NOT_AMOUNTS)}


def _named(rows: dict[str, dict], names: tuple) -> dict:
    return next((v for n in names for k, v in rows.items() if k.lower().strip(" +").startswith(n) and any(_n(x) for x in v.values())), {})


def cap_of(p: dict) -> float | None:
    """The market value of a company in the deep dive's shape, in the unit its tables are in (None when not known)."""
    v = next((_n(x) for k, x in (p.get("ratios") or {}).items() if str(k).lower().startswith("market cap")), None)
    if v is None or (p.get("currency") or "USD") in ("USD", "INR") or p.get("region") != "US":
        return v
    rate = _n((p.get("fx") or {}).get("rate"))
    return v / rate if rate else None


OWED = ("borrowings", "debt")
RATIOS_OF = {k: ("roce",) for k in OWED}                   # the yearly ratios of a source's own table that they are in: gone with them


def _ratio_cells(table: dict | None, cells: set) -> set:
    gone = {(w, at) for k, at in cells for w in RATIOS_OF.get(str(k).lower().strip(" +"), ())}
    return {(str(k), at) for k in ((table or {}).get("rows") or {}) for w, at in gone if str(k).lower().startswith(w)}


def _without(table: dict, gone: set, cells: set) -> dict:
    cols = [str(c) for c in table.get("cols") or []]
    keep = [i for i, c in enumerate(cols) if c not in gone]
    rows = {k: [None if (str(k), cols[i]) in cells else (v[i] if i < len(v or []) else None) for i in keep] for k, v in (table.get("rows") or {}).items()}
    return {**table, "cols": [table["cols"][i] for i in keep], "rows": rows}


def tables_checked(p: dict | None, tables: dict | None = None, cap: float | None = None) -> dict | None:
    """The company `p` with the years, quarters and amounts at the wrong scale taken out of its tables and named (`scale_left_out`, `scale_note`); `p`
    itself, unchanged, when there are none. `tables`: where its tables are, when not on `p` (a kept piece's "tables"); `cap`: its market value when
    `p` has none. Never raises."""
    try:
        t = p if tables is None else tables
        if not isinstance(t, dict):
            return p
        cap = cap or cap_of(p or {})
        new, years, quarters = {}, [], []
        stocks = _rows(t.get("balance"))
        for group in (TABLES, ("quarters",)):
            rows = {k: v for name in group for k, v in _rows(t.get(name)).items()}
            sales = _named(rows, SALES)
            if not sales:
                continue
            yearly = group is TABLES
            rest = {k: v for k, v in rows.items() if v is not sales}
            gone = periods_out(sales, rest, cap, tuple(stocks) if yearly else (), of_year=yearly)
            # one amount: of the results and the cash flows, against the balance sheet of its own year; a quarter has none of its own
            cells = amounts_out(sales, list(stocks.values()) if yearly else [], {k: v for k, v in rest.items() if k not in stocks}, gone)
            if yearly:
                owed = {k: v for k, v in stocks.items() if k.lower().strip(" +") in OWED}
                cells |= {(k, at) for k, v in owed.items() for at in debt_out(sales, v, [w for w in stocks.values() if w is not v], cap, gone)}
                cells |= _ratio_cells(t.get("ratios_table"), cells)
            if not gone and not cells:
                continue
            for name in (*group, *(WITH_YEARS if yearly else ())):
                if isinstance(t.get(name), dict) and t[name].get("cols"):
                    new[name] = _without(t[name], gone, cells)
            if yearly and gone and tables is None and isinstance(p.get("more"), dict):       # the lines beside them, one a balance sheet's year
                at = [i for i, c in enumerate((t.get("balance") or {}).get("cols") or []) if str(c) not in gone]
                new["more"] = {k: {r: [v[i] for i in at if i < len(v)] for r, v in rs.items()} if isinstance(rs, dict) else rs for k, rs in p["more"].items()}
            (years if yearly else quarters).extend(c for c in sales if c in gone)
        if not new:
            return p
        out = [*((p or {}).get("scale_left_out") or []), *years]
        out += [q for q in quarters if q not in out]
        said = {"scale_left_out": out, **({"scale_note": note(out)} if out else {})}
        return {**p, **new, **said} if tables is None else {**p, "tables": {**tables, **new}, **said}
    except Exception as e:                  # a table in a shape not known: as it was, said in the log
        print("figure scale: not checked:", type(e).__name__, str(e)[:120])
        return p


# ---------- a page's stored facts ----------
YEAR_AMOUNTS = ("profit", "debt", "cfo", "op", "interest", "dep", "pbt", "worth", "other_income", "owners")
# what a stored page works out on its latest year or its growth: not shown when that year is out (the page is built again when next opened)
ON_LATEST = ("roe", "roce", "net_margin", "gain_why", "opm", "debt", "debt_equity", "profit_ttm", "owners_ttm", "pe", "eps", "profit_usd", "sales_usd",
             "wc_table", "lender", "q")


# ...and what each single amount of that year is in, when it alone is out
WORKED_ON = {"debt": ("debt", "debt_equity", "roce"), "op": ("opm", "roce"), "dep": ("roce",),
             "interest": ("interest_cover",), "profit": ("roe", "net_margin", "gain_why", "pe", "eps", "profit_usd")}


def cap_of_facts(f: dict | None) -> float | None:
    """A stored page's market value in the unit its years are in (the currency reported in; the market value is in the market's own)."""
    cap, rate = _n((f or {}).get("market_cap")), _n(((f or {}).get("fx") or {}).get("rate"))
    return (cap / rate if rate else None) if cap and f.get("report_currency") else cap


def facts_out(f: dict | None) -> tuple[set, set]:
    """(the years, the single amounts) of a stored page's yearly figures that are at the wrong scale."""
    ys = [y for y in (f or {}).get("years") or [] if isinstance(y, dict) and str(y.get("year") or "")]
    if len(ys) < 3:
        return set(), set()
    row = lambda k: {str(y["year"]): y.get(k) for y in ys}          # noqa: E731
    sales, rows = row("sales"), {k: row(k) for k in YEAR_AMOUNTS}
    cap = cap_of_facts(f)
    held = ("debt", "worth")
    gone = periods_out(sales, rows, cap, held)
    cells = amounts_out(sales, [rows[k] for k in held], {k: v for k, v in rows.items() if k not in held}, gone)
    return gone, cells | {("debt", at) for at in debt_out(sales, rows["debt"], [rows["worth"]], cap, gone)}


def debt_now_out(f: dict | None) -> bool:
    """Whether the borrowings a stored page states on its newest balance sheet are at another scale than its years' (as debt_out judges them)."""
    ys = [y for y in (f or {}).get("years") or [] if isinstance(y, dict) and str(y.get("year") or "")]
    if len(ys) < 3 or _n(f.get("debt")) is None:
        return False
    row = {**{str(y["year"]): y.get("debt") for y in ys}, "now": f["debt"]}
    return "now" in debt_out({"now": ys[-1].get("sales")}, row, [{"now": ys[-1].get("worth")}], cap_of_facts(f))


def facts_checked(f: dict | None) -> dict | None:
    """A stored page's facts without the years and amounts at the wrong scale, and without what was worked out on them, nor the lines today's rules read
    otherwise (refigured.withheld); `f` itself when none is."""
    from . import refigured
    f = refigured.withheld(f)
    try:
        gone, cells = facts_out(f)
        now = debt_now_out(f)
    except Exception as e:
        print("figure scale: page not checked:", type(e).__name__, str(e)[:120])
        return f
    if not gone and not cells and not now:
        return f
    ys = [{**y, **{k: None for k, at in cells if at == str(y.get("year"))}} for y in f["years"] if str(y.get("year")) not in gone]
    out = {**f, "years": ys, "scale_left_out": [str(y.get("year")) for y in f["years"] if str(y.get("year")) in gone]}
    if str(f["years"][-1].get("year")) in gone:
        out.update({k: None for k in ON_LATEST if k in f}, growth={})
        out["currency_note"] = " ".join(x for x in (f.get("currency_note"), note(out["scale_left_out"])) if x)
    last = str(f["years"][-1].get("year"))
    worked = {w for k, at in cells if at == last for w in WORKED_ON.get(k, ())} | (set(WORKED_ON["debt"]) if now else set())
    out.update({k: None for k in worked if k in f})
    if any(k == "profit" for k, _at in cells) and isinstance(out.get("growth"), dict):          # a growth rate from or to that year
        out["growth"] = {k: None if k.startswith("profit") else v for k, v in out["growth"].items()}
    return out


def page_due(f: dict | None) -> bool:
    """Whether a stored page was built before this rule and has something it leaves out: that page alone is built again, when it is next opened."""
    if not isinstance(f, dict) or (f.get("scale_rule") or 0) >= RULE:
        return False
    try:
        return any(facts_out(f)) or debt_now_out(f)
    except Exception:
        return False
