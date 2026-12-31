"""C: one company's CompanyModel (company plan 3.1 stages A to C, 3.3), built from its stored inputs only.

`build(inputs)` takes the capture shape (company-inputs/1: what app/company_engine/inputs.collect returns, and what the golden set
freezes) and runs, in order:
  A identity.header and family.pick (the lens family with its evidence), theme links;
  B the long statements on both bases (figures/long), quarters, ownership, events, the business read and the report card's promises,
    prices, and the industry's own measures (figures/sector: every KPI of the family's lens file, a value or the reason it has none);
  C every ratio once (model/ratios), the industry peer set and its medians (model/peers), and the valuation figures the stored page
    states (close, market value, P/E, P/B, EV/EBITDA, dividend yield: the theme engine's figures of the page, priced on its close).
  Phase 3 (builder A), the filings readers: rating actions (figures/ratings), the results as filed in XBRL with segments and the
  auditor's opinion (figures/results_xbrl; a quarter's exceptional item and other income fill the quarters where the page states none),
  related-party transactions by half-year (figures/rpt), the promoter pledge by quarter (figures/ownership), officers' exits with the
  reason filed (figures/business) and consolidated against standalone profit by year (figures/long).
What is not stored is never invented: each part says what it lacks as a DataGap (section, what, why), and the model carries them all,
sorted, once each.

Pure and bounded: the result depends only on `inputs`, the lens library and `readers` (none by default: a golden build reads nothing
else). Nothing is kept between builds (no module cache of company data), so building A, then B, then A gives A byte for byte (the leak
test). `built_at` is the only time in the model and is left out of its content hash (hashing.model_hash)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from ...theme_engine.contracts import Close, FigureValue
from ...theme_engine.figures.rows import NOT_FOR_LENDERS
from .. import family as F
from .. import identity
from ..contracts import CompanyModel, DataGap, Quarterly, ResultsFiled, Valuation
from ..figures import business as B
from ..figures import events as E
from ..figures import long as L
from ..figures import ownership as O
from ..figures import price as P
from ..figures import quarters as Q
from ..figures import ratings as RT
from ..figures import results_xbrl as RX
from ..figures import rpt as RPT
from ..figures import sector as S
from ..figures import parts as PT
from ..figures import segments as SEG
from ..figures import trades as T
from ..figures import worked as W
from ..versions import ENGINE_VERSION
from . import peers as PEERS
from . import ratios as R
from . import valuation as VAL

VALUATION_KEYS = ("cap", "pe", "pb", "ev_ebitda", "div_yield")
VALUATION_NAMES = {"cap": "market value", "pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA", "div_yield": "dividend yield"}


@dataclass
class Readers:
    """What a build may read beyond its inputs (each None in a golden build): a peer's stored page facts, and the company's stored
    business-update row (biz_updates: an automaker's monthly units, a power company's generation)."""
    peer_facts: Callable[[str], dict | None] | None = None
    business: Callable[[str], dict | None] | None = None
    # phase 2: a peer's stored sector pieces ({"sector_metrics", "kpi_collect"}), for the family's median of each measure by period
    peer_sector: Callable[[str], dict | None] | None = None


def production_readers(region: str) -> Readers:
    """The stored readers the live app builds with (the store only, never a read from a source)."""
    business = None
    if region == "IN":
        from ...theme_engine.figures import readers as theme_readers
        business = theme_readers.business_reader(region)
    return Readers(peer_facts=PEERS.production_peer_facts(region), business=business, peer_sector=production_peer_sector(region))


def production_peer_sector(region: str) -> Callable[[str], dict | None]:
    """A peer's stored filed sector figures and collected presentation figures (the store only, never a read from a source)."""
    def read(sym: str) -> dict | None:
        from ...intel import kpi_collect, sector_metrics
        if region == "US":                      # R211: a US peer's filed lines and its earnings release, by which the family's medians are made
            from ...intel import us_release
            from ..figures import results_xbrl
            return {"filed": results_xbrl.stored("US", sym), "kpi_collect": us_release.stored(sym)}
        got = {"sector_metrics": sector_metrics.stored(region, sym), "kpi_collect": kpi_collect.stored(sym) if region == "IN" else None}
        return got if any(got.values()) else None
    return read


def _memo(read):
    """`read` with its answers kept for this one build (a peer's page is read once for its figures and once for its measures' history);
    None stays None. Never a module cache: it lives as long as the build."""
    if not callable(read):
        return read
    got: dict = {}

    def once(sym):
        if sym not in got:
            got[sym] = read(sym)
        return got[sym]
    return once


def _breaks(demerger_on: str | None) -> list[tuple[str, str]]:
    return [(demerger_on, "demerger or merger")] if demerger_on else []


def _valuation(fig, lender: bool) -> tuple[Valuation, list[DataGap]]:
    figs = fig.figures
    vals: dict[str, FigureValue | None] = {k: figs.get(k) for k in VALUATION_KEYS}
    # sweep198 (JIOFIN in the wide sample: an NBFC whose stored page is not marked a bank carried an EV/EBITDA): a lender or an insurer is
    # never valued on a multiple that is not for lenders (K7; the month-end history leaves it out the same way)
    for k in VALUATION_KEYS:
        fv = vals.get(k)
        if lender and k in NOT_FOR_LENDERS and fv is not None and fv.value is not None:
            vals[k] = FigureValue(key=fv.key, unit=fv.unit, state="n.a.", flags=["does not apply to a lender"], source=fv.source,
                                  period=fv.period)
    gaps = [DataGap(section="valuation", what=f"{VALUATION_NAMES[k]}: "
                    + ((fv.flags[0] if fv.flags else "not stored for the company") if fv is not None else "not stored for the company"),
                    why="not_read_yet")
            for k, fv in vals.items() if (fv is None or fv.value is None) and not (fv is not None and fv.state == "n.a.")]
    return Valuation(close=Close(price=fig.close.price, date=fig.close.date), **vals), gaps


PE_NEAR = 0.1            # a P/E and the market value over a profit this close are of one profit


def pe_on(inputs: dict) -> str:
    """"ttm" where the page says today's P/E is on the last twelve months' earnings, or, a page that doesn't say, where the market value over that
    profit gives it and over the full year's doesn't; else ""."""
    from ... import stock_pages
    f = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    said = stock_pages.pe_period(f)[0]
    if said:
        return said if said == "ttm" else ""
    year = next((y for y in reversed(f.get("years") or []) if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"), {})
    pe, cap, ttm, full = (x if isinstance(x, (int, float)) and x > 0 else None for x in (f.get("pe"), f.get("market_cap"), f.get("profit_ttm"), year.get("profit")))
    if not (pe and cap and ttm and full):
        return ""
    off = [abs(cap / p / pe - 1) for p in (ttm, full)]
    return "ttm" if off[0] <= PE_NEAR < off[1] else ""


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


def with_filed(qs: Quarterly, filed: ResultsFiled) -> Quarterly:
    """The quarters with the exceptional item and other income the results filings state, on the quarters' own basis and period end,
    where the quarter has none (never replacing a stated figure)."""
    by = {q.period_end: q for q in filed.quarters if q.basis == qs.basis and q.months == qs.months}
    out = []
    for q in qs.quarters:
        f = by.get(q.period_end)
        upd = {}
        if f is not None:
            for line in ("exceptional", "other_income"):
                fv = f.lines.get(line)
                if getattr(q, line) is None and fv is not None and fv.value is not None:
                    upd[line] = fv.value
        out.append(q.model_copy(update=upd) if upd else q)
    return qs.model_copy(update={"quarters": out}) if out != qs.quarters else qs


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
    # depth210: the measures its own filed figures allow (revenue a vehicle, gross margin, cost to income, net debt ...), worked out
    work = W.worked(inputs, fp.family, fig, row, S.ranges(fp.family, region))
    if fp.diversified:                      # the whole group's accounts give no one business's measure
        work = {k: w for k, w in work.items() if k in PT.GROUP_WIDE}
    # its other reported businesses' own measures (RELIANCE: ARPU of its telecom business, stores of its retail), read as that industry's
    base = fig
    other = [(f, name, S.with_family_kpis(base, inputs, f, row, None)[0]) for f, name in PT.businesses(inputs, fp.family)]
    fig = W.applied(fig, work, S.buckets(fp.family, region), region == "US")
    lens, g_lens = S.company_lens(fig, fp.family, fp.diversified, lender, region, sym, where, S.us_notes(inputs, fp.family) if region == "US" else S.collector_notes(inputs),
                                  S.asked_of(inputs), S.other_kind(inputs, fp.family), other)
    if row is None and region == "IN":
        g_lens.append(DataGap(section="lens", what="the company's monthly business updates (not in this build's inputs)", why="not_read_yet"))

    from ..figures import us_account
    st = us_account.derived(st, region, lender or fp.family in F.INSURER_FAMILIES)
    ratios = R.compute(st, lender, [d for d, _w in _breaks(demerger_on)], stated={"roa": fig.lender.get("roa")} if lender else None)
    valuation, g_v = _valuation(fig, lender)
    peer_facts = _memo(readers.peer_facts) if readers else None
    peers, g_p = PEERS.peer_set(inputs, fp.family, lender, peer_facts)
    own, g_o = O.ownership(inputs)
    trades, summary, coverage, g_t = T.trades(inputs)
    own = own.model_copy(update={"trades": trades, "trade_summary": summary, "trade_coverage": coverage})
    events, nxt, g_e, ev_cov = E.look_back(inputs)
    origin, piece = L.pick(inputs)
    tables = (piece.get("tables") if isinstance(piece.get("tables"), dict) else piece) if piece else None
    biz, g_b = B.business(inputs)
    mgmt, ch_cov, g_m = B.management_and_coverage(inputs, tables, lender, fye, {
        y.label: v.value for y, v in zip(st.years, ratios.series.get("roe") or []) if v is not None and v.usable()})
    ratings, r_cov, g_r = RT.ratings(inputs)
    filed, g_f = RX.results(inputs)
    from ..figures import stakes as SK
    cap = valuation.cap
    held = SK.stakes(inputs, cap.value if cap is not None else None, cap.unit if cap is not None else "", fp.family in F.INSURER_FAMILIES)
    from ... import latest_figures
    from ..contracts import Newest
    ttm, now = latest_figures.twelve_months(piece) or {}, latest_figures.balance_now(piece) or {}
    newest = Newest(**ttm, **{k: v for k, v in now.items() if k in Newest.model_fields})
    from ..figures import us_returns
    cash_back = us_returns.returns(inputs)
    related, g_rp = RPT.related_party(inputs)
    qs = with_filed(qs, filed)
    price, g_pr = P.price(inputs)
    valuation, g_vh = VAL.history_and_assumes(valuation, inputs, price.closes_month_end, st, qs.quarters, ratios, peers, fp.family, lender,
                                              lens.valuation_basis, newest)
    valuation = valuation.model_copy(update={"pe_on": pe_on(inputs)})
    # phase 2: every measure over its stored periods with the family's median in each, and a lender's or insurer's own inputs
    peer_in = S.peer_inputs(peers.members, fp.family, readers.peer_sector, peer_facts, region) if readers else {}
    lens = S.with_history(lens, inputs, row, st, ratios, valuation, fye, peer_in, lender, work, other)
    g_lens += S.history_gaps(lens)
    segments, g_seg = SEG.segments(inputs, fp.family)
    return CompanyModel(header=header, statements=st, quarterly=qs, ratios=ratios, lens=lens, segments=segments, peers=peers, valuation=valuation,
                        themes=identity.theme_links(inputs), ownership=own, management=mgmt, events=events, next_results=nxt,
                        business=biz, price=price, events_coverage=ev_cov, sector_inputs=S.sector_inputs(fp.family, lender, lens, inputs),
                        ratings=ratings, ratings_coverage=r_cov, changes_coverage=ch_cov, results_filed=filed, related_party=related, stakes=held, newest=newest, returns=cash_back,
                        data_gaps=_gaps(g_st, g_q, g_h, g_lens, g_v, g_vh, g_p, g_o, g_t, g_e, g_b, g_m, g_pr, g_seg, g_r, g_f, g_rp))
