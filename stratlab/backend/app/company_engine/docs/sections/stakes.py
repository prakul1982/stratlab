"""rel215: what the company owns in other listed companies (model.stakes, figures/stakes.py): a bar a stake, its worth at that company's
market value; with one or two stakes, a tile each. Drawn for an Indian company whose stakes are worth PAGE_MIN % or more of its own market
value, a holding company's or any other's (Grasim's in UltraTech, M&M's in Tech Mahindra). Said plainly under it: the sum is not a value of
the company, and what it leaves out."""
from __future__ import annotations

from datetime import date

from ....theme_engine.docs import spec as S
from ...figures.stakes import worth_a_page
from ...narrative import headlines as H
from .base import Ctx, cell, dated, quoted, raw, section, text, tile, usable

BARS = 10
ROWS = 14
WORTH = "A stake's worth is the company's share of the other company's market value"
LEFT_OUT = (". The sum is not a value of the company: its other businesses, unlisted holdings, cash, debt and the tax on a sale are left out, and so is "
            "a stake held through a subsidiary or a public one under one per cent.")


def drawn(ctx: Ctx) -> bool:
    return worth_a_page(ctx.model.stakes)


def _quarter(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%b %Y")
    except ValueError:
        return "\u2013"


def _source(url: str) -> dict:
    return {"text": "Filing", "url": url} if str(url or "").startswith("http") else text("\u2013")


def stakes(ctx: Ctx):
    m = ctx.model
    s = m.stakes
    if not drawn(ctx):
        if s.holding_company:                # any other company with little of the kind has nothing left out to name
            ctx.omit("stakes", "no listed company's shareholding pattern stored so far names it as a holder" if s.read and not s.rows else
                     "its stakes in listed companies are a small part of its own market value" if s.read else
                     "the shareholding patterns that name it as a holder are not looked through yet")
        return None
    held = [i for i, r in enumerate(s.rows) if usable(ctx, f"stake:value@{i}")]
    sums = [tile(ctx, f"co:{ctx.sym}:cap", "Its own market value", dated(ctx)),
            tile(ctx, "stake:of_cap", "Its stakes as a share of that", dated(ctx))]
    many = len(held) >= 3
    blocks = []
    if many:
        items = [{"name": s.rows[i].name, "value": raw(ctx, f"stake:value@{i}"), "cell": cell(ctx, f"stake:value@{i}")} for i in held[:BARS]]
        blocks.append(S.visual("share_bars", "stake_bars", "What its listed stakes are worth", {"items": items, "top_n": len(items)},
                               "A bar a company: the stake's share of that company's market value, the largest at the top.", min_h=min(1.9, 0.24 * len(items) + 0.6), span=7))
    else:
        each = [{"label": s.rows[i].name, "value": cell(ctx, f"stake:value@{i}"), "series": [],
                 "sub": [cell(ctx, f"stake:pct@{i}"), {"text": " of its shares"}]} for i in held]
        blocks.append(S.visual("kpi_tiles", "stake_sums", "What its listed stakes are worth", {"tiles": each + [t for t in sums if t]},
                               "A tile a stake: its share of that company's market value.", min_h=1.6))
    at = dated(ctx)
    blocks.append(S.words("stake_note", [{"text": WORTH + (" " if at else "")}, *at, {"text": LEFT_OUT}], priority=1))
    rows = []
    for i in range(min(len(s.rows), ROWS)):
        r = s.rows[i]
        rows.append(S.row(f"stake:{i}", {"who": quoted(r.name, "company"), "pct": cell(ctx, f"stake:pct@{i}"),
                                         "chg": cell(ctx, f"stake:change_pts@{i}") if usable(ctx, f"stake:change_pts@{i}") else text("\u2013"),
                                         "val": cell(ctx, f"stake:value@{i}") if usable(ctx, f"stake:value@{i}") else text("\u2013"),
                                         "q": text(_quarter(r.quarter)), "src": _source(r.url)}))
    cols = [S.col("who", "Company"), S.col("pct", "Stake", True), S.col("chg", "Change", True)]
    cols += [S.col("q", "As of")] if many else [S.col("val", "Worth", True), S.col("q", "As of"), S.col("src", "Source")]
    if many:                                    # beside the bars, which say each one's worth
        rows = [S.row(r["key"], {k: v for k, v in r["cells"].items() if k in {c["id"] for c in cols}}) for r in rows]
    blocks.append(S.table("stake_rows", "Each stake, as that company filed it", cols, rows,
                          "The change is in percentage points, on the quarter before.", priority=2, span=5 if many else 12))
    own = [", against its own market value of ", H.Ref(f"co:{ctx.sym}:cap")]
    one = [H.Name(ctx.sym), " holds ", H.Ref("stake:pct@0"), " of ", H.Quote(s.rows[0].name), ", worth ", H.Ref("stake:total"), *own] if len(s.rows) == 1 else None
    head = H.first(m, one, [H.Name(ctx.sym), " holds stakes in ", H.Count("model:stakes", " listed company", " listed companies"), " worth ",
                            H.Ref("stake:total"), " together", *own])
    return section("stakes", "stakes", "What it owns in listed companies", head, blocks)
