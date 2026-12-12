"""B: a company's dated events from the stored readers (results due and filed, corporate actions, red flags), never read from a source.
`src` is a theme_data.Sources (its results, actions and red_flags readers); the window is the v1 one (results 30 days back and 28 ahead,
actions 30 back and 60 ahead)."""
from __future__ import annotations

from datetime import timedelta

from ..contracts import Event, SourceRef


def events_of(symbols: list[str], src) -> dict[str, list[Event]]:
    today = src.today
    out: dict[str, list[Event]] = {s: [] for s in symbols}
    syms = set(symbols)
    try:
        for r in src.results(today - timedelta(days=30), today + timedelta(days=28), syms) or []:
            if r.get("symbol") in out:
                kind = "results_filed" if r.get("out") else "results_due"
                url = (r.get("out") or {}).get("url") if isinstance(r.get("out"), dict) else None
                out[r["symbol"]].append(Event(kind=kind, date=str(r.get("date") or "")[:10] or None, text=str(r.get("purpose") or ""),
                                              source=SourceRef(kind="results", ref=str(url or ""))))
    except Exception as e:
        print("theme engine: results not read:", type(e).__name__, str(e)[:100])
    try:
        for a in src.actions(today - timedelta(days=30), today + timedelta(days=60), syms) or []:
            if a.get("symbol") in out:
                out[a["symbol"]].append(Event(kind="action", date=str(a.get("ex_date") or "")[:10] or None,
                                              text=" ".join(x for x in (a.get("label"), a.get("text")) if x), source=SourceRef(kind="corp_actions")))
    except Exception as e:
        print("theme engine: corporate actions not read:", type(e).__name__, str(e)[:100])
    try:
        for f in src.red_flags(sorted(syms), today - timedelta(days=365), today) or []:
            if f.get("symbol") in out:
                out[f["symbol"]].append(Event(kind="red_flag", date=str(f.get("date") or "")[:10] or None, text=str(f.get("title") or f.get("text") or ""),
                                              source=SourceRef(kind="red_flags", ref=str(f.get("url") or ""))))
    except Exception as e:
        print("theme engine: red flags not read:", type(e).__name__, str(e)[:100])
    for s in out:
        out[s].sort(key=lambda e: (e.date or "", e.kind))
    return out
