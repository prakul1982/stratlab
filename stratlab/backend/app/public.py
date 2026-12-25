"""Public verdict links: a frozen, anonymous snapshot of one experiment that anyone can open.

Sharing stores the snapshot (no user details, no rules) and the share card image in
app_settings under the link's token, so a later edit or re-run doesn't change what was
shared. Turning the link off, or deleting the experiment, removes both."""
import base64
import binascii
import html
import json
import re
import secrets
import struct

from . import db
from .config import settings
from .titles import page_title

TOKEN = re.compile(r"^[A-Za-z0-9_-]{6,24}$")
MAX_IMAGE = 2_000_000
MAX_SIDE = 2400                      # share cards are drawn at 2400x1260; anything wider or taller isn't one
PNG_START = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
PNG_END = b"\x00\x00\x00\x00IEND\xaeB`\x82"


# the question a notebook is given from its idea's own words: 'Does "buy TCS when the 20-day SMA crosses above…" work?'
_RULES_QUESTION = re.compile(r'^Does ".+" work(?: on [^?]+)?\?$', re.S)


def own_question(q: str | None) -> str:
    """The notebook's question as a shared page may show it: one the person wrote, never the one made from the idea's words,
    which are the rules themselves (R11C-016: "The strategy's rules are private" under the rules, quoted in "The
    question")."""
    q = (q or "").strip()
    return "" if _RULES_QUESTION.match(q) else q


STATS = ("ret", "buy_hold_ret", "buy_hold_matched_ret", "exposure", "dividends", "mdd", "buy_hold_mdd", "n")              # what a public link shows: no amount that reveals the capital
MEMBER = ("symbol", "trades", "win", "buy_hold")


def _indexed(equity: list, hold: list) -> dict:
    """Both lines as the growth of 100 from the strategy's start: the account's own amounts would show the capital."""
    base = next((x for x in equity if x), None)
    scale = (lambda xs: [None if x is None else round(x * 100 / base, 2) for x in xs]) if base else (lambda xs: [])
    return {"equity": scale(equity), "buy_hold": scale(hold), "indexed": True}


def snapshot(nb: dict, exp: dict) -> dict:
    from .research import run_name
    from .engine.verdict import restate_empty
    exp = restate_empty(exp)                 # a run saved before accounts stopped at zero is shared with its account held to what it had
    v = exp.get("verdict") or {}
    inst = exp.get("instrument") or {}
    s = exp.get("series") or {}
    g = exp.get("group")
    return {
        "name": run_name(nb, exp), "question": own_question(nb.get("question")),
        "instrument": {k: inst.get(k) for k in ("symbol", "name", "market", "currency", "type")},
        "tf": exp.get("tf"), "range": exp.get("range"), "days": exp.get("days"), "v": exp.get("v"),
        "side": (exp.get("strategy") or {}).get("side", "long"), "created_at": exp.get("created_at"),
        "verdict": {k: v.get(k) for k in ("verdict", "headline", "summary", "passed", "total")}
                   | {"checks": [{k: c.get(k) for k in ("id", "title", "status", "detail")} for c in v.get("checks") or []]},
        "stats": {k: (exp.get("stats") or {}).get(k) for k in STATS},      # no pnl, here or in the members: the amounts divided by the return would show the capital
        "series": {"t": s.get("t") or [], **_indexed(s.get("equity") or [], s.get("buy_hold") or []), "split": s.get("split")},
        "group": None if not g else {"name": g.get("name"), "max_open": g.get("max_open"),
                                      "members": [{k: m.get(k) for k in MEMBER} for m in g.get("members") or []]},
        **({"demerger_note": exp["demerger_note"]} if "demerger_note" in exp else {}),
    }


def decode_image(data: str | None) -> str | None:
    """A base64 PNG from the browser, checked; None if there's no usable image."""
    if not data:
        return None
    raw = data.split(",", 1)[1] if data.startswith("data:") else data
    try:
        png = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not is_card_png(png):
        return None
    return base64.b64encode(png).decode()


def is_card_png(png: bytes) -> bool:
    """A whole PNG of a share card's size: the PNG header, a picture no bigger than MAX_SIDE each way (so a small file
    can't unpack into a huge picture for whoever previews it), and nothing after its end."""
    if len(png) > MAX_IMAGE or len(png) < 45 or not png.startswith(PNG_START) or not png.endswith(PNG_END):
        return False
    width, height = struct.unpack(">II", png[16:24])
    return 0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE


def publish(nb: dict, exp: dict, image: str | None) -> str:
    token = exp.get("public") or secrets.token_urlsafe(8)
    db.set_setting(f"share:{token}", json.dumps(snapshot(nb, exp)))
    img = decode_image(image)
    if img:
        db.set_setting(f"shareimg:{token}", img)
    else:
        db.delete_setting(f"shareimg:{token}")      # a refresh without a valid card picture must not keep the old one
    return token


def unpublish(token: str | None):
    if token and TOKEN.match(token):
        db.delete_setting(f"share:{token}")
        db.delete_setting(f"shareimg:{token}")


def load(token: str) -> dict | None:
    if not TOKEN.match(token or ""):
        return None
    raw = db.get_setting(f"share:{token}")
    snap = json.loads(raw) if raw else None
    if isinstance(snap, dict) and snap.get("question"):
        snap["question"] = own_question(snap["question"])        # a link shared before the rules were kept out of it
    if isinstance(snap, dict) and isinstance(snap.get("verdict"), dict):
        from .engine.verdict import restated                     # a link shared with a claim for a headline (R11C-009)
        snap["verdict"] = restated(snap["verdict"], snap.get("stats"))
    if isinstance(snap, dict) and isinstance(snap.get("series"), dict) and not snap["series"].get("indexed"):
        s = snap["series"]                                       # a link shared with the account's own amounts
        snap["series"] = {**s, **_indexed(s.get("equity") or [], s.get("buy_hold") or [])}
    if isinstance(snap, dict) and isinstance(snap.get("stats"), dict):
        snap["stats"] = {k: snap["stats"].get(k) for k in STATS}   # a link shared with every stat (P&L over the return is the capital)
        if isinstance(snap["stats"].get("ret"), (int, float)):     # a link shared before accounts stopped at zero
            snap["stats"]["ret"] = max(snap["stats"]["ret"], -100.0)
        if isinstance(snap["stats"].get("mdd"), (int, float)):
            snap["stats"]["mdd"] = max(snap["stats"]["mdd"], -100.0)
    if isinstance(snap, dict) and isinstance(snap.get("group"), dict):
        snap["group"]["members"] = [{k: m.get(k) for k in MEMBER} for m in snap["group"].get("members") or [] if isinstance(m, dict)]
    if isinstance(snap, dict):
        from . import demergers
        snap = demergers.with_note(snap)
    return snap


def image(token: str) -> bytes | None:
    if not TOKEN.match(token or ""):
        return None
    raw = db.get_setting(f"shareimg:{token}")
    return base64.b64decode(raw) if raw else None


def has_image(token: str) -> bool:
    """Whether a picture is kept for the link, without decoding it (a preview page only needs to know)."""
    return bool(TOKEN.match(token or "")) and bool(db.get_setting(f"shareimg:{token}"))


def url(token: str) -> str:
    return f"{settings.PUBLIC_SITE_URL}/v/{token}"


def gone_html() -> str:
    """What an unknown or turned-off shared link (a verdict or a company card) opens: a notice and the way home, kept out of search."""
    site = html.escape(settings.PUBLIC_SITE_URL)
    return ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            "<meta name=\"color-scheme\" content=\"light dark\"><meta name=\"robots\" content=\"noindex,nofollow\">"
            f"<title>{page_title('Link not available')}</title></head>"
            "<body style=\"font-family:system-ui,sans-serif;margin:0;padding:48px 16px;text-align:center\"><main>"
            "<h1 style=\"font-size:22px\">This shared link isn't available</h1>"
            "<p>This shared link isn't available. It may have been turned off.</p>"
            f"<p><a href=\"{site}/\">Go to StratLab</a></p></main></body></html>")


GONE_HEADERS = {"Cache-Control": "no-cache", "X-Robots-Tag": "noindex"}


def preview_html(token: str, snap: dict, has_image: bool, from_share: bool = False) -> str:
    """A tiny page for link previews (WhatsApp, X, LinkedIn read these tags); people are sent on to the app."""
    e = html.escape
    v = snap.get("verdict") or {}
    inst = (snap.get("instrument") or {}).get("symbol") or ""
    title = f"{v.get('headline', 'Verdict')} {snap.get('name') or ''} on {inst}".strip()
    desc = v.get("summary") or "An honest backtest verdict from StratLab."
    site = settings.PUBLIC_SITE_URL
    img = f"{site}/v/{token}.png" if has_image else f"{site}/og-image.png"
    dest = f"{site}/verdict/{token}" + ("?from=share" if from_share else "")     # auto105: the visit's ?from=share goes on into the app
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>{e(page_title(title))}</title>
<meta name="description" content="{e(desc)}">
<meta name="robots" content="noindex,follow">
<meta property="og:type" content="article"><meta property="og:site_name" content="StratLab">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(url(token))}"><meta property="og:image" content="{e(img)}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:image" content="{e(img)}">
<meta http-equiv="refresh" content="0; url={e(dest)}">
</head><body><p><a href="{e(dest)}">Open the verdict on StratLab</a></p></body></html>"""
