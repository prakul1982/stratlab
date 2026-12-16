"""B: who owns the company (company plan 3.3 "Ownership", page 15; K8).

- By category, a quarter: the shareholding table of the long piece (the Screener page's Promoters, FIIs, DIIs, Government, Public,
  Others and number of shareholders, about 12 quarters), else the capture's own copy of that table. With neither, the promoter share
  the shareholding XBRL states (shareholders.py's `ppct`) is kept for its quarters, the other categories left unstated (never zero).
- Named 1% holders: shareholders.py's stored filings (4 quarters), the latest quarter's holders with each one's change in points on the
  quarter before (None when the holder was not named then).
- Trades (insider, SAST, bulk and block deals over 24 months) are phase 2 (figures/trades.py): `trades` stays empty here.
- The promoter pledge share is not parsed yet (phase 3): `pledge_pct` stays None, and the model says so as a data gap.
K8 checks that a quarter's stated categories add up to 100 ± 0.5."""
from __future__ import annotations

from datetime import date

from ...theme_engine.figures.rows import period_end
from ..contracts import DataGap, NamedHolder, Ownership, OwnershipQuarter
from . import long as L

CATEGORIES = {"promoter": ("Promoters",), "fii": ("FIIs",), "dii": ("DIIs",), "govt": ("Government",), "public": ("Public",),
              "others": ("Others",)}
HOLDERS = ("No. of Shareholders",)
KEEP = 12


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def from_table(t: dict) -> list[OwnershipQuarter]:
    cols = list(t.get("cols") or [])
    vals = {k: L.row(t, p)[1] for k, p in CATEGORIES.items()}
    _l, holders = L.row(t, HOLDERS)
    out = []
    for i, c in enumerate(cols):
        end = period_end(c)
        if not end:
            continue

        def at(v):
            return _n(v[i]) if i < len(v) else None
        h = at(holders)
        out.append(OwnershipQuarter(period_end=end, **{k: at(v) for k, v in vals.items()}, holders_count=int(h) if h is not None else None))
    return out[-KEEP:]


def _q_label(iso: str) -> str:
    try:
        return date.fromisoformat(iso).strftime("%b %Y")
    except ValueError:
        return iso


def named_holders(named: dict | None) -> tuple[list[NamedHolder], list[OwnershipQuarter]]:
    """(the latest quarter's named holders with their change on the quarter before, the promoter share by quarter the XBRL states)."""
    q = (named or {}).get("q") if isinstance((named or {}).get("q"), dict) else {}
    days = sorted(d for d in q if isinstance(q.get(d), dict))
    promoter = [OwnershipQuarter(period_end=d, promoter=_n(q[d].get("ppct"))) for d in days if _n(q[d].get("ppct")) is not None]
    if not days:
        return [], promoter

    def rows(d):
        return {str(r[0]): r for r in q[d].get("rows") or [] if isinstance(r, list) and len(r) >= 5}
    last = rows(days[-1])
    prev = rows(days[-2]) if len(days) > 1 else {}
    out = []
    for name, r in last.items():
        pct = _n(r[4])
        before = _n(prev[name][4]) if name in prev else None
        out.append(NamedHolder(holder=name, pct=pct, change_pts=round(pct - before, 4) if pct is not None and before is not None else None,
                               quarter=_q_label(days[-1]), kind=f"{r[2]} ({r[1]})" if r[1] else str(r[2])))
    out.sort(key=lambda h: (-(h.pct or 0.0), h.holder))
    return out, promoter


def ownership(inputs: dict) -> tuple[Ownership, list[DataGap]]:
    origin, piece = L.pick(inputs)
    tables = (piece.get("tables") if isinstance(piece.get("tables"), dict) else piece) if piece else {}
    sh = inputs.get("shareholding") if isinstance(inputs.get("shareholding"), dict) else {}
    t = tables.get("shareholding") if isinstance(tables.get("shareholding"), dict) else sh.get("categories")
    named, promoter = named_holders(sh.get("named"))
    gaps = []
    if isinstance(t, dict) and t.get("cols"):
        quarters = from_table(t)
    else:
        quarters = promoter[-KEEP:]
        gaps.append(DataGap(section="ownership", what=("the holding by category (FIIs, DIIs, public) by quarter: kept with the long piece"
                                                       + ("; the promoter share is from the shareholding filings" if promoter else "")),
                            why="not_read_yet"))
    if inputs.get("region") == "IN":
        gaps.append(DataGap(section="ownership", what="the share of promoter holding pledged (parsed from the shareholding filings in "
                            "phase 3)", why="not_read_yet"))
    else:
        gaps.append(DataGap(section="ownership", what="holding by category and promoter pledges", why="not_filed_in_market"))
    if not named and inputs.get("region") == "IN":
        gaps.append(DataGap(section="ownership", what="named holders of 1% or more", why="not_read_yet"))
    return Ownership(quarters=quarters, named=named), gaps
