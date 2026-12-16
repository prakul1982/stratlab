"""B: the company decks' kept pieces looked after in an idle turn (company plan 3.4 and 10: "a weekly idle sweep removes the rest";
nothing always-on).

Called by the theme re-check job's idle turn (intel/theme_recheck.Job.tick, leader only, inside the memory guard's turn, as kpi_collect is),
`tick` does at most one of these a turn:
1. the weekly sweep (every SWEEP_EVERY_DAYS): the long pieces (keep.sweep) and the kept trades, filings and closes (figures/kept.py) of
   companies neither written nor read for keep.SWEEP_DAYS, outside the NIFTY 500, are removed;
2. one company's month-end closes (at most CLOSES_PER_DAY a day; the market's index, company_deck.INDEX, first, once every REFILL_DAYS
   for each market a kept company is in): a company whose long piece is kept (its deck can be built) and whose
   kept closes cover fewer than WANT_MONTHS, or were last filled more than REFILL_DAYS ago, has its daily closes read once (the read the
   company page's own chart makes, research_hub.chart, its longest range) and only their month ends kept (kept.keep_closes).
State is one settings row (STATE_KEY): when the sweep last ran, the day's fills and when each company was last filled. Nothing raises."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from . import keep, kept

STATE_KEY = "company:upkeep"
SWEEP_EVERY_DAYS = 7
CLOSES_PER_DAY = 20
WANT_MONTHS = 60                    # five years of month ends: the band's least (model/valuation.BAND_MIN_MONTHS is 36)
REFILL_DAYS = 30
FILLED_MAX = 600
SCAN = 200                          # long pieces looked at a turn for one that needs its closes


def _db():
    from ... import db
    return db


def _load() -> dict:
    try:
        v = json.loads(_db().get_setting(STATE_KEY) or "null")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, dict) else {}


def _save(st: dict) -> None:
    _db().set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def sweep_due(st: dict, now: datetime) -> bool:
    at = st.get("swept_at")
    try:
        return not at or now - datetime.fromisoformat(at) >= timedelta(days=SWEEP_EVERY_DAYS)
    except ValueError:
        return True


def nifty500() -> set[str]:
    try:
        from ... import breadth
        return {f"IN:{s}" for s in breadth.members("nifty500") or []}
    except Exception as e:
        print("company upkeep: NIFTY 500 not read:", type(e).__name__, str(e)[:100])
        return set()


def sweep(now: datetime | None = None, keep_set: set[str] | None = None) -> int:
    """Remove the kept pieces of companies not opened for keep.SWEEP_DAYS outside `keep_set`; how many were removed."""
    from ... import computed
    now = _now(now)
    ks = nifty500() if keep_set is None else keep_set
    gone = keep.sweep(ks, now)
    cut = (now - timedelta(days=keep.SWEEP_DAYS)).timestamp()
    for kind in kept.KINDS:
        for hk, e in list((computed.index(kind).get("entries") or {}).items()):
            if str(e.get("label") or "") in ks:
                continue
            if max(float(e.get("at") or 0), float(e.get("last") or 0)) < cut and computed.remove(kind, hk):
                gone += 1
    return gone


def _recent(filled_at: str | None, now: datetime) -> bool:
    try:
        return bool(filled_at) and now - datetime.fromisoformat(filled_at) < timedelta(days=REFILL_DAYS)
    except ValueError:
        return False


def needs_closes(piece: dict | None, filled_at: str | None, now: datetime) -> bool:
    """A company's closes need filling: never filled, or filled over REFILL_DAYS ago with fewer than WANT_MONTHS month ends kept."""
    if _recent(filled_at, now):
        return False
    return not filled_at or len((piece or {}).get("rows") or []) < WANT_MONTHS


def candidate(now: datetime, st: dict) -> str | None:
    """The first company ("IN:TCS") with a kept long piece whose closes need filling, newest opened first; companies filled within
    REFILL_DAYS are passed over without a store read, so a turn reads at most one kept piece a company it has not filled lately."""
    from ... import computed
    es = sorted((computed.index(keep.KIND).get("entries") or {}).values(),
                key=lambda e: -max(float(e.get("at") or 0), float(e.get("last") or 0)))[:SCAN]
    filled = st.get("filled") or {}
    from ... import company_deck
    for region in sorted({str(e.get("label") or "").split(":", 1)[0] for e in es if ":" in str(e.get("label") or "")}):
        code = company_deck.INDEX.get(region, ("", ""))[0]
        # the market's index first: every deck's price line is set against it
        if code and not _recent(filled.get(f"{region}:{code}"), now):
            return f"{region}:{code}"
    for e in es:
        label = str(e.get("label") or "")
        if ":" not in label or _recent(filled.get(label), now):
            continue
        region, sym = label.split(":", 1)
        if needs_closes(kept.stored(kept.CLOSES_KIND, region, sym), filled.get(label), now):
            return label
    return None


def fill(region: str, sym: str, chart=None, now: datetime | None = None) -> dict | None:
    """Read one company's daily closes once (its longest chart range) and keep their month ends."""
    try:
        if chart is None:
            from ... import main
            chart = main.research_hub.chart
        got = chart(region, sym, "max", "1d")
        bars = (got or {}).get("candles") if isinstance(got, dict) else None
        return kept.keep_closes(region, sym, bars, (got or {}).get("source") or "the price chart's daily candles", now)
    except Exception as e:
        print("company upkeep: closes not read:", region, sym, type(e).__name__, str(e)[:100])
        return None


def due(now: datetime | None = None) -> bool:
    now = _now(now)
    st = _load()
    if sweep_due(st, now):
        return True
    return int((st.get("day") or {}).get(now.date().isoformat(), 0)) < CLOSES_PER_DAY


def tick(now: datetime | None = None, chart=None, keep_set: set[str] | None = None) -> dict:
    """One idle turn's work (see the module's note): {"swept": n} or {"filled": "IN:TCS"} or {}."""
    now = _now(now)
    st = _load()
    try:
        if sweep_due(st, now):
            n = sweep(now, keep_set)
            st["swept_at"] = now.isoformat(timespec="minutes")
            _save(st)
            return {"swept": n}
        day = now.date().isoformat()
        used = int((st.get("day") or {}).get(day, 0))
        if used >= CLOSES_PER_DAY:
            return {}
        label = candidate(now, st)
        if not label:
            return {}
        region, sym = label.split(":", 1)
        fill(region, sym, chart, now)
        filled = dict(st.get("filled") or {})
        filled[label] = now.isoformat(timespec="minutes")
        st["filled"] = dict(sorted(filled.items(), key=lambda kv: kv[1])[-FILLED_MAX:])
        st["day"] = {day: used + 1}
        _save(st)
        return {"filled": label}
    except Exception as e:
        print("company upkeep: not done:", type(e).__name__, str(e)[:100])
        return {}
