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
    entries: dict[str, dict] = field(default_factory=dict)        # ov r1: {symbol: {"text", "url"}}, the encyclopedia's sentence of a company with no line of its own
    # cdeck4a (company plan 5.4, additive): the roll-up's input for the admin variant (model/rollup.documents: {"sets", "region"}) and
    # the members' trends (lens/insights.MemberTrends); None for every document as served, whose sections are then exactly as before
    mapped: bool = False           # deck241: the opening page is the map of the market value (its title says who holds most of it)
    findings_moved: list[dict] = field(default_factory=list)      # deck241: the opening page's findings, placed beside what they are about
    rollup: dict | None = None
    trends: Any = None

    def fresh(self, kind: str | None = None) -> "Ctx":
        """The same words for another document, or for a look at what a page would hold: nothing left out or moved yet."""
        return Ctx(self.model, kind or self.kind, self.blurbs, self.layer_text, self.insights, self.primer, [], self.lines, self.entries)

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
    one, else that none of its counted companies has a revenue figure stored (rel236: a part of one or two companies has its total like any
    other). Every document that draws a part's size says the part's own reason, never a guess."""
    if usable(ctx, f"layer:{lid}:revenue:sum"):
        return ""
    return "no revenue figure stored for its companies"


def counted_layers(ctx: Ctx) -> list[ModelLayer]:
    """Layers with medians of their own (counted members at or above the floor, M5): for a chart or a table of medians only. What is said of
    the largest part or company reads sized_layers and counted_members."""
    out = []
    for x in ctx.model.layers:
        a = ctx.model.aggregates.get(f"layer:{x.def_.id}:members:count")
        if x.members and a is not None and not a.extra.get("list_only"):
            out.append(x)
    return out


def sized_layers(ctx: Ctx) -> list[ModelLayer]:
    """Every part with a company counted, the largest by revenue first, whatever its number of companies. rel236 (the live Defence theme:
    Hindustan Aeronautics, the largest company, sits in a part of two; the part had no total, so the page called a smaller one the largest,
    and the company had no profile and no row in the price table): one reader for whatever is said of the largest part."""
    return sorted((x for x in ctx.model.layers if x.members), key=lambda x: -(raw(ctx, f"layer:{x.def_.id}:revenue:sum") or 0.0))


def counted_members(ctx: Ctx) -> list[str]:
    """Every company counted in any part, in the chain's order: what "the largest companies" are picked from on every page and sheet."""
    return [s for x in ctx.model.layers for s in x.members]


LEADERS = 3          # the theme's largest companies by market value that every list of its largest companies holds


def largest_companies(ctx: Ctx, n: int) -> list[str]:
    """The theme's `n` largest companies by revenue, the LEADERS largest by market value always among them, largest first."""
    counted = counted_members(ctx)
    by_rev = by_revenue(ctx, counted)
    lead = [s for s in by_cap(ctx, counted)[:min(LEADERS, n)] if s not in by_rev[:n]]
    keep = set(lead) | set(by_rev[:n - len(lead)])
    return [s for s in by_rev if s in keep]


FINANCIAL_FAMILIES = ("banks", "nbfc", "insurance")


def is_lender_layer(ctx: Ctx, layer_id: str) -> bool:
    """Whether a part's companies earn an income on money lent or held (banks, lenders, insurers) and not on sales. ov252 (step 5, US regional
    banks: "Customers buy what the companies make", a page of "n.a." margins): the SEC's banks file no net interest income over assets here, so
    a part of one of those families whose companies have no EBITDA margin is one too."""
    if f"layer:{layer_id}:nii_assets:median" in ctx.model.aggregates:
        return True
    fam = next((x.def_.family for x in ctx.model.layers if x.def_.id == layer_id), None)
    return fam in FINANCIAL_FAMILIES and not usable(ctx, f"layer:{layer_id}:ebitda:median")


def mostly_lenders(ctx: Ctx, lids: list[str]) -> bool:
    """Whether more than half of these parts are lenders' or insurers' (is_lender_layer)."""
    return bool(lids) and sum(1 for i in lids if is_lender_layer(ctx, i)) * 2 > len(lids)


def theme_margin_key(ctx: Ctx) -> str:
    """design round 3: the one margin a chart of every part shows: the one more parts have a median of (EBITDA margin, or a lender's
    return on assets); a part whose companies file the other is left out of that chart with a note, never drawn beside it."""
    from ...narrative.headlines import chart_margin
    return chart_margin(ctx.model)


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
    def sales(s):
        fv = refs.company_figure(ctx.model, s, "revenue")
        return fv.value if fv is not None and fv.usable() else 0
    return sorted(syms, key=lambda s: (cap(s) is None, -(cap(s) or 0), -(sales(s) or 0), s))          # ov r1: with no market value, by revenue, never by symbol


def with_cap(ctx: Ctx, syms) -> list[str]:
    """ov r1 (Defence's guide: JTL Defence, ₹19 cr of sales and no market value, as one of the three "largest by market value" of its part): those that have one,
    largest first; all of them by revenue where none has, or where those that have one make less than half of their revenue (market_value.speaks)."""
    from ...figures.market_value import speaks
    out = by_cap(ctx, syms)
    fig = lambda s, k: fv.value if (fv := refs.company_figure(ctx.model, s, k)) is not None and fv.usable() else None          # noqa: E731
    if not speaks({s: fig(s, "cap") for s in out}, {s: fig(s, "revenue") for s in out}):
        return by_revenue(ctx, out)
    return [s for s in out if refs.usable(ctx.model, f"co:{s}:cap")] or out


def raw(ctx: Ctx, ref: str):
    v = refs.value(ctx.model, ref)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def label(metric: str) -> str:
    return fmt.label(metric)


def in_words(name: str) -> str:
    """A measure's label inside a line ("Net margin" -> "net margin"); an acronym keeps its capitals ("EBITDA margin", "P/E")."""
    return name[:1].lower() + name[1:] if name[1:2].islower() else name


def layer_name(ctx: Ctx, lid: str) -> str:
    return next((x.def_.name for x in ctx.model.layers if x.def_.id == lid), lid)


def _note_states() -> str:
    """The marks a table of company figures uses, said once: the states printed for a value, then figures/marks' marks (one table for
    every document, f4 round 2)."""
    from ...figures import marks
    return ("What is printed for a figure: " + "; ".join(f"{t} is {m}" for t, m in marks.STATES) + ". Flagged by our checks: " + "; ".join(f"{g}: {m}" for g, m in
                                                                                                  marks.MARKS.values()) + ".")


NOTE_STATES = _note_states()


def ctx_for(model: ThemeModel, kind: str, about: dict | None = None, ai_blurbs: dict | None = None, primer_raw: dict | None = None) -> Ctx:
    """Stages D and E for one document: the blurbs, layer text, insights and (for the guide) the primer, all from the model and the
    stored words handed in; pure."""
    from ...lens.insights import insights
    from ...narrative import blurbs, layer_text, primer
    lines = blurbs.candidates(model, about, ai_blurbs)
    return Ctx(model=model, kind=kind, blurbs=blurbs.first_lines(lines), lines=lines, entries=getattr(about, "entries", None) or {},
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
    if ctx.findings_moved:
        from .pictures import place_findings
        sections = place_findings(ctx, sections)
    if any(b.meta.get("behind") for s in sections for b in s.blocks):
        from .pictures import tables_behind
        sections = tables_behind(ctx, sections)
    sections = [with_mark_notes(ctx, sec) for sec in sections]
    sections = marks_in_use(ctx, sections)
    if ctx.kind in ("analysis", "web", "guide"):      # design round 2: the guide too (D3 covers it)
        sections = varied(sections)
    header = {"name": m.header.name, "region": m.header.region, "theme_id": m.header.theme_id, "engine_version": m.header.engine_version}
    for k in ("prices_as_of", "figures_as_of", "built_at"):
        if usable(ctx, f"header:{k}"):
            header[k] = S.ref_cell(m, f"header:{k}")
    return DocSpec(kind=ctx.kind, theme_id=m.header.theme_id, sections=sections, header=header, counts=S.counts(m), omitted=list(ctx.omitted))


def marks_in_use(ctx: Ctx, sections: list) -> list:
    """ov266 ("Marks used in this document", with marks no page of it printed): the legend keeps a state ("n.m.", "few") a cell of the document prints, a flag's name
    where a figure printed carries that flag, and "Listed" where a company is."""
    from ...figures import marks
    at = [(i, j) for i, s in enumerate(sections) for j, b in enumerate(s.blocks) if any(str(r.get("key")).startswith("mark:") for r in b.rows)]
    if not at:
        return sections
    said: set[str] = set()

    def read(x):
        if isinstance(x, dict):
            if isinstance(x.get("text"), str):
                said.add(x["text"].strip())
            for v in x.values():
                read(v)
        elif isinstance(x, list | tuple):
            for v in x:
                read(v)
    for s in sections:
        read([b.meta for b in s.blocks])
        read([[r for r in b.rows if not str(r.get("key")).startswith("mark:")] for b in s.blocks])
    named = {marks.name(marks.mark_of(refs.company_figure(ctx.model, s, k))) for sec in sections for s, k in marked_cells(ctx.model, sec)}
    states = {t for t, _ in marks.STATES}
    flags = {g for g, _ in marks.MARKS.values()}
    listed = any(not c.decision.counted() and c.decision.layer_id for c in ctx.model.companies.values())

    def used(mark: str) -> bool:
        return mark in said if mark in states else mark in named if mark in flags else listed if mark == "Listed" else True
    for i, j in at:
        b = sections[i].blocks[j]
        rows = [r for r in b.rows if not str(r.get("key")).startswith("mark:") or used(r["cells"]["mark"]["text"])]
        blocks = list(sections[i].blocks)
        blocks[j] = b.model_copy(update={"rows": rows})
        sections = [*sections[:i], sections[i].model_copy(update={"blocks": blocks}), *sections[i + 1:]]
    return sections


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
            # ov r1 (DLF's page: its net margin drawn at 53.9% over an EBITDA margin of 17.7%, "not reconciled" on no page): the latest year of a line drawn is
            # the figure itself
            if len(parts) == 5 and parts[2] == "hist" and refs.display(model, r) == refs.display(model, f"co:{parts[1]}:{parts[3]}"):
                parts = [parts[0], parts[1], parts[3]]
            if len(parts) != 3:
                continue
            _, sym, key = parts
            if marks.mark_of(refs.company_figure(model, sym, key)) and (sym, key) not in out:
                out.append((sym, key))
    return out


def with_mark_notes(ctx: Ctx, sec):
    """f4 round 2 (the coordinator's F4: an anomalous figure reaches print with its mark and a note saying what it is): a section that
    prints a marked company figure gets a "Figures to read with care" table under its blocks, one row a marked figure: the company, the figure as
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
    cols = [S.col("name", "Company"), S.col("figure", "Figure"), S.col("value", "As printed", True), S.col("note", "Why")]
    note = S.table(f"marks:{sec.id}", "Figures to read with care", cols, rows, S.sentence(marks.legend_text(used)), priority=3,
                   appendix=sec.kind == "appendix")
    # design round 1: placed last (a secondary table: under the page's blocks where there is room, else in the appendix); placed before
    # the section's first table it broke a part's page, its picture beside its table
    return sec.model_copy(update={"blocks": list(sec.blocks) + [note]})


def of_part(ctx: "Ctx", lid: str, what: str, named: bool = True, some: dict | None = None, sym: str = "") -> list[dict]:
    """ov266 ("Tata Consultancy Services has 34.4% of the sales of Large-scale outsourcing"): what a company's share of a part is a share of, in the one wording of a whole
    (layer_text.counted_whole): " of the sales of the companies in <part>, counted whole". `named` false where the sentence has named the companies already; `some` the
    count of those with a figure, where not all have one; `sym` the company, said by its one business where it is counted by that."""
    from ...narrative import layer_text as LT
    from ...narrative import text as T
    who = [{"text": " of the "}, some, {"text": (" company" if some["value"] == 1 else " companies") + " with a figure in "}] if some else [{"text": " of the companies in "}]
    own = refs.own_part(ctx.model, sym) if sym else ""
    return [{"text": f" of the {what}"}, *([*who, S.layer_cell(ctx.model, lid)] if named else []), *([{"text": f", by its {own} business"}] if own else
            T.fill(", " + LT.counted_whole(ctx.model, lid), ctx.model) or [{"text": ", " + LT.WHOLE}])]


def groups_apart(ctx: "Ctx", margins: bool = True) -> list[dict]:
    """ov266 (FMCG: "67.5% of the operating profit comes from" two parts, ITC's cigarettes in none of it and the page silent): the groups counted by one of their businesses,
    whose margins are the whole group's (no sentence opens on a name), said on every page of margins and profits that leaves them out (`margins` false: a page of whole companies' sales). [] where there is none."""
    some = [s for x in ctx.model.layers for s in x.members if refs.own_part(ctx.model, s)]
    if not some:
        return []
    names = [z for i, s in enumerate(some) for z in ([{"text": " and " if i == len(some) - 1 else ", "}] if i else []) + [S.name_cell(ctx.model, s)]]
    own = refs.own_part(ctx.model, some[0]) if len(some) == 1 else ""
    if not margins:
        return [{"text": f" Only the {own} business of " if own else " Only one business each of "}, *names,
                {"text": " is counted in the theme, so " + ("the company is left out." if own else "the companies are left out.")}]
    return [{"text": " The margins on file of "}, *names, {"text": (f" are the whole group's, not its {own} business's" if own else " are those of the whole groups, not of the businesses counted") +
                                                          ", so they are left out."}]


def title_fits(spans: list[dict]) -> bool:
    """Whether a page's title stands on its two lines; by its length alone where no page can be laid out (the words are still made)."""
    text = "".join(str(x.get("text") or "") for x in spans)
    try:
        from ...layout import measure as ms
        from ...layout import paginate as PG
    except ImportError:
        return len(text) <= 110
    w = PG.tk.CONTENT_W - PG.MARK_ROOM
    return ms.fit_lines(text, PG.title_size(text, w), w, 2, head=True)[1]
