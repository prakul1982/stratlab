"""C: one company's CompanyModel (company plan 3.1 stages A to C, 3.3), built from its stored inputs only.

`build(inputs)` takes the capture shape (company-inputs/1: what app/company_engine/inputs.collect returns, and what the golden set
freezes) and runs, in order:
  A identity.header and family.pick (the lens family with its evidence), theme links;
  B the long statements on both bases (figures/long), quarters, ownership, events, the business read and the report card's promises,
    prices, and the industry's own measures (figures/sector: every KPI of the family's lens file, a value or the reason it has none);
  C every ratio once (model/ratios), the industry peer set and its medians (model/peers), and the valuation figures the stored page
    states (close, market value, P/E, P/B, EV/EBITDA, dividend yield: the theme engine's figures of the page, priced on its close).
What is not stored is never invented: each part says what it lacks as a DataGap (section, what, why), and the model carries them all,
sorted, once each.

Pure and bounded: the result depends only on `inputs`, the lens library and `readers` (none by default: a golden build reads nothing
else). Nothing is kept between builds (no module cache of company data), so building A, then B, then A gives A byte for byte (the leak
test). `built_at` is the only time in the model and is left out of its content hash (hashing.model_hash)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ...theme_engine.contracts import Close, FigureValue
from .. import family as F
from .. import identity
from ..contracts import CompanyModel, DataGap, Valuation
from ..figures import business as B
from ..figures import events as E
from ..figures import long as L
from ..figures import ownership as O
from ..figures import price as P
from ..figures import quarters as Q
from ..figures import sector as S
from ..versions import ENGINE_VERSION
from . import peers as PEERS
from . import ratios as R

VALUATION_KEYS = ("cap", "pe", "pb", "ev_ebitda", "div_yield")
VALUATION_NAMES = {"cap": "market value", "pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "div_yield": "dividend yield"}


@dataclass
class Readers:
    """What a build may read beyond its inputs (each None in a golden build): a peer's stored page facts, and the company's stored
    business-update row (biz_updates: an automaker's monthly units, a power company's generation)."""
    peer_facts: Callable[[str], dict | None] | None = None
    business: Callable[[str], dict | None] | None = None


def production_readers(region: str) -> Readers:
    """The stored readers the live app builds with (the store only, never a read from a source)."""
    business = None
    if region == "IN":
        from ...theme_engine.figures import readers as theme_readers
        business = theme_readers.business_reader(region)
    return Readers(peer_facts=PEERS.production_peer_facts(region), business=business)


def _breaks(demerger_on: str | None) -> list[tuple[str, str]]:
    return [(demerger_on, "demerger or merger")] if demerger_on else []


def _valuation(fig, lender: bool) -> tuple[Valuation, list[DataGap]]:
    figs = fig.figures
    vals: dict[str, FigureValue | None] = {k: figs.get(k) for k in VALUATION_KEYS}
    gaps = [DataGap(section="valuation", what=f"{VALUATION_NAMES[k]}: "
                    + ((fv.flags[0] if fv.flags else "not on the stored page") if fv is not None else "not on the stored page"),
                    why="not_read_yet")
            for k, fv in vals.items() if (fv is None or fv.value is None) and not (fv is not None and fv.state == "n.a.")]
    gaps.append(DataGap(section="valuation", what="the multiple's history (month-end P/E or P/B over 5 to 10 years: phase 2)", why="not_read_yet"))
    return Valuation(close=Close(price=fig.close.price, date=fig.close.date), **vals), gaps


def _row(readers: Readers | None, sym: str) -> dict | None:
    if readers is None or not callable(readers.business):
        return None
    try:
        r = readers.business(sym)
    except Exception as e:                      # a store down is a data gap, never a failed build
        print("company model: business update not read:", sym, type(e).__name__, str(e)[:100])
        return None
    return r if isinstance(r, dict) and r.get("value") is not None else None


def _gaps(*parts: list[DataGap]) -> list[DataGap]:
    seen, out = set(), []
    for g in sorted((g for p in parts for g in p), key=lambda g: (g.section, g.what, g.why)):
        k = (g.section, g.what, g.why)
        if k not in seen:
            seen.add(k)
            out.append(g)
    return out


def build(inputs: dict, built_at: str = "", readers: Readers | None = None) -> CompanyModel:
    """The CompanyModel of one company's stored inputs (see the module's note)."""
    region, sym = str(inputs.get("region") or ""), str(inputs.get("symbol") or "")
    fp = F.pick(inputs)
    lender = F.is_lender(fp.family, inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else None)
    demerger_on = None                                  # corporate actions are not stored yet (identity's gap); K10 reads header.demerger_on
    st, g_st = L.statements(inputs, lender, _breaks(demerger_on))
    fye = int(st.years[-1].end[5:7]) if st.years and st.years[-1].end else 3
    qs, g_q = Q.quarterly(inputs, lender, fye)
    header, g_h = identity.header(inputs, fp, st, qs, built_at=built_at, engine_version=ENGINE_VERSION)

    # the industry's own measures, and the page's figures the valuation and the lender's stated ratios are read from
    fig = S.company_figures(inputs, fp.family, F.own_words(inputs))
    row = _row(readers, sym)
    fig, where = S.with_family_kpis(fig, inputs, fp.family, row, F.segments_of(inputs) or None)
    lens, g_lens = S.company_lens(fig, fp.family, fp.diversified, lender, region, sym, where, S.collector_notes(inputs))
    if row is None and region == "IN":
        g_lens.append(DataGap(section="lens", what="the company's monthly business updates (not in this build's inputs)", why="not_read_yet"))

    ratios = R.compute(st, lender, [d for d, _w in _breaks(demerger_on)], stated={"roa": fig.lender.get("roa")} if lender else None)
    valuation, g_v = _valuation(fig, lender)
    peers, g_p = PEERS.peer_set(inputs, fp.family, lender, readers.peer_facts if readers else None)
    own, g_o = O.ownership(inputs)
    events, nxt, g_e = E.events(inputs)
    origin, piece = L.pick(inputs)
    tables = (piece.get("tables") if isinstance(piece.get("tables"), dict) else piece) if piece else None
    biz, g_b = B.business(inputs)
    mgmt, g_m = B.management(inputs, tables, lender, fye)
    price, g_pr = P.price(inputs)
    g_seg = [DataGap(section="segments", what="segments by period (phase 2)", why="not_read_yet")]
    return CompanyModel(header=header, statements=st, quarterly=qs, ratios=ratios, lens=lens, peers=peers, valuation=valuation,
                        themes=identity.theme_links(inputs), ownership=own, management=mgmt, events=events, next_results=nxt,
                        business=biz, price=price,
                        data_gaps=_gaps(g_st, g_q, g_h, g_lens, g_v, g_p, g_o, g_e, g_b, g_m, g_pr, g_seg))
