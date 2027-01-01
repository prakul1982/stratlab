"""E: a company deck page's action title (company plan section 4: "the finding, in one sentence with its figure") as spans.

A title is written as a list of parts, each a piece of fixed words (str) or a slot (`Ref(id)`): `spans(model, parts)` gives the spans,
every number a span naming its id (theme docs/spec cells, so C1 reproduces it), or None when a slot has no plain value (the caller then
tries its next wording, `first`). The fixed words carry no digit (numbers are slots; a year is a period label) and none of the plan's
banned words (gates/advice.BANNED; tests hold every template here to it). Nothing here computes a number."""
from __future__ import annotations

from dataclasses import dataclass

from ... import half_years
from ..docs import refs as R
from ..model import ratios as RATIOS


@dataclass(frozen=True)
class Ref:
    id: str


@dataclass(frozen=True)
class Name:
    """The company's (or a peer's) short printed name, a name cell (its digits are part of it, never a figure)."""
    symbol: str


@dataclass(frozen=True)
class Quote:
    """Another's words in a title as they are (a segment's name as the company reports it): a quoted span, never read for a figure."""
    text: str


@dataclass(frozen=True)
class Count:
    """A count's slot and the words after it, `one` when the count is one and `many` otherwise (cfix191, the live MARUTI deck's "1 changes
    of its officers filed"): "1 change of its officers filed", "3 changes of its officers filed" (gates/reading W5)."""
    id: str
    one: str
    many: str


@dataclass(frozen=True)
class Grew:
    """R211 (the live DE and XOM decks: "Sales grew −8.0% a year"): `noun` and its growth in words: "Sales grew +6.0%", and for a fall "Sales
    fell 8.0%" (refs.SIZE: the same figure as its size; the signed figure goes with it for the card that leads with it)."""
    noun: str
    id: str


@dataclass(frozen=True)
class Made:
    """rel247 (the live IndiGo deck: "Interglobe Aviation earned −₹2,394 cr", "against net profit of −₹2,394 cr"): the words before a profit and the
    profit, or, for a loss, the words that say it is one and its size ("lost ₹2,394 cr"): `gain` and `loss` are those words."""
    gain: str
    id: str
    loss: str


def lost(model, ref: str) -> bool:
    """Whether a profit prints below nil."""
    return R.usable(model, ref) and str(R.display(model, ref)).startswith("−")


def falls(model, ref: str) -> bool:
    """Whether a growth prints below nil."""
    v = R.value(model, ref)
    return isinstance(v, (int, float)) and round(float(v), 1) < 0


def cell(model, ref: str) -> dict:
    from ...theme_engine.docs import spec as S
    return S.ref_cell(model, ref, R)


def short_name(model, sym: str) -> str:
    from ...theme_engine.narrative.text import short_name as sn
    if sym == model.header.symbol:
        return sn(model.header.name or sym)
    p = R.peer(model, sym)
    return sn(p.name) if p and p.name else sym


def spans(model, parts) -> list[dict] | None:
    out: list[dict] = []
    for p in parts:
        if isinstance(p, Ref):
            if not R.usable(model, p.id):
                return None
            out.append(cell(model, p.id))
        elif isinstance(p, Grew):
            if not R.usable(model, p.id):
                return None
            down = falls(model, p.id)
            v = R.value(model, p.id)
            # ov r1 (B.C. Power: "Net profit grew 0.0% a year over three years"): a growth that prints as nil is no growth
            level = isinstance(v, (int, float)) and round(float(v), 1) == 0
            out.append({"text": f"{p.noun} stayed level, " if level else f"{p.noun} {'fell' if down else 'grew'} "})
            out.append({**cell(model, p.id + R.SIZE), "lead": cell(model, p.id)} if down else cell(model, p.id))
        elif isinstance(p, Made):
            if not R.usable(model, p.id):
                return None
            down = lost(model, p.id)
            t = p.loss if down else p.gain
            if out and set(out[-1]) == {"text"}:
                out[-1] = {"text": out[-1]["text"] + t}
            else:
                out.append({"text": t})
            out.append({**cell(model, p.id + R.SIZE), "lead": cell(model, p.id)} if down else cell(model, p.id))
        elif isinstance(p, Count):
            if not R.usable(model, p.id):
                return None
            out.append(cell(model, p.id))
            out.append({"text": p.one if R.value(model, p.id) == 1 else p.many})
        elif isinstance(p, Name):
            out.append({"text": short_name(model, p.symbol), "name": p.symbol})
        elif isinstance(p, Quote):
            if not p.text:
                return None
            out.append({"text": p.text, "outlet": "company"})
        elif p:
            if out and set(out[-1]) == {"text"}:
                out[-1] = {"text": out[-1]["text"] + str(p)}
            else:
                out.append({"text": str(p)})
    if out and set(out[0]) == {"text"}:
        out[0] = {"text": out[0]["text"][:1].upper() + out[0]["text"][1:]}
    return out or None


def first(model, *wordings) -> list[dict] | None:
    """The first wording whose every slot has a plain value."""
    for w in wordings:
        if w is None:
            continue
        got = spans(model, unmoved(model, revenue_words(model, w)))
        if got:
            return got
    return None


def unmoved(model, parts):
    """ov252 ("EBITDA margin was −64.1% in Dec 2025, from −64.1% in Dec 2024"): a figure that prints as it did then is said to be the same as then."""
    refs = [i for i, p in enumerate(parts) if isinstance(p, Ref)]
    for i in refs[1:]:
        was = parts[i - 1]
        if (isinstance(was, str) and was.endswith(", from ") and parts[i + 1:i + 2] == [" in "] and R.usable(model, parts[i].id)
                and (now := next((parts[j] for j in reversed(refs) if j < i), None)) and R.usable(model, now.id)
                and R.display(model, now.id) == R.display(model, parts[i].id)):
            return [*parts[:i - 1], was[:-len(", from ")] + ", the same as in ", *parts[i + 2:]]
    return parts


def joined(sp: list[dict] | None) -> str:
    return "".join(str(s.get("text") or "") for s in sp or [])


LENDING = frozenset({"banks", "nbfc", "mortgage_reits", "insurance", "life_insurance", "mortgage_insurance"})


def revenue_words(model, parts):
    """A lender's or an insurer's top line is its revenue, never its "sales" (cdeck2b): the same wording with the word changed."""
    if (model.header.family or model.lens.family) not in LENDING:
        return parts
    out, said = [], False
    for p in parts:
        if isinstance(p, str):
            # cfix191 (the golden HDFC Bank deck: "Revenue in the Sep 2026 quarter were"): the verb of "Sales ... were" follows the noun
            if said or p.startswith("Sales"):
                said = True
                p = p.replace(" were ", " was ")
            p = p.replace("Sales", "Revenue").replace(" sales", " revenue")
        elif isinstance(p, Grew) and p.noun == "Sales":
            p = Grew("Revenue", p.id)
        out.append(p)
    return out


def plain(text: str) -> list[dict]:
    """A title of words alone (D5 reads it as stating no finding: used only where the page has no figure to lead with)."""
    return [{"text": text}]


# ---------- the wordings each page tries, in order (parts lists; Y the latest year's label, Q the latest quarter's) ----------
def _outside(model, Y: str) -> str:
    from ..docs import per100
    return per100.outside(model, Y)


def cover(model, sym: str, Y: str) -> list[dict] | None:
    out = _outside(model, Y)
    return first(model,
                 # ov r1 (Vodafone Idea): a profit its other income made is never said as earned on its sales
                 [Name(sym), " had sales of ", Ref(f"st:sales@{Y}"), " in the year to ", Y, "; its profit before tax of ", Ref(f"st:pbt@{Y}"),
                  " came from other income and one-offs of ", Ref(f"st:other_income@{Y}")] if out == "other_income" else None,
                 [Name(sym), " had sales of ", Ref(f"st:sales@{Y}"), " in the year to ", Y, "; ", Ref(f"st:other_income@{Y}"), " of its profit before tax of ",
                  Ref(f"st:pbt@{Y}"), " came from other income and one-offs"] if out == "other_most" else None,
                 [Name(sym), " had sales of ", Ref(f"st:sales@{Y}"), " in the year to ", Y, "; its net profit of ", Ref(f"st:profit@{Y}"),
                  " is not from its operations alone"] if out else None,
                 [Name(sym), Made(" earned ", f"st:profit@{Y}", " lost "), " on sales of ", Ref(f"st:sales@{Y}"), " in the year to ", Y],
                 # ov r1 (WeShop: "had sales of $0.5 m", its operating loss of $79 m only in the appendix): no net profit stored, so what its operations made
                 [Name(sym), Made(" earned ", f"st:ebitda@{Y}", " lost "), " before interest, tax and depreciation on sales of ", Ref(f"st:sales@{Y}"),
                  " in the year to ", Y],
                 [Name(sym), " had sales of ", Ref(f"st:sales@{Y}"), " in the year to ", Y],
                 [Name(sym), " is valued at ", Ref(f"co:{sym}:cap"), " at the close of ", Ref("header:prices_as_of")],
                 [Name(sym), Made(" earned ", f"st:profit@{Y}", " lost "), " in the year to ", Y])          # (AquaBounty: no sales and no close stored)


def growth(model, sym: str, Y: str) -> list[dict] | None:
    return first(model,
                 [Grew("Sales", f"co:{sym}:sales_cagr_10y"), " a year over ten years, to ", Ref(f"st:sales@{Y}"), " in ", Y],
                 [Grew("Sales", f"co:{sym}:sales_cagr_5y"), " a year over five years, to ", Ref(f"st:sales@{Y}"), " in ", Y],
                 [Grew("Sales", f"co:{sym}:sales_cagr_3y"), " a year over three years, to ", Ref(f"st:sales@{Y}"), " in ", Y],
                 ["Sales were ", Ref(f"st:sales@{Y}"), " in the year to ", Y, Made(" and net profit ", f"st:profit@{Y}", " and the net loss ")],
                 [Made("Net profit was ", f"st:profit@{Y}", "The net loss was "), " in the year to ", Y])


def margins(model, sym: str, Y: str, lender: bool) -> list[dict] | None:
    if lender:
        return first(model,
                     ["Return on equity was ", Ref(f"rs:roe@{Y}"), " in ", Y, ", on a net margin of ", Ref(f"rs:net_margin@{Y}")],
                     ["Return on equity was ", Ref(f"rs:roe@{Y}"), " in the year to ", Y])
    return first(model,
                 ["The EBITDA margin was ", Ref(f"rs:ebitda_margin@{Y}"), " in ", Y, " and return on capital employed ", Ref(f"rs:roce@{Y}")],
                 ["The EBITDA margin was ", Ref(f"rs:ebitda_margin@{Y}"), " in the year to ", Y],
                 ["Return on equity was ", Ref(f"rs:roe@{Y}"), " in the year to ", Y],
                 # ov r1 (GCT Semiconductor: "Margins and returns" over lines that end a year before the page's own): the year the figures are of, and that the newest has none
                 *([words, Ref(f"rs:{k}@{was}"), " in ", was, f"; the figures of {Y} give none that can be read"]
                   for k, words in (("ebitda_margin", "The EBITDA margin was "), ("net_margin", "The net margin was "), ("roe", "Return on equity was ")) for was in _year_before(model, Y)))


def _year_before(model, Y: str) -> list[str]:
    ys = [y.label for y in model.statements.years]
    return ys[ys.index(Y) - 1:ys.index(Y)] if Y in ys else []


def _below(model, ref: str) -> bool:
    from ..docs import refs as R
    v = R.value(model, ref)
    return v is not None and v < 0


def cash(model, sym: str, Y: str, Y0: str | None = None, drawn: bool = True) -> list[dict] | None:
    """fix200 (the MSFT deck: "Cash from operations was 131.0% of net profit over five years" over a chart whose latest point read 136.8%:
    the title said the five years added up, the chart a point a year): the title states the chart's own figures, the latest year's point
    and, where the chart starts in an earlier year `Y0`, its first point; the years added up are the cover's finding and the flags'
    (gates/reading W7 holds a title to its chart). With no chart of the ratio (`drawn` False: years of losses) or no point for the year, the
    year's cash and profit, as the table prints."""
    # cdeck2b: "1.1x net profit" as a multiple, "156.1% of net profit" as the percentage model/ratios.py keeps
    fv = next((v for v in reversed(model.ratios.series.get("cfo_to_profit") or []) if v is not None), None)
    of = " of net profit" if fv is not None and fv.unit == "%" else " net profit"
    # ov r1 (Gensol: "Cash from operations was -184.9% of net profit in Mar 2024, from -900.0% in Mar 2020"): cash below nil is no share of a profit
    now, then = (y and not _below(model, f"rs:cfo_to_profit@{y}") for y in (Y, Y0))
    return first(model,
                 ["Cash from operations was ", Ref(f"rs:cfo_to_profit@{Y}"), of + " in ", Y, ", from ", Ref(f"rs:cfo_to_profit@{Y0}"),
                  " in ", Y0] if drawn and Y0 != Y and now and then else None,
                 ["Cash from operations was ", Ref(f"rs:cfo_to_profit@{Y}"), of + " in the year to ", Y] if drawn and now else None,
                 ["Cash from operations was ", Ref(f"st:cfo@{Y}"), " in ", Y, Made(" against net profit of ", f"st:profit@{Y}", " against a net loss of ")])


def working_capital(model, sym: str, Y: str, Y0: str) -> list[dict] | None:
    return first(model,
                 ["The cash conversion cycle was ", Ref(f"st:ccc@{Y}"), " days in ", Y, ", from ", Ref(f"st:ccc@{Y0}"), " in ", Y0],
                 ["Receivable days were ", Ref(f"st:receivable_days@{Y}"), " in ", Y, ", from ", Ref(f"st:receivable_days@{Y0}"), " in ", Y0],
                 ["Receivable days were ", Ref(f"st:receivable_days@{Y}"), " in the year to ", Y])


def balance(model, sym: str, Y: str) -> list[dict] | None:
    us = model.header.region == "US"
    return first(model,
                 ["Debt was " if us else "Borrowings were ", Ref(f"st:borrowings@{Y}"), " against shareholders' equity of " if us else " against net worth of ",
                  Ref(f"st:net_worth@{Y}"), " in ", Y],
                 ["Shareholders' equity was " if us else "Net worth was ", Ref(f"st:net_worth@{Y}"), " at the end of ", Y])


def quarter_change(model, when: list, Q: str) -> list[list]:
    """The newest quarter's sales with their change on a year before; where the change is n.m. (ov r35, Avidbank: "+60,640.0%", from $0.05 m), with
    the amount of that quarter."""
    was = RATIOS.year_before(R.quarter(model, Q), model.quarterly.quarters)
    now = [*when, Ref(f"q:sales@{Q}"), ", "]
    return [[*now, Ref(f"q:sales_yoy@{Q}"), " on a year before"], *([[*now, "against ", Ref(f"q:sales@{was.label}"), " a year before"]] if was else [])]


def quarters(model, sym: str, Q: str) -> list[dict] | None:
    when = ["Sales in ", half_years.the(model.quarterly.months, Q), " were "]
    return first(model, *quarter_change(model, when, Q),
                 [*when, Ref(f"q:sales@{Q}"), Made(" and net profit ", f"q:profit@{Q}", " and the net loss ")])


def peers(model, sym: str, basis: str, metric_label: str, measures: list[tuple[str, str]] | None = None) -> list[dict] | None:
    """The peers page's finding: the company's multiple against the peers' median, dated by the close. cfix193 (the live GENSOL deck, a
    company with no multiple of its own at the close: the page fell back to its title, "Peers and valuation", D5, and printed the peers'
    market values and multiples with no date, S4): with no multiple of its own, its market value at the dated close and one of its
    `measures` (key, words) against the peers' median, else its market value at the dated close alone. Every wording carries the close."""
    dated = [" at the close of ", Ref("header:prices_as_of")]
    valued = [Name(sym), " is valued at ", Ref(f"co:{sym}:cap"), *dated]
    return first(model,
                 [Name(sym), " is valued at ", Ref(f"co:{sym}:{basis}"), " " + metric_label + " against a peer median of ",
                  Ref(f"co:peers:{basis}"), *dated],
                 # us211: too few of the peers have the multiple: one of its returns or margins against their median beside it
                 *([Name(sym), " is valued at ", Ref(f"co:{sym}:{basis}"), " " + metric_label, *dated, "; its " + words + " was ", Ref(f"co:{sym}:{k}"),
                    ", against a peer median of ", Ref(f"co:peers:{k}")] for k, words in (measures or [])),
                 [Name(sym), " is valued at ", Ref(f"co:{sym}:{basis}"), " " + metric_label, *dated, "; its peers are compared below"],
                 *([*valued, "; its " + words + " was ", Ref(f"co:{sym}:{k}"), ", against a peer median of ", Ref(f"co:peers:{k}")]
                   for k, words in (measures or [])),
                 [*valued, "; its peers are compared below"],
                 # ov252 (HUDCO, ADTRAN: no close stored, and the page fell back to its title): a measure of the filings, which needs no close; with none
                 # of its own, the peers' median
                 *(["Its " + words + " was ", Ref(f"co:{sym}:{k}"), ", against a peer median of ", Ref(f"co:peers:{k}")] for k, words in (measures or [])),
                 *(["The median " + words + " of its peers was ", Ref(f"co:peers:{k}")] for k, words in (measures or [])))


def ownership(model, sym: str, Q: str, Q0: str | None, moved: set | None = None) -> list[dict] | None:
    """ui197: `Q0` is the first quarter the page's chart draws, so the headline's change is the one the chart shows; a company with no
    promoter (a widely held bank) says its foreign investors' share against that quarter too (HDFCBANK: 39.4% in Sep 2026, against 49.2% in
    Dec 2024, the page's clearest change, was "Foreign investors held 39.4% of the shares in Sep 2026"). `moved`: the holders whose share
    moved by a tenth of a point or more over the chart; one that did not is said without "against" (TCS: never "71.8%, against 71.8%")."""
    moved = moved or set()
    return first(model,
                 ["Promoters held ", Ref(f"hold:{Q}@promoter"), " of the shares in ", Q, ", against ", Ref(f"hold:{Q0}@promoter"), " in ", Q0]
                 if Q0 and "promoter" in moved else None,
                 ["Promoters held ", Ref(f"hold:{Q}@promoter"), " of the shares in ", Q],
                 ["Foreign investors held ", Ref(f"hold:{Q}@fii"), " of the shares in ", Q, ", against ", Ref(f"hold:{Q0}@fii"), " in ", Q0]
                 if Q0 and "fii" in moved else None,
                 ["Foreign investors held ", Ref(f"hold:{Q}@fii"), " of the shares in ", Q])


def events(model, sym: str) -> list[dict] | None:
    # cdeck2b: the filings stored may reach back three years (builder A's look-back), so the count is not said to be a year's
    return first(model,
                 [Count("model:events", " filing classified", " filings classified"), ", the latest on ", Ref("event:0:date"),
                  "; the next results are due on ", Ref("header:next_results")],
                 [Count("model:events", " filing classified", " filings classified"), ", the latest on ", Ref("event:0:date")],
                 ["The next results are due on ", Ref("header:next_results")])


def method(model, sym: str) -> list[dict] | None:
    return first(model,
                 ["Built from ", Count("model:years", " year", " years"), " of filed figures to ", Ref("header:figures_as_of"),
                  " and closes of ", Ref("header:prices_as_of")],
                 ["Built from ", Count("model:years", " year", " years"), " of filed figures to ", Ref("header:figures_as_of")])


def _above(model, Y: str, what: str, other: str) -> list:
    """Net profit set above another line of the year. ov r1 (Amj Land: "Net profit of ₹15 cr is above the operating profit (EBITDA) of ₹15 cr"): two amounts
    that print the same are said once."""
    net = f"st:profit@{Y}"
    same = R.display(model, net) == R.display(model, other)
    return ["Net profit of ", Ref(net), " in ", Y, f" is above {what}", *([] if same else [" of ", Ref(other)])]


def business(model, sym: str, Y: str) -> list[dict] | None:
    cost, sales = Ref(f"st:expenses@{Y}"), Ref(f"st:sales@{Y}")
    c, s = (R.value(model, x.id) if R.usable(model, x.id) else None for x in (cost, sales))
    # ov252 (Ceribell: "Operating costs took $146 m of the $89 m of sales"): costs above the sales are no part of them
    # ov r1 (Bon Natural Life: "Operating costs were $19 m, more than the $19 m of sales"): two amounts that print the same are said once
    same = c is not None and s is not None and R.display(model, cost.id) == R.display(model, sales.id)
    costs = (["Operating costs took " + ("more than all" if c > s else "all" if c == s else "nearly all") + " of the ", sales, " of sales in ", Y] if same else
             ["Operating costs were ", cost, ", more than the ", sales, " of sales in ", Y] if c is not None and s is not None and c > s else
             ["Operating costs took ", cost, " of the ", sales, " of sales in ", Y])
    out = _outside(model, Y)
    return first(model,
                 # ov r1: "Of ₹44,873 cr of sales, ₹34,548 cr was left before tax", with ₹59,292 cr of other income and one-offs in it
                 ["Profit before tax of ", Ref(f"st:pbt@{Y}"), " in ", Y, " came from other income and one-offs of ", Ref(f"st:other_income@{Y}"),
                  ", on sales of ", Ref(f"st:sales@{Y}")] if out == "other_income" else None,
                 ["Of the profit before tax of ", Ref(f"st:pbt@{Y}"), " in ", Y, ", ", Ref(f"st:other_income@{Y}"),
                  " came from other income and one-offs"] if out == "other_most" else None,
                 _above(model, Y, "the operating profit (EBITDA)", f"st:ebitda@{Y}") if out == "ebitda" and not lost(model, f"st:ebitda@{Y}") else None,
                 _above(model, Y, "the profit before tax", f"st:pbt@{Y}") if out == "after_tax" and not lost(model, f"st:pbt@{Y}") else None,
                 _above(model, Y, "the year's sales", f"st:sales@{Y}") if out == "sales" else None,
                 [*costs,
                  Made(", and profit before tax was ", f"st:pbt@{Y}", ", and the loss before tax was ")],
                 ["On ", Ref(f"st:sales@{Y}"), " of sales in ", Y, Made("", f"st:pbt@{Y}", " the loss before tax was ")] if lost(model, f"st:pbt@{Y}") else
                 ["Of ", Ref(f"st:sales@{Y}"), " of sales in ", Y, ", ", Ref(f"st:pbt@{Y}"), " was left before tax"],
                 # us211: a US account (figures/us_account): its costs against its sales, and what was left
                 [*costs,
                  Made(", and net profit was ", f"st:profit@{Y}", ", and the net loss was ")],
                 # cdeck2b: a company whose profit before tax is not stored line by line (a US filer's page)
                 None if lost(model, f"st:ebitda@{Y}") else
                 ["Of ", Ref(f"st:sales@{Y}"), " of sales in ", Y, ", ", Ref(f"st:ebitda@{Y}"), " was operating profit before depreciation of ",
                  Ref(f"st:dep@{Y}")],
                 [Made("Operating profit (EBITDA) was ", f"st:ebitda@{Y}", "The operating loss (EBITDA) was "), " in ", Y, ", on sales of ", Ref(f"st:sales@{Y}")],
                 # deep206deck: a filer whose account is stored as its top line and net profit alone (a US bank's page) still has a finding
                 [Made("Net profit was ", f"rs:net_margin@{Y}", "The net loss was "), " of the year's sales in ", Y],
                 # ov252 (Coherus: a profit of four times the sales, its margin n.m., and the page had its topic for a title): the two amounts
                 [Made("Net profit was ", f"st:profit@{Y}", "The net loss was "), " in ", Y, ", on sales of ", Ref(f"st:sales@{Y}")])


def coins(model, sym: str, Y: str, fin: bool = False) -> list[dict] | None:
    """deck241: what the company keeps of a hundred of its sales (docs/per100)."""
    # a lender's or an insurer's top line is what it earns, not what it bills
    return first(model, ["Of every ", Ref(f"per100:all@{Y}"), *([" of revenue, ", Name(sym)] if fin else [" ", Name(sym), " bills, it"]), " keeps ",
                         Ref(f"per100:profit@{Y}")])


def spent(model, sym: str, Y: str, fin: bool = False) -> list[dict] | None:
    """rel247: a loss year's coins: what the company spends for each hundred of its sales (docs/per100.spent), or,
    where most of the loss is outside its running costs, what it loses."""
    from ..docs import per100
    if per100.lost_outside(model, Y):
        return first(model, ["For every ", Ref(f"per100:all@{Y}"), " ", Name(sym), " bills, it loses ", Ref(f"per100:short@{Y}")])
    return first(model, ["For every ", Ref(f"per100:all@{Y}"), " of revenue, " if fin else " ", Name(sym), *([" spends "] if fin else [" bills, it spends "]),
                         Ref(f"per100:spent@{Y}")])


def margin_years(model, groups: list[dict]) -> list[dict] | None:
    """rel247: the page of the margins' years, behind the one that sets the latest year's beside the peers': the net margin's first year and last (the
    first measure's, with no net margin)."""
    g = next((g for g in groups if g["key"] == "rs:net_margin"), groups[0])
    a, b = g["points"][0], g["points"][-1]
    name = "The net margin" if g["key"] == "rs:net_margin" else "The " + g["name"] if g["name"].endswith("margin") and g["name"][1:2].isupper() else g["name"]
    return first(model, [name + " was ", Ref(f"{g['key']}@{b['label']}"), " in ", b["label"], ", from ", Ref(f"{g['key']}@{a['label']}"), " in ", a["label"]])


def moved_most(model, Q: str, Q0: str, skip: str) -> list[dict] | None:
    """rel247: the page behind the hundred shares: the holders, other than the ones its title is on (`skip`), whose share moved the most."""
    names = {"promoter": "Promoters", "fii": "Foreign investors", "dii": "Domestic institutions", "public": "The public", "govt": "The government"}
    vals = {k: (R.value(model, f"hold:{Q}@{k}"), R.value(model, f"hold:{Q0}@{k}")) for k in names
            if k != skip and R.usable(model, f"hold:{Q}@{k}") and R.usable(model, f"hold:{Q0}@{k}")}
    if not vals or Q == Q0:
        return None
    k = max(vals, key=lambda k: abs(vals[k][0] - vals[k][1]))
    return first(model, [names[k], " held ", Ref(f"hold:{Q}@{k}"), " in ", Q, ", against ", Ref(f"hold:{Q0}@{k}"), " in ", Q0])


# a return's or a margin's words: the most of the companies drawn, the least, more than some of them
STANDS = {"roce": ("earns the most on its capital", "earns the least on its capital", "earns more on its capital"),
          "roe": ("earns the most on its equity", "earns the least on its equity", "earns more on its equity"),
          "roa": ("earns the most on its assets", "earns the least on its assets", "earns more on its assets"),
          "ebitda_margin": ("keeps the most of its sales as operating profit", "keeps the least of its sales as operating profit",
                            "keeps more of its sales as operating profit"),
          "net_margin": ("keeps the most of its sales as profit", "keeps the least of its sales as profit", "keeps more of its sales as profit"),
          "sales_cagr_5y": ("grew its sales the fastest over five years", "grew its sales the slowest over five years",
                            "grew its sales faster over five years")}
# rel247: a return or a margin below nil is a loss, never something it earns or keeps
LOSES = {"roce": "lost money on its capital", "roe": "lost money on its equity", "roa": "lost money on its assets",
         "ebitda_margin": "made an operating loss on its sales", "net_margin": "made a loss on its sales"}
PRICED = frozenset({"pe", "pb", "ev_ebitda", "p_ev"})


def peers_drawn(model, sym: str, x: str, y: str, peers_: list[str]) -> list[dict] | None:
    """deck241: where the company stands among the peers drawn: how many of them earn more, how many are priced lower, counted from the same
    figures the circles stand on. None when the company has no circle or the axes are not a return (a margin, a growth) and a price."""
    from ...theme_engine.narrative.text import number_word
    if x not in STANDS or y not in PRICED or len(peers_) < 2 or not all(R.usable(model, f"co:{sym}:{k}") for k in (x, y)):
        return None
    if (own := R.own_figure(model, x)) is not None and not own.usable():        # ov r1: a gain from outside the business is not kept from its sales
        return None
    # two figures that print the same are the same
    # ov252 (IsoEnergy: "only three peers are priced lower" over a table with four): each count is of every peer that has that figure, the ones
    # without the other figure, which have no circle, among them
    has = {k: [p for p in dict.fromkeys([*peers_, *(q.symbol for q in model.peers.members)]) if p != sym and R.usable(model, f"co:{p}:{k}") and p not in R.out_of_median(model, k)] for k in (x, y)}
    shown = {(s, k): R.display(model, f"co:{s}:{k}") for k in (x, y) for s in [sym, *has[k]]}
    val = {(s, k): float(R.value(model, f"co:{s}:{k}")) for k in (x, y) for s in [sym, *has[k]]}

    def below(k):
        return sum(1 for p in has[k] if val[p, k] < val[sym, k] and shown[p, k] != shown[sym, k])

    def above(k):
        return sum(1 for p in has[k] if val[p, k] > val[sym, k] and shown[p, k] != shown[sym, k])
    n, priced, more, less, lower, higher = len(has[x]), len(has[y]), above(x), below(x), below(y), above(y)
    if max(n, priced) > 12:       # past the words for small counts
        return None
    # ov r1 (ICICI Bank "earns the least on its equity, and only one peer is priced lower" with two of its nine peers' figures stored; Hyundai's
    # "every peer is priced lower" with two that have no P/E): too few of the peers have the figure for a word on where it stands, and a claim over
    # some of them says which
    whole = len({p.symbol for p in model.peers.members if p.symbol != sym and any(f.usable() for f in p.figures.values())} | set(peers_))
    if min(n, priced) < model.peers.min_peers or min(n, priced) * 2 < whole:
        return None
    # (AGI Infra: "than six of the seven peers with the figure" over a table where ten have it, three of them kept out of its median and said so under it)
    held = "in the median" if any(p != sym and R.usable(model, f"co:{p}:{x}") for p in R.out_of_median(model, x)) else "with the figure"
    among = (f" among the {number_word(n + 1)} with the figure" if held == "with the figure" else f" beside the {number_word(n)} peers in the median") if n < whole else ""
    kind = {"pe": "a P/E", "pb": "a P/B", "ev_ebitda": "an EV/EBITDA", "p_ev": "a P/EV"}[y]
    peer1, peers1 = (f"peer with {kind}", f"peers with {kind}") if priced < whole else ("peer", "peers")

    if val[sym, x] < 0 and x in LOSES:
        a, high = " " + LOSES[x], False
    elif not more and less:
        a, high = " " + STANDS[x][0] + among, True
    elif not less and more:
        a, high = " " + STANDS[x][1] + among, False
    elif less:
        a, high = f" {STANDS[x][2]} than {number_word(less)} of " + (f"the {number_word(n)} peers {held}" if among else f"its {number_word(n)} peers"), less * 2 >= n
    else:
        return None
    if not lower and higher:
        # ov252 (Alphabet at 15.1x, Nvidia too: "every peer is priced higher"): one that prints the same is priced neither higher nor lower
        b, low = f"every {peer1} is priced higher" if higher == priced else f"no {peer1} is priced lower", True
    elif not higher and lower:
        b, low = f"every {peer1} is priced lower" if lower == priced else f"no {peer1} is priced higher", False
    elif lower * 2 < priced:          # ov r1 (Asahi India Glass: "only five peers are priced lower", of its ten): half of them is not "only"
        b, low = (f"only {number_word(lower)} {peer1 + ' is' if lower == 1 else peers1 + ' are'} priced lower", True) if lower else (None, True)
    else:
        b, low = (f"{number_word(lower)} {peers1} are priced lower", False) if lower * 2 != priced else (f"half of its {peers1} are priced lower", None)
    if not b:
        return None
    # ov r27 (First Capital: "every peer is priced lower" by its P/B of 1.6x, over a table where five of them have a higher P/E; Citigroup "every peer is
    # priced higher" at the highest P/E of the five): the words say which multiple they stand on
    by = "" if priced < whole else " on " + kind.split()[-1]
    return spans(model, [Name(sym), a + (", yet " if high == low else ", and ") + b + by])


def findings_title(model, sym: str) -> list[dict] | None:
    return first(model,
                 # ov252: no count of the peers: each measure's median is of the peers that have it, three here and nine there
                 *([[Name(sym), " against the median of its peers"]] if any(R.usable(model, f"co:peers:{k}") for k in ("roce", "roe")) else []),
                 ["What the filings of ", Name(sym), " show"])


# every fixed piece of words above, for the wording test (tests read them through `templates`)
def templates() -> list[str]:
    import inspect
    src = inspect.getsource(__import__(__name__, fromlist=["x"]))
    import re
    return [m for m in re.findall(r'"([^"{}]*)"', src) if m.strip() and " " in m]
