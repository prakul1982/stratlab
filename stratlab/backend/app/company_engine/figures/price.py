"""B: the company's price (company plan 3.3 "Price", page 17): its daily closes, the month-end closes they give, its 52-week range and
the price moves on its results days.

- Daily closes: the server's candle cache (the capture's `prices.bars`, {t, c}), the last DAILY_KEEP sessions; month-end closes are the
  last close of each month those bars hold (10 years only once a long price history is stored: a data gap until then).
- The 52-week range and the last close: the stored page's (high52, low52, price at price_at).
- Results-day moves: results.py's stored moves (the close on the results day against the close before it), the last 12; the index's
  move on the same days is not stored yet (None, said as a gap), never estimated.
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

from ...theme_engine.contracts import Close
from ..contracts import DataGap, Price, Range52w, ResultsMove

DAILY_KEEP = 260
MOVES_KEEP = 12


def _n(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _day(v) -> str | None:
    s = str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" else None


def closes(bars) -> list[Close]:
    out = {}
    for b in bars or []:
        if isinstance(b, dict) and _day(b.get("t")) and _n(b.get("c")) is not None:
            out[_day(b["t"])] = Close(price=_n(b["c"]), date=_day(b["t"]))
    return [out[d] for d in sorted(out)][-DAILY_KEEP:]


def month_ends(daily: list[Close]) -> list[Close]:
    """The last close of each month the daily closes hold (a month cut short at either end is still its last close held)."""
    by: dict[str, Close] = {}
    for c in daily:
        by[c.date[:7]] = c
    return [by[m] for m in sorted(by)]


def results_moves(results: dict | None) -> list[ResultsMove]:
    mv = (results or {}).get("moves") if isinstance((results or {}).get("moves"), dict) else {}
    out = []
    for m in mv.get("moves") or []:
        if isinstance(m, (list, tuple)) and len(m) >= 2 and _day(m[0]):
            out.append(ResultsMove(results_date=_day(m[0]), move_pct=_n(m[1])))
    out.sort(key=lambda x: x.results_date)
    return out[-MOVES_KEEP:]


def price(inputs: dict) -> tuple[Price, list[DataGap]]:
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    daily = closes(((inputs.get("prices") or {}).get("bars")) if isinstance(inputs.get("prices"), dict) else None)
    rng = Range52w(low=_n(pf.get("low52")), high=_n(pf.get("high52")), last=_n(pf.get("price")))
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    moves = results_moves(f.get("results") if isinstance(f.get("results"), dict) else None)
    gaps = []
    if not daily:
        gaps.append(DataGap(section="risks", what="daily closes: none held in the server's price cache for the company", why="not_read_yet"))
    gaps.append(DataGap(section="valuation", what="10 years of month-end closes (a long price history is not stored yet)", why="not_read_yet"))
    if moves:
        gaps.append(DataGap(section="risks", what="the index's move on each results day (not stored yet)", why="not_read_yet"))
    else:
        gaps.append(DataGap(section="risks", what="the price moves on results days (none stored)", why="not_read_yet"))
    if rng.low is None or rng.high is None:
        gaps.append(DataGap(section="cover", what="the 52-week range (not on the stored page)", why="not_read_yet"))
    return Price(closes=daily, closes_month_end=month_ends(daily), range_52w=rng, results_moves=moves), gaps
