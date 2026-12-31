"""The outlined boxes of the pages the server draws (the owner, 29 and 30 Dec 2026: "some blocks here are same in other places too so keep everything
consistent", "everything is center aligned"): the same icons, colours, cards, tiles and opening boxes as the app's shared blocks (frontend
components/kit/blocks), as plain HTML and CSS with no script, so a public page stays as quick as it was.

- `boxed(body)`: one rule for every page: a heading and what follows it stand in one outlined card.
- `box(...)`: a box that opens (a `details`): an icon, a name, a line under it and an arrow; what it holds shows under its row at full width.
- `icon(name)`: a drawing on its own small square, one name and colour for one thing (`icon_for`), the same as the app's."""
import re
from html import escape as e

# the app's line drawings (components/kit/blocks/icons.tsx), the ones these pages use; tests/test_page_blocks.py keeps the two the same
ICONS = {
    "pulse": "M3 12h4l3-8 4 16 3-8h4",
    "compass": "M12 3a9 9 0 100 18 9 9 0 000-18zM15 9l-2 5-4 1 2-5z",
    "wallet": "M4 7h15v12H4zM4 7l11-3v3M15 13h4",
    "calendar": "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
    "list": "M9 6h11M9 12h11M9 18h11M4 6h1M4 12h1M4 18h1",
    "warn": "M12 4l9 16H3zM12 10v4M12 17v.5",
    "news": "M4 5h13v14H4zM17 9h3v10h-3M7 9h7M7 13h7",
    "people": "M9 11a3.5 3.5 0 100-7 3.5 3.5 0 000 7zM2.500 20c.7-3.800 3.300-5 6.500-5s5.800 1.200 6.500 5M16 4.500a3.500 3.500 0 010 6.500M18 15.300c2 .7 3.200 2.200 3.500 4.700",
    "doc": "M6 3h9l4 4v14H6zM9 11h7M9 15h7",
    "check": "M4 12l5 5L20 6",
    "bars": "M5 20V10M12 20V4M19 20v-7",
    "line": "M4 17l5-6 4 3 7-8M4 21h16",
    "building": "M5 21V4h9v17M14 9h5v12M8 8h3M8 12h3M8 16h3M3 21h18",
    "coins": "M9 5c3.300 0 6 1.100 6 2.500S12.300 10 9 10 3 8.900 3 7.500 5.700 5 9 5zM3 7.500V12c0 1.400 2.700 2.500 6 2.500M15 10.500c3.300 0 6 1.100 6 2.500s-2.700 2.500-6 2.500S9 14.400 9 13s2.700-2.500 6-2.500zM9 13v4.500c0 1.400 2.700 2.500 6 2.500s6-1.100 6-2.500V13",
    "percent": "M19 5L5 19M7.500 9.500a2 2 0 100-4 2 2 0 000 4zM16.500 18.500a2 2 0 100-4 2 2 0 000 4z",
    "scale": "M12 4v16M7 20h10M5 8h14M5 8l-3 6h6zM19 8l-3 6h6z",
    "info": "M12 3a9 9 0 100 18 9 9 0 000-18zM12 11v5M12 8v.01",
    "clock": "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 2",
    "pie": "M12 3v9h9a9 9 0 11-9-9zM16 3.600A9 9 0 0120.400 8H16z",
    "gift": "M4 9h16v4H4zM6 13h12v8H6zM12 9v12M12 9c-2-5-6-4-5-1.500C7.500 9 12 9 12 9zM12 9c2-5 6-4 5-1.500C16.500 9 12 9 12 9z",
    "receipt": "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
    "swap": "M4 8h14l-4-4M20 16H6l4 4",
    "layers": "M12 3l9 5-9 5-9-5zM3 13l9 5 9-5",
    "question": "M12 3a9 9 0 100 18 9 9 0 000-18zM9.500 9.500a2.500 2.500 0 113.500 2.300c-.6.3-1 .9-1 1.600M12 17v.1",
}
# what a box is about says its drawing and its colour, as in the app (components/kit/blocks/iconFor.ts); the first rule that fits
_RULES = [(re.compile(p, re.I), i, t) for p, i, t in (
    (r"red flag|warning|failed|deepest|debt", "warn", "grey"), (r"dividend", "coins", "green"), (r"subscri|allot|offer document", "gift", "purple"),
    (r"p/e\b", "compass", "purple"), (r"margin", "percent", "blue"), (r"return on", "check", "green"), (r"supertrend|trend|stage|price moves", "line", "orange"),
    (r"profit|revenue|sales|year by year", "bars", "blue"), (r"market (cap|value)|value|worth|price band|issue size|costs?\b|amount|lot\b|face value", "coins", "gold"),
    (r"quarter|calendar|date|listing|bidding|opens|closes|credited|when\b|next results", "calendar", "blue"), (r"filing|document|report|worked out|how ", "doc", "blue"),
    (r"holder|owns?\b|promoter|who\b", "people", "purple"), (r"exchange|industry|type|sector|theme|made up", "layers", "teal"), (r"close|price|vix|index", "line", "blue"),
    (r"large|compare|peer|same", "scale", "teal"), (r"compan|stock|share", "building", "blue"), (r"question", "question", "purple"), (r"\bipos?\b", "gift", "purple"))]
TURN = ('<svg class="kb-turn" width="14" height="9" viewBox="0 0 14 9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M1.5 1.500L7 7l5.500-5.500"/></svg>')


def icon_for(words: str, other: tuple[str, str] = ("list", "grey")) -> tuple[str, str]:
    """(drawing, colour) for the thing `words` names, so one thing has one icon on every page."""
    return next(((i, t) for rx, i, t in _RULES if rx.search(words or "")), other)


def icon(name: str, tint: str = "grey", size: int = 40) -> str:
    """A drawing on its own small square."""
    return (f'<span class="kb-ic" data-tint="{tint}" style="--z:{size}px" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[name]}"/></svg></span>')


def tag(words: str, tint: str = "grey") -> str:
    """A short word or two on a small coloured ground."""
    return f'<span class="kb-tag" data-tint="{tint}">{e(words)}</span>'


def box(title: str, inner: str, *, note: str = "", count="", drawn: tuple[str, str] | None = None, group: str = "", attrs: str = "", heading: str = "b", pane: str = "div") -> str:
    """A box that opens: its icon, its name (in `heading`: "h3" where the name is a heading of the page), a line under it, an arrow. One of a `group`
    is open at a time. What it holds is in the page's own HTML whether it is open or not."""
    i, t = drawn or icon_for(title)
    return (f'<details class="kbx"{f" name={group}" if group else ""}{" " + attrs if attrs else ""}><summary>{icon(i, t)}<span class="kb-words"><{heading}>{e(title)}</{heading}>'
            f'{f"<i>{e(str(count))}</i>" if count else ""}{f"<small>{e(note)}</small>" if note else ""}</span>{TURN}</summary><{pane} class="kb-pane">{inner}</{pane}></details>')


def row(boxes: list[str], n: int = 2) -> str:
    """Boxes side by side, at most `n` to a row (2, 3 or 4), every row full: seven are four and three, never three and an empty place."""
    boxes = [b for b in boxes if b]
    return ('<div class="kbs">' + "".join(b.replace('<details class="kbx"', f'<details class="kbx" style="--s:{s}"', 1) for b, s in zip(boxes, spans(len(boxes), n, 12))) + "</div>") if boxes else ""


def spans(n: int, most: int = 4, parts: int = 12) -> list[int]:
    """How many of a row's `parts` each of `n` tiles or boxes takes, so that every row is full: at most `most` to a row, the longer rows first
    (7 at four: four and three; 9: three rows of three; 5: three and two; 3 at two: two and one)."""
    if n <= 0:
        return []
    rows = -(-n // most)
    short, over = divmod(n, rows)
    return [parts // k for i in range(rows) for k in [short + (1 if i < over else 0)] for _ in range(k)]


# ---------- one rule for every page: a heading and what follows it stand in one card ----------
_TAG = re.compile(r"<!--.*?-->|<(script|style|svg)\b[^>]*>.*?</\1>|<(/?)([a-zA-Z][a-zA-Z0-9]*)((?:\"[^\"]*\"|'[^']*'|[^>\"'])*)>", re.S)
_VOID = {"br", "hr", "img", "input", "link", "meta", "wbr", "source", "col"}


def _tops(body: str) -> list[tuple[int, int, str, str]] | None:
    """The page's outermost elements as (start, end, tag, attributes); None when a tag is left open or closed twice."""
    out, depth, start, first = [], 0, 0, ("", "")
    for m in _TAG.finditer(body):
        if m.group(0).startswith("<!--"):
            continue
        if m.group(1):                                                     # a script, a style or a drawing: one whole piece
            if depth == 0:
                out.append((m.start(), m.end(), m.group(1), ""))
            continue
        tag, attrs = m.group(3).lower(), m.group(4)
        if m.group(2):
            depth -= 1
            if depth < 0:
                return None
            if depth == 0:
                out.append((start, m.end(), *first))
        elif tag in _VOID or attrs.rstrip().endswith("/"):
            if depth == 0:
                out.append((m.start(), m.end(), tag, attrs))
        else:
            if depth == 0:
                start, first = m.start(), (tag, attrs)
            depth += 1
    return out if depth == 0 else None


def boxed(body: str) -> str:
    """Every heading (h2) that stands on the page itself, with what follows it, in one outlined card. A card of its own (one that opens with its heading,
    a section, an article), a source line, the buttons to go on and the links after a section's own block stay outside it. Nothing is added, moved or left
    out: only the card's own tags are put round what was there. A page whose tags don't match is given back as it was."""
    tops = _tops(body) if "<h2" in body else None
    if not tops:
        return body
    cuts, opened, held = [], None, False
    for a, b, tag, attrs in tops:
        cls = f" {m.group(1)} " if (m := re.search(r'class="([^"]*)"', attrs)) else " "
        text = body[a:b]
        own = tag in ("section", "article", "footer", "aside") or re.match(r"<[^>]+>\s*<h2", text) is not None or "data-alone" in attrs
        after = "data-source" in attrs or any(f" {c} " in cls for c in ("ctas", "signin", "pager", "after")) or (" links " in cls and held)
        if opened is not None and (tag == "h2" or own or after):
            cuts.append((opened, a))
            opened, held = None, False
        if tag == "h2":
            opened, held = a, False
        elif opened is not None and tag not in ("p", "script", "style"):
            held = True
    if opened is not None:
        cuts.append((opened, len(body)))
    out, at = [], 0
    for a, b in cuts:
        out += [body[at:a], '<section class="kb-card">', body[a:b], "</section>"]
        at = b
    return "".join(out) + body[at:]


_HOW = re.compile(r'<details class="how(?: card)?"([^>]*)><summary>([^<]*)</summary>(.*?)</details>', re.S)


def opened(body: str) -> str:
    """Every part of a page that opens (a `details` of class "how": how a page is made, what a deck holds) as the same box: its icon, its name, an arrow,
    and what it holds in a pane under it. The words and the marks tests and scripts read (data-...) stay as they were."""
    def one(m: re.Match) -> str:
        i, t = icon_for(m.group(2))
        return (f'<details class="kbx how"{m.group(1)}><summary>{icon(i, t)}<span class="kb-words"><b>{m.group(2)}</b></span>{TURN}</summary>'
                f'<div class="kb-pane">{m.group(3)}</div></details>')
    return _HOW.sub(one, body)


# the app's tokens for boxes (frontend styles.css) and the blocks' own look (components/kit/blocks/blocks.css), what these pages use of them
STYLE = """
:root{--box:#FFFDF8;--box-line:#CFC4A8;--tile:#FAF5EA;--tile-line:#DDD3BD;--press:#857D6A;--on-box:#EDF2FC;--dash:#B9AE96;
--t-blue:#E4EAF7;--t-blue-ink:#1F4FB5;--t-green:#DDF1E8;--t-green-ink:#0F7452;--t-purple:#EEE5F8;--t-purple-ink:#7439A5;--t-gold:#F6EACB;--t-gold-ink:#7A5700;
--t-orange:#F8E7D9;--t-orange-ink:#A0460C;--t-red:#F6E0DE;--t-red-ink:#B23B3B;--t-teal:#DCEDF1;--t-teal-ink:#1C6072;--t-grey:#ECE5D6;--t-grey-ink:#4F4A3F}
@media (prefers-color-scheme:dark){:root{--box:#23211D;--box-line:#4A453B;--tile:#23211D;--tile-line:#3D3930;--press:#7A7365;--on-box:#1B2133;--dash:#5A5446;
--t-blue:#1E2944;--t-blue-ink:#7EA0F0;--t-green:#15302A;--t-green-ink:#3CC48F;--t-purple:#2E2240;--t-purple-ink:#C79BEA;--t-gold:#33290F;--t-gold-ink:#E0B14A;
--t-orange:#3A2416;--t-orange-ink:#E88A4C;--t-red:#3A1F1B;--t-red-ink:#EE7B70;--t-teal:#1B2E33;--t-teal-ink:#7FB8C9;--t-grey:#2A2823;--t-grey-ink:#CFC8B8}}
[data-tint=blue]{--ti:var(--t-blue);--tk:var(--t-blue-ink)}[data-tint=green]{--ti:var(--t-green);--tk:var(--t-green-ink)}[data-tint=purple]{--ti:var(--t-purple);--tk:var(--t-purple-ink)}
[data-tint=gold]{--ti:var(--t-gold);--tk:var(--t-gold-ink)}[data-tint=orange]{--ti:var(--t-orange);--tk:var(--t-orange-ink)}[data-tint=red]{--ti:var(--t-red);--tk:var(--t-red-ink)}
[data-tint=teal]{--ti:var(--t-teal);--tk:var(--t-teal-ink)}[data-tint=grey]{--ti:var(--t-grey);--tk:var(--t-grey-ink)}
.kb-ic{flex:none;display:inline-grid;place-items:center;width:var(--z,40px);height:var(--z,40px);border-radius:10px;background:var(--ti);color:var(--tk)}.kb-ic svg{width:50%;height:50%}
.kb-tag{display:inline-flex;align-items:center;padding:3px 9px;border-radius:7px;background:var(--ti);color:var(--tk);font:600 13px/1.35 var(--sans);white-space:nowrap}
/* a card: a heading and what follows it (page_blocks.boxed). What was a card inside it is a plain part of it */
.kb-card,main>.card,main>.dt,.co>.card,.co-pair>section{background:var(--card);border:1px solid var(--box-line);border-radius:16px;padding:20px;margin:16px 0;min-width:0}
.kb-card>h2,.kb-card>.kb-head h2,.card>h2:first-child,.bhs-top h2,.co h2{margin:0 0 10px;font:600 17px/1.4 var(--sans);letter-spacing:0}
.kb-card>:last-child{margin-bottom:0}.kb-card>p{margin:0 0 12px;max-width:none}
.kb-card .card,.kb-card .dt{background:none;border:0;border-radius:0;padding:0;margin:0}.kb-card .card+.card{margin-top:12px}
.co-price .card{background:none;border:0;border-radius:0;padding:0;margin:0}.kb-card .links,.kb-card ul.dir{margin:0}.kb-card .tbl th:first-child,.kb-card .tbl td:first-child,.kb-card .dt thead th{background:var(--card)}
/* boxes that open: the row of boxes stays as it is, and what one holds shows under its row at full width. A browser without ::details-content opens the box in its place, at full width */
.kbs{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));grid-auto-flow:row dense;gap:12px;min-width:0}.kbx{min-width:0;grid-column:span var(--s,6)}.kbx[open]{grid-column:1/-1}
.kbx>summary{display:flex;align-items:center;gap:12px;height:100%;min-height:68px;padding:12px 16px;border:1px solid var(--box-line);border-radius:14px;background:var(--box);color:var(--ink);cursor:pointer;list-style:none;transition:border-color .16s,background .16s}
.kbx>summary::-webkit-details-marker{display:none}.kbx.how>summary::before,.kbx.how>summary::after{content:none}.kbx>summary:hover{border-color:var(--press)}.kbx>summary:focus-visible{outline:2px solid var(--blue);outline-offset:2px}.kbx[open]>summary{border-color:var(--blue);background:var(--on-box)}
.kb-words{flex:1 1 0;min-width:0}.kb-words>:is(b,h3){display:inline;margin:0;font:600 15px/1.4 var(--sans);color:var(--ink);overflow-wrap:break-word}.kb-words>i{margin-left:7px;font:400 13.5px var(--sans);color:var(--muted)}
.kb-words>small{display:block;font:400 13.5px/1.45 var(--sans);color:var(--muted)}.kb-words>small::first-letter{text-transform:uppercase}.kb-turn{flex:none;color:var(--muted);transition:transform .2s}[open]>summary>.kb-turn{transform:rotate(180deg)}
.kb-pane{margin-top:12px;padding:20px;border:1px solid var(--blue);border-radius:16px;background:var(--card);min-width:0}.kb-pane>:first-child{margin-top:0}.kb-pane>:last-child{margin-bottom:0}.kb-pane .card{background:none;border:0;padding:0;margin:0}.kb-pane>h2{margin:0 0 10px;font:600 17px/1.4 var(--sans);letter-spacing:0}
.kb-pane>p:only-child{color:var(--ink-2)}
@supports selector(::details-content){.kbs>.kbx{display:contents}.kbs>.kbx>summary{grid-column:span var(--s,6)}.kbs>.kbx::details-content{display:none}.kbs>.kbx[open]::details-content{display:block;grid-column:1/-1;min-width:0;content-visibility:visible}.kbs .kb-pane{margin-top:0}}
main>.kbx,article>.kbx,.kb-card>.kbx{margin:12px 0}main td a:not([class]){font-weight:600;text-decoration:none}main td a:not([class]):hover{text-decoration:underline}
/* rows and links as boxes, each on one middle line */
.links a{min-height:44px;padding:6px 14px;border:1px solid var(--tile-line);border-radius:12px;background:var(--tile);color:var(--ink-2);font-weight:500}.links a:hover{border-color:var(--press)}
div.links{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,240px),1fr));gap:10px}div.links a{min-height:48px;line-height:1.35}
ul.dir li{border-color:var(--tile-line);background:var(--tile)}ul.dir li:hover{border-color:var(--press)}
/* the site's links at the foot: one box, then what the site is */
main{padding-bottom:28px}main>:last-child{margin-bottom:0}footer.site{border:0;margin-top:0}footer.site .in{padding-top:0}.fbox{display:flex;flex-wrap:wrap;gap:0 26px;padding:10px 20px;margin:0 0 16px;border:1px solid var(--box-line);border-radius:16px;background:var(--card)}
footer.site .fbox nav{display:contents}footer.site .fbox a{display:inline-flex;align-items:center;min-height:44px;padding:0;text-decoration:none;color:var(--muted)}footer.site .fbox a:hover{color:var(--ink);text-decoration:underline}footer.site p{max-width:none}
.nav nav a[aria-current]{color:var(--ink);font-weight:600;box-shadow:inset 0 -2px var(--blue)}.nav details.menu nav a[aria-current]{box-shadow:none;background:var(--on-box)}
/* on paper nothing can be pressed: what every box holds is printed under its name */
@media print{.kbs,.kbs>.kbx{display:block!important}.kbs>.kbx{margin-bottom:12px}.kbx::details-content{display:block!important;content-visibility:visible!important}}
@media (max-width:900px){.kbs>.kbx{--s:6!important}.kbs>.kbx:last-child:nth-child(odd){--s:12!important}}
@media (max-width:640px){.kbs{grid-template-columns:minmax(0,1fr);gap:10px}.kbs>.kbx,.kbs>.kbx:last-child:nth-child(odd){--s:1!important}.kbx>summary{min-height:62px;padding:10px 13px}.kb-pane,.kb-card,main>.card,main>.dt,.co>.card,.co-pair>section{padding:14px}.fbox{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));padding:6px 14px}}
"""
