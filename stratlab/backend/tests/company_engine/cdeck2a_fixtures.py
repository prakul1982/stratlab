"""cdeck2a: made-up stored pieces for the company engine's phase 2 tests (no network, no store): kept trades, announcements and month-end
closes, the sector figures' and the collector's earlier periods, and a whole company with every one of them. Every number is chosen so a
test can work its answer out by hand."""
from __future__ import annotations

from datetime import date

from app.company_engine.figures import kept
from tests.company_engine import cdeck1a_fixtures as FX1

AS_OF = "2026-12-16"


def insider_rows() -> list[dict]:
    """Insider-trading rows (filings._deal's shape) over two years: the promoter sells ₹5 crore, a director buys ₹2 crore, a pledge, its
    release and an invocation."""
    def row(i, day, who, rel, side, value=None, qty=1000.0, mode="market"):
        return {"id": f"t{i}", "kind": "insider", "symbol": "EXAMPLE", "date": day, "filed": day, "who": who, "relation": rel, "side": side,
                "mode": mode, "qty": qty, "price": 100.0 if value else None, "value": value, "pct_after": 50.0, "url": f"https://x/t{i}"}
    return [row(1, "2026-10-03", "Promoter One", "promoter", "sold", 5e7),
            row(2, "2026-02-10", "Director Two", "director", "bought", 2e7),
            row(3, "2025-06-03", "Promoter One", "promoter", "pledged", None, mode="pledge"),
            row(4, "2025-09-03", "Promoter One", "promoter", "released", None, mode="pledge"),
            row(5, "2025-11-20", "Promoter One", "promoter", "invoked", None, mode="pledge"),
            row(6, "2024-03-01", "Old Seller", "promoter", "sold", 9e7)]               # before the 24 months: left out


def deal_items() -> dict:
    """The market's stored deal days naming the company (deals.py: 10 days kept)."""
    return {"items": [{"id": "b1", "kind": "bulk", "symbol": "EXAMPLE", "date": "2026-12-10", "who": "Fund X", "side": "bought", "qty": 1e5,
                       "price": 101.0, "value": 1.01e7, "url": "https://x/b1"},
                      {"id": "s1", "kind": "sast", "symbol": "EXAMPLE", "date": "2026-12-12", "who": "Holder Y", "relation": "other",
                       "side": "sold", "qty": 2e5, "value": None, "pct_after": 4.9, "url": "https://x/s1"}],
            "kept_days": 10, "latest_buy": None}


def announcements() -> list[dict]:
    """Announcements (filings.normalise's shape) over three years: a QIP, an auditor's resignation, a rating downgrade and routine ones."""
    def item(i, at, cat, label, sev, subject):
        return {"id": f"a{i}", "at": at, "category": cat, "label": label, "severity": sev, "subject": subject, "text": "long text " * 20,
                "url": f"https://x/a{i}"}
    return [item(1, "2024-02-01T10:00", "fund_raise", "Fund raise", "amber", "Qualified institutions placement"),
            item(2, "2025-05-01T10:00", "auditor_resign", "Auditor resigned", "red", "Resignation of statutory auditor"),
            item(3, "2026-08-01T10:00", "rating", "Rating downgraded or revised", "red", "Credit rating revised"),
            item(4, "2026-09-01T10:00", "other", "Other", "info", "Newspaper publication"),
            item(5, "2026-10-01T10:00", "other", "Other", "info", "Trading window closure")]


def month_end_bars(start=2015, months=None) -> list[dict]:
    """Daily-candle stand-ins on the 28th of each month from Jan `start` to Nov 2026: close 20 + 2 a year + 0.1 a month."""
    out = []
    for y in range(start, 2027):
        for mo in range(1, 13):
            d = date(y, mo, 28)
            if d.isoformat() > "2026-11-30":
                break
            out.append({"t": d.isoformat(), "c": round(20.0 + (y - 2016) * 2 + mo * 0.1, 4)})
    return out[-months:] if months else out


def daily_bars(start: str = "2025-11-03", end: str = "2026-12-15", base: float = 38.0, step: float = 0.01,
               jumps: bool = True) -> list[dict]:
    """A weekday close a day: `base` rising `step` a session, with (`jumps`) a 5% jump on 4 Nov 2026 and a 2% fall on 12 Aug 2026 (the
    results days)."""
    from datetime import timedelta
    d, out, c = date.fromisoformat(start), [], base
    while d.isoformat() <= end:
        if d.weekday() < 5:
            c = round(c + step, 4)
            if jumps and d.isoformat() == "2026-11-04":
                c = round(c * 1.05, 4)
            if jumps and d.isoformat() == "2026-08-12":
                c = round(c * 0.98, 4)
            out.append({"t": d.isoformat(), "c": c})
        d += timedelta(days=1)
    return out


def index_piece() -> dict:
    """The market index kept the same way (month ends over 11 years, a year of daily closes): 1000 rising 10 a month, 0.5 a session."""
    months = [{"t": b["t"], "c": round(1000 + i * 10.0, 2)} for i, b in enumerate(month_end_bars())]
    return {"code": "^NSEI", "name": "NIFTY 50", "closes": closes(months, daily_bars(base=24000.0, step=0.5, jumps=False))}


def closes(months: list[dict], days: list[dict]) -> dict:
    """A kept closes piece: month ends from monthly stand-ins (not sessions: kept out of the daily closes), then the daily closes merged in."""
    p = kept.closes_piece(None, months, AS_OF, "test candles")
    p["daily"] = []
    return kept.closes_piece(p, days, AS_OF, "test candles")


def sector_piece() -> dict:
    """A bank's filed sector figures (intel/sector_metrics) for Sep 2026 with three earlier periods kept."""
    def m(v, base=None):
        return {"v": v, "period": "x", "source": "Results filed with the exchange", **({"base": base, "unit": "₹ crore"} if base else {})}
    return {"family": "bank", "kind": "BANKING", "end": "2026-09-30",
            "metrics": {"gnpa_f": m(1.1), "cet1": m(18.0), "deposit_growth_f": m(10.0, [1000.0, 1100.0])},
            "history": [{"end": "2026-06-30", "metrics": {"gnpa_f": m(1.2), "cet1": m(17.5)}},
                        {"end": "2026-03-31", "metrics": {"gnpa_f": m(1.3), "cet1": m(17.0), "deposit_growth_f": m(9.0, [950.0, 1035.5])}},
                        {"end": "2025-12-31", "metrics": {"gnpa_f": m(1.4)}}]}


def collected(history: bool = True) -> dict:
    """The sector collector's read of a hospital's latest presentation, with two earlier presentations kept, and its segment split."""
    def meas(key, v, end):
        return {"key": key, "name": key, "v": v, "end": end, "label": "x", "span": "quarter", "source": {"at": "2026-11-04", "url": f"https://x/{end}"}}
    rec = {"v": 1, "family": "hospitals", "doc": {"url": "https://x/p3", "filed_at": "2026-11-04", "title": "Presentation"},
           "measures": [meas("arpob", 60000.0, "2026-09-30"), meas("occupancy", 70.0, "2026-09-30")],
           "segments": [{"name": "Healthcare services", "revenue": 600.0, "end": "2026-09-30", "period": "Q2 FY27", "share_pct": 60.0},
                        {"name": "Pharmacy distribution", "revenue": 400.0, "end": "2026-09-30", "period": "Q2 FY27", "share_pct": 40.0}],
           "asked": ["arpob", "occupancy"], "held": []}
    if history:
        rec["history"] = [{"doc": {"url": "https://x/p2", "filed_at": "2026-08-10"}, "measures": [meas("arpob", 58000.0, "2026-06-30")],
                           "segments": [{"name": "Healthcare services", "revenue": 550.0, "end": "2026-06-30"},
                                        {"name": "Pharmacy distribution", "revenue": 450.0, "end": "2026-06-30"}]},
                          {"doc": {"url": "https://x/p1", "filed_at": "2026-05-10"}, "measures": [meas("arpob", 56000.0, "2026-03-31")],
                           "segments": []}]
    return rec


def rich(symbol: str = "EXAMPLE") -> dict:
    """A hospital company with every stored piece phase 2 reads: the long piece (12 years), kept trades, announcements, 11 years of
    month-end closes and a year of daily ones with the index's beside them, the market's deal days, the collector's three presentations."""
    inp = FX1.capture(symbol=symbol, long_piece=FX1.long_piece(), themes=[{"theme": "Hospitals", "layer": "Large multi-specialty hospital networks"}])
    inp["page_facts"].update({"pe": 40.0, "pb": 2.0, "market_cap": 1000.0, "div_yield": 1.0, "ev_ebitda": 20.0})
    inp["kept"] = {"trades": kept.trade_piece(None, insider_rows(), 760, AS_OF),
                   "filings": kept.filing_piece(None, announcements(), 1100, AS_OF),
                   "closes": closes(month_end_bars(), daily_bars()),
                   "index": index_piece()}
    inp["deals"] = deal_items()
    inp["kpi_collect"] = collected()
    return inp
