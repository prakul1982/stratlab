"""The paper trading page's picture: every session of a person's, running or stopped, as one row with its value at each day's close, and what the same money
simply held in the share would be worth (page 62).

Nothing here reads a price source. A session's values are the ones it keeps itself (risk.day_values); the share's closes are the session's own candles, and
where those begin after the session did, the closes the daily run stored for every share (closes.series). A session with no one share to hold (a group, an
options structure) or whose share has no close from its first day has no holding line; one is never made up."""
from __future__ import annotations

from . import closes, risk
from .intel.net import TTLCache

RECENT = 160                          # points of the newest candles kept for a session of a day or two
HOLD_DAYS = 470                       # as many closes as the daily run stores
_stopped = TTLCache(max_items=300, max_bytes=6 * 1024 * 1024)          # (session, when it stopped) -> its row: nothing about a stopped session changes
STOPPED_FOR = 6 * 3600


def thinned(points: list[dict], most: int = RECENT) -> list[list]:
    """A line of [time, value] with at most `most` points, its first and last always in it."""
    pts = [[str(p["t"]), round(float(p["eq"]), 2)] for p in points or [] if p.get("t") and p.get("eq") is not None]
    if len(pts) <= most:
        return pts
    step = (len(pts) - 1) / (most - 1)
    return [pts[round(i * step)] for i in range(most)]


def day_closes(bars: list[dict] | None) -> dict[str, float]:
    """The last close of each day in a session's candles."""
    out: dict[str, float] = {}
    for b in bars or []:
        if b.get("t") and b.get("c"):
            out[str(b["t"])[:10]] = float(b["c"])
    return out


def held(snap: dict, bars: list[dict] | None, through: str) -> list[list]:
    """[[day, close]] of the session's own share from the day the session started (the close of that day, or the last one before it), oldest first. Empty when
    the session trades no one share, or no close of that first day is held."""
    inst = snap.get("instrument") or {}
    if snap.get("kind") in ("group", "options") or not inst.get("symbol") or inst.get("strike") or inst.get("expiry"):
        return []
    start = str(snap.get("started_at") or "")[:10]
    end = min(through, str(snap.get("stopped_at") or through)[:10])
    got = day_closes(bars)
    if not got or min(got) > start:
        region = {"IN": "IN", "US": "US"}.get(inst.get("market") or "IN")
        if region and inst.get("type") not in ("INDEX", "ETF"):
            got = {**dict(closes.series(region, inst["symbol"], end, HOLD_DAYS)), **got}
    days = sorted(d for d in got if d <= end)
    before = [d for d in days if d <= start]
    if not before:
        return []
    return [[start if d == before[-1] else d, round(got[d], 4)] for d in days if d >= before[-1]]


def row(snap: dict, bars: list[dict] | None, today: str) -> dict:
    a, inst, s = snap.get("account") or {}, snap.get("instrument") or {}, snap.get("strategy") or {}
    cap = float(a.get("capital") or 0)
    eq = float(a["equity"]) if a.get("equity") is not None else cap
    return {"id": snap["id"], "name": snap.get("name"), "kind": snap.get("kind") or "single", "status": snap.get("status"), "currency": risk.currency_of(snap),
            "market": inst.get("market") or "IN", "symbol": inst.get("symbol"), "tf": s.get("tf"), "started_at": snap.get("started_at"),
            "stopped_at": snap.get("stopped_at"), "stop_reason": snap.get("stop_reason"), "capital": cap, "equity": round(eq, 2), "pnl": round(eq - cap, 2),
            "open_value": round(risk.open_value(snap), 2), "qty": a.get("qty") or 0, "side": a.get("side"), "entry": a.get("entry"), "price": snap.get("last_price"),
            "stop": a.get("stop"), "target": a.get("target"), "open": a.get("open") if snap.get("kind") == "group" else None,
            "holding": bool(a.get("qty") or a.get("open") or (snap.get("position") if snap.get("kind") == "options" else None)),
            "since": snap.get("entered") if a.get("qty") else None,
            "unrealised": round(float(a.get("unrealised") or 0), 2), "realised": round(float(a.get("realised") or 0), 2),
            "trades": a.get("trades") or 0, "wins": a.get("wins") or 0, "charges": snap.get("charges"),
            "days": risk.day_values(snap, today), "recent": thinned(snap.get("equity_curve") or []), "hold": held(snap, bars, today)}


def rows(live: list[tuple[dict, list | None]], ids: list[tuple[str, str | None]], read, snapshot, today: str) -> list[dict]:
    """A row for each running session given with its candles, and for each stopped one named in `ids` ([(id, when it stopped)]): read in one go
    (`read(ids)` gives the stored sessions), and kept, since nothing about them changes."""
    out = []
    for snap, bars in live:
        try:
            out.append(row(snap, bars, today))
        except Exception as e:                       # one session that can't be drawn leaves the others
            print("paper picture:", snap.get("id"), str(e)[:160])
    kept = {k: _stopped.get(k) for k in ids}
    missing = [k[0] for k, v in kept.items() if v is None]
    if missing:
        when = dict(ids)
        for r in read(missing):
            try:
                snap = snapshot(r)
                got = row({**snap, "stopped_at": r.get("stopped_at")}, snap.get("bars"), str(r.get("stopped_at") or today)[:10])
            except Exception as e:
                print("paper picture:", r.get("id"), str(e)[:160])
                continue
            kept[(r["id"], when.get(r["id"]))] = got
            _stopped.set((r["id"], when.get(r["id"])), got, STOPPED_FOR)
    return out + [kept[k] for k in ids if kept.get(k)]
