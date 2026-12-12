"""Scenes from the golden set's captured inputs (tests/golden/<slug>/inputs.json.gz), without builder B's DocSpecs: contracts.Block
rows made straight from the capture's dive rows (layers, chain rows, company figures, quarters, trends, shareholding, the map's
sub-themes), so L1-L9 run on real names, real lengths and real gaps. The display strings here are a stand-in for B's formatter
(1 dp for % and x, whole crore with grouping): what is tested is layout, not wording."""
from __future__ import annotations

import statistics
from functools import lru_cache
from pathlib import Path

from app.theme_engine import contracts

GOLDEN = Path(__file__).resolve().parents[1] / "golden"
SLUGS = sorted(p.name for p in GOLDEN.iterdir() if (p / "inputs.json.gz").exists())

R2_FIELDS = ("title", "columns", "meta", "visual")
if all(f in contracts.Block.model_fields for f in R2_FIELDS):
    Block = contracts.Block
else:                       # builder B's additive release-2 fields (lane-r2b 40ff927b) are not on this branch's contract yet
    class Block(contracts.Block):
        title: str = ""
        columns: list[dict] = []                  # noqa: RUF012 (pydantic copies defaults)
        meta: dict = {}                          # noqa: RUF012
        visual: bool = False


@lru_cache(maxsize=32)
def inputs(slug: str) -> dict:
    """The capture as tools.golden reads it (int163: either schema; an admin capture's company pages from its interim file until re-captured)."""
    from tools import golden as G
    return G.inputs(slug)


def pct(v):
    return None if v is None else {"value": float(v), "display": f"{float(v):.1f}%"}


def times(v):
    return None if v is None else {"value": float(v), "display": f"{float(v):.1f}x"}


def amt(v, unit=""):
    if v is None:
        return None
    s = f"{float(v):,.0f}"
    return {"value": float(v), "display": s}


def _members(d: dict) -> list[dict]:
    out = []
    for L in d["dive"].get("layers") or []:
        for c in L.get("companies") or []:
            out.append({**c, "_layer": L.get("layer") or "?"})
    return out


def _by_revenue(members: list[dict]) -> list[dict]:
    return sorted((m for m in members if m.get("revenue")), key=lambda m: -m["revenue"])


def blocks(slug: str) -> dict[str, list]:
    """Section id -> its Blocks, every kind fed from the capture where it has the data."""
    d = inputs(slug)
    dv = d["dive"]
    ch = dv.get("chain") or {}
    measure = ch.get("measure") or "ebitda"
    layers = dv.get("layers") or []
    mem = _members(d)
    big = _by_revenue(mem)
    cos = d.get("companies") or {}
    out: dict[str, list] = {}

    # cover: KPI tiles and the value chain (layer names in the map's order)
    revs = [m["revenue"] for m in mem if m.get("revenue")]
    margins = [m[measure] for m in mem if m.get(measure) is not None]
    out["cover"] = [
        Block(kind="kpi_tiles", id="tiles", priority=1, visual=True, rows=[
            {"label": "Members", "value": {"value": len(mem), "display": str(len(mem))}, "sub": f"in {len(layers)} layers"},
            {"label": "Revenue, sum", "value": amt(sum(revs)) if revs else None, "sub": mem[0].get("unit") if mem else ""},
            {"label": f"Median {measure.upper() if len(measure) <= 4 else measure}", "value": pct(statistics.median(margins)) if margins else None},
        ]),
        Block(kind="value_chain", id="chain", visual=True, rows=[{"name": L.get("layer"), "text": (L.get("description") or "")[:140]}
                                                                for L in layers[:6]]),
    ]
    # layers: the measure's median by layer with its range and n
    lrows = []
    for r in ch.get("rows") or []:
        vals = [m[measure] for m in mem if m["_layer"] == r.get("layer") and m.get(measure) is not None]
        lrows.append({"name": r.get("layer"), "median": pct(r.get(measure)), "lo": min(vals) if vals else None, "hi": max(vals) if vals else None,
                      "n": r.get(f"{measure}_n")})
    out["layers"] = [Block(kind="layer_bars", id="layer_bars", priority=1, visual=True, span=8, rows=lrows),
                     Block(kind="segment_mix", id="mix", visual=True, span=4,
                           rows=[{"group": "Revenue by layer", "name": r.get("layer"), "value": r.get("revenue")} for r in ch.get("rows") or []],
                           meta={"form": "bars"})]
    # share of the largest layer
    if layers:
        L = max(layers, key=lambda L: sum(c.get("revenue") or 0 for c in L.get("companies") or []))
        tot = sum(c.get("revenue") or 0 for c in L["companies"]) or 1
        out["share"] = [Block(kind="share_bars", id="share", priority=1, visual=True, title=f"Share of {L.get('layer')}'s revenue",
                              rows=[{"name": c["name"], "value": pct(100 * c["revenue"] / tot) if c.get("revenue") else None} for c in L["companies"]]),
                        Block(kind="segment_mix", id="treemap", visual=True,
                              rows=[{"group": "Theme", "name": r.get("layer"), "value": r.get("revenue")} for r in ch.get("rows") or []],
                              meta={"form": "treemap"})]
    # economics: margin vs growth, valuation dots
    out["economics"] = [
        Block(kind="margin_growth", id="scatter", priority=1, visual=True,
              rows=[{"name": m["name"], "x": pct(m.get("sales_3y")), "y": pct(m.get(measure)), "group": m["_layer"], "size": m.get("revenue")}
                    for m in mem]),
        Block(kind="valuation_dots", id="pe", visual=True, rows=[{"group": m["_layer"], "name": m["name"], "value": times(m.get("pe"))} for m in mem],
              meta={"metric": "P/E", "unit": "x"}),
    ]
    # the largest company: its trend, its quarters (labels from period ends), its waterfall
    top = [cos[m["symbol"]] for m in big if m.get("symbol") in cos][:3]
    if top:
        tl = []
        for c in top[:2]:
            scale = 1e6 if d.get("region") == "US" else 1.0         # US trends are in dollars, the dive in $ million
            for p in (c.get("trend") or {}).get("revenue") or []:
                tl.append({"series": c.get("name") or c.get("symbol"), "label": p["y"],
                           "value": amt(None if p.get("v") is None else p["v"] / scale)})
        q = top[0].get("quarters") or {}
        qrows = [{"label": lab, "value": amt(v)} for lab, v in zip(q.get("cols") or [], q.get("sales") or [])]
        out["company"] = [Block(kind="time_lines", id="trend", priority=1, visual=True, rows=tl, meta={"zero": True, "dp": 0}),
                          Block(kind="seasonality", id="quarters", visual=True, rows=qrows)]
    lead = big[0] if big else None
    if lead and lead.get("filed"):
        f = lead["filed"]
        s = f.get("sales")

        def share(v):
            return None if (v is None or not s) else round(100 * v / s, 1)
        tax = None if f.get("pbt") is None or f.get("profit") is None else f["pbt"] - f["profit"]
        opex = None if f.get("op") is None or not s else -(s - f["op"])
        steps = [{"name": "Revenue", "value": 100.0, "kind": "total"}, {"name": "Operating costs", "value": share(opex)},
                 {"name": "EBITDA", "value": share(f.get("op")), "kind": "total"}, {"name": "Other income", "value": share(f.get("other_income"))},
                 {"name": "Depreciation", "value": share(-f["dep"] if f.get("dep") is not None else None)},
                 {"name": "Interest", "value": share(-f["interest"] if f.get("interest") is not None else None)},
                 {"name": "Profit before tax", "value": share(f.get("pbt")), "kind": "total"},
                 {"name": "Tax", "value": share(-tax if tax is not None else None)}, {"name": "Net profit", "value": share(f.get("profit")), "kind": "total"}]
        if all(st["value"] is None for st in steps[1:]):
            steps = steps[:1]
        holders = []
        for m in big[:6]:
            sh = (cos.get(m.get("symbol")) or {}).get("shareholding") or {}
            for r in sh.get("rows") or []:
                holders.append({"company": m["name"], "label": r["label"], "value": pct(r.get("value")), "change": r.get("change")})
        out["ownership"] = [Block(kind="margin_waterfall", id="waterfall", priority=1, visual=True, span=6, rows=steps,
                                  title=f"{lead['name']}, % of revenue"),
                            Block(kind="ownership", id="holders", visual=True, span=6, rows=holders)]
    # who sells what: the map's sub-themes across, the largest members down
    subs = (d.get("map") or {}).get("sub_themes") or []
    if subs:
        names = {(c.get("ticker") or c.get("name")): c.get("name") for s_ in subs for c in s_.get("companies") or []}
        ranked = [m for m in big if m.get("symbol") in names][:10] or [{"symbol": k, "name": v} for k, v in list(names.items())[:10]]
        rows = [{"name": m["name"], "cells": {f"s{i}": any((c.get("ticker") or c.get("name")) == m["symbol"] for c in s_.get("companies") or [])
                                              for i, s_ in enumerate(subs)}} for m in ranked]
        out["map"] = [Block(kind="who_sells_what", id="sells", priority=1, visual=True, rows=rows,
                            columns=[{"id": f"s{i}", "label": s_["name"]} for i, s_ in enumerate(subs)]),
                      Block(kind="icons", id="icons", visual=True, rows=[{"title": s_["name"], "text": (s_.get("detail") or "")[:160]} for s_ in subs]),
                      Block(kind="nodes", id="nodes", visual=True, rows=[{"title": L.get("layer")} for L in layers[:6]])]
    # the members table (split over pages), then the appendix copy
    cols = [{"id": "name", "label": "Company", "numeric": False}, {"id": "layer", "label": "Layer", "numeric": False},
            {"id": "rev", "label": f"Revenue {mem[0].get('unit', '') if mem else ''}".strip(), "numeric": True},
            {"id": "m", "label": measure.upper() if len(measure) <= 4 else measure, "numeric": True},
            {"id": "pe", "label": "P/E", "numeric": True}]
    trows = [{"name": m["name"], "layer": m["_layer"], "rev": amt(m.get("revenue")) or {"value": None, "display": "n.a."},
              "m": pct(m.get(measure)) or {"value": None, "display": "n.a."}, "pe": times(m.get("pe")) or {"value": None, "display": "n.m."}}
             for m in big + [m for m in mem if not m.get("revenue")]]
    out["layers"] += [Block(kind="text", id="members_lede", priority=3,
                            rows=[{"text": f"The twelve largest of {len(mem)} members; all of them are in the appendix."}]),
                      Block(kind="table", id="members", splittable=True, columns=cols, rows=trows[:12]),
                      Block(kind="table", id="all_members", splittable=True, columns=cols, rows=trows, meta={"appendix": True})]
    return out
