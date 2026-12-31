"""R211 (the owner, 24 Dec: "can we give a basic editable dcf calc"): what a company's page starts its discounted cash flow calculator from:
its filed yearly sales and free cash flow, its borrowings and cash, today's price and the shares that price and the market value make. Figures as
filed only (rel217: with the lines its full view builds a cash flow from: EBITDA, depreciation, the tax rate, capital spending, interest, borrowings and
working capital days a year): every assumption (growth, margin, rate) is the reader's, and the sum itself is done on the page (frontend lib/dcf.ts), never stored
and never printed as StratLab's own value of a share. Pure: the caller hands the company's read and its deep view."""
from __future__ import annotations

from . import data_rules
from .latest_figures import balance_now, cash_in_hand, twelve_months

YEARS_KEPT = 5
NO_BOOK = ("A bank, lender or insurer is set against its book value, not its cash flow (which moves with its loans and deposits), and its yearly "
           "book value isn't stored, so there is nothing to start from.")
CURRENCY = "It files its accounts in {filed} and its share trades in {price}, so the two can't be set against each other here."
NO_SALES = "Its yearly sales aren't stored, so there is nothing to start from."
NO_PRICE = "Its {what} isn't stored just now, so there is nothing to set a value against."


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def no_price(price: float | None, cap: float | None) -> str:
    """Which of the two is missing: the page shows a stored price a few lines above, and "its price or market value isn't stored" read as if it had none."""
    gone = [w for w, v in (("price", price), ("market value", cap)) if not v or v <= 0]
    return NO_PRICE.format(what=" or ".join(gone or ["price"]))


def cash_of(p: dict) -> float | None:
    """The latest balance sheet's cash (India: the breakdown's "Cash Equivalents" row; the US: the SEC's "Cash"), None when not read."""
    rows = ((p or {}).get("balance") or {}).get("rows") or {}
    for name in ("Cash Equivalents", "Cash"):
        xs = rows.get(name)
        if isinstance(xs, (list, tuple)) and xs and _num(xs[-1]) is not None:
            return _num(xs[-1])
    return None


def wc_days(p: dict) -> dict[str, float]:
    """The working capital days its ratios table states, by year ("Mar 2026" -> -29.0); {} where it has none (a US company)."""
    t = (p or {}).get("ratios_table") or {}
    xs = next((v for k, v in (t.get("rows") or {}).items() if str(k).strip().lower().startswith("working capital days")), None) or []
    return {str(c).strip(): got for c, v in zip(t.get("cols") or [], xs) if (got := _num(v)) is not None}


def _year(y: dict, days: dict[str, float]) -> dict:
    """One filed year. EBITDA as filed, else sales times the stated operating margin."""
    sales, op, opm = (_num(y.get(k)) for k in ("sales", "op", "opm"))
    if op is None and sales is not None and opm is not None:
        op = round(sales * opm / 100, 1)
    return {"year": y.get("year"), "sales": sales, "fcf": _num(y.get("fcf")), "op": op,
            **{k: _num(y.get(k)) for k in ("dep", "tax_pct", "capex", "interest", "debt")}, "wc_days": days.get(str(y.get("year") or "").strip())}


def book_years(years: list) -> list[dict]:
    """Release 226 (the investor review: the tab was a dead end on every bank): a lender's filed years as its own sum needs them, the book value
    (net worth) and the return on equity the pages show (screener.roe_by_year)."""
    return [{"year": y.get("year"), "worth": _num(y.get("worth")), "roe": _num(y.get("roe"))} for y in years or [] if isinstance(y, dict)][-YEARS_KEPT:]


def inputs(p: dict, view: dict) -> dict:
    """{"ok": True, the figures} or {"ok": False, "why"} for one company: `p` its read, `view` main.deep_view's answer (same figures, same price)."""
    n, snap = view.get("numbers") or {}, view.get("snapshot") or {}
    base = {"symbol": view.get("symbol"), "region": view.get("region"), "name": view.get("name"), "currency": view.get("currency"),
            "unit": n.get("unit") or ""}

    def no(why: str) -> dict:
        return {**base, "ok": False, "why": why}
    if (view.get("reporting_currency") or base["currency"]) != base["currency"]:
        return no(CURRENCY.format(filed=view["reporting_currency"], price=base["currency"]))
    price, cap = _num(snap.get("price")), _num(snap.get("market_cap_cr"))
    if n.get("bank"):
        # the Excel model's rule (company_engine/docs/workbook_dcf.py basic_book): book value, and what it earns above the cost of equity
        own = book_years(n.get("years"))
        if not own or not (own[-1]["worth"] or 0) > 0:
            return no(NO_BOOK)
        if not price or not cap or price <= 0 or cap <= 0:
            return no(snap.get("cap_note") or no_price(price, cap))
        return {**base, "ok": True, "basis": "book", "growth_note": data_rules.growth_means("cash", book=True), "years": own, "price": price, "price_at": view.get("price_at"), "market_cap": cap, "shares": cap / price}
    days = wc_days(p)
    # rel225 (the page said Microsoft's tax rate "isn't stored" where the Excel model used its 18.4%): a US company's tax rate and interest are kept
    # beside its table (sec.more_lines), and both start from them
    more = ((p or {}).get("more") or {}).get("pl") or {}
    cols = [str(c).strip() for c in ((p or {}).get("pl") or {}).get("cols") or []]
    def filled(y: dict) -> dict:
        i = cols.index(str(y.get("year")).strip()) if str(y.get("year")).strip() in cols else -1
        at = lambda k: _num((more.get(k) or [])[i]) if 0 <= i < len(more.get(k) or []) else None          # noqa: E731
        return {**y, **{k: at(row) for k, row in (("tax_pct", "Tax %"), ("interest", "Interest")) if _num(y.get(k)) is None and at(row) is not None}}
    years = [_year(filled(y), days) for y in n.get("years") or [] if isinstance(y, dict)][-YEARS_KEPT:]
    # rel217: a company with sales and no free cash flow stored starts from a round share of sales, said so on the page (lib/dcf.ts)
    if not years or not (years[-1]["sales"] or 0) > 0:
        return no(NO_SALES)
    if not price or not cap or price <= 0 or cap <= 0:
        return no(snap.get("cap_note") or no_price(price, cap))
    last = (n.get("years") or [])[-1]
    # rel225: from the newest figures filed, each dated: the last four quarters' sales where they are newer than the year's, and one balance sheet's
    # borrowings, cash and short-term investments (the price is today's, so the sum starts from as near today as the filings do)
    ttm, now = twelve_months(p), balance_now(p)
    if now and _num(now.get("debt")) is not None:
        owed, held = _num(now["debt"]), cash_in_hand(now)
        dated = {"balance_at": now["at"], **({"investments": now["short_term_investments"]} if _num(now.get("short_term_investments")) else {}),
                 # Release 236 (TCS: ₹33,988 crore of investments in neither the sum nor the words beside it): named, and the reader's to count, as in Excel
                 **({"other_investments": other} if (other := _num(now.get("other_investments"))) else {})}
    else:
        owed, held, dated = _num(last.get("debt")), cash_of(p), {}
    return {**base, "ok": True, "growth_note": data_rules.growth_means("cash"), **({"now": ttm} if ttm else {}), **dated, "years": years, "price": price, "price_at": view.get("price_at"), "market_cap": cap, "shares": cap / price,
            "debt": owed, "cash": held, **({"capex_note": n["capex_note"]} if n.get("capex_note") else {})}
