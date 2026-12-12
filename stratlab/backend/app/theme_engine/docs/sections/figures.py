"""F: the figures sections: economics (margins and returns, part by part, and the same companies' margin over the years), size and
valuation, balance sheets, prices and ownership. Each part is shown with its own family's measures; a lender's ratios are never pooled with
a maker's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import refs
from .. import spec as S
from .base import Ctx, by_cap, counted_layers, is_lender_layer, label, layer_name, margin_key, raw, usable


def _bars(ctx: Ctx, metric_of, table_id: str) -> tuple[list[dict], list[str], list[dict]]:
    """layer_bars items (builder A's shape {"name", "median", "lo", "hi", "n"} plus their cells), the members shown and those dropped."""
    m = ctx.model
    items, members, dropped = [], [], []
    for x in counted_layers(ctx):
        lid = x.def_.id
        k = metric_of(lid)
        a = f"layer:{lid}:{k}:median"
        if not usable(ctx, a):
            dropped.append({"member": lid, "why": f"no median {label(k)}"})
            continue
        agg = m.aggregates[a]
        cells = {"median": S.ref_cell(m, a), "n": S.ref_cell(m, f"{a}#n")}
        lo = hi = None
        if "min" in agg.extra and "max" in agg.extra:
            cells.update({"lo": S.ref_cell(m, f"{a}#min"), "hi": S.ref_cell(m, f"{a}#max")})
            lo, hi = agg.extra["min"], agg.extra["max"]
        items.append({"key": lid, "name": x.def_.name, "metric": k, "median": agg.value, "lo": lo, "hi": hi, "n": agg.n, "cells": cells})
        members.append(lid)
    return items, members, dropped


def _layer_table(ctx: Ctx, tid: str, title: str, keys_of, how: str, extra=()) -> tuple:
    m = ctx.model
    rows, all_keys = [], []
    for x in counted_layers(ctx):
        lid = x.def_.id
        ks = keys_of(lid)
        cells = {"part": S.layer_cell(m, lid)}
        for col_id, ref in ks:
            cells[col_id] = S.safe_cell(m, ref)
            if col_id not in all_keys:
                all_keys.append(col_id)
        rows.append(S.row(lid, cells))
    return rows, all_keys


def _series_points(ctx: Ctx, sid: str) -> list[dict]:
    s = ctx.model.series.get(sid)
    return [{"label": p.label, "value": p.value, "cell": S.ref_cell(ctx.model, f"{sid}@{p.label}")} for p in (s.points if s else [])
            if p.value is not None]


COLS = {"ebitda": "EBITDA margin", "net": "Net margin", "roce": "ROCE", "roe": "ROE", "roa": "Return on assets", "nii_assets": "NII / assets",
        "gnpa": "Gross NPA", "pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "cap": "Market value", "top3": "Three largest, share",
        "debt_equity": "Debt / equity", "debt_ebitda": "Debt / EBITDA", "interest_cover": "Interest cover", "cfo_to_profit": "Cash / profit",
        "above_1": "Debt above equity", "weighted": "Together"}


def _cols(keys) -> list[dict]:
    return [S.col("part", "Part")] + [S.col(k, COLS.get(k, label(k)), True) for k in keys]


def economics(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    items, members, dropped = _bars(ctx, lambda lid: margin_key(ctx, lid), "economics_table")
    if not items:
        ctx.omit("economics", "no part has a median margin")
        return None
    blocks = [S.visual("layer_bars", "margins", "Median margin, part by part",
                       {"layers": items, "members": members, "dropped": dropped, "table": "economics_table"},
                       "Each bar is a part's median company; the line spans its lowest to its highest, and n is how many companies have the "
                       "figure. A lender's bar is its return on assets.",
                       excluded_note="; ".join(f"{layer_name(ctx, d['member'])}: {d['why']}" for d in dropped))]
    pts = _series_points(ctx, "theme:ebitda:series")
    if len(pts) >= 2:
        blocks.append(S.visual("time_line", "margin_years", "The same companies' EBITDA margin together, year by year",
                               {"points": pts, "headline": pts[-1]["cell"], "n": S.ref_cell(m, "theme:ebitda:median#n")},
                               "One line: the companies with every year's figures, their EBITDA over their revenue; the last point is the latest year.",
                               priority=2, span=6))

    def keys(lid):
        if is_lender_layer(ctx, lid):
            return [("roa", f"layer:{lid}:roa:median"), ("nii_assets", f"layer:{lid}:nii_assets:median"), ("gnpa", f"layer:{lid}:gnpa:median"),
                    ("roe", f"layer:{lid}:roe:median")]
        return [("ebitda", f"layer:{lid}:ebitda:median"), ("weighted", f"layer:{lid}:ebitda:weighted"), ("net", f"layer:{lid}:net:median"),
                ("roce", f"layer:{lid}:roce:median"), ("roe", f"layer:{lid}:roe:median")]
    rows, ks = _layer_table(ctx, "economics_table", "", keys, "")
    blocks.append(S.table("economics_table", "Margins and returns, part by part", _cols(ks), rows,
                          "Medians of each part's companies; Together is the part's EBITDA over its revenue."))
    return S.section("economics", "economics", "How the parts earn", H.for_section("economics", m), blocks)


def size_valuation(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    items, members, dropped = [], [], []
    for x in counted_layers(ctx):
        lid = x.def_.id
        a = f"layer:{lid}:pe:median"
        if not usable(ctx, a):
            dropped.append({"member": lid, "why": "no median P/E"})
            continue
        agg = m.aggregates[a]
        cells = {"median": S.ref_cell(m, a), "n": S.ref_cell(m, f"{a}#n")}
        if "min" in agg.extra:
            cells.update({"lo": S.ref_cell(m, f"{a}#min"), "hi": S.ref_cell(m, f"{a}#max")})
        items.append({"key": lid, "name": x.def_.name, "median": agg.value, "lo": agg.extra.get("min"), "hi": agg.extra.get("max"), "n": agg.n,
                      "cells": cells})
        members.append(lid)
    caps = [{"key": x.def_.id, "name": x.def_.name, "value": raw(ctx, f"layer:{x.def_.id}:cap:sum"),
             "cell": S.ref_cell(m, f"layer:{x.def_.id}:cap:sum")} for x in counted_layers(ctx) if usable(ctx, f"layer:{x.def_.id}:cap:sum")]
    if not items and not caps:
        ctx.omit("size_valuation", "no part has a market value or a P/E")
        return None
    blocks = []
    if items:
        blocks.append(S.visual("valuation_dots", "pe_dots", "P/E, part by part", {"layers": items, "members": members, "dropped": dropped,
                                                                                  "table": "valuation_table"},
                               "Each dot is a part's median P/E; the line spans its lowest to its highest company. A loss has no P/E.",
                               excluded_note="; ".join(f"{layer_name(ctx, d['member'])}: {d['why']}" for d in dropped)))
    if caps:
        blocks.append(S.visual("share_bars", "cap_bars", "Market value, part by part", {"items": caps, "top_n": len(caps)},
                               "Each bar is a part's market value at the latest close, its companies counted only.", priority=2, span=6))
    rows, ks = _layer_table(ctx, "valuation_table", "", lambda lid: [
        ("cap", f"layer:{lid}:cap:sum"), ("top3", f"layer:{lid}:cap:top3"), ("pe", f"layer:{lid}:pe:median"),
        ("pb", f"layer:{lid}:pb:median"), ("ev_ebitda", f"layer:{lid}:ev_ebitda:median")], "")
    blocks.append(S.table("valuation_table", "Size and valuation, part by part", _cols(ks), rows,
                          "Market value at the latest close; P/E, P/B and EV/EBITDA are the part's medians."))
    cap = m.aggregates.get("theme:cap:sum")
    if cap is not None and not cap.complete:
        blocks.append(S.words("cap_incomplete", [{"text": "The market value total is incomplete: a large company has no market value stored, so "
                                                          "no share of it is stated."}], priority=2))
    return S.section("size_valuation", "size_valuation", "Size and valuation", H.for_section("size_valuation", m), blocks)


def balance(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    makers = lambda lid: not is_lender_layer(ctx, lid)          # noqa: E731
    items, members, dropped = _bars(ctx, lambda lid: "debt_equity", "balance_table")
    items = [i for i in items if makers(i["key"])]
    dropped = [d for d in dropped if makers(d["member"])] + [{"member": x.def_.id, "why": "a lender: its debt is its business"}
                                                            for x in counted_layers(ctx) if not makers(x.def_.id)]
    members = [i["key"] for i in items]
    if not items:
        ctx.omit("balance", "no part of makers has a median debt to equity")
        return None
    blocks = [S.visual("layer_bars", "debt_bars", "Debt to equity, part by part",
                       {"layers": items, "members": members, "dropped": dropped, "table": "balance_table"},
                       "Each bar is a part's median debt to equity; the line spans its lowest to its highest company.",
                       excluded_note="; ".join(f"{layer_name(ctx, d['member'])}: {d['why']}" for d in dropped))]
    rows, ks = _layer_table(ctx, "balance_table", "", lambda lid: [
        ("debt_equity", f"layer:{lid}:debt_equity:median"), ("debt_ebitda", f"layer:{lid}:debt_ebitda:median"),
        ("interest_cover", f"layer:{lid}:interest_cover:median"), ("cfo_to_profit", f"layer:{lid}:cfo_to_profit:median"),
        ("above_1", f"layer:{lid}:debt_equity_above_1:count")] if makers(lid) else [], "")
    blocks.append(S.table("balance_table", "Balance sheets, part by part", _cols(ks), rows,
                          "Medians of each part's companies; Debt above equity counts those whose debt is larger than their equity."))
    return S.section("balance", "balance", "Balance sheets", H.for_section("balance", m), blocks)


def price(ctx: Ctx) -> DocSection | None:
    """Closes only: the model holds each company's latest close, not a price history, so the section is a valuation scatter of the parts'
    leaders at that close, or omitted."""
    m = ctx.model
    counted = sorted({s for x in counted_layers(ctx) for s in x.members})
    rows = [S.row(s, {"name": S.name_cell(m, s), "close": S.ref_cell(m, f"co:{s}:close"), "on": S.ref_cell(m, f"co:{s}:close_date"),
                      "pe": S.ref_cell(m, f"co:{s}:pe")}) for s in by_cap(ctx, counted)[:12] if refs.usable(m, f"co:{s}:close")]
    if len(rows) < 3 or not usable(ctx, "header:prices_as_of"):
        ctx.omit("price", "the model holds no price history, and too few closes")
        return None
    dots = [{"key": r["key"], "name": r["cells"]["name"]["text"], "x": raw(ctx, f"co:{r['key']}:pe"), "cell": r["cells"]["pe"]} for r in rows
            if refs.usable(m, f"co:{r['key']}:pe")]
    dropped = [{"member": r["key"], "why": "no P/E"} for r in rows if not refs.usable(m, f"co:{r['key']}:pe")]
    blocks = [S.visual("valuation_dots", "close_pe", "P/E at the latest close, the largest companies",
                       {"dots": dots, "members": [d["key"] for d in dots], "dropped": dropped, "table": "closes"},
                       "Each dot is one company's P/E at its latest close; a loss has no P/E."),
              S.table("closes", "Latest closes, the largest by market value", [S.col("name", "Company"), S.col("close", "Close", True),
                                                                                S.col("on", "On", True), S.col("pe", "P/E", True)], rows)]
    return S.section("price", "price", "Prices", H.for_section("price", m), blocks)


def ownership(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    counted = sorted({s for x in counted_layers(ctx) for s in x.members})
    have = [s for s in by_cap(ctx, counted) if refs.usable(m, f"co:{s}:holding:promoter")][:12]
    if len(have) < 3:
        ctx.omit("ownership", "the model holds no shareholding for its companies")
        return None
    rows, bars = [], []
    for s in have:
        cells = {"name": S.name_cell(m, s)}
        for k in ("promoter", "fii", "dii"):
            cells[k] = S.safe_cell(m, f"co:{s}:holding:{k}")
        cells["as_of"] = S.ref_cell(m, f"co:{s}:holding:period_end")
        rows.append(S.row(s, cells))
        bars.append({"key": s, "name": cells["name"]["text"], "parts": [{"label": lab, "value": cells[k].get("value"), "cell": cells[k]}
                                                                        for k, lab in (("promoter", "Promoters"), ("fii", "Foreign"),
                                                                                       ("dii", "Domestic institutions"))]})
    blocks = [S.visual("ownership_bars", "owners", "Who owns the largest companies", {"bars": bars, "members": have, "dropped": [],
                                                                                    "table": "holdings"},
                       "Each bar is one company's shares: promoters, foreign institutions and domestic institutions, at its latest filing."),
              S.table("holdings", "Shareholding, latest filing", [S.col("name", "Company"), S.col("promoter", "Promoters", True),
                                                                  S.col("fii", "Foreign", True), S.col("dii", "Domestic", True),
                                                                  S.col("as_of", "As of", True)], rows)]
    return S.section("ownership", "ownership", "Ownership", H.for_section("ownership", m), blocks)
