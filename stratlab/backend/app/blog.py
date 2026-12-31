"""The public blog (BLOG-1): daily market briefs and research posts, kept as small rows in Postgres (app.blog_posts) and
served as real HTML by blog_pages.py, so a search engine reads the words.

Two kinds of post. A brief is the day's Market Brief of one market (India after the close, the US after its close) written
as a post from the issue the newsletter job built: market-level facts only (index closes, sector rotation, stocks newly
matching a price rule), never anything from a user's own data (a My Stocks issue is refused). One per market per day: the
slug is `<market>-market-brief-<day>` and a second save of the same day changes nothing. A day with too little to say (a
holiday, no index figure) is stored with indexable=false, so it is kept out of the list, the sitemap and the feed and
carries a noindex tag. Research posts are made from StratLab's own data by blog_research.py, one row per post that is
updated in place.

A post's body is structured blocks (headings, paragraphs, lists, tables; a text can carry an internal link), written to
the row already cleaned and escaped again when drawn, so nothing a source returns can put markup or an outside link on a
page. Facts only, no advice wording, no data-vendor names. Nothing is held in memory: every page reads its rows."""
import math
import hashlib
import re
from datetime import date, datetime, timedelta, timezone
from urllib.parse import unquote

from . import db
from .branding import public_text

TABLE = "blog_posts"
KINDS = ("brief", "research")
MARKET_NAME = {"IN": "India", "US": "US"}
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{2,90}$")
RESERVED = {"briefs", "research", "feed", "feed-xml"}     # /blog/briefs and /blog/research are the lists
LIST_COLS = "slug,kind,market,title,summary,published_at,updated_at,indexable,published"
PER_PAGE = 20
MAX_PAGE = 50                           # a page past the 1,000th post isn't served: a read is never longer than that
FEED_ITEMS = 30
SITEMAP_ROWS = 5000
HREF = re.compile(r"^/(?!/)[A-Za-z0-9_\-./?=&%#:+]{0,200}$")      # an address on this site, never another host
COMPANY_HREF = re.compile(r"^/stocks/(in|us)/(?!(?:movers|browse|index)$)([A-Za-z0-9_\-.%]{1,40})$")       # a company's public page
MAX_TEXT = 3000
MAX_BLOCKS = 80
MAX_ROWS = 150
MAX_BARS = 30

MINUS = "−"
BRIEF_GEN = 3                           # (3: LIVE9A-021, India's day changes from the exchange's own index closes) the version of the words and tables a brief post is written with (O5: tables); bump it and the stored posts are written again from their issues
MAIN_INDEX = {"IN": "NIFTY 50", "US": "S&P 500"}
# the rotation chart and the closing-price pages the posts point to (the app's own addresses)
ROTATION_PATH = {"IN": "/research/rotation?region=IN", "US": "/research/rotation?region=US"}


# ---------- rows ----------
def _t():
    return db.sb().table(TABLE)


def now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")


def valid_slug(slug: str) -> bool:
    return bool(SLUG.match(slug or "")) and slug not in RESERVED


def get(slug: str) -> dict | None:
    """One post with its body, or None."""
    if not valid_slug(slug):
        return None
    rows = _t().select("*").eq("slug", slug).limit(1).execute().data
    return rows[0] if rows else None


# a theme post that sorted its companies into no layer (or one) says so in its summary: one written before the guard that keeps such
# posts out (blog_research.theme_problem) is left out of every list until the next run hides it (LIVE6-003)
_EMPTY_THEME = re.compile(r"(?:sorted|sorts them) into [01] layers?\b")


def shown(row: dict) -> bool:
    """Whether a stored, published row may be listed: not a theme post with no layers to chart."""
    return not (str(row.get("slug") or "").startswith("theme-") and _EMPTY_THEME.search(str(row.get("summary") or "")))


def listing(kind: str | None = None, market: str | None = None, page: int = 1, find: str = "") -> tuple[list[dict], int]:
    """(one page of posts without their bodies, newest first; how many posts in all) of the posts a visitor may see: published
    and indexable, with `find` in their title. The read is as long as the page number asks for, at most MAX_PAGE pages."""
    page = max(1, min(MAX_PAGE, int(page or 1)))
    q = _t().select(LIST_COLS, count="exact").eq("published", True).eq("indexable", True)
    if kind:
        q = q.eq("kind", kind)
    if market:
        q = q.eq("market", market)
    if find:
        q = q.ilike("title", "%" + re.sub(r"[%_*\\]", " ", find) + "%")
    got = q.order("published_at", desc=True).limit(page * PER_PAGE).execute()
    rows = got.data or []
    keep = [r for r in rows if shown(r)]
    return keep[(page - 1) * PER_PAGE:page * PER_PAGE], max(0, (got.count or 0) - (len(rows) - len(keep)))


def neighbours(post: dict) -> tuple[dict | None, dict | None]:
    """(the post before this one, the post after it) in the same kind (and, for a brief, the same market): published and
    indexable ones only."""
    def base():
        q = _t().select("slug,title,published_at").eq("published", True).eq("indexable", True).eq("kind", post["kind"])
        return q.eq("market", post["market"]) if post.get("market") else q
    at = post["published_at"]
    before = base().lt("published_at", at).order("published_at", desc=True).limit(1).execute().data
    after = base().gt("published_at", at).order("published_at").limit(1).execute().data
    return (before[0] if before else None), (after[0] if after else None)


def feed_rows() -> list[dict]:
    got = (_t().select("slug,kind,market,title,summary,published_at,updated_at").eq("published", True).eq("indexable", True)
           .order("published_at", desc=True).limit(FEED_ITEMS).execute().data)
    return [r for r in got or [] if shown(r)]


def sitemap_rows() -> list[dict]:
    got = (_t().select("slug,kind,summary,updated_at").eq("published", True).eq("indexable", True).order("published_at", desc=True)
           .limit(SITEMAP_ROWS).execute().data)
    return [r for r in got or [] if shown(r)]


def sitemap_urls(site: str) -> list[tuple[str, str | None]]:
    """The blog's addresses for its sitemap, each with the day it last changed: the three lists, then every visible post."""
    rows = sitemap_rows()
    day = lambda r: str(r["updated_at"])[:10]      # noqa: E731
    newest = lambda kind: max((day(r) for r in rows if kind is None or r["kind"] == kind), default=None)      # noqa: E731
    return ([(f"{site}/blog", newest(None)), (f"{site}/blog/briefs", newest("brief")), (f"{site}/blog/research", newest("research"))]
            + [(f"{site}/blog/{r['slug']}", day(r)) for r in rows])


def latest_day() -> str:
    """The day the newest visible post changed ("" when there is none), for the sitemap index."""
    got = (_t().select("updated_at").eq("published", True).eq("indexable", True).order("updated_at", desc=True).limit(1).execute().data)
    return str(got[0]["updated_at"])[:10] if got else ""


def admin_rows(limit: int = 200) -> list[dict]:
    return _t().select(LIST_COLS).order("published_at", desc=True).limit(limit).execute().data or []


def theme_sources(limit: int = 500) -> dict[str, dict]:
    """{slug: the figures a theme post is written from (body.src)} of the stored theme posts, in one read (Admin's list, lane upd1)."""
    rows = _t().select("slug,body").like("slug", "theme-%").limit(limit).execute().data or []
    return {r["slug"]: (r.get("body") or {}).get("src") for r in rows if isinstance((r.get("body") or {}).get("src"), dict)}


def set_published(slug: str, on: bool, now: datetime | None = None) -> dict | None:
    """Show or hide a post (a hidden one answers 404 and leaves the list, the sitemap and the feed). The post is kept."""
    if not valid_slug(slug) or not get(slug):
        return None
    _t().update({"published": bool(on), "updated_at": now_iso(now)}).eq("slug", slug).execute()
    return get(slug)


def publish_now(slug: str, now: datetime | None = None) -> dict | None:
    """Show a post that was hidden as published today (blog2: a theme post drafted hidden days before and published by a release is dated the
    day it went up, so it isn't listed behind posts already on the site). A post already shown is left as it is."""
    old = get(slug) if valid_slug(slug) else None
    if not old:
        return None
    if not old.get("published"):
        at = now_iso(now)
        _t().update({"published": True, "published_at": at, "updated_at": at}).eq("slug", slug).execute()
    return get(slug)


def remove_draft(slug: str) -> bool:
    """Remove a theme post that is not on the site (blog_tidy: one that can never go up). A published post, or any other kind, is never removed."""
    old = get(slug) if valid_slug(slug) else None
    if not old or old.get("published") or old.get("kind") != "research" or not slug.startswith("theme-"):
        return False
    _t().delete().eq("slug", slug).eq("published", False).execute()
    return True


def add_once(post: dict) -> bool:
    """Store a post unless its slug is taken. True when it was stored; a second call with the same slug changes nothing."""
    row = _row(post)
    got = _t().upsert(row, ignore_duplicates=True, on_conflict="slug").execute()
    return bool(got.data)


def upsert_research(post: dict, now: datetime | None = None) -> str:
    """Store a research post, or bring the stored one up to date. "new", "updated" or "same": a post whose words haven't
    changed keeps its date of last change, so a monthly run that finds the same data doesn't make it look new to a search
    engine. Its first date, and whether an admin hid it, stay."""
    row = _row(post)
    old = get(row["slug"])
    if not old:
        _t().upsert(row, ignore_duplicates=True, on_conflict="slug").execute()
        return "new"
    if all(old.get(k) == row[k] for k in ("title", "summary", "body")):
        return "same"
    _t().update({"title": row["title"], "summary": row["summary"], "body": row["body"], "market": row["market"],
                 "updated_at": row["updated_at"]}).eq("slug", row["slug"]).execute()
    return "updated"


def _row(post: dict) -> dict:
    """The row for a post dict: cleaned, with its dates. Raises ValueError on a post that can't be stored."""
    slug = str(post.get("slug") or "")
    if not valid_slug(slug):
        raise ValueError(f"not a post address: {slug!r}")
    if post.get("kind") not in KINDS:
        raise ValueError("a post is a brief or research")
    title, summary = clean_text(post.get("title"), 160), clean_text(post.get("summary"), 400)
    if not title or not summary:
        raise ValueError("a post needs a title and a summary")
    at = str(post.get("published_at") or now_iso())
    return {"slug": slug, "kind": post["kind"], "market": post.get("market") if post.get("market") in MARKET_NAME else None,
            "title": title, "summary": summary, "body": {"v": 1, "blocks": clean_blocks(post.get("blocks") or []), **({"gen": int(post["gen"])} if post.get("gen") else {}),
                     # a theme post's own figures (blog_research.theme_source), never drawn: a later version of its words is written from them
                     **({"src": post["src"]} if isinstance(post.get("src"), dict) else {})},
            "published_at": at, "updated_at": str(post.get("updated_at") or at), "indexable": bool(post.get("indexable", True)),
            "published": bool(post.get("published", True)), "day": post.get("day")}


# ---------- cleaning and drawing blocks ----------
def clean_text(v, limit: int = MAX_TEXT, edges: bool = True) -> str:
    """Plain text for a page: provider names replaced, runs of space and line breaks folded, cut at `limit`. `edges` False keeps
    one space at either end, for a piece of a sentence that sits beside a link."""
    s = re.sub(r"\s+", " ", str(public_text(v) if v is not None else ""))
    return (s.strip() if edges else s)[:limit]


def _inline(v):
    """A text: a string, or a list of strings and {"a": words, "href": a path on this site}."""
    if isinstance(v, list):
        out = []
        for x in v[:40]:
            if isinstance(x, dict):
                if x.get("s") is not None:                  # a smaller line under the words before it (a test's own period under its name)
                    small = clean_text(x.get("s"), 120)
                    if small:
                        out.append({"s": small})
                    continue
                href = str(x.get("href") or "")
                text = clean_text(x.get("a"), 200)
                out.append({"a": text, "href": href} if text and HREF.match(href) else text)
            else:
                out.append(clean_text(x, edges=False))
        out = [x for x in out if x and x != " "]
        if out and isinstance(out[0], str):
            out[0] = out[0].lstrip()
        if out and isinstance(out[-1], str):
            out[-1] = out[-1].rstrip()
        return [x for x in out if x]
    if isinstance(v, dict):
        return _inline([v])
    return clean_text(v)


def clean_blocks(blocks: list) -> list[dict]:
    """The blocks of a post, with only the kinds drawn below and only text, short lists and addresses on this site."""
    out = []
    for b in blocks[:MAX_BLOCKS]:
        if not isinstance(b, dict):
            continue
        t = b.get("t")
        if t in ("h2", "h3"):
            text = clean_text(b.get("text"), 200)
            if text:
                out.append({"t": t, "text": text})
        elif t in ("p", "note"):
            text = _inline(b.get("text"))
            if text:
                out.append({"t": t, "text": text})
        elif t == "ul":
            items = [x for x in (_inline(i) for i in (b.get("items") or [])[:MAX_ROWS]) if x]
            if items:
                out.append({"t": "ul", "items": items})
        elif t == "table":
            head = [clean_text(h, 80) for h in (b.get("head") or [])[:10]]
            rows = [[_inline(c) for c in (r or [])[:len(head)]] for r in (b.get("rows") or [])[:MAX_ROWS] if isinstance(r, list)]
            if head and rows:
                tbl = {"t": "table", "caption": clean_text(b.get("caption"), 200), "head": head, "rows": rows}
                # PUB-2: which columns are text (l) and which figures (r), and each column's share of the width: the tables of one post line up
                align = re.sub(r"[^lr]", "", str(b.get("align") or ""))[:len(head)]
                widths = [int(w) for w in (b.get("widths") or []) if isinstance(w, (int, float)) and not isinstance(w, bool) and 3 <= w <= 90]
                if len(align) == len(head):
                    tbl["align"] = align
                if len(widths) == len(head) and 90 <= sum(widths) <= 110:
                    tbl["widths"] = widths
                if b.get("wrap") is True:               # a table of names, not figures: its cells wrap and sit on the left (a theme's companies by layer)
                    tbl["wrap"] = True
                if b.get("names") is True:              # blog2: long row names (a theme's layers) wrap, so every figure column fits the page's width
                    tbl["names"] = True
                # every row on a wide screen; on a phone the first `page` rows, the rest one tap away (LIVE4-019 partial: "the latest 50 of 85")
                pg = b.get("page")
                if isinstance(pg, int) and not isinstance(pg, bool) and 5 <= pg < len(rows):
                    tbl["page"] = pg
                out.append(tbl)
        elif t == "stats":
            # the headline numbers as tiles: a big figure, what it counts, and an optional small line (PUB-2)
            items = [{"v": clean_text(i.get("v"), 24), "l": clean_text(i.get("l"), 60), "s": clean_text(i.get("s"), 80)}
                     for i in (b.get("items") or [])[:6] if isinstance(i, dict) and clean_text(i.get("v"), 24) and clean_text(i.get("l"), 60)]
            if items:
                out.append({"t": "stats", "items": items})
        elif t == "bars":
            # stacked bars of counts, one row each: {"label", "values": [n, ...]} against the series' names (PUB-2)
            series = [clean_text(x, 40) for x in (b.get("series") or [])[:3]]
            rows = [{"label": clean_text(r.get("label"), 40), "values": [int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0 for v in (r.get("values") or [])[:len(series)]]}
                    for r in (b.get("rows") or [])[:MAX_ROWS] if isinstance(r, dict) and clean_text(r.get("label"), 40)]
            if len(series) >= 2 and rows:
                out.append({"t": "bars", "caption": clean_text(b.get("caption"), 200), "series": series, "rows": rows})
        elif t == "hbar":
            # R11: a horizontal bar chart of one figure per row (a theme's margin by layer, an IPO's listing day by subscription), drawn on the
            # server as plain HTML and CSS: no script, no outside file. A value is a finite number or None (the row says "no figure" and has
            # no bar); `text` is the figure as the post writes it, and is the only thing printed beside the bar
            rows = []
            for r in (b.get("rows") or [])[:MAX_BARS]:
                if not isinstance(r, dict):
                    continue
                label, v = clean_text(r.get("label"), 80), r.get("value")
                v = float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
                if label:
                    rows.append({"label": label, "value": v, "text": clean_text(r.get("text"), 24) or ("no figure" if v is None else f"{v:,.1f}".replace("-", MINUS))})
            if any(r["value"] is not None for r in rows):
                out.append({"t": "hbar", "caption": clean_text(b.get("caption"), 200), "rows": rows, "note": clean_text(b.get("note"), 600)})
        elif t == "fold":
            # VR7-002: a section that a phone folds (the strategy post's ten market tables were 10,000px of cards on a phone): a heading, one
            # small note beside it ("10 tests") and the blocks inside; a desktop shows it open, as the plain heading and blocks it was
            title = clean_text(b.get("title"), 80)
            inner = [x for x in clean_blocks(b.get("blocks") or []) if x["t"] != "fold"]
            if title and inner:
                out.append({"t": "fold", "title": title, "note": clean_text(b.get("note"), 40), "blocks": inner})
        elif t == "details":
            title = clean_text(b.get("title"), 120)
            items = [x for x in (_inline(i) for i in (b.get("items") or [])[:MAX_ROWS]) if x]
            if title and items:
                # `words`: the post's headline figures said in sentences (VR6-006), not its method (the page's tests tell them apart)
                out.append({"t": "details", "title": title, "items": items, **({"words": True} if b.get("words") else {})})
    return out


def _esc(s) -> str:
    from html import escape
    return escape(str(s), quote=True)


def inline_html(v) -> str:
    if isinstance(v, list):
        return "".join(inline_html(x) for x in v)
    if isinstance(v, dict):
        if v.get("s") is not None:
            return f'<small class="sub">{_esc(v["s"])}</small>'
        href = str(v.get("href") or "")
        co = COMPANY_HREF.match(href)              # a post stays for years; the company it names may have left the market since, or been renamed
        if co:
            href = company_path(co.group(1).upper(), unquote(co.group(2))) or ""
        return f'<a href="{_esc(href)}">{_esc(v.get("a"))}</a>' if HREF.match(href) else _esc(v.get("a"))
    return _esc(v)


def blocks_html(blocks: list) -> str:
    """A post's blocks as HTML (everything escaped; a link only to an address on this site). A table's first column is its
    row label, the others are figures."""
    out = []
    for b in clean_blocks(blocks):
        t = b["t"]
        if t in ("h2", "h3"):
            out.append(f"<{t}>{_esc(b['text'])}</{t}>")
        elif t == "p":
            out.append(f"<p>{inline_html(b['text'])}</p>")
        elif t == "note":
            out.append(f'<p class="note">{inline_html(b["text"])}</p>')
        elif t == "ul":
            out.append("<ul>" + "".join(f"<li>{inline_html(i)}</li>" for i in b["items"]) + "</ul>")
        elif t == "table":
            cap = f"<caption>{_esc(b['caption'])}</caption>" if b.get("caption") else ""
            align = b.get("align") or "l" + "r" * (len(b["head"]) - 1)          # a table's first column is its row label; a figure sits on the right
            cls = lambda n: ' class="l"' if align[n] == "l" else ""          # noqa: E731
            # VR5-007: each figure carries its column's name (data-l), so on a phone a table of five columns or more is drawn as one
            # small card per row (blog_pages.py), instead of a table cut off by the edge of the screen
            lab = lambda n: f' data-l="{_esc(b["head"][n])}"' if n < len(b["head"]) else ""  # noqa: E731
            head = "".join(f'<th scope="col"{cls(n)}>{_esc(h)}</th>' for n, h in enumerate(b["head"]))
            row = lambda r: "<tr>" + "".join((f'<th scope="row"{cls(n)}>{inline_html(c)}</th>' if n == 0 else f"<td{cls(n)}{lab(n)}>{inline_html(c)}</td>")  # noqa: E731
                                             for n, c in enumerate(r)) + "</tr>"
            pg = b.get("page")
            rows = "".join(row(r) for r in b["rows"][:pg] if pg) if pg else "".join(row(r) for r in b["rows"])
            if pg:
                # a phone shows the first `pg` rows, and "Show all N" (a box ticked, no script) opens the rest; a wide screen has them all
                rows += '</tbody><tbody class="pg-more">' + "".join(row(r) for r in b["rows"][pg:])
            cols = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in b["widths"]) + "</colgroup>" if b.get("widths") else ""
            wide = (" wide" + (" w4" if len(b["head"]) == 5 else "")) if len(b["head"]) >= 5 else ""
            wide += " wrap" if b.get("wrap") else ""
            wide += " nw" if b.get("names") else ""
            # LIVE10A-042: column names that each fit one line on a phone card: label and figure both start at the cell's top, so a figure
            # that wraps ("Stage 2 (advancing), 1 day") starts level with the others instead of 40px above them (VR6-019's foot-alignment
            # is for names that wrap)
            wide += " top" if wide.startswith(" wide") and all(len(str(h)) <= 12 for h in b["head"][1:]) else ""
            box = btn = ""
            if pg:
                key = "pg" + hashlib.sha1((b.get("caption") or b["head"][0]).encode(), usedforsecurity=False).hexdigest()[:8]
                box = f'<input type="checkbox" id="{key}" class="pg-all">'
                btn = f'<label for="{key}" class="pg-btn">Show all {len(b["rows"])} rows</label>'
            out.append(f'{box}<div class="btbl{" fx" if cols else ""}{wide}{" paged" if pg else ""}"><table>{cap}{cols}<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>{btn}')
        elif t == "stats":
            out.append('<ul class="kpis">' + "".join(
                f'<li><b>{_esc(i["v"])}</b><span>{_esc(i["l"])}</span>' + (f'<small>{_esc(i["s"])}</small>' if i.get("s") else "") + "</li>"
                for i in b["items"]) + "</ul>")
        elif t == "bars":
            top = max(sum(r["values"]) for r in b["rows"]) or 1
            tone = ("one", "two", "none")
            legend = "".join(f'<span><i class="sw {tone[n]}"></i>{_esc(x)}</span>' for n, x in enumerate(b["series"]))
            rows = ""
            for r in b["rows"]:
                said = ", ".join(f"{v} {b['series'][n].lower()}" for n, v in enumerate(r["values"]))
                segs = "".join(f'<i class="seg {tone[n]}" style="width:{v / top * 100:.2f}%" title="{_esc(r["label"])}: {v} {_esc(b["series"][n].lower())}"></i>'
                               for n, v in enumerate(r["values"]) if v)
                nums = "".join(f'<span><i class="sw {tone[n]}"></i>{v}</span>' for n, v in enumerate(r["values"]))
                rows += f'<li><span class="k">{_esc(r["label"])}</span><span class="track" role="img" aria-label="{_esc(r["label"])}: {_esc(said)}">{segs}</span><span class="n">{nums}</span></li>'
            cap = f'<figcaption>{_esc(b["caption"])}</figcaption>' if b.get("caption") else ""
            out.append(f'<figure class="hbars">{cap}<p class="key">{legend}</p><ul>{rows}</ul></figure>')
        elif t == "hbar":
            out.append(hbar_html(b))
        elif t == "fold":
            note = f'<span class="n">{_esc(b["note"])}</span>' if b.get("note") else ""
            out.append(f'<details class="mk"><summary><h2>{_esc(b["title"])}</h2>{note}</summary>{blocks_html(b["blocks"])}</details>')
        elif t == "details":
            out.append(f'<details class="how card" {"data-words" if b.get("words") else "data-method"}><summary>{_esc(b["title"])}</summary><ul class="small">'
                       + "".join(f"<li>{inline_html(i)}</li>" for i in b["items"]) + "</ul></details>")
    return "".join(out)


def hbar_html(b: dict) -> str:
    """An `hbar` block (already cleaned) as a figure: a row per label with its bar and its figure. Every bar is measured on one scale from
    the lowest value (or zero) to the highest (or zero), so a negative figure is a bar to the left of a zero line and a positive one to its
    right. Each row's track carries its label and figure as words for a screen reader."""
    vals = [r["value"] for r in b["rows"] if r["value"] is not None]
    lo, hi = min(0.0, *vals), max(0.0, *vals)
    span = (hi - lo) or 1.0
    zero = abs(lo) / span * 100
    rows = []
    for r in b["rows"]:
        v = r["value"]
        if v is None:
            bar = ""
        else:
            w = max(abs(v) / span * 100, 0.6 if v else 0)
            left = zero if v >= 0 else zero - w
            bar = f'<i class="bar{" neg" if v < 0 else ""}" style="left:{left:.2f}%;width:{w:.2f}%"></i>'
        line = f'<i class="zero" style="left:{zero:.2f}%"></i>' if lo < 0 else ""
        rows.append(f'<li><span class="k">{_esc(r["label"])}</span><span class="track" role="img" aria-label="{_esc(r["label"])}: {_esc(r["text"])}">{bar}{line}</span>'
                    f'<span class="n{" none" if v is None else ""}">{_esc(r["text"])}</span></li>')
    cap = f'<figcaption>{_esc(b["caption"])}</figcaption>' if b.get("caption") else ""
    note = f'<p class="hb-note">{_esc(b["note"])}</p>' if b.get("note") else ""
    return f'<figure class="hb">{cap}<ul>{"".join(rows)}</ul>{note}</figure>'


def plain_text(blocks: list) -> str:
    """All the words of a post's blocks, for a check that none of them is advice."""
    def flat(v):
        if isinstance(v, list):
            return " ".join(flat(x) for x in v)
        if isinstance(v, dict):
            return str(v.get("a") or "")
        return str(v)
    parts = []
    for b in blocks:
        if b.get("t") == "fold":
            parts += [str(b.get("title") or ""), str(b.get("note") or ""), plain_text(b.get("blocks") or [])]
        for k in ("text", "caption"):
            if b.get(k):
                parts.append(flat(b[k]))
        parts += [flat(i) if not isinstance(i, dict) or "v" not in i else f"{i['v']} {i.get('l', '')} {i.get('s', '')}" for i in b.get("items") or []]
        parts += [str(h) for h in b.get("head") or []] + [b.get("title") or ""] + [str(x) for x in b.get("series") or []]
        parts += [flat(c) if isinstance(c, (list, str)) else str(c) for r in b.get("rows") or [] if isinstance(r, list) for c in r]
        parts += [f'{r.get("label") or ""} {r.get("text") or ""}' for r in b.get("rows") or [] if isinstance(r, dict)]
        if b.get("note"):
            parts.append(str(b["note"]))
    return " ".join(parts)


# ---------- dates and figures ----------
def long_day(day: str | date) -> str:
    """Tuesday 27 October 2026."""
    d = date.fromisoformat(str(day)[:10])
    return f"{d:%A} {d.day} {d:%B %Y}"


def short_day(day: str | date) -> str:
    """27 Oct 2026."""
    d = date.fromisoformat(str(day)[:10])
    return f"{d.day} {d:%b %Y}"


def level(x, region: str) -> str:
    """An index level: 24,812.30 (Indian digit grouping in India)."""
    from . import email_kit as kit
    return kit.num(x) if region == "IN" else f"{float(x):,.2f}"


def pct(x, dp: int = 2) -> str:
    from . import email_kit as kit
    return kit.pct(x, dp)


def company_path(region: str, symbol: str) -> str | None:
    """The public page of a listed company (/stocks/in/TCS), or None when the page doesn't exist (stock_pages.page_path)."""
    try:
        from . import stock_pages
        return stock_pages.page_path(region, symbol)
    except Exception:
        return None


# ---------- a brief as a post ----------


def brief_slug(region: str, day: str) -> str:
    return f"{'india' if region == 'IN' else 'us'}-market-brief-{day}"


def _section(issue: dict, start: str) -> dict | None:
    return next((s for s in issue.get("sections") or [] if isinstance(s, dict) and str(s.get("title") or "").startswith(start)), None)


def _open_day(region: str, day: date) -> bool:
    try:
        from .data.calendar import is_trading_day
        return bool(is_trading_day(region, day))
    except Exception:
        return True


def _holiday(region: str, day: date) -> str | None:
    try:
        from .data.calendar import holiday_name
        return holiday_name(region, day)
    except Exception:
        return None


def official_changes(region: str, day: date, indices: list) -> tuple[list, bool]:
    """LIVE9A-021: an Indian brief's day changes from the exchange's own daily file of index closes, against the session before the day as
    the calendar now knows it (a special session found later included: the 9 Nov brief said NIFTY 50 +0.06% against 6 Nov, the exchange
    +0.23% against the 8 Nov Muhurat session). An index the file doesn't carry keeps its change, unless the session before was a special one,
    which its stored change missed: then no change is shown for it. (indices, whether any changed)."""
    if region != "IN" or not indices:
        return indices, False
    try:
        from . import official_close
        from .data.calendar import had_session, special_days
        # the session before, a special one on a shut day included (LIVE10A-017: is_trading_day keeps the usual hours' meaning, so
        # the Sunday 8 Nov Muhurat session was stepped over and 9 Nov was still measured against 6 Nov)
        prev = day - timedelta(days=1)
        for _ in range(10):
            if had_session("IN", prev):
                break
            prev -= timedelta(days=1)
        now_c, prev_c = official_close.index_closes(day.isoformat()), official_close.index_closes(prev.isoformat())
        special = prev.isoformat() in special_days("IN")
    except Exception:
        return indices, False
    if not now_c or not prev_c:
        return indices, False
    out, changed = [], False
    for i in indices:
        if not isinstance(i, dict):
            out.append(i)
            continue
        n = str(i.get("name") or "").upper()
        a, b = now_c.get(n), prev_c.get(n)
        old = i.get("change_pct")
        new = round((a / b - 1) * 100, 2) if a and b else (None if special else old)
        if new != (round(old, 2) if isinstance(old, (int, float)) else old):
            changed = True
        out.append({**i, "change_pct": new})
    return out, changed


def brief_post(issue: dict, now: datetime | None = None) -> dict | None:
    """A daily Market Brief issue as a post, or None for anything else (a weekly issue, a My Stocks issue, a market that has
    no blog, a day that isn't a date). Only the issue's market-level fields are read: its day, the index closes, the sector
    rotation, the stocks the scan named and the market's closures. Nothing else of the issue is copied."""
    if not isinstance(issue, dict) or issue.get("kind") != "market" or issue.get("weekly") or "uid" in issue:
        return None
    region = issue.get("region")
    if region not in MARKET_NAME:
        return None
    try:
        day = date.fromisoformat(str(issue.get("day") or "")[:10])
    except ValueError:
        return None
    iso, name = day.isoformat(), MARKET_NAME[region]
    fixed, changed = official_changes(region, day, issue.get("indices") or [])
    if changed:
        # LIVE9A-021: the day's changes as the exchange's own index closes give them; the Indices table is drawn again from these figures
        issue = {**issue, "indices": fixed, "sections": [x for x in issue.get("sections") or [] if not (isinstance(x, dict) and x.get("title") == "Indices")]}
    indices = [i for i in issue.get("indices") or [] if isinstance(i, dict) and isinstance(i.get("price"), (int, float)) and i.get("name")]
    moved = [i for i in indices if isinstance(i.get("change_pct"), (int, float))]
    open_day = _open_day(region, day)
    lead = next((i for i in moved if i["name"] == MAIN_INDEX[region]), moved[0] if moved else None)
    blocks: list[dict] = []
    if not open_day:
        why = _holiday(region, day)
        title = f"{name} market brief, {short_day(day)}: market closed"
        summary = f"The {name} market was closed on {long_day(day)}" + (f" ({why})" if why else "") + ", so there are no closing figures for the day."
        blocks.append({"t": "p", "text": summary})
    else:
        title = f"{name} market brief, {short_day(day)}" + (f": {lead['name']} {pct(lead['change_pct'])}" if lead else "")
        if lead:
            bits = [f"{i['name']} {'closed ' if n == 0 else ''}at {level(i['price'], region)} ({pct(i['change_pct'])})" for n, i in enumerate(moved[:2])]
            summary = f"{long_day(day)}: " + ", ".join(bits) + ". Facts, not advice."
        else:
            summary = f"The {name} market brief for {long_day(day)}."
        # O5: every section that lists figures is a table, the app's, the email's and the PDF's own (newsletter/tables.py), written from
        # the issue's stored sections
        blocks.append({"t": "p", "text": f"The {name} market on {long_day(day)}, from the day's closing figures."})
        tabs = _brief_tables(issue)
        idx = next((t for t in tabs if t["title"] == "Indices"), None)
        if idx:
            blocks += [{"t": "h2", "text": "Index closes"}, _table_block(idx, region)]
        rot = next((t for t in tabs if t["title"] == "Sector rotation"), None)
        if rot:
            blocks += [{"t": "h2", "text": "Sector rotation"},
                       {"t": "p", "text": "The rotation chart places each sector in one of four quadrants (leading, weakening, lagging, improving) "
                                          "from its strength against the market and the direction it is moving, on weekly candles. These sectors "
                                          "moved to another quadrant since the session before."},
                       _table_block(rot, region),
                       {"t": "p", "text": [{"a": "Open the rotation chart", "href": ROTATION_PATH[region]}, "."]}]
        both, only = (next((t for t in tabs if t["title"].startswith(p)), None) for p in ("Newly matched Stage 2", "Newly in Stage 2"))
        if both or only:
            group = re.search(r"\(([^)]+)\)\s*$", str((both or only).get("title") or ""))
            blocks += [{"t": "h2", "text": "Stocks newly matching a price rule"},
                       {"t": "p", "text": "A stock is in Stage 2 when its price is above a rising 150-day average. The Supertrend (10, 3) is a "
                                          "trend line built from the average true range. This is a screen of price history"
                                          + (f" over {group.group(1)}" if group else "")
                                          + ", not a view on any company."}]
            if both:
                blocks += [{"t": "h3", "text": "Stage 2 with the price above its Supertrend, newly on the day"}, _table_block(both, region)]
            if only:
                blocks += [{"t": "h3", "text": "Newly in Stage 2, Supertrend not up"}, _table_block(only, region)]
        shut = _section(issue, "Market holiday")
        if shut and shut.get("items"):
            blocks += [{"t": "h2", "text": "Market holiday ahead"}, {"t": "p", "text": str(shut["items"][0].get("text") or "")}]
    # (LIVE2-009: only what this brief has is described: the US brief is the index closes alone, with no rotation and no stock list)
    has = [t["title"] for t in (_brief_tables(issue) if open_day else [])]
    parts = ["A change on the day is measured from the previous session's close."]
    if "Sector rotation" in has:
        parts.append("Sector rotation uses weekly candles.")
    if any(t.startswith(("Newly matched Stage 2", "Newly in Stage 2")) for t in has):
        parts.append("A stock is listed when it newly meets the stated price rule.")
    blocks += [{"t": "details", "title": "How this brief is made", "items": [f"It is built by StratLab's own jobs after the {name} close, from the exchange's daily closing figures. "
                                  + " ".join(parts) + " Nothing here comes from any user's account, and nothing in it is a view on what prices will do."]}]
    return {"slug": brief_slug(region, iso), "kind": "brief", "market": region, "title": title, "summary": summary, "blocks": blocks,
            "day": iso, "published_at": now_iso(now), "indexable": bool(open_day and lead), "gen": BRIEF_GEN}


def _brief_tables(issue: dict) -> list[dict]:
    """The issue's sections as tables; an issue with index figures but no Indices section gets that table from the figures."""
    from .newsletter import tables, write
    sections = [s for s in issue.get("sections") or [] if isinstance(s, dict)]
    if issue.get("indices") and not any(s.get("title") == "Indices" for s in sections):
        sections = write.market_sections({"region": issue.get("region"), "weekly": False, "indices": issue["indices"]})[:1] + sections
    return [t for t in tables.of({**issue, "sections": sections}) if t["kind"] == "table"]


def _table_block(t: dict, region: str) -> dict:
    """A brief table as a post's table block: a stock links to its company page on this site (when it has one), a change keeps its
    arrow and sign, and no link leaves the site."""
    from .newsletter import tables

    def cell(c):
        if not isinstance(c, dict):
            return str(c or "")
        text = tables.plain({**c, "href": None}) if not c.get("href") else str(c.get("t") or "")
        href = c.get("href")
        m = re.search(r"/research/(IN|US)/([^/?#]+)$", str(href or ""))
        path = company_path(m.group(1), m.group(2)) if m else None
        return [{"a": text, "href": path}] if path and text else text
    return {"t": "table", "head": list(t["head"]), "rows": [[cell(c) for c in r] for r in t["rows"]], "align": t["align"]}


def refresh_briefs(issues: list[dict]) -> dict:
    """Brief posts written before BRIEF_GEN (or with no version), written again from their stored issues: the words and tables follow
    the current rules (LIVE2-029: a fix to how a brief is written reached only the days after it, since a day's post was stored once).
    A post keeps its first date and whether an admin hid it. {"updated", "added", "same"}."""
    out = {"updated": 0, "added": 0, "same": 0}
    for issue in issues:
        try:
            at = datetime.fromisoformat(str(issue.get("at"))) if issue.get("at") else None
        except ValueError:
            at = None
        post = brief_post(issue, at)
        if not post:
            continue
        old = get(post["slug"])
        if not old:
            out["added" if add_once(post) else "same"] += 1
            continue
        if int((old.get("body") or {}).get("gen") or 0) >= BRIEF_GEN:
            out["same"] += 1
            continue
        _rewrite(post)
        out["updated"] += 1
    return out


def _rewrite(post: dict) -> None:
    """A stored brief post written again in place: it keeps its first date and whether an admin hid it."""
    row = _row(post)
    _t().update({"title": row["title"], "summary": row["summary"], "body": row["body"], "indexable": row["indexable"],
                 "updated_at": now_iso()}).eq("slug", row["slug"]).execute()


def rewrite_brief(issue: dict) -> bool:
    """A daily brief's post written again from its corrected issue (LIVE15A-001: the stored 18 Nov US post kept the 10:52 ET levels
    after its issue's index figures were set to the day's closes). A day with no post yet gets one. Whether a post was written."""
    try:
        at = datetime.fromisoformat(str(issue.get("at"))) if issue.get("at") else None
    except ValueError:
        at = None
    post = brief_post(issue, at)
    if not post:
        return False
    if not get(post["slug"]):
        return add_once(post)
    _rewrite(post)
    return True


def backfill(issues: list[dict]) -> dict:
    """Posts for stored daily briefs that have none yet (the first run, when the blog opens): {"added", "skipped"}. A post is
    dated by when its issue was built."""
    added = skipped = 0
    for issue in issues:
        try:
            at = datetime.fromisoformat(str(issue.get("at"))) if issue.get("at") else None
        except ValueError:
            at = None
        if save_brief(issue, at):
            added += 1
        else:
            skipped += 1
    return {"added": added, "skipped": skipped}


def week_slug(region: str, day: str) -> str:
    return f"{'india' if region == 'IN' else 'us'}-week-in-review-{day}"


def _ipo_weeks(region: str, start: str, end: str, now: datetime | None = None) -> tuple[list, list]:
    """India's issues that listed between two days, and those that open in the week after `end`, from the IPO tracker's rows:
    names, days and the issue price only (a weekend post is a record of the week, not a view on any issue)."""
    if region != "IN":
        return [], []
    try:
        from . import ipo
        rows = ipo.load("IN")["rows"]
    except Exception:
        return [], []
    nxt_end = (date.fromisoformat(end) + timedelta(days=9)).isoformat()
    listed, opening = [], []
    for r in rows:
        if r.get("market") != "IN" or r.get("social") or r.get("issue_status"):
            continue
        name = clean_text(r.get("name") or r.get("symbol") or "", 120)
        seg = "SME" if str(r.get("segment") or "").upper().startswith("SME") else "Main board"
        lst, opn = str(r.get("listing") or "")[:10], str(r.get("open") or "")[:10]
        if name and start <= lst <= end and not r.get("listing_expected"):
            listed.append([name, seg, short_day(lst), level(r["price"], "IN") if isinstance(r.get("price"), (int, float)) else "–"])
        elif name and end < opn <= nxt_end:
            opening.append([name, seg, short_day(opn), short_day(str(r.get("close") or "")[:10]) if r.get("close") else "–"])
    return sorted(listed, key=lambda x: x[0])[:30], sorted(opening, key=lambda x: x[0])[:30]


def week_post(issue: dict, now: datetime | None = None) -> dict | None:
    """The Saturday weekly Market Brief as a "week in review" post (the blog had nothing new on a weekend): the week's index
    changes, the sectors that changed quadrant over the week, the stocks newly matching the price rule in the week's five
    sessions, India's IPOs that listed that week and those opening the next, and the closures ahead. The same market-level
    fields brief_post reads, never a reader's; None for anything but a weekly market issue."""
    if not isinstance(issue, dict) or issue.get("kind") != "market" or not issue.get("weekly") or "uid" in issue:
        return None
    region = issue.get("region")
    if region not in MARKET_NAME:
        return None
    try:
        day = date.fromisoformat(str(issue.get("day") or "")[:10])
    except ValueError:
        return None
    from .newsletter.content import week_window
    try:
        start, end = week_window(region, day)
    except Exception:
        start, end = (day - timedelta(days=5)).isoformat(), (day - timedelta(days=1)).isoformat()
    iso, name = day.isoformat(), MARKET_NAME[region]
    span = f"{short_day(start)} to {short_day(end)}"
    indices = [i for i in issue.get("indices") or [] if isinstance(i, dict) and isinstance(i.get("price"), (int, float)) and i.get("name")]
    moved = [i for i in indices if isinstance(i.get("change_pct"), (int, float))]
    lead = next((i for i in moved if i["name"] == MAIN_INDEX[region]), moved[0] if moved else None)
    title = f"{name} week in review, {span}" + (f": {lead['name']} {pct(lead['change_pct'])}" if lead else "")
    summary = (f"The {name} market from {long_day(start)} to {long_day(end)}"
               + (f": {lead['name']} closed the week at {level(lead['price'], region)} ({pct(lead['change_pct'])} on the week)" if lead else "")
               + ". Facts, not advice.")
    blocks: list[dict] = [{"t": "p", "text": f"The {name} market's week, {span}, from the week's closing figures. A change on the week is "
                                             "measured from the close of the week before."}]
    tabs = _brief_tables(issue)
    idx = next((t for t in tabs if t["title"] == "Indices"), None)
    if idx:
        blocks += [{"t": "h2", "text": "Index closes on the week"}, _table_block(idx, region)]
    rot = next((t for t in tabs if t["title"] == "Sector rotation"), None)
    if rot:
        blocks += [{"t": "h2", "text": "Sectors that changed quadrant this week"},
                   {"t": "p", "text": "The rotation chart places each sector in one of four quadrants (leading, weakening, lagging, improving) "
                                      "from its strength against the market and the direction it is moving, on weekly candles."},
                   _table_block(rot, region),
                   {"t": "p", "text": [{"a": "Open the rotation chart", "href": ROTATION_PATH[region]}, "."]}]
    both, only = (next((t for t in tabs if t["title"].startswith(p)), None) for p in ("Newly matched Stage 2", "Newly in Stage 2"))
    if both or only:
        blocks += [{"t": "h2", "text": "Stocks newly matching a price rule this week"},
                   {"t": "p", "text": "A stock is in Stage 2 when its price is above a rising 150-day average; the Supertrend (10, 3) is a trend "
                                      "line built from the average true range. A screen of price history, not a view on any company."}]
        if both:
            blocks += [{"t": "h3", "text": "Stage 2 with the price above its Supertrend"}, _table_block(both, region)]
        if only:
            blocks += [{"t": "h3", "text": "Newly in Stage 2, Supertrend not up"}, _table_block(only, region)]
    listed, opening = _ipo_weeks(region, start, end, now)
    if listed or opening:
        blocks.append({"t": "h2", "text": "IPOs"})
        if listed:
            blocks += [{"t": "h3", "text": "Listed this week"},
                       {"t": "table", "caption": f"IPOs that listed in India, {span}", "head": ["Issue", "Segment", "Listed", "Issue price"], "rows": listed}]
        if opening:
            blocks += [{"t": "h3", "text": "Opening next week"},
                       {"t": "table", "caption": "IPOs opening for bids in India in the coming week", "head": ["Issue", "Segment", "Opens", "Closes"], "rows": opening}]
        blocks.append({"t": "p", "text": [{"a": "See every issue in the IPO tracker", "href": "/invest/ipos"}, "."]})
    shut = _section(issue, "Market holiday")
    if shut and shut.get("items"):
        blocks += [{"t": "h2", "text": "Market holiday ahead"}, {"t": "p", "text": str(shut["items"][0].get("text") or "")}]
    blocks.append({"t": "p", "text": ["Test an idea on these markets yourself: ", {"a": "build and backtest a strategy", "href": "/"},
                                      ", or ", {"a": "read the daily briefs", "href": "/blog/briefs"}, "."]})
    blocks.append({"t": "details", "title": "How this review is made",
                   "items": [f"It is built by StratLab's own jobs on Saturday morning from the {name} exchange's closing figures for the week and "
                             "StratLab's IPO tracker. Nothing here comes from any user's account, and nothing in it is a view on what prices will do."]})
    return {"slug": week_slug(region, iso), "kind": "brief", "market": region, "title": title, "summary": summary, "blocks": blocks,
            "day": iso, "published_at": now_iso(now), "indexable": bool(lead), "gen": BRIEF_GEN}


def save_week(issue: dict, now: datetime | None = None) -> bool:
    """Save the Saturday week in review as a post, once (see week_post)."""
    post = week_post(issue, now)
    return add_once(post) if post else False


def save_brief(issue: dict, now: datetime | None = None) -> bool:
    """Save the day's Market Brief as a post, once: True when a post was stored, False for an issue that isn't a daily
    market brief or a day that already has its post."""
    post = brief_post(issue, now)
    return add_once(post) if post else False


# ---------- a note written by hand (markdown) as a research post ----------
_MD_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


def _md_inline(text: str, site: str):
    """A line of markdown text as a block's text: [words](address) on this site becomes a link (the site's own address made a path),
    any other link keeps only its words; ** and ` marks go."""
    text = re.sub(r"(\*\*|__|`)", "", text)
    parts, at = [], 0
    for m in _MD_LINK.finditer(text):
        if m.start() > at:
            parts.append(text[at:m.start()])
        href = m.group(2)
        if site and href.startswith(site):
            href = href[len(site):] or "/"
        parts.append({"a": m.group(1), "href": href} if HREF.match(href) else m.group(1))
        at = m.end()
    if at < len(text):
        parts.append(text[at:])
    return parts if any(isinstance(p, dict) for p in parts) else "".join(parts)


def markdown_blocks(md: str, site: str = "") -> tuple[str, list[dict]]:
    """(title, blocks) from a note in markdown: "# " is the title, "## "/"### " headings, "| a | b |" tables (the row under the head
    of dashes and colons sets each column's side), "- " lists, "> " notes, the rest paragraphs. Only these kinds; cleaned by clean_blocks
    when stored, like every post."""
    title, blocks, para, lines = "", [], [], md.replace("\r", "").split("\n")

    def flush():
        if para:
            blocks.append({"t": "p", "text": _md_inline(" ".join(para), site)})
            para.clear()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        s = ln.strip()
        if not s or s == "---":
            flush()
        elif s.startswith("# ") and not title:
            flush()
            title = s[2:].strip()
        elif s.startswith("### ") or s.startswith("## "):
            flush()
            blocks.append({"t": "h3" if s.startswith("### ") else "h2", "text": s.lstrip("#").strip()})
        elif s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            i -= 1
            if len(rows) >= 2 and all(re.fullmatch(r":?-{3,}:?", c) for c in rows[1]):
                head, spec, body = rows[0], rows[1], rows[2:]
                align = "".join("r" if c.endswith(":") else "l" for c in spec)
                blocks.append({"t": "table", "caption": "", "head": head, "align": align,
                               "rows": [[_md_inline(c, site) for c in r] for r in body]})
        elif s.startswith("- ") or s.startswith("* "):
            flush()
            items = []
            while i < len(lines) and lines[i].strip()[:2] in ("- ", "* "):
                items.append(_md_inline(lines[i].strip()[2:], site))
                i += 1
            i -= 1
            blocks.append({"t": "ul", "items": items})
        elif s.startswith(">"):
            flush()
            blocks.append({"t": "note", "text": _md_inline(s.lstrip("> ").strip(), site)})
        else:
            para.append(s)
        i += 1
    flush()
    return title, blocks
