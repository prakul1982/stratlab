"""Shareable company fact cards: an image of one company's facts (name, sector, price, 1-year range and a few key
numbers) with a public link that previews as that image on WhatsApp, X and LinkedIn, and opens the company's public
/stocks page.

The facts are the public company page's own (never AI), so a card says nothing that page doesn't. The browser
draws the image, the way verdict share cards are made; the server keeps it with the card under a random token. Each
user has one link per company: sharing again refreshes it, and a user keeps links to their MAX_PER_USER most recently
shared companies (sharing one more takes down the oldest), so the stored images can't grow without end. The link
carries the sharer's invite code, so someone who signs up from it counts as invited."""
import base64
import binascii
import json
import re
import secrets
import threading
from html import escape as e

from . import db, referrals, stock_pages
from .config import settings
from .public import decode_image
from .titles import page_title

TOKEN = re.compile(r"^[A-Za-z0-9_-]{6,24}\Z")
FACTS = 4
MAX_PER_USER = 50
_lock = threading.Lock()


def _region(market: str | None) -> str | None:
    return stock_pages.REGIONS.get((market or "").strip().lower())


def card(f: dict, region: str, symbol: str) -> dict:
    """The card's words and numbers, ready to draw: plain facts from the company page."""
    ind = stock_pages._dedupe(f.get("industry"))
    growth = (f.get("growth") or {}).get("sales_cagr_3y")
    whole = region == "IN" and stock_pages._whole([f.get("opm")])
    old = stock_pages.figures_stale(f)       # the newest year's own figures are n/a beside a much later price, as on the page
    year = lambda text: "–" if old else text      # noqa: E731
    rows = [("Market cap", stock_pages.cap_text(f)), ("P/E", stock_pages._fmt(stock_pages.shown_pe(f))),
            ("Return on equity", year(stock_pages._fmt(stock_pages.shown_roe(f), 1, "%"))),
            ("Sales growth a year, 3 years", year(stock_pages._fmt(growth, 1, "%"))),
            ("EBITDA margin", "–" if f.get("bank") else year(stock_pages._pct(f.get("opm"), whole))),
            ("Net margin", year(stock_pages._fmt(f.get("net_margin"), 1, "%"))),
            ("Dividend yield", stock_pages._fmt(stock_pages.shown_yield(f), 2, "%"))]
    low, high = stock_pages._num(f.get("low52")), stock_pages._num(f.get("high52"))
    return {
        "region": region, "symbol": symbol, "name": f.get("name") or symbol,
        "sector": " · ".join(ind[:2]) if ind else "", "exchange": f.get("exchange") or "",
        "currency": f.get("currency") or ("USD" if region == "US" else "INR"),
        "price": stock_pages._money(f, f.get("price")) if stock_pages._num(f.get("price")) is not None else None,
        "range": f"{stock_pages._money(f, low)} to {stock_pages._money(f, high)}" if low is not None and high is not None else None,
        "as_of": stock_pages._date(f.get("price_at")) or stock_pages._date(f.get("built_at")) or None,
        "facts": [[k, v] for k, v in rows if v != "–"][:FACTS],
        "page": settings.PUBLIC_SITE_URL + stock_pages.path(region, symbol),
    }


def find(market: str, symbol: str) -> tuple[str, str, dict] | None:
    """(region, page symbol, company) for a company with a public page; None otherwise."""
    region = _region(market)
    hit = stock_pages.find(region, symbol) if region else None
    return (region, hit[0], hit[1]) if hit else None


def publish(uid: str, c: dict, image: str | None, ref: str | None) -> str:
    """Store the card (and its image) under this user's link for the company; returns the link's token."""
    mine = f"cardtok:{uid}:{c['region']}:{c['symbol']}"
    with _lock:
        token = db.get_setting(mine)
        if not token or not TOKEN.match(token):
            token = secrets.token_urlsafe(8)
            db.set_setting(mine, token)
        db.set_setting(f"card:{token}", json.dumps({**c, "ref": ref}))
        img = decode_image(image)
        if img:
            db.set_setting(f"cardimg:{token}", img)
        _keep(uid, mine, token)
    return token


def _keep(uid: str, mine: str, token: str) -> None:
    """Note the card as the user's newest, and take down their oldest ones beyond MAX_PER_USER."""
    key = f"cards:user:{uid}"
    try:
        rows = json.loads(db.get_setting(key) or "[]")
    except (ValueError, TypeError):
        rows = []
    rows = [r for r in rows if isinstance(r, dict) and r.get("t") != token] if isinstance(rows, list) else []
    rows.append({"t": token, "k": mine})
    for old in rows[:-MAX_PER_USER]:
        if TOKEN.match(str(old.get("t") or "")):
            db.delete_setting(f"card:{old['t']}")
            db.delete_setting(f"cardimg:{old['t']}")
        if str(old.get("k") or "").startswith(f"cardtok:{uid}:"):
            db.delete_setting(old["k"])
    db.set_setting(key, json.dumps(rows[-MAX_PER_USER:]))


def load(token: str) -> dict | None:
    if not TOKEN.match(token or ""):
        return None
    try:
        raw = db.get_setting(f"card:{token}")
        got = json.loads(raw) if raw else None
    except (ValueError, TypeError):
        return None
    return got if isinstance(got, dict) and got.get("symbol") and got.get("region") in ("IN", "US") else None


def image(token: str) -> bytes | None:
    if not TOKEN.match(token or ""):
        return None
    raw = db.get_setting(f"cardimg:{token}")
    try:
        return base64.b64decode(raw) if raw else None
    except (binascii.Error, ValueError):
        return None


def has_image(token: str) -> bool:
    """Whether a picture is kept for the card, without decoding it (a preview page only needs to know)."""
    return bool(TOKEN.match(token or "")) and bool(db.get_setting(f"cardimg:{token}"))


def url(token: str) -> str:
    return f"{settings.PUBLIC_SITE_URL}/c/{token}"


def destination(c: dict) -> str:
    """The company's public page, with the sharer's invite code so a sign-up from it counts."""
    dest = settings.PUBLIC_SITE_URL + stock_pages.path(c["region"], c["symbol"])
    ref = c.get("ref")
    return dest + (f"?ref={ref}" if referrals.CODE.match(str(ref or "")) else "")


def description(c: dict) -> str:
    bits = []
    if c.get("price"):
        bits.append(f"Last price {c['price']}")
    if c.get("range"):
        bits.append(f"1-year range {c['range']}")
    bits += [f"{k} {v}" for k, v in c.get("facts") or []]
    return (". ".join(bits) + ". Facts, not advice.").lstrip(". ")[:300]


def preview_html(token: str, c: dict, has_image: bool) -> str:
    """A tiny page for link previews (WhatsApp, X and LinkedIn read these tags); people go on to the company page."""
    site = settings.PUBLIC_SITE_URL
    title = page_title(f"{c.get('name') or c['symbol']} ({c['symbol']}): the facts")       # one tab-title pattern (owner, 18 Nov)
    desc = description(c)
    img = f"{site}/c/{token}.png" if has_image else f"{site}/og-image.png"
    dest = destination(c)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="noindex,follow">
<meta property="og:type" content="website"><meta property="og:site_name" content="StratLab">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url(token))}"><meta property="og:image" content="{e(img)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}">
<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{e(img)}">
<meta http-equiv="refresh" content="0; url={e(dest)}">
</head><body><p><a href="{e(dest)}">Open {e(c.get('name') or c['symbol'])} on StratLab</a></p></body></html>"""
