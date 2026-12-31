"""deck241: a year's sales in a hundred parts (the company deck's coins page: "Of every ₹100 TCS bills, it keeps ₹18.50").

Worked out here and nowhere else, from the year's own filed lines: `parts(model, year)` splits sales into running costs, what wears out and
interest, tax, and the net profit kept, each filed amount over filed sales. The split is given only when the filed lines add up to the
filed profit before tax (or, for a US account, to the net profit) and no part is below nil; else the net profit stands beside everything else in
one part (rel247). A loss year is split by `spent`. Other income is not a part of sales: it is taken off the running costs, and the part's name says so.

Ids: "per100:<part>@<year label>" (a part), "per100:all@<year label>" (the hundred), "per100:peers" (the peers' median net margin: what
the middle one of them keeps of a hundred)."""
from __future__ import annotations

from ...theme_engine.docs.fmt import _half_up
from ...theme_engine.viz.waterfall import TOL
from ..contracts import CompanyModel

ALL = "all"
MOST_OUTSIDE = 0.5              # the share of a year's profit before tax that other income and one-offs may make before "it keeps ₹x of every ₹100" is untrue of its sales
TAX_NEAR = 1.0                  # points: how near the filed tax rate the step from profit before tax to net profit is to be called tax alone


AFTER_TAX = 0.25                # the share of a year's net profit added after its profit before tax that makes the year not its operations' alone
ROUNDING = 3.0                  # six lines each filed to the whole crore (or million) may miss their total by this much, half a unit a line
SMALL = 0.0005                  # and never by more than this share of sales (a twentieth of a part in a hundred)


def _adds(rest: float, lines: list[float], sales: float) -> bool:
    """Whether filed lines add up to their filed total: within the bridge's own tolerance, or, when every line is filed as a whole number,
    within what that rounding can leave (the live HDFCBANK, APOLLOHOSP and ULTRACEMCO: one crore out of a lakh crore)."""
    whole = all(float(x).is_integer() for x in lines)
    return abs(rest) <= TOL or (whole and abs(rest) <= min(ROUNDING, SMALL * sales))


def _line(model: CompanyModel, line: str, year: str) -> float | None:
    from . import refs as R
    try:
        r = R.resolve(model, f"st:{line}@{year}")
    except R.UnknownRef:
        return None
    return float(r.value) if r.state == "ok" and isinstance(r.value, (int, float)) and not isinstance(r.value, bool) else None


def _fin(model: CompanyModel) -> bool:
    from .sections.base import INSURERS, LENDERS
    fam = model.header.family or model.lens.family
    return fam in LENDERS or fam in INSURERS


def outside(model: CompanyModel, year: str) -> str:
    """ov r1 (Vodafone Idea's year to Mar 2026: "Of every ₹100 it bills, it keeps ₹77.00", its ₹34,552 crore of profit made by ₹59,292 crore of other
    income and one-offs): whether a year's profit is what came from outside the business and not kept from its sales: "other_income" when that line is
    at least the whole profit before tax, "other_most" when it is MOST_OUTSIDE of it or more (TajGVK: "it keeps ₹80.71", ₹291 crore of its ₹427 crore
    before tax), "after_tax" when a quarter or more of the net profit was added after the profit before tax (Alembic: ₹317 crore of ₹149 crore before
    tax, on ₹240 crore of sales: its associates'), "ebitda" when the net profit is above the operating profit, "sales" when, with no operating profit
    stored either, it is above the year's sales; "" else. A lender's or an insurer's other income is its business. The coins, the cover and the account's page all ask here."""
    if not year or _fin(model):
        return ""
    v = {k: _line(model, k, year) for k in ("other_income", "pbt", "profit", "ebitda", "sales")}
    if (v["profit"] or 0) <= 0:
        return ""
    if v["pbt"] is not None:
        if v["other_income"] is not None and v["other_income"] >= v["pbt"] > 0:
            return "other_income"
        if v["other_income"] is not None and v["pbt"] > 0 and v["other_income"] >= MOST_OUTSIDE * v["pbt"]:
            return "other_most"
        if v["profit"] - max(v["pbt"], 0.0) >= AFTER_TAX * v["profit"]:
            return "after_tax"
    if v["ebitda"] is not None:
        return "ebitda" if v["profit"] > v["ebitda"] else ""
    return "sales" if v["sales"] is not None and v["profit"] > v["sales"] else ""


def lost_outside(model: CompanyModel, year: str) -> bool:
    """ov r28 (Cannae Holdings: "For every $100 it bills, it spends $221.20", its operating costs $125 of each $100 and most of the $513 m lost on what it holds):
    whether half of a year's loss or more is neither running costs, wear nor interest by the filed lines, so that it was lost and not spent. A lender's or
    an insurer's costs are its own."""
    v = {k: _line(model, k, year) for k in ("ebitda", "profit", "dep", "interest")}
    if _fin(model) or v["ebitda"] is None or (v["profit"] or 0) >= 0:
        return False
    return v["ebitda"] - v["profit"] - (v["dep"] or 0.0) - (v["interest"] or 0.0) >= MOST_OUTSIDE * -v["profit"]


def credit(model: CompanyModel, year: str) -> str:
    """What stands between a profit before tax and a net profit above it, in words: a tax credit where the filed rate is below nil, the share of
    associated companies' profit where a tax was paid all the same, and either where no rate is filed."""
    rate = _line(model, "tax_pct", year)
    return "a tax credit or associates' profit" if rate is None or rate == 0 else "a tax credit" if rate < 0 else "a share of associates' profit"


def _two(model: CompanyModel, year: str, lost: bool) -> list[dict]:
    """rel247: the split when the lines between sales and net profit are not all filed, or do not add up: the net profit, and everything else in one."""
    sales, profit = (_line(model, k, year) for k in ("sales", "profit")) if year else (None, None)
    if not sales or sales <= 0 or profit is None or not (profit < 0 if lost else 0 < profit < sales):
        return []
    # (two parts that end in half a hundredth each would print as 100.01)
    kept = float(_half_up(profit / sales * 100.0, 2))
    what = "costs, losses and tax" if lost and lost_outside(model, year) else "costs and tax"
    rest = {"key": "costs", "name": f"All its {what}, less any other income", "value": 100.0 - kept}
    return [rest] if lost else [rest, {"key": "profit", "name": "Profit kept", "value": kept}]


def parts(model: CompanyModel, year: str) -> list[dict]:
    """[{"key", "name", "value" (of a hundred of sales)}], the running costs first and the profit kept last; [] when there is no split."""
    return [] if outside(model, year) else _parts(model, year) or _two(model, year, False)


def spent(model: CompanyModel, year: str) -> list[dict]:
    """rel247 (IndiGo's year to Mar 2026: a loss, so no coins at all): a loss year's split: what the company spent for each hundred of its sales, the
    same filed lines over the same filed sales, their sum past a hundred by the loss. [] when the year made a profit."""
    return _spent(model, year) or _two(model, year, True)


def _whole(out: list, sales: float, total: float) -> list[dict]:
    """The parts of a hundred of sales as they are printed (two decimals), which add up to `total` for whoever adds them (ov r1, HBG Hotels: "₹9.83, ₹12.39, ₹3.35
    and ₹74.47" came to ₹100.04: the filed lines miss their total by their own rounding, and each part was rounded apart). The running costs, first in the
    list and by far the largest, are what is left after the others."""
    got = [{"key": k, "name": n, "value": x / sales * 100.0} for k, n, x in out if x / sales * 100.0 >= 0.005]
    if got and got[0]["key"] == "costs":
        # (Snail: "$120.89, $0.31 and $12.33" under $133.52: Python rounds a half to the even digit, the printed figure rounds it up)
        got[0]["value"] = float(_half_up(total, 2) - sum(_half_up(p["value"], 2) for p in got[1:]))
    return got


def _parts(model: CompanyModel, year: str) -> list[dict]:
    if not year:
        return []
    fin, us = _fin(model), model.header.region == "US"
    v = {k: _line(model, k, year) for k in ("sales", "expenses", "ebitda", "other_income", "dep", "interest", "pbt", "profit", "after_ebitda")}
    sales, profit = v["sales"], v["profit"]
    if not sales or sales <= 0 or profit is None or profit <= 0:
        return []
    costs = v["expenses"]
    if costs is None and v["ebitda"] is not None and not fin:          # the costs line is not stored: sales less the operating profit
        costs = sales - v["ebitda"]
    if costs is None:
        return []
    dep = v["dep"] or 0.0
    if v["pbt"] is not None:
        interest, other = v["interest"] or 0.0, v["other_income"] or 0.0
        if not _adds(sales - costs + other - dep - interest - v["pbt"], [sales, costs, other, dep, interest, v["pbt"]], sales):
            return []
        tax = v["pbt"] - profit
        name = "Running costs"
        wear, wname = dep, "Wear of equipment"
        if other > 0:
            costs, name = costs - other, "Running costs, less other income"
        elif other < 0:                                                # the other-income line holds a one-off loss
            wear, wname = wear - other, "Wear of equipment, and one-offs"
        out = [("costs", name, costs)]
        if tax < 0:                                                    # a tax credit: it lowers the costs, and is named there
            out[0] = ("costs", name + (" and " if other > 0 else ", less ") + credit(model, year), costs + tax)
            tax = 0.0
        if fin:
            out += [("tax", _tax_name(model, year, v["pbt"], profit), tax), ("wear", wname, wear), ("interest", "Interest paid", interest)]
        else:
            both = "Wear of equipment, interest and one-offs" if other < 0 and interest else "Wear of equipment, and interest" if interest and wear \
                else "Interest" if interest else wname
            out += [("tax", _tax_name(model, year, v["pbt"], profit), tax), ("wear", both, wear + interest)]
    elif us and not fin and v["after_ebitda"] is not None:
        rest = v["after_ebitda"]
        if not _adds(sales - costs - dep - rest - profit, [sales, costs, dep, rest, profit], sales):
            return []
        out = [("costs", "Running costs", costs), ("items", "Interest, tax and other items", rest), ("wear", "Wear of equipment", dep)]
    else:
        return []
    out.append(("profit", "Profit kept", profit))
    if any(x < 0 for _k, _n, x in out) or out[0][2] <= 0:
        return []
    return _whole(out, sales, 100.0)


def _spent(model: CompanyModel, year: str) -> list[dict]:
    """A loss year's split by its filed lines; [] when they do not add up to the filed loss, or a part is below nil."""
    if not year:
        return []
    fin, us = _fin(model), model.header.region == "US"
    v = {k: _line(model, k, year) for k in ("sales", "expenses", "ebitda", "other_income", "dep", "interest", "pbt", "profit", "after_ebitda")}
    sales, profit = v["sales"], v["profit"]
    if not sales or sales <= 0 or profit is None or profit >= 0:
        return []
    costs = v["expenses"]
    if costs is None and v["ebitda"] is not None and not fin:
        costs = sales - v["ebitda"]
    if costs is None:
        return []
    dep = v["dep"] or 0.0
    if v["pbt"] is not None:
        interest, other = v["interest"] or 0.0, v["other_income"] or 0.0
        if not _adds(sales - costs + other - dep - interest - v["pbt"], [sales, costs, other, dep, interest, v["pbt"]], sales):
            return []
        tax, name, wname = v["pbt"] - profit, "Running costs", "Wear of equipment"
        if other > 0:
            costs, name = costs - other, "Running costs, less other income"
        elif other < 0:
            dep, wname = dep - other, "Wear of equipment, and one-offs"
        if tax < 0:
            costs, name, tax = costs + tax, name + (" and " if other > 0 else ", less ") + credit(model, year), 0.0
        both = ("Wear of equipment, interest and one-offs" if other < 0 else "Wear of equipment, and interest") if interest and dep \
            else "Interest" if interest else wname
        rate = _line(model, "tax_pct", year)            # a loss before tax and a tax still paid: the filed rate is said without its sign
        tname = "Tax" if rate is None or not v["pbt"] or abs(abs(tax / v["pbt"] * 100.0) - abs(rate)) <= TAX_NEAR else "Tax, and others' share of the profit"
        out = [("costs", name, costs), ("wear", both, dep + interest), ("tax", tname, tax)]
    elif us and not fin and v["after_ebitda"] is not None:
        rest = v["after_ebitda"]
        if not _adds(sales - costs - dep - rest - profit, [sales, costs, dep, rest, profit], sales):
            return []
        out = [("costs", "Running costs", costs), ("wear", "Wear of equipment", dep), ("items", "Interest, tax and other items", rest)]
    else:
        return []
    if any(x < 0 for _k, _n, x in out) or out[0][2] <= 0:
        return []
    return _whole(out, sales, 100.0 + float(_half_up(-profit / sales * 100.0, 2)))


def _tax_name(model: CompanyModel, year: str, pbt: float, profit: float) -> str:
    """"Tax" when the step from profit before tax to net profit is the filed tax rate's; else it holds more than tax (a minority's share)."""
    rate = _line(model, "tax_pct", year)
    return "Tax" if rate is None or not pbt or abs((pbt - profit) / pbt * 100.0 - rate) <= TAX_NEAR else "Tax, and others' share of the profit"


def value(model: CompanyModel, key: str, year: str) -> float | None:
    split = parts(model, year)
    if split:
        return 100.0 if key == ALL else next((p["value"] for p in split if p["key"] == key), None)
    lost = spent(model, year)               # a loss year: "spent" its costs together, "short" how far they pass the hundred
    if not lost:
        return None
    total = float(sum(_half_up(p["value"], 2) for p in lost))         # what the printed parts add up to
    return {ALL: 100.0, "spent": total, "short": total - 100.0}.get(key, next((p["value"] for p in lost if p["key"] == key), None))
