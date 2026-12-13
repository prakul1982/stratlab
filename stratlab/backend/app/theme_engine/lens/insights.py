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
    if a is not None and a.value is not None:
        return "ebitda"
    b = model.aggregates.get(f"layer:{layer_id}:roa:median")
    return "roa" if b is not None and b.value is not None else ""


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
        revs = {s: _co_value(model, s, "revenue") for s in x.members}
        revs = {s: v for s, v in revs.items() if v is not None and v > 0}
        if len(revs) >= RANK_MIN:
            top = max(sorted(revs), key=lambda s: revs[s])
            share = f"co:{top}:share:{lid}"
            tail = ", {agg:" + share + "} of the part's revenue" if refs.usable(model, share) else ""
            out.append(Insight(id=f"largest:{lid}", kind="ranking", family=fam,
                               data_refs=[f"co:{top}:revenue"] + ([share] if tail else []),
                               text="{name:" + top + "} is the largest of {layer:" + lid + "} by revenue, {agg:co:" + top + ":revenue}" + tail))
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


def _family_rankings(model: ThemeModel) -> list[Insight]:
    """Layers of one family ranked on their median margin (two or more layers of the family with a median)."""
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
            out.append(Insight(id=f"family:{fam or 'other'}:{m}", kind="ranking", family=fam,
                               data_refs=[f"layer:{hi}:{m}:median", f"layer:{lo}:{m}:median"],
                               text="Of the parts in one line of business, {layer:" + hi + "} has the highest median " + METRIC_WORDS[m]
                                    + ", {agg:layer:" + hi + ":" + m + ":median}, and {layer:" + lo + "} the lowest, {agg:layer:" + lo + ":" + m
                                    + ":median}"))
    return out


def _largest_part(model: ThemeModel) -> list[Insight]:
    best = None
    for x in model.layers:
        v = refs.value(model, f"layer:{x.def_.id}:revenue:sum")
        if isinstance(v, (int, float)) and (best is None or v > best[0]):
            best = (v, x.def_.id, family_of(model, x))
    if not best or not refs.usable(model, "theme:revenue:sum"):
        return []
    lid = best[1]
    return [Insight(id=f"largest_part:{lid}", kind="size", family="", data_refs=[f"layer:{lid}:revenue:sum", "theme:revenue:sum"],
                    text="{layer:" + lid + "} is the largest part by revenue, {agg:layer:" + lid + ":revenue:sum} of the theme's "
                         "{agg:theme:revenue:sum}")]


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


def insights(model: ThemeModel) -> list[Insight]:
    out = _largest_part(model) + _family_rankings(model) + _layer_rankings(model) + _questions(model)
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
