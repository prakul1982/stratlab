"""F (cdeck4a, company plan 5.4, phase 4, additive): the theme's roll-up of its members' checks of the filings, and its hidden trends.

- "Which companies in this theme carry these" (`carriers`): how many of the counted companies with a company deck built carry a check
  that stands out (the company deck's own rule), by check (the lead picture) and by part, and every such company named, each linked to
  its company page (where its deck is one click away), with its checks.
- "What the members' own figures show together" (`member_trends`): the trends lens/insights.member_trends finds in the members' own
  models (capacity coming on stream, margin pressure showing first in the smaller companies, where working capital is stretching), each a
  fact with its figures and the companies it names.
Both read only the roll-up's aggregates (model/rollup.overlay: from the members' stored company flag sets, never a filing), printed through
refs (C1). Drawn only in the admin variant (model/rollup.documents, COMPANY_FLAGS_AUDIENCE): with no roll-up in the context (every
document as served) both return None and say nothing, so the served documents are exactly as before."""
from __future__ import annotations

from .. import spec as S
from ...narrative import text as T
from .appendix import COMPANY_PAGE
from .base import Ctx, layer_name, raw, usable

NAMED_MOST = 24          # companies named in the carriers' table (the rest counted in its note)
BARS_MOST = 10


def company_url(region: str, sym: str) -> str:
    return COMPANY_PAGE.format(region="US" if str(region or "").upper() == "US" else "IN", symbol=sym)


def _name(ctx: Ctx, sym: str) -> dict:
    return {**S.name_cell(ctx.model, sym), "url": company_url(ctx.model.header.region, sym)}


def _checks(ctx: Ctx) -> list[str]:
    ids = [k.split(":")[2] for k in ctx.model.aggregates if k.startswith("rollup:check:") and k.endswith(":companies:count")]
    return sorted(ids, key=lambda c: (-(raw(ctx, f"rollup:check:{c}:companies:count") or 0), _check_name(ctx, c), c))


def _check_name(ctx: Ctx, cid: str) -> str:
    a = ctx.model.aggregates.get(f"rollup:check:{cid}:companies:count") or ctx.model.aggregates.get(f"rollup:positive:{cid}:companies:count")
    return str((a.extra.get("name") if a is not None else "") or cid.replace("_", " ")).strip()


def _sets(ctx: Ctx) -> dict:
    return (ctx.rollup or {}).get("sets") or {}


def _carried(fs: dict) -> list[dict]:
    return [f for f in (fs or {}).get("flags") or [] if f.get("stands_out")]


def carriers(ctx: Ctx):
    if ctx.rollup is None:
        return None
    m = ctx.model
    if not usable(ctx, "rollup:decks") or not raw(ctx, "rollup:decks"):
        ctx.omit("carriers", "no company deck is built yet for the theme's counted companies, so no check of their filings is stored")
        return None
    from ..sections.base import counted_layers
    from ...lens.insights import counted_of
    where = counted_of(m)
    sets = {s: fs for s, fs in _sets(ctx).items() if s in where}
    checks = _checks(ctx)
    head = [S.ref_cell(m, "rollup:carry"), {"text": " of the "}, S.ref_cell(m, "rollup:decks"),
            {"text": " companies with a company deck built " + ("carry" if raw(ctx, "rollup:carry") != 1 else "carries")
                     + " a check of the filings that stands out, of the "},
            S.ref_cell(m, "rollup:decks#of"), {"text": " counted in the theme"}]
    blocks = []
    if checks:
        items = [{"key": c, "name": _check_name(ctx, c), "value": raw(ctx, f"rollup:check:{c}:companies:count"),
                  "cell": S.ref_cell(m, f"rollup:check:{c}:companies:count")}
                 for c in checks[:BARS_MOST]]
        blocks.append(S.visual("share_bars", "carriers_bars", "Companies carrying each check that stands out",
                               {"items": items, "top_n": len(items), "keep_order": True},
                               "Each bar counts the companies whose own deck shows the check standing out.",
                               min_h=1.8))
    else:
        tiles = [{"key": "decks", "label": "Company decks built", "value": S.ref_cell(m, "rollup:decks"), "sub": []},
                 {"key": "carry", "label": "Carrying a check that stands out", "value": S.ref_cell(m, "rollup:carry"), "sub": []},
                 {"key": "counted", "label": "Companies counted in the theme", "value": S.ref_cell(m, "rollup:decks#of"), "sub": []}]
        blocks.append(S.visual("kpi_tiles", "carriers_tiles", "The checks of the filings, across the theme", {"tiles": tiles},
                               "Each tile counts companies of the theme: those with a company deck built, and those whose deck shows a check "
                               "standing out.", min_h=1.4))
    # by part
    rows = []
    for x in counted_layers(ctx):
        lid = x.def_.id
        if not usable(ctx, f"rollup:layer:{lid}:decks"):
            continue
        names = [_check_name(ctx, c) for c in checks if f"rollup:check:{c}:layer:{lid}" in m.aggregates]
        rows.append(S.row(lid, {"layer": S.layer_cell(m, lid), "decks": S.ref_cell(m, f"rollup:layer:{lid}:decks"),
                                "carry": S.ref_cell(m, f"rollup:layer:{lid}:carry"),
                                "checks": S.text_cell("; ".join(names) if names else "No check stands out")}))
    if rows:
        blocks.append(S.table("carriers_parts", "Part by part", [S.col("layer", "Part"), S.col("decks", "Decks built", True),
                                                                  S.col("carry", "Carrying one", True), S.col("checks", "Checks that stand out")],
                              rows, "Each row is a part of the theme: its companies with a company deck built, those carrying a check that stands "
                                    "out, and which checks.", priority=2))
    # the companies named
    order = sorted(sets, key=lambda s: (-len(_carried(sets[s])), T.short_name(m.companies[s].company.name) if s in m.companies else s))
    crow = []
    for s in order[:NAMED_MOST]:
        if s not in m.companies:
            continue
        got = _carried(sets[s])
        crow.append(S.row(s, {"name": _name(ctx, s), "layer": S.layer_cell(m, where[s]), "n": S.ref_cell(m, f"rollup:co:{s}:checks:count"),
                              "checks": S.text_cell("; ".join(f.get("name") or f["id"] for f in got) if got else "No check stands out")}))
    note = ("Every company with a company deck built is named; each name opens its company page, where its deck and its checks are one "
            "click away." if len(order) <= NAMED_MOST else
            "The companies with the most checks standing out are named first; the rest are in the counts above.")
    blocks.append(S.table("carriers_named", "The companies, each with its checks", [S.col("name", "Company"), S.col("layer", "Part"),
                                                                                    S.col("n", "Checks standing out", True),
                                                                                    S.col("checks", "Which")],
                          crow, note, priority=2))
    pos = sorted((k.split(":")[2] for k in m.aggregates if k.startswith("rollup:positive:") and k.endswith(":companies:count")),
                 key=lambda p: (-(raw(ctx, f"rollup:positive:{p}:companies:count") or 0), p))
    if pos:
        prow = [S.row(p, {"what": S.text_cell(_check_name(ctx, p)), "n": S.ref_cell(m, f"rollup:positive:{p}:companies:count"),
                          "who": S.text_cell(", ".join(T.short_name(m.companies[s].company.name) for s in m.aggregates[f"rollup:positive:{p}:companies:count"].members
                                                       if s in m.companies))})
                for p in pos]
        blocks.append(S.table("carriers_positives", "Overlooked positives filed", [S.col("what", "Positive"), S.col("n", "Companies", True),
                                                                                    S.col("who", "Which")],
                              prow, "Each row is a positive filed by companies of the theme, as their own decks show it.", priority=3))
    blocks.append(S.words("carriers_how", [{"text": "Read from each company's own deck as last built, never from a filing here: a company "
                                                    "whose deck is not built yet is not in these counts. A check that stands out is a fact to "
                                                    "look into; each company's deck gives its two plain readings and its own words."}],
                          priority=4))
    return S.section("carriers", "carriers", "Which companies in this theme carry these", head, blocks)


def _lead_of(sec) -> str:
    b = sec.blocks[0] if sec is not None and sec.blocks else None
    return b.kind if b is not None and b.visual else ""


def _trend_section(ctx: Ctx, n: int, ins, spans: list[dict], prev: str):
    m = ctx.model
    tr = ctx.trends
    bars = []
    syms, tmpl, what = (getattr(tr, "bars", {}) or {}).get(ins.id) or ([], "", "")
    for s in syms[:BARS_MOST]:
        ref = tmpl.replace("<SYM>", s)
        if s in m.companies and usable(ctx, ref):
            bars.append({"key": s, "name": S.name_cell(m, s)["text"], "value": raw(ctx, ref), "cell": S.ref_cell(m, ref)})
    tiles = [{"key": aid, "label": lab, "value": S.ref_cell(m, aid), "sub": []} for lab, aid in (getattr(tr, "tiles", {}) or {}).get(ins.id) or []
             if usable(ctx, aid)]
    bar_b = S.visual("share_bars", f"trend_bars:{ins.id}", what, {"items": bars, "top_n": len(bars), "keep_order": True},
                     "Each bar is one company's own figure, as its deck states it.", min_h=1.8) if len(bars) >= 2 else None
    tile_b = S.visual("kpi_tiles", f"trend_tiles:{ins.id}", "Across the companies", {"tiles": tiles},
                      "Each tile is a figure across the companies with a deck built and the figure.", min_h=1.4) if tiles else None
    order = (tile_b, bar_b) if (prev == "share_bars" or bar_b is None) else (bar_b, tile_b)
    blocks = [b for b in order if b is not None]
    if len(blocks) == 2:
        blocks[1] = blocks[1].model_copy(update={"priority": 2, "span": 4})
        blocks[0] = blocks[0].model_copy(update={"span": 8})
    cols = (getattr(tr, "columns", {}) or {}).get(ins.id) or []
    named = [s for s in (getattr(tr, "named", {}) or {}).get(ins.id) or [] if s in m.companies][:NAMED_MOST]
    rows = []
    where = __import__("app.theme_engine.lens.insights", fromlist=["counted_of"]).counted_of(m)
    for s in named:
        cells = {"name": _name(ctx, s), "layer": S.layer_cell(m, where.get(s, ""))}
        for j, (_lab, t) in enumerate(cols):
            ref = t.replace("<SYM>", s)
            if usable(ctx, ref):
                cells[f"v{j}"] = S.ref_cell(m, ref)
        rows.append(S.row(s, cells))
    if rows:
        blocks.append(S.table(f"trend_named:{ins.id}", "The companies it names", [S.col("name", "Company"), S.col("layer", "Part")] +
                              [S.col(f"v{j}", lab, True) for j, (lab, _t) in enumerate(cols)], rows,
                              "Each row is a company the finding names, with its own figures as its deck states them.", priority=3))
    blocks.append(S.words(f"trend_how:{ins.id}", [{"text": "Worked out from the theme's companies with a company deck built, each read from "
                                                           "its own statements as its deck reads them; a company whose deck is not built yet "
                                                           "is not in these figures."}], priority=4))
    sid = "member_trends" if n == 0 else f"member_trends_{n + 1}"
    return S.section(sid, "member_trends", TREND_TITLE.get(ins.id.split(":")[1], "What the members' own figures show together"),
                     spans + [{"text": "."}] if spans and not str(spans[-1].get("text") or "").endswith(".") else spans, blocks)


TREND_TITLE = {"capacity": "Capacity coming on stream", "margin_small": "Margin pressure, smaller companies first",
               "wc": "Where working capital is stretching"}


def member_trends(ctx: Ctx):
    if ctx.rollup is None:
        return None
    m = ctx.model
    items = []
    for ins in (getattr(ctx.trends, "insights", None) or []):
        spans = T.fill(ins.text, m)
        if spans:
            items.append((ins, spans))
    if not items:
        ctx.omit("member_trends", "the members' own figures show no trend across the theme yet: too few companies have a deck built with "
                                  "the figures, or none moved far enough")
        return None
    out = []
    prev = "share_bars" if _checks(ctx) else "kpi_tiles"          # the roll-up's page before leads with these
    for n, (ins, spans) in enumerate(items):
        sec = _trend_section(ctx, n, ins, spans, prev)
        out.append(sec)
        prev = _lead_of(sec)
    return out
