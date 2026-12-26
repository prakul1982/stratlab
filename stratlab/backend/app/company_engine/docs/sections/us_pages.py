"""us211: a US company's own pages, in its market's words: who owns it (the holders above 5% as they filed, and the directors' and officers'
shares from the proxy statement), who is buying and selling (its insiders' purchases and sales in the market, the sales made under a plan
adopted beforehand marked, and what else they filed counted), and the cash returned to shareholders (dividends and shares bought back,
against free cash flow, or against net profit for a lender or an insurer, and the share count over the years).

Facts as filed with the SEC: every figure is an id of the model (refs: "named:*", "officer:*", "trade:*", "trades:*", "ret:*")."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import drawn as DR
from .base import CARDS_MIN, Ctx, cell, group, quoted, raw, section, text, usable

OTHER_WORDS = {"grant": "Shares granted by the company", "exercise": "Options exercised or share units settled", "tax": "Shares withheld for tax",
               "gift": "Gifts", "other": "Other transfers"}
ROLE_WORDS = {"director": "Director", "kmp": "Officer", "holder": "Holder above ten per cent", "other": "Other insider"}
OFFICERS = 8
ROWS = 10


def _link(url: str) -> dict:
    return {"text": "Filing", "url": url} if str(url or "").startswith("http") else text("–")


def ownership(ctx: Ctx):
    m = ctx.model
    held = [(i, h) for i, h in enumerate(m.ownership.named) if usable(ctx, f"named:{i}:pct")]
    us = m.ownership.us
    officers = [i for i, _o in enumerate(us.officers if us else []) if usable(ctx, f"officer:{i}:shares")]
    if not held and len(officers) < CARDS_MIN:
        ctx.omit("ownership", "its owners' filings (holders of five per cent or more, the proxy statement) are not read yet" if us is None and not held
                 else "no holder of five per cent or more and no table of its officers' shares was found in its filings")
        return None
    blocks = []
    if held and len(held) < 3:                                # one or two holders: a tile each (two bars across a page say little)
        blocks.append(S.visual("kpi_tiles", "named_tiles", "Holders of five per cent or more, share of the company",
                               {"tiles": [{"label": h.holder, "value": cell(ctx, f"named:{i}:pct"), "series": [],
                                           "sub": [{"text": "filed on "}, cell(ctx, f"named:{i}:filed")] if usable(ctx, f"named:{i}:filed") else []} for i, h in held]},
                               "A tile a holder: the share of the company's stock it said it held in its latest filing.", min_h=1.5))
    elif held:
        items = [{"name": h.holder, "value": raw(ctx, f"named:pct@{i}"), "cell": cell(ctx, f"named:pct@{i}")} for i, h in held]
        blocks.append(S.visual("share_bars", "named_bars", "Holders of five per cent or more, share of the company", {"items": items, "top_n": len(items)},
                               "A bar a holder: the share of the company's stock it said it held in its latest filing.",
                               min_h=max(1.2, min(2.8, 0.42 * len(items) + 0.4))))
    if held:                       # rel247: the company as a hundred shares; what else its filings say of them is on the page behind
        blocks = DR.lead(DR.named(ctx, [i for i, _h in held]), blocks, whole=len(held) <= DR.HOLDERS_MOST, behind=[{"text": "The holders its filings name"}])
    if officers:
        o = [S.row(f"officer:{i}", {"who": quoted(us.officers[i].name, "holder"), "n": cell(ctx, f"officer:{i}:shares"), "pct": _pct(ctx, i, us.officers[i])})
             for i in officers[:OFFICERS]]
        if us.group is not None and usable(ctx, "officer:group:shares"):
            o.append(S.row("group", {"who": text("All directors and officers together"), "n": cell(ctx, "officer:group:shares"),
                                     "pct": _pct(ctx, "group", us.group)}))
        t = S.table("officers", "Directors and officers, the largest holdings", [S.col("who", "Name"), S.col("n", "Shares", True), S.col("pct", "Share of the company", True)], o,
                    "From the company's latest proxy statement; shares they can acquire within sixty days are counted where it counts them.", priority=2)
        if blocks:
            blocks.append(t)
        else:
            top = [{"name": us.officers[i].name, "value": raw(ctx, f"officer:{i}:shares"), "cell": cell(ctx, f"officer:{i}:shares")} for i in officers[:OFFICERS]]
            blocks += [S.visual("share_bars", "officer_bars", "Shares held by directors and officers", {"items": top, "top_n": len(top)},
                                "A bar a person: the shares the latest proxy statement says they hold.", min_h=2.4), t]
    if held:
        rows = [S.row(f"named:{i}", {"who": quoted(h.holder, "holder"), "kind": text((h.kind or "–") + ("; an older filing" if h.stale else "")), "pct": cell(ctx, f"named:{i}:pct"),
                                     "chg": cell(ctx, f"named:{i}:change_pts") if usable(ctx, f"named:{i}:change_pts") else text("–"),
                                     "n": cell(ctx, f"named:{i}:shares") if usable(ctx, f"named:{i}:shares") else text("–"),
                                     "on": cell(ctx, f"named:{i}:filed") if usable(ctx, f"named:{i}:filed") else text("–"), "link": _link(h.url)})
                for i, h in held]
        cols = [S.col("who", "Holder"), S.col("kind", "What it filed"), S.col("pct", "Share", True)]
        if any(usable(ctx, f"named:{i}:change_pts") for i, _h in held):
            cols.append(S.col("chg", "Change", True))
        cols += [S.col("n", "Shares", True), S.col("on", "Filed"), S.col("link", "Source")]
        blocks.append(S.table("named_holders", "The holders of five per cent or more, as filed", cols, rows,
                              "Whoever comes to hold more than five per cent files with the SEC: a long form for a stake that may seek a say (active), "
                              "a short one for a passive stake. A holder files again when its stake moves, so an older filing still stands; the change is on its filing before."
                              + (" One marked an older filing was made over fifteen months ago." if any(h.stale for _i, h in held) else "")
                              + (" Shares stated before a split are restated for it." if any(h.split for _i, h in held) else ""), priority=2))
    if blocks[0].id == "drawn_owners" and not any(b.meta.get("own_page") for b in blocks):
        i = next((i for i, b in enumerate(blocks) if b.kind == "table"), None)
        if i is not None:
            blocks[i] = DR.own_page(blocks[i], [{"text": "Its owners, as their filings give them"}])
    if held:
        i0, h0 = max([x for x in held if not x[1].stale] or held, key=lambda x: raw(ctx, f"named:{x[0]}:pct") or 0)
        head = H.first(m, [H.Quote(h0.holder), " held ", H.Ref(f"named:{i0}:pct"), " of the company at its latest filing, the largest stake filed"])
    else:
        head = H.first(m, ["Its directors and officers together held ", H.Ref("officer:group:shares"), " shares at the latest proxy statement"])
    return section("ownership", "ownership", "Who owns it", head, blocks)


def _pct(ctx: Ctx, i, o) -> dict:
    if usable(ctx, f"officer:{i}:pct"):
        return cell(ctx, f"officer:{i}:pct")
    return text("under one per cent" if o.under_one else "–")


def _value(ctx: Ctx, i: int) -> dict:
    """A trade's value; one that would print as nil ("$0 m") said in words."""
    if not usable(ctx, f"trade:value@{i}"):
        return text("–")
    return cell(ctx, f"trade:value@{i}") if (raw(ctx, f"trade:value@{i}") or 0) >= 0.5 else text("under half a million")


def trades(ctx: Ctx):
    m = ctx.model
    ts, sm, us = m.ownership.trades, m.ownership.trade_summary, m.ownership.us
    cov = next(iter(m.ownership.trade_coverage), None)
    order = [i for i in sorted(range(len(ts)), key=lambda i: str(ts[i].date or ""), reverse=True) if usable(ctx, f"trade:date@{i}")]
    others = [(j, o) for j, o in enumerate(us.others if us else []) if o.n]
    if not order:
        ctx.omit("trades", "its insiders' filings are not read yet" if cov is None or cov.state == "not_read_yet" else
                 "no insider bought or sold its shares in the market in the filings read (grants, options and tax withholding are not trades)")
        return None
    tiles = []
    for ref, n, label in (("trades:bought_value", "trades:bought_n", "Bought in the market"), ("trades:sold_value", "trades:sold_n", "Sold in the market"),
                          ("trades:planned_value", "trades:planned_n", "Sold under a set plan")):
        if usable(ctx, ref):
            one = raw(ctx, n) == 1
            tiles.append({"label": label, "value": cell(ctx, ref), "series": [],
                          "sub": [cell(ctx, n), {"text": (" purchase" if one else " purchases") if "bought" in n else (" sale" if one else " sales")}]})
        elif ref == "trades:bought_value" and not raw(ctx, n):
            tiles.append({"label": label, "value": text("Nil"), "sub": [{"text": "no purchase was filed"}], "series": []})
    blocks = [S.visual("kpi_tiles", "trades_summary", "Insiders' trades over the filings read", {"tiles": tiles},
                       "Purchases and sales in the market only, as filed by directors, officers and holders above ten per cent; a set plan is adopted beforehand and trades on its own dates.",
                       min_h=1.5)] if tiles else []
    qs = [(i, q) for i, q in enumerate(sm.by_quarter) if q.bought_value is not None or q.sold_value is not None]
    if len(qs) >= 2:
        items = [{"name": q.quarter, "value": raw(ctx, f"tradeq:sold_value@{i}") or 0.0, "cell": cell(ctx, f"tradeq:sold_value@{i}")} for i, q in qs if q.sold_value is not None]
        if len(items) >= 2:
            blocks.append(S.visual("share_bars", "sold_quarters", "Sold in the market, by quarter", {"items": items, "keep_order": True, "top_n": len(items)},
                                   "A bar a calendar quarter, oldest first: what insiders sold in it.", priority=2, min_h=1.8))
    largest = [i for i in sm.largest if 0 <= i < len(ts)]
    shown = (largest + [i for i in order if i not in largest])[:ROWS]
    rows = []
    for i in shown:
        t = ts[i]
        role = t.title or ROLE_WORDS.get(t.category, "Insider")
        rows.append(S.row(f"t{i}", {"date": cell(ctx, f"trade:date@{i}"), "who": quoted(" ".join(t.who.split())[:60] or "Not named", "holder"),
                                    "role": quoted(role, "filing"), "side": text(("Bought" if t.side == "bought" else "Sold") + (", under a set plan" if t.planned else "")),
                                    "qty": cell(ctx, f"trade:qty@{i}") if usable(ctx, f"trade:qty@{i}") else text("–"),
                                    "value": _value(ctx, i), "link": _link(t.url)}))
    blocks.append(S.table("trades_table", "The largest trades, then the newest", [S.col("date", "Date"), S.col("who", "Who"), S.col("role", "Office"), S.col("side", "What"),
                          S.col("qty", "Shares", True), S.col("value", "Value", True), S.col("link", "Source")], rows,
                          "One line a person, a day and a side, as filed with the SEC (Form 4).", priority=2))
    if others:
        blocks.append(S.table("trades_other", "What else insiders filed, not trades", [S.col("what", "Kind"), S.col("n", "Filed", True), S.col("sh", "Shares", True)],
                              [S.row(o.kind, {"what": text(OTHER_WORDS.get(o.kind, o.kind)), "n": cell(ctx, f"trades:other_n@{j}"), "sh": cell(ctx, f"trades:other_shares@{j}")})
                               for j, o in others], priority=3))
    head = H.first(m,
                   ["Insiders bought ", H.Ref("trades:bought_value"), " of shares in the market and sold ", H.Ref("trades:sold_value"), " since ", H.Ref("trades:since")],
                   ["Insiders sold ", H.Ref("trades:sold_value"), " of shares in the market since ", H.Ref("trades:since"), "; none was bought"] if not raw(ctx, "trades:bought_n") else None,
                   ["Insiders bought ", H.Ref("trades:bought_value"), " of shares in the market since ", H.Ref("trades:since"), "; none was sold"] if not raw(ctx, "trades:sold_n") else None,
                   [H.Count("trades:n", " trade in the market was filed by insiders", " trades in the market were filed by insiders"), ", the latest on ", H.Ref(f"trade:date@{order[0]}")])
    return section("trades", "trades", "Who is buying and selling", head, blocks)


def returned(ctx: Ctx):
    """The page "Cash returned to shareholders": drawn where the filed statements hold the figures (figures/us_returns), any market."""
    m = ctx.model
    ys = [y.label for y in m.returns.years if usable(ctx, f"ret:total@{y.label}")]
    if len(ys) < 2:
        if m.header.region == "US":
            ctx.omit("returned", "no dividend or share buyback is in the statements read")
        return None
    lender = ctx.lender or ctx.insurer
    against = ("ret:profit", "Net profit") if lender else ("ret:fcf", "Free cash flow")
    want = [("Dividends paid", "ret:dividends"), ("Shares bought back", "ret:buybacks"), against[::-1], ("Shares, diluted (million)", "ret:shares")]
    groups = [g for g in (group(ctx, n, p, [y.label for y in m.returns.years]) for n, p in want) if g]
    blocks = [S.visual("small_multiples", "returned", "Dividends, buybacks and the cash behind them", {"groups": groups, "shared": False, "cols": 2},
                       "A small chart a line, each on its own scale, a point a fiscal year.", min_h=2.6)] if groups else []
    labels = ys[-6:]
    rows = []
    for name, ref in (("Dividends paid", "ret:dividends"), ("Shares bought back", "ret:buybacks"), ("Returned in all", "ret:total"), (against[1], against[0]),
                      ("Returned, share of " + against[1].lower(), "ret:of_profit" if lender else "ret:of_fcf")):
        if any(usable(ctx, f"{ref}@{y}") for y in labels):
            rows.append(S.row(ref, {"line": text(name), **{f"y{i}": cell(ctx, f"{ref}@{y}") if usable(ctx, f"{ref}@{y}") else text("–") for i, y in enumerate(labels)}}))
    blocks.append(S.table("returned_years", "Year by year", [S.col("line", "Line")] + [S.col(f"y{i}", y, True) for i, y in enumerate(labels)], rows,
                          ("Free cash flow is cash from operations less capital spending; " if not lender else "") + "a dash is a line the year's report does not state.", priority=2))
    if usable(ctx, "ret:share_change"):           # over the table, so the paginator never sends the one line to another page
        blocks.insert(1 if groups else 0, S.words("share_count", [{"text": "Diluted shares changed by "}, cell(ctx, "ret:share_change"),
                                              {"text": f" from the year to {m.returns.shares_from} to the year to {m.returns.shares_to}, splits aside."}], priority=1))
    Y = ys[-1]
    of = "ret:of_profit" if lender else "ret:of_fcf"
    said = [H.Name(ctx.sym), " returned ", H.Ref(f"ret:total@{Y}"), f" to its shareholders in the year to {Y}"]
    head = H.first(m, [*said, ", ", H.Ref(f"{of}@{Y}"), " of its " + against[1].lower()], said)
    return section("returned", "returned", "Cash returned to shareholders", head, blocks)
