"""F: the figures sections: economics (margins and returns, part by part, and the same companies' margin over the years), size and
valuation, balance sheets, prices and ownership. Each part is shown with its own family's measures; a lender's ratios are never pooled with
a maker's."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from ...narrative import text as T
from .. import refs
from .. import spec as S
from .base import Ctx, by_cap, counted_layers, counted_members, in_words, is_lender_layer, label, layer_name, raw, sized_layers, theme_margin_key, usable


def no_median(ctx: Ctx, ref: str, what: str) -> str:
    """Why a part has no median of `what`: too few of its companies have the figure (polish171: a median needs three), or none does."""
    try:
        few = refs.resolve(ctx.model, ref).state == "too_few"
    except refs.UnknownRef:
        few = False
    return f"too few companies for a median {what}" if few else f"no median {what}"


def dropped_note(ctx: Ctx, dropped: list[dict]) -> str:
    """The parts a chart leaves out, said once a reason ("too few companies for a median P/E: A, B and C"), in their order."""
    by: dict[str, list[str]] = {}
    for d in dropped:
        by.setdefault(d["why"], []).append(layer_name(ctx, d["member"]))
    out = []
    for why, names in by.items():
        if len(names) == 1:
            out.append(f"{names[0]}: {why}")
        else:
            out.append(f"{why[:1].upper() + why[1:]}: {', '.join(names[:-1])} and {names[-1]}")
    return ". ".join(out) + "." if out else ""          # ov r1: "no median P/E; Too few companies ...", and its last sentence with no full stop


def _bars(ctx: Ctx, metric_of) -> tuple[list[dict], list[str], list[dict]]:
    """layer_bars items (builder A's shape {"name", "median", "lo", "hi", "n"} plus their cells), the members shown and those dropped."""
    m = ctx.model
    items, members, dropped = [], [], []
    for x in counted_layers(ctx):
        lid = x.def_.id
        k = metric_of(lid)
        a = f"layer:{lid}:{k}:median"
        if not usable(ctx, a):
            dropped.append({"member": lid, "why": no_median(ctx, a, label(k))})
            continue
        agg = m.aggregates[a]
        cells = {"median": S.ref_cell(m, a), "n": S.ref_cell(m, f"{a}#n")}
        lo = hi = None
        if "min" in agg.extra and "max" in agg.extra:
            cells.update({"lo": S.ref_cell(m, f"{a}#min"), "hi": S.ref_cell(m, f"{a}#max")})
            lo, hi = agg.extra["min"], agg.extra["max"]
        items.append({"key": lid, "name": x.def_.name, "metric": k, "median": agg.value, "lo": lo, "hi": hi, "n": agg.n, "cells": cells})
        members.append(lid)
    # ov r1: a part of one or two companies has no median either, and is named with the others that have none
    dropped += [{"member": lid, "why": why_small(ctx, lid, label(metric_of(lid)))} for lid in small_parts(ctx)]
    return items, members, dropped


def why_small(ctx: Ctx, lid: str, what: str) -> str:
    """Why a part has no median at all: too few companies, or companies of several businesses ("Other companies")."""
    return "companies of several businesses, so no median is given" if next(x for x in ctx.model.layers if x.def_.id == lid).def_.no_business() else f"too few companies for a median {what}"


def small_parts(ctx: Ctx) -> list[str]:
    """The parts with a company counted and too few of them for a median (they are in no chart or table of medians)."""
    have = {x.def_.id for x in counted_layers(ctx)}
    return [x.def_.id for x in ctx.model.layers if x.def_.id not in have and x.def_.id in {y.def_.id for y in sized_layers(ctx)}]


def _layer_table(ctx: Ctx, keys_of, layers=None, whole: bool = False) -> tuple:
    m = ctx.model
    rows, all_keys = [], []
    small = set(small_parts(ctx))
    for x in layers or counted_layers(ctx):
        lid = x.def_.id
        ks = keys_of(lid)
        cells = {"part": S.layer_cell(m, lid)}
        for col_id, ref in ks:
            cells[col_id] = S.safe_cell(m, ref)
            if lid in small and ref.endswith(":median") and cells[col_id]["text"] == S.fmt.DASH:
                cells[col_id] = S.text_cell(S.fmt.TOO_FEW)
            if col_id not in all_keys:
                all_keys.append(col_id)
        rows.append(S.row(lid, cells))
    # ov r1 (Mortgage origination, Card issuers: blank cells under "EBITDA margin"): a measure a part's business does not have says so
    # ov r27 (Card issuers' net margin "n.a.", its own page saying the median is 18.2%): one it has is printed, though its kind of business is read by others
    for x, r in zip(layers or counted_layers(ctx), rows):
        for k in all_keys:
            if k not in r["cells"]:
                ref = f"layer:{x.def_.id}:{k}:median"
                r["cells"][k] = S.safe_cell(m, ref) if usable(ctx, ref) else S.text_cell("n.a.")
    # ov r1 (Aerospace, Textiles: whole columns of "–" and "few" under ROCE, ROE and P/B): a column with a figure for no part is left out
    # (`whole`: the table that ends on all the companies counted, whose own median keeps it)
    found = lambda k: any(r["cells"][k]["text"] not in S.EMPTY_CELLS | {S.fmt.TOO_FEW} for r in rows) or whole and usable(ctx, f"theme:{k}:median")          # noqa: E731
    all_keys = [k for k in all_keys if found(k)] or all_keys
    for r in rows:
        r["cells"] = {k: c for k, c in r["cells"].items() if k == "part" or k in all_keys}
    return rows, all_keys


def _series_points(ctx: Ctx, sid: str) -> list[dict]:
    s = ctx.model.series.get(sid)
    return [{"label": p.label, "value": p.value, "cell": S.ref_cell(ctx.model, f"{sid}@{p.label}")} for p in (s.points if s else [])
            if p.value is not None]


COLS = {"ebitda": "EBITDA margin", "net": "Net margin", "roce": "ROCE", "roe": "ROE", "roa": "Return on assets", "nii_assets": "NII / assets",
        "gnpa": "Gross NPA", "pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "cap": "Market value", "top3": "Three largest, share",
        "debt_equity": "Debt / equity", "debt_ebitda": "Debt / EBITDA", "interest_cover": "Interest cover", "cfo_to_profit": "Cash / profit",
        "above_1": "Debt above equity", "weighted": "Together"}


SIDE_BY_SIDE = 6       # design round 1: from this many parts a chart and its table sit side by side, else the table under the chart
MANY = 10              # from this many parts the chart takes the page and the table goes to the appendix when it does not fit
DOT_PARTS = 4          # side by side, the P/E dots show the four largest parts (the table beside them has every part's median)


def _span(ctx: Ctx) -> int:
    n = len(counted_layers(ctx))
    return 6 if SIDE_BY_SIDE <= n < MANY else 12


def _tprio(ctx: Ctx) -> int:
    return 3 if len(counted_layers(ctx)) >= MANY else 2


def _cols(keys) -> list[dict]:
    return [S.col("part", "Part")] + [S.col(k, COLS.get(k, label(k)), True) for k in keys]


def economics(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    mk = theme_margin_key(ctx)          # design round 3: one measure for every bar
    items, members, dropped = _bars(ctx, lambda lid: mk)
    if not items:
        ctx.omit("economics", f"no part has a median {label(mk)}")
        return None
    blocks = [S.visual("layer_bars", "margins", f"Median {in_words(label(mk))}, part by part",
                       {"layers": items, "members": members, "dropped": dropped, "table": "economics_table"},
                       "Each bar is a part's median company; the line spans its lowest to its highest, and n is how many companies have the "
                       "figure.",
                       excluded_note=dropped_note(ctx, dropped), span=_span(ctx))]
    pts = _series_points(ctx, "theme:ebitda:series")
    if len(pts) >= 2:
        blocks.append(S.visual("time_line", "margin_years", "The same companies' EBITDA margin together, year by year",
                               {"points": pts, "headline": pts[-1]["cell"], "unit": "%", "n": S.ref_cell(m, "theme:ebitda:median#n")},
                               "One line: the companies with every year's figures, their EBITDA over their revenue; the last point is the latest year.",
                               priority=3, span=12))

    def keys(lid):
        if is_lender_layer(ctx, lid):
            return [("roa", f"layer:{lid}:roa:median"), ("nii_assets", f"layer:{lid}:nii_assets:median"), ("gnpa", f"layer:{lid}:gnpa:median"),
                    ("roe", f"layer:{lid}:roe:median")]
        return [("ebitda", f"layer:{lid}:ebitda:median"), ("weighted", f"layer:{lid}:ebitda:weighted"), ("net", f"layer:{lid}:net:median"),
                ("roce", f"layer:{lid}:roce:median"), ("roe", f"layer:{lid}:roe:median")]
    rows, ks = _layer_table(ctx, keys, whole=True)
    blocks.insert(1, S.table("economics_table", "Margins and returns, part by part", _cols(ks), rows,
                             "Medians of each part's companies; Together is its companies' EBITDA over their revenue.", span=_span(ctx),
                             priority=_tprio(ctx)))
    from . import pictures as P
    if (got := P.profit_pool(ctx)) is not None:      # deck241: who makes the profit; the margins, part by part, in a table right behind it
        head, pool = got
        return S.section("economics", "economics", "How the parts earn", head,
                         [pool] + [b for b in blocks if b.id == "margin_years"] + [P.economics_table(ctx, blocks[1])])
    return S.section("economics", "economics", "How the parts earn", H.for_section("economics", m), blocks)


def size_valuation(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    items, members, dropped = [], [], []
    for x in counted_layers(ctx):
        lid = x.def_.id
        a = f"layer:{lid}:pe:median"
        if not usable(ctx, a):
            dropped.append({"member": lid, "why": no_median(ctx, a, "P/E")})
            continue
        agg = m.aggregates[a]
        cells = {"median": S.ref_cell(m, a), "n": S.ref_cell(m, f"{a}#n")}
        if "min" in agg.extra:
            cells.update({"lo": S.ref_cell(m, f"{a}#min"), "hi": S.ref_cell(m, f"{a}#max")})
        items.append({"key": lid, "name": x.def_.name, "median": agg.value, "lo": agg.extra.get("min"), "hi": agg.extra.get("max"), "n": agg.n,
                      "cells": cells})
        members.append(lid)
    # ov r1 (Payment platforms and crypto exchanges, $74.4 bn of two companies, on neither the chart nor its table): a sum needs no three companies
    shown = {x.def_.id for x in counted_layers(ctx)}
    worth = [x for x in m.layers if x.def_.id in shown or usable(ctx, f"layer:{x.def_.id}:cap:sum")]
    dropped += [{"member": lid, "why": why_small(ctx, lid, "P/E")} for lid in small_parts(ctx)]
    caps = [{"key": x.def_.id, "name": x.def_.name, "value": raw(ctx, f"layer:{x.def_.id}:cap:sum"),
             "cell": S.ref_cell(m, f"layer:{x.def_.id}:cap:sum")} for x in worth if usable(ctx, f"layer:{x.def_.id}:cap:sum")]
    if not items and not caps:
        ctx.omit("size_valuation", "no part has a market value or a P/E")
        return None
    blocks = []
    if items:
        # design round 1: every company's P/E as a dot in its part's row, the part's median marked (a dot plot, not one more bar chart)
        from .chain import OWN_MAX
        dots, meds, gone = [], {}, []
        big = sorted(items, key=lambda it: -(raw(ctx, f"layer:{it['key']}:revenue:sum") or 0.0))[:DOT_PARTS if _span(ctx) == 6 else OWN_MAX]
        for it in [it for it in items if it in big]:     # the largest parts (the others' medians are in the table beside it)
            lid, name = it["key"], it["name"]
            meds[name] = it["cells"]["median"]
            for s_ in by_cap(ctx, next(x for x in counted_layers(ctx) if x.def_.id == lid).members):
                v = raw(ctx, f"co:{s_}:pe")
                if v is None or v <= 0:
                    gone.append({"member": s_, "why": "no P/E (a loss, or not meaningful)"})
                    continue
                dots.append({"key": s_, "group": name, "name": S.name_cell(m, s_)["text"], "x": v, "cell": S.ref_cell(m, f"co:{s_}:pe")})
        # ov r1 ("part by part" over the one part with a median): the title says which parts are drawn
        which = "part by part" if not dropped and len(big) == len(items) else "the largest parts" if len(big) < len(items) else \
            "the parts with a median" if len(big) > 1 else "the one part with a median"
        blocks.append(S.visual("valuation_dots", "pe_dots", f"P/E of every company, {which}",
                               {"dots": dots, "medians": meds, "metric": "P/E", "members": [d["key"] for d in dots], "dropped": gone},
                               "A dot a company's P/E at the latest close, in its part's row; the dark mark is the part's median, printed on the "
                               "right with n. A loss has no P/E.",
                               excluded_note=dropped_note(ctx, dropped), span=_span(ctx)))
    if caps and not items:
        blocks.append(S.visual("share_bars", "cap_bars", "Market value, part by part", {"items": caps, "top_n": len(caps)},
                               "Each bar is a part's market value at the latest close, its companies counted only.", priority=1, span=_span(ctx)))
    rows, ks = _layer_table(ctx, lambda lid: [
        ("cap", f"layer:{lid}:cap:sum"), ("top3", f"layer:{lid}:cap:top3"), ("pe", f"layer:{lid}:pe:median"),
        ("pb", f"layer:{lid}:pb:median"), ("ev_ebitda", f"layer:{lid}:ev_ebitda:median")], worth)
    blocks.append(S.table("valuation_table", "Size and valuation, part by part", _cols(ks), rows,
                          "Market value at the latest close; P/E, P/B and EV/EBITDA are the part's medians.", span=_span(ctx),
                          priority=_tprio(ctx)))
    cap = m.aggregates.get("theme:cap:sum")
    if cap is not None and not cap.complete and blocks:        # said under the page's picture (it took a page of its own)
        b0 = blocks[0]
        note = "The market value total is incomplete: a large company has no market value stored, so no share of it is stated."
        first = b0.excluded_note.strip()
        first = first + "." if first and first[-1] not in ".!?" else first        # round 4: "no median P/E The market value ..." ran on
        blocks[0] = b0.model_copy(update={"excluded_note": (first + " " + note).strip()})
    return S.section("size_valuation", "size_valuation", "Size and valuation",
                     H.for_section("size_valuation_mapped" if ctx.mapped else "size_valuation", m), blocks)


def _more_in_debt(ctx: Ctx) -> str:
    """ov r1 (Cement: "5 companies owe more than their equity" over a table whose parts add up to four): the companies the title counts that stand in no part
    of the table (its part has too few for a median, or lends), so that the two agree on the page."""
    agg = ctx.model.aggregates.get("theme:debt_equity_above_1:count")
    rows = {x.def_.id for x in counted_layers(ctx) if not is_lender_layer(ctx, x.def_.id)}
    inside = {s for x in ctx.model.layers if x.def_.id in rows for s in x.members}
    out = [s for s in by_cap(ctx, list(agg.members)) if s not in inside] if agg is not None else []
    if not out:
        return ""
    names = T.join_and([S.name_cell(ctx.model, s)["text"] for s in out])
    if len(out) > 1 and (len(out) > 3 or S.numbers_in(names)):          # (a name with a digit in it, "3M India", would read as a figure with no id: C1)
        return f"{T.number_word(len(out)).capitalize()} more companies owe more than their equity, in parts with no count here."
    if len(out) == 1:
        return f"One more company owes more than its equity{'' if S.numbers_in(names) else f': {names}'}, in a part with no count here."
    return f"{T.number_word(len(out)).capitalize()} more companies owe more than their equity: {names}, in parts with no count here."


def balance(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    makers = lambda lid: not is_lender_layer(ctx, lid)          # noqa: E731
    items, members, dropped = _bars(ctx, lambda lid: "debt_equity")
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
                       excluded_note=dropped_note(ctx, dropped), span=_span(ctx))]
    rows, ks = _layer_table(ctx, lambda lid: [
        ("debt_equity", f"layer:{lid}:debt_equity:median"), ("debt_ebitda", f"layer:{lid}:debt_ebitda:median"),
        ("interest_cover", f"layer:{lid}:interest_cover:median"), ("cfo_to_profit", f"layer:{lid}:cfo_to_profit:median"),
        # ov r1 (Building materials: "0" companies above, in four parts with no company's debt stored): counted only where one has the figure
        ("above_1", f"layer:{lid}:debt_equity_above_1:count" if any(usable(ctx, f"co:{s}:debt_equity") for s in next((x.members for x in m.layers if x.def_.id == lid), [])) else "")] if makers(lid) else [])
    blocks.append(S.table("balance_table", "Balance sheets, part by part", _cols(ks), rows,
                          "Medians of each part's companies; Debt above equity counts those whose debt is larger than their equity.", excluded_note=_more_in_debt(ctx),
                          span=_span(ctx), priority=_tprio(ctx)))
    head = H.for_section("balance", m)
    if not any(s.get("ref") for s in head):
        # ov r1 (Consumer durables, US Telecom: "Balance sheets: debt, interest cover and cash from operations" over one part's debt and no interest
        # cover): too few companies in all for a median of the theme, so the part the page does draw is the title
        top = max(items, key=lambda i: i["median"])
        head = [S.layer_cell(m, top["key"]), {"text": " has a median debt to equity of " if len(items) == 1 else f" owes the most against its equity of the {T.number_word(len(items))} parts with a median: "}, S.ref_cell(m, f"layer:{top['key']}:debt_equity:median")]
        if len(items) == 1:
            head.append({"text": ", the one part with enough figures for one"})
    return S.section("balance", "balance", "Balance sheets", head, blocks)


def price(ctx: Ctx) -> DocSection | None:
    """Closes only: the model holds each company's latest close, not a price history, so the section is a valuation scatter of the parts'
    leaders at that close, or omitted."""
    from . import pictures as P
    if (got := P.year(ctx)) is not None:             # deck241: the past year of every company, when the server keeps its prices
        return got
    m = ctx.model
    counted = sorted(set(counted_members(ctx)))
    rows = [S.row(s, {"name": S.name_cell(m, s), "close": S.ref_cell(m, f"co:{s}:close"), "on": S.ref_cell(m, f"co:{s}:close_date"),
                      "pe": S.ref_cell(m, f"co:{s}:pe")}) for s in by_cap(ctx, counted)[:12] if refs.usable(m, f"co:{s}:close")]
    if len(rows) < 3 or not usable(ctx, "header:prices_as_of"):
        ctx.omit("price", "the model holds no price history, and too few closes")
        return None
    # round 4: a row a company, named, its P/E printed at the row's end (one unnamed strip of twelve dots said nothing of whose they were)
    dots = [{"key": r["key"], "group": r["cells"]["name"]["text"], "name": r["cells"]["name"]["text"], "x": raw(ctx, f"co:{r['key']}:pe"),
             "cell": r["cells"]["pe"]} for r in rows
            if refs.usable(m, f"co:{r['key']}:pe")]
    dropped = [{"member": r["key"], "why": "no P/E"} for r in rows if not refs.usable(m, f"co:{r['key']}:pe")]
    chart = [S.visual("valuation_dots", "close_pe", "P/E at the latest close, the largest companies",
                       {"dots": dots, "members": [d["key"] for d in dots], "dropped": dropped, "table": "closes", "each": True},
                       "A row a company, its dot its P/E at its latest close, on a scale from zero; a loss has no P/E.", span=6)] if dots else []
    if not dots:           # ov r1 (Payments and fintech: a chart's title and note over nothing drawn)
        for r in rows:
            r["cells"].pop("pe")
    cols = [c for c in (S.col("name", "Company"), S.col("close", "Close", True), S.col("on", "On", True), S.col("pe", "P/E", True)) if dots or c["id"] != "pe"]
    blocks = [*chart, S.table("closes", "Latest closes, the largest by market value", cols, rows, span=6 if dots else 12)]
    return S.section("price", "price", "Prices", H.for_section("price", m), blocks)


def ownership(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    counted = sorted(set(counted_members(ctx)))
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
