"""F: the company deck's page 12, "Valuation over time" (company plan section 4, phase 2): the family's multiple (its lens basis: P/E, P/B,
EV/EBITDA) at each month end over the years stored (model.valuation.history, builder A's model/valuation.py), with its median and its
p10-p90 band over the same years; the multiple at the latest month end (the chart's last point), the dividend yield and the payout by
year beside it (the yield the stored page's, at its dated close).

History and arithmetic only (S2): no word of a value of our own ("fair", "cheap", "upside"); every multiple is dated (S4). A company with
fewer than MIN_MONTHS month ends of the multiple has no page: it is named on the method page. Nothing here computes a number: every figure is
a "val:<metric>@<month|close>" | "val:<metric>:median|p10|p90" id, a company figure ("co:<SYM>:<key>") or a statement line.

rel247: the line ends at the cover's own multiple at its dated close, and the title and the first tile say that one, so a deck prints one multiple of
today; the latest month end leads only where the cover has none. Months with nothing to set the price against, or far beyond the rest, are not drawn:
the line stops and starts again, and the chart says which they are (model/valuation.left_words)."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...model import valuation as V
from ...narrative import headlines as H
from .. import refs as R
from .base import Ctx, cell, dated, raw, section, usable, year_table
from .opening import BASIS_LABEL, basis

MIN_MONTHS = 12
WORDS = {"pe": "earnings", "pb": "book value", "ev_ebitda": "EBITDA", "p_ev": "embedded value"}   # cfix191: after an "x" cell, never "times"


def metric(ctx: Ctx) -> str | None:
    """The multiple whose history is drawn: the family's basis when the model holds its history, else the first it holds."""
    h = ctx.model.valuation.history
    b = basis(ctx)
    for k in [b] + [k for k in ("pe", "pb", "ev_ebitda", "p_ev") if k != b]:
        if k in h and h[k].state not in ("short", "not_meaningful") and len(points(ctx, k)) >= MIN_MONTHS:
            return k
    return None


def why_not(ctx: Ctx) -> str:
    """Why no multiple is drawn, in plain words with no figure: the model's note (builder A's model/valuation.py), else ours."""
    h = ctx.model.valuation.history
    band = h.get(basis(ctx)) or next(iter(h.values()), None)
    note = " ".join(str(getattr(band, "note", "") or "").split()).rstrip(".")
    if note and not any(ch.isdigit() for ch in note):
        return note
    if band is not None and band.state == "short":
        return "too few month ends of the multiple are stored yet to draw its history"
    return "the multiple's history is not stored for enough month ends yet"


def points(ctx: Ctx, k: str) -> list[dict]:
    band = ctx.model.valuation.history.get(k)
    out = []
    for fv in band.series if band else []:
        lab = R.period_label(fv)
        ref = f"val:{k}@{lab}"
        if fv.period.end and usable(ctx, ref):
            out.append({"date": fv.period.end, "label": lab, "value": raw(ctx, ref), "cell": cell(ctx, ref)})
    return sorted(out, key=lambda p: p["date"])


def today(ctx: Ctx, k: str, pts: list[dict]) -> str:
    """The cover's own multiple ("val:<k>@close"), when its close is later than the last month end drawn; "" where there is none."""
    ref, on = f"val:{k}@close", ctx.model.valuation.close.date
    return ref if usable(ctx, ref) and dated(ctx) and on and on > pts[-1]["date"] else ""


def valuation(ctx: Ctx):
    sym = ctx.sym
    k = metric(ctx)
    if k is None:
        ctx.omit("valuation", why_not(ctx))
        return None
    pts = points(ctx, k)
    lab = BASIS_LABEL.get(k, (k.upper(), ""))[0]
    band = {p: {"cell": cell(ctx, f"val:{k}:{p}"), "value": raw(ctx, f"val:{k}:{p}")} for p in ("median", "p10", "p90") if usable(ctx, f"val:{k}:{p}")}
    now, drawn = today(ctx, k, pts), pts
    if now and "median" in band and raw(ctx, now) <= V.FAR * band["median"]["value"]:
        drawn = pts + [{"date": ctx.model.valuation.close.date, "value": raw(ctx, now), "cell": cell(ctx, now)}]
    meta = {"line": [{"date": p["date"], "value": p["value"], "cell": p["cell"]} for p in drawn], "line_name": lab, "monthly": True,
            "band": {"lo": band["p10"], "hi": band["p90"], "median": band["median"]} if {"p10", "p90", "median"} <= set(band) else
            ({"median": band["median"]} if "median" in band else {})}
    blocks = [S.visual("price_events", "multiple_years", f"The {lab} at each month end, {pts[0]['label']} to {pts[-1]['label']}", meta,
                       f"The line is the {lab} at each month end{' and at the latest close' if drawn is not pts else ''}; the shaded band runs from its tenth to its ninetieth percentile over the "
                       "same months and the dashed line is its median. History only: it says where the multiple has been, not where it "
                       "should be.", min_h=3.2, excluded_note=V.left_words(ctx.model.valuation.history[k]))]
    tiles = []
    # cdeck2a follow-up: the multiple's tile is the band's latest month end (the chart's last point, "val:<k>:current"), so the tile and
    # the line agree (rel247: the line now ends at the cover's figure, so the tile is that one); the dividend yield stays the stored page's, at its dated close (S4)
    at_end = [{"text": "at the end of "}, {"text": pts[-1]["label"]}]
    for ref, label, sub in ((now, f"{lab}, latest close", dated(ctx)) if now else (f"val:{k}:current", f"{lab}, latest month end", at_end),
                            (f"val:{k}:median", f"{lab}, median", [{"text": "over the months drawn"}]),
                            (f"val:{k}:p10", "Tenth percentile", [{"text": "over the months drawn"}]),
                            (f"val:{k}:p90", "Ninetieth percentile", [{"text": "over the months drawn"}]),
                            (f"co:{sym}:div_yield", "Dividend yield, regular dividends", dated(ctx))):
        if usable(ctx, ref):
            tiles.append({"label": label, "value": cell(ctx, ref), "sub": sub, "series": []})
    # cfix193 (the GENSOL deck, a company paying no dividend: its multiples over the months had no close named on the page, S4): with no
    # dividend yield to carry the close's date, the share price at the dated close does
    if tiles and not usable(ctx, f"co:{sym}:div_yield") and usable(ctx, f"co:{sym}:close") and dated(ctx):
        tiles.append({"label": "Share price", "value": cell(ctx, f"co:{sym}:close"), "sub": dated(ctx), "series": []})
    if tiles:
        blocks.append(S.visual("kpi_tiles", "multiple_tiles", f"The {lab} at the latest {'close' if now else 'month end'} and over the months drawn",
                               {"tiles": tiles},
                               "Each tile is one figure, with its date or the months it is read over.", priority=2, min_h=1.3))
    pay = "st:dividend_payout" if any(usable(ctx, f"st:dividend_payout@{y}") for y in ctx.years) else "rs:dividend_payout"
    yrs = [y for y in ctx.years[-8:] if usable(ctx, f"{pay}@{y}") or usable(ctx, f"st:eps@{y}")]
    if yrs:
        blocks.append(year_table(ctx, "payout_years", "Earnings and dividends by year", yrs,
                                 [("Earnings a share", "st:eps"), ("Dividend payout", pay)],
                                 "The share of each year's profit paid out as dividends, as filed, special dividends included.", priority=3, appendix=True))
    return section("valuation", "valuation", "Valuation over time", _headline(ctx, k, lab, pts, now), blocks)


def _headline(ctx: Ctx, k: str, lab: str, pts: list[dict], now: str = "") -> list[dict] | None:
    first, last = pts[0]["label"], pts[-1]["label"]
    return H.first(ctx.model,
                   ["The ", lab, " was ", H.Ref(now), " at the close of ", H.Ref("header:prices_as_of"), ", against a median of ", H.Ref(f"val:{k}:median"),
                    " since ", first] if now else None,
                   ["The ", lab, " was ", H.Ref(f"val:{k}@{last}"), " at the end of ", last, ", against a median of ", H.Ref(f"val:{k}:median"),
                    " since ", first],
                   ["The ", lab, " was ", H.Ref(f"val:{k}@{last}"), " at the end of ", last, ", from ", H.Ref(f"val:{k}@{first}"), " in ", first])
