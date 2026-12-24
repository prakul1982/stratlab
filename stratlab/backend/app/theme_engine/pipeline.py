"""The engine's stages run in order for one theme (plan 3.1: A -> B -> C -> H), pure in the readers it is given.

`run(region, theme, m, v1_dive, src, page_facts, index_row, store, built_at)` -> Built(membership, companies, figures, model, report, model_key).
- A: builder A's universe (app/theme_engine/universe, `build_membership`) when it is there, else compat.membership_from_v1.
- B: each member's figures from its piece (facts.read_piece: by content hash), worked out in the build (store.NOT_KEPT);
  operating KPIs by layer family, events.
- C: model/build.build_model.
- H: gates/run.run_gates.
Nothing here holds theme data between calls (no module cache): the leak test builds A, then B sharing a company, then A again."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import compat, hashing
from .contracts import Company, CompanyFigures, GateReport, Membership, ThemeModel
from .figures import company as fig_company
from .figures import events as fig_events
from .figures import sector_kpis
from .figures.facts import read_piece
from .model.build import build_model
from .store import Store


@dataclass
class Built:
    membership: Membership
    companies: dict[str, Company]
    figures: dict[str, CompanyFigures]
    model: ThemeModel
    report: GateReport
    model_key: str
    pieces: dict[str, str] = field(default_factory=dict)        # symbol -> piece hash read now (F1)
    took: dict[str, float] = field(default_factory=dict)        # perf211: seconds a stage took (a slow build's log line says which)


def membership_for(region: str, theme: str, m: dict, v1_dive: dict | None, src=None) -> tuple[Membership, dict[str, Company]]:
    try:
        from .universe import build_membership          # builder A
    except ImportError:
        build_membership = None
    if build_membership is not None:
        got = build_membership(region, theme, m, src=src)
        got = got if isinstance(got, tuple) else (got, {})
    else:
        got = compat.membership_from_v1(region, theme, m, v1_dive)
    from .lens import placing                           # R217: each part's industry settled by its companies, never by a word of its description
    return placing.settled(*got), got[1]


def run(region: str, theme: str, m: dict, v1_dive: dict | None, src, page_facts, index_row=None, store: Store | None = None,
        built_at: str | None = None, membership: tuple[Membership, dict[str, Company]] | None = None, lens_asker=None) -> Built:
    from .gates.run import run_gates
    store = store if store is not None else Store()
    took: dict[str, float] = {}
    at = time.monotonic()

    def lap(stage: str):
        nonlocal at
        now = time.monotonic()
        took[stage], at = round(took.get(stage, 0.0) + now - at, 1), now
    mem, comps = membership or membership_for(region, theme, m, v1_dive, src)
    prime = getattr(src, "prime", None)
    if callable(prime):                         # us211: every member's stored reads in a few calls, not some each
        prime([d.symbol for d in mem.decisions])
    lap("members")
    layer_family = {x.id: x.family for x in mem.layers}
    seg_reader = getattr(src, "segments", None)
    about = getattr(src, "about", None)
    metrics = getattr(src, "metrics", None)
    figures: dict[str, CompanyFigures] = {}
    pieces: dict[str, str] = {}
    from ..intel import sector_metrics
    for d in mem.decisions:
        s = d.symbol
        c = comps.get(s) or Company(symbol=s, region=region, name=s)
        if not c.segments and callable(seg_reader):
            try:
                c = c.model_copy(update={"segments": compat.segments_from(seg_reader(s))})
            except Exception as e:
                print("theme engine: segments not read:", s, type(e).__name__, str(e)[:100])
        comps[s] = c
        if d.role == "excluded":
            continue
        piece = read_piece(region, s, page_facts, index_row)
        pieces[s] = piece.hash
        fam = layer_family.get(d.layer_id or "", "")
        row_ = index_row(s) if callable(index_row) else None
        words = about(s) if callable(about) else None
        sector_piece = None
        if callable(metrics) and piece.facts:
            from .figures.rows import row_of
            r0 = row_of(region, s, piece.facts)
            sfam = sector_metrics.family_of(region, r0) if r0 else None
            if sfam:
                try:
                    sector_piece = metrics(s, sfam)
                except Exception as e:
                    print("theme engine: sector figures not read:", s, type(e).__name__, str(e)[:100])
        keys = fig_company.input_hashes(piece, fam, sector_piece, words, row_)
        got = store.get_or_build("figures", keys, lambda: compat_json(fig_company.company_figures(region, s, piece, fam, sector_piece, words, row_)),
                                 label=s, region=region)
        figures[s] = CompanyFigures.model_validate(got)
    lap("companies")
    # operating KPIs by family, events: read for the members together
    passages = getattr(src, "passages", None)
    by_fam: dict[str, list[str]] = {}
    for d in mem.decisions:
        if d.symbol in figures and d.role in ("core", "conglomerate_segment"):
            by_fam.setdefault(layer_family.get(d.layer_id or "", ""), []).append(d.symbol)
    for fam, syms in sorted(by_fam.items()):
        if fam and sector_kpis.profile_for(fam) and callable(passages):
            for s, ops in sector_kpis.ops_for(fam, sorted(syms), region, passages).items():
                figures[s] = fig_company.with_ops(figures[s], ops)
    lap("operating measures")
    _sector_reads(region, mem, layer_family, comps, figures, src)
    lap("documents")
    if src is not None and hasattr(src, "results"):
        for s, evs in fig_events.events_of(sorted(figures), src).items():
            if evs:
                figures[s] = fig_company.with_events(figures[s], evs)
    lap("events")
    when = built_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    from .contracts import Claims
    # stage D's one AI step: segment and layer names the lens rules cannot place, mapped onto the family taxonomy (validated, kept in the
    # store: a name is asked about once; with no asker only the rules and kept answers are used)
    from .lens import mapping as lens_mapping
    seg_maps = lens_mapping.maps_for(mem, comps, mem.name, lens_asker, store)
    model = build_model(mem, comps, figures, when, claims=Claims(tailwinds=list(m.get("tailwinds") or []), risks=list(m.get("risks") or [])),
                        segment_maps=seg_maps)
    lap("model")
    report = run_gates(mem, model, figures, pieces)
    lap("checks")
    mk = Store.key("model", [report.input_hash])          # R218: the model's hash, worked out once a build (run_gates)
    return Built(membership=mem, companies=comps, figures=figures, model=model, report=report, model_key=mk, pieces=pieces, took=took)


def _sector_reads(region: str, mem: Membership, layer_family: dict, comps: dict[str, Company], figures: dict[str, CompanyFigures], src) -> None:
    """Release 3 (builder A): each counted member's family KPIs from its stored business updates and document read (figures/sector_reads),
    and a revenue split from a business update for a member with no stored segments (figures/segment_splits). Runs only when the sources
    carry those readers (figures/readers.attach in production; a test's or a capture's own), so a build without them is as before."""
    from .figures import kpi_catalog, sector_reads, segment_splits
    business, documents = getattr(src, "business", None), getattr(src, "documents", None)
    if not callable(business) and not callable(documents):
        return
    members = [d for d in mem.decisions if d.symbol in figures and d.role in ("core", "conglomerate_segment")]
    syms = sorted({d.symbol for d in members})
    for r in (business, documents):
        if callable(getattr(r, "prime", None)):
            try:
                r.prime(syms)
            except Exception as e:
                print("theme engine: stored reads not prefetched:", type(e).__name__, str(e)[:100])
    rows = sector_reads.rows_for(syms, business) if callable(business) else {}
    # each layer is read through the lens the model applies to it (lens/library.family_for: builder B's placement, with LayerDef.family
    # as one of its signals), so a KPI is read for the family whose lens shows it
    try:
        from .lens import library
        lens_family = {x.id: library.family_for(x, mem.name)[0] or x.family for x in mem.layers}
    except ImportError:
        lens_family = dict(layer_family)
    for d in sorted(members, key=lambda x: x.symbol):
        s, fam = d.symbol, lens_family.get(d.layer_id or "", "")
        if s in comps and not comps[s].segments and rows.get(s):
            split = segment_splits.from_business_row(rows[s])
            if split and not segment_splits.checked(split)[1]:
                comps[s] = comps[s].model_copy(update={"segments": split})
        if not fam or not (kpi_catalog.for_family(fam) or sector_kpis.profile_for(fam)):
            continue
        doc = None
        if callable(documents):
            try:
                doc = documents(s)
            except Exception as e:
                print("theme engine: document read not read:", s, type(e).__name__, str(e)[:100])
        figures[s] = sector_reads.merged(figures[s], sector_reads.read_company(fam, s, region, rows.get(s), doc, None,
                                                                              comps[s].segments if s in comps else None))
        figures[s] = _worked(region, s, fam, figures[s], rows.get(s), doc, src)


def _worked(region: str, s: str, fam: str, fig: CompanyFigures, row: dict | None, doc: dict | None, src) -> CompanyFigures:
    """depth210: a member's measures its own filed figures allow (company_engine/figures/worked: gross margin, revenue a vehicle, cost to
    income, net debt ...), worked out as on its own deck, where it states none. Nothing without the sources' `filed` reader."""
    filed = getattr(src, "filed", None)
    if not callable(filed):
        return fig
    try:
        from ..company_engine.figures import sector as company_sector
        from ..company_engine.figures import worked
        piece = filed(s)
        if not piece and fam != "autos":
            return fig
        inputs = {"region": region, "symbol": s, "filed": piece, "business": {"read": {"business": doc}} if doc else None}
        return worked.applied(fig, worked.worked(inputs, fam, fig, row, company_sector.ranges(fam), member=True),
                              company_sector.buckets(fam))
    except Exception as e:                      # a member's filings that can't be read are a data gap, never a failed build
        print("theme engine: measures not worked out:", s, type(e).__name__, str(e)[:100])
        return fig


def compat_json(x):
    from .contracts import to_json
    return to_json(x)
