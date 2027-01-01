"""F: a printed number's model id, and the one way from an id to its display string (C1: every number printed maps to a model id; C2: the
same id prints the same string everywhere).

Ids (what a cell's or span's "ref" holds):
- an aggregate id, as model/aggregates.py writes it: "theme:ebitda:median", "layer:<id>:revenue:sum", "theme:cap:top3";
  "<aggregate id>#n" | "#of" | "#min" | "#max" | "#p10" | "#p90" | "#cover" for its counts and extra values;
- "<series id>@<label>": one point of a series ("theme:ebitda:series@Mar 2026"); "<series id>#n": the companies whose figures it adds;
- "co:<SYM>:<key>": one company's figure as the model holds it (its state prints: n.m., n.a., n.c.),
  "co:<SYM>:<key>:note": the note of a marked figure, "co:<SYM>:close", "co:<SYM>:close_date",
  "co:<SYM>:share:<layer id>" (its share of its layer's revenue, model.lens.peer_shares);
- "co:<SYM>:counted:<revenue|cap>": what the totals take for a company counted by one of its businesses (model/build.by_segment);
- "header:prices_as_of" | "header:figures_as_of": the model's dates;
- "model:layers": the layers shown; "model:layers:counted": those with a company counted; "model:listed": members listed, never counted; "model:listed:<layer id>": those of one layer;
  "model:abroad": the companies counted that are based abroad and listed in the US;
- "co:<SYM>:kpi:<family>:<kpi id>": one company's value of a lens measure (design round 2);
- "co:<SYM>:hist:<metric>:<label>": one year of its stored history (sales, profit, ebitda %, net %, debt, cfo, capex_pct_sales);
- "co:<SYM>:event:<i>:date": the date of its i-th event (model.events); "co:<SYM>:holding:<promoter|fii|dii|period_end>": its latest
  shareholding;
- "claims:tailwinds" | "claims:risks" | "claims:dated" | "claims:shown": how many the documents show, and how many of those with a dated
  source (lens/claims over model.claims, judged on the build day, C4);
- "header:built_at": the day the documents are made for;
- "claim:<tailwinds|risks>:<i>:at": the date of the dated source of the i-th claim shown;
- "lens:seasonality:Q1".."Q4", "lens:seasonality:n", "lens:capex_intensity";
- "pic:..." and "mkt:...": the large pictures' arithmetic over these figures and the attached prices (docs/derived.py).
`resolve` reads only the model (and claims.select, itself pure), so a reproduce check is: display(model, ref) == the printed text."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ...intel.theme_data import MARGIN_MAX
from ..contracts import FigureValue, ThemeModel
from . import fmt


@dataclass(frozen=True)
class Resolved:
    value: object
    kind: str
    state: str = "ok"
    unit: str = ""
    whole: bool = False


class UnknownRef(KeyError):
    pass


def _whole(model: ThemeModel, xs) -> bool:
    """Whether the margins are stored in whole points, as India's tables state them. A US margin is worked out from the filing: one that comes to 7.0%
    is 7.0%, never "7%" in a column of one decimal (Semiconductors, December 2026)."""
    xs = [x for x in xs if x is not None]
    return model.header.region != "US" and bool(xs) and all(float(x) == int(float(x)) for x in xs)


def no_margin(metric: str, v) -> bool:
    """Whether a year's margin is beyond ±100% of its revenue: n.m. in a table, and never a point of a line."""
    return metric in ("ebitda", "net") and isinstance(v, (int, float)) and abs(v) > MARGIN_MAX


def company_figure(model: ThemeModel, sym: str, key: str) -> FigureValue | None:
    mc = model.companies.get(sym)
    f = mc.figures if mc else None
    if f is None:
        return None
    return f.figures.get(key) or f.lender.get(key) or f.insurer.get(key) or f.us.get(key)


MEDIAN_MIN_N = 3          # polish171: the house rule: a median of fewer companies is never printed
RANGE_PCT = 100.0         # a percentage beyond this either way (a margin, a return) is out of range
RANGE_X = 1000.0          # a multiple beyond this is


def out_of_range(v, kind: str, flags=()) -> bool:
    """polish171 (live hospitals: Soni Medicare's ROE "−10,880.0%"): whether a figure under check is printed as n.m. rather than its
    number: an invalid calculation, or a percentage beyond ±RANGE_PCT, or a multiple beyond RANGE_X. Its note stays."""
    if list(flags or [])[:1] == ["invalid"]:
        return True
    if not isinstance(v, (int, float)):
        return False
    return (kind in ("pct", "chg") and abs(v) > RANGE_PCT) or (kind == "x" and abs(v) > RANGE_X)


def thin(model: ThemeModel, a) -> bool:
    """Whether a median is of too few companies to print: under MEDIAN_MIN_N of them (polish171), or a few that are a small part of the group
    (Release 236: model/aggregates.speaks_for_few, by revenue). The page, deck, PDF, Excel and guide all ask here."""
    from ..model.aggregates import speaks_for_few
    # ov r1 (US REITs: "running costs, leaving an EBITDA margin of 11.9%" beside $244.0 bn of revenue, the margin of the one company of 196 that files
    # its EBITDA): the companies' margin together is held to the same rule as a median
    if a is None or a.method not in ("median", "weighted") or a.value is None:
        return False
    if 0 < int(a.n or 0) < MEDIAN_MIN_N:
        return True
    if not a.of or a.n * 2 >= a.of:
        return False
    syms = {*a.members, *(x.symbol for x in a.excluded)}
    return speaks_for_few(a.members, syms, {s: getattr(company_figure(model, s, "revenue"), "value", None) for s in syms})


def of_few(model: ThemeModel, ref: str) -> bool:
    """Whether a part's median the model does not hold is one of too few companies: one or two of the part's have the figure."""
    m = re.fullmatch(r"layer:([^:#]+):([^:#]+):median", ref)
    part = next((x for x in model.layers if x.def_.id == m.group(1)), None) if m else None
    figs = [company_figure(model, s, m.group(2)) for s in part.members] if part else []
    return 0 < sum(1 for f in figs if f is not None and f.usable()) < MEDIAN_MIN_N


def short_of_revenue(model: ThemeModel, lid: str) -> int:
    """How many of a part's companies have a revenue figure when not all of them do, else 0. ov r1 (India's Real estate: "Property Share Investment Trust has
    50.5% of the sales of Rent-yielding commercial property trusts", two small trusts of seven, the three largest with no figure): a share of a part's
    revenue is then a share of those companies' and says so, wherever it is printed."""
    a = model.aggregates.get(f"layer:{lid}:revenue:sum")
    return int(a.n) if a is not None and a.of and a.n < a.of else 0


def abroad_counted(model: ThemeModel) -> list[str]:
    """The companies counted that are listed in the US and based abroad (their membership's reason says so: universe/roles.decide)."""
    from ...intel.theme_data import ABROAD_COUNTED
    return sorted({s for x in model.layers for s in x.members
                   if any(str(r).startswith(ABROAD_COUNTED) for r in model.companies[s].decision.reasons)})


def _agg(model: ThemeModel, ref: str) -> Resolved:
    base, _, part = ref.partition("#")
    a = model.aggregates.get(base)
    if a is None:
        raise UnknownRef(ref)
    if part in ("n", "of"):
        return Resolved(getattr(a, part), "count")
    kind = fmt.kind_of(a.metric, a.method, a.unit)
    if part:
        if part not in a.extra:
            raise UnknownRef(ref)
        if part == "cover":
            return Resolved(a.extra[part], "pct")
        v = a.extra[part]
        whole = a.metric == "ebitda" and _whole(model, [v])
        return Resolved(v, kind, unit=a.unit, whole=whole)
    if thin(model, a):
        # polish171 (live hospitals: "bed occupancy median 68.0%" of 1 of 50): a median needs MEDIAN_MIN_N companies; under that it prints
        # "too few" everywhere (the companies' own figures are printed where a page lists them), and no page reads it as a value
        return Resolved(None, kind, "too_few", unit=a.unit)
    if a.method == "growth" and a.value is None and a.n:
        # ov r37 (US Cybersecurity: "–", not stored, for the growth of a part whose Zscaler and Cloudflare print theirs four pages on): some of the
        # part's companies have both years, too little of its revenue to speak for it (aggregates.GROWTH_COVER)
        return Resolved(None, kind, "too_few", unit=a.unit)
    if a.metric == "cap" and base.endswith(":cap:top3") and (total := model.aggregates.get(base[:-5] + ":sum")) is not None and not total.complete:
        # a share of a total that lacks a large company is no share of the theme (the Gold miners deck said "the three largest hold 46.4%" on one page
        # and "no share of it is stated" on another): it is stated nowhere
        return Resolved(None, kind, "unavailable", unit=a.unit)
    whole = False
    if a.metric == "ebitda" and a.method in ("median", "min", "max"):
        whole = _whole(model, [(company_figure(model, s, "ebitda") or FigureValue(key="ebitda")).value for s in a.members])
    return Resolved(a.value, kind, unit=a.unit, whole=whole)


def resolve(model: ThemeModel, ref: str) -> Resolved:
    if ref.startswith(("pic:", "mkt:")):         # deck241: a large picture's own arithmetic over the model's figures (docs/derived.py)
        from . import derived
        return derived.resolve(model, ref)
    if "@" in ref:
        sid, _, lab = ref.partition("@")
        s = model.series.get(sid)
        if s is None:
            raise UnknownRef(ref)
        p = next((p for p in s.points if p.label == lab), None)
        if p is None:
            raise UnknownRef(ref)
        kind = "pct" if s.unit == "%" else "amt"
        return Resolved(p.value, kind, unit=s.unit or _amount_unit(model))
    if ref.endswith(":series#n"):
        if (s := model.series.get(ref[:-2])) is None:
            raise UnknownRef(ref)
        return Resolved(s.n, "count")
    if ref.startswith("co:"):
        _, sym, key = ref.split(":", 2)
        mc = model.companies.get(sym)
        if mc is None:
            raise UnknownRef(ref)
        f = mc.figures
        if key == "close":
            return Resolved(f.close.price if f else None, "price", unit="$" if mc.company.region == "US" else "₹")
        if key == "close_date":
            return Resolved(f.close.date if f else None, "date")
        if key.startswith("event:"):
            _, i, field = (key.split(":") + ["", ""])[:3]
            evs = model.events.get(sym) or []
            if not i.isdigit() or int(i) >= len(evs) or field != "date":
                raise UnknownRef(ref)
            return Resolved(evs[int(i)].get("date"), "date")
        if key.startswith("holding:"):
            part = key.split(":", 1)[1]
            hs = sorted((f.shareholding if f else []), key=lambda h: h.period_end)
            if not hs or part not in ("promoter", "fii", "dii", "period_end"):
                raise UnknownRef(ref)
            v = getattr(hs[-1], part)
            return Resolved(v, "month" if part == "period_end" else "pct")
        if key.startswith("hist:"):                  # design round 2: one year of a company's stored history ("co:<SYM>:hist:sales:Mar 2026")
            _, metric, lab = (key.split(":", 2) + ["", ""])[:3]
            h = next((x for x in ((f.history or {}).get(metric) or [] if f else []) if x.period and x.period.label == lab), None)
            if h is None:
                raise UnknownRef(ref)
            pct = metric in ("ebitda", "net", "capex_pct_sales", "roa", "gnpa", "nnpa", "roe")
            # ov r1 round 41 (Indian Card Clothing: a line to 220% of revenue beside "n.m.: a margin beyond plus or minus one hundred per cent"): a past year too
            return Resolved(h.value, "pct" if pct else "amt", "not_meaningful" if no_margin(metric, h.value) else h.state, None if pct else _amount_unit(model),
                            whole=metric == "ebitda" and _whole(model, [h.value]))
        if key.startswith("kpi:"):                   # design round 2: one company's value of a lens measure ("co:<SYM>:kpi:<family>:<kpi id>")
            from ..lens import library as LIB
            _, fam, kid = (key.split(":", 2) + ["", ""])[:3]
            sp = LIB.get(fam)
            k = next((x for x in (sp.kpis if sp else ()) if x.id == kid), None)
            if k is None:
                raise UnknownRef(ref)
            k = LIB.local_kpi(k, model.header.region)          # Release 262: in the theme's money, as the median beside it (a US order book read "₹3.40 lakh cr")
            fv = LIB.figure_of(f, k)
            kind = fmt.kind_of(kid, "", k.unit)
            if fv is None:
                return Resolved(None, kind, "unavailable")
            return Resolved(fv.value, kind, fv.state, k.unit)          # printed as the family's median of it prints
        if key.startswith("share:"):
            lid = key.split(":", 1)[1]
            got = next((x["share"] for x in model.lens.peer_shares.get(lid) or [] if x.get("symbol") == sym), None)
            return Resolved(got, "pct")
        if key in ("counted:revenue", "counted:cap"):
            from ..model.build import by_segment
            got = by_segment(model).get(sym)
            if got is None:
                raise UnknownRef(ref)
            v = got[1 if key == "counted:revenue" else 2]
            return Resolved(v, "amt", "ok" if v is not None else "unavailable", _amount_unit(model))
        from ..figures import marks
        if key.endswith(":note"):                   # f4 round 2: the note printed with a marked figure ("co:<SYM>:<key>:note")
            fv = company_figure(model, sym, key[:-5])
            if fv is None or not marks.mark_of(fv):
                raise UnknownRef(ref)
            return Resolved(marks.note_of(fv), "text")
        fv = company_figure(model, sym, key)
        if fv is None:
            return Resolved(None, fmt.kind_of(key), "unavailable")
        kind = fmt.kind_of(key, unit=fv.unit)
        code = marks.mark_of(fv)
        state = "not_meaningful" if code in ("check", "unreconciled") and out_of_range(fv.value, kind, fv.flags) else fv.state          # ov r1: "−17,954.6%", not reconciled, too
        return Resolved(fv.value, kind, state, fv.unit, whole=key == "ebitda" and _whole(model, [fv.value]))
    if ref.startswith("header:"):
        v = getattr(model.header, ref.split(":", 1)[1], None)
        return Resolved(v, "date")
    if ref == "model:layers":
        return Resolved(len([x for x in model.layers if x.members or x.adjacent]), "count")
    if ref == "model:layers:counted":           # vet: the parts a company is counted in (a part of listed companies only is no such part)
        return Resolved(len([x for x in model.layers if x.members]), "count")
    if ref == "model:listed":
        return Resolved(len({s for x in model.layers for s in x.adjacent}), "count")
    if ref == "model:abroad":                   # how many of the companies counted are listed in the US and based abroad
        return Resolved(len(abroad_counted(model)), "count")
    if ref.startswith("model:listed:"):
        lid = ref.split(":", 2)[2]
        x = next((x for x in model.layers if x.def_.id == lid), None)
        if x is None:
            raise UnknownRef(ref)
        return Resolved(len(x.adjacent), "count")
    if ref.startswith("claim:"):
        from ..lens import claims
        _, side, i, field = (ref.split(":") + ["", "", ""])[:4]
        shown = claims.for_model(model)
        xs = {"tailwinds": shown.tailwinds, "risks": shown.risks}.get(side)
        if xs is None or not i.isdigit() or int(i) >= len(xs) or field != "at":
            raise UnknownRef(ref)
        return Resolved(((xs[int(i)].get("source") or {}).get("at")), "date")
    if ref.startswith("claims:"):
        from ..lens import claims
        shown = claims.for_model(model)
        got = {"claims:tailwinds": len(shown.tailwinds), "claims:risks": len(shown.risks), "claims:dated": shown.dated,
               "claims:shown": len(shown.tailwinds) + len(shown.risks)}
        if ref not in got:
            raise UnknownRef(ref)
        return Resolved(got[ref], "count")
    if ref.startswith("lens:seasonality:"):
        k = ref.rsplit(":", 1)[1]
        v = model.lens.seasonality.get(k)
        if v is None:
            raise UnknownRef(ref)
        return Resolved(v, "count" if k == "n" else "pct")
    if ref == "lens:capex_intensity":
        # round 41: the same median by its other name, so the same rule of how many companies a median needs
        return _agg(model, "theme:capex_pct_sales:median") if "theme:capex_pct_sales:median" in model.aggregates else Resolved(model.lens.capex_intensity, "pct")
    return _agg(model, ref)


def _amount_unit(model: ThemeModel) -> str:
    a = model.aggregates.get("theme:revenue:sum")
    return a.unit if a else ("$ million" if model.header.region == "US" else "₹ crore")


def display(model: ThemeModel, ref: str) -> str:
    r = resolve(model, ref)
    return fmt.show(r.value, r.kind, r.state, r.unit or (_amount_unit(model) if r.kind == "amt" else ""), r.whole)


def value(model: ThemeModel, ref: str):
    try:
        return resolve(model, ref).value
    except UnknownRef:
        return None


def own_part(model: ThemeModel, sym: str) -> str:
    """The business of a group its part counts it by ("" for a company counted whole)."""
    mc = model.companies.get(sym)
    if mc is None or mc.decision.role != "conglomerate_segment":
        return ""
    from ..model.build import by_segment
    return (by_segment(model).get(sym) or ("",))[0]


def in_part(model: ThemeModel, sym: str, key: str) -> str:
    """The id of what a company brings to its part's revenue or market value ("revenue" | "cap"): its own figure, or the amount of the one business it is counted
    by. Whatever is set against its part's total reads this (a group's ₹78,869 cr of sales stood beside "73.5%" of a part of ₹49,329 cr)."""
    return f"co:{sym}:counted:{key}" if own_part(model, sym) else f"co:{sym}:{key}"


def usable(model: ThemeModel, ref: str) -> bool:
    """Whether the id resolves to a plain value (a section or a headline built on it may be shown)."""
    try:
        r = resolve(model, ref)
    except UnknownRef:
        return False
    return r.value is not None and r.state == "ok"
