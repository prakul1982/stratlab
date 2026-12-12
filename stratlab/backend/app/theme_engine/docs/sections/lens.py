"""F: the sector lens (plan section 7): the theme's family (by revenue, C6; lens/library places each layer in a family) read through its
lens file: the family's KPI tiles and every KPI with its median or an explicit "not disclosed" (never a blank, never a stand-in figure),
the segment mix (reported splits mapped onto the family's taxonomy, else the parts' revenue mapped onto it, the basis said), who sells
what, seasonality from the kept quarters, who leads each part, and working capital. The guide's "numbers that matter" shows the same
blocks (`lens_blocks`), so the page, the deck and the guide print the same lens and the same counts (C4: spec.counts holds the KPI counts).
A part of another family keeps its own measures in its own section."""
from __future__ import annotations

from ...contracts import Block, DocSection
from ...lens import library as LIB
from ...narrative import headlines as H
from .. import refs
from .. import spec as S
from .base import Ctx, counted_layers, count_spans, is_lender_layer, raw, usable

FAMILY_NAMES = {"banks": "Banks", "nbfc": "Non-bank lenders", "insurance": "Insurers", "it_services": "IT services", "pharma": "Pharmaceuticals",
                "hospitals": "Hospitals", "fmcg": "Consumer staples", "autos": "Automobiles", "chemicals": "Chemicals", "power": "Power",
                "telecom": "Telecom", "textiles": "Textiles", "durables": "Consumer durables", "real_estate": "Real estate",
                "metals": "Metals and mining", "capital_goods": "Capital goods", "cement": "Cement", "semiconductors": "Semiconductors",
                "reits": "Real estate investment trusts", "software": "Software"}
NOT_DISCLOSED = "not disclosed"
TILES = 6
PLAIN_UNITS = ("%", "% chg", "x", "₹ crore", "$ million")      # units the printed value already says


def family_name(fam: str) -> str:
    sp = LIB.get(fam)
    if sp is not None:
        return sp.name
    return FAMILY_NAMES.get(fam, fam.replace("_", " ").capitalize() if fam else "")


def kpi_rows(ctx: Ctx) -> list[dict]:
    """The theme family's KPIs with their status (model.lens.kpi_status, lens/library)."""
    return list((ctx.model.lens.kpi_status or {}).get(ctx.model.lens.family) or [])


def _measure(k: dict) -> str:
    return k["name"] if k["unit"] in PLAIN_UNITS else f"{k['name']} ({k['unit']})"


def _of_spans(ctx: Ctx, ref: str) -> list[dict]:
    """"3 of 12 companies": the counts as ref'd spans."""
    m = ctx.model
    of = S.ref_cell(m, ref + "#of")
    return [S.ref_cell(m, ref + "#n"), {"text": " of "}, of, {"text": " company" if of["value"] == 1 else " companies"}]


def generic_tiles(ctx: Ctx) -> list[dict]:
    """The measures any family has (release 2): capital spending, concentration and the theme's medians."""
    m = ctx.model
    tiles = []
    if usable(ctx, "lens:capex_intensity"):
        tiles.append({"label": "Capital spending, share of revenue (median)", "value": S.ref_cell(m, "lens:capex_intensity"), "sub": []})
    if usable(ctx, "theme:cap:top3"):
        tiles.append({"label": "Three largest, share of market value", "value": S.ref_cell(m, "theme:cap:top3"), "sub": []})
    lender = "theme:nii_assets:median" in m.aggregates
    for k, lab in ((("gnpa", "Gross NPA (median)"), ("nii_assets", "NII / assets (median)"), ("deposit_growth", "Deposit growth (median)"))
                   if lender else (("roce", "ROCE (median)"), ("cfo_to_profit", "Cash from operations / profit (median)"))):
        if usable(ctx, f"theme:{k}:median"):
            tiles.append({"label": lab, "value": S.ref_cell(m, f"theme:{k}:median"),
                          "sub": count_spans(ctx, f"theme:{k}:median#n", "company", "companies")})
    return tiles


def lens_tiles(ctx: Ctx) -> list[dict]:
    """The family's KPI tiles: its disclosed measures in the lens file's order (the median and how many disclose it); with none disclosed,
    its first measures, each saying "not disclosed". A theme with no family gets the measures any family has."""
    rows = kpi_rows(ctx)
    if not rows:
        return generic_tiles(ctx)
    pop = [k for k in rows if k["status"] == "populated"]
    if pop:
        return [{"key": k["id"], "label": _measure(k) + " (median)", "value": S.ref_cell(ctx.model, k["ref"]), "sub": _of_spans(ctx, k["ref"]),
                 "direction": k["direction"]} for k in pop[:TILES]]
    return [{"key": k["id"], "label": _measure(k), "value": S.text_cell(NOT_DISCLOSED), "sub": [], "direction": k["direction"],
             "not_disclosed": True} for k in rows[:4]]


def kpi_table(ctx: Ctx, bid: str) -> Block | None:
    """Every measure of the family's lens: its median, or "not disclosed", how many companies disclose it, its period and its source."""
    m = ctx.model
    rows = kpi_rows(ctx)
    if not rows:
        return None
    out = []
    for k in rows:
        ok = k["status"] == "populated" and refs.usable(m, k["ref"])
        out.append(S.row(k["id"], {"kpi": S.text_cell(_measure(k)), "what": S.text_cell(k["definition"]),
                                   "value": S.ref_cell(m, k["ref"]) if ok else S.text_cell(NOT_DISCLOSED),
                                   "n": S.ref_cell(m, k["ref"] + "#n"), "of": S.ref_cell(m, k["ref"] + "#of"),
                                   "period": S.text_cell(LIB.PERIOD_TEXT.get(k["period"], k["period"])),
                                   "source": S.text_cell(LIB.SOURCE_KINDS.get(k["source_kind"], k["source_kind"]))},
                         status=k["status"]))
    nd = [k["name"] for k in rows if k["status"] != "populated"]
    return S.table(bid, f"{family_name(m.lens.family)}: every measure of the lens",
                   [S.col("kpi", "Measure"), S.col("what", "What it is"), S.col("value", "Median", True), S.col("n", "Disclosed by", True),
                    S.col("of", "Companies", True), S.col("period", "Period"), S.col("source", "Source")], out,
                   "Each row is one of the family's measures: the median of the companies that disclose it; not disclosed when none of the "
                   "companies counted has it in the data the engine reads.",
                   excluded_note=("Not disclosed: " + ", ".join(nd) + ".") if nd else "", priority=2)


def _seg_name(ctx: Ctx, tid: str) -> str:
    seg = next((g for g in (ctx.model.lens.segments or {}).get("taxonomy") or [] if g["id"] == tid), None)
    return seg["name"] if seg else "Not mapped to a segment"


def segment_blocks(ctx: Ctx, prefix: str) -> list[Block]:
    """The segment mix and who sells what, each a visual; either one the model cannot show says "not disclosed" and why."""
    m = ctx.model
    seg = m.lens.segments or {}
    if not seg:
        return []
    out: list[Block] = []
    mix = [x for x in seg.get("mix") or [] if refs.usable(m, x["share_ref"])]
    if seg.get("basis") in ("reported", "layers") and mix:
        items = [{"key": x["id"], "name": x["name"], "value": raw(ctx, x["share_ref"]), "cell": S.ref_cell(m, x["share_ref"]),
                  "amount": S.ref_cell(m, x["ref"])} for x in mix]
        how = ("Each bar is a segment's share of the revenue the companies report by segment, their segment names mapped onto the "
               "family's segments." if seg["basis"] == "reported" else
               "No company's own segment split is stored: each bar is the revenue of the parts whose name maps onto a segment of the "
               "family, the companies counted, as a share of the family's revenue.")
        out.append(S.visual("segment_mix", f"{prefix}segment_mix", f"Segment mix: {family_name(m.lens.family)}",
                            {"items": items, "basis": seg["basis"], "family": m.lens.family}, how, priority=3, span=6))
    else:
        out.append(S.words(f"{prefix}segment_mix", [{"text": "Segment mix: " + NOT_DISCLOSED + ". No company of the family has a segment "
                                                             "split stored, and the parts do not map onto the family's segments."}],
                           priority=3, span=6))
    mx = seg.get("matrix") or {}
    if mx.get("cols"):
        cols = [{"id": c, "name": _seg_name(ctx, c)} for c in mx["cols"]]
        rows = [{"key": r["symbol"], "name": S.name_cell(m, r["symbol"]),
                 "marks": {c: {"text": "●", "basis": r["marks"][c]["basis"]} for c in mx["cols"] if c in r["marks"]}} for r in mx["rows"]]
        dropped = [{"member": s, "why": "beyond the largest by revenue"} for s in mx.get("dropped") or []]
        out.append(S.visual("matrix", f"{prefix}who_sells_what", "Who sells what", {"cols": cols, "rows": rows, "dropped": dropped,
                                                                                    "family": m.lens.family},
                            "A dot marks a segment a company sells in: from its own reported segments where stored, else from the part it "
                            "is counted in; the largest companies by revenue.", priority=4, span=6))
    else:
        out.append(S.words(f"{prefix}who_sells_what", [{"text": "Who sells what: " + NOT_DISCLOSED + ". Neither the companies' segments "
                                                                "nor their parts map onto the family's segments."}], priority=4, span=6))
    return out


def seasonality_items(ctx: Ctx) -> list[dict]:
    m = ctx.model
    return [{"label": q, "q": int(q[1]), "value": m.lens.seasonality[q], "cell": S.ref_cell(m, f"lens:seasonality:{q}")}
            for q in ("Q1", "Q2", "Q3", "Q4") if q in m.lens.seasonality]


def tiles_block(ctx: Ctx, bid: str, title: str, span: int = 12, priority: int = 1) -> Block | None:
    tiles = lens_tiles(ctx)
    if not tiles:
        return None
    m = ctx.model
    how = ("Each tile is the median of the companies counted that disclose the measure, and how many of them do."
           if kpi_rows(ctx) else "Each tile is a median of the companies counted, or the share the largest hold.")
    return S.visual("kpi_tiles", bid, title, {"tiles": tiles, "family": m.lens.family}, how, span=span, priority=priority)


def sector_lens(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    tiles = tiles_block(ctx, "lens_tiles", f"{family_name(m.lens.family) or 'The business'}: its measures")
    season = seasonality_items(ctx)
    if tiles is None and not season:
        ctx.omit("sector_lens", "the model holds none of the business's own measures")
        return None
    blocks = []
    if tiles is not None:
        blocks.append(tiles)
    if (t := kpi_table(ctx, "lens_kpis")) is not None:
        blocks.append(t)
    blocks += segment_blocks(ctx, "lens_")
    if season:
        blocks.append(S.visual("seasonality", "seasonality", "Each calendar quarter's share of a year's revenue",
                               {"quarters": season, "n": S.ref_cell(m, "lens:seasonality:n")},
                               "Each column is a calendar quarter's share of its company's last four quarters' revenue, the median company; "
                               "equal columns mean no season.", span=6, priority=1 if tiles is None else 5))
    peers = []
    for x in counted_layers(ctx):
        for p in (m.lens.peer_shares.get(x.def_.id) or [])[:3]:
            ref = f"co:{p['symbol']}:share:{x.def_.id}"
            if refs.usable(m, ref):
                peers.append(S.row(f"{x.def_.id}:{p['symbol']}", {"part": S.layer_cell(m, x.def_.id), "name": S.name_cell(m, p["symbol"]),
                                                                    "share": S.ref_cell(m, ref)}))
    if peers:
        blocks.append(S.table("peer_shares", "Who leads each part: share of its revenue", [S.col("part", "Part"), S.col("name", "Company"),
                                                                                           S.col("share", "Share of the part's revenue", True)],
                              peers, "Each company's revenue over its part's, the companies counted only.", priority=6))
    wc = m.lens.working_capital or {}
    if wc.get("state") == "unavailable":
        blocks.append(S.words("working_capital", [{"text": "Working-capital days are not stored yet, so they are not shown."}], priority=7))
    sec = S.section("sector_lens", "sector_lens", "Sector lens", H.for_section("sector_lens", m), blocks)
    sec.title = f"Sector lens: {family_name(m.lens.family)}" if m.lens.family else "Sector lens"
    return sec


def quarter(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    sid = "theme:quarter_sales:series"
    s = m.series.get(sid)
    pts = [p for p in (s.points if s else []) if p.value is not None]
    if len(pts) < 2:
        ctx.omit("quarter", "too few quarters reported by the same companies")
        return None
    items = [{"label": p.label, "value": p.value, "cell": S.ref_cell(m, f"{sid}@{p.label}")} for p in pts]
    blocks = [S.visual("time_line", "quarters", "Revenue of the same companies, quarter by quarter",
                       {"points": items, "headline": items[-1]["cell"], "members": list(s.members)},
                       "One line: the companies that report every quarter shown, their revenue added; labelled by the quarter's last month.")]
    blocks.append(S.table("quarter_table", "Quarterly revenue", [S.col("q", "Quarter to"), S.col("sales", "Revenue", True)],
                          [S.row(p["label"], {"q": S.text_cell(p["label"]), "sales": p["cell"]}) for p in items]))
    return S.section("quarter", "quarter", "The latest quarters", H.for_section("quarter", m), blocks)
