"""F: the company deck's page 16, "Who is buying and selling" (company plan section 4, phase 2): the promoters' and insiders' trades
(including pledges, releases and invocations), takeover-code (SAST) disclosures and bulk and block deals over the window stored
(model.ownership.trades and trade_summary, builder A's figures/trades.py), newest first, with the net value by promoters and insiders.

Facts only: who, when, which side, how much, as filed; a trade's party is printed as filed (another's words). A company with no trade
stored has no page: it is named on the method page. Nothing here computes a number: every figure is a "trade:*" or "trades:*" id."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import refs as R
from ...figures.trades import INSIDERS
from .base import CARDS_MIN, Ctx, cell, quoted, section, text, usable

CARDS = 6
ROWS = 10
KIND_WORDS = {"insider": "Insider trade", "sast": "Takeover-code disclosure", "bulk": "Bulk deal", "block": "Block deal"}
SIDE_WORDS = {"bought": "bought", "sold": "sold", "pledged": "pledged", "released": "released a pledge", "invoked": "pledge invoked"}


def _order(ctx: Ctx) -> list[int]:
    ts = ctx.model.ownership.trades
    return sorted(range(len(ts)), key=lambda i: str(ts[i].date or ""), reverse=True)


def _who(t) -> str:
    who = " ".join(str(t.who or "").split()) or (t.category or "").capitalize() or "Not named"
    return (who.title() if who.islower() else who)[:60]          # ov r1: "p vijayakumar reddy" beside "Suneeta Reddy"


def trades(ctx: Ctx):
    if ctx.model.header.region == "US":            # us211: its insiders' purchases and sales, in that market's words
        from . import us_pages
        return us_pages.trades(ctx)
    m = ctx.model
    ts = m.ownership.trades
    order = [i for i in _order(ctx) if usable(ctx, f"trade:date@{i}")]
    if not order:
        cov = m.ownership.trade_coverage
        read = [c for c in cov if c.state in ("none_filed", "ok")]
        if read and all(c.state in ("none_filed", "not_filed_in_market") for c in cov):
            ctx.omit("trades", "no promoter, insider, bulk or block trade was filed over the window read")
        else:
            ctx.omit("trades", "no promoter, insider, bulk or block trade is stored for the company yet")
        return None
    items = []
    for i in order[:CARDS]:
        t = ts[i]
        sub = [{"text": f"{KIND_WORDS.get(t.kind, t.kind)}, {SIDE_WORDS.get(t.side, t.side)}"}]
        if usable(ctx, f"trade:value@{i}"):
            sub += [{"text": ": "}, cell(ctx, f"trade:value@{i}")]
        elif usable(ctx, f"trade:qty@{i}"):
            sub += [{"text": ": "}, cell(ctx, f"trade:qty@{i}"), {"text": " shares"}]
        items.append({"date": cell(ctx, f"trade:date@{i}"), "name": quoted(_who(t), "holder"), "kind": sub})
    blocks = [S.visual("event_line", "trades_line", "Trades and pledges, newest first", {"items": items, "cols": 2},
                       "Each card is one filed trade: its date, who traded as filed, what kind and the value where filed.", min_h=2.4)]
    sm = []
    # ov r1 (Hindustan Unilever: "−₹0.2 cr, bought less sold", one sale of the four, the others filed as a number of shares): a sum says what it leaves out
    unvalued = {k: any(t.value is None and t.side in ("bought", "sold") and t.category in cats for t in ts)
                for k, cats in (("promoter_net_value", ("promoter",)), ("insider_net_value", INSIDERS))}
    for k, label in (("promoter_net_value", "Promoters, net value"), ("insider_net_value", "Insiders, net value"), ("pledges", "Pledges"),
                     ("releases", "Pledges released"), ("invocations", "Pledges invoked")):
        ref = f"trades:{k}"
        if usable(ctx, ref) and (k.endswith("value") or (ctx.model.ownership.trade_summary and getattr(m.ownership.trade_summary, k))):
            sm.append({"label": label, "value": cell(ctx, ref), "sub": [{"text": "bought less sold over the window" + (", of the trades filed with a value" if unvalued.get(k) else "") if k.endswith("value")
                                                                         else "filed over the window"}], "series": []})
    if sm:
        blocks.append(S.visual("kpi_tiles", "trades_summary", "Over the window stored", {"tiles": sm},
                               "Net value: what was bought less what was sold, as filed; a minus is net sold.", priority=2, min_h=1.5))
    if len(order) < CARDS_MIN and not sm:
        # deep206deck (J K Cement: a page for one trade of 2,000 shares): a trade or two with nothing summed over the window are a few lines,
        # not a page: they join the ownership page (base.join; the method page says where)
        rows = [S.row(f"t{i}", {"date": cell(ctx, f"trade:date@{i}"), "who": quoted(_who(ts[i]), "holder"),
                                "kind": text(KIND_WORDS.get(ts[i].kind, ts[i].kind)), "side": text(SIDE_WORDS.get(ts[i].side, ts[i].side).capitalize()),
                                "value": cell(ctx, f"trade:value@{i}") if usable(ctx, f"trade:value@{i}") else
                                ([cell(ctx, f"trade:qty@{i}"), {"text": " shares"}] if usable(ctx, f"trade:qty@{i}") else text("–"))})
                for i in order]
        ctx.join("trades", ("ownership", "events"), S.table(
            "trades_table", "Trades filed over the window stored", [S.col("date", "Date"), S.col("who", "Who"), S.col("kind", "Kind"),
                                                                     S.col("side", "Side"), S.col("value", "Value", True)], rows,
            f"As filed with {R.filed_with(m.header.region)}.", priority=2), "too few trades were filed over the window stored to fill a page of their own")
        return None
    qs = [(i, q) for i, q in enumerate(m.ownership.trade_summary.by_quarter)
          if usable(ctx, f"tradeq:promoter_net_value@{i}") or usable(ctx, f"tradeq:insider_net_value@{i}")]
    if len(qs) >= 2:
        qrows = [S.row(f"q{i}", {"q": text(q.quarter), "pro": cell(ctx, f"tradeq:promoter_net_value@{i}") if usable(ctx, f"tradeq:promoter_net_value@{i}")
                                 else text("–"), "ins": cell(ctx, f"tradeq:insider_net_value@{i}") if usable(ctx, f"tradeq:insider_net_value@{i}")
                                 else text("–")}) for i, q in sorted(qs, key=lambda x: x[1].end, reverse=True)[:8]]
        blocks.append(S.table("trades_quarters", "Net value by quarter", [S.col("q", "Quarter"), S.col("pro", "Promoters", True),
                              S.col("ins", "Insiders", True)], qrows, "Bought less sold in the quarter, as filed; a minus is net sold.", priority=2))
    largest = [i for i in m.ownership.trade_summary.largest if 0 <= i < len(ts)]
    # ov r1 (Apollo Hospitals: the page's "latest" trade was the largest one's day, three months back): the table holds the largest, the title the latest
    held = set((largest + [i for i in order if i not in largest])[:ROWS])
    rows = []
    for i in (j for j in order if j in held):
        t = ts[i]
        rows.append(S.row(f"t{i}", {"date": cell(ctx, f"trade:date@{i}"), "who": quoted(_who(t), "holder"),
                                    "kind": text(KIND_WORDS.get(t.kind, t.kind)), "side": text(SIDE_WORDS.get(t.side, t.side).capitalize()),
                                    "value": cell(ctx, f"trade:value@{i}") if usable(ctx, f"trade:value@{i}") else text("–"),
                                    "after": cell(ctx, f"trade:pct_after@{i}") if usable(ctx, f"trade:pct_after@{i}") else text("–"),
                                    "link": {"text": "Filing", "url": t.url} if str(t.url or "").startswith("http") else text("–")}))
    blocks.append(S.table("trades_table", "The largest trades, with links" if largest else "The trades, with links", [S.col("date", "Date"), S.col("who", "Who"), S.col("kind", "Kind"),
                          S.col("side", "Side"), S.col("value", "Value", True), S.col("after", "Holding after", True), S.col("link", "Source")],
                          rows, f"As filed with {R.filed_with(m.header.region)}; the holding after is the party's stake once the trade settled, where filed.",
                          priority=3, appendix=len(blocks) > 2))
    return section("trades", "trades", "Who is buying and selling", _headline(ctx, order), blocks)


def _headline(ctx: Ctx, order: list[int]) -> list[dict] | None:
    i0 = order[0]
    t = ctx.model.ownership.trades[i0]
    return H.first(ctx.model,
                   ["Promoters' trades came to a net ", H.Ref("trades:promoter_net_value"), " over the window stored, insiders' to ",
                    H.Ref("trades:insider_net_value")],
                   ["Promoters' trades came to a net ", H.Ref("trades:promoter_net_value"), " over the window stored; the latest trade was on ",
                    H.Ref(f"trade:date@{i0}")],
                   [H.Count("trades:n", " trade filed over the window stored", " trades filed over the window stored"), ", the latest on ",
                    H.Ref(f"trade:date@{i0}"), ": ",
                    H.Quote(_who(t)), " " + SIDE_WORDS.get(t.side, t.side)])
