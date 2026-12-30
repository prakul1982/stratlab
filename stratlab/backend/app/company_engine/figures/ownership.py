"""B: who owns the company (company plan 3.3 "Ownership", page 15; K8).

- By category, a quarter: the shareholding table of the long piece (the Screener page's Promoters, FIIs, DIIs, Government, Public,
  Others and number of shareholders, about 12 quarters), else the capture's own copy of that table. With neither, the promoter share
  the shareholding XBRL states (shareholders.py's `ppct`) is kept for its quarters, the other categories left unstated (never zero).
- Named 1% holders: shareholders.py's stored filings (4 quarters), the latest quarter's holders with each one's change in points on the
  quarter before (None when the holder was not named then).
- Trades (insider, SAST, bulk and block deals over 24 months) are phase 2 (figures/trades.py): `trades` stays empty here.
- Phase 3, the promoter pledge (`pledge`, oldest first, at most PLEDGE_KEEP quarters): from the same stored filings, which shareholders.py
  now reads for the promoter group's shares and the shares pledged or otherwise encumbered (the quarter's "pl", with the parse's version
  "pv"). Each quarter is "ok" when its filing was read for pledges and states them (zero included), "not_read" when it was read before
  pledges were parsed or states no pledge figure. A quarter of the table by category gets its `pledge_pct` from the filing of the same
  quarter's end. Outside India no shareholding pattern is filed ("not_filed").
K8 checks that a quarter's stated categories add up to 100 ± 0.5."""
from __future__ import annotations

from datetime import date

from ...deals import tidy_party, whole_words
from ...theme_engine.figures.rows import period_end
from ..contracts import DataGap, NamedHolder, Ownership, OwnershipQuarter, PledgeQuarter
from . import long as L

CATEGORIES = {"promoter": ("Promoters",), "fii": ("FIIs",), "dii": ("DIIs",), "govt": ("Government",), "public": ("Public",),
              "others": ("Others",)}
HOLDERS = ("No. of Shareholders",)
KEEP = 12
PLEDGE_KEEP = 8
PLEDGE_READER = 1                       # shareholders.PLEDGE_PARSER this reads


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
        # gap211 (F34): "PRESIDENT OF INDIA" as a reader writes it; a name in its own case is kept
        out.append(NamedHolder(holder=tidy_party(whole_words(name, last)) or name, pct=pct, change_pts=round(pct - before, 4) if pct is not None and before is not None else None,
                               quarter=_q_label(days[-1]), kind=f"{r[2]} ({r[1]})" if r[1] else str(r[2])))
    out.sort(key=lambda h: (-(h.pct or 0.0), h.holder))
    return out, promoter


def _pct(a, b) -> float | None:
    return round(a / b * 100, 2) if a is not None and b else None


def pledges(named: dict | None) -> list[PledgeQuarter]:
    """The promoter pledge at each stored quarter's end (see the module's note), oldest first."""
    q = (named or {}).get("q") if isinstance((named or {}).get("q"), dict) else {}
    out = []
    for d in sorted(k for k in q if isinstance(q.get(k), dict) and str(k)[5:10] in ("03-31", "06-30", "09-30", "12-31"))[-PLEDGE_KEEP:]:
        row = q[d]
        pl = row.get("pl") if isinstance(row.get("pl"), list) and len(row.get("pl")) == 3 else None
        base = {"period_end": d, "label": _q_label(d), "filed": str(row.get("filed") or "")[:10] or None, "url": str(row.get("url") or "")}
        if int(row.get("pv") or 0) < PLEDGE_READER or pl is None or _n(pl[0]) is None or (_n(pl[1]) is None and _n(pl[2]) is None):
            out.append(PledgeQuarter(**base, state="not_read"))
            continue
        shares, pledged, enc = _n(pl[0]), _n(pl[1]), _n(pl[2])
        pct = _pct(pledged if pledged is not None else enc, shares)
        ppct = _n(row.get("ppct"))
        out.append(PledgeQuarter(**base, promoter_shares=shares, pledged_shares=pledged, encumbered_shares=enc, pledge_pct=pct,
                                 encumbered_pct=_pct(enc, shares), state="ok",
                                 pledge_pct_of_company=round(pct * ppct / 100, 2) if pct is not None and ppct is not None else None))
    return out


def us_ownership(inputs: dict) -> tuple[Ownership, list[DataGap]]:
    """us211: a US company's owners as the SEC has them filed (figures/us_owners): there is no holding by category in this market, so nothing is
    said to be missing of one."""
    from . import us_owners as UO
    piece = inputs.get("us_owners") if isinstance(inputs.get("us_owners"), dict) else None
    if piece is None:
        return Ownership(pledge_state="not_filed"), [DataGap(section="ownership", what="holders above 5% and the directors' and officers' shares "
                                                             "(the SEC's schedules and the proxy statement)", why="not_read_yet")]
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    from ...stock_pages import shown_cap
    cap, price = shown_cap(pf), _n(pf.get("price"))           # $ million over $: million shares (ov252: never of a market value the page's own checks refuse)
    named = UO.as_of_today(UO.named(piece), cap * 1e6 / price if cap and price and price > 0 else None, str(inputs.get("as_of") or "") or None)
    us = UO.owners(piece)
    gaps = []
    if not named:
        gaps.append(DataGap(section="ownership", what="a holder above 5%: no schedule or proxy statement read names one", why="not_disclosed"))
    if us is None or not us.officers:
        gaps.append(DataGap(section="ownership", what="the directors' and officers' shares: the proxy statement's table could not be read plainly"
                            if piece.get("proxy") else "the directors' and officers' shares: no proxy statement is filed", why="not_disclosed"))
    return Ownership(named=named, us=us, pledge_state="not_filed"), gaps


def ownership(inputs: dict) -> tuple[Ownership, list[DataGap]]:
    if inputs.get("region") == "US":
        return us_ownership(inputs)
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
    pledge, pstate = [], "not_filed"
    if inputs.get("region") == "IN":
        pledge = pledges(sh.get("named"))
        pstate = pledge[-1].state if pledge else "not_read"
        has_promoter = any((x.promoter or 0) > 0 for x in quarters[-1:]) or any((p.promoter or 0) > 0 for p in promoter[-1:])
        if pstate != "ok" and has_promoter:            # a company with no promoter (a bank held by the public) has nothing to pledge
            gaps.append(DataGap(section="ownership", what="the share of promoter holding pledged " + (
                "(stored filings read before pledges were parsed)" if pledge else "(no shareholding filing stored)"), why="not_read_yet"))
        by_end = {p.period_end: p.pledge_pct for p in pledge if p.state == "ok"}
        quarters = [x.model_copy(update={"pledge_pct": by_end[x.period_end]}) if by_end.get(x.period_end) is not None else x for x in quarters]
    if not named and inputs.get("region") == "IN":
        gaps.append(DataGap(section="ownership", what="named holders of 1% or more", why="not_read_yet"))
    return Ownership(quarters=quarters, named=named, pledge=pledge, pledge_state=pstate), gaps
