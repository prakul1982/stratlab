"""The brief's pictures (pictures.of) as an email draws them (Release 241, picture 82): table cells with a colour and a width, which every mail client shows
in both themes, with nothing to run and no image to block. Each part also has its plain-text lines, for a client that shows only those.

The words and figures are the part's own, the same strings the Briefs page prints; only lengths are worked out here."""
from html import escape

from .. import email_kit as kit
from ..email_kit import SANS, Block, L

_COLOR = {"up": ("c-up", "f-up", L["up"]), "down": ("c-down", "f-down", L["down"]), "flat": ("c-muted", "f-muted", L["muted"])}
SPARK_W, SPARK_H = 20, 22             # columns in a stock's last months, and their greatest height in pixels


def _table(inner: str, style: str = "") -> str:
    return f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="{style}">{inner}</table>'


def _part(title: str, note: str, inner: str, text: list[str]) -> Block:
    """One part: a line over it, its name, a note, and what it draws."""
    name = f'<p class="c-ink" style="margin:0;font:600 16px/1.4 {SANS};color:{L["ink"]}">{escape(title)}</p>' if title else ""
    under = f'<p class="c-muted" style="margin:0;font:13px/1.5 {SANS};color:{L["muted"]}">{escape(note)}</p>' if note else ""
    html = (f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" class="bd" style="border-top:1px solid {L["line"]}"><tr>'
            f'<td style="padding:16px 0 14px">{name}{under}<div style="font-size:1px;line-height:8px">&nbsp;</div>{inner}</td></tr></table>')
    return Block(html, "\n".join(([f"\n{title}"] if title else []) + ([note] if note else []) + text))


def _figure(text: str, tone: str, size: int = 14) -> str:
    cls, _, col = _COLOR[tone]
    return f'<span class="{cls}" style="font:600 {size}px/1.4 {SANS};color:{col};white-space:nowrap">{escape(text)}</span>'


def _fill(width: float, cls: str, col: str, h: int, edge: str = "") -> str:
    """A cell of plain colour, `width` percent wide. The space inside keeps it open in the clients that shut an empty cell."""
    return f'<td class="{cls}" width="{width:.1f}%" bgcolor="{col}" style="width:{width:.1f}%;height:{h}px;font-size:1px;line-height:{h}px;background:{col};{edge}">&nbsp;</td>'


def _name(name: str, href: str | None, small: str = "") -> str:
    s = f' <span class="c-muted" style="font-weight:400;font-size:12px;color:{L["muted"]}">{escape(small)}</span>' if small else ""
    return f'<span class="c-ink" style="font:14px/1.4 {SANS};color:{L["ink"]}">{kit._a(href, name)}{s}</span>'


def indices(p: dict) -> Block:
    """Each index with its move, and a rule from its year's lowest level to its highest with a mark where the close stands."""
    cells, text = [], []
    for i, c in enumerate(p["cells"]):
        rule = ""
        if "at" in c:
            at = max(0.0, min(100.0, c["at"] * 100)) * 0.96
            rule = (_table("<tr>" + (_fill(at, "f-line", L["line"], 5) if at >= 0.5 else "") + _fill(4, "f-ink", L["ink"], 5)
                           + (_fill(96 - at, "f-line", L["line"], 5) if at <= 95.5 else "") + "</tr>", "margin:8px 0 4px"))
        under = f'<div class="c-muted" style="font:12px/1.4 {SANS};color:{L["muted"]}">{escape(c["under"])}</div>' if c.get("under") else ""
        cells.append(f'<td class="stack" width="{100 // len(p["cells"][:3])}%" valign="top" style="padding:0 {16 if (i + 1) % 3 else 0}px 12px 0">'
                     f'<div class="c-muted" style="font:13px/1.4 {SANS};color:{L["muted"]}">{escape(c["name"])}</div>'
                     f'<div class="c-ink" style="font:600 20px/1.3 {SANS};color:{L["ink"]}">{escape(c["level"])}</div>'
                     f'<div>{_figure(c["text"], c["tone"]) if c["text"] else ""}</div>{rule}{under}</td>')
        year = f"; 52 weeks {c['low']} to {c['high']}" if "at" in c else ""
        text.append(f"{c['name']}: {c['level']}" + (f" {c['text']}" if c["text"] else "") + (f" ({c['under']}{year})" if c.get("under") else ""))
    rows = "".join("<tr>" + "".join(cells[i:i + 3]) + "</tr>" for i in range(0, len(cells), 3))
    return Block(_table(rows), "\n".join(text))


def breadth(p: dict) -> Block:
    total = p["up"] + p["down"] + p["same"] or 1
    band = "".join(_fill(n / total * 100, cls, col, 14, f"border-left:2px solid {L['card']};" if i else "")
                   for i, (n, cls, col) in enumerate([(p["up"], "f-up bd-card", L["up"]), (p["same"], "f-muted bd-card", L["muted"]), (p["down"], "f-down bd-card", L["down"])]) if n)
    return _part(p["title"], p.get("note") or "", _table(f"<tr>{band}</tr>"), [])


def bars(p: dict) -> Block:
    """Names, each with a bar as long as its move and its figure: the industries, and who moved the market."""
    most = max((abs(r["v"]) for r in p["rows"]), default=0) or 1
    body, text, gap = "", [], p.get("gap")
    for i, r in enumerate(p["rows"]):
        long = max(1.5, abs(r["v"]) / most * 100)
        _, cls, col = _COLOR[r["tone"]]
        top = "padding-top:12px" if gap and i == gap else "padding-top:5px"
        small = f"{r['n']}" if r.get("n") else r.get("move") or ""
        body += (f'<tr><td width="42%" valign="middle" style="{top};padding-bottom:5px;padding-right:10px">{_name(r["name"], r.get("href"), small)}</td>'
                 f'<td width="34%" valign="middle" style="{top};padding-bottom:5px">'
                 + _table("<tr>" + _fill(long, cls, col, 11, "border-radius:2px;") + (f'<td width="{100 - long:.1f}%"></td>' if long < 99.5 else "") + "</tr>")
                 + f'</td><td width="24%" align="right" valign="middle" style="{top};padding-bottom:5px;padding-left:8px">{_figure(r["text"], r["tone"])}</td></tr>')
        text.append(f"- {r['name']}: {r['text']}" + (f" ({small}{' companies' if r.get('n') else ''})" if small else ""))
    return _part(p["title"], p.get("note") or "", _table(body), text)


def stage2(p: dict) -> Block:
    """Each stock newly in Stage 2 with its last months of closes as a row of small columns, its price and its move."""
    from .pictures import spark_heights
    body, text = "", []
    for r in p["rows"]:
        hs = spark_heights(r.get("spark") or [], SPARK_W, SPARK_H)
        # each column is a block inside a cell set to the bottom: one style a column, as twelve stocks' worth has to stay a light email
        cols = "".join(f'<td valign="bottom"><div class="f-blue" style="width:3px;height:{h}px;background:{L["blue"]};font-size:1px">&nbsp;</div></td>' for h in hs)
        spark = f'<table role="presentation" cellspacing="1" cellpadding="0" style="height:{SPARK_H}px"><tr>{cols}</tr></table>' if cols else ""
        body += (f'<tr><td width="38%" valign="top" style="padding:7px 10px 0 0"><b>{_name(r["name"], r.get("href"))}</b></td>'
                 f'<td width="34%" valign="top" style="padding:7px 0 0">{spark}</td>'
                 f'<td width="28%" align="right" valign="top" style="padding:7px 0 0 8px"><span class="c-ink" style="font:14px/1.4 {SANS};color:{L["ink"]};white-space:nowrap">{escape(r["price"])}</span> '
                 f'{_figure(r["text"], r["tone"]) if r["text"] else ""}</td></tr>'
                 f'<tr><td colspan="3" class="c-muted" style="padding:0 0 5px;font:13px/1.5 {SANS};color:{L["muted"]}">{escape(r["said"])}</td></tr>')
        text.append(f"- {r['name']}: {' '.join(x for x in (r['price'], r['text']) if x)}. {r['said']}".replace(": . ", ": "))
    return _part(p["title"], p.get("note") or "", _table(body), text)


def headlines(p: dict) -> Block:
    body, text = "", []
    for r in p["rows"]:
        src = f' {kit._a(r.get("href"), r["source"] or "Source")}' if r.get("href") else f' <span class="c-muted" style="color:{L["muted"]}">{escape(r["source"])}</span>' if r["source"] else ""
        body += (f'<tr><td class="stack c-muted" width="96" valign="top" style="padding:6px 10px 0 0;font:13px/1.55 {SANS};color:{L["muted"]};white-space:nowrap">{escape(r["when"])}</td>'
                 f'<td class="stack c-ink" valign="top" style="padding:6px 0;font:14px/1.5 {SANS};color:{L["ink"]}">{escape(r["text"])}{src}'
                 + "".join(f'<div>{kit._a(x.get("href"), x["t"])}</div>' for x in r.get("lines") or []) + "</td></tr>")
        to = kit.plain_url(r.get("href")) if r.get("href") else None
        text.append("- " + "  ".join(x for x in (r["when"], r["text"], r["source"]) if x) + (f" ({to})" if to else ""))
        for x in r.get("lines") or []:
            to = kit.plain_url(x.get("href")) if x.get("href") else None
            text.append(f"  {x['t']}" + (f" ({to})" if to else ""))
    return _part(p["title"], "", _table(body), text)


def days(p: dict) -> Block:
    """The dates ahead: the sentence about a closed day, then a line a date."""
    said = "".join(f'<p class="c-ink2" style="margin:0 0 6px;font:14px/1.5 {SANS};color:{L["ink2"]}">{escape(s)}</p>' for s in p.get("said") or [])
    body, text = "", list(p.get("said") or [])
    for r in p.get("rows") or []:
        words = " ".join(x for x in (r.get("name"), r["text"]) if x)
        body += (f'<tr><td class="c-muted" width="96" valign="top" style="padding:4px 10px 4px 0;font:14px/1.5 {SANS};color:{L["muted"]};white-space:nowrap">{escape(r["when"])}</td>'
                 f'<td class="c-ink" valign="top" style="padding:4px 0;font:14px/1.5 {SANS};color:{L["ink"]}">'
                 + (f'<b>{kit._a(r["href"], r["name"])}</b> {escape(r["text"])}' if r.get("href") and r.get("name") else escape(words))
                 + (f'<span class="c-muted" style="color:{L["muted"]}">, {escape(r["at"])}</span>' if r.get("at") else "") + "</td></tr>")
        text.append(f"- {r['when']}: {words}" + (f", {r['at']}" if r.get("at") else ""))
    return _part(p["title"], "", said + (_table(body) if body else ""), text)


def moved(p: dict) -> Block:
    """My stocks: each company with its price, a bar for its move and what happened to it under that."""
    most = max((abs(r["v"]) for r in p["rows"] if r["v"] is not None), default=0) or 1
    body, text = "", []
    for i, r in enumerate(p["rows"]):
        long = max(1.5, abs(r["v"]) / most * 100) if r["v"] is not None else 0
        _, cls, col = _COLOR[r["tone"]]
        line = f"border-top:1px solid {L['line']};" if i else ""
        bar = _table("<tr>" + _fill(long, cls, col, 11, "border-radius:2px;") + (f'<td width="{100 - long:.1f}%"></td>' if long < 99.5 else "") + "</tr>") if long else ""
        body += (f'<tr><td class="bd" width="38%" valign="top" style="{line}padding:9px 10px 2px 0"><b>{_name(r["name"], r.get("href"))}</b> '
                 f'<span class="c-muted" style="font:13px/1.4 {SANS};color:{L["muted"]};white-space:nowrap">{escape(r["price"])}</span></td>'
                 f'<td class="bd" width="30%" valign="middle" style="{line}padding:9px 0 2px">{bar}</td>'
                 f'<td class="bd" width="32%" align="right" valign="top" style="{line}padding:9px 0 2px 8px">{_figure(r["text"], r["tone"]) if r["text"] else ""}'
                 f'<div class="c-muted" style="font:12px/1.4 {SANS};color:{L["muted"]}">{escape(r["since"])}</div></td></tr>')
        said = "".join(f'<div style="padding-top:2px">{kit._a(x.get("href"), x["t"])}</div>' for x in r["lines"])
        body += f'<tr><td colspan="3" class="c-ink2" style="padding:0 0 9px;font:14px/1.5 {SANS};color:{L["ink2"]}">{said}</td></tr>'
        text.append(f"- {r['name']}: {' '.join(x for x in (r['price'], r['text'], r['since']) if x)}")
        for x in r["lines"]:
            to = kit.plain_url(x.get("href")) if x.get("href") else None
            text.append(f"  {x['t']}" + (f" ({to})" if to else ""))
    return _part(p["title"], "", _table(body), text)


def paper(p: dict) -> Block:
    body, text = "", []
    for r in p["rows"]:
        body += (f'<tr><td valign="top" style="padding:5px 10px 5px 0">{_name(r["name"], r.get("href"))}<div class="c-muted" style="font:13px/1.4 {SANS};color:{L["muted"]}">{escape(r["note"])}</div></td>'
                 f'<td align="right" valign="top" style="padding:5px 0">{_figure(r["text"], r["tone"])}</td></tr>')
        text.append(f"- {r['name']}: {r['text']} today, {r['note']}")
    return _part(p["title"], "", _table(body), text)


DRAW = {"indices": indices, "breadth": breadth, "industries": bars, "movers": bars, "stage2": stage2, "headlines": headlines, "next": days,
        "moved": moved, "dates": days, "paper": paper, "same": days}


def blocks(parts: list[dict]) -> list[Block]:
    """The parts as email blocks, in the order given: the page's own."""
    return [DRAW[p["id"]](p) for p in parts if p["id"] in DRAW]
