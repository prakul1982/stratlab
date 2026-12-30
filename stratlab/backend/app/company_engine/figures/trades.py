"""B: who is buying and selling (company plan 3.3 "Ownership" trades, page 16): 24 months of the promoter group's and insiders' trades,
pledges made, released and invoked, substantial acquisitions and sales (SAST) and bulk and block deals, from what the server stores.

Where the rows come from (nothing is read here):
- the company's insider-trading disclosures kept from the deep dive's own reads (figures/kept.py, "company:trades": up to TRADE_DAYS, with
  the days the reads covered);
- the market's stored deal days that name the company (deals.py, the capture's `deals.items`: insider, SAST, bulk and block, kept
  `kept_days` days by the market's own job).
Rows are the exchange's as filings.py reads them (filings._deal: kind, day, who, relation, side, mode, quantity, price, value), one per id.

What is said for each kind (`trade_coverage`, never a blank): "ok" with the days covered, "none_filed" when the stored reads covered the
window and none was filed, "not_read_yet" when nothing covers it. us211: a US company's are its insiders' purchases and sales in the market
(Form 4, figures/us_owners, twelve months); the other kinds are "not_filed_in_market" and never said as a gap: its market has no such thing. A window shorter than 24 months is said as a data gap with the days it does cover.

Values: the exchange's filed values (rupees) in ₹ crore; a row with no value has none (never a quantity times a guessed price). The
promoter group's and insiders' (directors, key officers, employees) net value is bought less sold over the window and by calendar
quarter; pledges are counted, never valued. Pure: everything is read from the inputs passed in."""
from __future__ import annotations

from datetime import date, timedelta

from ...deals import tidy_who
from ..contracts import DataGap, Trade, TradeCoverage, TradeQuarter, TradeSummary

WINDOW_DAYS = 730                       # 24 months
MAX_TRADES = 400
LARGEST = 5
CRORE = 1e7
KINDS = ("insider", "sast", "bulk", "block")
SIDES = ("bought", "sold", "pledged", "released", "invoked")
INSIDERS = ("director", "kmp", "employee")
US_WINDOW_DAYS = 365                    # us211: twelve months of Form 4 filings
US_INSIDERS = ("director", "kmp", "holder", "other")
KIND_WORDS = {"insider": "insider trades and pledges", "sast": "substantial acquisitions and sales (SAST)", "bulk": "bulk deals",
              "block": "block deals"}


def _day(v) -> str | None:
    s = str(v or "")[:10]
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def quarter_end(d: str) -> str:
    """The calendar quarter's last day of an ISO day."""
    y, m = int(d[:4]), int(d[5:7])
    qm = ((m - 1) // 3 + 1) * 3
    nxt = date(y + (qm == 12), (qm % 12) + 1, 1)
    return (nxt - timedelta(days=1)).isoformat()


def quarter_label(end: str) -> str:
    return date.fromisoformat(end).strftime("%b %Y")


def trade_of(r: dict, region: str) -> Trade | None:
    """One stored deal row as a Trade (None when it lacks a day, a kind or a side)."""
    kind, side, d = r.get("kind"), r.get("side"), _day(r.get("date"))
    if kind not in KINDS or side not in SIDES or not d:
        return None
    # ov252: a gift or a transfer is filed with a value of 0: that is no price paid, so it is no value, and no part of a net ("a net ₹0.0 cr")
    v = _n(r.get("value")) or None
    div = CRORE if region == "IN" else 1e6
    return Trade(date=d, kind=kind, who=(tidy_who(r.get("who")) if region == "IN" else str(r.get("who") or "")), category=str(r.get("relation") or "other"), side=side,
                 qty=_n(r.get("qty")), value=(round(v / div, 4) or v / div) if v is not None else None, pct_after=_n(r.get("pct_after")),
                 url=str(r.get("url") or ""), filed=_day(r.get("filed")), mode=str(r.get("mode") or ""), price=_n(r.get("price")),
                 title=str(r.get("title") or ""), planned=bool(r.get("planned")))


def _rows(inputs: dict) -> tuple[list[dict], dict | None, dict | None]:
    if inputs.get("region") == "US":
        from . import us_owners as UO
        piece = inputs.get("us_owners") if isinstance(inputs.get("us_owners"), dict) else None
        return UO.trade_rows(piece) if piece else [], piece, None
    kept = ((inputs.get("kept") or {}).get("trades")) if isinstance(inputs.get("kept"), dict) else None
    kept = kept if isinstance(kept, dict) else None
    deals = inputs.get("deals") if isinstance(inputs.get("deals"), dict) else None
    rows = [r for r in (kept or {}).get("rows") or [] if isinstance(r, dict)]
    rows += [r for r in (deals or {}).get("items") or [] if isinstance(r, dict) and (not r.get("symbol") or r.get("symbol") == inputs.get("symbol"))]
    return rows, kept, deals


def piece_left(kept: dict | None) -> bool:
    return bool((kept or {}).get("left"))


def _sum(trades: list[Trade], side: str, planned: bool | None = None) -> float | None:
    vals = [t.value for t in trades if t.side == side and t.value is not None and (planned is None or t.planned == planned)]
    return round(sum(vals), 4) if vals else None


def _net(trades: list[Trade], cats) -> float | None:
    vals = [(t.value if t.side == "bought" else -t.value) for t in trades
            if t.category in cats and t.side in ("bought", "sold") and t.value is not None]
    return round(sum(vals), 4) if vals else None


def coverage(kind: str, region: str, as_of: str, kept: dict | None, deals: dict | None, n: int) -> TradeCoverage:
    """What is stored for one kind of trade, and over which days (see the module's note)."""
    if region != "IN":                          # us211: `kept` is the company's forms (figures/us_owners)
        if kind != "insider":
            return TradeCoverage(kind=kind, state="not_filed_in_market", source="no such filing in this market")
        if kept is None:
            return TradeCoverage(kind=kind, state="not_read_yet", source="the insiders' forms filed with the SEC")
        return TradeCoverage(kind=kind, state="ok" if n else "none_filed", since=kept.get("covered_since"), until=as_of, n=n,
                             source="the insiders' forms filed with the SEC (Form 4)")
    spans = []
    if kind == "insider" and kept and kept.get("covered_since"):
        spans.append((kept["covered_since"], kept.get("covered_until") or as_of, "the company's insider-trading disclosures (kept)"))
    if deals is not None and deals.get("kept_days"):
        start = (date.fromisoformat(as_of) - timedelta(days=int(deals["kept_days"]))).isoformat()
        spans.append((start, as_of, "the market's daily deal lists (stored)"))
    if not spans:
        return TradeCoverage(kind=kind, state="ok" if n else "not_read_yet", n=n)
    since, until = min(s[0] for s in spans), max(s[1] for s in spans)
    return TradeCoverage(kind=kind, state="ok" if n else "none_filed", since=since, until=until, n=n,
                         source="; ".join(s[2] for s in spans))


def trades(inputs: dict) -> tuple[list[Trade], TradeSummary, list[TradeCoverage], list[DataGap]]:
    """The company's trades over WINDOW_DAYS before its inputs' day, newest first, their summary, what is stored of each kind, the gaps."""
    region = str(inputs.get("region") or "")
    as_of = _day(inputs.get("as_of")) or date.today().isoformat()
    us = region == "US"
    start = (date.fromisoformat(as_of) - timedelta(days=US_WINDOW_DAYS if us else WINDOW_DAYS)).isoformat()
    rows, kept, deals = _rows(inputs)
    seen, out = set(), []
    for r in rows:
        t = trade_of(r, region)
        if t is None or not (start <= t.date <= as_of):
            continue
        key = str(r.get("id") or (t.kind, t.date, t.who, t.side, t.qty))
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
    out.sort(key=lambda t: (t.date, t.kind, t.who, t.side), reverse=True)
    out = out[:MAX_TRADES]
    counts = {k: sum(1 for t in out if t.kind == k) for k in KINDS}
    cov = [coverage(k, region, as_of, kept, deals, counts[k]) for k in KINDS]
    if us and cov[0].since and cov[0].since > start:         # as far back as the forms read go
        start = cov[0].since
    by_q: dict[str, list[Trade]] = {}
    for t in out:
        by_q.setdefault(quarter_end(t.date), []).append(t)
    quarters = []
    q = quarter_end(start)
    while q <= quarter_end(as_of):
        ts = by_q.get(q, [])
        quarters.append(TradeQuarter(quarter=quarter_label(q), end=q, promoter_net_value=_net(ts, ("promoter",)),
                                     insider_net_value=_net(ts, US_INSIDERS if us else INSIDERS),
                                     **({"bought_value": _sum(ts, "bought"), "sold_value": _sum(ts, "sold")} if us else {}),
                                     **{s: sum(1 for t in ts if t.side == s) for s in SIDES}))
        q = quarter_end((date.fromisoformat(q) + timedelta(days=1)).isoformat())
    largest = sorted((i for i, t in enumerate(out) if t.value is not None), key=lambda i: (-abs(out[i].value or 0), i))[:LARGEST]
    covered = [c.since for c in cov if c.since]
    summary = TradeSummary(window=f"{start} to {as_of}", since=start, until=as_of,
                           promoter_net_value=_net(out, ("promoter",)), insider_net_value=_net(out, US_INSIDERS if us else INSIDERS),
                           **({"bought_value": _sum(out, "bought"), "sold_value": _sum(out, "sold"), "planned_value": _sum(out, "sold", True),
                               "bought_n": sum(1 for t in out if t.side == "bought"), "sold_n": sum(1 for t in out if t.side == "sold"),
                               "planned_n": sum(1 for t in out if t.side == "sold" and t.planned)} if us else {}),
                           pledges=sum(1 for t in out if t.side == "pledged"), releases=sum(1 for t in out if t.side == "released"),
                           invocations=sum(1 for t in out if t.side == "invoked"), by_quarter=quarters, counts=counts, largest=largest,
                           unit="₹ crore" if region == "IN" else "$ million")
    gaps = []
    for c in cov:
        if us and c.state == "not_filed_in_market":
            continue
        if c.state == "not_filed_in_market":
            gaps.append(DataGap(section="trades", what=f"{KIND_WORDS[c.kind]}: not filed in this market", why="not_filed_in_market"))
        elif c.state == "not_read_yet":
            gaps.append(DataGap(section="trades", what=("insiders' trades" if us else KIND_WORDS[c.kind]) + ": not stored yet" + (f" ({c.source})" if c.source else ""),
                                why="not_read_yet"))
        elif us and c.since and piece_left(kept):
            gaps.append(DataGap(section="trades", what=f"insiders' trades: the forms filed since {c.since} are read so far", why="not_read_yet"))
        elif not us and c.since and c.since > start:
            gaps.append(DataGap(section="trades", what=f"{KIND_WORDS[c.kind]}: stored from {c.since} only (24 months wanted)",
                                why="not_read_yet"))
    if not covered and region == "IN" and not out:
        gaps.append(DataGap(section="trades", what="24 months of trades: none of the company's deal lists is stored yet", why="not_read_yet"))
    return out, summary, cov, gaps
