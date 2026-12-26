"""A brief as pictures (Release 241, picture 55). One list of parts, drawn twice from the same words and figures: by the Briefs page and by the email
(the owner: "I hope they go same as they are shown to emails also"). The page draws them with its own shapes, the email with table cells and colours, as a
mail client runs no script and blocks images; neither works a figure out for itself.

`gather` reads what an issue's own sections don't hold when the issue is built (how many of the market's companies rose, the industries, the companies whose
value moved most, a year's range for each index, the last months of a stock newly in Stage 2, the dates ahead) and it is stored with the issue as `pics`:
the page opened next month shows what the email said that evening. Everything is read from what the app already keeps; no price source is asked. A part
whose figures aren't held is left out, never guessed.

`of(issue)` gives the parts in the order both draw them. Facts only."""
import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .. import email_kit as kit

BEST, WORST, MOVED = 6, 8, 6          # industries at each end, and companies on each side, as approved
MIN_INDUSTRY = 5                      # an industry with fewer companies than this in the group isn't an industry's move
SPARK_DAYS, SPARK_POINTS = 126, 40    # about six months of closes, as few points as still draw its shape
AHEAD_DAYS, AHEAD_MAX = 7, 6
GROUP = {"IN": "nifty500", "US": "sp500"}
_TZ = {"IN": ZoneInfo("Asia/Kolkata"), "US": ZoneInfo("America/New_York")}
# the market calendar's kinds a brief for this market lists
_KINDS = {"IN": {"rbi", "india", "budget", "index", "expiry", "holiday"}, "US": {"us", "holiday"}}


def _safe(fn, default=None, what: str = "part"):
    try:
        return fn()
    except Exception as e:                       # a part that can't be read is left out of the brief, and the log says which
        print("brief pictures:", what, type(e).__name__, str(e)[:120])
        return default


# ---------- gathered when the issue is built ----------
def changes(region: str, day: date, weekly: bool, since: date) -> tuple[dict[str, float], list[dict]]:
    """({symbol: its change in percent on the day, or over the week}, the group's tiles). Only of `day` itself: rows of another day, or prices read before
    the closing bell, give nothing (a brief never dresses an older day's figures as this one's)."""
    from .. import closes, heatmap
    v = heatmap.view(region, GROUP[region])
    tiles = v.get("tiles") or []
    if weekly:
        from .content import previous_trading_day
        last = previous_trading_day(region, day + timedelta(days=1)).isoformat()
        got = closes.moves(region, since.isoformat(), last)
        if got["to"] != last:
            return {}, []
        return {t["s"]: got["stocks"][t["s"]] for t in tiles if t["s"] in got["stocks"]}, tiles
    live = v.get("live") or {}
    of_day = live.get("day") == day.isoformat() and live.get("close") if live else v.get("as_of") == day.isoformat() and not v.get("unsettled")
    if not of_day:
        return {}, []
    return {t["s"]: t["r"][0] for t in tiles if t["r"][0] is not None}, tiles


def market(region: str, day: date, weekly: bool, since: date) -> dict | None:
    """How the market's companies did: how many rose and fell, each industry's move weighted by market value, and the companies whose own market value
    changed most. A company's value now is its shares (its stored value over its stored price) at the brief's price."""
    from .. import breadth, screens
    from ..intel.mood import short_name
    by, tiles = changes(region, day, weekly, since)
    if len(by) < breadth.MIN_MEMBERS:
        return None
    facts = {r["symbol"]: r for r in screens.load_index(region).get("rows") or []}
    g = breadth.GROUPS[GROUP[region]]
    out = {"group": g["name"], "of": len(by), "up": sum(1 for c in by.values() if c > 0), "down": sum(1 for c in by.values() if c < 0),
           "same": sum(1 for c in by.values() if c == 0)}
    moved, sums = [], {}
    for t in tiles:
        c, f = by.get(t["s"]), facts.get(t["s"]) or {}
        cap, price = f.get("market_cap"), f.get("price")
        if c is None or not cap or not price or not t.get("px") or c <= -100:
            continue
        before = cap / price * t["px"] / (1 + c / 100)
        gain = before * c / 100
        moved.append([t["s"], short_name(t["n"], region == "US"), round(gain, 2), round(c, 2)])
        if t.get("sec"):
            s = sums.setdefault(t["sec"], [0.0, 0.0, 0])
            s[0] += before
            s[1] += gain
            s[2] += 1
    out["industries"] = sorted(([n, round(gain / before * 100, 2), k] for n, (before, gain, k) in sums.items() if k >= MIN_INDUSTRY and before > 0),
                               key=lambda r: (-r[1], r[0]))
    moved.sort(key=lambda r: (r[2], r[0]))
    out["movers"] = [r for r in moved[:MOVED] if r[2] < 0] + [r for r in reversed(moved[-MOVED:]) if r[2] > 0]
    if not weekly:
        from .content import previous_trading_day
        was = _safe(lambda: breadth.load_hist(GROUP[region]).get(previous_trading_day(region, day).isoformat()), what="the session before")
        if was:
            row = dict(zip(breadth.COLS, was))
            if row.get("adv") is not None and row.get("dec") is not None:
                out["before"] = {"up": row["adv"], "down": row["dec"]}
    return out


def ranges(region: str, day: date, names: list[str]) -> dict[str, list[float]]:
    """{index: [its lowest and highest level over the year to the brief's day]}, from the same candles as its close."""
    from ..intel.company import INDICES
    from .content import index_year
    out = {}
    for name, sym in INDICES.get(region, []):
        got = _safe(lambda: index_year(sym, day), what=f"{name}'s year") if name in names else None      # noqa: B023 (called at once)
        if got:
            out[name] = got
    return out


def sparks(region: str, day: date, stocks: list[dict]) -> dict[str, list[float]]:
    """{symbol: its last months of closes, up to the brief's own price}, from the daily closes the app keeps."""
    from .. import closes
    out = {}
    for r in stocks:
        got = _safe(lambda: closes.series(region, r["symbol"], day.isoformat(), SPARK_DAYS), [], f"{r['symbol']}'s closes") or []      # noqa: B023 (called at once)
        vals = [v for d, v in got]
        if r.get("price") and (not got or got[-1][0] < day.isoformat()):
            vals.append(r["price"])
        if len(vals) >= 10:
            step = (len(vals) - 1) / (SPARK_POINTS - 1)
            out[r["symbol"]] = vals if step <= 1 else [vals[round(i * step)] for i in range(SPARK_POINTS)]
    return out


def ahead(region: str, day: date) -> list[dict]:
    """The dates after the brief: the next session, then the market calendar's own events of the week after it."""
    from .. import market_events
    from ..data.calendar import is_trading_day
    nxt = next((d for i in range(1, 12) if is_trading_day(region, d := day + timedelta(days=i))), None)
    if not nxt:
        return []
    out = [{"day": nxt.isoformat(), "text": "The next session"}]
    for e in _safe(lambda: market_events.events(frm=day + timedelta(days=1), to=day + timedelta(days=AHEAD_DAYS + 1)), [], "the calendar") or []:
        if e.get("kind") not in _KINDS[region] or (e["kind"] == "holiday" and (e.get("market") or "IN") != region) or e.get("status") == "released":
            continue
        d, at = date.fromisoformat(e["date"]), e.get("time")
        if e["kind"] == "holiday" and d < nxt:
            continue                               # the holiday before the next session is said in its own sentence
        if at and region == "US":                  # the calendar keeps India times; a US brief is in New York's
            t = datetime.combine(d, datetime.strptime(at, "%H:%M").time(), _TZ["IN"]).astimezone(_TZ["US"])
            d, at = t.date(), f"{t:%H:%M}"
        if day < d <= day + timedelta(days=AHEAD_DAYS):
            out.append({"day": d.isoformat(), "text": e["title"], **({"at": f"{at} {'ET' if region == 'US' else 'IST'}"} if at else {})})
    out[1:] = sorted(out[1:], key=lambda e: (e["day"], e.get("at") or "99"))
    return out[:AHEAD_MAX]


def gather(region: str, day: date, weekly: bool, facts: dict) -> dict:
    """What the pictures need and the issue's sections don't hold, kept in the issue as `pics`."""
    since = date.fromisoformat(facts["since"]) if facts.get("since") else day - timedelta(days=7)
    scan = facts.get("scan") or {}
    out = {"market": _safe(lambda: market(region, day, weekly, since), what="the market"), "ranges": _safe(lambda: ranges(region, day, [i["name"] for i in facts.get("indices") or []]), what="ranges"),
           "sparks": _safe(lambda: sparks(region, day, (scan.get("st_s2") or []) + (scan.get("stage2") or [])), what="closes"), "ahead": _safe(lambda: ahead(region, day), what="the days ahead")}
    return {k: v for k, v in out.items() if v}


# ---------- the parts, as words and figures ----------
def value_words(v: float, region: str) -> str:
    """A change in market value: "−₹30,425 cr", "+$12.3 bn"."""
    sign = kit.MINUS if v < 0 else "+"
    a = abs(v)
    if region == "US":                             # kept in $ million
        return f"{sign}${a / 1e6:,.2f} tn" if a >= 1e6 else f"{sign}${a / 1e3:,.1f} bn" if a >= 1e3 else f"{sign}${a:,.0f} mn"
    return f"{sign}₹{kit.indian(a / 1e5, 2)} lakh cr" if a >= 1e5 else f"{sign}₹{kit.indian(a)} cr"


def _tone(v: float | None, neutral: bool = False) -> str:
    return "flat" if v is None or neutral or round(v, 2) == 0 else "up" if v > 0 else "down"


def _day_words(d: str) -> str:
    return kit.fmt_date(d, year=False, weekday=True)


def _indices(issue: dict, pics: dict) -> dict | None:
    cells = []
    for i in issue.get("indices") or []:
        price = i.get("price")
        if not i.get("name") or not isinstance(price, (int, float)):
            continue
        c, lo_hi, far = i.get("change_pct"), (pics.get("ranges") or {}).get(i["name"]), i.get("from_high_pct")
        cell = {"name": i["name"], "level": kit.num(price), "v": c, "text": kit.pct(c) if c is not None else "", "tone": _tone(c, "VIX" in i["name"].upper())}
        if lo_hi and lo_hi[1] > lo_hi[0]:
            lo, hi = min(lo_hi[0], price), max(lo_hi[1], price)
            cell.update(low=kit.num(lo), high=kit.num(hi), at=round((price - lo) / (hi - lo), 4))
        if far is not None:
            cell["under"] = f"{kit.pct_plain(far, 1)} under its 52-week high" if far < -0.05 else "At its 52-week high"
        cells.append(cell)
    return {"id": "indices", "title": "Indices over the week" if issue.get("weekly") else "Indices", "cells": cells} if cells else None


def _breadth(issue: dict, m: dict) -> dict:
    words = f"{m['up']} of the {m['group']} rose, {m['down']} fell" + (f", {m['same']} didn't change" if m.get("same") else "")
    was = m.get("before")
    return {"id": "breadth", "title": words, "up": m["up"], "down": m["down"], "same": m.get("same") or 0,
            **({"note": f"The session before, {was['up']} rose and {was['down']} fell"} if was else {})}


def _industries(issue: dict, m: dict) -> dict | None:
    rows = [{"name": n, "n": k, "v": v, "text": kit.pct(v), "tone": _tone(v)} for n, v, k in m.get("industries") or []]
    if not rows:
        return None
    ends = rows if len(rows) <= BEST + WORST else rows[:BEST] + rows[-WORST:]
    return {"id": "industries", "title": "Industries over the week" if issue.get("weekly") else "Industries on the day", "rows": ends, "all": rows,
            "gap": BEST if len(ends) < len(rows) else None,
            "note": f"The {BEST} best and the {WORST} worst of {len(rows)}" if len(ends) < len(rows) else "Weighted by market value"}


def _movers(issue: dict, m: dict) -> dict | None:
    from .write import stock_url
    region = issue.get("region") or "IN"
    rows = [{"s": s, "name": n, "v": v, "text": value_words(v, region), "move": kit.pct(c), "tone": _tone(v), "href": stock_url(region, s)} for s, n, v, c in m.get("movers") or []]
    return {"id": "movers", "title": "Who moved the market most", "note": "Market value lost or gained " + ("over the week" if issue.get("weekly") else "on the day"), "rows": rows} if rows else None


_SYM = re.compile(r"^([A-Z0-9][A-Z0-9&.\-]*) ")


def _stage2(issue: dict, secs: list[dict], pics: dict) -> dict | None:
    rows, group = [], None
    cur = "USD" if issue.get("region") == "US" else "INR"
    for sec in secs:
        title = str(sec.get("title") or "")
        rule = title.startswith("Newly matched Stage 2")
        if not rule and not title.startswith("Newly in Stage 2"):
            continue
        group = group or (m.group(1) if (m := re.search(r"\(([^()]+)\)\s*$", title)) else None)
        for it in sec.get("items") or []:
            m = _SYM.match(str(it.get("text") or ""))
            if not m:
                continue
            c, days = it.get("change_pct"), it.get("stage_days")
            said = f"Stage 2 for {days} day{'s' if days != 1 else ''}. " if days else "In Stage 2. "
            up = it.get("st_up", rule)
            said += (f"Its Supertrend is up since {_day_words(it['st_since'])}." if it.get("st_since") else "Its Supertrend is up.") if up else "Its Supertrend is not up."
            rows.append({"s": m.group(1), "name": m.group(1), "price": kit.money(it["price"], it.get("currency") or cur, 2) if it.get("price") is not None else "", "v": c,
                         "text": kit.pct(c) if c is not None else "", "tone": _tone(c), "said": said, "href": it.get("url"), "rule": bool(rule),
                         **({"spark": sp} if (sp := (pics.get("sparks") or {}).get(m.group(1))) else {})})
    return {"id": "stage2", "title": "Newly in Stage 2", "note": f"Of the {group}" if group else "", "rows": rows} if rows else None


def _headlines(table: dict) -> dict | None:
    """The day's headlines, from the issue's own table of them (its time, words and source)."""
    head, rows = table.get("head") or [], []
    for r in table.get("rows") or []:
        cell = dict(zip(head, r))
        words, src = cell.get("Headline"), cell.get("Source")
        src = src if isinstance(src, dict) else {"t": src}
        rows.append({"when": str(cell.get("Time") or ""), "text": words.get("t") if isinstance(words, dict) else str(words or ""),
                     "source": src.get("t") or "", "href": src.get("href"),
                     **({"lines": [{"t": str(x.get("t") or ""), **({"href": x["href"]} if x.get("href") else {})} for x in words["lines"]]} if isinstance(words, dict) and words.get("lines") else {})})
    return {"id": "headlines", "title": "Headlines", "rows": rows} if rows else None


def _next(secs: list[dict], pics: dict) -> dict | None:
    said = [str(i.get("text") or "") for s in secs if s.get("title") in ("No session", "Market holiday") for i in s.get("items") or []]
    rows = [{"when": _day_words(e["day"]), "text": e["text"], "at": e.get("at") or ""} for e in pics.get("ahead") or []]
    if any("The next session is" in x for x in said):            # the sentence about the holiday names it already
        rows = [r for r in rows if r["text"] != "The next session"]
    return {"id": "next", "title": "Next", "said": said, "rows": rows} if said or rows else None


def _moved(secs: list[dict]) -> dict | None:
    """My stocks: each company that changed, with its move and what happened to it."""
    rows = []
    for it in next((s.get("items") or [] for s in secs if s.get("title") == "What changed for your stocks"), []):
        c = it.get("change_pct")
        cur = it.get("currency") or ("USD" if it.get("region") == "US" else "INR")
        rows.append({"s": str(it.get("text") or ""), "name": str(it.get("text") or ""), "price": kit.money(it["price"], cur, 2) if it.get("price") is not None else "",
                     "v": c, "text": kit.pct(c) if c is not None else "", "tone": _tone(c), "since": str(it.get("since") or ""), "href": it.get("url"),
                     "lines": [{"t": str(x.get("text") or ""), **({"href": x["url"]} if x.get("url") else {})} for x in it.get("lines") or []]})
    return {"id": "moved", "title": "What changed for your stocks", "rows": rows} if rows else None


def _dates(tabs: list[dict]) -> dict | None:
    """My stocks: its results and corporate actions by date."""
    rows = []
    for t in tabs:
        if t.get("title") not in ("Results this week", "Corporate actions") or t.get("kind") != "table":
            continue
        for r in t["rows"]:
            c = dict(zip(t["head"], r))
            who = c.get("Stock")
            who = who if isinstance(who, dict) else {"t": who}
            more = c.get("Detail")
            rows.append({"when": str(c.get("Date") or c.get("Ex-date") or ""), "name": who.get("t") or "", "href": who.get("href"),
                         "text": str(c.get("Event") or c.get("Action") or "") + (", ex-date" if c.get("Ex-date") else ""),
                         "at": str((more.get("t") if isinstance(more, dict) else more) or "") or (f"record date {c['Record date']}" if c.get("Record date") else "")})
    return {"id": "dates", "title": "Results and corporate actions", "rows": rows} if rows else None


def _paper(tabs: list[dict]) -> dict | None:
    t = next((t for t in tabs if t.get("title") == "Your paper trading" and t.get("kind") == "table"), None)
    rows = []
    for r in (t or {}).get("rows") or []:
        c = dict(zip(t["head"], r))
        who = c.get("Session")
        who = who if isinstance(who, dict) else {"t": who}
        day = str(c.get("Profit or loss today") or "")
        rows.append({"name": who.get("t") or "", "href": who.get("href"), "text": day, "tone": "down" if day.startswith(kit.MINUS) else "up" if day.startswith("+") else "flat",
                     "note": f"{c.get('Closed today') or 0} closed today, {c.get('Since the start') or '–'} since the start"})
    return {"id": "paper", "title": "Your paper trading", "rows": rows} if rows else None


def of(issue: dict, tabs: list[dict] | None = None) -> list[dict]:
    """The issue's parts, in the order the page and the email draw them. `tabs`: its tables (tables.of), when the caller has them already. An issue from
    before the pictures were kept has the parts its own sections and index figures give."""
    from . import tables
    if tabs is None:
        tabs = tables.of(issue)
    pics = issue.get("pics") if isinstance(issue.get("pics"), dict) else {}
    secs = [s for s in issue.get("sections") or [] if isinstance(s, dict)]
    if (issue.get("kind") or "market") == "my_stocks" or str(issue.get("id") or "").startswith("my_stocks"):
        same = next((s for s in secs if s.get("title") == "No change" and s.get("items")), None)
        parts = [_moved(secs), _dates(tabs), _paper(tabs),
                 {"id": "same", "title": "No change", "said": [str(i.get("text") or "") for i in same["items"]]} if same else None]
        return [p for p in parts if p]
    if not issue.get("indices"):
        from .job import _indices_of
        issue = {**issue, "indices": _indices_of(issue)}
    m = pics.get("market")
    heads = next((t for t in tabs if t.get("title") == "Headlines" and t.get("kind") == "table"), None)
    parts = [_indices(issue, pics), _breadth(issue, m) if m else None, _industries(issue, m) if m else None, _movers(issue, m) if m else None,
             _stage2(issue, secs, pics), _headlines(heads) if heads else None, _next(secs, pics)]
    return [p for p in parts if p]


# the tables whose every column their picture already shows, by the part that shows them: the email, which can't open and close one, doesn't print them twice
SHOWN_WHOLE = {"headlines": ("Headlines",), "moved": ("What changed for your stocks",), "dates": ("Results this week", "Corporate actions"),
               "paper": ("Your paper trading",), "next": ("No session", "Market holiday"), "same": ("No change",)}


def shown_whole(parts: list[dict]) -> set[str]:
    return {t for p in parts for t in SHOWN_WHOLE.get(p["id"], ())}


def as_tables(parts: list[dict]) -> list[dict]:
    """What the pictures draw beyond the issue's own sections, as tables like theirs: every industry and the companies that moved the market, for the page's
    closed rows and the PDF."""
    from .tables import _table
    out, by = [], {p["id"]: p for p in parts}
    cell = lambda r: {"t": r["text"], "tone": r["tone"]}      # noqa: E731
    if p := by.get("industries"):
        out.append(_table(p["title"], ["Industry", "Companies", "Change"], "lrr", [[r["name"], str(r["n"]), cell(r)] for r in p["all"]], note="Each industry's move weighted by its companies' market value."))
    if p := by.get("movers"):
        out.append(_table(p["title"], ["Company", "Change", "Market value"], "lrr", [[{"t": r["name"], "href": r["href"]}, {"t": r["move"], "tone": r["tone"]}, cell(r)] for r in p["rows"]], note=p["note"] + "."))
    return out


def spark_heights(vals: list[float], n: int, height: int) -> list[int]:
    """A row of closes as `n` column heights in pixels (an email draws no line), the lowest one 2 px tall."""
    vals = [v for v in vals if isinstance(v, (int, float)) and math.isfinite(v)]
    if len(vals) < 2:
        return []
    pick = vals if len(vals) <= n else [vals[round(i * (len(vals) - 1) / (n - 1))] for i in range(n)]
    lo, hi = min(pick), max(pick)
    return [2 + round((v - lo) / (hi - lo) * (height - 2)) if hi > lo else height // 2 for v in pick]
