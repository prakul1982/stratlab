"""F: what every section builder shares: the context (the model and what stages D and E made of it) and small helpers over the model.
Nothing here computes a number: counts, medians and sums are the model's aggregates, printed through docs/spec cells."""
from __future__ import annotations

from dataclasses import dataclass, field

from ...contracts import Insight, ModelLayer, ThemeModel
from .. import fmt, refs
from .. import spec as S


@dataclass
class Ctx:
    model: ThemeModel
    kind: str                                     # analysis | guide | web
    blurbs: dict[str, str] = field(default_factory=dict)
    layer_text: dict[str, str] = field(default_factory=dict)
    insights: list[Insight] = field(default_factory=list)
    primer: dict | None = None
    omitted: list[dict] = field(default_factory=list)

    def omit(self, kind: str, why: str, sid: str = "") -> None:
        self.omitted.append({"kind": kind, "id": sid or kind, "why": why})


def usable(ctx: Ctx, ref: str) -> bool:
    return refs.usable(ctx.model, ref)


def shown_layers(ctx: Ctx) -> list[ModelLayer]:
    """The layers a document shows, in their order: those with a member counted or listed."""
    return [x for x in ctx.model.layers if x.members or x.adjacent]


def counted_layers(ctx: Ctx) -> list[ModelLayer]:
    """Layers with figures of their own (counted members at or above the floor, M5)."""
    out = []
    for x in ctx.model.layers:
        a = ctx.model.aggregates.get(f"layer:{x.def_.id}:members:count")
        if x.members and a is not None and not a.extra.get("list_only"):
            out.append(x)
    return out


def is_lender_layer(ctx: Ctx, layer_id: str) -> bool:
    return f"layer:{layer_id}:nii_assets:median" in ctx.model.aggregates


def margin_key(ctx: Ctx, layer_id: str) -> str:
    """The margin a layer is shown with: EBITDA margin, or return on assets for a lender."""
    if usable(ctx, f"layer:{layer_id}:ebitda:median"):
        return "ebitda"
    if usable(ctx, f"layer:{layer_id}:roa:median"):
        return "roa"
    return "ebitda"


def count_spans(ctx: Ctx, ref: str, one: str, many: str) -> list[dict]:
    """"12 companies" as spans: the count a ref'd span, the noun words."""
    c = S.ref_cell(ctx.model, ref)
    return [c, {"text": " " + (one if c["value"] == 1 else many)}]


def by_revenue(ctx: Ctx, syms) -> list[str]:
    def rev(s):
        fv = refs.company_figure(ctx.model, s, "revenue")
        return fv.value if fv is not None and fv.usable() else None
    return sorted(syms, key=lambda s: (rev(s) is None, -(rev(s) or 0), s))


def by_cap(ctx: Ctx, syms) -> list[str]:
    def cap(s):
        fv = refs.company_figure(ctx.model, s, "cap")
        return fv.value if fv is not None and fv.usable() else None
    return sorted(syms, key=lambda s: (cap(s) is None, -(cap(s) or 0), s))


def raw(ctx: Ctx, ref: str):
    v = refs.value(ctx.model, ref)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def label(metric: str) -> str:
    return fmt.label(metric)


def layer_name(ctx: Ctx, lid: str) -> str:
    return next((x.def_.name for x in ctx.model.layers if x.def_.id == lid), lid)


NOTE_STATES = ("Marks used: n.m. is not meaningful (outside its family's bounds); n.a. is not applicable (a lender files no EBITDA, a loss "
               "has no P/E); n.c. is not comparable (another basis than its part's); – is not stored; * marks a one-off; ‡ marks a figure "
               "under check.")


def ctx_for(model: ThemeModel, kind: str, about: dict | None = None, ai_blurbs: dict | None = None, primer_raw: dict | None = None) -> Ctx:
    """Stages D and E for one document: the blurbs, layer text, insights and (for the guide) the primer, all from the model and the
    stored words handed in; pure."""
    from ...lens.insights import insights
    from ...narrative import blurbs, layer_text, primer
    return Ctx(model=model, kind=kind, blurbs=blurbs.blurbs(model, about, ai_blurbs), layer_text=layer_text.layer_text(model),
               insights=insights(model), primer=primer.validate(primer_raw, model) if primer_raw else None)


def assemble(ctx: Ctx, builders) -> "S.DocSpec":
    """The DocSpec of `ctx.kind` from its section builders, in order; the header and the counts every surface prints (C4)."""
    from ...contracts import DocSpec
    m = ctx.model
    sections = []
    for b in builders:
        got = b(ctx)
        for sec in (got if isinstance(got, list) else [got]):
            if sec is not None:
                sections.append(sec)
    header = {"name": m.header.name, "region": m.header.region, "theme_id": m.header.theme_id, "engine_version": m.header.engine_version}
    for k in ("prices_as_of", "figures_as_of", "built_at"):
        if usable(ctx, f"header:{k}"):
            header[k] = S.ref_cell(m, f"header:{k}")
    return DocSpec(kind=ctx.kind, theme_id=m.header.theme_id, sections=sections, header=header, counts=S.counts(m), omitted=list(ctx.omitted))
