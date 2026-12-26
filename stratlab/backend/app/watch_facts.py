"""What the watchlist page shows beside each company's price (Release 246): its place in the picture and in the table under it.

Everything is read from what is stored: the screener's daily index (market value, sector, trend stage, red-flag filings, the changes over a month,
three months and a year, P/E and the distance from the 52-week high), a year and a bit of daily closes (closes.py), the results calendar and the
corporate actions calendar. No price source is asked, and nothing is worked out here that another page works out differently."""
from __future__ import annotations

from datetime import date

FIELDS = ("pe", "from_high", "price_at", "price", "name", "sector", "industry", "market_cap", "stage", "red_flags", "chg_1m", "chg_3m", "chg_1y")
MOST_DATES = 6                        # the dates ahead named for one company


def ahead(region: str, symbols: list[str], today: date) -> dict[str, list[dict]]:
    """{symbol: [{"date", "kind", "text"}]}: the results day and the ex-dates still ahead in the two calendars, soonest first."""
    from . import corp_actions, results
    want, out, seen = set(symbols), {}, set()
    day0 = today.isoformat()

    def put(symbol: str, day: str, kind: str, text: str):
        if symbol in want and day >= day0 and (symbol, day, text) not in seen:
            seen.add((symbol, day, text))
            out.setdefault(symbol, []).append({"date": day, "kind": kind, "text": text[:120]})
    for read in (lambda: [put(r["symbol"], str(r["date"])[:10], "results", "Results") for r in results.load(region)["rows"] if r.get("symbol")],
                 lambda: [put(r["symbol"], str(r["ex_date"])[:10], "action", str(r.get("short") or r.get("label") or "Corporate action"))
                          for r in corp_actions.load_cached(region)["rows"] if r.get("symbol")]):
        try:
            read()
        except Exception as e:             # one calendar that can't be read leaves its dates out, never the page
            print("watchlist: a calendar not read:", region, type(e).__name__, str(e)[:100])
    return {s: sorted(v, key=lambda x: x["date"])[:MOST_DATES] for s, v in out.items()}


def facts(region: str, symbols: list[str], today: date) -> dict:
    """{"facts": {symbol: its stored figures}, "as_of", "days": [...], "closes": {symbol: a close or None for each day}, "ahead": {symbol: dates}}."""
    from . import closes, screens
    try:
        idx = screens.load_index(region)
    except Exception:
        idx = {"rows": []}
    want = set(symbols)
    rows = {x["symbol"]: x for x in idx.get("rows") or [] if x.get("symbol") in want}
    try:
        held = closes.lines(region, symbols)
    except Exception as e:
        print("watchlist: closes not read:", region, type(e).__name__, str(e)[:100])
        held = {"days": [], "s": {}}
    return {"facts": {s: {k: rows[s].get(k) for k in FIELDS} for s in symbols if s in rows}, "as_of": screens.as_of(idx) if rows else None,
            "days": held["days"] if held["s"] else [], "closes": held["s"], "ahead": ahead(region, symbols, today)}
