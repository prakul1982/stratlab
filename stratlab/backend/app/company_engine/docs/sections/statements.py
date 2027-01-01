"""F: the company deck's pages from its statements (company plan section 4): 5 sales and profit over the years, 6 margins and returns,
7 profit into cash, 8 working capital, 9 the balance sheet, 10 the quarters. Each leads with one picture of one measure (C7) and a
table that supports it. Lenders and insurers: pages 7-9 are not drawn; their own pages (docs/sections/lenders.py, phase 2) take their
place; a lender is never shown EBITDA, a cash conversion cycle or debt to equity (K7)."""
from __future__ import annotations

from .... import half_years
from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import drawn as DR
from .base import Ctx, cell, group, raw, section, series, stated, text, top_line, us_line, usable, year_table, years_behind, years_with

DEFERRED_WHY = "not a page of a lender's or an insurer's deck: its own pages (asset quality, funding and capital; or solvency and persistency) take its place"


def _restated_note(ctx: Ctx, lines: tuple[str, ...]) -> str:
    """The restated years among `lines`, said in words (their two values are in the appendix's restated table)."""
    got = [r for r in ctx.model.statements.restated if r.line in lines]
    if not got:
        return ""
    ys = sorted({r.year for r in got})
    return "Restated by the company: " + ", ".join(ys) + " (both values are in the appendix)."


def financials(ctx: Ctx):
    labels = years_with(ctx, "st:sales", len(years_behind(ctx, "sales_cagr_10y")) if usable(ctx, f"co:{ctx.sym}:sales_cagr_10y") else 10)     # ov r1: its base year too
    if len(labels) < 2:
        ctx.omit("financials", f"fewer than two years of {'revenue' if ctx.lender or ctx.insurer else 'sales'} are stored")
        return None
    items = [{"name": y, "value": raw(ctx, f"st:sales@{y}"), "cell": cell(ctx, f"st:sales@{y}")} for y in labels]
    what = "Revenue" if ctx.lender or ctx.insurer else "Sales"
    blocks = [S.visual("share_bars", "sales_years", f"{what} by year, {ctx.model.header.basis}",
                       {"items": items, "keep_order": True, "top_n": len(items)},
                       "A bar a year, oldest at the top; the company's filed figure for the year.", min_h=2.6)]
    blocks = DR.lead(DR.years(ctx, labels, what), blocks)          # rel247: the years as a stair, the profit or the loss of each under it
    tiles = []
    for rid, lab in (("sales_cagr_3y", "three years"), ("sales_cagr_5y", "five years"), ("sales_cagr_10y", "ten years"),
                     ("profit_cagr_5y", "profit, five years") if usable(ctx, f"co:{ctx.sym}:profit_cagr_5y") or _nm(ctx, f"co:{ctx.sym}:profit_cagr_5y")
                     else ("profit_cagr_3y", "profit, three years")):          # ov r1 (NLC India: its net profit's three years on page 2 and not on its own page)
        ref = f"co:{ctx.sym}:{rid}"
        if usable(ctx, ref) or (ref and _nm(ctx, ref)):
            tiles.append({"label": f"Net profit, {lab.removeprefix('profit, ')}" if lab.startswith("profit") else f"{what}, {lab}", "value": cell(ctx, ref), "sub": [{"text": "a year"}], "series": []})
    if ctx.model.header.region == "US" or len(tiles) == 1:
        # us211 (the live US decks: one tile, "+7.7%", across the whole page): sales' and net profit's growth over the same years beside each
        # other, for whatever years there are, each with its line of years
        tiles = []
        drawn = {"sales": series(ctx, "st:sales", labels), "profit": series(ctx, "st:profit", labels)}
        for line, name in (("sales", what), ("profit", "Net profit")):
            for n, lab in ((3, "three years"), (5, "five years"), (10, "ten years")):
                ref = f"co:{ctx.sym}:{line}_cagr_{n}y"
                if usable(ctx, ref) or _nm(ctx, ref):
                    tiles.append({"label": f"{name}, {lab}", "value": cell(ctx, ref), "sub": [{"text": "a year"}], "series": drawn[line][-n - 1:]})
    if tiles:
        blocks.append(S.visual("kpi_tiles", "growth_tiles", "Growth a year", {"tiles": tiles},
                               "Each tile is a compound growth rate a year over the years named; n.m. where the base year is too small "
                               "for a rate to mean anything.", priority=2, min_h=1.4))
    # cdeck2b: the year-by-year table is the appendix's profit and loss account (with the net margin): it never fitted this page, and
    # two copies of one table in the appendix left its last page near empty
    if note := _restated_note(ctx, ("sales", "profit")):
        blocks.append(S.words("restated_years", [{"text": note}], priority=3))
    if tiles and (issued := [y for y in issued_years(ctx) if y in labels[-10:]]):
        # deep206deck (HDFC Bank's growth over windows holding its July 2023 merger): a year of new shares issued in the windows drawn is
        # said, so a reader knows a merger or a large issue is in the growth
        blocks.append(S.words("shares_issued", [{"text": f"New shares were issued in the year to {' and '.join(issued[-2:])} (a merger or a "
                                                         f"large issue): growth over the years that span it includes what they brought."}],
                              priority=3))
    return section("financials", "financials", f"{what} and profit over the years", H.growth(ctx.model, ctx.sym, ctx.Y), blocks)


def issued_years(ctx: Ctx) -> list[str]:
    """deep206deck: the years whose share count rose by a merger's or a large issue's new shares (model/ratios.share_jumps)."""
    from ...model import ratios as RT
    return RT.share_jumps(ctx.model.statements)


def _nm(ctx: Ctx, ref: str) -> bool:
    """A figure the model holds as not meaningful (n.m.: a growth rate off a tiny base), printed as its state."""
    from .. import refs as R
    try:
        return R.resolve(ctx.model, ref).state == "not_meaningful"
    except R.UnknownRef:
        return False


def margins(ctx: Ctx):
    lab = ctx.years[-10:]
    want = ([("Return on equity", "rs:roe"), ("Net margin", "rs:net_margin"), ("Return on assets", "rs:roa")] if ctx.lender or ctx.insurer else
            [("EBITDA margin", "rs:ebitda_margin"), ("Net margin", "rs:net_margin"), ("Return on capital employed", "rs:roce"),
             ("Return on equity", "rs:roe")])
    if not (ctx.lender or ctx.insurer) and any(usable(ctx, f"rs:operating_margin@{y}") for y in lab):
        want.insert(1, ("Operating margin", "rs:operating_margin"))          # rel225: a US company's own, after depreciation, beside its EBITDA margin
    groups = [g for g in (group(ctx, n, p, lab) for n, p in want) if g]
    if not any(p["label"] in lab[-2:] for g in groups for p in g["points"]):          # (a page that ends three years back says nothing of the company now)
        ctx.omit("margins", "no margin or return is stored for two years or more, one of them of the last two")
        return None
    blocks = [S.visual("small_multiples", "margins", "Margins and returns by year", {"groups": groups, "shared": False, "cols": min(2, len(groups))},
                       "A small chart a measure, each on its own scale, a point a year.", min_h=3.4)]
    rows = []
    for name, prefix in want + ([("Other income, share of profit before tax", "rs:other_income_share_of_pbt")] if not ctx.lender else []):
        rid = prefix.split(":", 1)[1]
        own, med = f"co:{ctx.sym}:{rid}", f"co:peers:{rid}"
        if usable(ctx, own):
            rows.append(S.row(rid, {"m": text(name), "own": cell(ctx, own), "peers": stated(ctx, med)}))
    # cfix191: the company's yearly ratios now print as its own figure (docs/refs.own_figure), so the table is drawn only where a peers'
    # median stands beside one (a column no row fills is D16, and "beside the peers' median" with none says nothing)
    if rows and any(r["cells"]["peers"].get("ref") for r in rows):
        beside = S.table("margins_vs_peers", f"The year to {ctx.Y} beside the peers' median", [S.col("m", "Measure"),
                              S.col("own", "Company", True), S.col("peers", "Peer median", True)], rows,
                              "The peer median is printed only where three or more peers have the figure.", priority=2)
        # rel247: the same rows drawn: the company's mark beside its peers', so the table is the web page's
        extra = [("Other income, share of profit before tax", "rs:other_income_share_of_pbt")] if any(r["key"] == "other_income_share_of_pbt" for r in rows) else []
        drawn = DR.lead(DR.margins(ctx, want + extra), [beside])
        blocks = [*drawn, DR.own_page(blocks[0], H.margin_years(ctx.model, groups))] if len(drawn) == 2 else [blocks[0], beside]
    else:
        blocks = DR.lead(DR.margins(ctx, want), blocks, whole=False, behind=H.margin_years(ctx.model, groups))
    return section("margins", "margins", "Margins and returns", H.margins(ctx.model, ctx.sym, ctx.Y, ctx.lender or ctx.insurer), blocks)


def only_owed(ctx: Ctx) -> bool:
    """rel247 (IndiGo's working capital: one row of three squares on a page of its own): customers' days are filed and neither stock's nor suppliers'."""
    has = lambda k: any(usable(ctx, f"st:{k}@{y}") for y in ctx.years)            # noqa: E731
    return has("receivable_days") and not has("inventory_days") and not has("payable_days")


def cash(ctx: Ctx):
    if ctx.lender or ctx.insurer:
        ctx.defer("cash", DEFERRED_WHY)
        return None
    labels = years_with(ctx, "st:cfo")
    if len(labels) < 2:
        ctx.omit("cash", "fewer than two years of cash from operations are stored")
        return None
    pts = [{"label": y, "value": raw(ctx, f"rs:cfo_to_profit@{y}"), "cell": cell(ctx, f"rs:cfo_to_profit@{y}")} for y in labels
           if usable(ctx, f"rs:cfo_to_profit@{y}")]
    blocks = []
    if len(pts) >= 2:
        pct = any((fv.unit == "%") for fv in ctx.model.ratios.series.get("cfo_to_profit") or [] if fv is not None)
        blocks.append(S.visual("time_line", "cfo_to_profit", "Cash from operations to net profit", {"points": pts},
                               "A point a year: the year's cash from operations " + ("as a share of its net profit; above a hundred per "
                                                                                    "cent" if pct else "as a multiple of its net profit; "
                                                                                    "above one times") +
                               ", the year brought in more cash than it booked as profit.", min_h=2.6))
    else:
        # sweep198 (IDEA and OLAELEC, years of losses: cash from operations over a loss is not meaningful, so the page had only its
        # table, 22% full, and led with no visual): the lines themselves, a small chart a line, lead the page
        groups = [g for g in (group(ctx, n, p, labels) for n, p in (("Cash from operations", "st:cfo"), ("Net profit", "st:profit"),
                                                                    ("Free cash flow", "st:fcf"))) if g]
        if groups:
            blocks.append(S.visual("small_multiples", "cash_lines", "Cash from operations and net profit by year",
                                   {"groups": groups, "shared": False, "cols": 2},
                                   "A small chart a line, each on its own scale, a point a year: with a loss in a year, the cash it brought "
                                   "in is set beside the loss, as their ratio means nothing then.", min_h=3.4))
    owed = [("Days customers take to pay", "st:receivable_days")] if only_owed(ctx) else []          # the working-capital page's one measure
    t = year_table(ctx, "cash_years", "Profit into cash by year", labels,
                   [("Net profit", "st:profit"), ("Cash from operations", "st:cfo"), ("Capex", "st:capex"), ("Depreciation", "st:dep"),
                    ("Free cash flow", "st:fcf"), *owed],
                   "Capex is the cash spent on fixed assets as filed" + ("" if all(ctx.model.statements.capex_reported or [True]) else
                                                                        "; a year with none in the filings we hold shows none, and no free cash flow")
                   + ". Free cash flow is cash from operations less capex.")
    if t is not None and pts:                  # rel247: the ratio the old chart drew, a row of the year's table under the drawing
        t = year_table(ctx, "cash_years", t.title, labels, [("Net profit", "st:profit"), ("Cash from operations", "st:cfo"),
                                                            ("Cash from operations to net profit", "rs:cfo_to_profit"), ("Capex", "st:capex"),
                                                            ("Depreciation", "st:dep"), ("Free cash flow", "st:fcf"), *owed], t.how_to_read)
    blocks.append(t)
    if not blocks or blocks[0] is None:
        ctx.omit("cash", "no year has both cash from operations and net profit")
        return None
    # fix200: the title states the chart's own figures (its latest point and its first), never the years added up beside it
    drawn = len(pts) >= 2 and blocks[0].id == "cfo_to_profit"
    if blocks[0].id != "cash_years":
        blocks = DR.lead(DR.cash(ctx), blocks)
    return section("cash", "cash", "Profit into cash", H.cash(ctx.model, ctx.sym, ctx.Y, pts[0]["label"] if drawn else None, drawn), blocks)


def working_capital(ctx: Ctx):
    if ctx.lender or ctx.insurer:
        ctx.defer("working_capital", DEFERRED_WHY)
        return None
    if only_owed(ctx):
        ys = [y for y in ctx.years[-10:] if usable(ctx, f"st:receivable_days@{y}")]
        said = [{"text": "Customers paid after "}, cell(ctx, f"st:receivable_days@{ys[-1]}"), {"text": f" days of sales in the year to {ys[-1]}"}]
        if len(ys) >= 2:
            said += [{"text": ", against "}, cell(ctx, f"st:receivable_days@{ys[0]}"), {"text": f" in the year to {ys[0]}"}]
        ctx.join("working_capital", ("cash", "balance"), S.words("wc_owed", [*said, {"text": "."}]),
                 "only the days customers take to pay are filed, not stock's or suppliers'")
        return None
    lab = ctx.years[-10:]
    want = [("Receivable days", "st:receivable_days"), ("Inventory days", "st:inventory_days"), ("Payable days", "st:payable_days"),
            ("Cash conversion cycle, days", "st:ccc")]
    groups = [g for g in (group(ctx, n, p, lab) for n, p in want) if g]
    if not groups:
        ctx.omit("working_capital", "the working-capital days are not stored for two years or more")
        return None
    blocks = [S.visual("small_multiples", "wc_days", "Working-capital days by year", {"groups": groups, "shared": False, "cols": 2},
                       "A small chart a measure, a point a year: days of sales owed by customers, held as stock and owed to suppliers.",
                       min_h=3.4)]
    # cdeck2b: the days year by year are in the appendix's cash flow and ratios table (one copy)
    labs = [y for y in lab if usable(ctx, f"st:ccc@{y}")] or [y for y in lab if usable(ctx, f"st:receivable_days@{y}")]
    Y0 = labs[0] if labs else ctx.Y
    blocks = DR.lead(DR.days(ctx), blocks)
    return section("working_capital", "working_capital", "Working capital", H.working_capital(ctx.model, ctx.sym, ctx.Y, Y0), blocks)


FUNDING = [("Net worth", "net_worth"), ("Borrowings", "borrowings"), ("Other liabilities", "other_liabilities")]
USES = [("Fixed assets", "fixed_assets"), ("Capital work in progress", "cwip"), ("Investments", "investments"), ("Other assets", "other_assets")]


def _mix(ctx: Ctx, bid: str, title: str, how: str, kind: str, parts) -> object | None:
    Y = ctx.Y
    items = [{"key": k, "name": us_line(ctx, n), "value": raw(ctx, f"{kind}:{Y}@{k}"), "cell": cell(ctx, f"{kind}:{Y}@{k}")} for n, k in parts
             if usable(ctx, f"{kind}:{Y}@{k}") and (raw(ctx, f"{kind}:{Y}@{k}") or 0) >= 0]
    if len(items) < 2:
        return None
    return S.visual("segment_mix", bid, title, {"items": items}, how, span=12, min_h=1.6)


def balance(ctx: Ctx):
    if ctx.lender or ctx.insurer:
        ctx.defer("balance", DEFERRED_WHY)
        return None
    Y = ctx.Y
    first = _mix(ctx, "funding", f"Where the money comes from, {Y}", "One bar, split by where the money on the balance sheet comes from.",
                 "fund", FUNDING)
    if first is None:
        # ov r1 (Sequans: "is not stored" two pages after a table with its shareholders' equity): one line of it is told as one
        some = any(usable(ctx, f"fund:{Y}@{k}") for _n, k in FUNDING)
        ctx.omit("balance", "too few lines of the latest balance sheet are stored to draw it" if some else "the latest balance sheet is not stored")
        return None
    blocks = [first, _mix(ctx, "uses", f"What it is in, {Y}", "One bar, split by what the money is in.", "uses", USES)]
    towers = DR.lead(DR.balance(ctx, FUNDING, USES), blocks)
    if len(towers) > 1 and towers[0].id == "drawn_balance":         # both bars' figures stand on the towers
        blocks = [towers[0], *(b.model_copy(update={"meta": {**b.meta, "web_only": True}}) for b in towers[1:])]
    labels = years_with(ctx, "st:net_worth")[-5:]
    blocks.append(year_table(ctx, "balance_years", "Balance sheet and cover by year", labels,
                             [("Net worth", "st:net_worth"), ("Borrowings", "st:borrowings"), ("Debt to equity", "rs:debt_equity"),
                              ("Debt to EBITDA", "rs:debt_ebitda"), ("Interest cover", "rs:interest_cover"),
                              ("Capital work in progress, share of fixed assets", "rs:cwip_share")], priority=2))
    return section("balance", "balance", "Balance sheet", H.balance(ctx.model, ctx.sym, Y), blocks)


def whose(ctx: Ctx) -> str:
    """invest236: whose net profit a table of quarters gives (profit_words, the pages' own line)."""
    from ....profit_words import quarter_note
    m = ctx.model
    return quarter_note(m.header.region, m.quarterly.basis or m.header.basis)


def quarters(ctx: Ctx):
    labs = [q for q in ctx.quarters if usable(ctx, f"q:sales@{q}")][-12:]
    n = half_years.word(ctx.model.quarterly.months)
    if len(labs) < 2:
        ctx.omit("quarters", f"fewer than two {n}s are stored")
        return None
    what = "Revenue" if ctx.lender or ctx.insurer else "Sales"
    groups = []
    for name, field in ((what, "sales"), ("Net profit", "profit"), (f"{what} growth on a year before", "sales_yoy")):
        pts = [{"label": q, "value": raw(ctx, f"q:{field}@{q}"), "cell": cell(ctx, f"q:{field}@{q}")} for q in labs
               if usable(ctx, f"q:{field}@{q}")]
        if len(pts) >= 2:
            groups.append({"name": name, "key": field, "points": pts})
    blocks = [S.visual("small_multiples", "quarters", f"The {n}s", {"groups": groups, "shared": False, "cols": len(groups)},
                       (f"A small chart a measure, a point a {n}, labelled by the {n}'s last month. " + whose(ctx)).strip(), min_h=2.6)]
    blocks = DR.lead(DR.quarters(ctx, labs, what), blocks)
    after = [q for q in ctx.quarters[ctx.quarters.index(labs[-1]) + 1:] if usable(ctx, f"q:profit@{q}")]
    if after:
        # ov 261 (United Community Banks' newest quarter, a loss of $140 m, on no page: its revenue came to less than nothing): a newer quarter is never dropped in silence
        q = after[-1]
        blocks.append(S.words("quarters_after", [{"text": f"Net profit in the newer {q} {n} was "}, cell(ctx, f"q:profit@{q}"),
                                                 {"text": f". Its {what.lower()} is not shown" + (": the method page says why." if ctx.model.header.basis_note else ".")}], priority=1))
    # cdeck2b: every quarter, with its change on a year before, is the appendix's table of quarters (one copy)
    return section("quarters", "quarters", f"The {n}s", H.quarters(ctx.model, ctx.sym, labs[-1]), blocks)


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
SEASON_MIN_GAP = 2.0             # points away from an even quarter (25%) for the seasons to be a page of their own


def _quarter_months(fye_month: int, q: int) -> tuple[str, str]:
    """The first and last months of fiscal quarter q (Q1: the three months after the year-end month)."""
    first = (fye_month + 3 * (q - 1)) % 12
    return MONTHS[first], MONTHS[(first + 2) % 12]


def seasons(ctx: Ctx):
    """cdeck2b (company plan section 4, page 10's seasonality strip): each fiscal quarter's share of a year's sales over the whole years
    stored, on a page of its own (D20: the seasons share their page with no other picture or table). Drawn when a quarter stands two
    points or more away from an even quarter; a company whose quarters are even has no page (named on the method page)."""
    m = ctx.model
    sh = m.quarterly.seasonality.shares
    qs = [q for q in ("Q1", "Q2", "Q3", "Q4") if usable(ctx, f"season:{q}")]
    if len(qs) < 4 or not usable(ctx, "season:n"):
        ctx.omit("seasons", "no whole fiscal year of quarters is stored" if m.quarterly.months == 3 else "the company files its results by half-years, not by quarters")
        return None
    if max(abs(sh[q] - 25.0) for q in qs) < SEASON_MIN_GAP:
        ctx.omit("seasons", top_line(ctx, "its quarters carry about even shares of the year's sales"))
        return None
    fye = m.header.fye_month or 3
    items = [{"label": q, "q": i + 1, "value": raw(ctx, f"season:{q}"), "cell": cell(ctx, f"season:{q}")} for i, q in enumerate(qs)]
    what = "revenue" if ctx.lender or ctx.insurer else "sales"
    blocks = [S.visual("seasonality", "seasons", f"Each quarter's share of a year's {what}", {"quarters": items},
                       f"A column a fiscal quarter: its share of the year's {what}, on average over the whole years stored; the largest is "
                       "in the accent colour.", min_h=3.6)]
    spans = [(q, " to ".join(_quarter_months(fye, i + 1)), (fye + 3 * i) % 12) for i, q in enumerate(qs)]
    blocks = DR.lead(DR.seasons(ctx, spans, what), blocks)
    words = [{"text": "The fiscal year ends in " + MONTHS[(fye - 1) % 12] + ": "}]
    for i, q in enumerate(qs):
        a, b = _quarter_months(fye, i + 1)
        words.append({"text": ("; " if i else "") + f"{q} runs from {a} to {b}"})
    one = raw(ctx, "season:n") == 1          # ov r1 (Gensol: "brings 37.3% of a year's sales on average", of one year): one year is no average
    words.append({"text": ". Worked out from " if one else ". Averaged over "})
    words.append(cell(ctx, "season:n"))
    words.append({"text": " whole " + ("year" if one else "years") + " of quarters."})
    blocks.append(S.words("seasons_months", words, priority=2))
    top = max(qs, key=lambda q: sh[q])
    a, b = _quarter_months(fye, qs.index(top) + 1)
    head = H.first(m, ["The " + a + " to " + b + " quarter brought ", H.Ref(f"season:{top}"), " of the year's " + what + ", the one whole year stored"] if one else
                   ["The " + a + " to " + b + " quarter brings ", H.Ref(f"season:{top}"), " of a year's " + what + " on average"])
    return section("seasons", "seasons", "The seasons", head, blocks)
