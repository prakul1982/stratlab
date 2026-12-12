"""F: the value chain (every part, its count and size) and one section for each part: its leaders by revenue, its companies counted with
their figures, and those listed but not counted with why."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from ...narrative import layer_text as LT
from .. import refs
from .. import spec as S
from .base import Ctx, by_revenue, counted_layers, is_lender_layer, label, margin_key, raw, shown_layers, usable
from .overview import stages

TOP_N = 8


def value_chain(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    st = stages(ctx)
    if not st:
        ctx.omit("value_chain", "the model has no layer with a member")
        return None
    cols = [S.col("part", "Part"), S.col("n", "Companies counted", True), S.col("listed", "Listed, not counted", True),
            S.col("revenue", "Revenue", True), S.col("cap", "Market value", True), S.col("margin", "Median margin", True)]
    rows = []
    for x in shown_layers(ctx):
        lid = x.def_.id
        mk = margin_key(ctx, lid)
        rows.append(S.row(lid, {"part": S.layer_cell(m, lid), "n": S.ref_cell(m, f"layer:{lid}:members:count"),
                                "listed": S.ref_cell(m, f"model:listed:{lid}"), "revenue": S.safe_cell(m, f"layer:{lid}:revenue:sum"),
                                "cap": S.safe_cell(m, f"layer:{lid}:cap:sum"), "margin": S.safe_cell(m, f"layer:{lid}:{mk}:median")},
                          note=label(mk)))
    blocks = [S.visual("value_chain", "chain", "The parts, in the order goods and services move",
                       {"stages": st, "members": [r["key"] for r in rows], "table": "chain_table", "dropped": []},
                       "Each box is one part of the theme; under it, its companies counted and those only listed.", min_h=2.0),
              S.table("chain_table", "Each part's size", cols, rows, "A part below its floor of companies is a list: it has no median.")]
    return S.section("value_chain", "value_chain", "The value chain", H.for_section("value_chain", m), blocks)


def _member_row(ctx: Ctx, sym: str, lid: str, lender: bool) -> dict:
    m = ctx.model
    keys = ("revenue", "roa", "gnpa", "pb", "cap") if lender else ("revenue", "ebitda", "roce", "pe", "cap")
    cells = {"name": S.name_cell(m, sym)}
    for k in keys:
        cells[k] = S.ref_cell(m, f"co:{sym}:{k}")
    if ctx.blurbs.get(sym):
        cells["what"] = S.blurb_cell(m, sym, ctx.blurbs[sym])
    return S.row(sym, cells)


def layer(ctx: Ctx, x) -> DocSection | None:
    m = ctx.model
    lid = x.def_.id
    if not x.members and not x.adjacent:
        ctx.omit("layer", "no member counted or listed", f"layer:{lid}")
        return None
    lender = is_lender_layer(ctx, lid)
    keys = ("revenue", "roa", "gnpa", "pb", "cap") if lender else ("revenue", "ebitda", "roce", "pe", "cap")
    blocks = []
    ordered = by_revenue(ctx, x.members)
    rows = [_member_row(ctx, s, lid, lender) for s in ordered]
    with_rev = [s for s in ordered if refs.usable(m, f"co:{s}:revenue")]
    top = with_rev[:TOP_N]
    dropped = [{"member": s, "why": "outside the largest eight by revenue"} for s in with_rev[TOP_N:]]
    dropped += [{"member": s, "why": "no revenue figure"} for s in ordered if s not in with_rev]
    if top:
        items = []
        for s in top:
            share = f"co:{s}:share:{lid}"
            items.append({"key": s, "name": S.name_cell(m, s)["text"], "value": raw(ctx, f"co:{s}:revenue"),
                          "cell": S.ref_cell(m, f"co:{s}:revenue"), **({"share": S.ref_cell(m, share)} if refs.usable(m, share) else {})})
        blocks.append(S.visual("share_bars", f"leaders:{lid}", "The largest by revenue", {"items": items, "top_n": TOP_N, "members": top,
                                                                                         "dropped": dropped, "table": f"members:{lid}"},
                               "Each bar is one company's revenue in its latest year; the largest come first.",
                               excluded_note=S.sentence("; ".join(sorted({d['why'] for d in dropped})))))
    else:
        items = [{"key": s, "title": S.name_cell(m, s), "text": S.blurb_cell(m, s, ctx.blurbs.get(s, ""))} for s in (x.members or x.adjacent)[:12]]
        blocks.append(S.visual("icons", f"names:{lid}", "Its companies", {"items": items, "cols": 3},
                               "The companies of this part; none has a revenue figure to rank by."))
    what = [t for t in (LT.what(m, lid), LT.scope(m, lid), LT.role_line(m, lid)) if t]
    if what:
        blocks.append(S.words(f"what:{lid}", [{"text": " ".join(what)}], priority=3))
    if rows:
        cols = [S.col("name", "Company")] + [S.col(k, label(k), True) for k in keys]
        if any("what" in r["cells"] for r in rows):
            cols.append(S.col("what", "What it does"))
        blocks.append(S.table(f"members:{lid}", "Companies counted", cols, rows,
                              "Figures are each company's latest filed year; market value is at the latest close."))
    if x.adjacent:
        arows = []
        for s in by_revenue(ctx, x.adjacent):
            d = m.companies[s].decision
            why = {"adjacent": "adjacent to the theme", "supplier": "a supplier", "customer": "a customer", "unconfirmed": "under review",
                   "conglomerate_segment": "its theme segment is not counted", "core": "under review (low confidence)"}.get(d.role, d.role)
            arows.append(S.row(s, {"name": S.name_cell(m, s), "why": S.text_cell(why)}))
        blocks.append(S.table(f"listed:{lid}", "Listed, not counted", [S.col("name", "Company"), S.col("why", "Why it is not counted")], arows,
                              "Named with this part, never in its totals.", priority=3))
    return S.section(f"layer:{lid}", "layer", x.def_.name, H.for_section("layer", m, lid), blocks)


def layers(ctx: Ctx) -> list[DocSection]:
    out = []
    for x in shown_layers(ctx):
        s = layer(ctx, x)
        if s:
            out.append(s)
    return out
