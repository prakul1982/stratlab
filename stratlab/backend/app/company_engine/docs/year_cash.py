"""rel247: a year's cash by where it came from and where it went (the company deck's cash page), worked out here and nowhere else from the year's own
filed cash flow: cash from operations, the equipment bought (capex), what else was invested or cashed in (cash from investing with the capex taken
out), what lenders and shareholders put in or were paid (cash from financing), and what was added to or drawn from the cash held, the sum of the
three filed totals. With the last two totals not stored it is the shorter story the filings still tell: cash from operations, the equipment bought,
and what was left over or had to be found (free cash flow); with no capex either, how
the year's profit became its cash: the profit or the loss, the wear of equipment and what else moved between them.

`parts(model, year)`: [{"side": "in" | "out", "key", "name", "text", "ref"}], each amount's id. Ids: "yc:<part>@<year label>" (a size, never below
nil); "yc:in@<year label>" is the cash that came in, the one total on the page."""
from __future__ import annotations

from ..contracts import CompanyModel
from .per100 import _line

TINY = 0.004                    # a flow under this share of the year's cash is no band of its own; it is still in the table under the picture
KEYS = {                        # key: (side "in" name, words, side "out" name, words)
    "operations": ("Made by the business", "cash from operations", "Used by the business", "cash its operations took"),
    "other": ("Investments cashed in", "investments sold, and interest and dividends received", "Put into investments", "investments and deposits made"),
    "funding": ("Raised", "from lenders and shareholders", "Paid to lenders and shareholders", "loans and leases repaid, interest and dividends"),
    "capex": ("", "", "Equipment and buildings", "capital spending"),
    "invested": ("Investments cashed in", "from investing", "Invested", "equipment and investments"),
    "held": ("Drawn from its cash", "cash it held before the year", "Added to its cash", "held at the year's end"),
    "earned": ("Net profit", "what the year earned", "Net loss", "what the year lost"),
    "wear": ("Wear of equipment", "a cost that took no cash", "", ""),
    "timing": ("Other items and timing", "costs that took no cash, and bills still to pay", "Other items and timing", "income that brought no cash, and bills still to collect"),
    "made": ("Cash its operations took", "cash from operations, below nil", "Cash made by the business", "cash from operations"),
    "left": ("Found elsewhere", "from loans, new shares or cash held", "Left over", "free cash flow"),
}


def flows(model: CompanyModel, year: str) -> dict[str, float]:
    """{part: its amount, above nil for cash that came in}; {} with no cash from operations or nothing to set beside it."""
    cfo, cfi, cff, capex = (_line(model, k, year) for k in ("cfo", "cfi", "cff", "capex"))
    if cfo is None:
        return {}
    if capex is not None and capex < 0:
        capex = -capex
    if cfi is not None and cff is not None:
        out = {"operations": cfo, "funding": cff, "held": -(cfo + cfi + cff)}
        return {**out, "capex": -capex, "other": cfi + capex} if capex is not None else {**out, "invested": cfi}
    if capex is not None:
        return {"operations": cfo, "capex": -capex, "left": -(cfo - capex)}
    profit, dep = _line(model, "profit", year), _line(model, "dep", year)      # nothing of where the cash went: how the year's profit became its cash
    if profit is None:
        return {}
    dep = dep if dep and dep > 0 else 0.0
    return {"earned": profit, "wear": dep, "timing": cfo - profit - dep, "made": -cfo}


def parts(model: CompanyModel, year: str) -> list[dict]:
    got = {k: v for k, v in flows(model, year).items() if v}
    whole = sum(v for v in got.values() if v > 0)
    from ...theme_engine.docs import fmt
    from .refs import amount_unit
    said = lambda v: fmt.amount(v, amount_unit(model))          # noqa: E731
    # ov r1 (ITC: ₹18,464 cr beside "Cash that came in ₹18,468 cr"): a tiny flow goes without a band only where the total prints the same without it
    got = {k: v for k, v in got.items() if whole and (abs(v) >= TINY * whole or said(whole) != said(whole - abs(v)))}
    order = ("earned", "wear", "timing", "made", "operations", "other", "invested", "funding", "left", "held", "capex")
    out = []
    for k in sorted(got, key=lambda k: (k == "held", -abs(got[k]) if k != "operations" else -float("inf"), order.index(k))):
        side = "in" if got[k] > 0 else "out"
        name, words = KEYS[k][0:2] if side == "in" else KEYS[k][2:4]
        out.append({"side": side, "key": "burn" if k == "operations" and side == "out" else "gap" if k == "left" and side == "in" or k == "earned" and side == "out" or k == "made" and side == "in" else k,
                    "name": name, "text": words, "ref": f"yc:{k}@{year}"})
    return out if {p["side"] for p in out} == {"in", "out"} else []


def value(model: CompanyModel, key: str, year: str) -> float | None:
    got = flows(model, year)
    if key == "in":
        return sum(v for v in got.values() if v > 0) or None
    return abs(got[key]) if key in got else None
