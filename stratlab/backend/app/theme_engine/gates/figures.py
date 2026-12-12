"""H: figures invariants (plan 5, F1-F9) on the built model. P0 blocks publishing."""
from __future__ import annotations

from datetime import date

from ..contracts import CompanyFigures, Finding, ThemeModel
from ..figures import market_value
from ..figures.bounds import outside
from ..figures.sector_kpis import profile_for


def f1(figs: dict[str, CompanyFigures], pieces: dict[str, str] | None) -> list[Finding]:
    """Every company's figures are of its current piece, and every figure names its source."""
    out = []
    for s, f in sorted(figs.items()):
        if pieces is not None and s in pieces and f.piece_hash != pieces[s]:
            out.append(Finding(code="F1", severity="P0", subject=s, message="figures of an older piece than the stored page's"))
        bad = [k for k, fv in f.figures.items() if fv.usable() and not fv.source.kind]
        if bad:
            out.append(Finding(code="F1", severity="P0", subject=s, message=f"figures with no source: {', '.join(bad)}"))
    return out


def f2(model: ThemeModel) -> list[Finding]:
    """A market-value total missing a top-quartile member is marked incomplete (recomputed here from the members' figures)."""
    out = []
    for a in model.aggregates.values():
        if a.metric != "cap" or a.method != "sum":
            continue
        members = a.members + [e.symbol for e in a.excluded]
        caps, revs = {}, {}
        for s in members:
            f = model.companies[s].figures if s in model.companies else None
            caps[s] = f.figures["cap"].value if f and "cap" in f.figures and f.figures["cap"].usable() else None
            revs[s] = f.figures["revenue"].value if f and "revenue" in f.figures and f.figures["revenue"].usable() else None
        complete, missing = market_value.completeness(caps, revs)
        if a.complete and not complete:
            out.append(Finding(code="F2", severity="P0", subject=a.id, message=f"said complete, missing a top-quartile value: {', '.join(missing)}", refs=missing))
    return out


def f3(model: ThemeModel) -> list[Finding]:
    """No usable figure outside its family bounds (n.m. decided on the model)."""
    out = []
    fam = {ml.def_.id: ml.def_.family for ml in model.layers}
    for s, mc in sorted(model.companies.items()):
        f = mc.figures
        if f is None:
            continue
        family = fam.get(mc.decision.layer_id or "", "")
        for k, fv in f.figures.items():
            if fv.usable() and outside(k, fv.value, family):
                out.append(Finding(code="F3", severity="P0", subject=s, message=f"{k} {fv.value:g} outside the {family or 'default'} bounds, counted"))
    return out


def f4(model: ThemeModel) -> list[Finding]:
    out = []
    for s, mc in sorted(model.companies.items()):
        f = mc.figures
        if f is None or not mc.decision.counted():
            continue
        for k, fv in f.figures.items():
            for fl in fv.flags:
                if fl.startswith("F4:"):
                    out.append(Finding(code="F4", severity="P1", subject=s, message=f"{k}: {fl[4:].strip()}"))
    return out


def f5(model: ThemeModel) -> list[Finding]:
    """A conglomerate counts by its segment only: in a revenue sum only when attributed, never in a margin median."""
    out = []
    congl = {s for s, mc in model.companies.items() if mc.decision.role == "conglomerate_segment"}
    for a in model.aggregates.values():
        hit = sorted(congl & set(a.members))
        if not hit:
            continue
        if a.method == "median":
            out.append(Finding(code="F5", severity="P0", subject=a.id, message=f"a conglomerate's whole-company figure in a median: {', '.join(hit)}"))
        elif a.method == "sum" and a.metric in ("revenue", "cap"):
            missing = [s for s in hit if s not in (a.extra.get("attributed") or {})]
            if missing:
                out.append(Finding(code="F5", severity="P0", subject=a.id, message=f"counted whole, not by segment: {', '.join(missing)}"))
    return out


def f6(model: ThemeModel) -> list[Finding]:
    """A parent and its subsidiary in one revenue sum are netted."""
    out = []
    for a in model.aggregates.values():
        if a.method != "sum" or a.metric != "revenue":
            continue
        ms = set(a.members)
        netted = {n["symbol"] for n in a.extra.get("netted") or []}
        for s in ms:
            p = model.companies[s].company.parent if s in model.companies else None
            if p is not None and p.symbol in ms and s not in netted:
                out.append(Finding(code="F6", severity="P0", subject=a.id, message=f"{s} summed with its parent {p.symbol}"))
    return out


def f7(model: ThemeModel) -> list[Finding]:
    out = []
    fam = {ml.def_.id: ml.def_.family for ml in model.layers}
    for s, mc in sorted(model.companies.items()):
        f = mc.figures
        if f is None or not f.ops.profile:
            continue
        want = profile_for(fam.get(mc.decision.layer_id or "", ""))
        if f.ops.profile != want:
            out.append(Finding(code="F7", severity="P1", subject=s, message=f"operating profile {f.ops.profile}, its family's is {want}"))
        for k, fv in f.ops.kpis.items():
            if fv.state == "check":
                out.append(Finding(code="F7", severity="P1", subject=s, message=f"{k}: {'; '.join(fv.flags)}"))
    return out


def f8(model: ThemeModel) -> list[Finding]:
    """Quarter labels come from the period end."""
    out = []
    for s, mc in sorted(model.companies.items()):
        for q in (mc.figures.quarters if mc.figures else []):
            if q.state == "ok" and (not q.period_end or q.label != date.fromisoformat(q.period_end).strftime("%b %Y")):
                out.append(Finding(code="F8", severity="P0", subject=s, message=f"quarter “{q.label}” not labelled from its period end {q.period_end}"))
    for sr in model.series.values():
        for p in sr.points:
            if sr.metric.startswith("quarter") and (not p.end or p.label != date.fromisoformat(p.end).strftime("%b %Y")):
                out.append(Finding(code="F8", severity="P0", subject=sr.id, message=f"point “{p.label}” not labelled from its period end"))
    return out


def f9(model: ThemeModel) -> list[Finding]:
    """One currency and one unit per aggregate's figures."""
    out = []
    for a in model.aggregates.values():
        if a.method not in ("median", "sum", "weighted"):
            continue
        units, curs = set(), set()
        for s in a.members:
            f = model.companies[s].figures if s in model.companies else None
            fv = (f.figures.get(a.metric) or f.lender.get(a.metric) or f.insurer.get(a.metric) or f.us.get(a.metric)) if f else None
            if fv is not None and fv.usable():
                units.add(fv.unit)
                if fv.currency:
                    curs.add(fv.currency)
        if len(units) > 1 or len(curs) > 1:
            out.append(Finding(code="F9", severity="P0", subject=a.id, message=f"mixed units {sorted(units)} or currencies {sorted(curs)}"))
    return out


def check(model: ThemeModel, figs: dict[str, CompanyFigures], pieces: dict[str, str] | None = None) -> list[Finding]:
    return f1(figs, pieces) + f2(model) + f3(model) + f4(model) + f5(model) + f6(model) + f7(model) + f8(model) + f9(model)
