"""F: a company deck's printed number -> its id in the CompanyModel, and the one way from an id to its display string (C1: every number
printed names its id and the id reproduces it; C2: one id prints one string everywhere). The API is the theme engine's docs/refs.py's
(resolve, display, value, usable, UnknownRef), so the theme's docs/spec helpers (ref_cell, safe_cell, check), gates/consistency and C7's
measure reading take this module as their `refs_module`.

Ids (each reads only the model; the measure C7 reads from it in brackets, theme docs/spec.measure_of):
- "header:prices_as_of" | "header:figures_as_of" | "header:latest_filing_at" | "header:built_at" | "header:next_results": dates;
- "co:<SYM>:<key>" (<key>): the company's own figure (SYM is the header's symbol): its valuation ("cap", "pe", "pb", "ev_ebitda",
  "div_yield"), "close" and "close_date", a ratio worked out once (contracts.RATIO_IDS: model.ratios.values) or a yearly ratio in its
  latest year (model.ratios.series); a peer's figure (SYM a member of model.peers: its figures[key], under the same ids);
- "co:peers:<metric>" (<metric>), "co:peers:<metric>#n" | "#of" | "#p10" | "#p90": the peers' aggregate of a metric (model.peers.aggregates:
  its median; a median of fewer than MEDIAN_MIN_N companies prints "few", never a number);
- "st:<line>@<year label>" (st:<line>): one year of a statement line (model.statements.lines), "sa:<line>@<year label>" the standalone's;
- "rs:<ratio>@<year label>" (rs:<ratio>): one year of a ratio's series (model.ratios.series);
- "q:<field>@<quarter label>" (q:<field>): one quarter's sales, profit, opm, other_income, exceptional, eps, sales_yoy or profit_yoy;
- "season:Q1".."Q4" (season), "season:n": the quarters' shares of a year's sales and the years they are read over;
- "hold:<quarter label>@<category>" (hold): a category's share of the shares in a quarter (promoter, fii, dii, govt, public, others,
  pledge_pct); "holders:<quarter label>" (holders): its shareholders' count;
- "named:<i>:pct" | "named:<i>:change_pts": the i-th named 1% holder's stake and its change on the quarter ("named:pct@<i>" |
  "named:change_pts@<i>" the same, as one measure across holders for a chart);
- "fund:<year label>@<line>" (fund), "uses:<year label>@<line>" (uses): a balance-sheet line as a part of where the money comes from and
  what it is in, "pl:<year label>@<line>" (pl) a profit-and-loss line as a part of one year's account (each the same statement value
  as "st:<line>@<year>": one measure a chart);
- "kpi:<id>@<label>" (kpi:<id>), "kpi:<id>:median": a lens measure's value in a period (its values, else its history), and its
  family median; "kpi:<id>:median@<label>" its family median in one period (LensKpi.medians; "few" under three companies);
  "kpi:<id>:part:<i>" a figure a worked-out measure was worked out from (LensKpi.worked);
- cdeck2b (phase 2's pages; each "<kind>:<measure>@<key>", so a chart is one measure):
  "seg:<share|revenue|ebit|ebit_margin>@<period i>.<segment i>",
  "val:<metric>@<month>" | "val:<metric>:median|p10|p90|current", "assume:<growth|rate|multiple>@<i>" | "assume:history@<3y|5y|10y>" |
  "assume:family_median", "mgmt:<met|missed|pending|unchecked|checked|promises|changes|resigned|appointed|term_ended>" |
  "mgmt:said_on@<i>" | "mgmt:change_on@<i>",
  "trade:<value|qty|pct_after|date>@<i>" | "trades:<promoter_net_value|insider_net_value|pledges|releases|invocations|n>" |
  "tradeq:<promoter_net_value|insider_net_value>@<i>", "move:<pct|index_pct|date>@<i>", "rating:date@<i>",
  "px:close@<date>" | "px:month@<date>" | "px:index@<date>";
- cdeck3b (phase 3, "What most investors miss"): "fl:<value|median|p10|p90>@<check id>" a check's measure and its family's median, p10
  and p90, "fl:n@<check id>" the family's companies; "flf:<slot>@<check id>.<fact i>" a figure or a date its i-th fact prints;
  "flags:run" | "flags:out" | "flags:positives" | "flags:events" | "flags:measures" | "flags:own" | "flags:compared" how many checks ran (printed), stand out, positives
  stand out, event checks ran, and checks have an industry comparison;
- cdeck4b (phase 4, "What changed since the last deck": model.changes, the card changes.py makes): "chg:date" | "chg:since" the card's
  and the older version's dates; "chg:<now|prev|year_ago|qoq|yoy>@<sales|profit|opm|eps>" a results row's quarter, the quarter before,
  the same quarter a year before and the changes on them (% for amounts, points for the margin); "chg:hold_<from|to|pts>@<category>",
  "chg:pledge_<from|to|pts>"; "chg:biz_<now|since|change>@<measure id>"; "chg:rating_date@<i>", "chg:promise_on@<i>",
  "chg:filing_date"; "chgn:<count>" the card's counts (results, promises_met, promises_missed, flags_new, flags_cleared, holding, pledge,
  ratings, business, total);
- "restated:<i>:before" | "restated:<i>:now": the i-th restated year's line as first filed and as restated;
- "event:<i>:date": the date of the i-th event of model.events;
- "model:years" | "model:quarters" | "model:peers" | "model:events" | "model:holding_quarters": how many the model holds (counts);
- "px:low52" | "px:high52" | "px:last": the 52-week range; "px:close_to" | "px:month_to": the day of the last close stored (rel225).
`resolve` reads only the model, so a reproduce check is: display(model, ref) == the printed text."""
from __future__ import annotations

from dataclasses import dataclass

from ...theme_engine.contracts import FigureValue
from ...theme_engine.docs import fmt
from ..contracts import RATIO_IDS, CompanyModel
from ..model import ratios as RATIOS


@dataclass(frozen=True)
class Resolved:
    value: object
    kind: str
    state: str = "ok"
    unit: str = ""
    whole: bool = False
    mark: str = ""


class UnknownRef(KeyError):
    pass


MEDIAN_MIN_N = 3              # the house rule (theme docs/refs): a median of fewer companies is never printed
COUNT_REFS: dict[str, str] = {}     # the counts every surface prints (C4): a company deck prints its own, each a ref'd cell

AMOUNT_LINES = frozenset({"sales", "expenses", "ebitda", "other_income", "interest", "dep", "pbt", "profit", "profit_owners", "equity_capital", "reserves",
                          "net_worth", "borrowings", "other_liabilities", "fixed_assets", "cwip", "investments", "other_assets", "cash",
                          "cfo", "cfi", "cff", "capex", "fcf", "after_ebitda", "operating_income"})
PCT_LINES = frozenset({"opm", "tax_pct", "dividend_payout", "roce", "roe"})
DAY_LINES = frozenset({"receivable_days", "inventory_days", "payable_days", "ccc", "wc_days"})
CHG_RATIOS = frozenset({"sales_cagr_3y", "sales_cagr_5y", "sales_cagr_10y", "profit_cagr_3y", "profit_cagr_5y", "profit_cagr_10y",
                        "share_count_growth_5y"})
X_RATIOS = frozenset({"cfo_to_profit", "cfo_to_profit_5y", "cfo_to_profit_10y", "capex_to_dep", "debt_equity", "debt_ebitda",
                      "interest_cover"})
VALUATION = {"cap": "amt", "pe": "x", "pb": "x", "ev_ebitda": "x", "div_yield": "pct"}
QUARTER_FIELDS = {"sales": "amt", "profit": "amt", "other_income": "amt", "exceptional": "amt", "opm": "pct", "operating_margin": "pct", "eps": "price",
                  "sales_yoy": "chg", "profit_yoy": "chg"}
HOLD_FIELDS = ("promoter", "fii", "dii", "govt", "public", "others", "pledge_pct")
PEERS_DAY = "peers:prices_as_of"          # ov r1: the closes its peers' multiples stand on, by the one rule a theme's price day has
HEADER_DATES = ("prices_as_of", "figures_as_of", "latest_filing_at", "built_at")
PEERS = "peers"


def amount_unit(model: CompanyModel) -> str:
    u = model.header.unit
    return u or ("$ million" if model.header.region == "US" else "₹ crore")


def filed_with(region: str) -> str:
    """Who a company's papers are filed with, as a sentence names it (ov r26: Bank of America's method page said "the statements, quarters, shareholding and
    filings as filed with the exchange": a US company files with the SEC, and files no shareholding pattern)."""
    return "the SEC" if region == "US" else "the exchange"


def market_unit(model: CompanyModel) -> str:
    """What a market value is counted in: the money its shares trade in, whatever its accounts are filed in (ov252)."""
    return "$ million" if model.header.region == "US" else "₹ crore"


def own_unit(model: CompanyModel, key: str) -> str:
    return market_unit(model) if key == "cap" else amount_unit(model)


def coin(model: CompanyModel) -> tuple[str, str]:
    """(the sign before an amount of its accounts, one unit of them in words): ("$", "dollar"), ("₹", "rupee"), ("CNY ", "part")."""
    if cur := fmt.other_money(amount_unit(model)):
        return cur + " ", "part"
    return ("$", "dollar") if amount_unit(model).startswith("$") else ("₹", "rupee")


def price_unit(model: CompanyModel) -> str:
    return "$" if model.header.region == "US" or "$" in (model.header.unit or "") else "₹"


def filed_price_unit(model: CompanyModel) -> str:
    """What a figure a share of the accounts is counted in (its earnings, its book value): the accounts' money, not the share's (ov252: yuan as "$")."""
    return coin(model)[0]


def kind_of_figure(key: str, unit: str = "") -> str:
    """How a company figure or a ratio of `key` prints (a ratio's own unit decides between a multiple and a percentage: model/ratios.py
    keeps cash from operations over profit as a percentage)."""
    if key in VALUATION:
        return VALUATION[key]
    if key in X_RATIOS and unit in ("%", "x"):
        return "pct" if unit == "%" else "x"
    if key in CHG_RATIOS or key.endswith("_growth") or key.startswith("sales_cagr") or key.startswith("profit_cagr"):
        return "chg"
    if key in X_RATIOS:
        return "x"
    if key in RATIO_IDS or key in PCT_LINES:
        return "pct"
    if key in AMOUNT_LINES or key in ("revenue",):
        return "amt"
    if key in DAY_LINES:
        return "whole"
    return fmt.kind_of(key, unit=unit)


def line_kind(line: str) -> str:
    if line in AMOUNT_LINES:
        return "amt"
    if line in PCT_LINES:
        return "pct"
    if line in DAY_LINES:
        return "whole"
    if line == "eps":
        return "price"
    return "num"


def _fv(fv: FigureValue | None, kind: str, unit: str = "", whole: bool = False) -> Resolved:
    """A figure as printed: its state (n.m., n.a., –) in place of a value that is not a plain one."""
    if fv is None:
        return Resolved(None, kind, "unavailable", unit)
    state = fv.state if fv.state in fmt.STATE_TEXT else "ok"
    if fv.value is None and state == "ok":
        state = "unavailable"
    if fv.key in SHARES and state == "ok" and fv.value < 0:          # ov r1 (Vivo Bio Tech: "Other income, share of profit before tax: −3.3%"): what is below nil is no share
        return Resolved(None, kind, "not_meaningful", unit)
    return Resolved(fv.value, kind, state, unit, whole=whole and _in_points(fv.value))


SHARES = frozenset({"other_income_share_of_pbt"})

WHOLE_POINTS = frozenset({"opm", "tax_pct", "effective_tax", "dividend_payout", "roce"})


def _in_points(v) -> bool:
    return isinstance(v, (int, float)) and float(v).is_integer()


def filed_in_points(model: CompanyModel, key: str, label: str = "") -> bool:
    """ov r1 (Maruti Suzuki: a tax rate of "23.0%" beside a profit and a tax that make it 23.2%; a quarter's margin of "9.0%" that is 8.9%): India's tables
    state these in whole points, so one is printed whole ("23%"), never with a decimal nobody filed; the theme engine's rule for the same tables. A
    US figure is worked out from the filing and keeps its decimal, and so does the latest year's return on capital employed (stated to one)."""
    if key == "roce" and model.statements.years and label == model.statements.years[-1].label:
        return False
    return key in WHOLE_POINTS and model.header.region != "US"


def year_index(model: CompanyModel, label: str) -> int:
    for i, y in enumerate(model.statements.years):
        if y.label == label:
            return i
    raise UnknownRef(label)


def _at(xs: list, i: int):
    return xs[i] if 0 <= i < len(xs) else None


def statement(model: CompanyModel, line: str, label: str, standalone: bool = False) -> FigureValue | None:
    src = model.statements.standalone if standalone else model.statements.lines
    if line not in src:
        raise UnknownRef(f"{line}@{label}")
    i = year_index(model, label)
    return _at(src[line], i)


def own_figure(model: CompanyModel, key: str) -> FigureValue | None:
    """The company's own figure of a key: its valuation's, a ratio worked out once over years (ratios.values), else a ratio of each year
    (ratios.series: ROCE, ROE, the margins, debt to equity, ...) in its latest year. cfix191 (the live MARUTI deck: its ROCE and ROE "–"
    beside its peers' and on the medians' table, while page 7 drew them): a yearly ratio was read from `values` alone, where it never is."""
    v = model.valuation
    if key in VALUATION:
        return getattr(v, key)
    if key in model.ratios.values:
        return model.ratios.values[key]
    if key in RATIO_IDS:
        ser = model.ratios.series.get(key) or []
        return ser[-1] if ser else None
    raise UnknownRef(key)


def out_of_median(model: CompanyModel, metric: str) -> list[str]:
    """ov r1 (Hyundai's peers: "The seven peers: ..." named Tata Motors PV, whose one-off gain keeps it out of the median beside its printed margin):
    the peers whose figure prints and is not in the peers' median (a gain from outside the business, or a figure under check)."""
    a = peer_aggregate(model, metric)
    if a is None:
        return []
    return [p.symbol for p in model.peers.members if p.symbol not in a.members and usable(model, f"co:{p.symbol}:{metric}")]


def peer(model: CompanyModel, sym: str):
    return next((m for m in model.peers.members if m.symbol == sym), None)


def peer_aggregate(model: CompanyModel, metric: str):
    """The peers' aggregate of a metric: kept under the metric's id, "<metric>:median" or as a median of that metric."""
    aggs = model.peers.aggregates or {}
    for k in (metric, f"{metric}:median", f"peers:{metric}:median"):
        if k in aggs:
            return aggs[k]
    return next((a for a in aggs.values() if a.metric == metric and a.method == "median"), None)


def quarter(model: CompanyModel, label: str):
    q = next((q for q in model.quarterly.quarters if q.label == label), None)
    if q is None:
        raise UnknownRef(label)
    return q


def holding_label(period_end: str) -> str:
    return fmt.month(period_end)


def holding(model: CompanyModel, label: str):
    q = next((q for q in model.ownership.quarters if holding_label(q.period_end) == label), None)
    if q is None:
        raise UnknownRef(label)
    return q


def _kpi(model: CompanyModel, kid: str):
    k = next((k for k in model.lens.kpis if k.id == kid), None)
    if k is None:
        raise UnknownRef(kid)
    return k


def _company(model: CompanyModel, sym: str, key: str) -> Resolved:
    h = model.header
    if sym == PEERS:
        base, _, part = key.partition("#")
        a = peer_aggregate(model, base)
        if a is None:
            raise UnknownRef(f"co:peers:{key}")
        if part in ("n", "of"):
            return Resolved(getattr(a, part), "count")
        kind = kind_of_figure(base, a.unit)
        unit = a.unit if kind != "amt" else (a.unit or own_unit(model, base))
        if part:
            if part not in (a.extra or {}):
                raise UnknownRef(f"co:peers:{key}")
            return Resolved(a.extra[part], kind, unit=unit)
        if a.value is None:
            return Resolved(None, kind, "unavailable", unit)
        if a.method == "median" and int(a.n or 0) < MEDIAN_MIN_N:
            return Resolved(None, kind, "too_few", unit)
        return Resolved(a.value, kind, unit=unit)
    if sym == h.symbol:
        if key == "close":
            return Resolved(model.valuation.close.price, "price", unit=price_unit(model))
        if key == "close_date":
            return Resolved(model.valuation.close.date, "date")
        fv = own_figure(model, key)
        kind = kind_of_figure(key, fv.unit if fv else "")
        return _fv(fv, kind, own_unit(model, key) if kind == "amt" else (fv.unit if fv else ""))
    p = peer(model, sym)
    if p is None:
        raise UnknownRef(f"co:{sym}:{key}")
    fv = p.figures.get(key)
    kind = kind_of_figure(key, fv.unit if fv else "")
    return _fv(fv, kind, own_unit(model, key) if kind == "amt" else (fv.unit if fv else ""))


SIZE = "#size"                # R211: "<a growth's id>#size": the same figure printed as its size, after words that say it fell ("fell 8.0% a year")


def resolve(model: CompanyModel, ref: str) -> Resolved:
    if not isinstance(ref, str) or not ref:
        raise UnknownRef(ref)
    if ref.endswith(SIZE):
        r = resolve(model, ref[:-len(SIZE)])
        # rel247: money below nil, or the net margin of a loss, after the word that says so ("lost ₹2,394 cr", "a net loss of 2.8% of sales")
        if (r.kind == "amt" or ref.startswith("rs:net_margin@")) and isinstance(r.value, (int, float)) and r.value < 0:
            return Resolved(-r.value, r.kind, r.state, r.unit, r.whole)
        if r.kind != "chg":
            raise UnknownRef(ref)
        return Resolved(r.value, "size", r.state, r.unit, r.whole)
    if ref.startswith("header:"):
        k = ref.split(":", 1)[1]
        if k in HEADER_DATES:
            return Resolved(getattr(model.header, k, None), "date")
        if k == "next_results":
            return Resolved((model.next_results.date if model.next_results else None), "date")
        raise UnknownRef(ref)
    if ref == PEERS_DAY:
        from ...theme_engine.model.build import prices_as_of
        return Resolved(prices_as_of([p.price_at for p in model.peers.members if p.price_at and any(
            k in p.figures and p.figures[k].usable() for k in ("pe", "pb", "cap", "ev_ebitda"))]), "date")
    if ref.startswith("co:"):
        parts = ref.split(":", 2)
        if len(parts) != 3:
            raise UnknownRef(ref)
        return _company(model, parts[1], parts[2])
    if ref.startswith(("st:", "sa:")) and "@" in ref:
        line, _, lab = ref[3:].partition("@")
        fv = statement(model, line, lab, standalone=ref.startswith("sa:"))
        kind = line_kind(line)
        unit = amount_unit(model) if kind == "amt" else filed_price_unit(model) if kind == "price" else ""
        return _fv(fv, kind, unit, filed_in_points(model, line, lab))
    if ref.startswith(("fund:", "uses:", "pl:")) and "@" in ref:
        lab, _, line = ref.split(":", 1)[1].partition("@")
        if line not in AMOUNT_LINES:
            raise UnknownRef(ref)
        return _fv(statement(model, line, lab), "amt", amount_unit(model))
    if ref.startswith("rs:") and "@" in ref:
        rid, _, lab = ref[3:].partition("@")
        xs = model.ratios.series.get(rid)
        if xs is None:
            raise UnknownRef(ref)
        i = year_index(model, lab)
        fv = _at(xs, i)
        if fv is not None and fv.period.label and fv.period.label != lab:          # a series kept on its own periods: read by label
            fv = next((x for x in xs if x.period.label == lab), None)
        return _fv(fv, kind_of_figure(rid, fv.unit if fv is not None else ""), whole=filed_in_points(model, rid, lab))
    if ref.startswith("q:") and "@" in ref:
        field, _, lab = ref[2:].partition("@")
        if field not in QUARTER_FIELDS:
            raise UnknownRef(ref)
        q = quarter(model, lab)
        kind = QUARTER_FIELDS[field]
        v = getattr(q, field, None)
        unit = amount_unit(model) if kind == "amt" else filed_price_unit(model) if kind == "price" else ""
        st = "ok" if v is not None else "unavailable"
        if field in ("sales", "profit") and q.state != "ok" and q.state in fmt.STATE_TEXT:
            st = q.state
        if kind == "chg":
            was, of = RATIOS.year_before(q, model.quarterly.quarters), field.removesuffix("_yoy")
            if RATIOS.no_change(getattr(q, of), getattr(was, of, None), v):
                return Resolved(None, kind, "not_meaningful", unit)
        return Resolved(v, kind, st, unit, whole=filed_in_points(model, field) and _in_points(v))
    if ref.startswith("season:"):
        k = ref.split(":", 1)[1]
        s = model.quarterly.seasonality
        if k == "n":
            return Resolved(s.years, "count")
        if k not in s.shares:
            raise UnknownRef(ref)
        return Resolved(s.shares[k], "pct")
    if ref.startswith("hold:") and "@" in ref:
        lab, _, cat = ref[5:].partition("@")
        if cat not in HOLD_FIELDS:
            raise UnknownRef(ref)
        v = getattr(holding(model, lab), cat)
        return Resolved(v, "pct", "ok" if v is not None else "unavailable")
    if ref.startswith("holders:"):
        v = holding(model, ref.split(":", 1)[1]).holders_count
        return Resolved(v, "count", "ok" if v is not None else "unavailable")
    if ref.startswith("named:"):
        if "@" in ref:                  # cdeck2b: "named:pct@<i>" | "named:change_pts@<i>" (one measure a chart: C7)
            field, _, i = ref[6:].partition("@")
        else:
            _, i, field = (ref.split(":") + ["", ""])[:3]
        xs = model.ownership.named
        kinds = {"pct": "pct", "change_pts": "pts", "shares": "count", "filed": "date"}          # us211: a US holder's shares and filing day
        if not i.isdigit() or int(i) >= len(xs) or field not in kinds:
            raise UnknownRef(ref)
        v = getattr(xs[int(i)], field)
        return Resolved(v, kinds[field], "ok" if v is not None else "unavailable")
    if ref.startswith("kpi:"):
        body = ref[4:]
        head, _, lab = body.partition("@")
        kid, _, part = head.partition(":")
        k = _kpi(model, kid)
        kind = fmt.kind_of(kid, unit=k.unit)
        if part.startswith("part:") and not lab:      # depth210: a figure a worked-out measure was worked out from (LensKpi.worked)
            i = part[5:]
            if k.worked is None or not i.isdigit() or int(i) >= len(k.worked.parts):
                raise UnknownRef(ref)
            fv = k.worked.parts[int(i)]
            return _fv(fv, fmt.kind_of(f"part:{i}", unit=fv.unit), fv.unit)
        if lab and not part:
            # a period of the measure: its value as the model holds it, else a period of its history (builder A's, phase 2)
            fv = next((x for x in k.values if x.period.label == lab), None) or next((x for x in k.history if x.period.label == lab), None)
            if fv is None:
                raise UnknownRef(ref)
            return _fv(fv, kind, k.unit)
        if part != "median":
            raise UnknownRef(ref)
        if lab:                         # cdeck2b: "kpi:<id>:median@<label>": the family median in one period ("few" under 3 companies)
            md = next((x for x in k.medians if x.label == lab), None)
            if md is None:
                raise UnknownRef(ref)
            if md.state != "ok" or md.value is None:
                return Resolved(None, kind, "too_few", k.unit)
            return Resolved(md.value, kind, "ok", k.unit)
        return _fv(k.family_median, kind, k.unit)
    if ref.startswith("restated:"):
        _, i, field = (ref.split(":") + ["", ""])[:3]
        xs = model.statements.restated
        if not i.isdigit() or int(i) >= len(xs) or field not in ("before", "now"):
            raise UnknownRef(ref)
        r = xs[int(i)]
        kind = line_kind(r.line)
        v = getattr(r, field)
        unit = amount_unit(model) if kind == "amt" else filed_price_unit(model) if kind == "price" else ""
        return Resolved(v, kind, "ok" if v is not None else "unavailable", unit)
    if ref.startswith("event:"):
        _, i, field = (ref.split(":") + ["", ""])[:3]
        if not i.isdigit() or int(i) >= len(model.events) or field != "date":
            raise UnknownRef(ref)
        return Resolved(model.events[int(i)].date, "date")
    if ref.startswith("model:"):
        k = ref.split(":", 1)[1]
        got = {"years": len(model.statements.years), "quarters": len(model.quarterly.quarters), "peers": len(model.peers.members),
               "events": len(model.events), "stakes": sum(1 for r in model.stakes.rows if r.value is not None), "holding_quarters": len(model.ownership.quarters),
               "risks": len(model.business.risks_named), "results_moves": len(model.price.results_moves)}
        if k not in got:
            raise UnknownRef(ref)
        return Resolved(got[k], "count")
    if ref.startswith("px:"):
        k = ref.split(":", 1)[1]
        if "@" in k:
            return _price_point(model, ref, k)
        if k in ("close_to", "month_to"):                      # rel225: the day of the last close a chart draws, never the header's own date
            days = [c.date for c in (model.price.closes if k == "close_to" else model.price.closes_month_end) if c.date and c.price is not None]
            return Resolved(max(days) if days else None, "date")
        r = model.price.range_52w
        got = {"low52": r.low, "high52": r.high, "last": r.last}
        if k not in got:
            raise UnknownRef(ref)
        return Resolved(got[k], "price", "ok" if got[k] is not None else "unavailable", price_unit(model))
    if ref.startswith(A_FORMS) or _a_form(ref):
        return _alias(model, ref)
    for prefix, fn in PHASE3 + PHASE4:
        if ref.startswith(prefix):
            return fn(model, ref)
    for prefix, fn in PHASE2:
        if ref.startswith(prefix):
            return fn(model, ref)
    raise UnknownRef(ref)


def _a_form(ref: str) -> bool:
    """Builder A's spellings of the seg:, trade:, trades: and assume: ids (no "@" after the measure, or a basis before it)."""
    head, _, rest = ref.partition(":")
    if head == "seg":
        return "@" not in rest
    if head == "trade":
        return "@" not in rest
    if head == "trades":
        return rest in ("promoter_net", "insider_net") or rest.startswith(("q:", "n:"))
    if head == "assume":
        return rest in ("start", "family") or rest.startswith(("hist:", "exit:")) or (
            "@" in rest and rest.split("@")[0] in ("family_median", "own_median"))
    return False


# ---------- cdeck2b (company plan section 4, phase 2's pages): segments, the multiple over time, what the price assumes, management,
# trades and what moves the stock. Each id is "<kind>:<measure>@<key>" so the theme's measure_of reads "<kind>:<measure>" (C7: one chart,
# one measure), and each reads only the model.
def _index(ref: str, key: str, n: int) -> int:
    if not key.isdigit() or int(key) >= n:
        raise UnknownRef(ref)
    return int(key)


def period_label(fv: FigureValue) -> str:
    """A figure's period as printed: its label, else its end's month ("Sep 2026")."""
    return fv.period.label or fmt.month(fv.period.end)


def segment_label(period_end: str | None, label: str = "") -> str:
    return label or (fmt.month(period_end) if period_end else "")


SEG_FIELDS = {"share": "pct", "revenue": "amt", "ebit": "amt", "ebit_margin": "pct"}


def _segment(model: CompanyModel, ref: str) -> Resolved:
    """"seg:<field>@<period i>.<segment i>": a segment's share of revenue, revenue, EBIT or EBIT margin in one period of model.segments."""
    field, _, key = ref[4:].partition("@")
    pi, _, si = key.partition(".")
    if field not in SEG_FIELDS:
        raise UnknownRef(ref)
    ps = model.segments.periods
    p = ps[_index(ref, pi, len(ps))]
    s = p.segments[_index(ref, si, len(p.segments))]
    v = {"share": s.share_pct, "revenue": s.revenue, "ebit": s.ebit, "ebit_margin": s.ebit_margin}[field]
    kind = SEG_FIELDS[field]
    return Resolved(v, kind, "ok" if v is not None else "unavailable", amount_unit(model) if kind == "amt" else "")


def _band(model: CompanyModel, ref: str) -> Resolved:
    """"val:<metric>@<month label>": the multiple at a month end (model.valuation.history[metric].series); "val:<metric>:median" | ":p10" |
    ":p90": its band over the years shown; "val:<metric>:current": its latest month end. rel247: "val:<metric>@close": the cover's own multiple at its dated
    close ("co:<SYM>:<metric>"), the last point of the same line."""
    body = ref[4:]
    if "@" in body:
        metric, _, lab = body.partition("@")
        band = model.valuation.history.get(metric)
        if band is None:
            raise UnknownRef(ref)
        if lab == "close":
            return resolve(model, f"co:{model.header.symbol}:{metric}")
        fv = next((x for x in band.series if period_label(x) == lab), None)
        if fv is None:
            raise UnknownRef(ref)
        return _fv(fv, "x" if metric != "div_yield" else "pct")
    metric, _, part = body.partition(":")
    band = model.valuation.history.get(metric)
    if band is None or part not in ("median", "p10", "p90", "current"):
        raise UnknownRef(ref)
    return _fv(getattr(band, part), "x" if metric != "div_yield" else "pct")


def _assume(model: CompanyModel, ref: str) -> Resolved:
    """"assume:growth@<i>" | "assume:rate@<i>" | "assume:multiple@<i>": a row of the reverse-valuation grid (the profit growth a year over
    ten years today's price needs at a stated discount rate and exit multiple); "assume:history@3y" | "@5y" | "@10y": the company's own
    profit growth over those years; "assume:family_median": its family's."""
    field, _, key = ref[7:].partition("@")
    a = model.valuation.assumes
    if field in ("growth", "rate", "multiple"):
        row = a.grid[_index(ref, key, len(a.grid))]
        v = {"growth": row.implied_growth_10y, "rate": row.discount_rate, "multiple": row.exit_multiple}[field]
        kind = {"growth": "chg", "rate": "pct", "multiple": "x"}[field]
        return Resolved(v, kind, "ok" if v is not None else "not_meaningful" if field == "growth" else "unavailable")
    if field == "history":
        fv = a.company_history.get(key)
        if fv is None and key not in ("3y", "5y", "10y"):
            raise UnknownRef(ref)
        return _fv(fv, "chg")
    if field == "family_median" and not key:
        return _fv(a.family_median, "chg")
    raise UnknownRef(ref)


PROMISE_RESULTS = ("met", "missed", "pending", "unchecked")


def _management(model: CompanyModel, ref: str) -> Resolved:
    """"mgmt:<met|missed|pending|unchecked|promises|changes>": counts of the promises (by result) and the officer changes, never a score;
    "mgmt:<resigned|appointed|term_ended>": the officer changes of one kind (cfix191);
    "mgmt:said_on@<i>": the date the i-th promise was made; "mgmt:change_on@<i>": the date of the i-th change."""
    body = ref[5:]
    mg = model.management
    if "@" in body:
        field, _, key = body.partition("@")
        if field == "said_on":
            return Resolved(mg.promises[_index(ref, key, len(mg.promises))].said_on, "date")
        if field == "change_on":
            return Resolved(mg.changes[_index(ref, key, len(mg.changes))].date, "date")
        raise UnknownRef(ref)
    if body in PROMISE_RESULTS:
        return Resolved(sum(1 for p in mg.promises if p.result == body), "count")
    if body == "promises":
        return Resolved(len(mg.promises), "count")
    if body == "checked":
        return Resolved(sum(1 for p in mg.promises if p.result in ("met", "missed")), "count")
    if body == "changes":
        return Resolved(len(mg.changes), "count")
    if body in CHANGE_KINDS:                    # cfix191: the officers' changes counted by kind
        return Resolved(sum(1 for c in mg.changes if c.kind == body), "count")
    raise UnknownRef(ref)


CHANGE_KINDS = ("resigned", "appointed", "term_ended")


# us211: a US company's insiders: purchases and sales in the market summed and counted, and what else they filed ("trades:other_n@<i>")
US_SUMMARY = {"bought_value": "amt", "sold_value": "amt", "planned_value": "amt", "bought_n": "count", "sold_n": "count", "planned_n": "count",
              "since": "date"}
TRADE_FIELDS = {"value": "amt", "qty": "count", "pct_after": "pct", "date": "date"}
SUMMARY_FIELDS = {"promoter_net_value": "amt", "insider_net_value": "amt", "pledges": "count", "releases": "count", "invocations": "count"}


def _trade(model: CompanyModel, ref: str) -> Resolved:
    """"trade:<value|qty|pct_after|date>@<i>": one trade of model.ownership.trades (value in the model's amount unit);
    "trades:<promoter_net_value|insider_net_value|pledges|releases|invocations|n>": the window's summary and how many trades it holds."""
    if ref.startswith("trades:"):
        k = ref[7:]
        if k == "n":
            return Resolved(len(model.ownership.trades), "count")
        if k.startswith(("other_n@", "other_shares@")):
            field, _, i = k.partition("@")
            xs = model.ownership.us.others if model.ownership.us else []
            return Resolved(getattr(xs[_index(ref, i, len(xs))], field[6:]), "count")
        kinds = {**SUMMARY_FIELDS, **US_SUMMARY}
        if k not in kinds:
            raise UnknownRef(ref)
        v = getattr(model.ownership.trade_summary, k)
        kind = kinds[k]
        return Resolved(v, kind, "ok" if v is not None else "unavailable", amount_unit(model) if kind == "amt" else "")
    field, _, key = ref[6:].partition("@")
    if field not in TRADE_FIELDS:
        raise UnknownRef(ref)
    t = model.ownership.trades[_index(ref, key, len(model.ownership.trades))]
    v = getattr(t, field)
    kind = TRADE_FIELDS[field]
    return Resolved(v, kind, "ok" if v is not None else "unavailable", amount_unit(model) if kind == "amt" else "")


def _officer(model: CompanyModel, ref: str) -> Resolved:
    """us211: "officer:<i>:shares|pct": a US director's or officer's shares in the proxy statement; "officer:group:shares|pct": all together."""
    key, _, field = ref[8:].partition(":")
    us = model.ownership.us
    if us is None or field not in ("shares", "pct"):
        raise UnknownRef(ref)
    o = us.group if key == "group" else us.officers[_index(ref, key, len(us.officers))]
    v = getattr(o, field) if o is not None else None
    return Resolved(v, "count" if field == "shares" else "pct", "ok" if v is not None else "unavailable")


RETURN_FIELDS = {"dividends": "amt", "buybacks": "amt", "total": "amt", "fcf": "amt", "cfo": "amt", "capex": "amt", "profit": "amt", "issued": "amt", "of_fcf": "pct",
                 "of_profit": "pct", "shares": "whole"}


def _returned(model: CompanyModel, ref: str) -> Resolved:
    """us211: "ret:<field>@<year label>": one fiscal year's cash returned to shareholders (model.returns); "ret:share_change"."""
    field, _, lab = ref[4:].partition("@")
    if field == "share_change" and not lab:
        v = model.returns.share_change
        return Resolved(v, "chg", "ok" if v is not None else "unavailable")
    y = next((y for y in model.returns.years if y.label == lab), None)
    if y is None or field not in RETURN_FIELDS:
        raise UnknownRef(ref)
    v, kind = getattr(y, field), RETURN_FIELDS[field]
    return Resolved(v, kind, "ok" if v is not None else "unavailable", (model.returns.unit or amount_unit(model)) if kind == "amt" else "")


def _stake(model: CompanyModel, ref: str) -> Resolved:
    """rel215: "stake:<value|pct|change_pts|filed>@<i>": the company's i-th holding in another listed company (model.stakes.rows);
    "stake:total" (their worth together) and "stake:of_cap" (that over its own market value, %)."""
    field, _, i = ref[6:].partition("@")
    s = model.stakes
    if not i:
        if field not in ("total", "of_cap"):
            raise UnknownRef(ref)
        v = getattr(s, field)
        return Resolved(v, "amt" if field == "total" else "pct", "ok" if v is not None else "unavailable",
                        (s.unit or amount_unit(model)) if field == "total" else "")
    kinds = {"value": "amt", "pct": "pct", "change_pts": "pts", "filed": "date"}
    if field not in kinds:
        raise UnknownRef(ref)
    v = getattr(s.rows[_index(ref, i, len(s.rows))], field)
    return Resolved(v, kinds[field], "ok" if v is not None else "unavailable", (s.unit or amount_unit(model)) if field == "value" else "")


def _trade_quarter(model: CompanyModel, ref: str) -> Resolved:
    """"tradeq:<promoter_net_value|insider_net_value>@<i>": one quarter's net value of the trades (trade_summary.by_quarter)."""
    field, _, key = ref[7:].partition("@")
    qs = model.ownership.trade_summary.by_quarter
    q = qs[_index(ref, key, len(qs))]
    if field not in ("promoter_net_value", "insider_net_value", "bought_value", "sold_value"):
        raise UnknownRef(ref)
    v = getattr(q, field)
    return Resolved(v, "amt", "ok" if v is not None else "unavailable", model.ownership.trade_summary.unit or amount_unit(model))


def _move(model: CompanyModel, ref: str) -> Resolved:
    """"move:<pct|index_pct|date|from|to>@<i>": the price's move on the i-th results day (model.price.results_moves), the index's, the day, and the
    sessions the move is measured from and to (results_react's rule)."""
    field, _, key = ref[5:].partition("@")
    ms = model.price.results_moves
    m = ms[_index(ref, key, len(ms))]
    if field == "date":
        return Resolved(m.results_date, "date")
    if field in ("from", "to"):
        d = m.measured_from if field == "from" else m.measured_to
        return Resolved(d or None, "date", "ok" if d else "unavailable")
    if field in ("pct", "index_pct"):
        v = m.move_pct if field == "pct" else m.index_move_pct
        return Resolved(v, "chg", "ok" if v is not None else "unavailable")
    raise UnknownRef(ref)


def _rating(model: CompanyModel, ref: str) -> Resolved:
    """"rating:date@<i>": the date of the i-th rating action (model.ratings)."""
    field, _, key = ref[7:].partition("@")
    if field != "date":
        raise UnknownRef(ref)
    return Resolved(model.ratings[_index(ref, key, len(model.ratings))].date, "date")


def _price_point(model: CompanyModel, ref: str, k: str) -> Resolved:
    """"px:close@<date>" (a daily close, else a month-end one), "px:month@<date>" (a month-end close) or "px:index@<date>" (the index
    rebased to the company's price at the window's start, model.price.index_rebased)."""
    field, _, d = k.partition("@")
    src = {"close": (model.price.closes, model.price.closes_month_end), "month": (model.price.closes_month_end,),
           "index": (model.price.index_rebased,)}.get(field)
    if src is None:
        raise UnknownRef(ref)
    for xs in src:
        c = next((c for c in xs if c.date == d), None)
        if c is not None:
            return Resolved(c.price, "price", "ok" if c.price is not None else "unavailable", price_unit(model))
    raise UnknownRef(ref)


# ---------- builder A's ref names (cdeck2a report, "Requests to builder B"): the same model fields under A's spellings, so either reads.
# The pages print the "<kind>:<measure>@<key>" forms above (one measure a chart, C7).
def _alias(model: CompanyModel, ref: str) -> Resolved:
    head, _, rest = ref.partition(":")
    if head == "kpimed":                                   # kpimed:<id>@<label>[#n]
        body, _, part = rest.partition("#")
        kid, _, lab = body.partition("@")
        k = _kpi(model, kid)
        md = next((x for x in k.medians if x.label == lab), None)
        if md is None:
            raise UnknownRef(ref)
        if part == "n":
            return Resolved(md.n, "count")
        if part:
            raise UnknownRef(ref)
        return resolve(model, f"kpi:{kid}:median@{lab}")
    if head == "band":                                     # band:<metric>@<label> | :median|:p10|:p90|:current | #months|#excluded
        body, _, part = rest.partition("#")
        if part:
            b = model.valuation.history.get(body)
            if b is None or part not in ("months", "excluded"):
                raise UnknownRef(ref)
            return Resolved(getattr(b, part), "count")
        if "@" in body:
            return resolve(model, f"val:{body}")
        metric, _, which = body.partition(":")
        if which == "current":
            b = model.valuation.history.get(metric)
            if b is None:
                raise UnknownRef(ref)
            return _fv(b.current, "x" if metric != "div_yield" else "pct")
        return resolve(model, f"val:{metric}:{which}")
    if head == "seg":                                      # seg:<period i>:<row i>:share_pct|revenue
        pi, si, field = (rest.split(":") + ["", "", ""])[:3]
        return resolve(model, f"seg:{ {'share_pct': 'share', 'revenue': 'revenue', 'ebit': 'ebit'}.get(field, '?') }@{pi}.{si}".replace(" ", ""))
    if head == "trade":                                    # trade:<i>:value|qty|price|pct_after
        i, _, field = rest.partition(":")
        if field == "price":
            t = model.ownership.trades[_index(ref, i, len(model.ownership.trades))]
            return Resolved(t.price, "price", "ok" if t.price is not None else "unavailable", price_unit(model))
        return resolve(model, f"trade:{field}@{i}")
    if head == "trades":                                   # trades:promoter_net|insider_net | q:<quarter>@<side> | n:<kind>
        if rest in ("promoter_net", "insider_net"):
            return resolve(model, f"trades:{rest}_value")
        if rest.startswith("q:"):
            q, _, side = rest[2:].partition("@")
            qs = model.ownership.trade_summary.by_quarter
            i = next((j for j, x in enumerate(qs) if x.quarter == q), None)
            if i is None or side not in ("promoter_net", "insider_net"):
                raise UnknownRef(ref)
            return resolve(model, f"tradeq:{side}_value@{i}")
        if rest.startswith("n:"):
            return Resolved(int((model.ownership.trade_summary.counts or {}).get(rest[2:], 0)), "count")
        raise UnknownRef(ref)
    if head == "assume":                                   # assume:<exit basis>@<rate> | exit:<basis> | start | hist:<y> | family
        a = model.valuation.assumes
        if rest == "start":
            return _fv(a.start, "x")
        if rest == "family":
            return _fv(a.family_median, "chg")
        if rest.startswith("hist:"):
            return resolve(model, f"assume:history@{rest[5:]}")
        if rest.startswith("exit:"):
            fv = (a.exits or {}).get(rest[5:])
            if fv is None:
                raise UnknownRef(ref)
            return _fv(fv, "x")
        basis_, _, rate = rest.partition("@")
        try:
            r = float(rate)
        except ValueError:
            raise UnknownRef(ref)
        i = next((j for j, x in enumerate(a.grid) if x.exit_basis == basis_ and abs(x.discount_rate - r) < 1e-9), None)
        if i is None:
            raise UnknownRef(ref)
        return resolve(model, f"assume:growth@{i}")
    if head == "amount":                                   # amount:<name>@<label>
        name, _, lab = rest.partition("@")
        xs = (model.sector_inputs.amounts if model.sector_inputs else {}).get(name)
        fv = next((x for x in xs or [] if x.period.label == lab), None)
        if fv is None:
            raise UnknownRef(ref)
        return _fv(fv, "amt", amount_unit(model))
    if head == "events":                                   # events:n:<category> | red | amber | years
        cov = model.events_coverage
        if cov is None:
            raise UnknownRef(ref)
        if rest.startswith("n:"):
            return Resolved(int((cov.counts or {}).get(rest[2:], 0)), "count")
        if rest in ("red", "amber"):
            return Resolved(getattr(cov, rest), "count")
        if rest == "years":
            return Resolved(cov.years, "num")
    raise UnknownRef(ref)


A_FORMS = ("kpimed:", "band:", "amount:", "events:")


PHASE2 = (("seg:", _segment), ("val:", _band), ("assume:", _assume), ("mgmt:", _management), ("trades:", _trade), ("tradeq:", _trade_quarter),
          ("trade:", _trade), ("move:", _move), ("rating:", _rating), ("officer:", _officer), ("ret:", _returned),
          ("stake:", _stake))


# ---------- cdeck3b (company plan section 5, phase 3): "What most investors miss" ----------
FLAG_KINDS = {"pct": "pct", "pts": "pts", "chg": "chg", "size": "size", "whole": "whole", "count": "count", "amt": "amt", "x": "x", "num": "num", "date": "date"}


def _flag(model: CompanyModel, fid: str):
    f = next((f for f in list(model.flags) + list(model.positives) if f.id == fid), None)
    if f is None:
        raise UnknownRef(fid)
    return f


def measure_kind(fv) -> str:
    from ..flags.rules import UNIT_KIND
    return UNIT_KIND.get(getattr(fv, "unit", "") or "", "num")


def _fl(model: CompanyModel, ref: str) -> Resolved:
    """"fl:value@<id>": a check's measure; "fl:median|p10|p90@<id>": its family's (no comparison: "–"); "fl:n@<id>": the family's n."""
    field, _, fid = ref[3:].partition("@")
    f = _flag(model, fid)
    if field == "value":
        if f.measure is None:
            raise UnknownRef(ref)
        kind = measure_kind(f.measure)
        return _fv(f.measure, kind, amount_unit(model) if kind == "amt" else "")
    if field in ("median", "p10", "p90"):
        if f.measure is None or f.industry is None:
            raise UnknownRef(ref)
        v = getattr(f.industry, field)
        return Resolved(v, measure_kind(f.measure), "ok" if v is not None else "unavailable")
    if field == "n":
        if f.industry is None:
            raise UnknownRef(ref)
        return Resolved(f.industry.n, "count")
    raise UnknownRef(ref)


def _flf(model: CompanyModel, ref: str) -> Resolved:
    """"flf:<slot>@<id>.<fact i>": a figure or a date the i-th fact of a check prints (its kind is the template's slot kind)."""
    from ..flags import wording as W
    slot, _, key = ref[4:].partition("@")
    fid, _, i = key.rpartition(".")
    f = _flag(model, fid)
    fa = f.facts[_index(ref, i, len(f.facts))]
    if fa.text_template_id not in W.TEMPLATES or slot not in fa.slots:
        raise UnknownRef(ref)
    k = FLAG_KINDS.get(W.kind_of(fa.text_template_id, slot, fa.slots))
    if k is None:
        raise UnknownRef(ref)
    v = fa.slots[slot]
    return Resolved(v, k, "ok" if v is not None else "unavailable", amount_unit(model) if k == "amt" else "")


def _flags_count(model: CompanyModel, ref: str) -> Resolved:
    from ..flags import rules as RL
    k = ref[6:]
    if k == "run":
        return Resolved(len(model.flags), "count")
    if k == "out":
        return Resolved(len(RL.standouts(model)), "count")
    if k == "positives":
        return Resolved(sum(1 for p in model.positives if RL.stands_out(p)), "count")
    if k in ("events", "measures", "own"):
        rules = RL.by_id()
        kind = {"events": "event", "measures": "measure", "own": "own"}[k]
        return Resolved(sum(1 for f in model.flags if (rules.get(f.id) or {}).get("kind") == kind), "count")
    if k == "compared":
        return Resolved(sum(1 for f in model.flags if f.industry is not None), "count")
    raise UnknownRef(ref)


PHASE3 = (("fl:", _fl), ("flf:", _flf), ("flags:", _flags_count))


# ---------- cdeck4b (company plan section 4 row 21, phase 4): what changed since the last deck ----------
CHG_RESULT = {"sales": "amt", "profit": "amt", "opm": "pct", "eps": "price"}
CHG_COUNTS = ("results", "promises_met", "promises_missed", "flags_new", "flags_cleared", "holding", "pledge", "ratings", "business", "total")


def _card(model: CompanyModel, ref: str) -> dict:
    c = model.changes
    if not isinstance(c, dict) or not c:
        raise UnknownRef(ref)
    return c


def _ok(v, kind: str, unit: str = "") -> Resolved:
    return Resolved(v, kind, "ok" if v is not None else "unavailable", unit)


def _changes(model: CompanyModel, ref: str) -> Resolved:
    """"chg:*": one figure or date of the model's card (model.changes), as the card holds it."""
    c = _card(model, ref)
    field, _, key = ref[4:].partition("@")
    if field in ("date", "since") and not key:
        return Resolved(c.get(field), "date", "ok" if c.get(field) else "unavailable")
    if field == "filing_date" and not key:
        f = c.get("filing") or {}
        return Resolved(f.get("date"), "date", "ok" if f.get("date") else "unavailable")
    if field in ("now", "prev", "year_ago", "qoq", "yoy"):
        row = next((x for x in ((c.get("results") or {}).get("rows") or []) if x.get("line") == key), None)
        if row is None or key not in CHG_RESULT:
            raise UnknownRef(ref)
        if field in ("qoq", "yoy"):
            pts = row.get("change_kind") == "pts"
            if not pts and RATIOS.no_change(row.get("now"), row.get("prev" if field == "qoq" else "year_ago"), row.get(field)):
                return Resolved(None, "chg", "not_meaningful")
            return _ok(row.get(field), "pts" if pts else "chg")
        kind = CHG_RESULT[key]
        return _ok(row.get(field), kind, amount_unit(model) if kind == "amt" else filed_price_unit(model) if kind == "price" else "")
    if field.startswith("hold_"):
        part = field[5:]
        row = next((x for x in ((c.get("holding") or {}).get("rows") or []) if x.get("category") == key), None)
        if row is None or part not in ("from", "to", "pts"):
            raise UnknownRef(ref)
        return _ok(row.get(part), "pts" if part == "pts" else "pct")
    if field.startswith("pledge_") and not key:
        part = field[7:]
        p = c.get("pledge")
        if not p or part not in ("from", "to", "pts"):
            raise UnknownRef(ref)
        return _ok(p.get(part), "pts" if part == "pts" else "pct")
    if field.startswith("biz_"):
        part = field[4:]
        row = next((x for x in c.get("business") or [] if x.get("id") == key), None)
        if row is None or part not in ("now", "since", "change"):
            raise UnknownRef(ref)
        if part == "change":
            return _ok(row.get("change"), "pts" if row.get("change_kind") == "pts" else "chg")
        unit = row.get("unit") or ""
        kind = fmt.kind_of(key, unit=unit)
        v = row.get("value") if part == "now" else row.get("since_value")
        return _ok(v, kind, unit if kind in ("amt", "price") else "")
    if field in ("rating_date", "promise_on"):
        xs = c.get("ratings") if field == "rating_date" else c.get("promises")
        xs = xs or []
        i = _index(ref, key, len(xs))
        v = xs[i].get("date") if field == "rating_date" else xs[i].get("said_on")
        return Resolved(v, "date", "ok" if v else "unavailable")
    raise UnknownRef(ref)


def _changes_count(model: CompanyModel, ref: str) -> Resolved:
    c = _card(model, ref)
    k = ref[5:]
    if k not in CHG_COUNTS:
        raise UnknownRef(ref)
    return Resolved(int((c.get("counts") or {}).get(k) or 0), "count")


def _per100(model: CompanyModel, ref: str) -> Resolved:
    """deck241: "per100:<part>@<year label>", "per100:all@<year label>", "per100:peers" (docs/per100: a year's sales in a hundred parts)."""
    from . import per100
    body = ref[len("per100:"):]
    if body == "peers":
        a = peer_aggregate(model, "net_margin")
        if a is None:
            raise UnknownRef(ref)
        ok = usable(model, f"co:{PEERS}:net_margin")
        return Resolved(a.value if ok else None, "price", "ok" if ok else "unavailable", coin(model)[0])
    key, _, year = body.partition("@")
    v = per100.value(model, key, year)
    if v is None:
        raise UnknownRef(ref)
    return Resolved(v, "price", "ok", coin(model)[0], whole=key == per100.ALL)


def _year_cash(model: CompanyModel, ref: str) -> Resolved:
    """rel247: "yc:<part>@<year label>": a year's cash by where it came from and where it went (docs/year_cash)."""
    from . import year_cash
    key, _, year = ref[len("yc:"):].partition("@")
    v = year_cash.value(model, key, year)
    if v is None:
        raise UnknownRef(ref)
    return Resolved(v, "amt", "ok", amount_unit(model))


def _rest_held(model: CompanyModel, ref: str) -> Resolved:
    """rel247: "ownrest:<n>": what the holders past the first n named hold together, a hundred less the n stakes filed."""
    n = ref[len("ownrest:"):]
    got = [h.pct for h in model.ownership.named[:int(n)]] if n.isdigit() else []
    if not got or len(got) != int(n) or any(p is None or p < 0 for p in got) or sum(got) >= 100:
        raise UnknownRef(ref)
    return Resolved(100.0 - sum(got), "pct")


def _years_sum(model: CompanyModel, ref: str) -> Resolved:
    """rel247: "sum:<line>@<n>y": a statement line's last n years added up (n of model/ratios.CUMULATIVE_YEARS); unavailable when a year is not stated."""
    from ..model.ratios import CUMULATIVE_YEARS
    line, _, span = ref[len("sum:"):].partition("@")
    fvs = model.statements.lines.get(line) or []
    n = next((y for y in CUMULATIVE_YEARS if span == f"{y}y"), 0)
    if line not in AMOUNT_LINES or not n or len(fvs) < n:
        raise UnknownRef(ref)
    got = [fv.value if fv.usable() else None for fv in fvs[-n:]]
    return Resolved(None if None in got else sum(got), "amt", "unavailable" if None in got else "ok", amount_unit(model))


PHASE4 = (("chg:", _changes), ("chgn:", _changes_count), ("per100:", _per100), ("yc:", _year_cash), ("ownrest:", _rest_held), ("sum:", _years_sum))


def display(model: CompanyModel, ref: str) -> str:
    r = resolve(model, ref)
    if r.kind == "count" and r.state == "ok" and model.header.region == "IN" and isinstance(r.value, (int, float)) and abs(r.value) >= 1e5:
        return fmt.count_in(r.value)
    return fmt.show(r.value, r.kind, r.state, r.unit or (amount_unit(model) if r.kind == "amt" else ""), r.whole)


def value(model: CompanyModel, ref: str):
    try:
        return resolve(model, ref).value
    except UnknownRef:
        return None


def usable(model: CompanyModel, ref: str) -> bool:
    """Whether the id resolves to a plain value (a section or a headline built on it may be shown)."""
    try:
        r = resolve(model, ref)
    except UnknownRef:
        return False
    return r.value is not None and r.state == "ok"


def model_count(model: CompanyModel, key: str, v) -> int | None:
    """C4 (gates/consistency): the model's value of a count the document prints (its spec.counts), read through the count's own ref."""
    ref = v.get("ref") if isinstance(v, dict) else None
    if not ref:
        return None
    got = value(model, ref)
    try:
        return None if got is None else int(got)
    except (TypeError, ValueError):
        return None
