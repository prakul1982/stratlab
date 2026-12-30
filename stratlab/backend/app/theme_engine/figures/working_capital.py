"""Working-capital days and fixed assets (plan 3.4, lens185), read from what the stored page keeps.

Release 3 keeps the fundamentals page's Ratios table on the page (stock_pages.kept_ratios -> facts["wc_table"]: the debtor, inventory and
payable days, the cash conversion cycle and working-capital days as the source states them, and the balance sheet's fixed assets and the
year's sales on the same year columns). Each figure is a FigureValue of the latest year that states it, with that year's period end, the
page as its source, and F7's plausible range (kpi_catalog): outside it the figure is kept for display in state "check", never counted.
Nothing is worked out but fixed-assets turnover (the year's sales over the same year's fixed assets, said in its flags).

A page that keeps no table (a page built before release 3, a lender's page, a US page with no days rows) gives "unavailable" with why; a lender's
working capital is "n.a." (its loans are its business). The flat "ratios" shape release 1 read is still read when a page holds it."""
from __future__ import annotations

from ...stock_pages import whole_cycles
from ..contracts import FigureValue, Period, SourceRef
from . import kpi_catalog as K
from .rows import period_end

KEYS = (("inventory_days", "days"), ("receivable_days", "days"), ("payable_days", "days"), ("ccc", "days"), ("fixed_assets", "amt"))
EXTRA_KEYS = ("wc_days", "fixed_asset_turnover")         # release 3: beside KEYS in CompanyFigures.working_capital (with_extra)
NOT_KEPT = "not stored: the page was built before it kept the Ratios table, or the source's Ratios table has no such row"


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def table(facts: dict | None) -> dict | None:
    t = (facts or {}).get("wc_table")
    if not (isinstance(t, dict) and isinstance(t.get("rows"), dict) and t.get("cols")):
        return None
    return {**t, "rows": {**t["rows"], "ccc": whole_cycles(t["rows"])}} if t["rows"].get("ccc") else t       # a page stored before the rule too


def _latest(t: dict, key: str) -> tuple[float | None, str]:
    """(the latest year's value of a row, that year's label); (None, "") when the row states none."""
    vals = list((t.get("rows") or {}).get(key) or [])
    cols = [str(c) for c in t.get("cols") or []]
    for i in range(min(len(vals), len(cols)) - 1, -1, -1):
        v = _n(vals[i])
        if v is not None:
            return v, cols[i]
    return None, ""


def _src(src: SourceRef, key: str) -> SourceRef:
    return src.model_copy(update={"kind": "page", "ref": f"{src.ref}:ratios:{key}" if src.ref else f"ratios:{key}"})


def _fv(key: str, v: float | None, year: str, src: SourceRef, unit: str, flags: list[str] | None = None, lender: bool = False) -> FigureValue:
    per = Period(label=year, end=period_end(year), months=12) if year else Period()
    if lender:
        return FigureValue(key=key, unit=unit, state="n.a.", flags=["a lender: its loans and deposits are its business, not working capital"],
                           source=src, period=per)
    if v is None:
        return FigureValue(key=key, unit=unit, state="unavailable", flags=[NOT_KEPT], source=src, period=per)
    return K.checked(FigureValue(key=key, value=v, unit=unit, period=per, state="ok", flags=list(flags or []), source=src))


def working_capital(facts: dict | None, src: SourceRef, unit: str = "", lender: bool = False, rate: float | None = 1.0) -> dict[str, FigureValue]:
    """{inventory_days, receivable_days, payable_days, ccc, fixed_assets}: each of the latest year that states it. `unit` is the page's
    money unit (fixed assets); `rate` turns the page's money into the theme's currency (None: no rate, fixed assets unavailable)."""
    t = table(facts)
    flat = (facts or {}).get("ratios") if isinstance((facts or {}).get("ratios"), dict) else {}
    out = {}
    for k, u in KEYS:
        un = "days" if u == "days" else unit
        if t is not None:
            v, year = _latest(t, "fixed_assets" if k == "fixed_assets" else k)
            if k == "fixed_assets" and v is not None:
                v = None if rate is None else v * rate
            out[k] = _fv(k, v, year, _src(src, k), un, lender=lender)
            continue
        v = _n(flat.get(k))
        if lender:
            out[k] = _fv(k, None, "", src, un, lender=True)
        elif v is None:
            out[k] = FigureValue(key=k, unit=un, state="unavailable", period=Period(label=str(flat.get("year") or "")), source=src,
                                 flags=["not stored until the Ratios table is kept (release 3)"])
        else:
            out[k] = K.checked(FigureValue(key=k, value=v, unit=un, state="ok", period=Period(label=str(flat.get("year") or "")), source=src))
    return out


def extra(facts: dict | None, src: SourceRef, lender: bool = False) -> dict[str, FigureValue]:
    """{wc_days, fixed_asset_turnover}: working-capital days as the source states them, and fixed-assets turnover (sales over fixed assets of
    the same year: never a year's sales over another year's assets)."""
    t = table(facts)
    if t is None:
        return {k: _fv(k, None, "", src, "days" if k == "wc_days" else "x", lender=lender) for k in EXTRA_KEYS}
    out = {"wc_days": _fv("wc_days", *_latest(t, "wc_days"), _src(src, "wc_days"), "days", lender=lender)}
    sales = list(t["rows"].get("sales") or [])
    fa = list(t["rows"].get("fixed_assets") or [])
    cols = [str(c) for c in t["cols"]]
    turn, year = None, ""
    for i in range(min(len(sales), len(fa), len(cols)) - 1, -1, -1):
        s, a = _n(sales[i]), _n(fa[i])
        if s is not None and a is not None and a > 0:
            turn, year = round(s / a, 4), cols[i]
            break
    out["fixed_asset_turnover"] = _fv("fixed_asset_turnover", turn, year, _src(src, "fixed_asset_turnover"), "x",
                                      ["worked out: the year's sales over the same year's fixed assets"], lender=lender)
    return out


def history(facts: dict | None, src: SourceRef, lender: bool = False) -> dict[str, list[FigureValue]]:
    """Each days row by year, oldest first (the kept years), for a working-capital trend; {} with no table or for a lender."""
    t = table(facts)
    if t is None or lender:
        return {}
    cols = [str(c) for c in t["cols"]]
    out = {}
    for k in ("receivable_days", "inventory_days", "payable_days", "ccc", "wc_days"):
        vals = list(t["rows"].get(k) or [])
        if any(_n(v) is not None for v in vals):
            out[k] = [_fv(k, _n(vals[i]) if i < len(vals) else None, c, _src(src, k), "days") for i, c in enumerate(cols)]
    return out


def us_fallback(wc: dict[str, FigureValue], us: dict[str, FigureValue]) -> dict[str, FigureValue]:
    """A US company's inventory days from its SEC filings (sector_metrics, the "us" group) where its page keeps none: the filed figure, with
    its own source and period."""
    have, got = wc.get("inventory_days"), us.get("inventory_days")
    if got is None or got.value is None or (have is not None and have.state == "ok"):
        return wc
    return {**wc, "inventory_days": K.checked(got.model_copy(update={"key": "inventory_days", "unit": "days", "flags": [*got.flags,
                                                                                                                       "from the SEC filings"]}))}
