"""Release 227: the filed lines of a theme's own members, read in the background so its measures rest on all of them (nothing always-on, no AI, no
new source).

The analyst's review of 24 Dec 2026 (F27): "Median gross margin 67.7%" of the US Semiconductors theme rested on 5 of 79 companies, though most of
them file cost of sales every quarter. The lines a member's gross margin, days sales and net debt are worked out from ("company:filed":
company_engine/figures/us_lines and results_xbrl) were read only when somebody opened that company's own deck. Now an engine build of a theme
someone opened notes its counted members (`note_theme`, serve.note_opened), and the theme re-check job's idle turn (leader only, inside the memory
guard's turn) reads a few companies a turn (`tick`): the SEC's company facts for a US company, the exchange's results filings in XBRL for an Indian
one, the same reads their decks make. At most PER_DAY a day, each company once an EVERY_DAYS, the largest of every theme first. The theme's next
build takes them (figures/readers.filed_reader). Two settings rows: the list, and what was looked at. Nothing raises."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

WANT_KEY = "themes:filed_want"          # {"US:NVDA": [rank in its theme by revenue, day noted]}
STATE_KEY = "themes:filed_looked"       # {"day": {day: reads}, "looked": {"US:NVDA": when}}
PER_DAY = 160
PER_TURN = 6                            # companies one idle turn reads (Release 228: one a turn was four an hour, two days for one large theme)...
TURN_SECONDS = 20.0                     # ...within this long: the turn is the memory guard's
PER_THEME = 100
EVERY_DAYS = 30
WANT_DAYS = 60                          # a company no opened theme has noted for this long leaves the list
WANT_MAX = 1500


def _db():
    from ... import db
    return db


def _load(key: str) -> dict:
    try:
        v = json.loads(_db().get_setting(key) or "{}")
    except (ValueError, TypeError):
        v = None
    return v if isinstance(v, dict) else {}


def _save(key: str, v: dict) -> None:
    _db().set_setting(key, json.dumps(v, separators=(",", ":")))


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def reads_family(region: str, family: str) -> bool:
    """Whether a measure of the family is worked out from a company's filed lines (company_engine/figures/worked)."""
    from ...company_engine.figures import worked as W
    if not family:
        return False
    if region == "US":
        return True                     # every US family's own measures come from them (theme_engine/lens/us.json, `calc`)
    return family in W.ONE or family in W.AVERAGED or family in W.NET_DEBT


def note_theme(region: str, built, now: datetime | None = None) -> int:
    """The counted members of an opened theme's build onto the list, the largest by revenue first; how many. Written only when it changes."""
    if region not in ("IN", "US"):
        return 0
    from ..lens import library
    mem, figures = built.membership, built.figures
    fam_of = {}
    for x in mem.layers:
        try:
            fam_of[x.id] = library.family_for(x, mem.name)[0] or x.family
        except Exception:
            fam_of[x.id] = x.family
    rows = []
    for d in mem.decisions:
        if d.role not in ("core", "conglomerate_segment") or d.symbol not in figures or not reads_family(region, str(fam_of.get(d.layer_id or "") or "")):
            continue
        rv = figures[d.symbol].figures.get("revenue")
        rows.append((-(float(rv.value) if rv is not None and isinstance(rv.value, (int, float)) else 0.0), d.symbol))
    rows = sorted(set(rows))[:PER_THEME]
    if not rows:
        return 0
    day = _now(now).date()
    want = _load(WANT_KEY)
    before = dict(want)
    for rank, (_rev, sym) in enumerate(rows):
        old = want.get(f"{region}:{sym}")
        want[f"{region}:{sym}"] = [min(rank, old[0]) if old and old[1] == day.isoformat() else rank, day.isoformat()]
    cut = (day - timedelta(days=WANT_DAYS)).isoformat()
    want = dict(sorted(((k, v) for k, v in want.items() if v[1] >= cut), key=lambda kv: (kv[1][0], kv[0]))[:WANT_MAX])
    if want != before:
        _save(WANT_KEY, want)
    return len(rows)


def _looked(at: str | None, now: datetime) -> bool:
    try:
        return bool(at) and now - datetime.fromisoformat(at) < timedelta(days=EVERY_DAYS)
    except ValueError:
        return False


def _read(region: str, sym: str, now: datetime) -> dict | str:
    """One company's lines read now; "current" when its own deck read them lately. Raises when the source can't be reached."""
    from ...company_engine.figures import results_xbrl, us_lines
    if region == "US":
        return us_lines.refresh(sym, now=now) if us_lines.due(sym, now) else "current"
    return results_xbrl.refresh(region, sym, now=now)


def due(now: datetime | None = None) -> bool:
    now = _now(now)
    st = _load(STATE_KEY)
    if int((st.get("day") or {}).get(now.date().isoformat(), 0)) >= PER_DAY:
        return False
    looked = st.get("looked") or {}
    return any(not _looked(looked.get(k), now) for k in _load(WANT_KEY))


def tick(now: datetime | None = None, read=None, clock=time.monotonic) -> dict:
    """One idle turn's work: up to PER_TURN companies within TURN_SECONDS: {"US:NVDA": what was read, ...} or {}. A company whose source fails is looked at again after EVERY_DAYS like the
    rest (its own deck still reads it at once), so a filer the source keeps refusing can't hold the list."""
    now = _now(now)
    try:
        st = _load(STATE_KEY)
        day = now.date().isoformat()
        used = int((st.get("day") or {}).get(day, 0))
        want, looked = _load(WANT_KEY), dict(st.get("looked") or {})
        todo = [k for k, _v in sorted(want.items(), key=lambda kv: (kv[1][0], kv[0])) if not _looked(looked.get(k), now)]
        done, began = {}, clock()
        for label in todo[:PER_TURN]:
            if used >= PER_DAY or (done and clock() - began > TURN_SECONDS):
                break
            region, sym = label.split(":", 1)
            try:
                got = (read or _read)(region, sym, now)
            except Exception as e:
                got = f"not read: {type(e).__name__}: {str(e)[:80]}"
            done[label] = got
            used += got != "current"
            looked[label] = now.isoformat(timespec="minutes")
        if done:
            cut = (now - timedelta(days=EVERY_DAYS)).isoformat(timespec="minutes")
            _save(STATE_KEY, {"day": {day: used}, "looked": {k: v for k, v in looked.items() if v >= cut}})
        return done
    except Exception as e:
        print("theme members' filed lines: not done:", type(e).__name__, str(e)[:100])
        return {}
