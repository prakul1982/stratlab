"""B: the company's price (company plan 3.3 "Price", page 17): its daily closes, its month-end closes over up to 10 years, its index
rebased beside them, its 52-week range and the price moves on its results days.

- Daily closes: the server's candle cache (the capture's `prices.bars`, {t, c}), else the daily closes kept from the deep dive's reads
  (figures/kept.py "company:closes" `daily`), the last DAILY_KEEP sessions.
- Month-end closes: the kept month ends (up to 11 years) with the month ends of the daily closes merged in, the last MONTHS_KEEP.
- The index (company_deck.INDEX: NIFTY 50, S&P 500; kept the same way under its own symbol), rebased to the company's close at the
  start of one window: the month ends when both hold MONTHS_FROM or more of them, else the daily year. Only days both hold are kept.
- The 52-week range and the last close: the stored page's (high52, low52, price at price_at).
- Results-day moves, the last 12 results days, by the app's one rule (app/results_react.py, rel225: results out after the close are answered by the
  next session's close): from the daily closes, else results.py's stored move, worked out by the same rule; the index's move over the same
  sessions from its daily closes, None where they are not stored (never estimated).
  R211: a US company's results days are also its earnings releases' filing days, kept with its long piece (figures/us_long).
Pure: everything is read from the inputs passed in."""
from __future__ import annotations

from datetime import date

from ... import results_react
from ...theme_engine.contracts import Close
from ..contracts import DataGap, Price, Range52w, ResultsMove

DAILY_KEEP = 260
MOVES_KEEP = 12
MONTHS_KEEP = 120
MONTHS_FROM = 24
SESSION_GAP = 6                 # days: the sessions a results-day move is read from lie this close to the day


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
    """results.py's stored moves, those worked out by the app's one rule (results_react.RULE) only."""
    mv = (results or {}).get("moves") if isinstance((results or {}).get("moves"), dict) else {}
    out = []
    for m in (mv.get("moves") or []) if mv.get("rule") == results_react.RULE else []:
        if isinstance(m, (list, tuple)) and len(m) >= 2 and _day(m[0]):
            out.append(ResultsMove(results_date=_day(m[0]), move_pct=_n(m[1]), when=str(m[2] or "") if len(m) > 2 else ""))
    out.sort(key=lambda x: x.results_date)
    return out[-MOVES_KEEP:]


def _kept(inputs: dict, part: str) -> dict:
    k = inputs.get("kept") if isinstance(inputs.get("kept"), dict) else {}
    v = k.get(part)
    return v if isinstance(v, dict) else {}


def _rows(rows) -> list[Close]:
    out = {}
    for r in rows or []:
        if isinstance(r, list) and len(r) == 2 and _day(r[0]) and _n(r[1]):
            out[_day(r[0])] = Close(price=_n(r[1]), date=_day(r[0]))
    return [out[d] for d in sorted(out)]


def merged_month_ends(kept_rows: list[Close], daily: list[Close]) -> list[Close]:
    by = {c.date[:7]: c for c in kept_rows}
    for c in month_ends(daily):
        if c.date[:7] not in by or by[c.date[:7]].date <= c.date:
            by[c.date[:7]] = c
    return [by[m] for m in sorted(by)][-MONTHS_KEEP:]


def rebased(own: list[Close], index: list[Close]) -> list[Close]:
    """The index on the days both hold, rebased to the company's close on the first of them (pure)."""
    at = {c.date: c.price for c in index if c.price}
    common = [c for c in own if c.date in at and c.price]
    if len(common) < 2:
        return []
    k = common[0].price / at[common[0].date]
    return [Close(price=round(at[c.date] * k, 4), date=c.date) for c in common]


def _move(closes: list[Close], day: str, when: str | None = None) -> dict | None:
    """The move of one results day from daily closes by the app's one rule (results_react.react), {"pct", "from", "to"}; None when the closes do
    not reach the day (SESSION_GAP), never a guess."""
    got = results_react.react([(c.date, c.price) for c in closes], day, when)
    if got is None:
        return None
    d = date.fromisoformat(day)
    apart = max(abs((date.fromisoformat(got[k]) - d).days) for k in ("from", "to"))
    # (the last close held is the results day's own, and the results came after it: the session that answers them isn't here yet)
    return got if apart <= SESSION_GAP and not (when != results_react.BEFORE and when != results_react.DURING and got["to"] == day) else None


def moves_from(days, own: list[Close], index: list[Close], stored: list[ResultsMove], whens: dict | None = None) -> list[ResultsMove]:
    """The last MOVES_KEEP results days' moves by the app's one rule: from the daily closes, with the sessions each is measured between, else
    results.py's stored one (worked out by the same rule); the index's move over the same sessions (pure)."""
    by = {m.results_date: m for m in stored}
    for d in sorted({_day(x) for x in days or [] if _day(x)} | set(by)):
        kept = by.get(d)
        when = (whens or {}).get(d) or (kept.when if kept else "") or ""
        got = _move(own, d, when)
        m = ResultsMove(results_date=d, move_pct=got["pct"], when=when, measured_from=got["from"], measured_to=got["to"]) if got else (kept or ResultsMove(results_date=d, when=when))
        ix = _move(index, d, when) if index else None
        if ix:
            m = m.model_copy(update={"index_move_pct": ix["pct"]})
        by[d] = m
    out = [by[d] for d in sorted(by) if by[d].move_pct is not None]
    return out[-MOVES_KEEP:]


def price(inputs: dict) -> tuple[Price, list[DataGap]]:
    pf = inputs.get("page_facts") if isinstance(inputs.get("page_facts"), dict) else {}
    kc = _kept(inputs, "closes")
    daily = closes(((inputs.get("prices") or {}).get("bars")) if isinstance(inputs.get("prices"), dict) else None)
    from_kept = not daily and bool(kc.get("daily"))
    if from_kept:
        daily = _rows(kc.get("daily"))[-DAILY_KEEP:]
    months = merged_month_ends(_rows(kc.get("rows")), daily)
    ix = _kept(inputs, "index")
    ixc = ix.get("closes") if isinstance(ix.get("closes"), dict) else {}
    ix_daily, ix_months = _rows(ixc.get("daily")), _rows(ixc.get("rows"))
    ix_months = merged_month_ends(ix_months, ix_daily)
    idx = rebased(months, ix_months) if len(rebased(months, ix_months)) >= MONTHS_FROM else rebased(daily, ix_daily)
    rng = Range52w(low=_n(pf.get("low52")), high=_n(pf.get("high52")), last=_n(pf.get("price")))
    f = inputs.get("filings") if isinstance(inputs.get("filings"), dict) else {}
    res = f.get("results") if isinstance(f.get("results"), dict) else None
    lp = inputs.get("long_piece") if isinstance(inputs.get("long_piece"), dict) else {}
    region = str(inputs.get("region") or "")
    kf = inputs.get("kept") if isinstance(inputs.get("kept"), dict) else {}
    whens = {**results_react.times_of(region, (kf.get("filings") or {}).get("rows") if isinstance(kf.get("filings"), dict) else None),
             **(lp.get("results_when") if isinstance(lp.get("results_when"), dict) else {}), **((res or {}).get("when") or {})}
    moves = moves_from([*((res or {}).get("past") or []), *(lp.get("results_days") or [])], daily, ix_daily, results_moves(res), whens)
    gaps = []
    if not daily:
        gaps.append(DataGap(section="risks", what="daily closes: none held in the server's price cache for the company", why="not_read_yet"))
    if not idx:
        gaps.append(DataGap(section="risks", what="the index's closes over the same days (not kept yet)", why="not_read_yet"))
    if moves and any(m.index_move_pct is None for m in moves):
        gaps.append(DataGap(section="risks", what="the index's move on each results day (not stored yet)", why="not_read_yet"))
    elif not moves:
        gaps.append(DataGap(section="risks", what="the price moves on results days (none stored)", why="not_read_yet"))
    if rng.low is None or rng.high is None:
        gaps.append(DataGap(section="cover", what="the 52-week range (not on the stored page)", why="not_read_yet"))
    return Price(closes=daily, closes_month_end=months, index_name=str(ix.get("name") or "") if idx else "", index_rebased=idx,
                 range_52w=rng, results_moves=moves), gaps
