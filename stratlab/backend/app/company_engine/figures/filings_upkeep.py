"""B: the company decks' filings read in an idle turn (company plan 9.3, 10, phase 3: "per-company XBRL read in idle batches"; nothing
always-on, no new source).

Called by the theme re-check job's idle turn (intel/theme_recheck.Job.tick, leader only, inside the memory guard's turn, after the kept
pieces' upkeep), `tick` reads one company's filings a turn, at most FILINGS_PER_DAY companies a day, India only:
- the company: one whose long piece is kept (its deck can be built: it was opened within keep.SWEEP_DAYS, or is in the NIFTY 500), newest
  opened first, whose filings were not looked at within EVERY_DAYS, or were left part-read in its last turn;
- its shareholding filings (shareholders.py): marked opened (`mark_deck`: its 8 latest quarters are kept), then filled to 8 quarters with
  the promoter pledge parsed (`deck_backfill`: the exchange's list of its filings, then at most shareholders.DECK_READS documents);
- its results filings in XBRL with their related-party lines and the auditor's opinion (figures/results_xbrl.refresh: the list, then at
  most results_xbrl.DOCS_PER_TURN documents);
- one of its rating letters whose summary names no action (figures/ratings.read_letters: a quote-checked AI read, at most
  ratings.AI_PER_DAY a day across the app, counted as the company's deck reads).
Each read goes through the exchange client the app already holds (its rate limit and circuits), each document inside the memory guard's
turn. State is one settings row (STATE_KEY): the day's count, when each company was last looked at, and the ones left part-read. Nothing
raises."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from . import keep

STATE_KEY = "company:filings_upkeep"
FILINGS_PER_DAY = 30
EVERY_DAYS = 7                      # a new quarter's filing is read within a week of the company's last look
LEFT_AGAIN = timedelta(hours=2)     # a company left part-read is taken up again after this (one the exchange keeps turning away can't
                                    # take every turn of the day)
LOOKED_MAX = 1500
SCAN = 300                          # long pieces looked at a turn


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


def _recent(at: str | None, now: datetime, within: timedelta = timedelta(days=EVERY_DAYS)) -> bool:
    try:
        return bool(at) and now - datetime.fromisoformat(at) < within
    except ValueError:
        return False


def candidate(now: datetime, st: dict, entries: list[dict] | None = None) -> str | None:
    """The first Indian company ("IN:TCS") with a kept long piece whose filings are due (see the module's note), newest opened first."""
    if entries is None:
        from ... import computed
        entries = list((computed.index(keep.KIND).get("entries") or {}).values())
    es = sorted(entries, key=lambda e: -max(float(e.get("at") or 0), float(e.get("last") or 0)))[:SCAN]
    looked, left = st.get("looked") or {}, set(st.get("left") or [])
    for e in es:
        label = str(e.get("label") or "")
        if not label.startswith("IN:") or len(label) <= 3:
            continue
        if not _recent(looked.get(label), now, LEFT_AGAIN if label in left else timedelta(days=EVERY_DAYS)):
            return label
    return None


def fill(region: str, sym: str, nse=None, now: datetime | None = None) -> dict:
    """One company's filings for its deck: {"shp": ..., "results": ..., "left": bool}. Never raises."""
    from ... import shareholders
    from . import results_xbrl
    out: dict = {"left": False}
    if region == "US":                          # depth210: the SEC's company facts, the lines its industry's measures are worked out from
        from . import us_lines
        try:
            out["results"] = us_lines.refresh(sym, now=now)
        except Exception as e:
            out["results"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
        from . import upkeep                    # R211: and its closes and the S&P 500's, for the multiple over time and the results days
        try:
            out["closes"] = upkeep.fill_now(region, sym, now=now)
        except Exception as e:
            out["closes"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
        from . import us_owners                 # us211: its owners and its insiders' transactions, the SEC's schedules, forms and proxy
        try:
            out["owners"] = us_owners.refresh(sym, now=now) if us_owners.due(sym, now) else "current"
        except Exception as e:
            out["owners"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
        return out
    from . import upkeep                        # rel247: its closes and its index's here too: only a US company's were read on a click, so an Indian
    try:                                        # company's deck had no price line until an idle turn reached it
        out["closes"] = upkeep.fill_now(region, sym, now=now)
    except Exception as e:                      # prices that couldn't be read never stop the filings
        out["closes"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
    try:
        shareholders.mark_deck(sym)
        got = shareholders.deck_backfill(sym, nse)
        out["shp"], out["left"] = got, bool(got.get("left"))
    except Exception as e:
        out["shp"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
    try:
        got = results_xbrl.refresh(region, sym, nse, now=now)
        out["results"], out["left"] = got, out["left"] or bool(got.get("left"))
    except Exception as e:
        out["results"] = f"not read: {type(e).__name__}: {str(e)[:80]}"
    from . import ratings                    # follow-up: one rating letter whose summary names no action (AI, quote-checked, capped)
    got = ratings.read_letters(region, sym, limit=1, now=now, spend=ratings.deck_spend)
    if got.get("read") or got.get("why"):
        out["ratings"] = got
    return out


def due(now: datetime | None = None) -> bool:
    now = _now(now)
    return int((_load().get("day") or {}).get(now.date().isoformat(), 0)) < FILINGS_PER_DAY


def tick(now: datetime | None = None, nse=None, entries: list[dict] | None = None, fill_fn=None) -> dict:
    """One idle turn's work: {"filings": "IN:TCS", "shp": ..., "results": ...} or {}."""
    now = _now(now)
    try:
        st = _load()
        day = now.date().isoformat()
        used = int((st.get("day") or {}).get(day, 0))
        if used >= FILINGS_PER_DAY:
            return {}
        label = candidate(now, st, entries)
        if not label:
            return {}
        region, sym = label.split(":", 1)
        got = (fill_fn or fill)(region, sym, nse, now)
        looked = dict(st.get("looked") or {})
        looked[label] = now.isoformat(timespec="minutes")
        st["looked"] = dict(sorted(looked.items(), key=lambda kv: kv[1])[-LOOKED_MAX:])
        st["left"] = ([x for x in st.get("left") or [] if x != label] + ([label] if got.get("left") else []))[-LOOKED_MAX:]
        st["day"] = {day: used + 1}
        _save(st)
        return {"filings": label, **{k: v for k, v in got.items() if k != "left"}}
    except Exception as e:
        print("company filings upkeep: not done:", type(e).__name__, str(e)[:100])
        return {}
