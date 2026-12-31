"""seo208: the pieces the public data pages share (the IPO pages, a company's sub-pages, the daily market pages): one page frame (the
site's header, footer and fonts, from stock_pages), sortable tables that need no app script, the questions a page answers with their
FAQPage structured data, the dated source line, a rupee amount with its dollar figure, and a small bounded cache of drawn pages.

Every page here is drawn on the server from data StratLab already stores: nothing is fetched to draw one, nothing runs on a timer.
Facts only: no word on whether to buy or sell anything."""
import re
import threading
import time
from datetime import date
from html import escape as e

from fastapi import APIRouter
from fastapi.responses import Response

from . import stock_pages as sp
from .config import settings
from .intel.net import TTLCache
from .page_blocks import icon, icon_for, spans
from .titles import page_title

# drawn pages, kept a few minutes: a crawler walking every IPO or every company's dividends reads each page's data once a while, and
# a listing day's crowd on one IPO page is one draw (ideas207 A1: "a short edge cache to absorb spikes"). Bounded by count and size.
_kept = TTLCache(max_items=800, max_bytes=24 * 1024 * 1024)
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()

# a word that would read as a view on a stock: never in a page these modules draw (tests read every page for them)
ADVICE = sp.ADVICE_WORDS
GMP_NOTE = ("No grey market premium is shown. It is an unofficial price quoted outside the exchanges, with no filing or record "
            "behind it, so it isn't a fact StratLab can check.")


def kept(key: str, ttl: float, build):
    """`build()`'s answer, drawn once for `ttl` seconds; two asks at once wait for one draw. A None answer is not kept."""
    hit = _kept.get(key)
    if hit is not None:
        return hit
    with _locks_guard:
        if len(_locks) > 4000:
            _locks.clear()
        one = _locks.setdefault(key, threading.Lock())
    with one:
        hit = _kept.get(key)
        if hit is not None:
            return hit
        got = build()
        if got is not None:
            _kept.set(key, got, ttl)
        return got


def forget() -> None:
    """Every kept page dropped (tests; a job that changed what the pages read)."""
    _kept._d.clear()
    _kept.bytes = 0


# ---------- words and numbers ----------
def day(iso) -> str:
    """"23 Dec 2026" for an ISO day (or time); "" for anything else."""
    return sp._date(iso)


def day_long(iso) -> str:
    """"Wednesday 23 December 2026"."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return ""
    return f"{d:%A} {d.day} {d:%B %Y}"


def inr(v, digits: int = 2) -> str:
    """A rupee price with Indian grouping: "₹1,40,250.00"; "–" for none."""
    v = sp._num(v)
    if v is None:
        return "–"
    from .email_kit import inr as fmt
    return fmt(v, digits).replace("Rs", "₹")


def crore(v, digits: int = 2) -> str:
    """An amount in ₹ crore: "₹1,234.50 crore", "₹2.10 lakh crore"; "–" for none."""
    v = sp._num(v)
    if v is None:
        return "–"
    if abs(v) >= 1e5:
        return f"₹{v / 1e5:,.2f} lakh crore"
    sign = "−" if v < 0 else ""
    whole, _, frac = f"{abs(v):.{digits}f}".partition(".")
    return f"{sign}₹{sp._inr_group(float(whole))}{'.' + frac if frac and digits else ''} crore"


def number(v, digits: int = 2) -> str:
    """A figure in a table with Indian grouping: "2,013.53"; "–" for none."""
    v = sp._num(v)
    if v is None:
        return "–"
    whole, _, frac = f"{abs(v):.{digits}f}".partition(".")
    return ("−" if v < 0 else "") + sp._inr_group(float(whole)) + ("." + frac if frac else "")


def count(v) -> str:
    """A count of shares or people with Indian grouping: "1,70,00,000"."""
    v = sp._num(v)
    return "–" if v is None else sp._inr_group(round(v))


def pct(v, sign: bool = False) -> str:
    v = sp._num(v)
    if v is None:
        return "–"
    s = f"{abs(v):,.2f}%"
    return ("+" if v > 0 else "−" if v < 0 else "") + s if sign else ("−" + s if v < 0 else s)


def times(v) -> str:
    """"4.16 times"; "–" for none."""
    v = sp._num(v)
    return "–" if v is None else f"{v:,.2f} times"


def direction(v) -> str:
    """The data-dir a change's cell carries: up (green ▲) or down (red ▼), "" for none or flat."""
    v = sp._num(v)
    return "up" if v and v > 0 else "down" if v and v < 0 else ""


def change(v) -> str:
    """A change with its arrow: "▲ 5.46%", "▼ 8.44%" (the arrow and colour are the house's: green up, red down)."""
    v = sp._num(v)
    if v is None:
        return "–"
    arrow = "▲ " if v > 0 else "▼ " if v < 0 else ""
    return f'<span data-dir="{direction(v)}">{arrow}{abs(v):,.2f}%</span>'


_fx: dict = {"at": 0.0, "v": None}


def usd_rate(today: str | None = None) -> dict | None:
    """The newest stored rupees a dollar (SBI's TT buying rate, else RBI's reference rate), as money_fx keeps it: {rate, on, source};
    None when nothing is stored. Read from the store only, never fetched; kept ten minutes."""
    if time.time() - _fx["at"] < 600:
        return _fx["v"]
    try:
        from . import money_fx
        got = money_fx.rate_on(money_fx.load("USD"), today or date.today().isoformat())
    except Exception:
        got = None
    _fx.update(at=time.time(), v=got)
    return got


def forget_fx() -> None:
    _fx.update(at=0.0, v=None)


def usd_of_crore(v) -> str:
    """The dollar figure beside an amount in ₹ crore, " (about $144 million)", from the stored rate; "" without one."""
    v, fx = sp._num(v), usd_rate()
    if v is None or not fx:
        return ""
    dollars = v * 1e7 / fx["rate"]
    if abs(dollars) >= 1e9:
        text = f"${abs(dollars) / 1e9:,.2f} billion"
    elif abs(dollars) >= 1e6:
        text = f"${abs(dollars) / 1e6:,.1f} million"
    else:
        text = f"${abs(dollars):,.0f}"
    return f" (about {'−' if dollars < 0 else ''}{text})"


def usd_of_rupees(v) -> str:
    """The dollar figure beside a rupee amount: " (about $176)"; "" without a stored rate."""
    v, fx = sp._num(v), usd_rate()
    if v is None or not fx:
        return ""
    return f" (about ${v / fx['rate']:,.0f})"


def fx_line() -> str:
    """The sentence that says which rate the dollar figures use; "" when none is stored."""
    fx = usd_rate()
    if not fx:
        return ""
    src = "SBI's TT buying rate" if not fx.get("fallback") else "the RBI reference rate"
    return f"Dollar figures at {src} of ₹{fx['rate']:,.2f} a dollar on {day(fx['on'])}."


def clean(text) -> str:
    """Text from an exchange or a filing for a page: one line, no word that reads as advice (it is left out, never reworded)."""
    t = " ".join(str(text or "").split())
    return "" if ADVICE.search(t) else t


# ---------- blocks ----------
def table(caption: str, head: list[tuple[str, str]], rows: list[list], *, cls: str = "", sort: bool = True, stack: bool = True,
          label: str | None = None) -> str:
    """A table of `rows`, each a list of cells: a cell is its HTML, or (HTML, sort value) where the shown text doesn't sort right
    (a date, an amount in words). `head`: (label, "l" for a left-aligned text column or "" for a figure). With `sort`, each heading
    is a button that sorts the rows (/stocks/sort.js, no app script; the table reads whole without it). With `stack`, a phone shows
    each row as a card of label and value (the theme pages' .cotbl[data-stack])."""
    ths = "".join(f'<th scope="col"{" class=l" if a == "l" else ""}>'
                  + (f'<button type="button" data-sort="{k}">{e(t)}</button>' if sort else e(t)) + "</th>" for k, (t, a) in enumerate(head))
    trs = []
    for r in rows:
        tds = []
        for k, c in enumerate(r):
            html, v = (c if isinstance(c, tuple) else (c, None))
            a = head[k][1] if k < len(head) else ""
            attrs = f' data-label="{e(head[k][0])}"' if k and k < len(head) else ""
            attrs += ' class="l"' if a == "l" else ""
            attrs += f' data-v="{e(str(v))}"' if v is not None else ""
            tds.append(f"<td{attrs}>{html}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    data = (" data-stack" if stack else "") + (" data-sortable" if sort else "")
    return (f'<div class="cotbl dt {cls}"{data} tabindex="0" role="region" aria-label="{e(label or caption)}"><table>'
            f'<caption class="skip">{e(caption)}</caption><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>')


def facts_list(items: list[tuple[str, str]]) -> str:
    """Key facts as a list of label and value (HTML values), two or three to a row on a wide screen."""
    items = [(k, v) for k, v in items if v and v != "–"]
    rows = "".join(f'<div class="s{n}"><dt>{e(k)}</dt><dd>{v}</dd>{icon(*icon_for(k), 36)}</div>' for (k, v), n in zip(items, spans(len(items), 3, 6)))
    return f'<dl class="kf">{rows}</dl>' if rows else ""


def faq(items: list[tuple[str, str]], heading: str) -> tuple[str, list[dict]]:
    """(the questions block, its FAQPage structured data), word for word the same; ("", []) for none."""
    items = [(q, a) for q, a in items if q and a and not ADVICE.search(a)]
    return sp.faq_html(items, heading).replace(f"<h2>Questions about {e(heading)}</h2>", f"<h2>{e(heading)}</h2>", 1) if items else "", sp.faq_ld(items)


def source(text: str, as_of: str | None = None) -> str:
    """The dated source line every page ends its data with."""
    when = f" As of {e(as_of)}." if as_of else ""
    return f'<p class="small muted" data-source>Source: {e(text)}.{when} Facts, not advice.</p>'


def links(items: list[tuple[str, str]], label: str) -> str:
    rows = "".join(f'<a href="{e(h)}">{e(t)}</a>' for h, t in items if h)
    return f'<nav class="links" aria-label="{e(label)}">{rows}</nav>' if rows else ""


STYLE = ("<style>"
         # (30 Dec 2026) each key fact is a tile of its own, its icon beside it, every row full; two to a row on a phone where they fit
         ".kf{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin:16px 0}.kf div{display:grid;grid-template-columns:auto minmax(0,1fr);align-content:center;gap:0 12px;min-width:0;padding:12px 14px;"
         "border:1px solid var(--tile-line);border-radius:12px;background:var(--tile)}.kf .s2{grid-column:span 2}.kf .s3{grid-column:span 3}.kf .s6{grid-column:1/-1}.kf .kb-ic{grid-column:1;grid-row:1/3;align-self:center}.kf dt,.kf dd{grid-column:2}"
         ".dt tbody tr:last-child,.dt tbody tr:last-child>*{border-bottom:0!important}"
         ".kf dt{font-size:13.5px;color:var(--muted)}.kf dd{margin:2px 0 0;font-weight:600;font-size:16px;overflow-wrap:anywhere}"
         "@media (max-width:900px){.kf{grid-template-columns:repeat(2,minmax(0,1fr))}.kf div{grid-column:auto!important}.kf div:last-child:nth-child(odd){grid-column:1/-1!important}}@media (max-width:480px){.kf{grid-template-columns:1fr;gap:10px}.kf div{padding:11px 12px}}"
         ".dt{margin:12px 0;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:4px 12px;max-height:min(78vh,760px);overflow:auto}"
         ".dt table{font-size:14.5px}.dt thead th{position:sticky;top:0;background:var(--card);z-index:1;vertical-align:bottom}"
         ".dt th button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:4px;min-height:44px;font-weight:600;color:var(--ink-2)}"
         ".dt th button:focus-visible{outline:2px solid var(--blue);outline-offset:2px;border-radius:4px}"
         ".dt th[aria-sort=ascending] button::after{content:'▴'}.dt th[aria-sort=descending] button::after{content:'▾'}"
         ".dt td{white-space:nowrap}.dt td.l,.dt th.l{text-align:left}.dt td:first-child{white-space:normal;min-width:150px;font-weight:500}"
         ".dt [data-dir=up]{color:var(--up)}.dt [data-dir=down]{color:var(--down)}.dt td .muted{font-size:13px;font-weight:400}"
         "[data-dir=up]{color:var(--up)}[data-dir=down]{color:var(--down)}"
         ".links a{min-height:44px}"
         ".dt.narrow td:first-child{min-width:0}@media (max-width:640px){.dt.narrow table{font-size:13.5px}.dt.narrow th,.dt.narrow td{padding:9px 5px}}"
         ".lede{font-size:16px;max-width:72ch;color:var(--ink-2)}.stage{display:inline-block;border-radius:999px;padding:2px 12px;font-size:13.5px;"
         "font-weight:600;border:1px solid var(--line-2);background:var(--chip);color:var(--ink)}.stage[data-s=open]{border-color:var(--up);color:var(--up)}"
         ".signin{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between}.signin p{margin:0;max-width:60ch}"
         # a phone: the block still fits the screen and scrolls inside (a long list of cards never runs the page on for screens)
         "@media (max-width:640px){.dt,.cotbl.dt[data-stack]{max-height:min(74vh,640px);overflow:auto;padding:4px 14px}.dt[data-stack] td:first-child{font-weight:600}}"
         "</style>")


# the tables' sorting: a heading button sorts its column (numbers by data-v when given, else the text's number, else the text), and
# again the other way. Served from /stocks/sort.js (the site's own script, as the content policy allows), deferred; nothing else.
SORT_JS = """(function(){function v(td){if(!td)return"";var d=td.getAttribute("data-v");if(d!==null&&d!==""&&!isNaN(+d))return +d;
var t=td.textContent.replace(/[₹$,%×\\s]|crore|times/g,"").replace("−","-");return t!==""&&!isNaN(+t)?+t:td.textContent.trim().toLowerCase()}
document.querySelectorAll("[data-sortable] table").forEach(function(tb){tb.querySelectorAll("th button[data-sort]").forEach(function(b){
b.addEventListener("click",function(){var k=+b.getAttribute("data-sort"),th=b.parentNode,asc=th.getAttribute("aria-sort")!=="ascending",
body=tb.tBodies[0],rows=[].slice.call(body.rows);rows.sort(function(x,y){var a=v(x.cells[k]),c=v(y.cells[k]);
var n=typeof a==="number"&&typeof c==="number"?a-c:String(a).localeCompare(String(c));return asc?n:-n});
rows.forEach(function(r){body.appendChild(r)});tb.querySelectorAll("th").forEach(function(h){h.removeAttribute("aria-sort")});
th.setAttribute("aria-sort",asc?"ascending":"descending")})})})})();"""
SORT_JS_V = __import__("hashlib").sha1(SORT_JS.encode()).hexdigest()[:8]

router = APIRouter(tags=["public pages"])


@router.get("/stocks/sort.js", include_in_schema=False)
def sort_js():
    """The public data pages' table sorting (seo208), addressed by its hash in the page so it is kept long."""
    return Response(SORT_JS, media_type="text/javascript", headers={"Cache-Control": "public, max-age=86400, s-maxage=604800"})


def page(title: str, desc: str, canonical: str, body: str, *, ld: list[dict] | None = None, robots: str = "index,follow",
         src: str = "data", sign_in: str | None = None, sortable: bool = True) -> str:
    """A whole page: the site's head (the title with the site's name after it: titles.page_title; description, canonical, robots), this kit's style, the structured
    data, the site's header and footer, and the sorting script when a table sorts."""
    extra = (sp._ld(ld) if ld else "") + STYLE
    html = sp._page(sp._head(page_title(title), desc, canonical, extra, robots=robots), sign_in, body, src=src)
    if sortable and "data-sortable" in body:
        html = html.replace("</body>", f'<script src="/stocks/sort.js?v={SORT_JS_V}" defer></script></body>', 1)
    return html


def crumbs(trail: list[tuple[str, str]]) -> tuple[str, dict]:
    """(the breadcrumb line, its BreadcrumbList) for [(name, path)], the last being the page itself."""
    site = settings.PUBLIC_SITE_URL
    line = " › ".join(f'<a href="{e(a)}">{e(n)}</a>' for n, a in trail[:-1]) + (" › " if len(trail) > 1 else "") + e(trail[-1][0])
    ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": a if a.startswith("http") else site + a}
        for i, (n, a) in enumerate([("StratLab", site + "/")] + trail)]}
    return f'<p class="small muted" data-crumbs>{line}</p>', ld


def missing(title: str, text: str, back: list[tuple[str, str]], tab: str | None = None) -> str:
    """A 404 page for an address with nothing to draw: said plainly, kept out of search results (no canonical), with the ways on."""
    body = (f"<h1>{e(title)}</h1><p class=\"lede\">{e(text)}</p>" + links(back, "Where to go instead"))
    return page(tab or title, text, settings.PUBLIC_SITE_URL + "/", body, robots="noindex,follow", sortable=False)


def headers(ttl: int) -> dict:
    """The site's cache: a person's browser five minutes at most, the edge `ttl`, then one stale answer while it reads again."""
    return {"Cache-Control": f"public, max-age={min(300, ttl)}, s-maxage={ttl}, stale-while-revalidate=3600"}


SLUG_DROP = re.compile(r"\b(?:limited|ltd|private|pvt)\b\.?", re.I)


def slug(name: str) -> str:
    """An address part from a name: "Bonfiglioli Transmissions Limited" → "bonfiglioli-transmissions"; "M. K. Sons" → "m-k-sons"."""
    t = SLUG_DROP.sub(" ", str(name or "")).lower().replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t[:70].rstrip("-") or "issue"
