"""F: the sector lens (plan section 7: the business's own measures, computed from stored data in release 2: seasonality from the kept
quarters, capital intensity, concentration and who leads each part) and the latest quarters. The family is the theme's dominant one by
revenue (model.lens.family, C6); a part of another family keeps its own measures in its own section."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import refs
from .. import spec as S
from .base import Ctx, counted_layers, count_spans, is_lender_layer, raw, usable

FAMILY_NAMES = {"banks": "Banks", "nbfc": "Non-bank lenders", "insurance": "Insurers", "it_services": "IT services", "pharma": "Pharmaceuticals",
                "hospitals": "Hospitals", "fmcg": "Consumer staples", "autos": "Automobiles", "chemicals": "Chemicals", "power": "Power",
                "telecom": "Telecom", "textiles": "Textiles", "durables": "Consumer durables", "real_estate": "Real estate",
                "metals": "Metals and mining", "capital_goods": "Capital goods", "cement": "Cement", "semiconductors": "Semiconductors",
                "reits": "Real estate investment trusts", "software": "Software"}


def family_name(fam: str) -> str:
    return FAMILY_NAMES.get(fam, fam.replace("_", " ").capitalize() if fam else "")


def lens_tiles(ctx: Ctx) -> list[dict]:
    """The family's measures the model holds, as KPI tiles."""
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


def seasonality_items(ctx: Ctx) -> list[dict]:
    m = ctx.model
    return [{"label": q, "q": int(q[1]), "value": m.lens.seasonality[q], "cell": S.ref_cell(m, f"lens:seasonality:{q}")}
            for q in ("Q1", "Q2", "Q3", "Q4") if q in m.lens.seasonality]


def sector_lens(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    tiles = lens_tiles(ctx)
    season = seasonality_items(ctx)
    if not tiles and not season:
        ctx.omit("sector_lens", "the model holds none of the business's own measures")
        return None
    blocks = []
    if season:
        blocks.append(S.visual("seasonality", "seasonality", "Each calendar quarter's share of a year's revenue",
                               {"quarters": season, "n": S.ref_cell(m, "lens:seasonality:n")},
                               "Each column is a calendar quarter's share of its company's last four quarters' revenue, the median company; "
                               "equal columns mean no season.", span=6 if tiles else 12))
    if tiles:
        blocks.append(S.visual("kpi_tiles", "lens_tiles", f"{family_name(m.lens.family) or 'The business'}: its measures", {"tiles": tiles},
                               "Each tile is a median of the companies counted, or the share the largest hold.", span=6 if season else 12,
                               priority=1 if not season else 2))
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
                              peers, "Each company's revenue over its part's, the companies counted only.", priority=3))
    wc = m.lens.working_capital or {}
    if wc.get("state") == "unavailable":
        blocks.append(S.words("working_capital", [{"text": "Working-capital days are not stored yet, so they are not shown."}], priority=4))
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
