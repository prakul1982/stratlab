"""Release 266 (owner, 1 Jan: "Set up Bing updates"): once a day, Bing and the other engines that share IndexNow are told which public pages are new or
changed, so they don't have to find out by walking 18,000 addresses. ChatGPT's search reads from such an index too.

The pages and the day each last changed are the sitemaps' own (a page's reported content, never its price), so an unchanged page is never sent. At most
MOST a day, the site's own pages and the lists first, then the largest companies: every page sent is a page a robot then reads from this server.
The key is public by design: the protocol reads it back from the site's root (frontend/public/<KEY>.txt). Only addresses are sent, nothing about people.
https://www.indexnow.org/documentation"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from . import db
from .config import settings

KEY = "117560d86441da98310a849a8c7a3bd5"
URL = "https://api.indexnow.org/indexnow"
STATE_KEY = "indexnow:state"        # {"day", "at", "sent": n, "status", "error", "told": {day: [hash of address and its day]}}
HOUR_IST = 7                        # from 7 AM India time: the US close's pages are in, India's day hasn't begun
DAYS = 3                            # changes of the last days are looked at, so a missed or refused day is made up
MOST = 500
FILES = ("pages", "markets", "directory", "blog", "ipo", "themes", "investors", "stocks-us-1", "stocks-in-1", "stocks-in-more")
_ROW = re.compile(r"<url><loc>([^<]+)</loc><lastmod>(\d{4}-\d\d-\d\d)")


def live() -> bool:
    """Only the live site speaks for itself: never a test run, a practice copy or a laptop."""
    return os.environ.get("RAILWAY_ENVIRONMENT_NAME") == "production" and settings.PUBLIC_SITE_URL == "https://stratlab.studio"


def status() -> dict:
    v = db.json_value(db.get_setting(STATE_KEY), {})
    return v if isinstance(v, dict) else {}


def _local(now: datetime | None) -> datetime:
    from .kite_service import IST
    return (now or datetime.now(timezone.utc)).astimezone(IST)


def due(now: datetime | None = None) -> bool:
    return live() and _local(now).hour >= HOUR_IST and status().get("day") != _local(now).date().isoformat()


def _mark(url: str, day: str) -> str:
    return hashlib.sha1(f"{url} {day}".encode()).hexdigest()[:10]


def changed(now: datetime | None = None, told: set[str] | None = None) -> list[tuple[str, str]]:
    """[(address, the day it changed)] of the pages to tell about, the most useful first, at most MOST."""
    from . import sitemap_cache, stock_pages
    since, out, seen = (_local(now).date() - timedelta(days=DAYS - 1)).isoformat(), [], set()
    for name in FILES:
        try:
            xml = sitemap_cache.get(name, lambda name=name: stock_pages.sitemap(name)) or ""
        except Exception as e:                       # a list being read just now: its pages go tomorrow
            print("indexnow: list not read:", name, type(e).__name__, str(e)[:100])
            continue
        for loc, day in _ROW.findall(xml):
            url = html.unescape(loc)
            if day >= since and url not in seen and _mark(url, day) not in (told or ()):
                seen.add(url)
                out.append((url, day))
                if len(out) >= MOST:
                    return out
    return out


def run(now: datetime | None = None, post=httpx.post) -> dict:
    """One sending. The day is marked first, so one that stops is tried again the next day and never in a loop."""
    now = now or datetime.now(timezone.utc)
    today = _local(now).date()
    first = (today - timedelta(days=DAYS)).isoformat()
    told = {d: v for d, v in (status().get("told") or {}).items() if d >= first}
    st: dict = {"day": today.isoformat(), "at": now.isoformat(timespec="seconds"), "sent": 0, "status": None, "error": None, "told": told}
    db.set_setting(STATE_KEY, json.dumps(st))
    rows = changed(now, {h for v in told.values() for h in v})
    if rows:
        host = urlsplit(settings.PUBLIC_SITE_URL).netloc
        try:
            r = post(URL, json={"host": host, "key": KEY, "keyLocation": f"{settings.PUBLIC_SITE_URL}/{KEY}.txt", "urlList": [u for u, _ in rows]}, timeout=20)
            st["status"] = r.status_code
            if r.status_code in (200, 202):
                st["sent"] = len(rows)
                told[today.isoformat()] = [_mark(u, d) for u, d in rows]
            else:
                st["error"] = f"Bing's update service answered {r.status_code}"
        except httpx.HTTPError as e:
            st["error"] = f"Bing's update service didn't answer ({type(e).__name__})"
        db.set_setting(STATE_KEY, json.dumps(st))
    print("indexnow:", words(st), st["error"] or "")
    return st


def words(st: dict | None = None) -> str:
    st = status() if st is None else st
    if not st.get("at"):
        return "Not run yet: it runs once a day from 7 AM IST."
    if st.get("error"):
        return "The last sending didn't go through. It tries again the next day."
    return f"Told Bing about {st['sent']:,} new or changed pages." if st.get("sent") else "No page had changed on the last run."


def admin_row() -> dict:
    from .admin_jobs import _row
    st = status()
    return _row("indexnow", "Updates to Bing", "Once a day from 7 AM IST", st.get("at"), st.get("error"), [words(st)], [],
                note=f"Tells Bing, and the engines that share its updates, which public pages are new or changed: at most {MOST} a day, addresses only.")
