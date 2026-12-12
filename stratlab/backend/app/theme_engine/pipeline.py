"""The engine's stages run in order for one theme (plan 3.1: A -> B -> C -> H), pure in the readers it is given.

`run(region, theme, m, v1_dive, src, page_facts, index_row, store, built_at)` -> Built(membership, companies, figures, model, report, model_key).
- A: builder A's universe (app/theme_engine/universe, `build_membership`) when it is there, else compat.membership_from_v1.
- B: each member's figures from its piece (facts.read_piece: by content hash), kept in the store under (region, symbol, piece hash, ...);
  operating KPIs by layer family, events.
- C: model/build.build_model.
- H: gates/run.run_gates.
Nothing here holds theme data between calls (no module cache): the leak test builds A, then B sharing a company, then A again."""
from __future__ import annotations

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


def membership_for(region: str, theme: str, m: dict, v1_dive: dict | None, src=None) -> tuple[Membership, dict[str, Company]]:
    try:
        from .universe import build_membership          # builder A
    except ImportError:
        build_membership = None
    if build_membership is not None:
        got = build_membership(region, theme, m, src=src)
        if isinstance(got, tuple):
            return got
        return got, {}
    return compat.membership_from_v1(region, theme, m, v1_dive)


def run(region: str, theme: str, m: dict, v1_dive: dict | None, src, page_facts, index_row=None, store: Store | None = None,
        built_at: str | None = None, membership: tuple[Membership, dict[str, Company]] | None = None, lens_asker=None) -> Built:
    from .gates.run import run_gates
    store = store if store is not None else Store()
    mem, comps = membership or membership_for(region, theme, m, v1_dive, src)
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
    if src is not None and hasattr(src, "results"):
        for s, evs in fig_events.events_of(sorted(figures), src).items():
            if evs:
                figures[s] = fig_company.with_events(figures[s], evs)
    when = built_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    from .contracts import Claims
    # stage D's one AI step: segment and layer names the lens rules cannot place, mapped onto the family taxonomy (validated, kept in the
    # store: a name is asked about once; with no asker only the rules and kept answers are used)
    from .lens import mapping as lens_mapping
    seg_maps = lens_mapping.maps_for(mem, comps, mem.name, lens_asker, store)
    model = build_model(mem, comps, figures, when, claims=Claims(tailwinds=list(m.get("tailwinds") or []), risks=list(m.get("risks") or [])),
                        segment_maps=seg_maps)
    report = run_gates(mem, model, figures, pieces)
    mk = Store.key("model", [hashing.model_hash(model)])
    return Built(membership=mem, companies=comps, figures=figures, model=model, report=report, model_key=mk, pieces=pieces)


def compat_json(x):
    from .contracts import to_json
    return to_json(x)
