"""C: the theme model (plan 3.1 stage C): membership (stage A) + each company's figures (stage B) -> ThemeModel, with every aggregate
computed once (aggregates.py).

Who is counted (M1, M8, owner decisions 2 and 3):
- a `core` member at high or medium confidence: in every total, median and series of its layer and of the theme;
- a `conglomerate_segment` member at high or medium confidence: in revenue and market-value totals by its theme segment only (F5: segment
  revenue, and its market value times the segment's share), never in a margin or return median (those are whole-company figures); with no
  such segment stored it is listed, not counted;
- everyone else (adjacent, supplier, customer, excluded, unconfirmed, low confidence): listed with the layer's adjacent members, never counted.
A layer with fewer counted members than its floor (LayerDef.min_members, M5) gets its count and its totals (revenue and market value: a sum of
two companies is as true as a sum of ten): no median or series is computed for it.
A parent and its listed subsidiary both counted are netted in every sum (F6, figures/consolidation.py).

Pure: the model depends only on the arguments (`built_at` aside, which model_hash leaves out). Nothing is read here."""
from __future__ import annotations

from ..contracts import (Aggregate, Claims, Company, CompanyFigures, FigureValue, Header, Lens, LayerDef, Membership, MembershipDecision,
                         ModelCompany, ModelLayer, ThemeModel)
from .. import hashing, versions
from ..figures import consolidation, market_value, segments
from ..narrative.text import _plain_word, short_name
from . import aggregates as A
from . import part_words

CLOSE_QUORUM = 0.25       # polish171: the share of the companies with a close that the theme's price date needs
ONE_COMPANY_MIN = 0.25    # gold190: the share of the theme's revenue one company holds for it alone to explain a part over M6's limit


def one_layer_justified(layers: list[ModelLayer], aggs: dict[str, Aggregate], rev: dict[str, float | None]) -> dict | None:
    """gold190 (live US Software: "Broad software platforms and cloud applications" 60% of revenue, Microsoft alone 40%; live US
    Semiconductors: "Fabless chip design" 56%, Nvidia alone 28%): whether the part holding more than M6's share of the theme's revenue
    (gates/membership.ONE_LAYER_MAX) holds it because one company is that large, read from the figures alone: its largest company holds at
    least ONE_COMPANY_MIN of the theme's revenue, and without that company the part would hold no more than M6's share of the rest. The
    concentration is then the market's (a company no map can split), not a part drawn too wide. {"layer", "company", "share",
    "company_share", "rest_share"} when so (the lens's family_ratios["one_layer_justified"], which M6 reads); None else, and with no part
    over the limit. A part over the limit for its breadth (most of the rest too) is never justified: M6 stands."""
    from ..gates.membership import ONE_LAYER_MAX
    tot = aggs.get("theme:revenue:sum")
    total = tot.value if tot is not None and tot.value else 0.0
    if total <= 0 or len(layers) < 2:
        return None
    for ml in layers:
        a = aggs.get(f"layer:{ml.def_.id}:revenue:sum")
        if a is None or not a.value or a.value / total <= ONE_LAYER_MAX:
            continue
        top = max(((rev.get(s) or 0.0, s) for s in ml.members), default=(0.0, ""))
        if not top[1] or top[0] / total < ONE_COMPANY_MIN or total <= top[0]:
            return None
        rest = (a.value - top[0]) / (total - top[0])
        if rest > ONE_LAYER_MAX:
            return None
        return {"layer": ml.def_.id, "company": top[1], "share": round(a.value / total, 4), "company_share": round(top[0] / total, 4),
                "rest_share": round(rest, 4)}
    return None


def prices_as_of(closes: list[str]) -> str | None:
    """polish171 (live hospitals: "exchange closes of 16 Dec 2026" over a price table whose closes were all 15 Dec, one small company's
    close a day newer): the theme's price date is the latest close date at least CLOSE_QUORUM of its companies with a close share (a lone
    newer close does not date the theme), else the most common one; each company's own close keeps its own date."""
    from collections import Counter
    c = Counter(d for d in closes if d)
    if not c:
        return None
    total = sum(c.values())
    held = [d for d in c if c[d] >= CLOSE_QUORUM * total]
    return max(held) if held else max(c, key=lambda d: (c[d], d))


PEER_SHARES = 7          # the companies whose share of their part is kept: as many as a part's page lists (docs/sections/pictures.SHARE_ROWS)
MEDIAN_KEYS = ("ebitda", "net", "roce", "roe", "pe", "pb", "ev_ebitda", "debt_equity", "debt_ebitda", "cfo_to_profit", "interest_cover",
               "sales_1y", "sales_3y", "sales_5y", "profit_1y", "profit_3y", "profit_5y", "div_yield")
LENDER_MEDIANS = ("nii_assets", "roa", "gnpa", "nnpa", "nii_growth", "deposit_growth")


def _fv(fig: CompanyFigures | None, key: str) -> FigureValue | None:
    if fig is None:
        return None
    return fig.figures.get(key) or fig.lender.get(key) or fig.insurer.get(key) or fig.us.get(key)


def _value(fig: CompanyFigures | None, key: str) -> float | None:
    fv = _fv(fig, key)
    return float(fv.value) if fv is not None and fv.usable() else None


class _Pool:
    """The members one set of aggregates is over, with their netted and attributed revenue and market value."""

    def __init__(self, scope: str, whole: list[str], seg: list[str], figs: dict, attrs: dict, link: dict, all_rev: dict):
        self.scope, self.whole, self.seg = scope, sorted(whole), sorted(seg)
        self.members = sorted(set(whole) | set(seg))
        self.figs, self.attrs = figs, attrs
        rev = {s: _value(figs.get(s), "revenue") for s in self.whole}
        rev.update({s: (attrs[s].revenue if attrs[s].state == "ok" else None) for s in self.seg})
        cap = {s: _value(figs.get(s), "cap") for s in self.whole}
        for s in self.seg:
            cap[s] = _part_of_cap(_value(figs.get(s), "cap"), attrs[s])
        self.rev_raw, self.cap_raw = rev, cap
        known_rev = {s: v for s, v in rev.items() if v is not None}
        self.rev, self.rev_notes = consolidation.netted(known_rev, "revenue", link, all_rev)
        known_cap = {s: v for s, v in cap.items() if v is not None}
        self.cap, self.cap_notes = consolidation.netted(known_cap, "cap", link)


def by_segment(model: ThemeModel) -> dict[str, tuple[str, float | None, float | None]]:
    """{a conglomerate counted by its business of the theme's: (that business, its revenue, the market value in proportion to it)}: what the totals take for
    it, before any stake is netted. Every document says it beside the company's own whole figures (docs/refs "co:<SYM>:counted:<revenue|cap>"). Pure."""
    by_id = {x.def_.id: x.def_ for x in model.layers}
    out = {}
    for s in sorted({s for x in model.layers for s in x.members}):
        mc = model.companies[s]
        if mc.decision.role == "conglomerate_segment":
            at = segments.attribute(mc.company, mc.decision, by_id.get(mc.decision.layer_id), _value(mc.figures, "revenue"), model.header.name)
            if at.state == "ok":
                out[s] = at.segment, at.revenue, _part_of_cap(_value(mc.figures, "cap"), at)
    return out


def _part_of_cap(cap: float | None, at) -> float | None:
    return cap * at.share_pct / 100 if cap is not None and at.state == "ok" and at.share_pct else None


def counted_amounts(model: ThemeModel) -> dict[str, tuple[dict[str, float], dict[str, float]]]:
    """wb211 (a theme's workbook): {"layer:<id>" | "theme": (revenue, market value)}, each {symbol: the amount that entered that total},
    netted and attributed as build_model did it, read again from the model it built. Pure."""
    by_id = {x.def_.id: x.def_ for x in model.layers}
    comps = {s: c.company for s, c in model.companies.items()}
    figs = {s: c.figures for s, c in model.companies.items() if c.figures is not None}
    counted = {s for x in model.layers for s in x.members}
    seg = {s for s in counted if model.companies[s].decision.role == "conglomerate_segment"}
    attrs = {s: segments.attribute(comps[s], model.companies[s].decision, by_id.get(model.companies[s].decision.layer_id),
                                   _value(figs.get(s), "revenue"), model.header.name) for s in seg}
    link = consolidation.links(comps, counted, figs)
    all_rev = {s: (attrs[s].revenue if s in seg else _value(figs.get(s), "revenue")) for s in counted}
    out = {}
    for scope, syms in [(f"layer:{x.def_.id}", set(x.members)) for x in model.layers] + [("theme", counted)]:
        p = _Pool(scope, sorted(syms - seg), sorted(syms & seg), figs, attrs, link, all_rev)
        out[scope] = (p.rev, p.cap)
    return out


def _sums(p: _Pool, unit: str) -> list[Aggregate]:
    rev_ex = [{"symbol": n["symbol"], "why": n["how"]} for n in p.rev_notes]
    revenue = A.total(p.scope, "revenue", {s: p.rev.get(s) for s in p.members}, of=len(p.members), unit=unit,
        excluded=[A.Excluded(**x) for x in rev_ex] + [A.Excluded(symbol=s, why=p.attrs[s].why or "segment not attributed")
                                                    for s in p.seg if p.attrs[s].state != "ok"],
        extra={"netted": p.rev_notes, "attributed": {s: p.attrs[s].segment for s in p.seg if p.attrs[s].state == "ok"}})
    complete, missing = market_value.completeness(p.cap_raw, p.rev_raw)
    said = p.scope == "theme" or market_value.speaks(p.cap_raw, p.rev_raw)
    cap = A.total(p.scope, "cap", {s: p.cap.get(s) if said else None for s in p.members}, of=len(p.members), unit=unit, complete=complete,
                  extra={"netted": p.cap_notes, "missing_top": missing,
                         "attributed": {s: p.attrs[s].segment for s in p.seg if p.attrs[s].state == "ok"}})
    top3 = A.top_share(p.scope, "cap", {s: p.cap.get(s) for s in p.members}, 3, complete=complete and said and market_value.top_known(p.cap_raw, p.rev_raw))
    return [revenue, cap, top3]


def _figure_aggs(p: _Pool, lender: bool) -> list[Aggregate]:
    out = []
    keys = MEDIAN_KEYS + (LENDER_MEDIANS if lender else ())
    for k in keys:
        vals = {s: _fv(p.figs.get(s), k) for s in p.whole}
        if any(v is not None and v.state != "unavailable" for v in vals.values()):
            out.append(A.median(p.scope, k, vals))
    # net margin with one-offs in (v1 "net_all"): the one-off state counted here only
    net_all = {s: _fv(p.figs.get(s), "net") for s in p.whole}
    net_all = {s: (v.model_copy(update={"state": "ok"}) if v is not None and v.state == "one_off" else v) for s, v in net_all.items()}
    out.append(A.median(p.scope, "net_all", net_all))
    out += _counts(p)
    out.append(A.weighted(p.scope, "ebitda", {s: _value(p.figs.get(s), "revenue") for s in p.whole}, {s: _fv(p.figs.get(s), "ebitda") for s in p.whole}))
    out += A.bridge(p.scope, {s: _value(p.figs.get(s), "revenue") for s in p.whole}, {s: _fv(p.figs.get(s), "ebitda") for s in p.whole},
                    {s: _fv(p.figs.get(s), "net") for s in p.whole})     # design round 2: the margin bridge (a waterfall)
    sales_h = {s: (p.figs[s].history.get("sales") or []) for s in p.whole if p.figs.get(s)}
    profit_h = {s: (p.figs[s].history.get("profit") or []) for s in p.whole if p.figs.get(s)}
    for back in (1, 3):
        out.append(A.growth(p.scope, "revenue", sales_h, back))
        out.append(A.growth(p.scope, "profit", profit_h, back))
    return out


def _over(p: _Pool, key: str, test, metric: str) -> Aggregate:
    """How many members' usable `key` pass `test` (a count aggregate naming them, `of` those with the figure)."""
    vals = {s: _value(p.figs.get(s), key) for s in p.whole}
    have = [s for s, v in vals.items() if v is not None]
    return A.count(p.scope, metric, [s for s in have if test(vals[s])], of=len(have))


def _counts(p: _Pool) -> list[Aggregate]:
    """The counts the v1 sections print (balance sheet, valuation), each an aggregate with its members."""
    losses = [s for s in p.whole if (fv := _fv(p.figs.get(s), "pe")) is not None and fv.state == "n.a." and "loss" in fv.flags]
    ev_missing = [s for s in p.whole if _value(p.figs.get(s), "ev_ebitda") is None]
    return [_over(p, "debt_equity", lambda v: v > 1, "debt_equity_above_1"), _over(p, "interest_cover", lambda v: v < 2, "interest_cover_under_2"),
            A.count(p.scope, "pe_losses", losses, of=len(p.whole)), A.count(p.scope, "ev_missing", ev_missing, of=len(p.whole))]


def theme_id_of(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-") or "theme"


def _own_margins(figs: dict[str, CompanyFigures], members: list[str], k: str) -> dict[str, list[FigureValue]]:
    """{member: its yearly margins} for a part's margin together over the years: only the members whose latest one the page's other figures count. ov r1
    (Indian Pharma's smaller exporters: 6.5% together in the table and −0.8% at the end of the line two pages on, which counted Vivimed's −218%, n.m. in
    the table)."""
    counted = lambda s: (f := figs[s].figures.get(k)) is None or f.usable()          # noqa: E731
    return {s: figs[s].history.get(k) or [] for s in members if s in figs and counted(s)}


def _own_words(c: Company | None, d: MembershipDecision) -> str:
    """What a company says of itself in the model: its name, its official industry, its segments and the words it was placed by."""
    return " ".join([*((c.name, *c.industry_path, *(x.name for x in c.segments)) if c else ()), *(e.text for e in d.evidence)])


def build_model(membership: Membership, companies: dict[str, Company], figures: dict[str, CompanyFigures], built_at: str,
                claims: Claims | None = None, unit: str = "", theme_words: str = "", segment_maps: dict | None = None) -> ThemeModel:
    decisions: dict[str, MembershipDecision] = {}
    for d in sorted(membership.decisions, key=lambda d: d.symbol):
        decisions.setdefault(d.symbol, d)
    layers = sorted(membership.layers, key=lambda x: (x.order, x.id))
    by_id: dict[str, LayerDef] = {x.id: x for x in layers}
    counted = {s for s, d in decisions.items() if d.counted() and d.layer_id in by_id}
    comps = {s: companies.get(s) or Company(symbol=s, region=membership.region, name=s) for s in decisions}
    for s, kept in consolidation.same_accounts(counted, figures, comps).items():        # ov r1: one set of accounts is counted once, the other named beside it
        decisions[s] = decisions[s].model_copy(update={"role": "adjacent", "reasons": [f"{consolidation.SAME_SAYS} {kept}", *decisions[s].reasons]})
        counted.discard(s)
    seg_members = {s for s, d in decisions.items() if d.role == "conglomerate_segment" and d.confidence in ("high", "medium") and d.layer_id in by_id}
    attrs = {s: segments.attribute(comps[s], decisions[s], by_id.get(decisions[s].layer_id), _value(figures.get(s), "revenue"),
                                   theme_words or membership.name) for s in seg_members}
    # vet (live FMCG: "ITC leads with 85.8% of the part's ₹13,044 cr", its whole ₹78,868 cr against a total that leaves it out; TTK
    # Healthcare leading branded packaged foods the same way): a conglomerate with no stored segment of the theme's business is listed,
    # not counted (as this module's note says): never a member of its part, in no count, share or leader
    seg_members = {s for s in seg_members if attrs[s].state == "ok"}
    link = consolidation.links(comps, counted | seg_members, figures)
    all_rev = {s: _value(figures.get(s), "revenue") for s in counted}
    all_rev.update({s: attrs[s].revenue for s in seg_members if attrs[s].state == "ok"})
    figs = {s: f for s, f in figures.items() if s in decisions}
    unit = unit or next((f.figures["revenue"].unit for f in figs.values() if "revenue" in f.figures and f.figures["revenue"].unit), "")
    is_lender = lambda s: bool((figs.get(s) and figs[s].lender))        # noqa: E731
    aggs: dict[str, Aggregate] = {}
    series = {}

    def keep(xs):
        for a in xs:
            aggs[a.id] = a
        return [a.id for a in xs]

    model_layers = []
    for x in layers:
        scope = f"layer:{x.id}"
        whole = sorted(s for s in counted if decisions[s].layer_id == x.id)
        seg = sorted(s for s in seg_members if decisions[s].layer_id == x.id)
        listed = sorted(s for s, d in decisions.items() if d.layer_id == x.id and s not in counted and s not in seg_members and d.role != "excluded")
        ids = keep([A.count(scope, "members", whole + seg)])
        if len(whole) + len(seg) >= x.min_members:
            p = _Pool(scope, whole, seg, figs, attrs, link, all_rev)
            ids += keep(_sums(p, unit) + _figure_aggs(p, any(is_lender(s) for s in whole)))
            s_ = A.margin_series(scope, "ebitda", {s: figs[s].history.get("sales") or [] for s in whole if s in figs},
                                 _own_margins(figs, whole, "ebitda"))
            series[s_.id] = s_
            n_ = A.margin_series(scope, "net", {s: figs[s].history.get("sales") or [] for s in whole if s in figs},
                                 _own_margins(figs, whole, "net"))
            series[n_.id] = n_
            r_ = A.sum_series(scope, "sales", {s: figs[s].history.get("sales") or [] for s in whole if s in figs})
            series[r_.id] = r_
        else:
            aggs[ids[0]].extra["list_only"] = True          # M5: below the floor, a list with no median
            # rel236 (the live Defence theme: "Electronics and sub-systems is the largest part, ₹31,750 cr", over Hindustan Aeronautics' own
            # ₹33,089 cr in a part of two companies that had no total): a part's size is said whatever its number of companies
            if whole or seg:
                ids += keep(_sums(_Pool(scope, whole, seg, figs, attrs, link, all_rev), unit)[:2])
        said = {s: _own_words(comps.get(s), decisions[s]) for s in whole + seg}
        held = part_words.with_subject(part_words.of_counted(x.definition, said, [short_name(c.name) for s, c in comps.items() if s not in said and not _plain_word(short_name(c.name))]))
        incl = part_words.held_items(x.includes, said)
        shown = x if held == x.definition and incl == x.includes else x.model_copy(update={"definition": held, "includes": incl})
        model_layers.append(ModelLayer(**{"def": shown}, members=whole + seg, adjacent=listed, aggregate_ids=ids))

    scope = "theme"
    whole = sorted(counted)
    seg = sorted(seg_members)
    p = _Pool(scope, whole, seg, figs, attrs, link, all_rev)
    keep([A.count(scope, "members", whole + seg, of=len([d for d in decisions.values() if d.role != "excluded"]))])
    keep(_sums(p, unit) + _figure_aggs(p, any(is_lender(s) for s in whole)))
    s_ = A.margin_series(scope, "ebitda", {s: figs[s].history.get("sales") or [] for s in whole if s in figs},
                         _own_margins(figs, whole, "ebitda"))
    series[s_.id] = s_
    n_ = A.margin_series(scope, "net", {s: figs[s].history.get("sales") or [] for s in whole if s in figs},
                         _own_margins(figs, whole, "net"))
    series[n_.id] = n_
    r_ = A.sum_series(scope, "sales", {s: figs[s].history.get("sales") or [] for s in whole if s in figs})
    series[r_.id] = r_
    q = A.quarter_series(scope, "quarter_sales", {s: figs[s].quarters for s in whole if s in figs}, "sales")
    series[q.id] = q

    # the lens (release 1: what is computable from stored data; the lens files arrive in release 3)
    layer_rev = {x.id: (aggs.get(A.agg_id(f"layer:{x.id}", "revenue", "sum")) or Aggregate(id="", metric="", method="sum")).value or 0.0 for x in layers}
    fam_rev: dict[str, float] = {}
    for x in layers:
        fam_rev[x.family or ""] = fam_rev.get(x.family or "", 0.0) + layer_rev.get(x.id, 0.0)
    family = max(sorted(fam_rev), key=lambda f: fam_rev[f]) if fam_rev and any(fam_rev.values()) else (layers[0].family if layers else "")
    capex = A.median(scope, "capex_pct_sales", {s: (figs[s].history.get("capex_pct_sales") or [None])[-1] for s in whole if s in figs})
    keep([capex])
    peer = {}
    for x in layers:
        rev = {s: all_rev.get(s) for s in next(m.members for m in model_layers if m.def_.id == x.id)}    # vet: counted revenue only
        # ov r1 (US Restaurants: "McDonald's leads with 41.4% of the part's $55.5 bn", which it has 48.5% of: Restaurant Brands' revenue stood in the base twice,
        # its partnership's beside its own): a share is of the part's total as printed, of what the company brings to it
        rev, _once = consolidation.netted({s: v for s, v in rev.items() if v is not None}, "revenue", link, all_rev)
        tot = sum(v for v in rev.values() if v)
        if tot and not x.no_business():
            peer[x.id] = [{"symbol": s, "share": round(v / tot * 100, 1)} for s, v in sorted(rev.items(), key=lambda t: -(t[1] or 0))[:PEER_SHARES] if v]
    lens = Lens(family=family or "", kpis=sorted({k for s in whole if s in figs for k in figs[s].ops.kpis}),
                seasonality=A.seasonality({s: figs[s].quarters for s in whole if s in figs}), peer_shares=peer, capex_intensity=capex.value,
                working_capital={"state": "unavailable", "why": "not stored until release 3 keeps the Ratios table"},
                family_ratios={k: v for k, v in {"one_layer_justified": one_layer_justified(model_layers, aggs, all_rev)}.items() if v})
    closes = [f.close.date for s, f in figs.items() if s in counted and f.close.date]
    years = sorted({f.figures["revenue"].period.end for s, f in figs.items() if s in counted and "revenue" in f.figures and f.figures["revenue"].period.end})
    header = Header(theme_id=membership.theme_id, region=membership.region, name=membership.name, engine_version=versions.ENGINE_VERSION,
                    built_at=built_at, prices_as_of=prices_as_of(closes), figures_as_of=years[-1] if years else None,
                    input_hashes={"membership": hashing.content_hash(membership.model_copy(update={"hash": ""})),
                                  **{f"figures:{s}": figs[s].piece_hash for s in sorted(figs)}})
    model = ThemeModel(header=header, layers=model_layers,
                      companies={s: ModelCompany(company=comps[s], decision=decisions[s], figures=figs.get(s)) for s in sorted(decisions)},
                      aggregates=dict(sorted(aggs.items())), series=dict(sorted(series.items())), lens=lens, claims=claims or Claims(),
                      events={s: [e.model_dump(mode="json") for e in figs[s].events] for s in sorted(figs) if figs[s].events})
    # stage D: the model read through the lens library (each layer's family, the family KPIs, the segment mix and who sells what;
    # `segment_maps` are the AI fallback's validated mappings, lens/mapping.maps_for: the build itself never asks)
    from ..lens import library
    return library.apply(model, segment_maps)
