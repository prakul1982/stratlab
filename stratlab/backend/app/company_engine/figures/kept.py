"""B: what the server reads anyway, kept per company for its deck (company plan 3.7: "24-month window per company, cached in the model";
"a 3-year announcements look-back per company, read once and kept"; the month-end closes the multiple's history is worked out on).

Three pieces in the shared store (app/computed.py), each under [region, symbol], each merged with what was kept before and bounded:
- "company:trades": the company's insider-trading disclosures (filings.insider_rows' deal shape: insider trades, pledges made, released and
  invoked) as main.deep_base reads them (its DEALS_DAYS window), merged by the row's id, kept TRADE_DAYS back, at most TRADE_MAX rows;
- "company:filings": its announcements as main.deep_base reads them (about two years, filings.normalise: classified by filings.classify
  when read), merged by id, kept FILING_DAYS back, at most FILING_MAX rows; only what a deck prints is kept (day, category, label,
  severity, subject, link) and, phase 3, the exchange's summary (`text`, at most TEXT_MAX characters) of the rating and resignation
  filings only (TEXT_CATEGORIES: figures/ratings.py reads the rating action from it, figures/business.py the reason an officer gave);
- "company:closes": month-end closes (at most CLOSE_MONTHS months) and the last DAILY_MAX daily closes, from the daily candles the
  server already holds for the company (the deep dive's own price check) and from the upkeep's one long read (figures/upkeep.py); the
  market's index (company_deck.INDEX: NIFTY 50, S&P 500) is kept the same way under its own symbol ("^NSEI", "^GSPC").

Each piece says what it covers, not only what it holds: `covered_since` .. `covered_until` are the days its reads spanned (a read of a
window that found nothing still covers it, so "none filed" is told apart from "not read yet"). Nothing here reads a source: `keep_*` take
what a caller already read. Every write is skipped when nothing changed (the piece's content hash), and nothing raises: a piece not kept
is a data gap, never a failed request."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

from ...theme_engine import hashing

TRADES_KIND = "company:trades"
FILINGS_KIND = "company:filings"
CLOSES_KIND = "company:closes"
KINDS = (TRADES_KIND, FILINGS_KIND, CLOSES_KIND)
SCHEMA = "company-kept/1"
TRADE_DAYS = 760                        # 24 months and a little
TRADE_MAX = 800
FILING_DAYS = 1110                      # 3 years and a little
FILING_MAX = 1500
CLOSE_MONTHS = 132                      # 11 years of month ends
DAILY_MAX = 400                         # sessions of daily closes kept (a year and a half)
MAX_BYTES = 400 * 1024
TRADE_FIELDS = ("id", "kind", "date", "filed", "who", "relation", "side", "mode", "qty", "price", "value", "pct_after", "url")
FILING_FIELDS = ("id", "at", "category", "label", "severity", "subject", "url", "text")
TEXT_CATEGORIES = ("rating", "rating_down", "rating_revised", "kmp_resign", "officer_change", "auditor_resign", "resign_unnamed")
TEXT_MAX = 600


def _day(v) -> str | None:
    s = str(v or "")[:10]
    try:
        date.fromisoformat(s)
    except ValueError:
        return None
    return s


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _merge(old: dict | None, rows: list[dict], fields: tuple, day_of, read_from: str | None, read_to: str, keep_days: int,
           keep_max: int, today: str) -> dict:
    """`old` merged with `rows` (by id; a newer read of a row replaces the older), cut to `keep_days` before `today` and `keep_max` rows,
    with the days its reads covered. Pure."""
    by = {}
    for r in list((old or {}).get("rows") or []) + list(rows or []):
        if isinstance(r, dict) and r.get("id") and day_of(r):
            by[str(r["id"])] = {k: r.get(k) for k in fields if r.get(k) is not None}
    cut = (date.fromisoformat(today) - timedelta(days=keep_days)).isoformat()
    kept = sorted((r for r in by.values() if (day_of(r) or "") >= cut), key=lambda r: (day_of(r) or "", r["id"]), reverse=True)[:keep_max]
    o_since, o_until = (old or {}).get("covered_since"), (old or {}).get("covered_until")
    if o_since and o_until and (read_from is None or o_until >= read_from):     # the reads join up: one covered window
        since = min(o_since, read_from) if read_from else o_since
    else:                                                                       # a gap since the last read: only this read's window
        since = read_from
    since = max(since, cut) if since else None
    if len(kept) == keep_max and kept:                  # cut by count: the window covered is what is kept
        since = max(since or "", day_of(kept[-1]) or "")
    until = max([d for d in ((old or {}).get("covered_until"), read_to) if d] or [read_to])
    return {"schema": SCHEMA, "rows": kept, "covered_since": since, "covered_until": until}


def _store_get(kind: str, region: str, symbol: str) -> dict | None:
    from ... import computed
    hit = computed.get(kind, [region, symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def _store_put(kind: str, region: str, symbol: str, value: dict) -> bool:
    from ... import computed
    return computed.put(kind, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


def _write(kind: str, region: str, symbol: str, new: dict, old: dict | None, now: str, get=None, put=None) -> dict | None:
    body = {k: v for k, v in new.items() if k != "kept_at"}
    h = hashing.content_hash(body)
    if isinstance(old, dict) and old.get("hash") == h:
        return None
    out = {**body, "hash": h, "kept_at": now}
    if len(json.dumps(out, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")) > MAX_BYTES:
        print("company kept: too large, not kept:", kind, region, symbol)
        return None
    return out if (put or _store_put)(kind, region, symbol, out) else None


def trade_piece(old: dict | None, rows: list[dict], read_days: int, today: str) -> dict:
    """The trades piece after one read of `read_days` days ending `today` (pure)."""
    since = (date.fromisoformat(today) - timedelta(days=read_days)).isoformat() if read_days else None
    return _merge(old, [r for r in rows or [] if isinstance(r, dict) and r.get("kind") == "insider"], TRADE_FIELDS,
                  lambda r: _day(r.get("date")), since, today, TRADE_DAYS, TRADE_MAX, today)


def filing_piece(old: dict | None, items: list[dict], read_days: int, today: str) -> dict:
    """The filings piece after one read of `read_days` days of announcements ending `today` (pure)."""
    since = (date.fromisoformat(today) - timedelta(days=read_days)).isoformat() if read_days else None
    return _merge(old, [with_text(i) for i in items or [] if isinstance(i, dict)], FILING_FIELDS, lambda r: _day(r.get("at")), since,
                  today, FILING_DAYS, FILING_MAX, today)


def with_text(item: dict) -> dict:
    """An announcement as kept: its summary only when it is a rating or resignation filing (TEXT_CATEGORIES), cut to TEXT_MAX (pure)."""
    text = str(item.get("text") or "").strip()
    if item.get("category") in TEXT_CATEGORIES and text:
        return {**item, "text": text[:TEXT_MAX]}
    return {k: v for k, v in item.items() if k != "text"}


def month_ends(bars) -> list[list]:
    """[[YYYY-MM-DD, close]] the last close of each month the candles ({t, c}) hold, oldest first (pure)."""
    by: dict[str, list] = {}
    for b in bars or []:
        if not isinstance(b, dict):
            continue
        d, c = _day(b.get("t")), b.get("c")
        if d and isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0:
            if d[:7] not in by or by[d[:7]][0] <= d:
                by[d[:7]] = [d, float(c)]
    return [by[m] for m in sorted(by)]


def daily_closes(bars) -> list[list]:
    """[[YYYY-MM-DD, close]] one a session, oldest first (pure)."""
    by: dict[str, list] = {}
    for b in bars or []:
        if isinstance(b, dict):
            d, c = _day(b.get("t")), b.get("c")
            if d and isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0:
                by[d] = [d, float(c)]
    return [by[d] for d in sorted(by)]


def closes_piece(old: dict | None, bars, today: str, source: str = "") -> dict:
    """The closes piece with the candles merged in (pure): month ends (`rows`; a newer read of a month replaces it, the current month left
    out while it is still trading: its last close is not a month end yet), at most CLOSE_MONTHS; and the daily closes of finished sessions
    (`daily`, before `today`), at most DAILY_MAX, for the results-day moves and the price line against the index."""
    by = {str(r[0])[:7]: [str(r[0]), float(r[1])] for r in (old or {}).get("rows") or [] if isinstance(r, list) and len(r) == 2}
    for d, c in month_ends(bars):
        if d[:7] < today[:7]:
            by[d[:7]] = [d, c]
    rows = [by[m] for m in sorted(by)][-CLOSE_MONTHS:]
    days = {str(r[0])[:10]: [str(r[0])[:10], float(r[1])] for r in (old or {}).get("daily") or [] if isinstance(r, list) and len(r) == 2}
    for d, c in daily_closes(bars):
        if d < today:
            days[d] = [d, c]
    daily = [days[d] for d in sorted(days)][-DAILY_MAX:]
    srcs = sorted({s for s in [*((old or {}).get("sources") or []), source] if s})
    return {"schema": SCHEMA, "rows": rows, "covered_since": rows[0][0] if rows else None, "covered_until": rows[-1][0] if rows else None,
            "daily": daily, "sources": srcs}


def keep_trades(region: str, symbol: str, rows: list[dict] | None, read_days: int, now: datetime | None = None, get=None,
                put=None) -> dict | None:
    """Keep one read of the company's insider-trading disclosures (`rows`, None when the read failed: nothing kept)."""
    if rows is None:
        return None
    try:
        now = now or _now()
        old = (get or _store_get)(TRADES_KIND, region, symbol)
        new = trade_piece(old, rows, read_days, now.date().isoformat())
        return _write(TRADES_KIND, region, symbol, new, old, now.isoformat(timespec="minutes"), get, put)
    except Exception as e:
        print("company kept: trades not kept:", region, symbol, type(e).__name__, str(e)[:100])
        return None


def keep_filings(region: str, symbol: str, items: list[dict] | None, read_days: int, now: datetime | None = None, get=None,
                 put=None) -> dict | None:
    """Keep one read of the company's announcements (`items`, None when the read failed: nothing kept)."""
    if items is None:
        return None
    try:
        now = now or _now()
        old = (get or _store_get)(FILINGS_KIND, region, symbol)
        new = filing_piece(old, items, read_days, now.date().isoformat())
        return _write(FILINGS_KIND, region, symbol, new, old, now.isoformat(timespec="minutes"), get, put)
    except Exception as e:
        print("company kept: filings not kept:", region, symbol, type(e).__name__, str(e)[:100])
        return None


def keep_closes(region: str, symbol: str, bars, source: str = "", now: datetime | None = None, get=None, put=None) -> dict | None:
    """Keep the month ends of daily candles the server already holds for the company (None or empty: nothing kept)."""
    if not bars:
        return None
    try:
        now = now or _now()
        old = (get or _store_get)(CLOSES_KIND, region, symbol)
        new = closes_piece(old, bars, now.date().isoformat(), source)
        if not new["rows"] and not new["daily"]:
            return None
        return _write(CLOSES_KIND, region, symbol, new, old, now.isoformat(timespec="minutes"), get, put)
    except Exception as e:
        print("company kept: closes not kept:", region, symbol, type(e).__name__, str(e)[:100])
        return None


def stored(kind: str, region: str, symbol: str) -> dict | None:
    """The kept piece (the capture route's reader, company_engine/inputs)."""
    return _store_get(kind, region, symbol)
