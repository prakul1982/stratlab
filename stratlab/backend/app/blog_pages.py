"""The blog's public pages and its admin routes (BLOG-1).

/blog (newest first, paged), /blog/briefs, /blog/research, /blog/<slug> and /blog/feed.xml are real HTML (and an Atom feed)
drawn here from the rows in app.blog_posts, so a crawler reads the words; the site's host forwards /blog* to the API
(frontend/vercel.json) the way it does /stocks. They wear the same header, footer, type and colours as the company pages
(stock_pages), and each post carries its title and description, the canonical address on the site, Open Graph and Twitter
tags, an Article in JSON-LD (headline, dates, author and publisher), a "facts, not advice" line, links to the company pages
and the app, and the posts before and after it. A post that is not indexable is served with noindex and left out of the
lists, the sitemap and the feed; a post an admin has hidden answers 404. Nothing is kept in memory: a page reads its rows.

The admin routes (/admin/blog...) list the posts, show or hide one, add posts for the stored daily briefs, and run the
research generator (blog_research.py) in the background."""
import re
import threading
from datetime import datetime, timezone
from html import escape as e
from urllib.parse import urlencode
from xml.sax.saxutils import escape as xml

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import BaseModel

from . import admin, ads, blog, blog_research, blog_tidy, page_blocks, stock_pages as sp
from .config import settings
from .responses import err, ok
from .titles import page_title

router = APIRouter(tags=["blog"], include_in_schema=False)
admin_router = APIRouter(tags=["admin"])

# a post is fixed once published and a list grows by a post or two a day, so the host keeps a page a day (SEO-1: cold responses took
# 0.6 to 1.8 s, which Google counts against crawling a site); a post an admin hides is gone from the public within that day. The
# feed is read by programs that poll it, so it stays at ten minutes.
CACHE = sp.CACHE_CONTROL
FEED_CACHE = "public, max-age=300, s-maxage=600, stale-while-revalidate=600"
# LIVE1B-082: the lists of posts change every trading day (a new brief), so the site's cache keeps them minutes, not the day a post's page is kept: a
# brief in the sitemap and the feed was missing from /blog and /blog/briefs for as long as the old list was held
LIST_CACHE = "public, max-age=60, s-maxage=600, stale-while-revalidate=600"
FACTS = "Facts, not advice. Data and method for research and education; not investment advice or a recommendation about any security."
KIND_NAME = {"brief": "Market brief", "research": "Research"}
TITLES = {None: ("Blog: daily market briefs and research from market data",       # the page's name; page_title adds the brand
                 "Daily India and US market briefs and research built from StratLab's own data: index closes, sector rotation, strategy tests, IPO "
                 "listings and SIPs. Facts and method, not advice."),
          "brief": ("Daily market briefs for India and the US",
                    "Each trading day's India and US market brief: index closes, sector rotation and stocks newly matching a price rule, built after "
                    "the close from market data. Facts, not advice."),
          "research": ("Research from StratLab's own data",
                       "Research posts built from StratLab's own data: classic strategies across markets after costs, IPO listing days and SIP against "
                       "lump sum, each with its data, period, method and limits.")}
PATHS = {None: "/blog", "brief": "/blog/briefs", "research": "/blog/research"}

STYLE = """
/* PUB-2: one content width for a post and a list (the page's own 960 px column, as a company page has), text and tables alike */
.blog-eyebrow{font-size:13px;color:var(--muted);margin:0 0 4px}.blog-eyebrow a{color:var(--muted)}
.byline{font-size:14px;color:var(--muted);margin:2px 0 4px}
.facts{font-size:13.5px;color:var(--muted);margin:0 0 22px}
article h2{margin-top:32px}article h3{font-family:var(--serif);font-weight:600;font-size:17px;margin:20px 0 6px}
article p,article li{max-width:none}article>p,article li{font-size:16px;line-height:1.6}article ul{padding-left:20px}article li{margin:5px 0}
.btbl{overflow-x:auto;margin:12px 0 18px;border:1px solid var(--line);border-radius:12px;background:var(--card)}
.btbl table{font-size:14px}.btbl caption{text-align:left;padding:10px 14px 2px;font-size:13px;color:var(--muted)}
.btbl th,.btbl td{text-align:right;white-space:nowrap;padding:9px 10px;vertical-align:middle}.btbl .l{text-align:left}
.btbl th[scope=row],.btbl thead th:first-child{text-align:left;position:static;background:transparent;min-width:0;white-space:nowrap}
.btbl thead th{font-weight:600;color:var(--ink-2);vertical-align:bottom}.btbl td small.sub,.btbl th small.sub{display:block;font-weight:400;font-size:12.5px;color:var(--muted)}
.btbl tr:last-child td,.btbl tr:last-child th{border-bottom:0}
.pg-all{position:absolute;width:1px;height:1px;opacity:0;pointer-events:none}.pg-btn{display:none}
@media (max-width:640px){.pg-all:not(:checked)~.btbl.paged tbody.pg-more{display:none}.pg-btn{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;margin:0 0 16px;border:1px solid var(--line-2);border-radius:999px;font-size:14px;font-weight:600;cursor:pointer}.pg-all:checked~.pg-btn{display:none}.pg-all:focus-visible~.pg-btn{outline:2px solid var(--ink);outline-offset:2px}}
.btbl.fx table{table-layout:fixed;min-width:880px}.btbl.fx td,.btbl.fx tbody th{overflow:hidden;text-overflow:ellipsis}
article ul.kpis{list-style:none;padding:0;margin:14px 0 8px;display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.kpis li{margin:0;padding:12px 14px;background:var(--card);border:1px solid var(--line);border-radius:12px;display:grid;grid-template-rows:auto 1fr auto;gap:2px}
.kpis b{font-size:26px;line-height:1.2;font-weight:600;white-space:nowrap}.kpis span{font-size:14px;line-height:1.35;color:var(--ink-2)}
article .kpis small{font-size:12.5px;line-height:1.35;color:var(--muted)}
.hbars{margin:14px 0 18px;padding:14px 16px;background:var(--card);border:1px solid var(--line);border-radius:12px}.hbars figcaption{font-size:13px;color:var(--muted);margin:0 0 8px}
.hbars .key{display:flex;flex-wrap:wrap;gap:4px 18px;margin:0 0 10px;font-size:13px;color:var(--ink-2)}.hbars ul{list-style:none;margin:0;padding:0}
.hbars li{display:grid;grid-template-columns:minmax(84px,150px) 1fr auto;align-items:center;gap:12px;margin:0;padding:5px 0;font-size:14px}
.hbars .track{display:flex;gap:2px;height:14px}.hbars .seg{display:block;height:100%;min-width:3px;border-radius:3px}
.hbars .sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:6px}.hbars .n{display:flex;gap:14px;font-variant-numeric:tabular-nums;min-width:96px;justify-content:flex-end}
.seg.one,.sw.one{background:var(--blue)}.seg.two,.sw.two{background:var(--orange)}.seg.none,.sw.none{background:repeating-linear-gradient(135deg,var(--line-2) 0 2px,var(--card) 2px 4px);box-shadow:inset 0 0 0 1px var(--line-2)}
/* R11: a bar chart of one figure per row (blog.hbar_html): the label, the bar on one scale with a zero line when a figure is below zero, the figure */
.hb{margin:14px 0 18px;padding:14px 16px;background:var(--card);border:1px solid var(--line);border-radius:12px}.hb figcaption{font-size:13px;color:var(--muted);margin:0 0 10px}
.hb ul{list-style:none;margin:0;padding:0}.hb li{display:grid;grid-template-columns:minmax(120px,32%) minmax(0,1fr) 92px;align-items:center;gap:12px;margin:0;padding:6px 0;font-size:14px;line-height:1.3}
.hb .track{position:relative;display:block;height:16px;border-radius:4px;background:var(--chip)}.hb .bar{position:absolute;top:0;bottom:0;border-radius:4px;background:var(--blue)}
.hb .bar.neg{background:var(--orange)}.hb .zero{position:absolute;top:-4px;bottom:-4px;width:0;border-left:2px solid var(--ink-2)}
.hb .n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:600}.hb .n.none{font-weight:400;color:var(--muted)}
.hb .hb-note{margin:8px 0 0;font-size:13px;color:var(--muted)}
.btbl.wrap td,.btbl.wrap th{white-space:normal;text-align:left;line-height:1.45}.btbl.wrap th[scope=row]{white-space:normal;min-width:9em}
.btbl.nw th[scope=row]{white-space:normal;min-width:11em;line-height:1.35}
article details.how{margin:22px 0 8px}article details.how ul{margin:4px 0 8px}
/* VR5-007: on a phone the four columns of a results table fit the screen (the rule set's name wraps, the figures are a size down and
   closer): at 390px the 140px name column pushed "Difference" and its figures past the edge, cut off */
@media (max-width:640px){.btbl table{font-size:13px}.btbl th,.btbl td{padding:8px 5px}.btbl th[scope=row],.btbl thead th:first-child{min-width:0}.btbl caption{padding-inline:8px}}
@media (max-width:640px){.btbl.wide table,.btbl.wide tbody,.btbl.wide caption{display:block}.btbl.wide thead{display:none}
.btbl.wide tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px 10px;padding:10px 12px;border-bottom:1px solid var(--line)}.btbl.wide tr:last-child{border-bottom:0}
.btbl.wide th[scope=row]{grid-column:1/-1;padding:0;border:0;font-size:14px}.btbl.wide td{padding:0;border:0;text-align:left;white-space:normal;min-width:0}
.btbl.wide td::before{content:attr(data-l);display:block;font-size:12px;color:var(--muted)}.btbl.wide td:empty{display:none}
.btbl.wide td:nth-child(6){grid-column:span 2}.btbl.wide.fx table{min-width:0}.btbl.wide.fx td{overflow:visible}}
/* VR6-007: a table of three or four columns stays a table on a phone and must fit it: its headers, its row names and its caption wrap
   (only a figure keeps to one line); at 390px "Lump sum" and the last column of the subscription table ran past the edge, cut off, with no cue.
   VR6-008: four figures to a card across, not three and an orphan (the four checks). VR6-009: an odd last tile takes its row */
@media (max-width:640px){.btbl:not(.wide) thead th,.btbl:not(.wide) tbody th,.btbl caption{white-space:normal}.btbl:not(.wide) thead th{vertical-align:bottom}
.btbl.wide.w4 tr{grid-template-columns:repeat(4,minmax(0,1fr))}
/* VR6-019: in a card, a figure sits at the foot of its cell, so a label that wraps to three lines does not leave the figure beside it higher than the others */
.btbl.wide td{display:flex;flex-direction:column;justify-content:flex-end}.btbl.wide.top td{justify-content:flex-start}.kpis li:last-child:nth-child(odd){grid-column:1/-1}}
/* VR7-002: a market's section is a fold. A window over 640px draws it open, as the plain heading and table it was (a browser without ::details-content
   draws it closed and a tap opens it); a phone shows the ten markets as ten lines, one opens at a time, and every figure stays in the page */
@media (min-width:641px){details.mk::details-content{content-visibility:visible}details.mk>summary{display:block;pointer-events:none;cursor:default;list-style:none}details.mk>summary::-webkit-details-marker{display:none}details.mk>summary .n{display:none}}
@media (max-width:640px){details.mk{margin:10px 0;background:var(--card);border:1px solid var(--line);border-radius:12px}
details.mk>summary{display:flex;align-items:center;gap:10px;min-height:56px;padding:6px 14px;cursor:pointer;list-style:none}details.mk>summary::-webkit-details-marker{display:none}
details.mk>summary h2{margin:0;font-size:18px;flex:1}details.mk>summary .n{font-size:13px;color:var(--muted)}
details.mk>summary::before{content:"";flex:none;width:9px;height:9px;margin-left:2px;border-right:2px solid var(--blue);border-bottom:2px solid var(--blue);transform:rotate(-45deg);transition:transform .15s}details.mk[open]>summary::before{transform:rotate(45deg)}
details.mk>summary:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:12px}
/* VR7-005: a rule set's name in a card and the crumb links ("Blog", "Research") were 17px tall to tap: 45px by padding with a negative margin, so no line moves */
.btbl.wide th[scope=row] a{display:inline-block;padding:14px 0;margin:-14px 0}article>p>a:only-child{display:inline-block;padding:14px 0;margin:-14px 0}.blog-eyebrow a{display:inline-block;padding:14px 4px;margin:-14px -4px}
details.mk>p{margin:0;padding:0 14px 6px}details.mk .btbl{margin:0;border:0;border-top:1px solid var(--line);border-radius:0 0 12px 12px}}
.picks{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin:18px 0}.picks form.find{flex:1 1 260px;margin:0}
.tabs{display:inline-flex;flex-wrap:wrap;gap:2px;padding:3px;border:1px solid var(--press);border-radius:12px;background:var(--box)}.tabs a{display:inline-flex;align-items:center;min-height:44px;padding:4px 14px;border-radius:9px;text-decoration:none;font-weight:600;font-size:14px;color:var(--ink-2)}
.tabs a:hover{color:var(--ink)}.tabs a[aria-current=page]{background:var(--ink);color:var(--on-ink)}
ul.posts{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px}ul.posts li{margin:0;display:grid}ul.posts .s2{grid-column:span 2}ul.posts .s3{grid-column:span 3}ul.posts .s6{grid-column:1/-1}
a.post{text-decoration:none;color:var(--ink);background:var(--box);border:1px solid var(--box-line);border-radius:14px;padding:16px}ul.posts a.post{display:flex;flex-direction:column;gap:8px}
a.post:hover{border-color:var(--press);color:var(--ink)}a.post .kind{font-size:13.5px;color:var(--muted)}a.post .top{display:flex;align-items:center;gap:10px}a.post .when{margin-left:auto;white-space:nowrap}
a.post h2{font:600 16px/1.4 var(--sans);letter-spacing:0;margin:0;color:var(--ink)}a.post p{margin:0;color:var(--ink-2);font-size:14px;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
a.newest{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);align-items:center;gap:20px 40px;padding:24px;margin:0 0 12px;border-radius:16px;background:var(--card)}a.newest:not(:has(.bl)){grid-template-columns:minmax(0,1fr)}
a.newest .w{display:flex;flex-wrap:wrap;align-items:center;gap:10px 12px}a.newest .w>:is(h2,p){flex:1 0 100%}a.newest h2{font:600 clamp(20px,2.2vw,26px)/1.25 var(--serif);letter-spacing:-.01em}
.bl{margin:0;min-width:0;--c:var(--up)}.bl[data-dir=down]{--c:var(--down)}.bl svg{display:block;width:100%;height:150px}.bl .l{fill:none;stroke:var(--c);stroke-width:2;vector-effect:non-scaling-stroke}.bl .a{fill:var(--c);opacity:.12}.bl figcaption{margin-top:8px;font-size:13px;color:var(--muted)}
@media (max-width:900px){ul.posts li{grid-column:span 3!important}ul.posts li:last-child:nth-child(odd){grid-column:1/-1!important}a.newest{grid-template-columns:minmax(0,1fr)}}@media (max-width:640px){ul.posts li{grid-column:1/-1!important}.tabs{width:100%}.tabs a{flex:1;justify-content:center;padding:4px 8px}a.newest{padding:16px}}
.pager{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:24px 0 8px}
.pager a{display:inline-flex;align-items:center;min-height:44px;padding:6px 14px;border:1px solid var(--press);border-radius:10px;text-decoration:none;font-weight:600;color:var(--ink);background:none}
.more{margin-top:28px}.more ul{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-wrap:wrap;gap:8px}
.more a{display:inline-flex;align-items:center;min-height:44px;padding:4px 14px;border:1px solid var(--tile-line);border-radius:12px;text-decoration:none;background:var(--tile);color:var(--ink-2);font-weight:500}
@media (max-width:640px){.hb{padding:12px}.hb li{grid-template-columns:minmax(0,1fr) 92px;gap:4px 10px}.hb .k{grid-column:1/-1}}
@media (max-width:640px){.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.kpis b{font-size:22px}.hbars li{grid-template-columns:1fr auto;gap:2px 10px}.hbars .k{grid-column:1/-1}.hbars{padding:12px}}
"""


def _site() -> str:
    return settings.PUBLIC_SITE_URL


def _shorten(text: str, n: int = 158) -> str:
    """A description for search results: at most `n` characters, cut at a word."""
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def _when(v) -> str:
    try:
        return blog.short_day(str(v)[:10])
    except ValueError:
        return ""


def _kind_line(p: dict) -> str:
    where = blog.MARKET_NAME.get(p.get("market") or "")
    return KIND_NAME.get(p["kind"], "Post") + (f" · {where}" if where else "")


def _feed_link() -> str:
    return f'<link rel="alternate" type="application/atom+xml" title="StratLab blog" href="{_site()}/blog/feed.xml">\n'


def _crumbs(*items: tuple[str, str]) -> dict:
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": n, "name": name, "item": url} for n, (name, url) in enumerate([("StratLab", _site() + "/"), *items], 1)]}


def _html(body: str, status: int = 200, headers: dict | None = None) -> HTMLResponse:
    return HTMLResponse(body, status_code=status, headers=headers or {"Cache-Control": CACHE})


def _unavailable() -> HTMLResponse:
    """The posts can't be read right now: a page a visitor can read, never cached, and 503 so a crawler tries again."""
    body = sp._page(sp._head(page_title("The blog is busy"), "The blog can't be read right now.", _site() + "/blog", robots="noindex,follow"), None,
                    '<h1>The blog is busy</h1><p class="muted">Please try again in a minute.</p>', src="blog")
    return HTMLResponse(body, status_code=503, headers={"Retry-After": "120", "Cache-Control": "no-store"})


def _not_found(what: str = "post") -> HTMLResponse:
    body = sp._page(sp._head(page_title("Page not found"), "That blog page doesn't exist.", _site() + "/blog", f"<style>{STYLE}</style>", robots="noindex,follow"), None,
                    f'<h1>That {e(what)} isn\'t here</h1><p class="muted">It may have been moved or taken down.</p>'
                    '<div class="ctas"><a class="btn" href="/blog">All blog posts</a><a class="btn ghost" href="/blog/briefs">Market briefs</a></div>', src="blog")
    return HTMLResponse(body, status_code=404, headers={"Cache-Control": "public, max-age=60, s-maxage=60"})


# ---------- the lists ----------
def _page_no(raw) -> int:
    try:
        return max(1, min(blog.MAX_PAGE, int(str(raw or "1")[:4])))
    except ValueError:
        return 1


def _market_no(raw) -> str | None:
    return str(raw or "").strip().upper() if str(raw or "").strip().upper() in blog.MARKET_NAME else None


def _words(raw) -> str:
    """The words looked for: letters, digits and plain marks, at most 60."""
    return " ".join(re.sub(r"[^\w\s&.,:'+-]", " ", str(raw or "")).split())[:60]


def _at(kind: str | None, market: str | None = None, find: str = "", page: int = 1) -> str:
    """The address of a list: its kind, then the market, the words looked for and the page when they are not the usual ones."""
    q = [(k, v) for k, v in (("q", find), ("m", (market or "").lower()), ("page", page if page > 1 else "")) if v]
    return PATHS[kind] + ("?" + urlencode(q) if q else "")


def _tabs(kind: str | None, market: str | None = None, find: str = "") -> str:
    """The line over the posts (30 Dec 2026, the approved picture 113): find a post, the kind of post, the market. Plain links and one form: no script."""
    kinds = "".join(f'<a href="{e(_at(k, market, find))}"' + (' aria-current="page"' if k == kind else "") + f">{label}</a>"
                    for k, label in ((None, "All posts"), ("brief", "Market briefs"), ("research", "Research")))
    places = "".join(f'<a href="{e(_at(kind, m, find))}"' + (' aria-current="page"' if m == market else "") + ("" if m is None else ' rel="nofollow"') + f">{label}</a>"
                     for m, label in ((None, "Both markets"), ("IN", "India"), ("US", "US")))
    keep = f'<input type="hidden" name="m" value="{market.lower()}">' if market else ""
    return (f'<div class="picks"><form class="find" action="{PATHS[kind]}" method="get" role="search"><label class="skip" for="q">Find a post</label>'
            f'<input id="q" name="q" type="search" value="{e(find)}" placeholder="Find a post" autocomplete="off">{keep}<button class="btn ghost" type="submit">Find</button></form>'
            f'<nav class="tabs" aria-label="Blog sections">{kinds}</nav><nav class="tabs" aria-label="Market">{places}</nav></div>')


_CLOSED = re.compile(r"^(?:.*?: )?(.+?) closed at ([\d,]+(?:\.\d+)?) \(([+\u2212-]?[\d.]+)%\)")


def _closed(r: dict) -> tuple[str, float, float] | None:
    """(the index, its close, its day's change in percent) as a daily brief's own summary gives them; None for any other post."""
    m = _CLOSED.search(str(r.get("summary") or "")) if r.get("kind") == "brief" else None
    try:
        return (m.group(1), float(m.group(2).replace(",", "")), float(m.group(3).replace("\u2212", "-"))) if m else None
    except ValueError:
        return None


def _drawn(r: dict) -> tuple[str, str]:
    """A post's drawing and colour: a week in review a calendar, a day's brief a pulse in the colour of the day, a study the layers."""
    if r.get("kind") != "brief":
        return "layers", "purple"
    got = _closed(r)
    return ("pulse", "red" if got[2] < 0 else "green") if got else ("calendar", "orange")


def _brief_line(rows: list[dict]) -> str:
    """The index's closes from the briefs themselves, oldest first, as one line with its highest and lowest close named; "" with fewer than eight days."""
    got = [c for c in (_closed(r) for r in rows) if c]
    pts = [v for name, v, _ in reversed(got) if name == got[0][0]] if got else []
    if len(pts) < 8:
        return ""
    lo, hi = min(pts), max(pts)
    at = [(i / (len(pts) - 1) * 400, 8 + (hi - v) / ((hi - lo) or 1) * 104) for i, v in enumerate(pts)]
    path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in at)
    num = lambda v: f"{v:,.2f}"                     # noqa: E731
    return (f'<figure class="bl" data-dir="{"up" if pts[-1] >= pts[0] else "down"}"><svg viewBox="0 0 400 120" preserveAspectRatio="none" role="img" '
            f'aria-label="{e(got[0][0])} over the last {len(pts)} briefs, from {num(pts[0])} to {num(pts[-1])}"><path class="a" d="{path} L400 120 L0 120 Z"/><path class="l" d="{path}"/></svg>'
            f'<figcaption>{e(got[0][0])}, the last {len(pts)} briefs. Highest close {num(hi)}, lowest {num(lo)}</figcaption></figure>')


def _card_text(r: dict) -> str:
    """A post's line on the list: the summary without what the card already says. A brief's title holds its day, and the page's own
    lead says "Facts, not advice", so the card kept neither "Tuesday 27 October 2026:" nor a "Facts, not advice." on every post
    (VR4-010). The summary itself, in full, stays the post's description and the feed's."""
    t = re.sub(r"\s*Facts, not advice\.$", "", str(r.get("summary") or ""))
    if r.get("kind") == "brief":
        t = re.sub(r"^[A-Z][a-z]+day \d{1,2} [A-Z][a-z]+ \d{4}: ", "", t)
    return t


def list_page(kind: str | None, page: int, market: str | None = None, find: str = "") -> HTMLResponse:
    site, path = _site(), PATHS[kind]
    rows, total = blog.listing(kind, market, page, find)
    pages = max(1, -(-total // blog.PER_PAGE))
    if page > pages or (page > 1 and not rows):
        return _not_found("page")
    canonical = site + path + (f"?page={page}" if page > 1 else "")
    name, desc = TITLES[kind]
    title = page_title(f"{name} (page {page})" if page > 1 else name)
    # the newest market brief stands first as a large card with its index's line; every other post is a card, three to a row
    first, line = None, ""
    if page == 1 and not find and kind != "research":
        briefs = blog.listing("brief", market, 1)[0]
        first = next((r for r in briefs if _closed(r)), None)
        if first:
            line = _brief_line(blog.listing("brief", first.get("market"), 1)[0] + blog.listing("brief", first.get("market"), 2)[0])
    rest = [r for r in rows if not first or r["slug"] != first["slug"]]
    big = ""
    if first:
        big = (f'<a class="post newest" href="/blog/{e(first["slug"])}"><span class="w">{page_blocks.tag("Newest market brief, " + blog.MARKET_NAME.get(first.get("market") or "", ""), "blue")}'
               f'<span class="kind">{e(_when(first["published_at"]))}</span><h2>{e(first["title"])}</h2><p>{e(_shorten(_card_text(first), 220))}</p>'
               f'<span class="btn ghost">Read it</span></span>{line}</a>')
    cards = "".join(
        f'<li class="s{n}"><a class="post" href="/blog/{e(r["slug"])}"><span class="top">{page_blocks.icon(*_drawn(r), 36)}<span class="kind">{e(_kind_line(r))}</span>'
        f'<span class="kind when">{e(_when(r["published_at"]))}</span></span>'
        f'<h2>{e(r["title"])}</h2><p>{e(_shorten(_card_text(r), 220))}</p></a></li>' for r, n in zip(rest, page_blocks.spans(len(rest), 3, 6)))
    pager = ""
    links = []
    if page > 1:
        links.append(f'<a rel="prev" href="{e(_at(kind, market, find, page - 1))}">Newer posts</a>')
    if page < pages:
        links.append(f'<a rel="next" href="{e(_at(kind, market, find, page + 1))}">Older posts</a>')
    if links:
        pager = f'<nav class="pager" aria-label="Pages">{"".join(links)}</nav>'
    rel = (f'<link rel="prev" href="{site}{path}{"?page=%d" % (page - 1) if page > 2 else ""}">\n' if page > 1 else "") \
        + (f'<link rel="next" href="{site}{path}?page={page + 1}">\n' if page < pages else "")
    ld = sp._ld([{"@context": "https://schema.org", "@type": "Blog", "name": "StratLab blog", "url": site + "/blog", "inLanguage": "en",
                  "publisher": {"@type": "Organization", "name": "StratLab", "url": site + "/"}},
                 _crumbs(("Blog", site + "/blog"), *([(TITLES[kind][0], site + path)] if kind else []))])
    intro = {None: "Daily market briefs and research built from StratLab's own data. Every post gives its data, its period and its method.",
             "brief": "Each trading day's India and US market brief, written after the close from market data.",
             "research": "Research built from StratLab's own data, each with its data source, period, method and limits."}[kind]
    body = (f'<h1>{"StratLab blog" if kind is None else KIND_NAME[kind] + "s" if kind == "brief" else "Research"}</h1><p class="muted">{e(intro)} Facts, not advice.</p>'
            + _tabs(kind, market, find) + big
            + (f'<ul class="posts">{cards}</ul>' if cards else "" if big else '<p class="muted">No post has those words in its title.</p>' if find else
               '<p class="muted">No posts yet. The first market brief is written after the next close.</p>')
            + pager)
    # a list cut to a market or to words looked for is the same posts again: read by a visitor, kept out of search results
    head = sp._head(title, desc, canonical, f"{_feed_link()}{rel}{ld}<style>{STYLE}</style>", robots="noindex,follow" if market or find else "index,follow")
    return _html(sp._page(head, None, body, src="blog"), headers={"Cache-Control": LIST_CACHE})


# ---------- one post ----------
def post_page(slug: str) -> HTMLResponse:
    post = blog.get(slug)
    if not post or not post.get("published") or not blog.shown(post):
        now = blog_tidy.weekly_now(slug)
        if now:
            return RedirectResponse(f"/blog/{now}", status_code=301, headers={"Cache-Control": CACHE})
        return _not_found()
    src = (post.get("body") or {}).get("src")
    if slug.startswith(blog_research.THEME_PREFIX) and isinstance(src, dict) and blog_research.theme_problem(src):
        return _not_found()                 # a theme post with no layers to chart, or a headline for a name: nothing is there (LIVE6-003)
    site = _site()
    canonical = f"{site}/blog/{post['slug']}"
    indexable = bool(post.get("indexable"))
    before, after = blog.neighbours(post) if indexable else (None, None)
    published, modified = str(post["published_at"]), str(post["updated_at"])
    title = page_title(post["title"])
    desc = _shorten(post["summary"])
    blocks = (post.get("body") or {}).get("blocks") or []
    art = {"@context": "https://schema.org", "@type": "Article", "headline": post["title"][:110], "description": desc,
           "datePublished": published, "dateModified": modified, "inLanguage": "en", "url": canonical,
           "mainEntityOfPage": {"@type": "WebPage", "@id": canonical}, "image": [site + "/og-image.png"],
           "author": {"@type": "Organization", "name": "StratLab", "url": site + "/"},
           "publisher": {"@type": "Organization", "name": "StratLab", "url": site + "/",
                         "logo": {"@type": "ImageObject", "url": site + "/icon-512.png"}}}
    crumbs = _crumbs(("Blog", site + "/blog"), (KIND_NAME[post["kind"]] + ("s" if post["kind"] == "brief" else ""), site + PATHS[post["kind"]]), (post["title"], canonical))
    extra = (_feed_link() + f'<meta property="article:published_time" content="{e(published)}">'
             f'<meta property="article:modified_time" content="{e(modified)}"><meta property="article:author" content="StratLab">\n'
             + sp._ld([art, crumbs]) + f"<style>{STYLE}</style>")
    robots = "index,follow" if indexable else "noindex,follow"
    changed = _when(modified) != _when(published)
    where = blog.MARKET_NAME.get(post.get("market") or "")
    more = [("/stocks", "Companies"), ("/library", "Strategy library"), ("/new", "Test a trading idea on past prices")]
    if post["kind"] == "brief":
        more = [(blog.ROTATION_PATH.get(post["market"], "/research/rotation"), "Sector rotation chart"), ("/blog/briefs", "All market briefs")] + more
    else:
        more = [("/blog/research", "More research")] + more
    nav = ""
    if before or after:
        nav = ('<nav class="pager" aria-label="Earlier and later posts">'
               + (f'<a rel="prev" href="/blog/{e(before["slug"])}">&larr; {e(_shorten(before["title"], 70))}</a>' if before else "<span></span>")
               + (f'<a rel="next" href="/blog/{e(after["slug"])}">{e(_shorten(after["title"], 70))} &rarr;</a>' if after else "<span></span>") + "</nav>")
    body = (f'<article><p class="blog-eyebrow"><a href="/blog">Blog</a> · <a href="{PATHS[post["kind"]]}">{e(KIND_NAME[post["kind"]])}{"s" if post["kind"] == "brief" else ""}</a>'
            f'{" · " + e(where) if where else ""}</p><h1>{e(post["title"])}</h1>'
            f'<p class="byline">By StratLab · <time datetime="{e(published)}">Published {e(_when(published))}</time>'
            + (f' · <time datetime="{e(modified)}">Updated {e(_when(modified))}</time>' if changed else "") + "</p>"
            f'<p class="facts" data-shared>{e(FACTS)}</p>' + blog.blocks_html(blocks)
            + '<section class="more" aria-label="More on StratLab"><h2>More on StratLab</h2><ul>'
            + "".join(f'<li><a href="{e(h)}">{e(t)}</a></li>' for h, t in more) + "</ul></section>" + nav + "</article>")
    head = sp._head(title, desc, canonical, extra, robots=robots, og_type="article")
    # AS1: a market brief and a theme post are each one template filled in with the day's or the theme's figures, so their words are
    # template wording and they carry no ad; a research post written for its one subject is counted (ads.enough_content)
    template = post["kind"] == "brief" or str(post.get("slug") or "").startswith(blog_research.THEME_PREFIX)
    page = ads.add_to_page(sp._page(head, None, body, template=template, src="blog"), "blog")        # ADS-1: as the page is sent; unchanged while ads are off
    return _html(page, headers={"Cache-Control": CACHE, **({} if indexable else {"X-Robots-Tag": "noindex, follow"})})


# ---------- the feed ----------
def feed_xml() -> str:
    site = _site()
    rows = blog.feed_rows()
    updated = max((str(r["updated_at"]) for r in rows), default=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    items = "".join(
        f'<entry><title>{xml(r["title"])}</title><link href="{xml(site + "/blog/" + r["slug"])}" rel="alternate" type="text/html"/>'
        f'<id>{xml(site + "/blog/" + r["slug"])}</id><published>{xml(str(r["published_at"]))}</published><updated>{xml(str(r["updated_at"]))}</updated>'
        f'<summary type="text">{xml(r["summary"])}</summary><category term="{xml(r["kind"])}"/></entry>' for r in rows)
    return ('<?xml version="1.0" encoding="utf-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom"><title>StratLab blog</title>'
            "<subtitle>Daily market briefs and research from StratLab's own data. Facts, not advice.</subtitle>"
            f'<link href="{site}/blog/feed.xml" rel="self" type="application/atom+xml"/><link href="{site}/blog" rel="alternate" type="text/html"/>'
            f"<id>{site}/blog</id><updated>{xml(updated)}</updated><author><name>StratLab</name><uri>{site}/</uri></author>"
            f"<rights>StratLab. Facts, not advice.</rights>{items}</feed>\n")


# ---------- routes ----------
def _safely(fn, *a):
    try:
        return fn(*a)
    except Exception as ex:                 # the posts can't be read: said to the visitor, never a raw error
        print("blog page failed:", type(ex).__name__, str(ex)[:160])
        return _unavailable()


@router.get("/blog", response_class=HTMLResponse)
@router.get("/blog/", response_class=HTMLResponse)
def blog_index(page: str = "1", m: str = "", q: str = ""):
    return _safely(list_page, None, _page_no(page), _market_no(m), _words(q))


@router.get("/blog/briefs", response_class=HTMLResponse)
@router.get("/blog/briefs/", response_class=HTMLResponse)
def blog_briefs(page: str = "1", m: str = "", q: str = ""):
    return _safely(list_page, "brief", _page_no(page), _market_no(m), _words(q))


@router.get("/blog/research", response_class=HTMLResponse)
@router.get("/blog/research/", response_class=HTMLResponse)
def blog_research_list(page: str = "1", m: str = "", q: str = ""):
    return _safely(list_page, "research", _page_no(page), _market_no(m), _words(q))


@router.get("/blog/feed.xml")
def blog_feed():
    try:
        return Response(feed_xml(), media_type="application/atom+xml", headers={"Cache-Control": FEED_CACHE})
    except Exception as ex:
        print("blog feed failed:", type(ex).__name__, str(ex)[:160])
        return Response("The feed can't be read right now.", status_code=503, media_type="text/plain", headers={"Retry-After": "120", "Cache-Control": "no-store"})


@router.get("/blog/{slug}", response_class=HTMLResponse)
@router.get("/blog/{slug}/", response_class=HTMLResponse)
def blog_post(slug: str):
    if not blog.valid_slug(slug):
        return _not_found()
    return _safely(post_page, slug)


# ---------- admin ----------
@admin_router.get("/admin/blog")
def admin_blog(_=Depends(admin.admin_profile)):
    """The posts (newest first, without their words), the last research run and the month it next runs for. Each theme post says whether
    its figures were worked out under older theme rules (`stale_figures`), and a published post the public site answers "not found" for (a
    theme post with no layers to chart: post_page) says so (`not_shown`) and isn't counted as on the site (lane upd1: Admin counted it, from
    its flag alone, while visitors got a 404)."""
    from . import blog_tidy
    rows = blog.admin_rows(2000)                   # (R210: the counts are of every post; they were of the newest 200)
    try:
        srcs = blog.theme_sources()
    except Exception as e:                         # the list still shows; the theme posts' notes are left out
        print("admin blog: theme figures not read:", type(e).__name__, str(e)[:100])
        srcs = {}
    for r in rows:
        src = srcs.get(r.get("slug"))
        r["stale_figures"] = bool(src) and blog_research.stale_figures(src)
        r["not_shown"] = bool(r.get("published")) and (not blog.shown(r) or (bool(src) and bool(blog_research.theme_problem(src))))
    try:
        tidy = blog_tidy.words()
    except Exception as e:                         # the list still shows without the tidy-up's line
        print("admin blog: the tidy-up's last run not read:", type(e).__name__, str(e)[:100])
        tidy = None
    run = blog_research.last_run()                 # (a post hidden because its theme has too little to compare is no problem of the run's)
    run = {**run, "problems": [p for p in run.get("problems") or [] if ": hidden, " not in str(p)]} if run else run
    return ok({"posts": rows[:200], "run": run, "running": blog_research._lock.locked(), "site": _site(), "tidy": tidy,
               "counts": {"posts": len(rows), "shown": sum(1 for r in rows if r.get("published") and r.get("indexable") and not r["not_shown"]),
                          "hidden": sum(1 for r in rows if not r.get("published")), "not_indexed": sum(1 for r in rows if not r.get("indexable"))}})


class Shown(BaseModel):
    published: bool


@admin_router.post("/admin/blog/posts/{slug}/published")
def admin_blog_show(slug: str, req: Shown, _=Depends(admin.admin_profile)):
    """Publish (true) or unpublish (false) a post. An unpublished post answers 404 and leaves the list, the sitemap and the feed."""
    row = blog.set_published(slug, req.published)
    if not row:
        err(404, "no_post", "That post isn't there.")
    from . import blog_tidy
    blog_tidy.note_hidden(slug, not req.published)            # R210: the daily tidy-up never undoes what was chosen here
    return ok({"slug": slug, "published": bool(row["published"])})


@admin_router.post("/admin/blog/research")
def admin_blog_research(_=Depends(admin.admin_profile)):
    """Write the research posts from the app's data now, in the background (a minute or so)."""
    if blog_research._lock.locked():
        return ok({"started": False, "running": True})
    threading.Thread(target=blog_research.generate, daemon=True, name="blog-research").start()
    return ok({"started": True, "running": True})


class ThemeDraft(BaseModel):
    q: str
    region: str = "IN"


@admin_router.post("/admin/blog/theme")
def admin_blog_theme(req: ThemeDraft, profile=Depends(admin.admin_profile)):
    """Draft a research post from a theme's deep dive: what its data shows that is notable (a layer's margin far from the others', a big move
    over three years) where it shows something, else its layers' figures (R15, owner: "did you remove the blog button for me too?": the
    button is on every theme with figures now). The post is stored hidden: the owner reads it in the list above and publishes it by hand.
    Nothing is published here."""
    from .intel import routes as R, theme_routes
    r, theme, m, _ = R.theme_map(profile, req.region, req.q)
    m = theme_routes.checked(r, theme, m, wait=True)
    from .intel import theme_data
    dive = theme_data.build(r, theme, m, theme_routes.sources(r, theme))
    return ok(blog_research.draft_theme_post({**dive, "map_at": m.get("generated_at")}, theme, r, notable_only=False))


class Note(BaseModel):
    slug: str
    markdown: str
    summary: str
    market: str | None = "IN"
    published: bool = False


@admin_router.post("/admin/blog/note")
def admin_blog_note(req: Note, _=Depends(admin.admin_profile)):
    """Store a note the owner approved (a research note written in markdown) as a research post: its "# " line is the title, its
    headings, paragraphs, tables and lists become the post's blocks, cleaned like every post (links only to this site, no advice words).
    Stored hidden unless `published`; a second call with the same slug updates the words and keeps the first date."""
    title, blocks = blog.markdown_blocks(req.markdown, _site())
    if not title or not blocks:
        err(400, "bad_note", "A note needs a '# ' title and some text.")
    said = blog_research.advice_words({"title": title, "summary": req.summary, "blocks": blocks})
    if said:
        err(400, "advice_words", f"The note has advice wording ({said}); it isn't stored.")
    try:
        result = blog.upsert_research({"slug": req.slug, "kind": "research", "market": req.market, "title": title, "summary": req.summary,
                                       "blocks": blocks, "published": req.published})
    except ValueError as ex:
        err(400, "bad_note", str(ex))
    if req.published:
        blog.set_published(req.slug, True)
    return ok({"slug": req.slug, "result": result, "url": f"{_site()}/blog/{req.slug}", "blocks": len(blocks)})


@admin_router.post("/admin/blog/briefs")
def admin_blog_briefs(_=Depends(admin.admin_profile)):
    """Add posts for the daily Market Briefs already stored (the newest 60 of each market) that have none yet."""
    from .newsletter import job
    issues = [i for r in ("IN", "US") for i in job.recent("market", r, 60) if not i.get("weekly")]
    return ok(blog.backfill(issues))
