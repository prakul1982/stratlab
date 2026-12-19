"""The golden themes' engine model with each member's figures put through the figures stage's family bounds (rm199: kept from the deleted
run script tests/theme_engine/r3c_switch_run.py, which graded v1's deck beside it; the layout tests still build on it)."""
from __future__ import annotations

from tests.theme_engine import r2b_fixtures as F


def golden_model(slug: str):
    """r2b_fixtures.golden's model, with each member's figures put through the figures stage's family bounds (figures/bounds.apply, as
    figures/company.company_figures does in production; the fixture reads the capture's rows without them, which the M and F gates would
    report as F3 P0s that a live build never has)."""
    from app.theme_engine.contracts import Claims
    from app.theme_engine.figures import bounds
    from app.theme_engine.model.build import build_model
    from tools import golden as G
    d = G.inputs(slug)
    model, about = F.golden(slug)
    mem, comps = G.membership_of(d)
    fam = {x.id: x.family for x in mem.layers}
    figs = {}
    for s, mc in model.companies.items():
        f = mc.figures
        if f is None:
            continue
        family = fam.get(mc.decision.layer_id or "", "")
        figs[s] = f.model_copy(update={"figures": bounds.apply(f.figures, family, f.history), "lender": bounds.apply(f.lender, family)})
    m = d.get("map") or {}
    model = build_model(mem, comps, figs, F.WHEN, claims=Claims(tailwinds=list(m.get("tailwinds") or []), risks=list(m.get("risks") or [])))
    return d, mem, model, figs, about


