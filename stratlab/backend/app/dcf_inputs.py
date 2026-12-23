"""R211 (the owner, 24 Dec: "can we give a basic editable dcf calc"): what a company's page starts its discounted cash flow calculator from:
its filed yearly sales and free cash flow, its borrowings and cash, today's price and the shares that price and the market value make. Figures as
filed only: every assumption (growth, margin, rate) is the reader's, and the sum itself is done on the page (frontend lib/dcf.ts), never stored
and never printed as StratLab's own value of a share. Pure: the caller hands the company's read and its deep view."""
from __future__ import annotations

YEARS_KEPT = 5
LENDER = ("A bank, lender or insurer isn't valued on free cash flow: its cash flow moves with its loans and deposits. The inputs under \"What the "
          "price assumes\" in its full analysis start from its book value instead.")
CURRENCY = "It files its accounts in {filed} and its share trades in {price}, so the two can't be set against each other here."
NO_CASH = "Its yearly free cash flow isn't stored, so there is nothing to start from."
NO_PRICE = "Its price or market value isn't stored just now, so there is nothing to set a value against."


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None


def cash_of(p: dict) -> float | None:
    """The latest balance sheet's cash (India: the breakdown's "Cash Equivalents" row; the US: the SEC's "Cash"), None when not read."""
    rows = ((p or {}).get("balance") or {}).get("rows") or {}
    for name in ("Cash Equivalents", "Cash"):
        xs = rows.get(name)
        if isinstance(xs, (list, tuple)) and xs and _num(xs[-1]) is not None:
            return _num(xs[-1])
    return None


def inputs(p: dict, view: dict) -> dict:
    """{"ok": True, the figures} or {"ok": False, "why"} for one company: `p` its read, `view` main.deep_view's answer (same figures, same price)."""
    n, snap = view.get("numbers") or {}, view.get("snapshot") or {}
    base = {"symbol": view.get("symbol"), "region": view.get("region"), "name": view.get("name"), "currency": view.get("currency"),
            "unit": n.get("unit") or ""}

    def no(why: str) -> dict:
        return {**base, "ok": False, "why": why}
    if n.get("bank"):
        return no(LENDER)
    if (view.get("reporting_currency") or base["currency"]) != base["currency"]:
        return no(CURRENCY.format(filed=view["reporting_currency"], price=base["currency"]))
    years = [{"year": y.get("year"), "sales": _num(y.get("sales")), "fcf": _num(y.get("fcf"))} for y in n.get("years") or [] if isinstance(y, dict)]
    years = years[-YEARS_KEPT:]
    if not years or not (years[-1]["sales"] or 0) > 0 or not any(y["fcf"] is not None and (y["sales"] or 0) > 0 for y in years[-3:]):
        return no(NO_CASH)
    price, cap = _num(snap.get("price")), _num(snap.get("market_cap_cr"))
    if not price or not cap or price <= 0 or cap <= 0:
        return no(snap.get("cap_note") or NO_PRICE)
    last = (n.get("years") or [])[-1]
    return {**base, "ok": True, "years": years, "price": price, "price_at": view.get("price_at"), "market_cap": cap, "shares": cap / price,
            "debt": _num(last.get("debt")), "cash": cash_of(p), "capex_estimated": not n.get("capex_reported")}
