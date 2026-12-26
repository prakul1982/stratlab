"""What the Alerts page draws beside each alert's price (Release 246): how far the price has to move before the alert fires.

A price level is the alert's own; a moving average and the RSI are worked out in the page from the stored daily closes (closes.py) and the price now, the
way the check does it (stock_alerts.evaluate); the 52-week high and low are the stored company page's. Nothing is asked of a price source here, so a
stock the stores don't have (an ETF, one listed on BSE alone) has its alert without a distance."""
from __future__ import annotations

from . import stock_alerts

NEEDS_CLOSES = {"ma", "rsi"}
RANGE = ("high52", "low52")


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and v == v and v > 0 else None


def levels(items: list[dict], stored) -> dict:
    """{region: {"days", "closes": {symbol: a close or None for each day}, "facts": {symbol: name, stage, price, price_at, high52, low52}}} for the
    companies `items` (a person's own alerts) watch. `stored(region, symbol)` gives a company page's stored facts, or None."""
    from . import closes, screens
    out = {}
    for region in stock_alerts.REGIONS:
        mine = [a for a in items if a.get("region") == region and a.get("status") == "active"]
        syms = sorted({a["symbol"] for a in mine})
        if not syms:
            continue
        try:
            rows = {x["symbol"]: x for x in screens.load_index(region).get("rows") or [] if x.get("symbol") in syms}
        except Exception as e:                    # one store that can't be read leaves its figures out, never the page
            print("alerts: the index not read:", region, type(e).__name__, str(e)[:100])
            rows = {}
        try:
            held = closes.lines(region, syms)
        except Exception as e:
            print("alerts: closes not read:", region, type(e).__name__, str(e)[:100])
            held = {"days": [], "s": {}}
        facts = {s: {k: rows[s].get(k) for k in ("name", "stage", "price", "price_at")} for s in syms if s in rows}
        for s in sorted({a["symbol"] for a in mine if a["kind"] in RANGE}):
            try:
                f = stored(region, s) or {}
            except Exception:
                f = {}
            got = {k: _num(f.get(k)) for k in RANGE}
            if any(got.values()):
                facts[s] = {**facts.get(s, {}), **got}
        out[region] = {"days": held["days"] if held["s"] else [], "closes": held["s"], "facts": facts}
    return out
