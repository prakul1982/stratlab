"""B: the figures stage for one company (plan 3.1 stage B): its piece (facts.read_piece) -> its validated row (rows) -> FigureValues with
states, family bounds (bounds), market value with its fallback (market_value), quarters (quarters), working capital (working_capital).
Operating KPIs (sector_kpis) and events (events) are read for a theme's members together and added with `with_ops` / `with_events`.

Pure: the result depends only on the arguments, and is keyed in the store by (region, symbol, piece hash, family, the sector piece's hash,
the description's hash): never by theme, so two themes sharing a company share its figures and nothing of one theme reaches another."""
from __future__ import annotations

from .. import hashing
from ..contracts import Close, CompanyFigures, Event, FigureValue, Ops, Period, SourceRef
from . import bounds, market_value, quarters, rows, working_capital
from .facts import Piece


def empty(region: str, symbol: str, piece_hash: str, why: str = "no stored page") -> CompanyFigures:
    src = SourceRef(kind="page", ref=f"{region}:{symbol}", hash=piece_hash)
    return CompanyFigures(symbol=symbol, region=region, piece_hash=piece_hash,
                          figures={k: FigureValue(key=k, state="unavailable", flags=[why], source=src) for k in rows.FIGURE_KEYS},
                          working_capital=working_capital.working_capital(None, src))


def company_figures(region: str, symbol: str, piece: Piece, family: str = "", sector_piece: dict | None = None, about: str | None = None,
                    index_row: dict | None = None) -> CompanyFigures:
    row = rows.row_of(region, symbol, piece.facts)
    if row is None:
        return empty(region, symbol, piece.hash, "no stored page" if piece.facts is None else "the stored page holds no figures")
    from ...intel import sector_metrics
    if sector_metrics.family_of(region, row):
        row = rows.with_sector(region, row, sector_piece)
    row = rows.with_distress(row, about)
    parts = rows.figures_of(region, symbol, row, piece.facts, piece.hash)
    figs = dict(parts["figures"])
    figs["cap"] = market_value.with_fallback(figs["cap"], index_row, symbol, region)
    figs = bounds.apply(figs, family, parts["history"])
    lender = bounds.apply(parts["lender"], family)
    rate = parts["fx"].rate
    src = SourceRef(kind="page", ref=f"{region}:{symbol}", hash=piece.hash)
    # release 3: the kept Ratios table (working_capital), its days by year beside the yearly history, a US maker's filed inventory days
    lend = bool(row.get("bank"))
    wc = {**working_capital.working_capital(piece.facts, src, str(row.get("unit") or ""), lend, rate), **working_capital.extra(piece.facts, src, lend)}
    wc = working_capital.us_fallback(wc, parts["us"]) if region == "US" else wc
    history = {**parts["history"], **working_capital.history(piece.facts, src, lend)}
    return CompanyFigures(symbol=symbol, region=region, piece_hash=piece.hash, fx=parts["fx"], figures=figs, history=history,
                          quarters=quarters.quarters_of(piece.facts, rate, region), working_capital=wc,
                          lender=lender, insurer=parts["insurer"], us=parts["us"], ops=Ops(family=family or ""),
                          close=Close(price=row.get("price"), date=str(row.get("price_at") or "")[:10] or None),
                          legacy_row=_jsonable(row))


def _jsonable(x):
    """The v1 row as plain JSON data (dates as ISO text), so it hashes and stores like everything else."""
    import json
    return json.loads(json.dumps(x, default=str))


def input_hashes(piece: Piece, family: str, sector_piece: dict | None, about: str | None, index_row: dict | None) -> list[str]:
    """What one company's figures are keyed by (store stage "figures")."""
    return [piece.hash, hashing.content_hash({"family": family or "", "region": piece.region, "symbol": piece.symbol}),
            hashing.content_hash({"sector": sector_piece}), hashing.content_hash({"about": about or ""}),
            hashing.content_hash({"index": (index_row or {}).get("market_cap"), "at": (index_row or {}).get("price_at")})]


def with_ops(fig: CompanyFigures, ops: Ops) -> CompanyFigures:
    return fig.model_copy(update={"ops": ops})


def with_events(fig: CompanyFigures, events: list[Event]) -> CompanyFigures:
    return fig.model_copy(update={"events": list(events)})


__all__ = ["company_figures", "empty", "input_hashes", "with_ops", "with_events", "Period"]
