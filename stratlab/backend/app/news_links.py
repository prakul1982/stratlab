"""A news link of ours for a supplier's: the company-news feed gives each article an address on the supplier's own site that only forwards to the
publisher, so the supplier's name stood in every US headline's link (the owner, 26 Dec: used, never named). `ours(url)` turns such an address into
/stocks/news/<id> on this site; opening it asks where the article is, once, and sends the reader to the publisher. Any other address is left as it is.

Only that feed's own ids are looked up, never an address a caller gives; nothing is read until someone opens a link."""
import logging
import re
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, RedirectResponse

from .config import settings
from .intel.net import TTLCache

log = logging.getLogger(__name__)
router = APIRouter()

FEED = "https://finnhub.io/api/news"
PATH = "/stocks/news/"
_THEIRS = re.compile(r"https?://(?:www\.)?finnhub\.io/api/news\?id=([0-9a-f]{64})", re.I)
_ID = re.compile(r"[0-9a-f]{64}")
KEPT = 7 * 86400
_where = TTLCache(max_items=2000, max_bytes=1024 * 1024)
HEADERS = {"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer"}


def ours(url):
    """This site's address for an article the feed links to through itself; any other value as it came."""
    m = _THEIRS.fullmatch(url) if isinstance(url, str) else None
    return f"{settings.PUBLIC_SITE_URL}{PATH}{m.group(1).lower()}" if m else url


def _ask(aid: str) -> str:
    """Where the feed's own address forwards to ("" when it says nothing). Replaced by a fake in tests."""
    r = httpx.get(FEED, params={"id": aid}, timeout=8, follow_redirects=False)
    return r.headers.get("location", "") if r.is_redirect else ""


def publisher(aid: str) -> str | None:
    """The article's address at its publisher, kept a week; None when the feed doesn't say, or names no outside web page."""
    hit = _where.get(aid)
    if hit:
        return hit
    try:
        to = _ask(aid)
        parts = urlsplit(to)
        host = (parts.hostname or "").lower()
    except (httpx.HTTPError, ValueError) as e:
        log.info("news link not read: %s", type(e).__name__)
        return None
    if parts.scheme not in ("http", "https") or "." not in host or host == "finnhub.io" or host.endswith(".finnhub.io"):
        return None
    _where.set(aid, to, KEPT)
    return to


@router.get(PATH + "{aid}", include_in_schema=False)
def open_article(aid: str):
    from . import stock_pages
    to = publisher(aid) if _ID.fullmatch(aid) else None
    if not to:
        return HTMLResponse(stock_pages.article_gone(), status_code=404, headers=HEADERS)
    return RedirectResponse(to, status_code=302, headers={**HEADERS, "Cache-Control": "public, max-age=86400"})
