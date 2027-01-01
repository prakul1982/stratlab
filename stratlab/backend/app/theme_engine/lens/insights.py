"""D: insights: what the model's figures show, as rankings within one business family, and the questions the figures raise (plan 3.1
stage D; 3.3: theme_data comparison_basis and rank_pair move here).

Rules (global, never per theme or company):
- a ranking compares like with like: companies within one layer (one family), or layers of one family; never a lender's ratio against a
  maker's, never across families (C6's rule, applied to every comparison); only size (revenue, kind "size") is compared across the theme;
- a ranking needs RANK_MIN members with the figure, and the figure's state "ok" for every company it names;
- a question is asked only when the figures raise it: a net margin a one-off lifts, a market-value total missing a large member (F2),
  growth together far from the median company's, a part valued far from its family, a margin that moved over the years;
- the text is a template ({agg:id}, {name:SYM}, {layer:id} slots): figure-free by construction (N1); the documents fill it (narrative/text).
`insights(model)` -> [Insight], findings first (largest part, leaders), then questions, each with the refs it prints."""
from __future__ import annotations

from ..contracts import Insight, ThemeModel
from ..docs import refs
from ..narrative.layer_text import counted_whole

RANK_MIN = 3
GROWTH_GAP = 5.0                 # points between growth together and the median company's that raise a question
PE_RATIO = 1.5                   # a part's median P/E this many times its family's (or a fraction of it) raises a question
MARGIN_MOVE = 3.0                # points a same-companies margin moved, first year to last, that raise a question


def _is(model, layer_id: str) -> str:
    """"is" or "are" for a part by its name (round 4: "Why is Large deposit-led universal banks valued ...")."""
    from ..narrative.text import plural
    name = next((x.def_.name for x in model.layers if x.def_.id == layer_id), "")
    return "are" if plural(name) else "is"
def _metric(model: ThemeModel, layer_id: str) -> str:
    """The margin a layer is ranked on: EBITDA margin, or return on assets for lenders (they file no EBITDA)."""
    a = model.aggregates.get(f"layer:{layer_id}:ebitda:median")
    if a is not None and a.value is not None and not refs.thin(model, a):       # ov r1: a part whose median prints "few" is ranked nowhere
        return "ebitda"
    b = model.aggregates.get(f"layer:{layer_id}:roa:median")
    return "roa" if b is not None and b.value is not None and not refs.thin(model, b) else ""


def _co_value(model: ThemeModel, sym: str, key: str):
    fv = refs.company_figure(model, sym, key)
    return float(fv.value) if fv is not None and fv.usable() else None


METRIC_WORDS = {"ebitda": "EBITDA margin", "roa": "return on assets"}


def family_of(model: ThemeModel, x) -> str:
    """The family a layer is read through: the lens library's placement (model.lens.layer_families, with its evidence), else builder A's
    LayerDef.family, so a ranking and the sector lens agree on which parts are alike."""
    return ((model.lens.layer_families or {}).get(x.def_.id) or {}).get("family") or x.def_.family or ""


def _layer_rankings(model: ThemeModel) -> list[Insight]:
    out = []
    for x in model.layers:
        lid, fam = x.def_.id, family_of(model, x)
        agg = model.aggregates.get(f"layer:{lid}:members:count")
        if not x.members or (agg is not None and agg.extra.get("list_only")):
            continue
        revs = {s: refs.value(model, refs.in_part(model, s, "revenue")) if refs.own_part(model, s) else _co_value(model, s, "revenue") for s in x.members}
        revs = {s: v for s, v in revs.items() if v is not None and v > 0}
        if len(revs) >= RANK_MIN:
            top = max(sorted(revs), key=lambda s: revs[s])
            share = f"co:{top}:share:{lid}"
            its, own = refs.in_part(model, top, "revenue"), refs.own_part(model, top)
            by = ", by its " + own + " business" if own else ""
            tail = ", {agg:" + share + "} of its companies' revenue, " + counted_whole(model, lid) if refs.usable(model, share) else ""
            text = "{name:" + top + "} is the largest of {layer:" + lid + "} by revenue, {agg:" + its + "}" + by + tail
            if refs.short_of_revenue(model, lid):
                text = "{name:" + top + "} is the largest by revenue of the {agg:layer:" + lid + ":revenue:sum#n} companies with a figure in {layer:" + lid + \
                    "}, {agg:" + its + "}" + by + (", {agg:" + share + "} of theirs" if tail else "")
            out.append(Insight(id=f"largest:{lid}", kind="ranking", family=fam, data_refs=[its] + ([share] if tail else []), text=text))
        m = _metric(model, lid)
        if m:
            vals = {s: _co_value(model, s, m) for s in x.members}
            vals = {s: v for s, v in vals.items() if v is not None}
            if len(vals) >= RANK_MIN:
                top = max(sorted(vals), key=lambda s: vals[s])
                med = f"layer:{lid}:{m}:median"
                if sum(1 for v in vals.values() if v == vals[top]) > 1 or refs.display(model, f"co:{top}:{m}") == refs.display(model, med):
                    continue                     # a tie, or a leader no different from the median, is no finding
                out.append(Insight(id=f"leader:{lid}:{m}", kind="ranking", family=fam, data_refs=[f"co:{top}:{m}", med],
                                   text="{name:" + top + "} has the highest " + METRIC_WORDS[m] + " in {layer:" + lid + "}, {agg:co:" + top + ":"
                                        + m + "}, against the part's median of {agg:" + med + "}"))
    return out


NAMED = 3                        # parts a sentence names before its point


def _why_out(model: ThemeModel, fam: str, out: list[str]) -> str:
    """ov r1 ("Leaving out Specialty alloys, aggregates and nuclear fuel, ..." with no reason given): why the parts left out are."""
    if any(family_of(model, x) == fam for x in model.layers if x.def_.id in out):
        return ""
    return " (another line of business)" if len(out) == 1 else " (other lines of business)"


def _of_family(fam: str) -> str:
    """ov r1 (Automotive: "Of the four parts compared", said of seven): which parts, by the business their companies share."""
    from ..docs.sections.lens import family_companies, family_name
    return "of " + family_companies(fam) if family_name(fam) else "compared"


def _family_rankings(model: ThemeModel) -> list[Insight]:
    """Layers of one family ranked on their median margin (two or more layers of the family with a median)."""
    from ..narrative.text import number_word
    out = []
    fams: dict[str, list[str]] = {}
    for x in model.layers:
        fams.setdefault(family_of(model, x), []).append(x.def_.id)
    for fam, ids in sorted(fams.items()):
        by_metric: dict[str, dict[str, float]] = {}
        for lid in ids:
            m = _metric(model, lid)
            if m:
                by_metric.setdefault(m, {})[lid] = model.aggregates[f"layer:{lid}:{m}:median"].value
        for m, vals in sorted(by_metric.items()):
            if len(vals) < 2:
                continue
            order = sorted(vals, key=lambda k: (-vals[k], k))
            hi, lo = order[0], order[-1]
            # ov r1 ("Of the parts in one line of business, ... the lowest, 5.7%", beside a part of another business at 3.9%): the parts set side by side are named
            word = METRIC_WORDS[m]
            others = [x.def_.id for x in model.layers if x.def_.id not in vals and (a := model.aggregates.get(f"layer:{x.def_.id}:{m}:median")) is not None and a.value is not None and not refs.thin(model, a)]
            figs = "{agg:layer:" + hi + ":" + m + ":median}", "{agg:layer:" + lo + ":" + m + ":median}"
            if others:
                if len(vals) == 2:
                    text = "{layer:" + hi + "} has a higher median " + word + " than {layer:" + lo + "}, " + figs[0] + " against " + figs[1]
                else:
                    # the shorter list is named: the parts compared, or the ones left out; else how many are
                    named, out_ = [f"{{layer:{x}}}" for x in ids if x in vals], [f"{{layer:{x}}}" for x in others]
                    start = ("Of " + ", ".join(named[:-1]) + " and " + named[-1] if len(named) <= NAMED else
                             "Leaving out " + " and ".join(out_) + _why_out(model, fam, others) if len(out_) < NAMED else f"Of the {number_word(len(named))} parts " + _of_family(fam))
                    text = start + ", {layer:" + hi + "} has the highest median " + word + ", " + figs[0] + ", and {layer:" + lo + "} the lowest, " + figs[1]
            else:
                text = "Of the parts with a median, {layer:" + hi + "} has the highest median " + word + ", " + figs[0] + ", and {layer:" + lo + "} the lowest, " + figs[1]
            out.append(Insight(id=f"family:{fam or 'other'}:{m}", kind="ranking", family=fam,
                               data_refs=[f"layer:{hi}:{m}:median", f"layer:{lo}:{m}:median"],
                               text=text))
    return out


def _largest_part(model: ThemeModel) -> list[Insight]:
    from ..narrative.headlines import largest_layer
    lid = largest_layer(model)
    if not lid or not refs.usable(model, "theme:revenue:sum"):
        return []
    return [Insight(id=f"largest_part:{lid}", kind="size", family="", data_refs=[f"layer:{lid}:revenue:sum", "theme:revenue:sum"],
                    text="{layer:" + lid + "} is the largest part by revenue, {agg:layer:" + lid + ":revenue:sum} of the "
                         "{agg:theme:revenue:sum} of all the parts, the companies " + counted_whole(model))]


def _largest_company(model: ThemeModel) -> list[Insight]:
    """rel236: the theme's largest company by market value, and by revenue where that is another one, of every company counted whatever its
    part (the Defence page named the largest of three parts, never Hindustan Aeronautics, the largest of all)."""
    counted = [s for x in model.layers for s in x.members]
    tops = {}
    for key in ("cap", "revenue"):
        vals = {s: v for s in counted if (v := _co_value(model, s, key)) is not None}
        if len(vals) < RANK_MIN:
            return []
        tops[key] = max(sorted(vals), key=lambda s: vals[s])
    a, b = tops["cap"], tops["revenue"]
    text = "{name:" + a + "} is the largest company by market value, {agg:co:" + a + ":cap}, and "
    text += ("by revenue, {agg:co:" + a + ":revenue}" if a == b else "{name:" + b + "} by revenue, {agg:co:" + b + ":revenue}")
    return [Insight(id=f"largest_company:{a}", kind="size", family="", data_refs=[f"co:{a}:cap", f"co:{b}:revenue"], text=text)]


def _questions(model: ThemeModel) -> list[Insight]:
    out = []
    counted = sorted({s for x in model.layers for s in x.members})
    one_off = [s for s in counted if (fv := refs.company_figure(model, s, "net")) is not None and fv.state == "one_off"]
    for s in one_off[:3]:
        out.append(Insight(id=f"q:one_off:{s}", kind="question", question=True, data_refs=[f"co:{s}:net"],
                           text="What lifted {name:" + s + "}'s net profit above its operating profit in the year: a one-off gain, other income "
                                "or a tax credit?"))
    cap = model.aggregates.get("theme:cap:sum")
    if cap is not None and not cap.complete:
        miss = [s for s in cap.extra.get("missing_top") or [] if s in model.companies][:2]
        if miss:
            names = " and ".join("{name:" + s + "}" for s in miss)
            out.append(Insight(id="q:cap_incomplete", kind="question", question=True, data_refs=["theme:cap:sum"],
                               text="The market value total leaves out " + names + ", which have no market value stored: how large would the "
                                    "theme be with them?"))
    g, med = refs.value(model, "theme:revenue_1y:growth"), refs.value(model, "theme:sales_1y:median")
    if isinstance(g, (int, float)) and isinstance(med, (int, float)) and abs(g - med) >= GROWTH_GAP:
        out.append(Insight(id="q:growth_gap", kind="question", question=True, data_refs=["theme:revenue_1y:growth", "theme:sales_1y:median"],
                           text="Why did the companies grow {agg:theme:revenue_1y:growth} together over the year, when the median company grew "
                                "{agg:theme:sales_1y:median}: are the largest growing faster or slower than the rest?"))
    fams: dict[str, list[str]] = {}
    for x in model.layers:
        fams.setdefault(family_of(model, x), []).append(x.def_.id)
    for fam, ids in sorted(fams.items()):
        pes = {lid: refs.value(model, f"layer:{lid}:pe:median") for lid in ids}
        pes = {k: v for k, v in pes.items() if isinstance(v, (int, float)) and v > 0}
        if len(pes) < 2:
            continue
        lo, hi = min(pes, key=lambda k: (pes[k], k)), max(pes, key=lambda k: (pes[k], k))
        if pes[hi] >= PE_RATIO * pes[lo]:
            out.append(Insight(id=f"q:pe_spread:{fam or 'other'}", kind="question", question=True, family=fam,
                               data_refs=[f"layer:{hi}:pe:median", f"layer:{lo}:pe:median"],
                               text="Why " + _is(model, hi) + " {layer:" + hi + "} valued at a median P/E of {agg:layer:" + hi + ":pe:median}, against "
                                    "{agg:layer:" + lo + ":pe:median} for {layer:" + lo + "}, in the same line of business?"))
    s = model.series.get("theme:ebitda:series")
    pts = [p for p in (s.points if s else []) if p.value is not None]
    if len(pts) >= 3 and abs(pts[-1].value - pts[0].value) >= MARGIN_MOVE:
        a, b = f"theme:ebitda:series@{pts[0].label}", f"theme:ebitda:series@{pts[-1].label}"
        out.append(Insight(id="q:margin_move", kind="question", question=True, data_refs=[a, b],
                           text="What moved the same companies' EBITDA margin together from {agg:" + a + "} in " + pts[0].label + " to {agg:" + b
                                + "} in " + pts[-1].label + ": prices, input costs or the mix of what they sell?"))
    return out


def insights(model: ThemeModel, members: dict | None = None) -> list[Insight]:
    """cdeck4a (company plan 5.4, additive): `members` ({symbol: stored company flag set}, company_engine/flagsets.py), when given, adds
    the theme-level trends read from the members' own models (`member_trends`), which print only on a model overlaid with their figures
    (theme_engine/model/rollup.overlay). None (every build until the owner reviews them): the insights are exactly as before."""
    out = _largest_part(model) + _largest_company(model) + _family_rankings(model) + _layer_rankings(model) + _questions(model)
    if members:
        out += member_trends(model, members).insights
    seen, uniq = set(), []
    for i in out:
        if i.id not in seen:
            seen.add(i.id)
            uniq.append(i)
    return uniq


def families_of(model: ThemeModel, ins: Insight) -> set[str]:
    """The families of the layers an insight's refs name (a ranking's must be one)."""
    fam = {x.def_.id: family_of(model, x) for x in model.layers}
    member_layer = {s: x.def_.id for x in model.layers for s in x.members}
    out = set()
    for r in ins.data_refs:
        if r.startswith("layer:"):
            out.add(fam.get(r.split(":")[1], ""))
        elif r.startswith("co:"):
            sym = r.split(":")[1]
            if sym in member_layer:
                out.add(fam.get(member_layer[sym], ""))
    return out


# ---------- cdeck4a (company plan 5.4, phase 4): the theme's hidden trends, from its members' own company models ----------
# Read only from the members' stored company flag sets (company_engine/flagsets.py: each company's figures over its last years, as its
# own deck's checks read them), never a filing. Each trend is a fact with its figures, every figure an aggregate the overlay writes
# ("rollup:trend:..." and "rollup:co:<SYM>:..."), so the documents print it through refs like any other (C1). Gated with the roll-up
# (COMPANY_FLAGS_AUDIENCE, admin only) until the owner reviews it.
TREND_MIN = 3                    # companies with the figure a trend needs (each half of the theme, for the margin's)
CWIP_HIGH = 25.0                 # capital work in progress at or above this share of fixed assets: capacity still being built
MARGIN_DROP = 2.0                # points the smaller companies' median EBITDA margin fell over two years
MARGIN_GAP = 1.0                 # ... and by this many points more than the larger companies' did
WC_RISE = 10.0                   # days a company's working-capital cycle rose over three years to be named
WC_LINES = (("ccc", "cash conversion cycle"), ("wc_days", "working capital days"))


class MemberTrends:
    """What `member_trends` finds: the insights (figure-free templates) and the aggregates their slots name."""

    def __init__(self):
        self.insights: list[Insight] = []
        self.aggregates: dict = {}
        self.named: dict[str, list[str]] = {}          # trend id -> the companies it names, in order
        self.columns: dict[str, list[tuple[str, str]]] = {}   # trend id -> [(column label, "rollup:co:<SYM>:<suffix>" with <SYM>)]
        self.bars: dict[str, tuple[list[str], str, str]] = {}  # trend id -> (companies charted, their figure's id with <SYM>, its name)
        self.tiles: dict[str, list[tuple[str, str]]] = {}      # trend id -> [(tile label, aggregate id)]


def _point(fs: dict, key: str, back: int) -> tuple[str, float] | None:
    """(label, value) of the company's figure `back` years before its latest stated one (0: the latest); None when either is blank."""
    pts = ((fs.get("trends") or {}).get(key)) or []
    if len(pts) <= back or not pts[-1] or pts[-1][2] is None:
        return None
    p = pts[-1 - back]
    return (p[0], float(p[2])) if p and p[2] is not None else None


def _median(xs: list[float]) -> float:
    import statistics
    return float(statistics.median(xs))


def _agg(aid: str, metric: str, method: str, value, members: list[str], of: int, unit: str = "", scope: str = "theme", **extra):
    from ..contracts import Aggregate
    return Aggregate(id=aid, metric=metric, method=method, value=None if value is None else round(float(value), 4), n=len(members), of=of,
                     members=sorted(members), scope=scope, unit=unit, extra=extra)


def counted_of(model: ThemeModel) -> dict[str, str]:
    """{symbol: layer id} of the theme's counted members, whatever the number of companies in their part (rel236)."""
    out: dict[str, str] = {}
    for x in model.layers:
        for s in x.members:
            out.setdefault(s, x.def_.id)
    return out


def _size(model: ThemeModel, sym: str, fs: dict) -> float | None:
    v = _co_value(model, sym, "revenue")
    if v is not None:
        return v
    p = _point(fs, "sales", 0)
    return p[1] if p else None


def member_trends(model: ThemeModel, members: dict) -> MemberTrends:
    """The theme's hidden trends from its counted members' flag sets: capacity coming on stream (capital work in progress against fixed
    assets), margin pressure showing first in the smaller companies (the smaller half by revenue against the larger half, the median EBITDA
    margin two years apart), and where working capital is stretching (the part whose median working-capital cycle rose most over three
    years). Each only when enough companies have the figure; pure."""
    out = MemberTrends()
    where = counted_of(model)
    sets = {s: fs for s, fs in (members or {}).items() if s in where and isinstance(fs, dict) and not fs.get("lender")}
    k = len([s for s in members or {} if s in where])
    if not sets:
        return out
    # 1. capacity coming on stream
    cw = {s: p for s in sorted(sets) if (p := _point(sets[s], "cwip_share", 0)) is not None}
    if len(cw) >= TREND_MIN:
        high = sorted((s for s in cw if cw[s][1] >= CWIP_HIGH), key=lambda s: (-cw[s][1], s))
        aggs = {"rollup:trend:cwip_share:median": _agg("rollup:trend:cwip_share:median", "cwip_share", "median", _median([v for _l, v in cw.values()]),
                                                         list(cw), k, "%"),
                "rollup:trend:cwip_high": _agg("rollup:trend:cwip_high", "rollup", "count", len(high), high, len(cw))}
        for s in cw:
            aggs[f"rollup:co:{s}:cwip_share:latest"] = _agg(f"rollup:co:{s}:cwip_share:latest", "cwip_share", "max", cw[s][1], [s], 1, "%", year=cw[s][0])
        out.aggregates.update(aggs)
        if high:
            out.insights.append(Insight(id="trend:capacity", kind="trend", data_refs=["rollup:trend:cwip_high", "rollup:trend:cwip_share:median"],
                                        text="In {agg:rollup:trend:cwip_high} of the {agg:rollup:trend:cwip_share:median#n|company|companies} with "
                                             "the figure, capital work in progress is a quarter or more of fixed assets: capacity still being "
                                             "built"))
            out.named["trend:capacity"] = high
            out.columns["trend:capacity"] = [("Capital work in progress / fixed assets, latest year", "rollup:co:<SYM>:cwip_share:latest")]
            out.bars["trend:capacity"] = (sorted(cw, key=lambda s: (-cw[s][1], s)), "rollup:co:<SYM>:cwip_share:latest",
                                          "Capital work in progress / fixed assets, latest year")
            out.tiles["trend:capacity"] = [("Companies at a quarter or more", "rollup:trend:cwip_high"),
                                           ("Median share across them", "rollup:trend:cwip_share:median")]
    # 2. margin pressure showing first in the smaller companies
    mg = {}
    for s in sorted(sets):
        a, b = _point(sets[s], "ebitda_margin", 2), _point(sets[s], "ebitda_margin", 0)
        size = _size(model, s, sets[s])
        if a and b and size is not None:
            mg[s] = (a, b, size)
    if len(mg) >= 2 * TREND_MIN:
        order = sorted(mg, key=lambda s: (mg[s][2], s))
        half = len(order) // 2
        small, large = order[:half], order[len(order) - half:]
        meds = {}
        for side, syms in (("smaller", small), ("larger", large)):
            for at, i in (("start", 0), ("end", 1)):
                aid = f"rollup:trend:margin:{side}:{at}"
                meds[(side, at)] = _median([mg[s][i][1] for s in syms])
                out.aggregates[aid] = _agg(aid, "ebitda_margin", "median", meds[(side, at)], syms, len(mg), "%")
        for s in mg:
            out.aggregates[f"rollup:co:{s}:margin:start"] = _agg(f"rollup:co:{s}:margin:start", "ebitda_margin", "max", mg[s][0][1], [s], 1, "%",
                                                                 year=mg[s][0][0])
            out.aggregates[f"rollup:co:{s}:margin:end"] = _agg(f"rollup:co:{s}:margin:end", "ebitda_margin", "max", mg[s][1][1], [s], 1, "%",
                                                               year=mg[s][1][0])
        d_small = meds[("smaller", "end")] - meds[("smaller", "start")]
        d_large = meds[("larger", "end")] - meds[("larger", "start")]
        if d_small <= -MARGIN_DROP and d_small <= d_large - MARGIN_GAP:
            out.insights.append(Insight(id="trend:margin_small", kind="trend",
                                        data_refs=[f"rollup:trend:margin:{a}:{b}" for a in ("smaller", "larger") for b in ("start", "end")],
                                        text="Margin pressure shows first in the smaller companies: the median EBITDA margin of the smaller "
                                             "{agg:rollup:trend:margin:smaller:start#n|company|companies} went from "
                                             "{agg:rollup:trend:margin:smaller:start} to {agg:rollup:trend:margin:smaller:end} over two filed "
                                             "years, the larger {agg:rollup:trend:margin:larger:start#n}'s from "
                                             "{agg:rollup:trend:margin:larger:start} to {agg:rollup:trend:margin:larger:end}"))
            out.named["trend:margin_small"] = sorted(small, key=lambda s: (mg[s][1][1] - mg[s][0][1], s))
            out.columns["trend:margin_small"] = [("EBITDA margin, two years before", "rollup:co:<SYM>:margin:start"),
                                                 ("EBITDA margin, latest year", "rollup:co:<SYM>:margin:end")]
            out.bars["trend:margin_small"] = (sorted(small, key=lambda s: (mg[s][1][1], s)), "rollup:co:<SYM>:margin:end",
                                              "EBITDA margin of the smaller half, latest year")
            out.tiles["trend:margin_small"] = [("Smaller half, two years before", "rollup:trend:margin:smaller:start"),
                                               ("Smaller half, latest year", "rollup:trend:margin:smaller:end"),
                                               ("Larger half, two years before", "rollup:trend:margin:larger:start"),
                                               ("Larger half, latest year", "rollup:trend:margin:larger:end")]
    # 3. where working capital is stretching
    best = None
    for line, words in WC_LINES:
        wc = {s: (a, b) for s in sorted(sets) if (a := _point(sets[s], line, 3)) and (b := _point(sets[s], line, 0)) and a[1] >= 0 and b[1] >= 0}
        if len(wc) >= TREND_MIN and (best is None or len(wc) > len(best[2])):
            best = (line, words, wc)
    if best is not None:
        line, words, wc = best
        by_layer: dict[str, list[str]] = {}
        for s in wc:
            by_layer.setdefault(where[s], []).append(s)
        rise = {lid: _median([wc[s][1][1] - wc[s][0][1] for s in syms]) for lid, syms in by_layer.items() if len(syms) >= TREND_MIN}
        up = sorted((s for s in wc if wc[s][1][1] - wc[s][0][1] >= WC_RISE), key=lambda s: (-(wc[s][1][1] - wc[s][0][1]), s))
        for s in wc:
            for at, i in (("start", 0), ("end", 1)):
                out.aggregates[f"rollup:co:{s}:wc:{at}"] = _agg(f"rollup:co:{s}:wc:{at}", line, "max", wc[s][i][1], [s], 1, "days", year=wc[s][i][0])
        out.aggregates["rollup:trend:wc_up"] = _agg("rollup:trend:wc_up", "rollup", "count", len(up), up, len(wc), what=words)
        if rise:
            lid = max(rise, key=lambda x: (rise[x], x))
            syms = by_layer[lid]
            for at, i in (("start", 0), ("end", 1)):
                aid = f"rollup:trend:wc:{lid}:{at}"
                out.aggregates[aid] = _agg(aid, line, "median", _median([wc[s][i][1] for s in syms]), syms, len(syms), "days", scope=f"layer:{lid}")
            if rise[lid] >= WC_RISE and up:
                out.insights.append(Insight(id=f"trend:wc:{lid}", kind="trend", family=family_of(model, next(x for x in model.layers if x.def_.id == lid)),
                                            data_refs=[f"rollup:trend:wc:{lid}:start", f"rollup:trend:wc:{lid}:end", "rollup:trend:wc_up"],
                                            text="Working capital is stretching most in {layer:" + lid + "}: the median " + words + " of its "
                                                 "{agg:rollup:trend:wc:" + lid + ":start#n|company|companies} with the figure went from "
                                                 "{agg:rollup:trend:wc:" + lid + ":start} to {agg:rollup:trend:wc:" + lid + ":end} days over three "
                                                 "years"))
                out.named[f"trend:wc:{lid}"] = up
                out.columns[f"trend:wc:{lid}"] = [(words[:1].upper() + words[1:] + ", three years before", "rollup:co:<SYM>:wc:start"),
                                                  (words[:1].upper() + words[1:] + ", latest year", "rollup:co:<SYM>:wc:end")]
                out.bars[f"trend:wc:{lid}"] = (sorted(up, key=lambda s: (-wc[s][1][1], s)), "rollup:co:<SYM>:wc:end",
                                               words[:1].upper() + words[1:] + " in days, latest year")
                out.tiles[f"trend:wc:{lid}"] = [("The part's median in days, three years before", f"rollup:trend:wc:{lid}:start"),
                                                ("The part's median in days, latest year", f"rollup:trend:wc:{lid}:end"),
                                                ("Across the theme, up ten days or more", "rollup:trend:wc_up")]
    return out
