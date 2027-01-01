"""F, design round 2: the pages that give the analysis deck its depth (the brief's point 1), every figure a model cell:
- how the money moves: the industry's money-flow map (the primer's, where one is stored; else the flows every company of the family has,
  each arrow carrying the model's figure for it);
- the parts side by side: a scorecard, a row a part and a column a measure of its family (a maker's growth, margin, return, cash and debt;
  a lender's return on assets, income on assets, bad loans and growth), each cell shaded by where it stands;
- five years: small multiples of each part's revenue (the same companies every year) and of its EBITDA margin (a lender's net margin);
- who grows and who earns: the largest companies' three-year revenue growth against their margin, coloured by part;
- the largest companies, a page each: their five years (revenue, margins, cash), their figures and what they do in their own words.
A page the model cannot fill (too few parts, years or companies with the figures) is left out with why (ctx.omit), never drawn half."""
from __future__ import annotations

import re

from ...contracts import DocSection
from ...narrative import blurbs as BL
from ...narrative import text as T
from .. import refs
from .. import spec as S
from .base import (LEADERS, Ctx, by_revenue, counted_layers, counted_members, groups_apart, is_lender_layer, label, largest_companies, of_part, raw, sized_layers,
                   theme_margin_key, title_fits, usable)

MULTIPLES = 9            # at most this many parts in a page of small multiples (the largest by revenue)
SCATTER_MAX = 40         # the largest companies in the growth and margin scatter
TOP_GROWERS = 10         # round 4: the title names the fastest grower of this many largest companies
PROFILE_MIN, PROFILE_MAX = LEADERS, 8          # rel236: the largest companies always have their pages, however many parts there are


def _lender(ctx: Ctx) -> bool:
    xs = counted_layers(ctx)
    return bool(xs) and sum(1 for x in xs if is_lender_layer(ctx, x.def_.id)) * 2 > len(xs)


def _largest_parts(ctx: Ctx, most: int) -> list:
    return sorted(counted_layers(ctx), key=lambda x: -(raw(ctx, f"layer:{x.def_.id}:revenue:sum") or 0.0))[:most]


# ---------- how the money moves ----------
BUYERS = {"name": "Their customers", "role": "buy what they make or provide"}
COSTS = {"name": "Suppliers and staff", "role": "paid for materials, services and wages"}


def both_sides(mf: dict) -> dict:
    """R211 (the owner's Automotive deck, page 4: four suppliers paid on the right, nothing on the left, under a title that promised who pays the
    makers): a primer's money map with no payer of the industry gets its customers, one with nobody paid gets its suppliers and staff: true of any
    business that sells something, said in the program's own words."""
    actors, flows = list(mf["actors"]), list(mf["flows"])
    if not any(f["to"] == 0 for f in flows):
        actors.append(BUYERS)
        flows.append({"from": len(actors) - 1, "to": 0, "for": "What they sell", "own": True})
    if not any(f["from"] == 0 for f in flows):
        actors.append(COSTS)
        flows.append({"from": 0, "to": len(actors) - 1, "for": "Running costs", "own": True})
    return {**mf, "actors": actors, "flows": flows}


def money_cells(mf: dict) -> tuple[list[dict], list[dict], list[dict]]:
    """(the boxes, the arrows, the headline) of a primer's money map with both its sides; what the program added is not marked as AI's words."""
    mf = both_sides(mf)
    items = [{"title": S.text_cell(a["name"], ai=a not in (BUYERS, COSTS)), "text": S.text_cell(a.get("role") or "", ai=a not in (BUYERS, COSTS))}
             for a in mf["actors"]]
    flows = [{"a": f["from"], "b": f["to"], "text": S.text_cell(f["for"], ai=not f.get("own"))} for f in mf["flows"]]
    name = str(mf["actors"][0]["name"]).strip()
    head = [{"text": "Who pays "}, {"text": name if name[1:2].isupper() else name[:1].lower() + name[1:], "ai": True},
            {"text": ", and where that money goes next"}]
    return items, flows, head


def money(ctx: Ctx) -> DocSection | None:
    mf = (ctx.primer or {}).get("money_flow")
    if mf and mf.get("actors"):
        items, flows, head = money_cells(mf)
        how = "Each arrow is money paid, from the payer to the one paid, and what it pays for; the middle box is the industry's companies."
    else:
        if not usable(ctx, "theme:revenue:sum"):
            ctx.omit("money", "no revenue figure for the companies counted")
            return None
        items, flows, head = (_insurer_flow(ctx) if _family(ctx) == "insurance" else _lender_flow(ctx) if _lender(ctx) else _maker_flow(ctx))
        how = ("Each arrow is money paid, from the payer to the one paid; the figure on it comes from the filed accounts of "
               "the companies counted.")
    blocks = [S.visual("money_flow", "money", "Who pays whom", {"items": items, "flows": flows}, how, min_h=3.6)]
    return S.section("money", "money_flow", "How the money moves", head, blocks)


def _cell(ctx: Ctx, ref: str, fallback: str = "") -> list[dict]:
    return [S.ref_cell(ctx.model, ref)] if usable(ctx, ref) else ([{"text": fallback}] if fallback else [])


def _on_arrow(ctx: Ctx, ref: str, before: str, without: str, loss: str = "", after: str = "") -> list[dict]:
    """rel218: an arrow's words that end in a figure, written for what the figure says: `without` when there is none ("an EBITDA margin of a
    margin"), `loss` when it is below zero (the live Biotech page: "tax and dividends, from a median net margin of -4.3%": a loss pays none)."""
    if not usable(ctx, ref):
        return [{"text": without}]
    v = raw(ctx, ref)
    return [{"text": loss if loss and v is not None and v < 0 else before}, S.ref_cell(ctx.model, ref)] + ([{"text": after}] if after else [])


def _maker_flow(ctx: Ctx):
    m = ctx.model
    items = [{"title": S.text_cell("The companies counted"), "text": S.text_cell("")},
             {"title": S.text_cell("Customers"), "text": S.text_cell("buy what the companies make or provide")},
             {"title": S.text_cell("Suppliers and staff"), "text": S.text_cell("paid for materials, services and wages")},
             {"title": S.text_cell("Lenders"), "text": S.text_cell("paid interest on what they lend")},
             {"title": S.text_cell("The state and shareholders"), "text": S.text_cell("paid tax, then dividends")}]
    debt = raw(ctx, "theme:debt_equity:median") if usable(ctx, "theme:debt_equity:median") else None
    no_debt = debt is not None and 0 <= debt < 0.05                       # it would print "0.0x equity"
    flows = [{"a": 1, "b": 0, "text": _cell(ctx, "theme:revenue:sum") + [{"text": " of revenue, the latest year"}]},
             {"a": 0, "b": 2, "text": _on_arrow(ctx, "theme:ebitda:weighted", "running costs, leaving an EBITDA margin of ", "running costs",
                                                "running costs above revenue, an EBITDA margin of ")},
             {"a": 0, "b": 3, "text": [{"text": "interest; the median company has almost no debt"}] if no_debt else
              _on_arrow(ctx, "theme:debt_equity:median", "interest, on a median debt of ", "interest on what they borrow", after=" equity")},
             {"a": 0, "b": 4, "text": _on_arrow(ctx, "theme:net:median", "tax and dividends, from a median net margin of ", "tax and dividends, from the profit",
                                                "tax; the median net margin is a loss, ")}]
    head = ([{"text": "Customers pay the companies "}, S.ref_cell(m, "theme:revenue:sum"), {"text": " a year"}] +
            (_left_of_it(ctx)
             if usable(ctx, "theme:ebitda:weighted") and (raw(ctx, "theme:ebitda:weighted") or 0) > 0 and not _thin(ctx, "theme:ebitda:weighted") else [{"text": ", and the companies pay suppliers, staff, lenders and the state"}]))
    return items, flows, head


def _left_of_it(ctx: Ctx) -> list[dict]:
    """ov r1 (Cybersecurity: "Customers pay the companies $50.1 bn a year; 17.7% of it is left", with CrowdStrike's EBITDA not stored): the share left is "of it"
    only where every company with a revenue figure files an EBITDA margin; else it is told of the companies that do."""
    m, a, r = ctx.model, ctx.model.aggregates.get("theme:ebitda:weighted"), ctx.model.aggregates.get("theme:revenue:sum")
    share = S.ref_cell(m, "theme:ebitda:weighted")
    if a is None or r is None or a.n >= r.n:
        return [{"text": "; "}, share, {"text": " of it is left after running costs"}]
    return [{"text": "; the "}, S.ref_cell(m, "theme:ebitda:weighted#n"), {"text": " that file both figures keep "}, share, {"text": " after running costs"}]


def _thin(ctx: Ctx, ref: str) -> bool:
    """design round 3: a figure of under two thirds of the companies it could cover (a title citing it must say whose)."""
    from ...gates.design import SCOPE_MIN, _partial
    p = _partial(ctx.model, ref)
    return bool(p) and p[0] < p[1] * SCOPE_MIN


def _family(ctx: Ctx) -> str:
    return str(getattr(ctx.model.lens, "family", "") or "")


def _insurer_flow(ctx: Ctx):
    """design round 2: an insurer's money is premiums in, claims and costs out, the float invested between (not a lender's loans)."""
    m = ctx.model
    f = "family:insurance"
    items = [{"title": S.text_cell("The insurers counted"), "text": S.text_cell("")},
             {"title": S.text_cell("Policyholders"), "text": S.text_cell("pay premiums for cover")},
             {"title": S.text_cell("Claims, agents and staff"), "text": S.text_cell("claims paid, commissions and running costs")},
             {"title": S.text_cell("Investments"), "text": S.text_cell("the premiums held until claims fall due")},
             {"title": S.text_cell("The state and shareholders"), "text": S.text_cell("paid tax, then dividends")}]
    flows = [{"a": 1, "b": 0, "text": _cell(ctx, "theme:revenue:sum") + [{"text": " of premiums and investment income, the latest year"}]},
             # ov252 (step 5, US insurance: "a median claims ratio of stated; combined ratio stated"): a ratio is named only with its figure
             {"a": 0, "b": 2, "text": _on_arrow(ctx, f"{f}:claims_ratio:median", "claims, a median claims ratio of ", "claims and running costs") +
              ([{"text": "; combined ratio "}, S.ref_cell(m, f"{f}:combined_ratio:median")] if usable(ctx, f"{f}:combined_ratio:median") else [])},
             {"a": 0, "b": 3, "text": _on_arrow(ctx, f"{f}:solvency:median", "the float, invested; solvency a median ", "the float, invested")},
             {"a": 3, "b": 0, "text": [{"text": "investment income"}]},
             {"a": 0, "b": 4, "text": _on_arrow(ctx, f"{f}:roe:median", "tax and dividends, from a median return on equity of ",
                                                "tax and dividends, from the profit", "tax; the median return on equity is a loss, ")}]
    head = [{"text": "Policyholders and investments bring the insurers "}, S.ref_cell(m, "theme:revenue:sum"), {"text": " a year"}]
    if usable(ctx, f"{f}:combined_ratio:median"):
        head += [{"text": "; the median of the "}, S.ref_cell(m, f"{f}:combined_ratio:median#n"), {"text": " with a figure for it pays out "},
                 S.ref_cell(m, f"{f}:combined_ratio:median"), {"text": " of its premiums in claims and costs"}]
    return items, flows, head


def _lender_flow(ctx: Ctx):
    m = ctx.model
    items = [{"title": S.text_cell("The lenders counted"), "text": S.text_cell("")},
             {"title": S.text_cell("Depositors and lenders to them"), "text": S.text_cell("fund the loans")},
             {"title": S.text_cell("Borrowers and other customers"), "text": S.text_cell("pay interest on their loans, and fees")},
             {"title": S.text_cell("Staff and the bad loans"), "text": S.text_cell("running costs and loans written off")},
             {"title": S.text_cell("The state and shareholders"), "text": S.text_cell("paid tax, then dividends")}]
    flows = [{"a": 1, "b": 0, "text": [{"text": "deposits and borrowings"}]},
             {"a": 2, "b": 0, "text": _cell(ctx, "theme:revenue:sum") + [{"text": " of income, the latest year"}]},
             {"a": 0, "b": 1, "text": _on_arrow(ctx, "theme:nii_assets:median", "interest, leaving income on assets of ", "interest on their money")},
             {"a": 0, "b": 3, "text": _on_arrow(ctx, "theme:gnpa:median", "costs and provisions; median gross bad loans ", "costs and provisions")},
             {"a": 0, "b": 4, "text": _on_arrow(ctx, "theme:roa:median", "tax and dividends, from a median return on assets of ",
                                                "tax and dividends, from the profit", "tax; the median return on assets is a loss, ")}]
    # ov r1 (US Regional banks: "Borrowers pay the lenders $309.0 bn a year", State Street's custody fees in it and the interest paid to depositors already
    # taken off): a lender's revenue is its income, whoever pays it
    head = ([{"text": "The lenders take in "}, S.ref_cell(m, "theme:revenue:sum"), {"text": " of income a year"}] +
            ([{"text": "; the median lender keeps "}, S.ref_cell(m, "theme:roa:median"), {"text": " of its assets as profit"}]
             if usable(ctx, "theme:roa:median") else []))
    return items, flows, head


# ---------- the parts side by side ----------
MAKER_COLS = [("revenue_3y", "growth", "Revenue growth a year, 3 years", "higher"), ("ebitda", "median", "EBITDA margin", "higher"),
              ("roce", "median", "ROCE", "higher"), ("cfo_to_profit", "median", "Cash / profit", "higher"),
              ("debt_equity", "median", "Debt / equity", "lower"), ("pe", "median", "P/E", "lower")]
LENDER_COLS = [("revenue_3y", "growth", "Income growth a year, 3 years", "higher"), ("roa", "median", "Return on assets", "higher"),
               ("nii_assets", "median", "NII / assets", "higher"), ("gnpa", "median", "Gross NPA", "lower"),
               ("roe", "median", "ROE", "higher"), ("pb", "median", "P/B", "lower")]


def _lower(cols: list[tuple]) -> str:
    """ov r1 (a low P/E drawn as the "better" cell, with nothing to say so): the measures on which the lower figure takes the darker cell, named."""
    low = [c[2] for c in cols if c[3] == "lower"]
    return f" (for {' and '.join(low)}, the lower figure)" if low else ""


TITLE_PREFER = ("roce", "roe", "nii_assets", "ebitda", "roa")      # vet round 2: the scorecard's title measure, in this order


def _why_none(ctx: Ctx, ref: str) -> str:
    """What a cell with no median prints: ov r1 (Medical devices: "–", not stored, here, and "few" for the same median two pages on): the mark the tables print."""
    from .. import fmt
    try:
        return fmt.TOO_FEW if refs.resolve(ctx.model, ref).state == "too_few" else fmt.DASH
    except refs.UnknownRef:
        return fmt.TOO_FEW if refs.of_few(ctx.model, ref) else fmt.DASH


def scorecard(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    parts = _largest_parts(ctx, 10)
    if len(parts) < 2:
        ctx.omit("scorecard", "fewer than two parts with figures of their own")
        return None
    lender = _lender(ctx)
    spec_ = LENDER_COLS if lender else MAKER_COLS
    cols = [c for c in spec_ if sum(1 for x in parts if usable(ctx, f"layer:{x.def_.id}:{c[0]}:{c[1]}")) >= 2]
    if len(cols) < 3:
        ctx.omit("scorecard", "fewer than three measures with a median for two parts")
        return None
    rows = []
    for x in parts:
        lid = x.def_.id
        cells = {k: (S.ref_cell(m, f"layer:{lid}:{k}:{how}") if usable(ctx, f"layer:{lid}:{k}:{how}") else {"text": _why_none(ctx, f"layer:{lid}:{k}:{how}")}) for k, how, _l, _b in cols}
        rows.append({"key": lid, "name": x.def_.name, "cells": cells})
    # vet round 2 (live IT services: this page and "How the parts earn" both titled "Data centres ... 49.6%"): the title leads with a
    # measure other than the margin the parts' chart is titled with, ROCE or ROE first
    shown = theme_margin_key(ctx)
    pick = [c for c in cols if c[1] == "median" and c[0] != shown and c[0] in TITLE_PREFER]
    pick.sort(key=lambda c: TITLE_PREFER.index(c[0]))
    def leaders(col) -> list:
        """The parts at the top of a column, by the figure as printed (ov r1, Quantum computing: one part "leads" at 3.9% beside another at 3.9%)."""
        k, how, _l, _b = col
        agg = lambda x: m.aggregates.get(f"layer:{x.def_.id}:{k}:{how}")          # noqa: E731
        cand = [x for x in parts if usable(ctx, f"layer:{x.def_.id}:{k}:{how}")]
        # design round 3: the part a title names leads on a median of three companies or more where any part has one
        cand = [x for x in cand if agg(x) is not None and agg(x).n >= 3] or cand
        text = lambda x: S.ref_cell(m, f"layer:{x.def_.id}:{k}:{how}")["text"]          # noqa: E731
        best = max(cand, key=lambda x: raw(ctx, f"layer:{x.def_.id}:{k}:{how}") or 0)
        return [best] + [x for x in cand if x is not best and text(x) == text(best)]
    pick = pick or [cols[1] if len(cols) > 1 else cols[0]]
    col = next((c for c in pick if len(leaders(c)) == 1), pick[0])
    (key, how_, lab, _b), top = col, leaders(col)
    best, lab = top[0], lab.lower() if not lab[:2].isupper() else lab
    theme_ref = f"theme:{key}:{how_}"
    some = _of_drawn(ctx, parts, "shown")
    of = "" if some else " the parts"
    head = [*some, S.layer_cell(m, best.def_.id)] + ([{"text": " and "}, S.layer_cell(m, top[1].def_.id), {"text": f" lead{of} on {lab}, each with a median of "}]
                                                     if len(top) == 2 else [{"text": f" leads{of} on {lab}, a median of "}]) + [
        S.ref_cell(m, f"layer:{best.def_.id}:{key}:{how_}")]
    if usable(ctx, theme_ref):
        head += [{"text": " against "}, S.ref_cell(m, theme_ref), {"text": " for the companies counted that file it"}]
    blocks = [S.visual("scorecard", "scorecard", "The parts side by side", {"rows": rows, "cols": [{"id": k, "label": l_, "better": b}
                                                                                                    for k, _h, l_, b in cols]},
                       "A row a part, a column a measure, each the part's median (growth: its companies together); the darker the cell, the "
                       "better the part stands on it among the parts shown" + _lower(cols) + ".", min_h=2.0)]
    return S.section("scorecard", "scorecard", "The parts side by side", head, blocks)


# ---------- five years ----------
SPEAKS_FOR = 0.5          # a part's five years are drawn when the companies in them have at least this share of the part's latest revenue


def _speaks(ctx: Ctx, lid: str) -> bool:
    """Whether the companies that report every year stand for the part. Release 246 (the US Semiconductors: "Memory chip makers" ended five
    years at $244 m, its one long-listed small company, while Micron's $133 bn was in the part's total): a series of the part's lesser half
    is not the part's story, and its margin is not the part's either."""
    m = ctx.model
    now, s = m.aggregates.get(f"layer:{lid}:revenue:sum"), m.series.get(f"layer:{lid}:sales:series")
    last = next((p.value for p in reversed(s.points if s else []) if p.value is not None), None)
    return now is None or not now.value or last is None or last >= SPEAKS_FOR * now.value


def _groups(ctx: Ctx, metric: str) -> tuple[list[dict], list[dict]]:
    m = ctx.model
    groups, gone = [], []
    for x in _largest_parts(ctx, MULTIPLES):
        sid = f"layer:{x.def_.id}:{metric}:series"
        s = m.series.get(sid)
        pts = [p for p in (s.points if s else []) if p.value is not None]
        if len(pts) < 3:
            gone.append({"member": x.def_.id, "why": "fewer than three years of the same companies' figures"})
            continue
        if not _speaks(ctx, x.def_.id):
            gone.append({"member": x.def_.id, "why": "its companies that report every year have less than half its revenue"})
            continue
        groups.append({"key": x.def_.id, "name": x.def_.name, "points": [{"label": p.label, "value": p.value, "cell": S.ref_cell(m, f"{sid}@{p.label}")}
                                                                       for p in pts]})
    return groups, gone


def _company_groups(ctx: Ctx, key: str = "sales") -> list[dict]:
    """vet round 2: the largest counted companies' own yearly figures as small-multiple groups (a theme with fewer than two parts of three
    companies or more has no part series to compare: Air conditioners, once a conglomerate with no stored segment stopped making its third
    part); each with three years or more, up to MULTIPLES."""
    m = ctx.model
    out = []
    for sym in by_revenue(ctx, counted_members(ctx)):
        mc = m.companies.get(sym)
        if mc is None or mc.decision.role != "core" or mc.figures is None:
            continue
        pts = [h for h in (mc.figures.history or {}).get(key) or [] if h.value is not None and h.period is not None][-5:]
        if len(pts) >= 3:
            out.append({"key": sym, "name": S.name_cell(m, sym)["text"], "points": [{"label": h.period.label, "value": h.value,
                                                                         "cell": S.ref_cell(m, f"co:{sym}:hist:{key}:{h.period.label}")}
                                                                        for h in pts]})
        if len(out) >= MULTIPLES:
            break
    return out


TWO_LINES = 212                  # characters a title of figures holds on its two lines


def _of_drawn(ctx: Ctx, groups: list, how: str = "drawn") -> list[dict]:
    """ov r1 (Airlines and travel: "ends five years with the widest EBITDA margin of the parts, 16.6%", two parts drawn and another at 19.1% two pages
    before): a part leads only the parts the page draws, and the title says so when the theme has more. ov r35 (Paper: "leads the parts on ROCE, a median
    of 11.0%" and "the widest EBITDA margin of the parts, 14.3%", with the two specialty makers at 18% and 15.7%): a part too small for a median counts too."""
    return [] if len(groups) == len(sized_layers(ctx)) else [{"text": f"Of the {T.number_word(len(groups))} parts {how}, "}]


def _of_two(groups: list[dict], most: str, more: str) -> str:
    """ov r1 (Renewable energy: "Of the two parts drawn, ... grew fastest"): of two, one is faster, not the fastest."""
    return more if len(groups) == 2 else most


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_YEAR_END = re.compile(rf"(?:({'|'.join(_MONTHS)})[a-z]* )?(\d{{4}})\b")


def _span(g: dict) -> float:
    """How many years a line grows over, by its own labels: "Dec 2022" to "Dec 2025" is three, whose line has four points; to Mar 2026, three and a quarter."""
    ends = [_YEAR_END.match(str(g["points"][i]["label"])) for i in (0, -1)]
    if not all(ends):
        return float(max(len(g["points"]) - 1, 1))
    at = [int(e[2]) + _MONTHS.index(e[1] or "Dec") / 12 for e in ends]
    return max(at[1] - at[0], 1.0)


def _yearly(g: dict) -> float:
    """What a line's last figure is of its first, a year."""
    a, z = g["points"][0], g["points"][-1]
    if not a["value"] or a["value"] < 0 or z["value"] < 0:
        return 0.0
    return (z["value"] / a["value"]) ** (1 / _span(g))


def _fastest(groups: list[dict]) -> dict:
    """ov r1 (US Telecom: "Aeluma grew fastest of the seven companies", from $0.2 m to $4.5 m): the line of the fastest growth, one from a base so small that a
    rate of it means nothing (deepdive.tiny_base, the company decks' own "n.m.") left to the others where there are any."""
    from ....deepdive import tiny_base
    fair = [g for g in groups if tiny_base([p["value"] for p in g["points"]], len(g["points"]) - 1) is None]
    return max(fair or groups, key=_yearly)


def _grew(groups: list[dict], best: dict, tail: str) -> str:
    """ov r1 (Nuclear: "Energy Fuels grew fastest of the three companies ... over five years", with four years of enCore Energy, which grew faster a year):
    lines are ranked by their growth a year, and the years are said only when every line has them; where all of them fell, one fell least. The years are
    those between the ends (Mar 2022 to Mar 2026 was called "five years": the growth of four)."""
    same = len({round(_span(g)) for g in groups}) == 1          # (four years and four and a quarter, where a company moved its year end, are both four)
    word = ("grew " + _of_two(groups, "fastest", "faster")) if _yearly(best) >= 1 else "shrank " + _of_two(groups, "least", "less")
    left = [g for g in groups if g is not best and _yearly(g) > _yearly(best)]          # (those left out for their tiny base)
    return f" {word}" + (tail + f" over {T.number_word(round(_span(best)))} years" if same else " a year" + tail) + (
        f" (leaving out {T.join_and([str(g['name']) for g in left])}, from a tiny base)" if left else "") + ", "


def trend_revenue(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    groups, gone = _groups(ctx, "sales")
    if len(groups) < 2:
        cos = _company_groups(ctx)
        if len(cos) < 3:
            ctx.omit("trend_revenue", "fewer than two parts, or three of the largest companies, with three years of revenue")
            return None
        best = _fastest(cos)
        b = best["points"][-1]
        # ov252 (US insurance: "Guidewire grew fastest of the three largest", beside Chubb's $59 bn): the largest are named so only when they are
        biggest = {g["key"] for g in cos} == set(by_revenue(ctx, [s for s in counted_members(ctx) if usable(ctx, f"co:{s}:revenue")])[:len(cos)])
        whom = f"{T.number_word(len(cos))} largest companies" if biggest else f"{T.number_word(len(cos))} companies with yearly figures on file"
        head = [S.name_cell(m, best["key"]), {"text": _grew(cos, best, f" of the {whom}") + "its revenue reaching "}, b["cell"],
                {"text": f" in {b['label']}"}]
        blocks = [S.visual("small_multiples", "trend_revenue", f"Revenue of the {'largest ' if biggest else ''}companies{'' if biggest else ' with yearly figures on file'}, year by year",
                           {"groups": cos, "shared": False, "dropped": gone},
                           "One small chart a company, each on its own scale: its own filed revenue, oldest on the left; the first and the "
                           "latest year are printed.", min_h=3.0)]
        return S.section("trend_revenue", "trend_revenue", "Five years: revenue", head, blocks)
    best = _fastest(groups)
    b = best["points"][-1]
    head = [*_of_drawn(ctx, groups), S.layer_cell(m, best["key"]), {"text": _grew(groups, best, "") + "the revenue of its companies that report every year reaching "}, b["cell"],
            # ov r1 (Telecom: "Tower infrastructure grew fastest over five years ... with growth of +11.5% a year over the last three", another part at +13.0%
            # on the next page): the end of the line it is said of, and no other set of companies' growth
            {"text": f" in {b['label']}"}]
    blocks = [S.visual("small_multiples", "trend_revenue", "Revenue of each part, the same companies every year",
                       {"groups": groups, "shared": False, "dropped": gone},
                       "One small chart a part, each on its own scale: the revenue of the companies that report every year shown, oldest on "
                       "the left; the first and the latest year are printed.", min_h=3.0)]
    return S.section("trend_revenue", "trend_revenue", "Five years: revenue", head, blocks)


def trend_margin(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    metric = "net" if _lender(ctx) else "ebitda"
    groups, gone = _groups(ctx, metric)
    if len(groups) < 2:
        ctx.omit("trend_margin", "fewer than two parts with three years of the same companies' margin")
        return None
    best = max(groups, key=lambda g: g["points"][-1]["value"])
    b = best["points"][-1]
    word = "net" if metric == "net" else "EBITDA"
    some = _of_drawn(ctx, groups)
    head = [*some, S.layer_cell(m, best["key"]), {"text": f" ends {T.number_word(len(best['points']))} years with the {_of_two(groups, 'widest', 'wider')} {word} margin{'' if some else ' of the parts'}, "}, b["cell"],
            {"text": f" in {b['label']}"}]
    if len("".join(s["text"] for s in head)) + 45 <= TWO_LINES:          # (a part whose companies together keep more may have one that skips a year)
        head[-1] = {"text": f" in {b['label']}, for the companies that report every year"}
    blocks = [S.visual("small_multiples", "trend_margin", f"{word[:1].upper() + word[1:]} margin of each part, the same companies every year",
                       {"groups": groups, "shared": True, "dropped": gone},
                       f"One small chart a part, on one scale: the {word} margin of the companies that report every year shown, together "
                       "(their profit over their revenue); the first and the latest year are printed.", min_h=3.0)]
    return S.section("trend_margin", "trend_margin", f"Five years: {word} margin", head, blocks)


# ---------- who grows and who earns ----------
def growth_margin(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    lender = _lender(ctx)
    yk = "roa" if lender else "ebitda"
    counted = counted_members(ctx)
    pts, gone = [], []
    lname = {s: x.def_.name for x in ctx.model.layers for s in x.members}
    for s in by_revenue(ctx, counted)[:SCATTER_MAX]:
        xv, yv = raw(ctx, f"co:{s}:sales_3y"), raw(ctx, f"co:{s}:{yk}")
        if not (usable(ctx, f"co:{s}:sales_3y") and usable(ctx, f"co:{s}:{yk}")):
            xv = None                    # round 4: a figure that is not meaningful (n.m.) is not plotted ("Elitecon International, n.m.")
        if xv is None or yv is None:
            gone.append({"member": s, "why": "no three-year growth or margin figure", "size": raw(ctx, f"co:{s}:revenue")})
            continue
        pts.append({"key": s, "name": S.name_cell(m, s)["text"], "x": xv, "y": yv, "size": raw(ctx, f"co:{s}:revenue"), "group": lname[s],
                    "cells": {"x": S.ref_cell(m, f"co:{s}:sales_3y"), "y": S.ref_cell(m, f"co:{s}:{yk}")}})
    if len(pts) < 5:
        ctx.omit("growth_margin", "fewer than five of the largest companies with both figures")
        return None
    # round 4 (the coordinator's review: "Panyam Cements grew fastest of the largest", a ₹85 cr company): the fastest of the ten largest by
    # revenue (pts are in revenue order); a signed growth figure is never put after "grew" ("grew +5.1%")
    top = pts[:TOP_GROWERS]
    fast = max(top, key=lambda p: p["x"])
    # round 38 (US Steel: "Of the ten largest by revenue, Southern Copper grew fastest", with ArcelorMittal, POSCO and Nucor larger and no growth figure stored)
    figured = " with both figures" if any((g["size"] or 0) > (top[-1]["size"] or 0) for g in gone) else ""
    head = ([{"text": "Revenue growth of the companies together was "}, S.ref_cell(m, "theme:revenue_3y:growth"),
             {"text": " a year over three years; "}] if usable(ctx, "theme:revenue_3y:growth") else []) + \
        [{"text": f"{'of' if usable(ctx, 'theme:revenue_3y:growth') else 'Of'} the {T.number_word(len(top))} largest by revenue{figured}, "},
         S.name_cell(m, fast["key"]),
         {"text": " grew fastest, at " if fast["x"] > 0 else " shrank least, at "}, fast["cells"]["x"], {"text": " a year"}]
    meta = {"points": pts, "x_label": "Revenue growth a year, 3 years", "y_label": label(yk), "unit": "%", "members": [p["key"] for p in pts],
            "dropped": gone, "lead": S.name_cell(m, fast["key"])["text"]}
    blocks = [S.visual("scatter", "growth_margin", f"Revenue growth against {label(yk)}, the largest companies", meta,
                       f"A dot a company, its colour its part: further right grew faster over three years, higher earns more "
                       f"({label(yk)}); the dashed lines are the medians of the companies drawn; "
                       f"a name where there is room.",
                       min_h=3.6)]
    return S.section("growth_margin", "growth_margin", "Who grows and who earns", head, blocks)


# ---------- the largest companies, a page each ----------
# ---------- the family's own measures, company by company ----------
KPI_CHARTS = 2           # measures a page, side by side
KPI_MIN_CO = 3           # a measure is drawn when this many companies disclose it
KPI_BARS = 6             # companies a chart: the largest by revenue that disclose it (R213), the best first


def family_kpis(ctx: Ctx) -> list[DocSection] | None:
    """design round 2 (the brief's point 1, sector depth): the dominant family's own measures (a bank's CASA, NIM, bad loans; an insurer's
    combined ratio, persistency, solvency; a hospital's ARPOB and occupancy; a cement maker's capacity and EBITDA a tonne...), each a bar
    chart of the companies that disclose it, from the model's lens: four to a page, up to two pages. A measure no company has stored is
    one line on the lens page, never a chart."""
    from .lens import _measure, family_name, kpi_rows
    m = ctx.model
    fam = _family(ctx)
    rows = [k for k in kpi_rows(ctx) if k["status"] == "populated"]
    charts = []
    for k in rows:
        a = m.aggregates.get(k["ref"])
        if a is None or k["id"] in GENERIC_KPIS:
            continue
        items = []
        for sym in a.members:
            ref = f"co:{sym}:kpi:{fam}:{k['id']}"
            if usable(ctx, ref):
                items.append({"key": sym, "name": S.name_cell(m, sym)["text"], "value": raw(ctx, ref), "cell": S.ref_cell(m, ref)})
        if len(items) < KPI_MIN_CO:
            continue
        low = k["direction"] == "lower"
        # R213 (the live US Software deck: "SharonAI Holdings has the highest RPO / revenue, 2,425.6x", every other bar a sliver): the largest
        # companies by revenue, as on every other page; the best of all is a tiny company's odd ratio
        n = len(items)
        size = {s_: i for i, s_ in enumerate(by_revenue(ctx, [i["key"] for i in items]))}
        items = sorted(items, key=lambda i: size.get(i["key"], n))[:KPI_BARS]
        items.sort(key=lambda i: (i["value"] or 0) if low else -(i["value"] or 0))      # the best first
        charts.append((k, items, n))
    if not charts:
        ctx.omit("family_kpis", "no measure of the family's own is disclosed by enough companies to draw")
        return None
    out = []
    charts.sort(key=lambda c: -min(c[2], KPI_BARS))          # the measures most companies disclose; the rest are in the lens table
    for p in range(0, min(len(charts), KPI_CHARTS), KPI_CHARTS):
        page = charts[p:p + KPI_CHARTS]
        blocks = [S.visual("share_bars", f"kpi_bars:{k['id']}", _measure(k), {"items": items, "top_n": len(items), "unit": k["unit"], "keep_order": True},
                           f"Each bar is one company's {k['name']}, as it discloses it.",
                           span=12 // len(page), priority=1 if i == 0 else 2, min_h=1.8)
                  for i, (k, items, _) in enumerate(page)]
        k, items, n = page[0]
        top = items[0]
        word = "highest" if k["direction"] != "lower" else "lowest"
        fam_n = family_name(fam).lower()
        fam_n = fam_n if T.plural(fam_n) else f"{fam_n} companies"        # round 4: never "of the software that disclose it"
        # round 42 (IN Non-bank lenders: "Of the six largest, Bajaj Finance has the highest NII / assets", with Power Finance and REC larger and no figure
        # stored): the largest of those with the figure, as the chart's own words say
        head = ([{"text": f"Of the {T.number_word(len(items))} largest by revenue with a figure for it, "}, S.name_cell(m, top["key"]), {"text": f" has the {word} {k['name']}, "}] if n > len(items) else
                [S.name_cell(m, top["key"]), {"text": f" has the {word} {k['name']} of the {fam_n} with a figure for it, "}]) + \
            [top["cell"]]
        if usable(ctx, k["ref"]):          # ov r1: "the median of the 7 with a figure for it is few"
            head += [{"text": "; the median of the "}, S.ref_cell(m, k["ref"] + "#n"), {"text": " with a figure for it is "}, S.ref_cell(m, k["ref"])]
        blocks[-1] = blocks[-1].model_copy(update={"how_to_read": "Each bar is one company's value of the measure, as it discloses it: the six largest "
                                                                  "by revenue with a figure for it, the best first (the lowest where lower is better)."})
        out.append(S.section(f"family_kpis{'' if p == 0 else '_2'}", "family_kpis", f"{family_name(fam)}: their own measures", head, blocks))
    return out


GENERIC_KPIS = frozenset({"ebitda", "roce", "roe", "pb", "pe", "ev_ebitda", "sales_1y", "debt_ebitda", "roa"})   # drawn on other pages


# ---------- of each 100 of revenue: the margin bridge ----------
BRIDGE_COVER = 0.5       # design round 3: the bridge is drawn when at least half the companies have all three figures
BRIDGE_STEPS = (("bridge_revenue", "Revenue", "total", 1), ("bridge_costs", "Operating costs", "delta", -1), ("bridge_ebitda", "EBITDA", "total", 1),
                ("bridge_below", "Depreciation, interest, tax", "delta", -1), ("bridge_net", "Net profit", "total", 1))


def bridge_block(ctx: Ctx, bid: str = "bridge", span: int = 12, priority: int = 1):
    """The model's margin bridge for the companies counted together (model/aggregates.bridge): revenue, operating costs, EBITDA, what lies
    between EBITDA and net profit, net profit, each of revenue; None for a lenders' theme (no EBITDA) or when the bridge is not in the model."""
    m = ctx.model
    if _lender(ctx) or not all(usable(ctx, f"theme:{k}:weighted") for k, *_ in BRIDGE_STEPS):
        return None
    a = m.aggregates.get("theme:bridge_net:weighted")
    if a is None or a.n < 3 or a.n < a.of * BRIDGE_COVER:      # design round 3: a bridge of a few companies is not the theme's
        return None
    steps = []
    for k, name, kind, sign in BRIDGE_STEPS:
        ref = f"theme:{k}:weighted"
        steps.append({"name": name, "kind": kind, "value": sign * float(raw(ctx, ref) or 0.0), "cell": S.ref_cell(m, ref)})
    return S.visual("waterfall", bid, "Of each unit of revenue, where it goes", {"steps": steps, "unit": "%"},
                    "The companies counted together, each weighted by its revenue: from revenue, operating costs leave EBITDA; depreciation, "
                    "interest and tax, net of other income, leave net profit. Every step is a share of revenue.", min_h=2.8, span=span,
                    priority=priority)


def bridge(ctx: Ctx) -> DocSection | None:
    b = bridge_block(ctx)
    if b is None:
        ctx.omit("bridge", "a lenders' theme, or too few companies with revenue, EBITDA and net margins")
        return None
    left = groups_apart(ctx)
    return S.section("bridge", "bridge", "Where revenue goes", bridge_headline(ctx), [b, *([S.words("bridge_left", [{"text": left[0]["text"].lstrip()}, *left[1:]], priority=3)] if left else [])])


def bridge_headline(ctx: Ctx) -> list[dict]:
    m = ctx.model
    if (raw(ctx, "theme:bridge_net:weighted") or 0) < 0:          # ov r1: nobody "keeps −0.1% of revenue as net profit"
        return [{"text": "The "}, S.ref_cell(m, "theme:bridge_net:weighted#n"), {"text": " companies with all three figures (revenue, EBITDA and net margins) spend "
                "more than they earn: "}, S.ref_cell(m, "theme:bridge_costs:weighted"), {"text": " of revenue goes on operating costs and "},
                S.ref_cell(m, "theme:bridge_below:weighted"), {"text": " on depreciation, interest and tax"}]
    return [{"text": "The "}, S.ref_cell(m, "theme:bridge_net:weighted#n"), {"text": " companies with all three figures (revenue, EBITDA and "
            "net margins) keep "}, S.ref_cell(m, "theme:bridge_net:weighted"), {"text": " of revenue as net profit: "},
            S.ref_cell(m, "theme:bridge_costs:weighted"), {"text": " goes on operating costs and "}, S.ref_cell(m, "theme:bridge_below:weighted"),
            {"text": " on depreciation, interest and tax"}]


HIST = (("sales", "Revenue"), ("ebitda", "EBITDA margin"), ("net", "Net margin"), ("cfo", "Cash from operations"))
# polish171 (live private banks: Axis Bank's "Cash from operations" at −₹8,637 cr): a lender's operating cash swings with its deposits and
# loans, so its page draws its own measures over the years where stored (return on assets, gross NPA), else its net profit; never that cash
LENDER_HIST = (("sales", "Revenue"), ("net", "Net margin"), ("roa", "Return on assets"), ("gnpa", "Gross NPA"), ("profit", "Net profit"))
HIST_SHOWN = 4
PART_YEAR = re.compile(r"\s\d+m\b")          # sweep198: a part year's label ("Mar 2024 8m", figures/rows)


def profile(ctx: Ctx, sym: str, i: int) -> DocSection | None:
    from . import pictures as P
    if (got := P.company(ctx, sym)) is not None:     # deck241: the share price over the profit, when the server keeps its closes
        return got
    m = ctx.model
    mc = m.companies[sym]
    f = mc.figures
    hist = (f.history or {}) if f else {}
    groups = []
    for key, name in (LENDER_HIST if is_lender_layer(ctx, mc.decision.layer_id) else HIST):
        pts = [h for h in hist.get(key) or [] if h.value is not None and h.period is not None][-5:]
        # ov r1 (Aeluma: a line of its EBITDA margin at −218.2%, "n.m." in the table of every company): a figure that means nothing is no picture either
        if len(pts) >= 3 and len(groups) < HIST_SHOWN and not any(refs.no_margin(key, h.value) for h in pts) and not (
                key in ("ebitda", "net") and refs.resolve(m, f"co:{sym}:{key}").state == "not_meaningful"):
            groups.append({"key": key, "name": name, "points": [{"label": h.period.label, "value": h.value,
                                                                  "cell": S.ref_cell(m, f"co:{sym}:hist:{key}:{h.period.label}")} for h in pts]})
    if len(groups) < 2:
        return None
    lid = mc.decision.layer_id
    tiles = []
    # round 4: a bank's own measures on its page (its tiles were revenue, ROE, P/E and market value, beside an empty slot)
    keys = ((("revenue", "Revenue, latest year"), ("roa", "ROA"), ("nii_assets", "NII / assets"), ("gnpa", "Gross NPA"), ("roe", "ROE"),
             ("pb", "P/B"), ("pe", "P/E"), ("net", "Net margin"), ("cap", "Market value")) if is_lender_layer(ctx, mc.decision.layer_id) else
            (("revenue", "Revenue, latest year"), ("ebitda", "EBITDA margin"), ("roce", "ROCE"), ("roe", "ROE"), ("pe", "P/E"),
             ("cap", "Market value")))
    for k, lab in keys:
        if refs.usable(m, f"co:{sym}:{k}") and len(tiles) < 6:
            tiles.append({"key": k, "label": lab, "value": S.ref_cell(m, f"co:{sym}:{k}"), "sub": []})
    n = max(len(g["points"]) for g in groups)
    trend = S.visual("small_multiples", f"profile:{sym}", f"{T.number_word(n)[:1].upper()}{T.number_word(n)[1:]} years", {"groups": groups, "shared": False, "cols": 2},
                     f"Each small chart is one of the company's own filed figures over its last {T.number_word(n)} years, each on its own scale; the first "
                     "and the latest year are printed.", min_h=2.4, span=8)
    tile_b = S.visual("kpi_tiles", f"profile_tiles:{sym}", "Its figures", {"tiles": tiles},
                      "Each tile is one of the company's figures: its latest filed figure, market value at the latest close.", min_h=1.4,
                      span=4, priority=2) if tiles else None
    # the trend and the figures side by side, in turn the other way round, so no two pages in a row lead with the same picture
    blocks = [b for b in ((trend, tile_b) if i % 2 == 0 else (tile_b, trend)) if b is not None]
    if len(blocks) == 2:
        blocks[0] = blocks[0].model_copy(update={"priority": 1})
    line = ctx.blurbs.get(sym) or ""
    if line:
        blocks.append(S.words(f"profile_does:{sym}", [S.blurb_cell(m, sym, line)], priority=2))
    rv = groups[0]["points"]
    share = f"co:{sym}:share:{lid}"
    # the sentence opens on the measure, never on the company's name (a name may start in lower case: N4)
    what = groups[0]["name"]
    head, part = [{"text": f"{what[:1].upper()}{what[1:]} at "}, S.name_cell(m, sym)], []
    if raw(ctx, f"layer:{lid}:members:count") == 1:
        head += [{"text": ", the one company counted in "}, S.layer_cell(m, lid), {"text": ","}]          # ov r1: "with 100.0% of the revenue of" its own part
    elif some := refs.short_of_revenue(m, lid):          # ov r1 ("Phoenix Mills, with 100.0% of the revenue of Mall owners": the other one has no figure stored)
        head += [{"text": ", the one company with a revenue figure in "}, S.layer_cell(m, lid), {"text": ","}] if some == 1 else []
    elif refs.usable(m, share) and refs.display(m, share) != "0.0%":          # (Aeluma: "with 0.0% of the revenue of")
        part = [S.ref_cell(m, share), *of_part(ctx, lid, "revenue", sym=sym)]
    # sweep198 (Allcargo Global in the logistics and ports themes: "went from ₹5,642 cr in Mar 2024 8m to ₹12,758 cr in Mar 2026"): a part
    # year is never the start or the end of the change the headline states (its months' digit printed as a number, C1, and eight months
    # set against twelve); the change runs between the first and the latest whole years, else the latest whole year is stated alone
    whole = [p for p in rv if not PART_YEAR.search(str(p["label"]))]
    if len(whole) >= 2:
        head += [{"text": " went from "}, whole[0]["cell"], {"text": f" in {whole[0]['label']} to "}, whole[-1]["cell"],
                 {"text": f" in {whole[-1]['label']}"}]
    elif whole:
        head += [{"text": " was "}, whole[-1]["cell"], {"text": f" in {whole[-1]['label']}"}]
    else:
        return None
    if part:          # its share of its part in the title where that stands on two lines, else in a sentence on the page
        if title_fits(longer := [*head[:2], {"text": ", with "}, *part, {"text": ","}, *head[2:]]):
            head = longer
        else:
            blocks.append(S.words(f"profile_share:{sym}", [{"text": "It has "}, *part, {"text": "."}], priority=2))
    # round 4: the kicker is the company's printed name ("UltraTech Cement", not "UltraTech Cement Ltd"), as everywhere else
    return S.section(f"profile:{sym}", "profile", S.name_cell(m, sym)["text"], head, blocks)


def profiles(ctx: Ctx, n: int) -> list[DocSection]:
    """The largest companies, a page each: every one of the theme's largest (largest_companies: by revenue, and the largest by market value),
    whatever the number of companies in its part (rel236: Hindustan Aeronautics, Defence's largest, had none: its part has two companies).
    One of them whose figures can't fill a page is said by name with why, on the last of these pages, and the next largest takes its place."""
    if n <= 0:
        return []
    lead = largest_companies(ctx, n)
    out, gone = [], []
    for s in lead + [s for s in by_revenue(ctx, counted_members(ctx)) if s not in lead]:
        if len(out) >= n:
            break
        sec = profile(ctx, s, len(out))
        if sec is not None:
            out.append(sec)
        elif s in lead:
            gone.append(s)
    from . import pictures as P
    out = P.years_behind(ctx, out)          # deck241: every filed year the small charts drew, in tables right behind the pictures
    if out and gone:
        spans: list[dict] = [{"text": "Among the largest and without a page of its own, for want of three years of filed figures: " if len(gone) == 1
                              else "Among the largest and without pages of their own, for want of three years of filed figures: "}]
        for i, s in enumerate(gone):
            spans += ([{"text": ", "}] if i else []) + [S.name_cell(ctx.model, s)]
        out[-1] = out[-1].model_copy(update={"blocks": list(out[-1].blocks) + [S.words("profile_none", spans + [{"text": "."}], priority=3)]})
    return out


__all__ = ["money", "family_kpis", "bridge", "bridge_block", "bridge_headline", "scorecard", "trend_revenue", "trend_margin", "growth_margin", "profiles", "PROFILE_MIN", "PROFILE_MAX", "BL"]
