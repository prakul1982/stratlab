"""F: what every section builder shares: the context (the model and what stages D and E made of it) and small helpers over the model.
Nothing here computes a number: counts, medians and sums are the model's aggregates, printed through docs/spec cells."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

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
    lines: dict[str, list[str]] = field(default_factory=dict)     # polish171: each company's plain lines, best first (blurbs.candidates)
    # cdeck4a (company plan 5.4, additive): the roll-up's input for the admin variant (model/rollup.documents: {"sets", "region"}) and
    # the members' trends (lens/insights.MemberTrends); None for every document as served, whose sections are then exactly as before
    rollup: dict | None = None
    trends: Any = None

    def omit(self, kind: str, why: str, sid: str = "") -> None:
        self.omitted.append({"kind": kind, "id": sid or kind, "why": why})


def usable(ctx: Ctx, ref: str) -> bool:
    return refs.usable(ctx.model, ref)


def shown_layers(ctx: Ctx) -> list[ModelLayer]:
    """The layers a document shows, in their order: those with a member counted or listed."""
    return [x for x in ctx.model.layers if x.members or x.adjacent]


def size_why(ctx: Ctx, lid: str) -> str:
    """sweep198 (the golden Cement guide: "Branded cement with specialty products", J K Cements and Dalmia Bharat, drawn "no revenue
    stored" though both file revenue): why a part with a company counted has no revenue total, in words with no figure: "" when it has
    one; a part under its floor of companies (M5: a list, with no median and no total computed) says so; else none of its counted
    companies has a revenue figure stored. Every document that draws a part's size says the part's own reason, never a guess."""
    if usable(ctx, f"layer:{lid}:revenue:sum"):
        return ""
    a = ctx.model.aggregates.get(f"layer:{lid}:members:count")
    if a is not None and a.extra.get("list_only"):
        return "too few companies for a total"
    return "no revenue figure stored for its companies"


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


def theme_margin_key(ctx: Ctx) -> str:
    """design round 3: the one margin a chart of every part shows: the one more parts have a median of (EBITDA margin, or a lender's
    return on assets); a part whose companies file the other is left out of that chart with a note, never drawn beside it."""
    from ...narrative.headlines import chart_margin
    return chart_margin(ctx.model)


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


def _note_states() -> str:
    """The marks a table of company figures uses, said once: the states printed for a value, then figures/marks' marks (one table for
    every document, f4 round 2)."""
    from ...figures import marks
    return ("Marks used: " + "; ".join(f"{t} is {m}" for t, m in marks.STATES) + "; " + "; ".join(f"{g} marks a figure {m}" for g, m in
                                                                                                  marks.MARKS.values()) + ".")


NOTE_STATES = _note_states()


def ctx_for(model: ThemeModel, kind: str, about: dict | None = None, ai_blurbs: dict | None = None, primer_raw: dict | None = None) -> Ctx:
    """Stages D and E for one document: the blurbs, layer text, insights and (for the guide) the primer, all from the model and the
    stored words handed in; pure."""
    from ...lens.insights import insights
    from ...narrative import blurbs, layer_text, primer
    lines = blurbs.candidates(model, about, ai_blurbs)
    return Ctx(model=model, kind=kind, blurbs=blurbs.first_lines(lines), lines=lines,
               layer_text=layer_text.layer_text(model),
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
    sections = [with_mark_notes(ctx, sec) for sec in sections]
    if ctx.kind in ("analysis", "web", "guide"):      # design round 2: the guide too (D3 covers it)
        sections = varied(sections)
    header = {"name": m.header.name, "region": m.header.region, "theme_id": m.header.theme_id, "engine_version": m.header.engine_version}
    for k in ("prices_as_of", "figures_as_of", "built_at"):
        if usable(ctx, f"header:{k}"):
            header[k] = S.ref_cell(m, f"header:{k}")
    return DocSpec(kind=ctx.kind, theme_id=m.header.theme_id, sections=sections, header=header, counts=S.counts(m), omitted=list(ctx.omitted))


MOVABLE = frozenset({"economics", "size_valuation", "balance", "quarter", "events", "price", "ownership", "claims", "scorecard", "trend_revenue",
                     "trend_margin", "growth_margin", "bridge", "family_kpis", "drivers", "costs", "industry_figures"})
_FAMILY = {"share_bars": "bars", "layer_bars": "bars"}


def _lead(sec) -> str:
    b = sec.blocks[0] if sec.blocks else None
    if b is None or not b.visual:
        return ""
    k = "layer_bars" if b.kind == "valuation_dots" and b.meta.get("layers") else b.kind      # B's dots by part are drawn as bars
    return _FAMILY.get(k, k)


def varied(sections: list) -> list:
    """The figures pages reordered so that no two in a row lead with the same kind of picture (design round 1, D3): a page that would
    follow one of its own kind swaps with the next page that does not; the story's own order (cover, chain, parts, lens) is kept."""
    out = list(sections)
    for i in range(1, len(out)):
        if out[i].kind not in MOVABLE or not _lead(out[i]) or _lead(out[i]) != _lead(out[i - 1]):
            continue
        for j in range(i + 1, len(out)):
            if out[j].kind in MOVABLE and _lead(out[j]) != _lead(out[i - 1]) and (j + 1 >= len(out) or _lead(out[i]) != _lead(out[j + 1])
                                                                                  or j > i + 1):
                out.insert(i, out.pop(j))
                break
    return out


def marked_cells(model: ThemeModel, sec) -> list[tuple[str, str]]:
    """(symbol, figure key) of every company figure a section prints with a mark (figures/marks), in the order printed, each once."""
    from ...figures import marks
    out: list[tuple[str, str]] = []
    for b in sec.blocks:
        for _w, _t, r in S._walk([b.rows, b.meta], b.id or b.kind):
            if not r or not r.startswith("co:") or r.endswith(":note"):
                continue
            parts = r.split(":")
            if len(parts) != 3:
                continue
            _, sym, key = parts
            if marks.mark_of(refs.company_figure(model, sym, key)) and (sym, key) not in out:
                out.append((sym, key))
    return out


def with_mark_notes(ctx: Ctx, sec):
    """f4 round 2 (the coordinator's F4: an anomalous figure reaches print with its mark and a note saying what it is): a section that
    prints a marked company figure gets a "Marked figures" table under its blocks, one row a marked figure: the company, the figure as
    printed with its mark, and its note (a "co:<SYM>:<key>:note" id, so C1 reproduces it), with the meanings of the marks it uses, placed
    before the section's first table.
    (A "Note" column in the section's own tables was tried: the members tables, already carrying each company's words, then ran past
    their pages, L1/L5.)"""
    from ...figures import marks
    m = ctx.model
    if sec.kind == "appendix" and any(b.id == "notes" for b in sec.blocks):
        return sec                 # design round 1: the appendix says its marked figures in its notes table (docs/sections/appendix)
    got = marked_cells(m, sec)
    if not got:
        return sec
    rows = [S.row(f"{s}:{k}", {"name": S.name_cell(m, s), "figure": S.text_cell(fmt.label(k)), "value": S.ref_cell(m, f"co:{s}:{k}"),
                               "note": S.ref_cell(m, f"co:{s}:{k}:note")}) for s, k in got]
    used = [marks.mark_of(refs.company_figure(m, s, k)) for s, k in got]
    cols = [S.col("name", "Company"), S.col("figure", "Figure"), S.col("value", "As printed", True), S.col("note", "What its mark says")]
    note = S.table(f"marks:{sec.id}", "Marked figures", cols, rows, S.sentence(marks.legend_text(used)), priority=3,
                   appendix=sec.kind == "appendix")
    # design round 1: placed last (a secondary table: under the page's blocks where there is room, else in the appendix); placed before
    # the section's first table it broke a part's page, its picture beside its table
    return sec.model_copy(update={"blocks": list(sec.blocks) + [note]})