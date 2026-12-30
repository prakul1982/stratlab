"""B: one company's row and its figures with states (plan 3.3: theme_data company_row, validate_row, verify_net, verify_ebitda, one_off,
distress_of, capital_*, at_close and page_shares move here).

Release 1 calls the v1 functions (theme_data.company_row runs validate_row, verify_net and verify_ebitda; sector_metrics.apply adds a filer's
sector figures) rather than copying them, so v1 and v2 read a company's year the same way while both run; release 3 moves their bodies here
when v1 is removed. What is new is the output: every figure becomes a FigureValue with one state, decided once here, that every aggregate and
renderer obeys (only "ok" is counted). Nothing here reads a store or another theme."""
from __future__ import annotations

import copy
import re
from calendar import monthrange
from datetime import date

from ..contracts import FigureValue, Fx, Period, SourceRef

FIGURE_KEYS = ("revenue", "profit", "other_income", "ebitda", "net", "roce", "roe", "pe", "pb", "ev_ebitda", "cap", "div_yield", "debt_equity",
               "debt_ebitda", "cfo_to_profit", "interest_cover", "sales_1y", "sales_3y", "sales_5y", "profit_1y", "profit_3y", "profit_5y")
LENDER_ROW_KEYS = ("nii_assets", "roa", "gnpa", "nnpa", "nii_growth", "deposit_growth")
NOT_FOR_LENDERS = ("ebitda", "roce", "interest_cover", "debt_equity", "ev_ebitda", "debt_ebitda")
AMOUNTS = ("revenue", "profit", "other_income", "cap")
HISTORY_KEYS = (("sales", "sales"), ("profit", "profit"), ("opm", "ebitda"), ("debt", "debt"), ("cfo", "cfo"), ("capex_pct_sales", "capex_pct_sales"))
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_LABEL = re.compile(r"\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{4})")


def period_end(label) -> str | None:
    """"Mar 2026" -> "2026-03-31" (the period's last day); None when the label names no month and year."""
    m = _LABEL.match(str(label or ""))
    if not m or m.group(1).lower() not in MONTHS:
        return None
    y, mo = int(m.group(2)), MONTHS[m.group(1).lower()]
    return date(y, mo, monthrange(y, mo)[1]).isoformat()


def row_of(region: str, symbol: str, facts: dict | None) -> dict | None:
    """The v1 company row, validated (theme_data.company_row), on a copy of the facts: None when the page holds nothing to show."""
    from ...intel import theme_data
    if not isinstance(facts, dict) or not facts:
        return None
    return theme_data.company_row(region, symbol, copy.deepcopy(facts))


def with_sector(region: str, row: dict, piece: dict | None) -> dict:
    """The row with its filed sector figures (sector_metrics.apply, the v1 rule), on a copy."""
    from ...intel import sector_metrics
    row = copy.deepcopy(row)
    sector_metrics.apply(row, piece)
    if sector_metrics.stale_for_revenue(row, piece):
        sector_metrics.withhold_shares(row)
    return row


def with_distress(row: dict, about: str | None) -> dict:
    from ...intel import theme_data
    r = {**row, "what": about or row.get("what") or ""}
    why = theme_data.distress_of(r)
    return {**row, **({"distress": why} if why else {})}


def _unit(key: str, row: dict) -> str:
    from ...intel import metric_registry as registry
    m = registry.BY_ID.get(key)
    u = m.unit if m else ("amt" if key in AMOUNTS else "x" if key in ("pe", "pb", "ev_ebitda", "debt_equity", "debt_ebitda", "cfo_to_profit",
                                                                          "interest_cover") else "pct")
    return {"pct": "%", "chg": "%", "x": "x", "days": "days"}.get(u, str(row.get("unit") or ""))


GAIN_NOTE = ("a gain outside the business: a net margin above the EBITDA margin that the year's filed lines cover (other income, an exceptional "
             "gain, a tax credit or a share of associates); verified, out of the net margin's median and range")
GAIN_ROE_NOTE = ("worked out on a net profit that a gain outside the business lifts (its net margin is marked so); out of the ROE's median "
                 "and range")


def _state(key: str, row: dict) -> tuple[str, float | None, list[str]]:
    """(state, value, flags) of one row figure: the one rule every surface obeys."""
    from ...intel import theme_data as D
    v = row.get(key)
    rec = (row.get("verify") or {}).get(key)
    if rec and rec.get("state") != D.VERIFIED:
        return "check", D.num(rec.get("value")), ["invalid" if rec.get("state") == D.INVALID else "not_reconciled", str(rec.get("why") or "")]
    if key == "revenue" and isinstance(row.get("held_revenue"), dict):
        return "check", D.num(row["held_revenue"].get("value")), [str(row["held_revenue"].get("state")), *row["held_revenue"].get("checks", [])]
    if key in (row.get("nc") or ()):
        return "not_comparable", D.num((row.get("nc_values") or {}).get(key)), ["another basis than its layer's"]
    v = D.num(v)
    if v is None:
        if row.get("bank") and key in NOT_FOR_LENDERS:
            return "n.a.", None, []
        if key == "pe" and (D.num(row.get("profit")) or 0) <= 0 and row.get("profit") is not None:
            return "n.a.", None, ["loss"]
        if key == "cap" and row.get("cap_excluded"):
            return "check", None, [str(row["cap_excluded"])]
        return "unavailable", None, []
    flags = ["verified against its own filed figures"] if rec else []
    # f4 (lanes20): a gain outside the business said as v1 says its ‡ (deck.GAIN_NOTE), never as "not explained": theme_data.verify_net
    # sets `gain` only on a net margin the year's filed lines cover; beyond ±100% it is n.m. whatever explains it, keeping that note (v1's
    # deck181, RC5: "n.m.‡", never "662.7%‡" on a layer page); and the ROE of that year, worked out on the same net profit, is lifted by
    # the same gain, so it is marked a one-off and kept out of the ROE's median and range too (theme_data.in_median keeps it; v2 does not)
    if key == "net" and row.get("gain"):
        if D.beyond_margin(v):
            return "not_meaningful", v, flags + ["beyond ±100% of revenue", GAIN_NOTE]
        return "one_off", v, flags + [GAIN_NOTE]
    if key == "roe" and row.get("gain") and not row.get("bank"):
        return "one_off", v, flags + [GAIN_ROE_NOTE]
    if key == "net" and row.get("one_off"):
        return "one_off", v, flags + ["net margin above the EBITDA margin, not explained by its filed lines"]
    if key in D.DEVELOPER_KEYS and D.beyond_margin(v):
        return "not_meaningful", v, flags + ["beyond ±100% of revenue"]
    if key == "nii_assets" and D.beyond_spread(v):
        return "not_meaningful", v, flags + ["beyond half of assets"]
    if key in D.DEVELOPER_KEYS and row.get("developer"):
        return "not_meaningful", v, flags + ["spending ahead of its revenue"]
    if key in D.DISTRESS_KEYS and row.get("distress"):
        return "check", v, flags + [f"distress: {row['distress']}"]
    if key == "pe" and row.get("pe_flag"):
        return "check", v, flags + [str(row["pe_flag"])]
    return "ok", v, flags


def _home(region: str) -> str | None:
    from ...intel import theme_data as D
    return (D.THEME_CURRENCY.get(str(region or "").upper()) or (None,))[0]


def figure(key: str, row: dict, src: SourceRef, period: Period, region: str = "") -> FigureValue:
    state, value, flags = _state(key, row)
    # int163 (r3c's golden run: us-reits' Granite REIT, reporting in CAD, made theme:cap:sum "mixed currencies", F9 P0): a row's amounts
    # are in the theme's currency (v1 converts a foreign reporter's money figures with its rate, theme_data.report_fx, and its market value
    # is the index's), so that is their currency; the currency it reports in is the row's fx (figures_of: Fx), never the amount's
    cur = (_home(region) or row.get("currency")) if key in AMOUNTS else None
    return FigureValue(key=key, value=value, unit=_unit(key, row), currency=cur, period=period, state=state, flags=[f for f in flags if f],
                       basis="consolidated", source=src)


def figures_of(region: str, symbol: str, row: dict, facts: dict | None, piece_hash: str) -> dict:
    """{"figures", "lender", "insurer", "us", "history", "fx"} of a validated row: every figure as a FigureValue."""
    from ...intel import metric_registry as registry
    from ...intel import sector_metrics
    as_of = str((facts or {}).get("built_at") or (facts or {}).get("price_at") or "")[:10] or None
    src = SourceRef(kind="page", ref=f"{region}:{symbol}", hash=piece_hash, as_of=as_of)
    year = row.get("year")
    period = Period(label=str(year or ""), end=period_end(year), months=12 if year else None)
    figs = {k: figure(k, row, src, period, region) for k in FIGURE_KEYS}
    for k in ("cap", "pe", "pb", "ev_ebitda", "div_yield"):          # priced on the close, not the year
        figs[k].period = Period(label=str(row.get("price_at") or "")[:10], end=str(row.get("price_at") or "")[:10] or None)
    groups: dict = {"lender": {}, "insurer": {}, "us": {}}
    if row.get("bank"):
        for k in LENDER_ROW_KEYS:
            groups["lender"][k] = figure(k, row, src, period, region)
    for k in sector_metrics.KEYS:
        if row.get(k) is None:
            continue
        g = registry.BY_ID[k].group if k in registry.BY_ID else ""
        bucket = {"bank": "lender", "insurer": "insurer", "us": "us"}.get(g, "us")
        meta = (row.get("sector_src") or {}).get(k) or {}
        ssrc = SourceRef(kind="sector_metrics", ref=f"{region}:{symbol}:{k}", hash=piece_hash, as_of=row.get("sector_end"))
        fv = figure(k, row, ssrc, Period(label=str(meta.get("period") or row.get("sector_as_of") or ""), end=row.get("sector_end")), region)
        groups[bucket][k] = fv
    history: dict = {}
    rate = ((row.get("fx") or {}).get("rate") if row.get("fx") else 1.0)
    # ov252: a year's amounts of a company whose revenue is held (its filing's scale is wrong) are in no series, no growth: Universe Pharmaceuticals'
    # $17.9 bn was out of its part's total ($111.0 bn) and in the same part's line for the year ($127.6 bn)
    for y in [] if row.get("held_revenue") else (facts or {}).get("years") or []:
        lab = str(y.get("year") or "")
        per = Period(label=lab, end=period_end(lab), months=12)
        for raw, key in HISTORY_KEYS:
            v = y.get(raw)
            v = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
            if key in ("sales", "profit", "debt", "cfo") and v is not None:
                v = None if rate is None else v * rate
            if key == "ebitda" and row.get("bank"):
                continue
            history.setdefault(key, []).append(FigureValue(key=key, value=v, unit="%" if key in ("ebitda", "capex_pct_sales") else str(row.get("unit") or ""),
                                                           period=per, state="ok" if v is not None else "unavailable", source=src))
    # ov r1 (UPL: 17.5% on its card and "18%" at the end of its line of years, which the source keeps in whole percents): the latest year is the figure
    # itself wherever it is that year's
    eb, own = history.get("ebitda") or [], figs.get("ebitda")
    if eb and eb[-1].usable() and own is not None and own.usable() and own.period.label == eb[-1].period.label and abs(own.value - eb[-1].value) <= 1.0:
        eb[-1] = eb[-1].model_copy(update={"value": own.value})
    # the net margin of each year (profit over sales), for the same-companies net margin series
    sales_by = {h.period.label: h.value for h in history.get("sales") or []}
    for h in history.get("profit") or []:
        sv = sales_by.get(h.period.label)
        v = round(h.value / sv * 100, 4) if h.value is not None and sv and sv > 0 else None
        history.setdefault("net", []).append(FigureValue(key="net", value=v, unit="%", period=h.period, state="ok" if v is not None else "unavailable",
                                                         source=src))
    fx = Fx(currency=str(row.get("currency") or ""), rate=(row.get("fx") or {}).get("rate") if row.get("fx") else 1.0,
            at=(row.get("fx") or {}).get("at") if row.get("fx") else None)
    return {"figures": figs, **groups, "history": history, "fx": fx}
