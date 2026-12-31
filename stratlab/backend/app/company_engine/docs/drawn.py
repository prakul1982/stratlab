"""rel247 (the owner, 26 Dec: "the changes we made in illustration and everything, you're just doing it in themes, not in companies?"): the company
deck's own drawings, a builder a page, each from the figures the model holds (theme viz/bold_account draws them).

One rule for every page (`lead`): the drawing leads the page; the chart it takes the place of stays on the web page and, where the drawing does not
print every figure of it, on the slide or the page behind too. A drawing whose figures are not all there is made from the ones that are (each builder
says which); with none, or with words that have no room, the chart that was there stays."""
from __future__ import annotations

from ... import half_years
from ...theme_engine.contracts import Block
from ...theme_engine.docs import spec as S
from . import refs as R
from .sections.base import Ctx, cell, quoted, raw, stated, text, top_line, us_line, usable

COINS_MOST = 400
HOLDERS_MOST = 8
LEVEL = 0.02                    # what is owned and what paid for it agree within this share
BEST_FROM = 3                   # fewer years than this have no best one
MOVED_PTS = 1.0                 # points: a share that moved less than this is not marked as the one that moved


def settled(b: Block | None) -> Block | None:
    """The drawing at the least height its words need at the page's width; None when even the tallest slide has no room for them."""
    if b is None:
        return None
    from ...theme_engine.bridge import any_block
    from ...theme_engine.contracts import to_json
    from ...theme_engine.layout import blocks as LB
    from ...theme_engine.layout.checks import check_scene
    from ...theme_engine.layout.grid import CONTENT
    lb = LB.to_layout_block(any_block(to_json(b)))
    hh = lb.min_h
    while hh <= (lb.max_h or CONTENT.h) + 1e-6:
        sc = lb.build(w=CONTENT.w, h=hh)
        if not sc.overflow and not sc.cut and not [f for f in check_scene(sc) if f.code in ("L1", "L5")]:
            return b.model_copy(update={"min_h": round(hh + 0.02, 2)})
        hh += 0.2
    return None


def lead(new: Block | None, old: list[Block], *, whole: bool = True, behind: list[dict] | None = None, note: str | None = None) -> list[Block]:
    """The page's blocks with the drawing first. `whole`: the drawing prints every figure of `old[0]`, which is then the web page's alone; else it
    opens the page behind, titled `behind`."""
    old = [b for b in old if b is not None]
    new = settled(new)
    if new is None or not old:
        return old if new is None else [new]
    new = new.model_copy(update={"meta": {**new.meta, "deck_only": True},
                                 "excluded_note": old[0].excluded_note if note is None else note})
    if whole:
        return [new, old[0].model_copy(update={"meta": {**old[0].meta, "web_only": True}}), *old[1:]]
    return [new, own_page(old[0], behind), *old[1:]]


def own_page(b: Block, head: list[dict] | None) -> Block:
    return b.model_copy(update={"meta": {**b.meta, "own_page": True, **({"headline_spans": head} if head else {})}})


def row(ctx: Ctx, ref: str | None):
    return cell(ctx, ref) if ref and usable(ctx, ref) else None


def change(ctx: Ctx, ref: str):
    """A change written under its column, n.m. where it says nothing. ov r37 (Nimbus Projects: ₹218 cr against ₹0.8 cr, with nothing under it and "–", "not
    stored", in the table): blank only where the period before isn't held."""
    c = stated(ctx, ref)
    return c if c["text"] != "–" else None


def draw(kind: str, bid: str, rows: list[dict], how: str, min_h: float, **meta) -> Block:
    return S.visual(kind, bid, "", {"rows": rows, **{k: v for k, v in meta.items() if v}}, how, min_h=min_h)


# ---------- the business: a loss year's coins ----------
def coins_over(ctx: Ctx) -> Block | None:
    from . import per100
    m, Y = ctx.model, ctx.Y
    split = per100.spent(m, Y)
    if not split or not usable(ctx, f"per100:spent@{Y}") or raw(ctx, f"per100:spent@{Y}") > COINS_MOST or raw(ctx, f"per100:short@{Y}") < 0.005:
        return None
    fin = ctx.lender or ctx.insurer
    sign, coin = R.coin(m)
    apart = per100.lost_outside(m, Y)           # ov r28: a loss on what it holds is not spent
    rows = [{"key": p["key"], "name": p["name"], "cell": cell(ctx, f"per100:{p['key']}@{Y}")} for p in split]
    return draw("coins_over", "coins", rows, f"A coin is one {coin} in a hundred of the year's {'revenue' if fin else 'sales'}: the ringed ones are {'spent' if not apart else 'costs and losses'} beyond what "
                "comes in.", 4.4, sign=sign, total=cell(ctx, f"per100:spent@{Y}"), count=[{"text": "Costs and losses for every " if apart else "Spent for every "}, cell(ctx, f"per100:all@{Y}"),
                                                                                       {"text": " of revenue" if fin else " billed"}],
                under=[cell(ctx, f"per100:short@{Y}"), {"text": " more than comes in: a net loss of "}, cell(ctx, f"st:profit@{Y}#size"), {"text": " in the year"}],
                beyond="beyond it", lead=[{"text": f"Each coin stands for one {coin} in a hundred of the "}, cell(ctx, f"st:sales@{Y}"),
                                          {"text": f" of {'revenue' if fin else 'sales'} in the year to {Y}."}])


# ---------- sales and profit ----------
def years(ctx: Ctx, labels: list[str], what: str) -> Block | None:
    """Sales as a stair, the year's profit under it; without profits the stair alone."""
    rows = [{"label": y, "top": cell(ctx, f"st:sales@{y}"), "mid": None, "low": row(ctx, f"st:profit@{y}")} for y in labels]
    some = any(r["low"] for r in rows)
    lost = any((raw(ctx, f"st:profit@{y}") or 0) < 0 for y in labels)
    return draw("ground", "drawn_years", rows, f"A step is a year's {what.lower()}, as filed." + (
        " Under it, the year's net profit stands on its own ground line, on a scale of its own" + ("; a loss hangs below it, in orange." if lost else ".") if some else ""),
        2.9 if some else 2.4, names=[what, "", us_line(ctx, "Net profit") if some else ""], style="steps")


def quarters(ctx: Ctx, labels: list[str], what: str) -> Block | None:
    """The web page's own chart says whose profit it is (statements.whose): a sentence is said once a section."""
    n = half_years.word(ctx.model.quarterly.months)
    rows = [{"label": q, "top": cell(ctx, f"q:sales@{q}"), "mid": change(ctx, f"q:sales_yoy@{q}"), "low": row(ctx, f"q:profit@{q}")} for q in labels]
    some = any(r["low"] for r in rows)
    lost = any((raw(ctx, f"q:profit@{q}") or 0) < 0 for q in labels)
    return draw("ground", "drawn_quarters", rows, (f"A column is a {n}'s {what.lower()}, by its last month" + (
        f"; the line under it is its change on the same {n} a year before" if any(r["mid"] for r in rows) else "") + "." + (
        f" Below, the {n}'s net profit on a scale of its own" + ("; a loss hangs below the line, in orange." if lost else ".") if some else "")),
        3.4, names=[what, "On a year before", us_line(ctx, "Net profit") if some else ""], style="columns")


def net_worth(ctx: Ctx, labels: list[str]) -> Block | None:
    """A lender's or an insurer's capital: its net worth as a stair, the year's profit under it."""
    rows = [{"label": y, "top": cell(ctx, f"st:net_worth@{y}"), "mid": None, "low": None} for y in labels if (raw(ctx, f"st:net_worth@{y}") or 0) > 0]
    return draw("ground", "drawn_capital", rows, "A step is a year's net worth: the shareholders' money in the business, as filed.", 2.4,
                names=[us_line(ctx, "Net worth"), "", ""], style="steps") if len(rows) >= 2 else None


# ---------- margins and returns ----------
def margins(ctx: Ctx, want: list[tuple[str, str]]) -> Block | None:
    """A row a measure: the company's mark, the middle one of its peers' where three or more have it, and the measure's years."""
    rows, seen = [], []
    for name, prefix in want:
        rid = prefix.split(":", 1)[1]
        own = f"{prefix}@{ctx.Y}" if usable(ctx, f"{prefix}@{ctx.Y}") else f"co:{ctx.sym}:{rid}"          # the year's own, the figure the page's title states
        if not usable(ctx, own):
            continue
        ys = [y for y in ctx.years[-10:] if usable(ctx, f"{prefix}@{y}")]
        best = max(ys, key=lambda y: (raw(ctx, f"{prefix}@{y}"), y)) if len(ys) >= BEST_FROM else ""
        rows.append({"name": us_line(ctx, name), "own": cell(ctx, own), "peer": row(ctx, f"co:peers:{rid}"), "series": [raw(ctx, f"{prefix}@{y}") for y in ys],
                     "best": cell(ctx, f"{prefix}@{best}") if best else None, "best_on": best})
        seen += ys
    if not rows:
        return None
    from ..narrative.headlines import short_name
    peers = any(r["peer"] for r in rows)
    ys = [y for y in ctx.years if y in seen]
    return draw("tracks", "drawn_margins", rows, ("A row is a measure, on a scale of its own: the filled mark is the company, the ring the middle one of its peers" if peers else
                                                  "A row is a measure, on a scale of its own, from nil to the best of its years") + "; the small line is the company's own years.",
                0.72 * len(rows) + 0.4, who=short_name(ctx.model, ctx.sym), peer="The middle one of its peers", span=f"{ys[0]} to {ys[-1]}" if len(ys) >= 2 else "")


# ---------- a year's cash ----------
def cash(ctx: Ctx) -> Block | None:
    from . import year_cash
    Y = next((y for y in reversed(ctx.years) if usable(ctx, f"st:cfo@{y}")), "")
    ps = year_cash.parts(ctx.model, Y) if Y else []
    if not ps:
        return None
    rows = [{"side": p["side"], "key": p["key"], "name": p["name"], "text": p["text"], "cell": cell(ctx, p["ref"])} for p in ps]
    made = any(p["ref"].startswith("yc:earned") for p in ps)        # no cash spent is stored: how the profit became the cash
    return draw("cash_flow", "drawn_cash", rows, "A band is as thick as the money it carries: on the left what the year's cash was made of, on the right what came of it." if made else
                "A band is as thick as the cash it carries: on the left where the year's cash came from, on the right where it went.",
                2.7, total=cell(ctx, f"yc:in@{Y}"), count="Profit into cash" if made else "Cash that came in", under=f"in the year to {Y}")


# ---------- working capital ----------
DAYS = {"receivable_days": ("Customers pay after", "what it is owed, in days of sales", ""),
        "inventory_days": ("Stock is held for", "what it holds to sell, in days", ""),
        "payable_days": ("Suppliers are paid after", "what it owes them, in days", ""),
        "ccc": ("Its own money is tied up for", "the cash conversion cycle", "Cash comes in before it goes out, by")}


def days(ctx: Ctx) -> Block | None:
    lab, rows = ctx.years[-10:], []
    for k, (name, words, early) in DAYS.items():
        ys = [y for y in lab if usable(ctx, f"st:{k}@{y}")]
        if not ys or ys[-1] != ctx.Y:
            continue
        v = raw(ctx, f"st:{k}@{ys[-1]}")
        rows.append({"name": early if v < 0 and early else name, "text": words, "cell": cell(ctx, f"st:{k}@{ys[-1]}"), "was": cell(ctx, f"st:{k}@{ys[0]}") if len(ys) >= 2 else None,
                     "was_on": ys[0] if len(ys) >= 2 else "", "series": [{"label": y, "cell": cell(ctx, f"st:{k}@{y}")} for y in ys]})
    both = [r for r in rows if r["name"] in (DAYS["receivable_days"][0], DAYS["ccc"][0])]
    if len(rows) == 2 == len(both) and [p["cell"]["value"] for p in both[0]["series"]] == [p["cell"]["value"] for p in both[1]["series"]]:
        # no stock and no supplier days are filed: what customers owe is the whole cycle, the same days drawn once
        rows = [{**both[1], "name": both[0]["name"], "text": "what it is owed, in days of sales: with no stock or supplier days filed, its whole cash conversion cycle"}]
    if not rows:
        return None
    return draw("day_squares", "drawn_days", rows, f"A square is a day, in the year to {ctx.Y}" + ("; a hollow one is a day cash comes in ahead of the bills" if any(
        (raw_ or 0) < 0 for raw_ in (r["cell"].get("value") for r in rows)) else "") + ". At the right, the same measure in each year.",
        max(2.4, 1.15 * len(rows)))


# ---------- the balance sheet ----------
FLOORS = {"net_worth": "the shareholders' own money", "borrowings": "owed to lenders", "other_liabilities": "owed to suppliers, customers and others",
          "fixed_assets": "land, buildings, machines and equipment", "cwip": "still being built", "investments": "shares, funds and deposits held",
          "other_assets": "cash, stock, dues and the rest"}


def balance(ctx: Ctx, funding, uses) -> Block | None:
    """What it owns beside who paid for it, where the year has both sides; losses past the owners' money stand on what it owns."""
    Y, rows = ctx.Y, []
    for side, kind, parts in (("own", "uses", uses), ("paid", "fund", funding)):
        for name, k in parts:
            ref = f"{kind}:{Y}@{k}"
            v = raw(ctx, ref) if usable(ctx, ref) else None
            if not v:
                continue
            if v < 0:
                if k == "net_worth":
                    rows.append({"side": "own", "key": "short", "name": "Owed past all it owns", "text": "losses have used up the shareholders' money", "cell": cell(ctx, ref + "#size")})
                continue
            rows.append({"side": side, "key": k, "name": us_line(ctx, name), "text": FLOORS[k], "cell": cell(ctx, ref)})
    own, paid = (sum(float(r["cell"]["value"]) for r in rows if r["side"] == s) for s in ("own", "paid"))
    if not own or not paid:                # ov r1 (Bon Natural Life: one tower and an empty half): one side alone is the bar across the page
        return None
    level = own and paid and abs(own - paid) <= LEVEL * max(own, paid)
    return draw("towers", "drawn_balance", rows, f"A floor is as tall as its amount in {Y}: what the company owns, and whose money paid for it.", 3.0,
                foot="" if level else "Only the parts stored are drawn, so the two sides do not reach one height.")


# ---------- the seasons ----------
def seasons(ctx: Ctx, spans: list[tuple[str, str, int]], what: str) -> Block | None:
    """spans: a fiscal quarter a tuple (its id, "April to June", its first month, nil for January): the slices run in the calendar's order."""
    qs = [{"label": f"{words} ({q})", "value": raw(ctx, f"season:{q}"), "cell": cell(ctx, f"season:{q}")} for q, words, _m in sorted(spans, key=lambda s: s[2])]
    return S.visual("year_dial", "drawn_seasons", "", {"quarters": qs, "level": {"value": 25.0},
                                                       "foot": "The dashed ring is a year whose four quarters are level."},
                    f"A slice is a quarter, as large as its share of the year's {what}, on average over the whole years stored; the busiest is in orange.", min_h=3.6)


# ---------- who owns it ----------
def holders(ctx: Ctx, quarters: list[str], cats: list[tuple[str, str]]) -> Block | None:
    """A hundred shares by class of holder, each with its first quarter drawn and the quarters between."""
    Q, Q0 = quarters[-1], quarters[0]
    rows = []
    for name, k in cats:
        ref = f"hold:{Q}@{k}"
        if not usable(ctx, ref) or (raw(ctx, ref) or 0) <= 0:
            continue
        # (to the tenth it prints: the Government's 0.1% at every quarter climbed from the foot of its line to the top, Hindustan Unilever)
        line = [round(float(raw(ctx, f"hold:{q}@{k}")), 1) for q in quarters if usable(ctx, f"hold:{q}@{k}")]
        first = f"hold:{Q0}@{k}"
        rows.append({"name": name, "cell": cell(ctx, ref), "was": row(ctx, first) if Q0 != Q else None, "was_on": Q0, "series": line})
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: -float(r["cell"]["value"]))
    if Q0 != Q:                               # in orange, the holders whose share moved the most
        moved = [abs(r["series"][-1] - r["series"][0]) if r["was"] else 0.0 for r in rows]
        if max(moved) >= MOVED_PTS:
            rows[moved.index(max(moved))]["hot"] = True
    return draw("hundred_shares", "drawn_owners", rows, f"The company as a hundred shares, coloured by who held them in {Q}" + (
        f"; beside each, its share in {Q0} and the quarters between" + ("; in orange, the share that moved the most." if any(r.get("hot") for r in rows) else ".") if Q0 != Q else "."), 3.6)


def named(ctx: Ctx, idx: list[int]) -> Block | None:
    """A hundred shares by the holders named in the filings, everyone else in the pale squares."""
    idx = idx[:HOLDERS_MOST]
    if not idx or idx != list(range(len(idx))) or not usable(ctx, f"ownrest:{len(idx)}"):
        return None
    rows = [{"name": quoted(ctx.model.ownership.named[i].holder, "holder"), "cell": cell(ctx, f"named:pct@{i}"), "text": ""} for i in idx if (raw(ctx, f"named:pct@{i}") or 0) > 0]
    rows.append({"name": "Everyone else", "cell": cell(ctx, f"ownrest:{len(idx)}"), "rest": True, "text": ""})
    return draw("hundred_shares", "drawn_owners", rows, "The company as a hundred shares, coloured by the holders its filings name, each by its latest filing.", 3.4)


# ---------- what the filings show ----------
def _behind(ctx: Ctx, c: dict, labels: list[str]) -> list[str]:
    from .sections.base import years_behind
    rid = str(c.get("ref") or "").split("#")[0].rsplit(":", 1)[-1]
    return years_behind(ctx, rid) if "_cagr_" in rid else labels[-6:]


def findings(ctx: Ctx, items: list[dict]) -> Block | None:
    """Each finding as a card: its sentence, its figure large, and the figure's own picture (the years behind a growth, a share as a hundred seats)."""
    lined = {"growth": ("st:sales", ctx.years), "profit": ("st:profit", ctx.years), "quarter": ("q:sales", [q.label for q in ctx.model.quarterly.quarters])}
    cards = []
    for i in items:
        lead_ = next((s for s in i["text"] if s.get("ref")), None)
        if lead_ is None:
            return None
        c = lead_.get("lead") or {k: v for k, v in lead_.items() if k != "lead"}
        prefix, labels = lined.get(i["key"], ("", []))
        cards.append({"name": i["text"], "cell": c, "share": i["key"] in ("margin", "returns", "holding"), "times": i["key"] == "debt",
                      **({"of": "Profit", "set": "Cash"} if i["key"] == "cash" and "%" in str(c.get("text") or "") else {}),
                      "series": [{"label": y, "cell": cell(ctx, f"{prefix}@{y}")} for y in _behind(ctx, c, labels) if usable(ctx, f"{prefix}@{y}")] if prefix else [], **({"all_years": True} if i["key"] in ("growth", "profit") else {})})
    return draw("seats", "drawn_findings", cards, "Each card is a filed figure; a share is drawn as a hundred seats, a growth as the years behind it.", 3.4)


# ---------- the segments ----------
def parts(ctx: Ctx, items: list[dict], of: str, when: str) -> Block | None:
    import re
    rows = [{"name": i["name"], "cell": i["cell"], "rest": bool(re.match(r"(?:other|others|unallocated|not mapped)\b", str(i["name"]), re.I))} for i in items]
    return draw("parts_map", "drawn_parts", rows, f"A tile is as large as the segment's part of {of}, {when}.", 2.6) if len(rows) >= 2 else None


# ---------- filings ----------
def filings(items: list[dict], filed_with: str = "the exchange") -> Block | None:
    rows = [{"on": i["on"], "date": i["date"], "name": i["name"], "text": i["kind"], "key": i.get("key", "")} for i in items if i.get("on")]
    if not rows:
        return None
    return draw("dated_line", "drawn_events", rows, f"Each mark is a filing with {filed_with} on its day, oldest at the left" + (
        "; results in orange." if any(r["key"] == "results" for r in rows) else "."), 3.0)


# ---------- the industry's own measures ----------
def seats(ctx: Ctx, bid: str, cards: list[dict], min_h: float, how: str = "") -> Block | None:
    return draw("seats", bid, cards, how or ("A share is drawn as a hundred seats, that many of them filled" + (
        "; any other measure as its figure, with its periods where more than one is held." if any(not c.get("share") for c in cards) else ".")), min_h) if cards else None
