"""B: the company's quarters (company plan 3.3 "Quarterly": up to 13, extending theme_engine/figures/quarters.py with OPM, other income
and EPS).

From the same source the statements were read from (figures/long.pick: the long piece's quarters table, else the in-memory page's), else
the stored page's 8 kept quarters (sales, profit and the page's own change on the year). Each quarter is labelled from its period end
(F8/K3); a column that names no month and year is kept in state "check" with no period end, so nothing builds a series on it. A lender's
OPM is not its margin (K7) and is left out. The change on the year and the seasonality strip are worked out by model/ratios.py (K4)."""
from __future__ import annotations

from datetime import date
from itertools import zip_longest

from ... import half_years, old_quarters
from ...theme_engine import hashing
from ...theme_engine.contracts import SourceRef
from ...theme_engine.figures.rows import period_end
from ..contracts import CompanyQuarter, DataGap, Quarterly
from ..model import ratios
from . import long as L

KEEP = 13
ROWS = {"sales": ("Sales", "Revenue"), "profit": ("Net Profit",), "opm": ("OPM",), "other_income": ("Other Income",), "eps": ("EPS",),
        "exceptional": ("Exceptional",), "operating_income": ("Operating Income",)}


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _label(raw) -> tuple[str | None, str]:
    end = period_end(raw)
    return end, (date.fromisoformat(end).strftime("%b %Y") if end else str(raw or ""))


def from_table(t: dict, lender: bool) -> list[CompanyQuarter]:
    cols = list(t.get("cols") or [])
    vals = {k: L.row(t, p)[1] for k, p in ROWS.items()}
    out = []
    for i, c in enumerate(cols):
        end, label = _label(c)

        def at(k):
            v = vals[k]
            return _n(v[i]) if i < len(v) else None
        out.append(CompanyQuarter(period_end=end, label=label, sales=at("sales"), profit=at("profit"), opm=None if lender else at("opm"),
                                  other_income=at("other_income"), eps=at("eps"), exceptional=at("exceptional"),
                                  operating_margin=ratios.ratio(at("operating_income"), at("sales")) if not lender and (at("sales") or 0) > 0 else None,
                                  state="ok" if end else "check"))
    return out


def from_page(pf: dict) -> list[CompanyQuarter]:
    out = []
    for q in pf.get("quarters") or []:
        if not isinstance(q, dict):
            continue
        end, label = _label(q.get("quarter"))
        out.append(CompanyQuarter(period_end=end, label=label, sales=_n(q.get("sales")), profit=_n(q.get("profit")),
                                  sales_yoy=_n(q.get("sales_yoy")), state="ok" if end else "check"))
    return out


def quarterly(inputs: dict, lender: bool, fye_month: int = 3) -> tuple[Quarterly, list[DataGap]]:
    region, sym = str(inputs.get("region") or "IN"), str(inputs.get("symbol") or "")
    origin, piece = L.pick(inputs)
    tables = (piece.get("tables") if isinstance(piece.get("tables"), dict) else piece) if piece else {}
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    gaps = []
    if isinstance(tables.get("quarters"), dict) and tables["quarters"].get("cols"):
        qs = from_table(tables["quarters"], lender)
        basis = "standalone" if piece.get("basis") == "standalone" else "consolidated"
        src = SourceRef(kind=origin, ref=f"{region}:{sym}:{basis}:quarters", hash=str(piece.get("hash") or hashing.content_hash(tables["quarters"])),
                        as_of=str(piece.get("fetched_at") or "")[:10] or None)
    else:
        qs = from_page(pf)
        basis = L.page_basis(pf)
        src = SourceRef(kind="page", ref=f"{region}:{sym}:{basis}:quarters", hash=hashing.content_hash({"region": region, "symbol": sym, "facts": pf}),
                        as_of=str(pf.get("built_at") or "")[:10] or None)
        if qs:
            gaps.append(DataGap(section="quarters", what=f"{len(qs)} quarters stored with sales and profit only (OPM, other income and EPS by "
                                "quarter come with the long piece)", why="not_read_yet"))
    if old_quarters.behind([q.label for q in qs], [y.get("year") for y in pf.get("years") or [] if isinstance(y, dict)] or (tables.get("pl") or {}).get("cols") or []):
        qs, gaps = [], [DataGap(section="quarters", what=f"the newest quarter on file ({qs[-1].label}) is older than the newest year", why="not_disclosed")]
    elif not qs:
        gaps.append(DataGap(section="quarters", what="no stored quarters", why="source_unavailable"))
    qs.sort(key=lambda q: (q.period_end or "", q.label))
    pl = tables.get("pl") if isinstance(tables.get("pl"), dict) else {}
    years = list(zip_longest(pl["cols"], L.row(pl, ROWS["sales"])[1][:len(pl["cols"])])) if pl.get("cols") else \
        [(y.get("year"), y.get("sales")) for y in pf.get("years") or [] if isinstance(y, dict)]
    spans = half_years.months([(q.label, q.sales) for q in qs], years, region)          # ov r32: a half-year is no quarter, and stands beside none
    months = half_years.newest(spans)
    qs = [q.model_copy(update={"sales_yoy": None}) if half_years.mixed(q.label, spans) else q for q in qs if spans.get(q.label, months) == months]
    qs = ratios.quarter_changes(qs)[-KEEP:]
    return Quarterly(basis=basis, source=src, quarters=qs, seasonality=ratios.seasonality(qs, fye_month), months=months), gaps
