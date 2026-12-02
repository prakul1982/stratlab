"""Fill the site with AI (fill107, owner 2 Dec: each Claude key's credit is a grant that renews monthly and lapses unused, "use whatever is left"): a one-time run the owner
starts in Admin -> System -> AI that spends what is left of the Claude keys' credit on content the live product shows.

What it does, in this order:
1. Company AI reads: the most-visited companies (the stored reads' own hit counts), then the largest by market value, India and the US
   mixed, up to READS companies. Each one is the read a visitor would get, written by the same function (intel/routes.write_company_read:
   the same prompt, facts-only rules, the stored-figures check) and kept in the same shared store. A company whose read was written within
   STALE_DAYS is skipped.
2. Theme intros: every stored theme whose intro is missing or was written from another map (theme_intro.py).
3. Weekly theme article drafts: up to DRAFTS themes (the largest public ones), stored hidden for the owner (theme_drafts.py).

How it spends: every request goes through the app's own AI client (ai_providers.complete), asked of Claude alone (ai_providers.only), with
the keys in their routing order (the key whose credit renews first, first: ai_spend.first_slot). Each key keeps RESERVE_USD of its credit
(the Console's credit left, entered by the owner, less this app's spend since; else its monthly limit) for people's own requests
(ai_spend.holding_back), so the run stops when both keys are down to that. The run's cap is the total of what the keys may spend less
their reserves; the owner may give a smaller one. Its cost is what the app's meters price each reply at (tokens x the model's price):
an estimate; the Anthropic Console has the real balance.

When the credit runs out: a request answered with used-up credit or a billing problem is the client's to handle (the key is marked spent,
the other key answers); when no key can answer, the run stops cleanly and says why, and Claude is paused for the app's normal routing,
which goes on with the free providers (ai_rank pauses a provider that answers "credit"). Rate limits and overloads (429, 529) are waited
out politely, a few times per item.

Not always on: a background thread while it runs, WORKERS requests at a time, its progress kept in app_settings ("ai:fill:run"). A restart
stops it; Start again carries on (what is done is skipped: fresh reads, intros of the same map, drafts of this week). The auto-run (off by
default) is started by the existing daily job (main.holiday_pass) AUTO_DAYS days before each renewal of a key's credit (before the month's end
when no renewal is entered)."""
from __future__ import annotations

import contextvars
import json
import re
import threading
import time

from . import ai_spend

RUN_ROW = "ai:fill:run"
AUTO_ROW = "ai:fill:auto"
PARTS = ("reads", "intros", "drafts")
PART_LABEL = {"reads": "Company AI reads", "intros": "Theme intros", "drafts": "Weekly theme drafts"}
READS = 500
READS_MAX = 3000
DRAFTS = 8
WORKERS = 2
RESERVE_USD = 3.0              # per key, kept for people's own requests
LAST_USD = 0.25                # with less than this to spend (beyond the reserves) the run stops: about the dearest one request can be
STALE_DAYS = 30                # a company read older than this is written again
INR_PER_USD = 88.0             # only to put India's market values (crore) beside the US's ($ million) in one order
AUTO_DAYS = 2
BACKOFF = (15, 45, 120)        # seconds waited after a rate limit or an overloaded model, before each retry of an item
GIVE_UP_AFTER = 12             # failures in a row: something is wrong, the run stops
SAVE_EVERY = 5.0

_lock = threading.Lock()
_thread: threading.Thread | None = None
_stop = threading.Event()
_state: dict = {}
_saved = [0.0]

# what a failure said: credit gone or a billing problem (the run stops), the month's or the credit's limit reached (stops too), a rate limit
# or an overloaded model (waited out)
_BILLING = re.compile(r"credit balance|insufficient (credit|balance|funds)|out of credits|billing|payment|credit is (used up|spent)|"
                      r"credit for this month is spent|usage limits?\b", re.I)
_LIMIT = re.compile(r"budget \(\$[\d.]+\) is used up|could pass what is left|past the first claude key|isn't set; the free models|"
                    r"credit kept back", re.I)
_BUSY = re.compile(r"rate limit|429|529|overloaded|busy|waiting \d+|cooling|server error 5\d\d|timed out|high demand", re.I)


def _store():
    return ai_spend._store()


def _now() -> float:
    return time.time()


# ---------- state ----------
def _blank() -> dict:
    return {"state": "idle", "started_at": None, "ended_at": None, "by": None, "auto": False, "cap_usd": None, "reads_target": READS,
            "parts": {p: {"queued": 0, "done": 0, "written": 0, "skipped": 0, "failed": 0, "usd": 0.0, "input": 0, "output": 0,
                          "requests": 0} for p in PARTS},
            "part": None, "usd": 0.0, "input": 0, "output": 0, "requests": 0, "last_error": None, "stop_reason": None, "samples": []}


def _load() -> dict:
    try:
        raw = _store().get(RUN_ROW)
        got = json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        got = None
    return got if isinstance(got, dict) and isinstance(got.get("parts"), dict) else _blank()


def _save(force: bool = False):
    if not force and _now() - _saved[0] < SAVE_EVERY:
        return
    _saved[0] = _now()
    with _lock:
        snap = json.dumps(_state, default=str)
    try:
        _store().set(RUN_ROW, snap)
    except Exception:  # noqa: BLE001
        pass


def running() -> bool:
    return _thread is not None and _thread.is_alive()


def auto_settings() -> dict:
    try:
        raw = _store().get(AUTO_ROW)
        got = json.loads(raw) if raw else {}
    except Exception:  # noqa: BLE001
        got = {}
    got = got if isinstance(got, dict) else {}
    return {"on": bool(got.get("on")), "days": int(got.get("days") or AUTO_DAYS), "ran": got.get("ran") or {}}


def set_auto(on: bool, days: int | None = None) -> dict:
    cur = auto_settings()
    cur.update(on=bool(on), days=max(1, min(14, int(days or cur["days"] or AUTO_DAYS))))
    try:
        _store().set(AUTO_ROW, json.dumps(cur))
    except Exception:  # noqa: BLE001
        pass
    return cur


# ---------- money ----------
def room() -> dict:
    """What each key may still spend, RESERVE_USD short, and the total: the run's default cap."""
    per = {}
    for slot in (1, 2):
        per[slot] = ai_spend.room_usd(slot, RESERVE_USD)
    known = all(v is not None for v in per.values())
    return {"keys": per, "total": round(sum(v for v in per.values() if v), 2) if known else None}


def claude_ready() -> str | None:
    """Why the run can't start now (None when it can)."""
    from .ai_catalog import configured
    from . import ai_rank as R
    if not configured("anthropic") and not ai_spend.key2():
        return "No Claude key is set (ANTHROPIC_API_KEY or ANTHROPIC_API_KEY_2)."
    models = ai_spend.claude_models("research")
    if not models:
        return "Claude can't be asked now: both keys are past their limit or their credit is used up."
    now = _now()
    if all(R.ready("anthropic", m, now) > 0 for m in models):
        st = R.status("anthropic")
        return f"Claude is paused right now ({st.cool_reason or st.last_error or 'rate limited'}); try again later."
    return None


# ---------- the work lists ----------
def ranked_companies(n: int) -> list[tuple[str, str]]:
    """(region, symbol), most visited first (the stored company reads' hit counts), then the largest by market value, India and the US
    mixed (India's crore put in dollars at INR_PER_USD for the order only)."""
    from . import computed, stock_pages
    hits: dict = {}
    try:
        for e in (computed.index("ai:company").get("entries") or {}).values():
            sym = str(e.get("label") or "").split(" · ")[0].strip()
            if sym and e.get("region") in ("IN", "US"):
                k = (e["region"], sym)
                hits[k] = hits.get(k, 0) + int(e.get("hits") or 0)
    except Exception as ex:  # noqa: BLE001
        print("fill: read hit counts not read:", str(ex)[:100])
    size: dict = {}
    for region in ("IN", "US"):
        try:
            for r in stock_pages._sized(region):
                cap = float(r.get("market_cap") or 0)
                size[(region, r["symbol"])] = cap * 10 / INR_PER_USD if region == "IN" else cap
        except Exception as ex:  # noqa: BLE001
            print("fill: market values not read:", region, str(ex)[:100])
    keys = set(hits) | set(size)
    return sorted(keys, key=lambda k: (-hits.get(k, 0), -size.get(k, 0.0), k))[:n]


def read_fresh(region: str, symbol: str, entries: dict) -> bool:
    """Whether the shared read for this company was written within STALE_DAYS (from the store's index alone)."""
    from . import computed
    from .intel import ai as A
    e = entries.get(computed.hkey(A._key("company", region, symbol, True)))
    return bool(e) and _now() - float(e.get("at") or 0) < STALE_DAYS * 86400


def write_read(region: str, symbol: str) -> str:
    from .intel import routes
    routes.write_company_read(region, symbol)
    return "written"


def theme_entries() -> list[dict]:
    """Every stored theme under today's rules (public and in-app), one per market and name: {region, name, label, slug, hk}."""
    from . import computed, public_themes
    from .intel import theme_base, theme_library
    best: dict = {}
    for hk, e in (computed.index(theme_library.KIND).get("entries") or {}).items():
        m = e.get("meta") or {}
        name = str(m.get("q") or "")
        if m.get("rules") != theme_base.RULES or e.get("region") not in ("IN", "US") or not name:
            continue
        k = (e["region"], name)
        if k not in best or str(e.get("at") or "") > str(best[k]["at"] or ""):
            label = public_themes.public_words(e.get("label") or name, 80) or name
            best[k] = {"region": e["region"], "name": name, "label": label, "hk": hk, "at": e.get("at"),
                       "slug": public_themes.slug(public_themes.short_label(label)) or public_themes.slug(name), "members": m.get("members") or 0}
    return [best[k] for k in sorted(best)]


def write_intro(entry: dict) -> str:
    from . import public_themes, theme_intro
    p = public_themes.payload(entry)
    if not p:
        return "skipped"
    got = theme_intro.write(entry["region"], entry["name"], p)
    if got["result"] == "failed":
        raise ValueError(got["why"])
    return "skipped" if got["result"] == "same" else "written"


def draft_entries() -> list[dict]:
    from . import public_themes
    rows = public_themes.entries()
    return sorted(rows, key=lambda r: (-(r.get("members") or 0), r["region"], r["label"]))


def write_draft(entry: dict) -> str:
    from . import public_themes, theme_drafts
    p = public_themes.payload(entry)
    if not p:
        return "skipped"
    got = theme_drafts.write(entry, p)
    if got["result"] == "failed":
        raise ValueError(got["why"])
    return "skipped" if got["result"] == "same" else "written"


def _queue(part: str) -> list:
    if part == "reads":
        from . import computed
        try:
            entries = computed.index("ai:company").get("entries") or {}
        except Exception:  # noqa: BLE001
            entries = {}
        return [("read", r, s, read_fresh(r, s, entries)) for r, s in ranked_companies(int(_state.get("reads_target") or READS))]
    if part == "intros":
        from . import public_themes, theme_intro
        out = []
        for e in theme_entries():
            try:
                p = public_themes.payload(e)
                out.append(("intro", e, not p or not theme_intro.due(e["region"], e["name"], p)))
            except Exception:  # noqa: BLE001
                out.append(("intro", e, True))
        return out
    if part == "drafts":
        from . import theme_drafts
        out = []
        for e in draft_entries():
            if len([x for x in out if not x[2]]) >= DRAFTS:
                break
            out.append(("draft", e, theme_drafts.exists(theme_drafts.slug_for(e))))
        return out
    return []


def _do(item) -> str:
    kind = item[0]
    if kind == "read":
        return write_read(item[1], item[2])
    if kind == "intro":
        return write_intro(item[1])
    return write_draft(item[1])


def _label(item) -> str:
    return f"{item[1]} {item[2]}" if item[0] == "read" else f"{item[1]['label']} ({item[1]['region']})"


# ---------- the run ----------
def _stop_with(state: str, reason: str):
    with _lock:
        if _state.get("state") == "running":
            _state.update(state=state, stop_reason=reason[:300])
    _stop.set()


def _over(spent_usd: float) -> str | None:
    cap = _state.get("cap_usd")
    if cap is not None and spent_usd >= cap:
        return f"reached the run's cap of ${cap:.2f}"
    left = room()["total"]
    if left is not None and left <= LAST_USD:
        return f"both keys are down to their ${RESERVE_USD:.0f} reserve (or used up)"
    return None


def _failure(e: Exception, t0: float) -> str:
    """"billing", "limit", "busy" or "other" for an item's failure."""
    from . import ai_rank as R
    detail = str(getattr(e, "detail", "") or "") + " " + str(e)
    st = R.status("anthropic")
    if st.last_error_kind == "credit" and (st.last_error_at or 0) >= t0 and _BILLING.search(st.last_error or ""):
        return "billing"
    if _LIMIT.search(detail):
        return "limit"
    if _BILLING.search(detail):
        return "billing"
    if _BUSY.search(detail):
        return "busy"
    return "other"


def _one(part: str, item, spent_now, streak: list):
    p = _state["parts"][part]
    if item[-1]:                                  # already fresh, the same map, or this week's draft is there
        with _lock:
            p["skipped"] += 1
            p["done"] += 1
        return
    for attempt in range(len(BACKOFF) + 1):
        if _stop.is_set():
            return
        why = _over(spent_now())
        if why:
            _stop_with("done", "Stopped: " + why + ".")
            return
        t0 = _now()
        try:
            got = _do(item)
        except Exception as e:  # noqa: BLE001
            kind = _failure(e, t0)
            text = f"{_label(item)}: {str(getattr(e, 'detail', '') or e)[:240]}"
            with _lock:
                _state["last_error"] = {"at": _now(), "text": text, "kind": kind}
            if kind == "billing":
                _stop_with("billing", "Stopped: the Claude API said the credit is used up or there is a billing problem. Claude is "
                           "paused for the app's normal routing, and the free providers answer people's requests.")
                return
            if kind == "limit":
                _stop_with("done", "Stopped: the Claude keys reached their limits (the credit entered or the monthly limit).")
                return
            if kind == "busy" and attempt < len(BACKOFF):
                if _stop.wait(BACKOFF[attempt]):
                    return
                continue
            with _lock:
                p["failed"] += 1
                p["done"] += 1
                streak[0] += 1
            if streak[0] >= GIVE_UP_AFTER:
                _stop_with("error", f"Stopped: {GIVE_UP_AFTER} items in a row failed. Last: {text}")
            _save()
            return
        with _lock:
            streak[0] = 0
            p["written" if got == "written" else "skipped"] += 1
            p["done"] += 1
            if got == "written" and len(_state["samples"]) < 12:
                _state["samples"].append({"part": part, "what": _label(item)})
        _save()
        return


def _sync_money(part: str, meter: dict, before_usd: float):
    with _lock:
        p = _state["parts"][part]
        p.update(usd=round(meter.get("micros", 0) / 1e6, 4), input=meter.get("input", 0), output=meter.get("output", 0),
                 requests=meter.get("requests", 0))
        parts = _state["parts"].values()
        _state.update(usd=round(sum(x["usd"] for x in parts), 4), input=sum(x["input"] for x in parts),
                      output=sum(x["output"] for x in parts), requests=sum(x["requests"] for x in parts))


def _run():
    from . import ai_providers
    streak = [0]
    try:
        for part in PARTS:
            if _stop.is_set():
                break
            with _lock:
                _state["part"] = part
            queue = _queue(part)
            with _lock:
                _state["parts"][part]["queued"] = len(queue)
                before = sum(x["usd"] for k, x in _state["parts"].items() if k != part)
            _save(force=True)
            meter: dict = {}
            it = iter(queue)
            take = threading.Lock()

            def spent_now(meter=meter, before=before) -> float:
                return before + meter.get("micros", 0) / 1e6

            def worker(meter=meter, it=it, take=take, spent_now=spent_now, part=part, before=before):
                # Claude alone, each key RESERVE_USD short of its credit, every reply's cost added to this part's meter
                with ai_providers.only("anthropic"), ai_spend.holding_back(RESERVE_USD), ai_spend.metered(meter):
                    while not _stop.is_set():
                        with take:
                            item = next(it, None)
                        if item is None:
                            return
                        _one(part, item, spent_now, streak)
                        _sync_money(part, meter, before)

            threads = [threading.Thread(target=contextvars.copy_context().run, args=(worker,), daemon=True, name=f"ai-fill-{part}-{i}")
                       for i in range(WORKERS)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            _sync_money(part, meter, before)
            del queue
    except Exception as e:  # noqa: BLE001
        _stop_with("error", f"Stopped on an error: {type(e).__name__}: {str(e)[:200]}")
    finally:
        with _lock:
            if _state.get("state") == "running":
                _state["state"] = "stopped" if _stop.is_set() else "done"
                if not _state.get("stop_reason"):
                    _state["stop_reason"] = "Stopped by the owner." if _stop.is_set() else "Finished: every part's work is done."
            _state["ended_at"] = _now()
            _state["part"] = None
        _save(force=True)


def start(cap_usd: float | None = None, reads: int | None = None, by: str | None = None, auto: bool = False) -> dict:
    """Start the run in the background. Raises ValueError with the reason it can't start."""
    global _thread, _state
    with _lock:
        if running():
            raise ValueError("The run is already going.")
    why = claude_ready()
    if why:
        raise ValueError(why)
    r = room()
    if r["total"] is None:
        raise ValueError("This month's Claude spend can't be read right now, so nothing is spent until it can.")
    if r["total"] <= 0:
        raise ValueError(f"Nothing to spend: each key is down to its ${RESERVE_USD:.0f} reserve or used up.")
    cap = r["total"] if cap_usd is None else max(0.0, min(float(cap_usd), r["total"]))
    if cap <= 0:
        raise ValueError("The cap must be more than $0.")
    st = _blank()
    st.update(state="running", started_at=_now(), by=by, auto=auto, cap_usd=round(cap, 2),
              reads_target=max(0, min(READS_MAX, int(reads if reads is not None else READS))))
    with _lock:
        _state = st
        _stop.clear()
    _save(force=True)
    _thread = threading.Thread(target=_run, daemon=True, name="ai-fill")
    _thread.start()
    return view()


def stop() -> dict:
    if running():
        _stop.set()
        with _lock:
            if not _state.get("stop_reason"):
                _state["stop_reason"] = "Stopped by the owner."
    return view()


def view() -> dict:
    """The run's progress for the Admin panel, with what the keys may spend and the auto-run's setting."""
    global _state
    if not _state:
        _state = _load()
    with _lock:
        out = json.loads(json.dumps(_state, default=str))
    if out.get("state") == "running" and not running():
        out["state"] = "interrupted"            # the server restarted mid-run: Start carries on (what is done is skipped)
        out["stop_reason"] = out.get("stop_reason") or "The server restarted during the run. Press Start to carry on; finished work is skipped."
    r = room()
    auto = auto_settings()
    return {**out, "running": running(), "room": r, "reserve_usd": RESERVE_USD, "default_cap_usd": r["total"],
            "ready": claude_ready(), "auto": {"on": auto["on"], "days": auto["days"], "next": auto_when(auto["days"])},
            "labels": PART_LABEL, "estimate_note": "Spend is an estimate from token counts at each model's price; the Anthropic Console "
            "shows the real balance."}


# ---------- the auto-run ----------
def auto_when(days: int, now: float | None = None) -> dict | None:
    """When the auto-run would start next: `days` before the soonest renewal the owner entered for a key, else before the month's end
    (the monthly limits' reset). {"at", "until", "why"}."""
    now = _now() if now is None else now
    soon = []
    for slot in (1, 2):
        rec = ai_spend.credit_info(slot) or {}
        if rec.get("renews_at") and float(rec["renews_at"]) > now:
            soon.append((float(rec["renews_at"]), f"key {slot}'s credit renews"))
    if soon:
        at, why = min(soon)
    else:
        at, why = ai_spend.month_end(now), "the monthly limits reset"
    return {"at": at - days * 86400, "until": at, "why": why}


def auto_tick(now: float | None = None) -> bool:
    """Called once a day by the existing daily job: start the run when the auto-run is on and its day has come (once per renewal, every
    cycle: the leftover credit is used before it lapses)."""
    now = _now() if now is None else now
    a = auto_settings()
    if not a["on"] or running():
        return False
    w = auto_when(a["days"], now)
    if not w or not (w["at"] <= now < w["until"]):
        return False
    mark = str(int(w["until"]))
    if a["ran"].get(mark):
        return False
    try:
        start(by="auto", auto=True)
    except ValueError as e:
        print("fill: the auto-run didn't start:", str(e)[:160])
        return False
    a["ran"] = {**{k: v for k, v in a["ran"].items() if float(k) > now - 90 * 86400}, mark: now}
    try:
        _store().set(AUTO_ROW, json.dumps(a))
    except Exception:  # noqa: BLE001
        pass
    return True
