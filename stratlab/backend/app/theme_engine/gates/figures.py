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
    """F4 (P1), as the plan words it: "YoY jumps above 15 pp, ROCE or ROE above 100%, or net margin above EBITDA margin are flagged". The
    gate checks that such a figure is flagged where it is printed (the coordinator's decision, f4 round 2): an anomaly (figures/bounds.
    anomalies, on a counted member's figures in state "ok") that has no "unusual" flag and note would reach a median, a total and a printed surface
    unmarked, and is a finding; one carrying its mark and note is the gate passing. The documents' half (a marked figure printed without
    its mark, its note or the mark's meaning) is f4_docs."""
    from ..figures import bounds, marks
    out = []
    fam = {ml.def_.id: ml.def_.family for ml in model.layers}
    for s, mc in sorted(model.companies.items()):
        f = mc.figures
        if f is None or not mc.decision.counted():
            continue
        family = fam.get(mc.decision.layer_id or "", "")
        for group, hist in ((f.figures, f.history), (f.lender, None)):
            for k, items in sorted(bounds.anomalies(group, family, hist).items()):
                fv = group[k]
                if marks.mark_of(fv) != "unusual" or not marks.note_of(fv):
                    out.append(Finding(code="F4", severity="P1", subject=s,
                                       message=f"{k}: {'; '.join(n for _f, n in items)}, printed and counted without its mark and note"))
    return out


def _docspec(x):
    from ..contracts import DocSpec
    return x if isinstance(x, DocSpec) else DocSpec.model_validate(x)


def f4_docs(model: ThemeModel, docs: dict) -> list[Finding]:
    """F4's documents' half: every company figure a document prints with a flag (figures/marks) prints no symbol, its note in the same
    section (a "co:<SYM>:<key>:note" cell) and, somewhere in the document, the flag's meaning; each that does not is a P1."""
    from ..docs import refs
    from ..docs import spec as S
    from ..figures import marks
    out = []
    for kind, raw in sorted((docs or {}).items()):
        if raw is None:
            continue
        try:                                         # a DocSpec (or its JSON); documents of another shape (a test's) are C's alone
            spec = _docspec(raw)
            plain = " ".join(t for _w, t, r, _d in S.printed(spec) if not r)
        except Exception:
            continue
        plain += " " + " ".join(str((it.get("badge") or "")) for sec in spec.sections for b in sec.blocks for it in (b.meta or {}).get("items") or []
                                if isinstance(it, dict))
        for sec in spec.sections:
            cells = [(w, t, r) for b in sec.blocks for w, t, r in S._walk([b.rows, b.meta], f"{sec.id}.{b.id or b.kind}")]
            notes = {r for _w, _t, r in cells if r and r.endswith(":note")}
            seen = set()
            for w, t, r in cells:
                if not r or not r.startswith("co:") or r.count(":") != 2 or (r, t) in seen:
                    continue
                seen.add((r, t))
                _, sym, key = r.split(":")
                subject = f"{kind}:{w}"
                if any(x in t for x in marks.SYMBOLS):            # Release 230: said in words, never with a symbol to look up
                    out.append(Finding(code="F4", severity="P1", subject=subject, message=f"{sym} {key} printed {t!r} with a symbol", refs=[r]))
                g = marks.name(marks.mark_of(refs.company_figure(model, sym, key)))
                if not g:
                    continue
                if f"{r}:note" not in notes:
                    out.append(Finding(code="F4", severity="P1", subject=subject, message=f"{sym} {key} flagged and printed with no note saying why",
                                       refs=[r]))
                if g not in plain:
                    out.append(Finding(code="F4", severity="P1", subject=subject, message=f"{g!r} is flagged with no meaning in the document",
                                       refs=[r]))
    uniq, keys = [], set()
    for f in out:
        if (f.subject, f.message) not in keys:
            keys.add((f.subject, f.message))
            uniq.append(f)
    return uniq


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


def f10(model: ThemeModel) -> list[Finding]:
    """ov252: every total, median and count worked out again from the figures of the companies it names, and one set of companies everywhere: the
    theme's are its parts' together, each in one part, and no total or median holds a company its part doesn't count."""
    from statistics import median

    from ..model.build import counted_amounts
    parts = {f"layer:{x.def_.id}": set(x.members) for x in model.layers}
    every = [s for ms in parts.values() for s in ms]
    parts["theme"] = set(every)
    out = [Finding(code="F10", severity="P0", subject=s, message="counted in two parts") for s in sorted({s for s in every if every.count(s) > 1})]
    amounts = counted_amounts(model)
    for a in model.aggregates.values():
        ms = parts.get(a.scope)
        if ms is None or a.method not in ("sum", "median", "count"):
            continue
        if strange := sorted(set(a.members) - ms):
            out.append(Finding(code="F10", severity="P0", subject=a.id, message=f"holds {', '.join(strange[:4])}, not counted there"))
        want = None
        if a.metric == "members" and a.method == "count":
            want = float(len(ms))
        elif a.method == "sum" and a.metric in ("revenue", "cap"):
            got = amounts[a.scope][0 if a.metric == "revenue" else 1]
            want = sum(got[s] for s in a.members if s in got) if a.members else None
        elif a.method == "median" and a.metric != "net_all":
            vals = []
            for s in a.members:
                f = model.companies[s].figures
                fv = next((g[a.metric] for g in (f.figures, f.lender, f.insurer, f.us) if a.metric in g), None) if f else None
                if fv is None or fv.value is None:
                    vals = None                      # an industry's own measure, held elsewhere: its own checks read it
                    break
                vals.append(fv.value)
            want = median(vals) if vals else None
        if want is not None and (a.value is None or abs(a.value - want) > max(0.0051, abs(want) * 1e-6)):
            out.append(Finding(code="F10", severity="P0", subject=a.id, message=f"is {a.value} and its companies' figures give {want:.4f}"))
    return out


def check(model: ThemeModel, figs: dict[str, CompanyFigures], pieces: dict[str, str] | None = None) -> list[Finding]:
    return f1(figs, pieces) + f2(model) + f3(model) + f4(model) + f5(model) + f6(model) + f7(model) + f8(model) + f9(model) + f10(model)
