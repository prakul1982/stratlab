"""E: each section's headline: rule-written words with {slot}s the model fills (plan 3.1 stage E: figure-free text, numbers from {agg:id}
slots). A headline is the first of its section's templates whose every slot has a plain value, so it is always whole, never prints a dash
for the number it was built around, and every number in it is a span naming its model id (C1). A series headline names the series' last
point (C3). The last template of every section has no slot at all, so a section always has a headline.

Templates take <NAME> tokens (a layer id <L>, a series label <LAST>, a quarter <Q>) filled before the slots (text.params). The words are
the same for every theme: a change here is global, never per theme or company."""
from __future__ import annotations

from ..contracts import ThemeModel
from ..docs import refs
from . import text as T
from .layer_text import counted_whole

N = "{agg:theme:members:count|company|companies}"
P = "{agg:model:layers|part|parts}"
PM = "{agg:model:layers|part makes up|parts make up}"      # polish171: "1 part makes up", never "1 part make up"
PMI = "{agg:model:layers|part makes it up|parts make it up}"
# vet round 2: every page counts the parts one way, "10 parts make up FMCG, 6 with companies counted"; the clause is dropped when every part
# shown has a company counted
WITH = ", {agg:model:layers:counted} with companies counted"

TEMPLATES: dict[str, list[str]] = {
    # polish171 (live hospitals: "7 parts make it up, 4 with companies counted; 50 companies counted..."): the cover leads with its finding,
    # the companies counted and their size; the parts follow it (every page counts them one way, vet round 2), and the parts with no
    # company counted are said under the findings and on the value chain's page
    "cover": [f"{{theme}}: {N} <WHOLE>, with revenue of {{agg:theme:revenue:sum}} and a market value of {{agg:theme:cap:sum}}; {PMI}{WITH}",
              f"{{theme}}: {N} <WHOLE>, with revenue of {{agg:theme:revenue:sum}}; {PMI}{WITH}",
              f"{{theme}}: {N} counted; {PMI}{WITH}",
              "{theme}: the companies, the parts they make up and their figures"],
    "how_to_read": ["How to read this document: what is counted, what each mark means and the source of each figure"],
    "findings": ["What the figures show: the largest part, the margins, the valuation and the questions they raise"],
    "value_chain": [f"{PM} {{theme}}{WITH}; the largest by revenue is {{layer:<L>}}, its companies' {{agg:layer:<L>:revenue:sum}} <WHOLE>",
                    f"{PM} {{theme}}{WITH}; {N} counted",
                    "The parts that make up the theme"],
    "layer": ["In {layer:<L>}, {name:<S>} leads with {agg:co:<S>:share:<L>} of its companies' {agg:layer:<L>:revenue:sum} revenue, <WHOLE>; their median "
              "EBITDA margin is {agg:layer:<L>:ebitda:median}",
              "In {layer:<L>}, {name:<S>} leads with {agg:co:<S>:share:<L>} of its companies' {agg:layer:<L>:revenue:sum} revenue, <WHOLE>; their median "
              "return on assets is {agg:layer:<L>:roa:median}",
              "{layer:<L>}: {agg:layer:<L>:members:count|company|companies}, revenue {agg:layer:<L>:revenue:sum}, median EBITDA margin "
              "{agg:layer:<L>:ebitda:median}",
              "{layer:<L>}: {agg:layer:<L>:members:count|company|companies}, revenue {agg:layer:<L>:revenue:sum}, median return on assets "
              "{agg:layer:<L>:roa:median}",
              "{layer:<L>}: {agg:layer:<L>:members:count|company|companies}, revenue {agg:layer:<L>:revenue:sum}",
              "{layer:<L>}: {agg:layer:<L>:members:count|company|companies}",
              "{layer:<L>}: its companies"],
    # ov r1: a total that lacks some of the part's companies is said as those companies'
    "layer_some": ["In {layer:<L>}, {agg:layer:<L>:revenue:sum#n} of {agg:layer:<L>:revenue:sum#of} companies have a revenue figure, {agg:layer:<L>:revenue:sum} together",
                   "{layer:<L>}: its companies"],
    # ov r1 (Airlines and travel: "the widest margin is in" a part at 6.5%, beside one of a single company at 38.9%): a part with too few companies for a median is not in it
    "economics_some": ["Of the parts with enough companies for a median, {layer:<B>} has the widest EBITDA margin: {agg:layer:<B>:ebitda:median} against "
                       "{agg:theme:ebitda:median} for the companies counted that file it",
                       "Of the parts with enough companies for a median, {layer:<B>} has the best return on assets: {agg:layer:<B>:roa:median} against "
                       "{agg:theme:roa:median} for the companies counted that file it"],
    "economics_one": ["In {layer:<B>}, the {agg:layer:<B>:roa:median#n|company|companies} with the figure earn a median return on assets of {agg:layer:<B>:roa:median}",
                      "How the parts earn: margins and returns, part by part"],
    "economics": ["The widest margin is in {layer:<B>}: a median EBITDA margin of {agg:layer:<B>:ebitda:median} against "
                  "{agg:theme:ebitda:median} for the companies counted that file it",
                  "The best return on assets is in {layer:<B>}: a median of {agg:layer:<B>:roa:median} against "
                  "{agg:theme:roa:median} for the companies counted that file it",
                  "The same companies' EBITDA margin together was {agg:theme:ebitda:series@<LAST>} in <LAST>; the median company's is "
                  "{agg:theme:ebitda:median}",
                  "Median EBITDA margin {agg:theme:ebitda:median}; the companies together earn {agg:theme:ebitda:weighted} of revenue",
                  "Median EBITDA margin {agg:theme:ebitda:median}",
                  "Median net margin {agg:theme:net:median}",
                  "How the parts earn: margins and returns, part by part"],
    # deck241: the map of every company's market value (docs/sections/pictures)
    "value_map": ["The three largest companies hold {agg:theme:cap:top3} of the market value of {theme}",
                  "Where the market value of {theme} sits: {agg:pic:capn|company|companies}, {agg:theme:cap:sum} together",
                  "Where the market value of {theme} sits: {agg:pic:capn|company|companies} by size"],
    "size_valuation": ["The three largest companies hold {agg:theme:cap:top3} of the {agg:theme:cap:sum} market value; the "
                       "{agg:theme:pe:median#n|company|companies} with a P/E have a median of {agg:theme:pe:median}",
                       "Market value {agg:theme:cap:sum}; the three largest hold {agg:theme:cap:top3} of it; median P/E "
                       "{agg:theme:pe:median} of the {agg:theme:pe:median#n|company|companies} with one",
                       "Market value {agg:theme:cap:sum}; median P/E {agg:theme:pe:median} of the {agg:theme:pe:median#n|company|companies} "
                       "with one",
                       "The three largest companies hold {agg:theme:cap:top3} of the {agg:theme:cap:sum} market value",
                       "Median P/E {agg:theme:pe:median} of the {agg:theme:pe:median#n|company|companies} with one",
                       "Size and valuation, part by part"],
    # deck241: after the map of the market value, whose title is who holds most of it (never the same finding on two pages)
    "size_valuation_mapped": ["Median P/E {agg:theme:pe:median} of the {agg:theme:pe:median#n|company|companies} with one; the "
                              "{agg:theme:cap:sum#n|company|companies} with a market value are worth {agg:theme:cap:sum} together",
                              "Median P/E {agg:theme:pe:median} of the {agg:theme:pe:median#n|company|companies} with one",
                              "The {agg:theme:cap:sum#n|company|companies} with a market value are worth {agg:theme:cap:sum} together", "Size and valuation, part by part"],
    "quarter": ["Revenue of the same {agg:theme:quarter_sales:series#n|company|companies}, of {agg:theme:members:count} counted, was {agg:theme:quarter_sales:series@<LAST>} in the quarter to <LAST>",
                "The latest quarters of the same companies"],
    "sector_lens": ["The busiest quarter is <MONTHS>, with {agg:lens:seasonality:<Q>} of a year's revenue for the median of "
                    "{agg:lens:seasonality:n|company|companies}",
                    "Capital spending takes {agg:lens:capex_intensity} of revenue for the median company",
                    "The three largest companies hold {agg:theme:cap:top3} of the market value; the median ROCE is {agg:theme:roce:median}",
                    "The median ROCE is {agg:theme:roce:median} and the median company turns {agg:theme:cfo_to_profit:median} of its "
                    "profit into cash",
                    "The median return on assets is {agg:theme:roa:median} and the median gross NPA {agg:theme:gnpa:median}",
                    "The measures of this business: seasonality, capital spending and who leads each part"],
    "balance": ["{agg:theme:debt_equity_above_1:count|company owes more than its|companies owe more than their} equity, of "
                "{agg:theme:debt_equity_above_1:count#of} with the figure; median debt to equity {agg:theme:debt_equity:median}",
                "Median debt to equity {agg:theme:debt_equity:median}",
                "Balance sheets: debt, interest cover and cash from operations"],
    "balance_none": ["Of the {agg:theme:debt_equity_above_1:count#of|company|companies} with the figure, none owes more than its equity; median "
                     "debt to equity {agg:theme:debt_equity:median}",
                     "Median debt to equity {agg:theme:debt_equity:median}",
                     "Balance sheets: debt, interest cover and cash from operations"],
    # polish171: the date is the company's own close (the theme's price date is said in the source line; a company's close may be older)
    "price": ["At its close of {agg:co:<S>:close_date}, the largest company by market value, {name:<S>}, trades at {agg:co:<S>:pe} its "
              "earnings",
              "Latest closes, to {agg:header:prices_as_of}", "Prices"],
    "price_next": ["At its close of {agg:co:<S>:close_date}, {name:<S>}, the largest company by market value with a P/E, trades at {agg:co:<S>:pe} "
                   "its earnings", "Latest closes, to {agg:header:prices_as_of}", "Prices"],
    "ownership_next": ["Promoters hold {agg:co:<S>:holding:promoter} of {name:<S>}, the largest company by market value with its holdings on file",
                       "Who owns the companies: promoters, foreign and domestic institutions", "Ownership"],
    "ownership": ["Promoters hold {agg:co:<S>:holding:promoter} of {name:<S>}, the largest company by market value",
                  "Who owns the companies: promoters, foreign and domestic institutions", "Ownership"],
    "claims": ["{agg:claims:tailwinds|tailwind|tailwinds} and {agg:claims:risks|risk|risks}, {agg:claims:dated} of them with a dated source",
               "Tailwinds and risks"],
    "events": ["The first dated event of the companies counted: {name:<S>} on {agg:co:<S>:event:<I>:date}",
               "Results due and filed, and other dated events of the companies counted", "Events"],
    "appendix": ["Every company's figures, as filed, with the state of each", "Appendix"],
    # the guide
    "money_flow": ["How money moves between the actors of {theme}", "How the money moves"],
    "lanes": [f"{P}{WITH}, and the largest companies of each", "The parts and their largest companies"],
    "earns": ["How each part earns, step by step", "How each part earns"],
    # the lens sections lead with how many of the family's measures the model holds (lens/library: C4, every surface prints these counts)
    "lens_some": ["The industry has {agg:lens:kpis_populated:count#of|measure|measures} of its own: {agg:lens:kpis_populated:count} found, "
                  "{agg:lens:kpis_not_disclosed:count} not found in what we have read"],
    "lens_all": ["The industry has {agg:lens:kpis_populated:count#of|measure|measures} of its own, every one found"],
    "lens_none": ["The industry has {agg:lens:kpis_populated:count#of|measure|measures} of its own, none of them found so far"],
    "numbers": ["The measures that matter for this business, and where the companies stand", "The numbers that matter"],
    "lens_means": ["What each of the {agg:lens:kpis_populated:count#of|measure|measures} means; "
                   "{agg:lens:kpis_populated:count} of them found for the companies counted",
                   "What each measure of the business means"],
    # lens174: a family reading more measures than the page has cards for (the others named under them)
    "lens_means_main": ["What the main measures mean; {agg:lens:kpis_populated:count} of the "
                        "{agg:lens:kpis_populated:count#of|measure|measures} of the industry found so far",
                        "What the main measures of the business mean"],
    "lens_means_none": ["What each of the {agg:lens:kpis_populated:count#of|measure|measures} means", "What each measure of the business means"],
    "lens_means_main_none": ["The business is read by {agg:lens:kpis_populated:count#of|measure|measures}: what the main ones mean",
                             "What the main measures of the business mean"],
    "costs": ["Where the money goes: the main costs of a typical company", "Costs"],
    "drivers": ["What moves the industry, in general", "Drivers"],
    "rules": ["Regulators and rules in force on {agg:header:built_at}", "Regulators and rules"],
    "industry_figures": [f"The industry in figures: {N}, revenue {{agg:theme:revenue:sum}}, median EBITDA margin {{agg:theme:ebitda:median}}",
                         f"The industry in figures: {N}, revenue {{agg:theme:revenue:sum}}",
                         f"The industry in figures: {N}",
                         "The industry in figures"],
    "questions": ["Questions to ask when reading a company of this industry", "Questions"],
    "glossary": ["The industry's own words", "Glossary"],
}


def headline(kind: str, model: ThemeModel, **params) -> list[dict]:
    """The section's headline as spans (text.fill): the first template whose every slot resolves; the slot-free last one otherwise."""
    from ..docs import refs
    if kind in ("lens_means", "lens_means_main") and refs.value(model, "lens:kpis_populated:count") == 0:
        kind += "_none"          # ov r1 ("the companies counted disclose 0 of the 9 measures"): what was not found is not what they do not disclose
    params = {"WHOLE": counted_whole(model, params.get("L") if params.get("L") in {x.def_.id for x in model.layers} else None), **params}
    templates = TEMPLATES.get(kind, [kind.replace("_", " ").capitalize()])
    if refs.value(model, "model:layers") == refs.value(model, "model:layers:counted"):
        templates = [t.replace(WITH, "") for t in templates]
    if kind == "claims" and refs.value(model, "claims:dated") == 0:
        templates = [t.replace(", {agg:claims:dated} of them with a dated source", ", none with a dated source") for t in templates]  # not "0 of them"
    for t in templates:
        got = T.fill(T.params(t, **params), model)
        if got and "<" not in T.joined(got) and not thin(model, got):
            return got
    return [{"text": kind.replace("_", " ").capitalize()}]


def thin(model: ThemeModel, spans: list[dict]) -> bool:
    """design round 3 (D8): whether a filled headline generalises from a subset: it cites a figure of under two thirds of the companies
    it could cover and says nowhere whose it is, or says "all the companies" over a figure some lack."""
    from ..gates.design import scope_findings
    return bool(scope_findings(model, "", spans))


def last_label(model: ThemeModel, series_id: str) -> str | None:
    """The label of a series' last point with a value (C3: the headline names it)."""
    s = model.series.get(series_id)
    pts = [p for p in (s.points if s else []) if p.value is not None]
    return pts[-1].label if pts else None


# rel236 (the live Paper and Paperboard page: "The busiest quarter is Q3", July to September, read as October to December by readers whose
# year starts in April): a quarter of the calendar year is said by its months, never by a number
QUARTER_MONTHS = {"Q1": "January to March", "Q2": "April to June", "Q3": "July to September", "Q4": "October to December"}
QUARTER_SHORT = {"Q1": "Jan-Mar", "Q2": "Apr-Jun", "Q3": "Jul-Sep", "Q4": "Oct-Dec"}


def season_headline(model: ThemeModel) -> list[dict]:
    """The sector lens's headline with the busiest quarter by its months: every page that says it."""
    q = busiest_quarter(model) or "-"
    return headline("sector_lens", model, Q=q, MONTHS=QUARTER_MONTHS.get(q, q))


def seasons(model: ThemeModel) -> dict:
    """The quarters' shares of a year, where the companies with a year of quarters are enough for a median: three or more, and no small part of the theme
    (refs.thin, the rule of every other median). Every page and title reads them here. ov r1 round 41 (Textiles, 329 companies: "The busiest quarter is
    January to March ... for the median of 2 companies", on a deck whose method says that fewer than three print no median)."""
    from ..model.aggregates import speaks_for_few
    s, line = model.lens.seasonality, model.series.get("theme:quarter_sales:series")
    every = {x for layer in model.layers for x in layer.members}
    few = line is not None and speaks_for_few(line.members, every, {x: getattr(refs.company_figure(model, x, "revenue"), "value", None) for x in every})
    return {} if (s.get("n") or 0) < refs.MEDIAN_MIN_N or few else s


def busiest_quarter(model: ThemeModel) -> str | None:
    q = {k: v for k, v in seasons(model).items() if k.startswith("Q") and isinstance(v, (int, float))}
    return max(sorted(q), key=lambda k: q[k]) if q else None


def largest_layer(model: ThemeModel) -> str | None:
    """The largest part by revenue, of every part with a company counted (rel236: a part of two companies has its total too). None where companies of several businesses,
    listed together, have more than any part: "the largest" beside their bar is not true, and they are no part to name."""
    at = {x.def_.id: refs.value(model, f"layer:{x.def_.id}:revenue:sum") for x in model.layers}
    at = {k: v for k, v in at.items() if isinstance(v, (int, float))}
    best = max(at, key=at.get, default=None)
    return best if best and not next(x for x in model.layers if x.def_.id == best).def_.no_business() else None


def _counted(model: ThemeModel) -> list[str]:
    return [s for x in model.layers for s in x.members]


def layer_leader(model: ThemeModel, lid: str) -> str | None:
    """The company with the largest share of a part's revenue (lens peer shares), when its share is a plain value."""
    for p in (model.lens.peer_shares.get(lid) or [])[:1]:
        if isinstance(refs.value(model, f"co:{p['symbol']}:share:{lid}"), (int, float)):
            return p["symbol"]
    return None


BEST_MIN_N = 3          # design round 3: companies a part's median needs to lead a title


def chart_margin(model: ThemeModel) -> str:
    """design round 3: the one margin the parts' chart shows: the one more counted parts have a median of; a tie goes to the return on
    assets when any part is a lender's."""
    def n(k):
        return sum(1 for x in model.layers if x.members and isinstance(refs.value(model, f"layer:{x.def_.id}:{k}:median")
                                                                       if f"layer:{x.def_.id}:{k}:median" in model.aggregates else None, (int, float)))
    e, r = n("ebitda"), n("roa")
    lender = any(f"layer:{x.def_.id}:nii_assets:median" in model.aggregates for x in model.layers if x.members)
    return "roa" if r > e or (r == e and r and lender) else "ebitda"


def best_layer(model: ThemeModel) -> str | None:
    """The part with a page of its own's widest median EBITDA margin (else return on assets), among parts with a median."""
    for k in (chart_margin(model),):          # design round 3: the measure the parts' chart shows
        best = None
        for x in model.layers:
            a = model.aggregates.get(f"layer:{x.def_.id}:{k}:median")
            v = refs.value(model, a.id) if a is not None else None
            # design round 3: a part's median of one or two companies is no finding about the part
            if isinstance(v, (int, float)) and a.n >= BEST_MIN_N and (best is None or v > best[0]):
                best = (v, x.def_.id)
        if best:
            return best[1]
    return None


def _most_told(model: ThemeModel, k: str) -> str | None:
    """The part whose median of `k` the most companies make."""
    told = [(a.n, x.def_.id) for x in model.layers if (a := model.aggregates.get(f"layer:{x.def_.id}:{k}:median")) is not None and refs.usable(model, a.id)]
    return max(told)[1] if told else None


def _part_with_no_median(model: ThemeModel) -> bool:
    k = chart_margin(model)
    aggs = [model.aggregates.get(f"layer:{x.def_.id}:{k}:median") for x in model.layers if x.members]
    return any(a is None or not a.n or a.n < BEST_MIN_N or refs.value(model, a.id) is None for a in aggs)


def largest_company(model: ThemeModel, key: str) -> str | None:
    """The largest counted company by market value that has `key` as a plain value."""
    def cap(s):
        v = refs.value(model, f"co:{s}:cap") if refs.usable(model, f"co:{s}:cap") else None
        return v if isinstance(v, (int, float)) else -1.0
    for s in sorted(_counted(model), key=lambda s: (-cap(s), s)):
        if refs.usable(model, f"co:{s}:{key}") and isinstance(refs.value(model, f"co:{s}:{key}"), (int, float)) and cap(s) >= 0:
            return s
    return None


def first_event(model: ThemeModel) -> tuple[str, int] | None:
    counted = set(_counted(model))
    got = sorted((e.get("date"), s, i) for s in model.events if s in counted for i, e in enumerate(model.events[s]) if e.get("date"))
    return (got[0][1], got[0][2]) if got else None


def for_section(kind: str, model: ThemeModel, layer_id: str | None = None) -> list[dict]:
    """The headline of one section kind, its <NAME> tokens worked out from the model."""
    p: dict = {}
    if kind == "layer" and layer_id:
        p["L"] = layer_id
        p["S"] = layer_leader(model, layer_id) or "-"
        if refs.short_of_revenue(model, layer_id) > 1:
            return headline("layer_some", model, **p)
    elif kind == "economics":
        p["B"] = best_layer(model) or "-"
    elif kind == "price":
        p["S"] = largest_company(model, "pe") or "-"
        # ov252 (US regional banks: "the largest company by market value, PNC", with Capital One above it in the same page's table)
        kind = "price" if p["S"] in ("-", largest_company(model, "cap")) else "price_next"
    elif kind == "ownership":
        p["S"] = largest_company(model, "holding:promoter") or "-"
        kind = "ownership" if p["S"] in ("-", largest_company(model, "cap")) else "ownership_next"
    elif kind == "events":
        ev = first_event(model)
        p["S"], p["I"] = ev if ev else ("-", "-")
    elif kind == "value_chain":
        p["L"] = largest_layer(model) or "-"
    if kind == "economics":
        # round 42 (IN Non-bank lenders: "Median net margin 16.5%" over one part's return on assets, on a page with no net margin): so too where the
        # theme's own median return is of too few companies to set the part's against
        roa = chart_margin(model) == "roa"
        if roa and (p["B"] == "-" or not refs.usable(model, "theme:roa:median")) and (one := _most_told(model, "roa")):          # ov r1: "Median net margin" over a chart of the return on assets
            return headline("economics_one", model, **{**p, "B": one})
        p["LAST"] = last_label(model, "theme:ebitda:series") or "-"
        if p["B"] != "-" and _part_with_no_median(model):
            got = headline("economics_some", model, **p)
            if any(s.get("ref") for s in got):
                return got
    elif kind == "quarter":
        p["LAST"] = last_label(model, "theme:quarter_sales:series") or "-"
    elif kind == "sector_lens":
        p["Q"] = busiest_quarter(model) or "-"
        p["MONTHS"] = QUARTER_MONTHS.get(p["Q"], p["Q"])
    if kind in ("sector_lens", "numbers"):
        pop, nd = refs.value(model, "lens:kpis_populated:count"), refs.value(model, "lens:kpis_not_disclosed:count")
        if pop is not None and nd is not None:
            got = headline("lens_all" if not nd else "lens_none" if not pop else "lens_some", model)
            if any(s.get("ref") for s in got):
                return got
    if kind == "balance" and refs.value(model, "theme:debt_equity_above_1:count") == 0:
        kind = "balance_none"
    return headline(kind, model, **p)
