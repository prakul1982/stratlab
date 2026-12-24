"""Plan gating of the engine's figures (release 3 integration, builder C): what a viewer's plan shows, exactly as v1 gates business updates.

v1's rule (app/biz_updates._allowed, used by /theme-dive/business and the theme deck's business slides): the figures read from business
updates are shown only when the viewer's plan includes the "biz_updates" feature (Basic and up; plans.allows). Release 3's readers
(figures/sector_reads, segment_splits, measures) put those figures into the one shared model and tag each by its source:
SourceRef.kind "business_update", or "document_read" (a company's stored deep-dive document read, the same operating measures).

For a viewer whose plan does not include business updates, `for_viewer` returns the model rebuilt without every figure and reported
segment of those kinds (model/build.build_model is pure: the aggregates, the lens KPIs and their "not disclosed" counts, the segment mix
and the headlines all come out as if the figures had never been read), so no surface (page, deck, guide) can print or aggregate them. A
model with no such figure is returned as it is, and so is the model for a viewer whose plan has the feature. The rebuilt model is kept in
the store under the original model's hash, so it is built once per model."""
from __future__ import annotations

from typing import Any

from .contracts import CompanyFigures, FigureValue, Membership, Segment, ThemeModel, model_from_json

GATED = ("business_update", "document_read")
FEATURE = "biz_updates"


def allowed(profile: dict | None) -> bool:
    """v1's rule for business updates (biz_updates._allowed): the viewer's plan includes them. No profile (a background build, a
    signed-out reader) is not allowed."""
    if not profile:
        return False
    from .. import biz_updates
    return bool(biz_updates._allowed(profile))


def _gated(fv: FigureValue | None) -> bool:
    return fv is not None and fv.source is not None and fv.source.kind in GATED


def _seg_gated(s: Segment) -> bool:
    return s.source_ref is not None and s.source_ref.kind in GATED


def has_gated(model: ThemeModel) -> bool:
    for mc in model.companies.values():
        if any(_seg_gated(s) for s in mc.company.segments):
            return True
        f = mc.figures
        if f is None:
            continue
        for bucket in (f.figures, f.lender, f.insurer, f.us, f.working_capital, f.ops.kpis):
            if any(_gated(v) for v in bucket.values()):
                return True
        if any(_gated(v) for vs in f.history.values() for v in vs):
            return True
    return False


def strip(f: CompanyFigures) -> CompanyFigures:
    """A company's figures without those of the gated sources."""
    def keep(d: dict[str, FigureValue]) -> dict[str, FigureValue]:
        return {k: v for k, v in d.items() if not _gated(v)}
    return f.model_copy(update={"figures": keep(f.figures), "lender": keep(f.lender), "insurer": keep(f.insurer), "us": keep(f.us),
                                "working_capital": keep(f.working_capital), "ops": f.ops.model_copy(update={"kpis": keep(f.ops.kpis)}),
                                "history": {k: [v for v in vs if not _gated(v)] for k, vs in f.history.items()}})


def membership_of(model: ThemeModel) -> Membership:
    """The membership a model was built from, as far as its build reads it (layers and decisions)."""
    return Membership(theme_id=model.header.theme_id, region=model.header.region, name=model.header.name,
                      layers=[ml.def_ for ml in model.layers], decisions=[mc.decision for mc in model.companies.values()])


def without(model: ThemeModel, store=None) -> ThemeModel:
    """The model rebuilt with no figure or reported segment of the gated sources (pure in the model; the lens maps names with the rules and
    the answers kept in `store`, never asking)."""
    from .lens import mapping as lens_mapping
    from .model.build import build_model
    mem = membership_of(model)
    comps = {s: mc.company.model_copy(update={"segments": [x for x in mc.company.segments if not _seg_gated(x)]})
             for s, mc in model.companies.items()}
    figs = {s: strip(mc.figures) for s, mc in model.companies.items() if mc.figures is not None}
    seg_maps = lens_mapping.maps_for(mem, comps, mem.name, None, store)
    rebuilt = build_model(mem, comps, figs, model.header.built_at, claims=model.claims, segment_maps=seg_maps)
    # the header is the original's (its dates and input hashes say what was read; what is shown is the plan's)
    return rebuilt.model_copy(update={"header": model.header})


def for_viewer(model: ThemeModel, ok: bool, store=None) -> ThemeModel:
    """The model a viewer is shown: as built when their plan includes business updates or nothing in it is gated, else `without`
    (kept in the store under the original model's hash)."""
    if ok or not has_gated(model):
        return model
    if store is None:
        return without(model)
    from . import hashing
    from .contracts import to_json
    got: Any = store.get_or_build("model", ["plan-gated", hashing.model_hash(model)], lambda: to_json(without(model, store)),
                                  label=model.header.theme_id, region=model.header.region)
    return model_from_json(got)
