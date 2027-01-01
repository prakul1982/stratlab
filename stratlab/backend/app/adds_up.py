"""ov r1 (the owner: "any deck, be it company or anything, is fully correct"): every figure a document works out, worked out again from the figures
printed with it, and every sentence built from figures held to them. The gates hold each printed number to the model it names; here is what no gate
reads: that the parts of a whole come to the whole, a share is its part over the whole, a margin its profit over its sales, a growth its two years, a
median the middle of the companies printed under it, and that a sentence's words ("grew", "from ... in Mar 2022", "the largest", "earns more on its
equity than five of its ten peers") are true of those figures.

`faults(kind, spec)` reads one document as it will be drawn (the engines' JSON: sections, blocks, cells {"text", "ref", "value"}) and gives the lines that
do not hold: [Fault]. `mended(kind, spec)` is the document without those lines (engine_door leaves them out and tells Admin): a line of a list, a tile, a
row or a note goes alone, a title gives way to its page's plain name, a picture whose parts don't come to their whole goes with its page.

Nothing here knows a company or a theme: a rule reads the ids of the figures (docs/refs of each engine), so it holds for every deck, guide and
comparison, India and US. A rule with a part missing says nothing. A sentence no rule here knows is not a fault: `unproven` lists them for the tests."""
from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from statistics import median

COMPANY = ("company", "company_web")
COMPARE = ("compare", "compare_web")          # (several companies: each figure's id ends in its company, "st:sales@Mar 2026~TCS")
NEAR = 1e-6

_NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)(?:\s?(lakh cr|cr|tn|bn|m|k)\b)?")
_UNIT = {"lakh cr": 1e5, "tn": 1e6, "bn": 1e3}
_PLAIN = frozenset({"amt", "pct", "chg", "x", "pts", "price", "num", "num2", "whole", "count"})
WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
_MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
_PERIOD = re.compile(rf"\b(?:{_MONTHS}) (?:19|20)\d\d\b")


@dataclass(frozen=True)
class Fault:
    section: str
    block: str                 # "" when it is the section's own title
    path: tuple                # where in the block: ("meta", "items", 2), ("rows", 1), () for the whole of it
    what: str


@dataclass
class Doc:
    """A document's figures by their ids, its companies by part, and its sentences."""
    kind: str
    spec: dict
    cells: dict = field(default_factory=dict)          # id -> cell
    places: list = field(default_factory=list)         # (section, block, path, cell)
    lines: list = field(default_factory=list)          # (section, block, path, spans)

    def v(self, ref: str) -> float | None:
        c = self.cells.get(ref)
        return value(c) if c else None


def _plain(ref: str) -> str:
    """The id of the signed figure a size is of: "rs:net_margin@Dec 2025#size", and in a comparison "…#size~GAIA"."""
    return ref.replace("#size", "")


def value(c: dict | None) -> float | None:
    x = (c or {}).get("value")
    return float(x) if isinstance(x, int | float) and not isinstance(x, bool) and (c or {}).get("state") in (None, "ok") else None


def half(c: dict | None) -> float:
    """Half the last digit a cell prints, in its value's own unit: what rounding may leave."""
    m = _NUM.search(str((c or {}).get("text") or ""))
    if not m:
        return 0.0
    return 0.5 * 10 ** -len(m.group(1).partition(".")[2]) * _UNIT.get(m.group(2) or "", 1.0)


def printed(c: dict | None) -> float | None:
    """The number a cell prints, in its value's unit, without its sign; None where it prints none ("n.m.", "under $0.1 m", "<0.01x")."""
    t = str((c or {}).get("text") or "")
    m = _NUM.search(t)
    if not m or "<" in t or "under" in t:
        return None
    return float(m.group(1).replace(",", "")) * _UNIT.get(m.group(2) or "", 1.0)


# ---------- reading a document ----------
def _is_cell(x) -> bool:
    return isinstance(x, dict) and isinstance(x.get("ref"), str) and "text" in x


def _is_spans(x) -> bool:
    return isinstance(x, list) and bool(x) and all(isinstance(s, dict) and isinstance(s.get("text"), str) for s in x)


def _walk(x, path: tuple) -> Iterator[tuple[str, tuple, object]]:
    if _is_cell(x):
        yield "cell", path, x
        if isinstance(x.get("lead"), dict):
            yield from _walk(x["lead"], path)
    elif _is_spans(x):
        yield "line", path, x
        for s in x:
            if _is_cell(s):
                yield from _walk(s, path)
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _walk(v, (*path, k))
    elif isinstance(x, list | tuple):
        for i, v in enumerate(x):
            yield from _walk(v, (*path, i))
    elif isinstance(x, str) and len(x.split()) > 3:
        yield "line", path, [{"text": x}]


def read(kind: str, spec: dict) -> Doc:
    d = Doc(kind, spec)
    for s in spec.get("sections") or []:
        sid = str(s.get("id") or "")
        parts = [("", {k: s.get(k) for k in ("headline_spans",)} if s.get("headline_spans") else {"headline": s.get("headline")})]
        parts += [(str(b.get("id") or ""), b) for b in s.get("blocks") or []]
        for bid, b in parts:
            for what, path, x in _walk(b, ()):
                if what == "cell":
                    d.places.append((sid, bid, path, x))
                    d.cells.setdefault(x["ref"], x)
                else:
                    d.lines.append((sid, bid, path, x))
    return d


# ---------- the figures ----------
Rule = Callable[[Doc], Iterator[Fault]]


def _item(path: tuple) -> tuple:
    """The line a place is in: the first list entry on its way ("meta", "items", 2) or ("rows", 4), else the note or title itself ("meta", "lead")."""
    for i, p in enumerate(path):
        if isinstance(p, int):
            return path[:i + 1]
    return path


def _prints(d: Doc) -> Iterator[Fault]:
    """A cell prints its own value, and one figure has one value wherever it is printed."""
    for sid, bid, path, c in d.places:
        v, p = value(c), printed(c)
        if v is not None and p is not None and c.get("kind") in _PLAIN and abs(p - abs(v)) > half(c) * 1.001 + NEAR * max(1.0, abs(v)):
            yield Fault(sid, bid, _item(path), f"{c['ref']} prints {c['text']} and is {v:g}")
        first = d.cells[c["ref"]]
        a, b = value(first), v
        if a is not None and b is not None and abs(a - b) > NEAR * max(1.0, abs(a)) and "#size" not in c["ref"]:
            yield Fault(sid, bid, _item(path), f"{c['ref']} is {a:g} on one page and {b:g} on another")


def _blocks(d: Doc, *kinds: str) -> Iterator[tuple[str, str, dict, dict]]:
    for s in d.spec.get("sections") or []:
        for b in s.get("blocks") or []:
            if b.get("kind") in kinds:
                yield str(s.get("id") or ""), str(b.get("id") or ""), b, b.get("meta") or {}


def _sum_off(parts: list, whole: dict | float, loose: float = 0.0) -> str | None:
    """Why printed parts do not come to their printed whole, or None."""
    vs = [value(c) for c in parts]
    w = whole if isinstance(whole, float) else value(whole)
    if w is None or not parts or any(v is None for v in vs):
        return None
    room = sum(half(c) for c in parts) + (0.0 if isinstance(whole, float) else half(whole)) + loose
    got = sum(vs)
    return f"parts come to {got:,.2f} and the whole is {w:,.2f}" if abs(got - w) > room * 1.001 + NEAR else None


def _said(x) -> str:
    return "".join(str(s.get("text") or "") for s in x) if isinstance(x, list) else str(x or "")


def _wholes(d: Doc) -> Iterator[Fault]:
    """The parts of a whole, picture by picture."""
    for sid, bid, b, m in _blocks(d, "coins"):
        rows = m.get("parts") or m.get("rows") or []
        got = sum(printed(r.get("cell")) or 0.0 for r in rows)
        whole = printed(m["total"]) if _is_cell(m.get("total")) else 100.0
        if rows and whole is not None and abs(got - whole) > 0.0051:          # whoever adds them up must find the hundred itself
            yield Fault(sid, bid, (), f"coins come to {got:.2f} and not {whole:.2f}")
    for sid, bid, b, m in _blocks(d, "coins_over"):
        got, whole = sum(printed(r.get("cell")) or 0.0 for r in m.get("rows") or []), printed(m.get("total"))
        if whole is not None and abs(got - whole) > 0.0051:
            yield Fault(sid, bid, (), f"coins come to {got:.2f} and not {whole:.2f}")
        short = next((printed(c) for c in m.get("under") or [] if str(c.get("ref") or "").startswith("per100:short")), None)
        if whole is not None and short is not None and abs(whole - 100 - short) > 0.0051:
            yield Fault(sid, bid, (), f"{short:.2f} more than a hundred, of {whole:.2f} spent")
    for sid, bid, b, m in _blocks(d, "hundred_note"):
        got = sum(printed(c.get("cell")) or 0.0 for c in m.get("cuts") or [])
        if m.get("cuts") and abs(got - 100) > 0.101:
            yield Fault(sid, bid, (), f"the note's parts come to {got:.2f}")
    for sid, bid, b, m in _blocks(d, "waterfall"):
        at, room = None, 0.0
        for s in m.get("steps") or []:
            v = s.get("value")
            if not isinstance(v, int | float):
                at = None
                continue
            h = half(s.get("cell"))
            if s.get("kind") == "total":
                if at is not None and abs(at - v) > room + h + 0.0011:
                    yield Fault(sid, bid, (), f"the steps come to {at:,.2f} at “{s.get('name')}”, which prints {v:,.2f}")
                at, room = float(v), h
            elif at is not None:
                at, room = at + float(v), room + h
    for sid, bid, b, m in _blocks(d, "cash_flow"):
        rows = m.get("rows") or []
        for side in ("in", "out"):
            if why := _sum_off([r.get("cell") for r in rows if r.get("side") == side], m.get("total")):
                yield Fault(sid, bid, (), f"cash {side}: {why}")
    for sid, bid, b, m in _blocks(d, "towers"):
        own, paid = ([r.get("cell") for r in m.get("rows") or [] if r.get("side") == side] for side in ("own", "paid"))
        if own and paid and "Only the parts stored" not in _said(m.get("foot")) and all(value(c) is not None for c in [*own, *paid]):
            if why := _sum_off(own, sum(value(c) for c in paid), sum(half(c) for c in paid)):
                yield Fault(sid, bid, (), f"what it owns and what paid for it: {why}")
    for sid, bid, b, m in _blocks(d, "segment_mix", "treemap", "year_dial", "seasonality", "hundred_shares", "ownership_bars", "value_map", "profit_pool", "ring"):
        lists = [m.get("items"), m.get("quarters"), m.get("rows"), *[g.get("items") for g in m.get("groups") or [] if b.get("kind") == "segment_mix"],
                 *[x.get("parts") for x in m.get("bars") or []]]
        if b.get("kind") == "value_map":
            gs = m.get("groups") or []          # (a part of one company has its box and no share)
            lists = [[{"cell": g.get("share")} for g in gs]] if all(_is_cell(g.get("share")) for g in gs) else []
        elif b.get("kind") == "profit_pool":
            lists = [[{"cell": (p.get("cells") or {}).get("share")} for p in m.get("parts") or []]]
        for rows in lists:
            cs = [r.get("cell") for r in rows or [] if isinstance(r, dict) and _is_cell(r.get("cell"))]
            if len(cs) < 2 or not all(str(c.get("text")).endswith("%") and value(c) is not None for c in cs):
                continue
            got, room = sum(value(c) for c in cs), sum(half(c) for c in cs)
            whole = b.get("kind") in ("year_dial", "seasonality", "value_map")
            if str(cs[0].get("ref")).startswith("lens:seasonality") and "middle company's for that quarter" in str(b.get("how_to_read")):          # (said there)
                continue
            if got > 100 + room + 0.01 or (whole and got < 100 - room - 0.01):
                yield Fault(sid, bid, (), f"shares come to {got:.1f}%")


def _off(got: float | None, c: dict | None, room: float = 0.0) -> bool:
    """Whether a figure worked out again is not the one its cell prints: more than half the last digit printed away."""
    v = value(c)
    return got is not None and v is not None and abs(got - v) > half(c) + room + NEAR * max(1.0, abs(v))


def _over(a: float | None, b: float | None, by: float = 100.0) -> float | None:
    return None if a is None or not b else a / b * by


def _growth(new: float | None, old: float | None, years: int) -> float | None:
    return None if new is None or old is None or new <= 0 or old <= 0 else ((new / old) ** (1 / years) - 1) * 100


def _worked(d: Doc) -> dict[str, tuple[float | None, str]]:
    """{id: (what the printed figures behind it give, how)}: every figure of a company worked out from its own filed lines."""
    out: dict[str, tuple[float | None, str]] = {}
    v = d.v
    for y in {r.split("@", 1)[1] for r in d.cells if r.startswith(("st:", "rs:", "per100:")) and "@" in r and "#size" not in r}:
        sales, profit, worth = v(f"st:sales@{y}"), v(f"st:profit@{y}"), v(f"st:net_worth@{y}")
        out[f"rs:ebitda_margin@{y}"] = _over(v(f"st:ebitda@{y}"), sales), "EBITDA over sales"
        out[f"rs:net_margin@{y}"] = _over(profit, sales), "net profit over sales"
        out[f"rs:cfo_to_profit@{y}"] = _over(v(f"st:cfo@{y}"), profit), "cash from operations over net profit"
        out[f"rs:debt_equity@{y}"] = _over(v(f"st:borrowings@{y}"), worth, 1.0), "borrowings over net worth"
        out[f"per100:profit@{y}"] = _over(profit, sales), "net profit over sales"
        cfo, capex = v(f"st:cfo@{y}"), v(f"st:capex@{y}")
        out[f"st:fcf@{y}"] = (None if cfo is None or capex is None else cfo - abs(capex)), "cash from operations less capex"
        inv, rec, pay = (v(f"st:{k}_days@{y}") for k in ("inventory", "receivable", "payable"))
        out[f"st:ccc@{y}"] = (None if None in (inv, rec, pay) else inv + rec - pay), "days of stock and of customers less suppliers'"          # (each filed to the whole day)
    for r in d.cells:
        if m := re.fullmatch(r"q:sales_yoy@(\w{3}) (\d{4})", r):
            was = v(f"q:sales@{m.group(1)} {int(m.group(2)) - 1}")
            now = v(f"q:sales@{m.group(1)} {m.group(2)}")
            out[r] = (None if now is None or not was or was < 0 else (now / was - 1) * 100), "the quarter over the same quarter a year before"
    for sym in _companies(d):
        _over_years(d, out, sym, f"~{sym}" if d.kind in COMPARE else "")
    return out


def _over_years(d: Doc, out: dict, sym: str, end: str) -> None:
    """One company's growth rates and sums of years, and its latest year's figures under their other name. `end` closes its ids in a comparison."""
    v = lambda ref: d.v(f"{ref}{end}")          # noqa: E731
    years = [y for r in d.cells if r.startswith("st:sales@") and r.endswith(end) and (y := r.split("@", 1)[1].removesuffix(end))[-4:].isdigit()]
    if not years:
        return
    last, at = max(years, key=lambda y: (y[-4:], y)), f"@{end}" if end else ""
    back = lambda n: f"{last[:-4]}{int(last[-4:]) - n}"          # noqa: E731
    for k in ("sales", "profit"):
        for n in (3, 5, 10):
            out[f"co:{sym}:{k}_cagr_{n}y{at}"] = _growth(v(f"st:{k}@{last}"), v(f"st:{k}@{back(n)}"), n), f"{back(n)} to {last}"
    for n in (5, 10):
        for r in d.cells:
            if r.endswith(f":cfo_to_profit_{n}y{at}") and (not end or r.startswith(f"co:{sym}:")):
                a, b = ([v(f"st:{k}@{back(i)}") for i in range(n)] for k in ("cfo", "profit"))
                out[r] = (None if None in a or None in b else _over(sum(a), sum(b))), f"{n} years added up"
    for k in ("ebitda_margin", "net_margin", "roe", "roce", "debt_equity"):          # the year's own figure under its other name
        out[f"co:{sym}:{k}{at}"] = v(f"rs:{k}@{last}"), f"the figure of {last}"


def _companies(d: Doc) -> list[str]:
    """The companies a document is of: one, or a comparison's."""
    h = d.spec.get("header") or {}
    return [str(x) for x in h.get("symbols") or []] if d.kind in COMPARE and isinstance(h, dict) else [_own(d)]


def _own(d: Doc) -> str:
    h = d.spec.get("header") or {}
    return str(h.get("symbol") or "") if isinstance(h, dict) else ""


def _company(d: Doc) -> Iterator[Fault]:
    if d.kind not in (*COMPANY, *COMPARE):
        return
    worked = _worked(d)
    for sid, bid, path, c in d.places:
        got = worked.get(_plain(c["ref"]))
        if got and "#size" in c["ref"] and got[0] is not None and value(c) is not None:          # (a size prints without its sign)
            got, c = (abs(got[0]), got[1]), {**c, "value": abs(value(c))}
        if got and _off(got[0], c, 1.5 if c["ref"].startswith("st:ccc") else 0.0002):
            yield Fault(sid, bid, _item(path), f"{c['ref']} prints {c['text']}; {got[1]} gives {got[0]:.2f}")


# ---------- medians ----------
_KEPT_OUT = re.compile(r"not in the medians: (.+)")
_SAID = {"net_margin": "net margin", "roe": "ROE", "ebitda_margin": "EBITDA margin", "roce": "ROCE", "debt_equity": "debt to equity", "pe": "P/E"}


def _peer_rows(d: Doc, k: str) -> tuple[dict[str, dict], set[str]]:
    """The peers' printed cells of one measure, and the ones its page says it keeps out of the median ("Yes Co (net margin and ROE)")."""
    own = _own(d)
    rows = {}
    for r, c in d.cells.items():
        at = r.split(":")
        if len(at) == 3 and at[0] == "co" and at[1] not in ("peers", own) and at[2] == k and value(c) is not None:
            rows[at[1]] = c
    label = _SAID.get(k)
    said = " ".join(m.group(1) for *_, sp in d.lines for m in _KEPT_OUT.finditer("".join(s["text"] for s in sp)))
    names = {p["name"]: p["text"] for p in _names(d.spec)} if said and label else {}
    out = {s for s in rows if names and any(label in m.group(1) for m in re.finditer(re.escape(str(names.get(s, s))) + r" \(([^()]*)\)", said))}
    return rows, out


def _peers(d: Doc) -> Iterator[Fault]:
    """A peers' median is the middle of the peers printed in the table, less the ones the page says it leaves out."""
    if d.kind not in COMPANY:
        return
    for k in {r.split(":")[2] for r in d.cells if r.startswith("co:peers:") and r.count(":") == 2}:
        rows, out = _peer_rows(d, k)
        used = [value(c) for s, c in rows.items() if s not in out]
        c = d.cells[f"co:peers:{k}"]
        if len(used) >= 3 and _off(median(used), c, 0.0002):
            for sid, bid, path, x in d.places:
                if x["ref"] == f"co:peers:{k}":
                    yield Fault(sid, bid, _item(path), f"the peers' median {k} prints {c['text']}; the {len(used)} printed give {median(used):.2f}")


def _names(x) -> Iterator[dict]:
    if isinstance(x, dict):
        if isinstance(x.get("name"), str) and isinstance(x.get("text"), str):
            yield x
        for v in x.values():
            yield from _names(v)
    elif isinstance(x, list):
        for v in x:
            yield from _names(v)


# ---------- a theme's figures ----------
@dataclass
class Parts:
    """A theme's parts with the companies its appendix lists under each: {part: [symbols]}, and the parts' printed names."""
    of: dict = field(default_factory=dict)
    names: dict = field(default_factory=dict)
    cols: set = field(default_factory=set)          # the measures the appendix prints for every company
    whole: bool = True                              # every company counted is in a part here
    once: set = field(default_factory=set)          # (measure, company, the one whose figure holds it): in the totals once, as the appendix says
    seg: set = field(default_factory=set)           # the groups the appendix says are counted by one of their businesses: in no median, in a total by that amount

    def all(self) -> list[str]:
        return [s for xs in self.of.values() for s in xs]


def _parts(d: Doc) -> Parts:
    out, at = Parts(), None
    for _sid, bid, b, _m in _blocks(d, "table"):
        if not re.fullmatch(r"companies(?::\d+)?", bid):
            continue
        for r in b.get("rows") or []:
            key = str(r.get("key") or "")
            if r.get("band"):
                at = key.removeprefix("band:")
                out.names[at] = str(((r.get("cells") or {}).get("name") or {}).get("text") or "")
            elif at:
                out.of.setdefault(at, []).append(key)
                out.cols |= {str(c.get("ref")).split(":")[2] for c in (r.get("cells") or {}).values() if _is_cell(c) and str(c.get("ref")).count(":") == 2}
    by_name = {n: k for k, n in out.names.items() if n}
    for _sid, bid, b, _m in _blocks(d, "table"):
        if bid in ("companies_valued", "companies_bare"):          # the ones with a market value alone, or no figure at all: counted, and named by part
            for r in b.get("rows") or []:
                cells = r.get("cells") or {}
                part = next((k for n, k in sorted(by_name.items(), key=lambda x: -len(x[0])) if str((cells.get("group") or {}).get("text") or "").startswith(n)), None)
                syms = [c["name"] for c in cells.get("names") or [] if isinstance(c.get("name"), str)]
                if part is None:
                    out.whole = False
                else:
                    out.of[part] += [x for x in syms if x not in out.of[part]]
        elif re.fullmatch(r"notes(?::\d+)?", bid):
            out.seg |= {str(r.get("key")).partition(":")[2] for r in b.get("rows") or [] if str(r.get("key") or "").startswith("counted:")}
            out.once |= {tuple(k[1:]) for r in b.get("rows") or [] if len(k := str(r.get("key") or "").split(":")) == 4 and k[0] == "once"}
    return out


def _summed(d: Doc, p: Parts, syms: list[str], k: str) -> dict[str, float] | None:
    """What each printed company brings to a total: a figure held by another's here is in it once, and a group counted by one of its businesses brings that
    business's amount. None where a stake's size isn't printed."""
    vals = {s: x for s in syms if (x := d.v(f"co:{s}:counted:{k}" if s in p.seg else f"co:{s}:{k}")) is not None}
    for what, sub, par in p.once:
        if what != k or par not in vals:
            continue
        if k == "cap":
            if sub in vals:
                return None
        elif sub in vals:
            vals.pop(sub)
        elif (x := d.v(f"co:{sub}:{k}")) is not None:
            vals[par] = max(0.0, vals[par] - x)
    return vals


def _theme(d: Doc) -> Iterator[Fault]:
    """A part's and the theme's sums, medians, shares and counts, from the companies its own appendix prints."""
    if d.kind not in ("analysis", "web"):
        return
    p = _parts(d)
    if not p.of:
        return
    fig = lambda s, k: d.v(f"co:{s}:{k}")          # noqa: E731
    out: dict[str, tuple[float | None, str]] = {}
    scopes = {**{f"layer:{x}": syms for x, syms in p.of.items()}, "theme": p.all()}
    for scope, syms in scopes.items():
        for k in sorted(p.cols - {"revenue", "cap"}):
            vals = [x for s in syms if s not in p.seg and (x := fig(s, k)) is not None]
            c = d.cells.get(f"{scope}:{k}:median")
            n = d.v(f"{scope}:{k}:median#n")
            if c and vals and (n is None or n == len(vals)):          # (a median told of fewer companies than the table prints is of another set: its own page says which)
                out[f"{scope}:{k}:median"] = median(vals), f"the {len(vals)} printed"
                out[f"{scope}:{k}:median#min"], out[f"{scope}:{k}:median#max"] = (min(vals), "the lowest printed"), (max(vals), "the highest printed")
        for k in sorted(p.cols & {"revenue", "cap"}) if p.whole else ():
            vals = _summed(d, p, syms, k)
            if vals is None:
                continue
            vals = list(vals.values())
            out[f"{scope}:{k}:sum"] = (sum(vals) if vals else None), f"the {len(vals)} printed added up"
            out[f"{scope}:{k}:sum#n"] = (float(len(vals)) if vals else None), "the companies printed with one"
        if p.whole:
            out[f"{scope}:members:count"] = float(len(syms)), "the companies listed"
        both = [(a, b) for s in syms if s not in p.seg and (a := fig(s, "revenue")) is not None and (b := fig(s, "ebitda")) is not None]
        if both and sum(a for a, _ in both):
            out[f"{scope}:ebitda:weighted"] = sum(a * b for a, b in both) / sum(a for a, _ in both), "the operating profit of all over the sales of all"
    caps = sorted((_summed(d, p, p.all(), "cap") or {}).values(), reverse=True)
    if len(caps) > 3:
        out["theme:cap:top3"] = sum(caps[:3]) / sum(caps) * 100, "the three largest over all"
    op = {x: [(a, a * b / 100) for s in syms if s not in p.seg and (a := fig(s, "revenue")) is not None and (b := fig(s, "ebitda")) is not None] for x, syms in p.of.items()}
    made = {x: sum(b for _, b in v) for x, v in op.items() if v}
    for x, syms in p.of.items():
        rev = _summed(d, p, syms, "revenue") or {}
        for s in rev:
            if sum(rev.values()):
                out[f"co:{s}:share:{x}"] = rev[s] / sum(rev.values()) * 100, "its sales over its part's"
        if caps:
            out[f"pic:capshare:{x}"] = sum((_summed(d, p, syms, "cap") or {}).values()) / sum(caps) * 100, "the part's market value over the theme's"
        if op.get(x):
            sold = sum(a for a, _ in op[x])
            out[f"pic:op:{x}"], out[f"pic:opsales:{x}"] = (made[x], "its companies' operating profit added up"), (sold, "their sales added up")
            out[f"pic:opmargin:{x}"] = _over(made[x], sold), "its operating profit over its sales"
            if all(v > 0 for v in made.values()):
                out[f"pic:opshare:{x}"] = _over(made[x], sum(made.values())), "its operating profit over all"
    for sid, bid, path, c in d.places:
        got = out.get(c["ref"])
        # (the filed margins and medians are kept to one decimal: a sum made of them may miss by that much)
        room = 0.05 if re.search(r":(?:median|weighted|opmargin|opshare|share|capshare)", c["ref"]) else abs(value(c) or 0.0) * 0.006 if ":op:" in c["ref"] else 0.0
        if got and _off(got[0], c, room + 0.0002):
            yield Fault(sid, bid, _item(path), f"{c['ref']} prints {c['text']}; {got[1]} gives {got[0]:.2f}")


# ---------- the sentences ----------
class Line:
    """A sentence with its figures numbered <0>, <1> and its names in braces: {TCS}, {layer:it-services}."""

    def __init__(self, spans: list[dict]):
        self.cells, out = [], []
        for s in spans:
            if _is_cell(s):
                out.append(f"<{len(self.cells)}>")
                self.cells.append(s)
            elif s.get("name") and isinstance(s["name"], str):
                out.append("{" + s["name"] + "}")
            elif s.get("layer") and isinstance(s["layer"], str):
                out.append("{layer:" + s["layer"] + "}")
            else:
                out.append(str(s.get("text") or ""))
        self.text = "".join(out)
        self.printed = "".join(str(s.get("text") or "") for s in spans)
        self.quoted = any(s.get("outlet") or s.get("ai") for s in spans)

    def v(self, i: str | int) -> float | None:
        return value(self.cells[int(i)])

    def signed(self, i: str | int) -> float | None:
        """A size's own signed figure ("fell 8.0%" stands on −8.0%)."""
        c = self.cells[int(i)]
        return value(c["lead"]) if isinstance(c.get("lead"), dict) else value(c)

    def key(self, i: str | int) -> str:
        return self.cells[int(i)]["ref"].split("@")[0].rsplit(":", 1)[-1]


Claim = Callable[[Doc, Line, re.Match], str | None]
CLAIMS: list[tuple[re.Pattern, Claim]] = []


def claim(pattern: str):
    def put(fn: Claim) -> Claim:
        CLAIMS.append((re.compile(pattern), fn))
        return fn
    return put


@claim(r"\b(grew|rose|fell|shrank|widened|narrowed)\b[^<.]*? from <(\d+)>[^<.]*? to <(\d+)>")
def _from_to(d, ln, m):
    a, b = ln.v(m[2]), ln.v(m[3])
    if a is not None and b is not None and a != b and ln.key(m[2]) == ln.key(m[3]) and (b < a) != (m[1] in ("fell", "shrank", "narrowed")):
        return f"“{m[1]}” from {a:g} to {b:g}"


@claim(r"\b(grew|rose|fell|shrank)\b(?: (?!from\b|to\b)(?:(?! from | to )[a-z ,])*?)?,? ?(?:at )?<(\d+)>")
def _moved(d, ln, m):
    v = ln.signed(m[2])
    if v is not None and (round(v, 1) < 0) != (m[1] in ("fell", "shrank")) and round(v, 1) != 0:
        return f"“{m[1]}” of {v:g}"


@claim(r"\b(earned|lost|a net loss of|the net loss(?: was)?|the loss before tax was|The operating loss \(EBITDA\) was) <(\d+)>")
def _made(d, ln, m):
    v = ln.signed(m[2])
    if v is not None and "#size" in ln.cells[int(m[2])]["ref"] and not isinstance(ln.cells[int(m[2])].get("lead"), dict):          # a size alone: its own signed figure elsewhere
        v = d.v(_plain(ln.cells[int(m[2])]["ref"]))
    if v is not None and (v < 0) != (m[1] != "earned") and v != 0:
        return f"“{m[1]}” of {v:g}"


@claim(r"<(\d+)>, more than the <(\d+)>|<(\d+)>[^<]* is above (?:the|it)[^<]*<(\d+)>")
def _above(d, ln, m):
    a, b = (ln.v(x) for x in ([m[1], m[2]] if m[1] else [m[3], m[4]]))
    if a is not None and b is not None and a <= b:
        return f"{a:g} is not above {b:g}"


@claim(r"(?:took|, ) ?<(\d+)> of (?:the|its profit before tax of) <(\d+)>|Of (?:the profit before tax of )?<(\d+)>[^<]*, <(\d+)> (?:was left|came)")
def _part_of(d, ln, m):
    a, b = (ln.v(x) for x in ([m[1], m[2]] if m[1] else [m[4], m[3]]))
    if a is not None and b is not None and a > b:
        return f"{a:g} is no part of {b:g}"


@claim(r"profit before tax of <(\d+)>[^<]*came from other income and one-offs of <(\d+)>")
def _from_outside(d, ln, m):
    a, b = ln.v(m[1]), ln.v(m[2])
    if a is not None and b is not None and b < a:
        return f"other income of {b:g} is not the whole of {a:g}"


@claim(r"net profit of <(\d+)> is above profit before tax of <(\d+)>")
def _above_pbt(d, ln, m):
    a, b = ln.v(m[1]), ln.v(m[2])
    if a is not None and b is not None and a <= b:
        return f"{a:g} is not above {b:g}"


@claim(r"[Nn]et profit of <(\d+)>[^<]* is above (?:the )?(operating profit \(EBITDA\)|profit before tax|year's sales)(?! of <)")
def _above_unsaid(d, ln, m):
    a, y = ln.v(m[1]), ln.cells[int(m[1])]["ref"].split("@")[-1]
    b = d.v(f"st:{ {'o': 'ebitda', 'p': 'pbt', 'y': 'sales'}[m[2][0]]}@{y}")
    if a is not None and b is not None and a <= b:
        return f"{a:g} is not above {b:g}"


@claim(r"<(\d+)>[^<.;]* is (above|below) [^<.;]*<(\d+)>")
def _printed_apart(d, ln, m):
    a, b = ln.cells[int(m[1])], ln.cells[int(m[3])]
    if a.get("text") == b.get("text") and a["ref"] != b["ref"]:
        return f"“{a.get('text')}” is {m[2]} an amount that prints the same"


@claim(r"^(Other income and one-offs were half or more of|Other income and one-offs were at least the whole|Net profit was above the operating profit|Net profit was above the year's whole sales)"
       r"[^:]*? in (\w{3} \d{4}): that year's")
def _outside(d, ln, m):
    y = m[2]
    profit, ebitda, sales, pbt, other = (d.v(f"st:{k}@{y}") for k in ("profit", "ebitda", "sales", "pbt", "other_income"))
    a, b = {"half or": (other, (pbt or 0) * 0.5 if pbt else None), "at leas": (other, pbt), "above t": (profit, ebitda if "operating" in m[1] else sales)}[re.search(r"half or|at leas|above t", m[1])[0]]
    if a is not None and b is not None and a < b - NEAR * abs(b):
        return f"{a:g} beside {b:g}"


@claim(r"^Net profit of <(\d+)> is (more|less) than profit before tax of <(\d+)> less tax at the stated <(\d+)>")
def _after_tax(d, ln, m):
    a, b, t = ln.v(m[1]), ln.v(m[3]), ln.v(m[4])
    if None not in (a, b, t) and (a > b * (1 - t / 100)) != (m[2] == "more"):
        return f"{b * (1 - t / 100):g} is left after tax"


@claim(r"^Operating costs took (nearly|more than) all of the <(\d+)> of sales in ([^,<]+), and net profit was <(\d+)>")
def _costs_took(d, ln, m):
    ebitda = d.v(f"st:ebitda@{m[3]}")
    if ebitda is not None and (ebitda < 0) != (m[1] == "more than"):
        return f"an operating profit of {ebitda:g}"


@claim(r"<(\d+)>[^<]*(?:against a (?:peer )?median of|the peer median is) <(\d+)>")
def _same_measure(d, ln, m):
    i = next((i for i in range(int(m[1]), -1, -1) if ln.cells[i].get("kind") != "date"), int(m[1]))
    a, b = _plain(ln.key(i)), ln.key(m[2])
    ra, rb = ln.cells[i]["ref"], ln.cells[int(m[2])]["ref"]
    if rb.startswith("co:peers:") and a != b:
        return f"{a} beside the peers' {b}"
    if rb.startswith("val:") and ra.split(":")[1].split("@")[0] != rb.split(":")[1]:
        return f"{ra} beside {rb}"


_WORKED_FROM = re.compile(r"kpi:([a-z0-9_]+):part:(\d+)(~.+)?")
_YEAR_BACK = re.compile(r"<(\d+)>[^<]*\bagainst <(\d+)> a year before")
NO_CHANGE = 1000.0          # (stock_pages.NOT_MEANINGFUL: a change beyond it, or from nil or a loss, is given as its two amounts)


@claim(_YEAR_BACK.pattern)
def _year_back(d, ln, m):
    """ov r43 ("Sales in the Sep 2026 quarter were $13 m, against $0.9 m a year before"): the second figure is the same measure's, of the same months a
    year before; and the two are given in place of their change because that change says nothing, worked out here again."""
    a, b = (ln.cells[int(m[i])] for i in (1, 2))
    # Release 263 ("Deferred revenue $69.6 bn, against $61.5 bn a year before"): the two figures a growth was worked out from carry no months in their names, only their
    # place (now, a year before). They are right when their change is the growth the document prints
    pa, pb = (_WORKED_FROM.fullmatch(_plain(c["ref"])) for c in (a, b))
    if pa and pb:
        now, was, growth = value(a), value(b), [value(c) for ref, c in d.cells.items() if ref.startswith(f"kpi:{pa[1]}@") and ref.partition("~")[2] == (pa[3] or "")[1:]]
        if (pa[1], pa[3]) != (pb[1], pb[3]) or (pa[2], pb[2]) != ("0", "1"):
            return f"{a['ref']} against {b['ref']}"
        if now is None or not was or was < 0:
            return f"{a['ref']} against a year before of {was}"
        change = (now / was - 1) * 100
        return None if not growth or any(g is not None and abs(g - change) <= 0.06 for g in growth) else f"a change of {change:.1f}% beside a growth of {growth[-1]}"
    (ka, _, pa), (kb, _, pb) = (_plain(c["ref"]).split("~")[0].partition("@") for c in (a, b))
    if ka != kb:
        return f"{a['ref']} against {b['ref']}"
    if not re.fullmatch(_PERIOD.pattern, pa) or pb != f"{pa[:-4]}{int(pa[-4:]) - 1}":
        return f"{b['ref']} said to be a year before {pa or a['ref']}"
    now, was = value(a), value(b)
    if ka.startswith("q:") and now is not None and was is not None and was > 0 and abs(now / was - 1) * 100 <= NO_CHANGE:
        return f"a change of {(now / was - 1) * 100:.1f}% given as one that says nothing"


@claim(r"^(?!.*\bsince\b)(.*)$")
def _periods(d, ln, m):
    """A sentence that names its months names those of its figures, beside each other."""
    if ln.quoted:
        return None
    said = set(_PERIOD.findall(ln.text))
    if not said:
        return None
    back = {int(x[2]) for x in _YEAR_BACK.finditer(ln.text)}          # (held by _year_back: a year before the months named)
    for i, c in enumerate(ln.cells):
        if i in back:
            continue
        own = _PERIOD.findall(c["ref"].partition(":")[2])
        if not own or c["ref"].startswith(("header:", "move:", "px:", "event:")):
            continue
        after = re.search(rf"<{i}>[^<]{{0,60}}?\bin (?:the year to )?({_PERIOD.pattern})", ln.text)
        if own[-1] not in said:
            return f"{c['ref']} in a sentence on {', '.join(sorted(said))}"
        if after and after[1] not in own and not re.search(rf"\b{own[-1]}\b[^<]{{0,60}}<{i}>", ln.text):
            return f"{c['ref']} said to be of {after[1]}"


_RANK = {"on its equity": "roe", "on its capital": "roce", "on its assets": "roa", "its sales as operating profit": "ebitda_margin", "its sales as profit": "net_margin",
         "on its sales": "net_margin", "over five years": "sales_cagr_5y"}
_NUMBER = {w: i for i, w in enumerate(WORDS)}


@claim(r"^\{(\w[^}]*)\} ((?:earns|keeps|grew its sales|lost money|made an? \w*\s?loss) .*?), (and|yet) (.*)$")
def _rank(d, ln, m):
    k = next((v for w, v in _RANK.items() if w in m[2]), None)
    if "operating loss" in m[2]:
        k = "ebitda_margin"
    said = re.search(r"\b(?:an?|on) (P/EV|P/E|P/B|EV/EBITDA)(?![\w/])", m[4])
    y = {"P/E": "pe", "P/B": "pb", "EV/EBITDA": "ev_ebitda", "P/EV": "p_ev"}[said[1]] if said else None
    mine = d.cells.get(f"co:{m[1]}:{k}")
    if mine is None or value(mine) is None:
        return None
    rows, out = _peer_rows(d, k)
    rows = {s: c for s, c in rows.items() if s not in out}
    low = [s for s, c in rows.items() if value(c) < value(mine) and c["text"] != mine["text"]]
    high = [s for s, c in rows.items() if value(c) > value(mine) and c["text"] != mine["text"]]
    if re.search(r"\bthe (?:most|fastest)\b", m[2]) and high:
        return f"{len(high)} peers have more"
    if re.search(r"\bthe (?:least|slowest)\b", m[2]) and low:
        return f"{len(low)} peers have less"
    if "lost" in m[2] or " loss" in m[2]:
        if value(mine) >= 0:
            return "no loss"
    if (n := re.search(r"than (\w+) of (?:its|the) (\w+)", m[2])) and (_NUMBER.get(n[1]), _NUMBER.get(n[2])) != (len(low), len(rows)):
        return f"{len(low)} of {len(rows)}, not {n[1]} of {n[2]}"
    if y is None:
        y = _axis(d)
    own = d.cells.get(f"co:{m[1]}:{y}") if y else None
    if own is None or value(own) is None:
        return None
    prs, _ = _peer_rows(d, y)
    less = sum(value(c) < value(own) and c["text"] != own["text"] for c in prs.values())
    more = sum(value(c) > value(own) and c["text"] != own["text"] for c in prs.values())
    t, n = m[4], len(prs)
    if ("every" in t and "higher" in t and more != n or "every" in t and "lower" in t and less != n or t.startswith("no ") and "lower" in t and less
            or t.startswith("no ") and "higher" in t and more or t.startswith("half") and less * 2 != n):
        return f"{less} priced lower and {more} higher of {n}: “{t}”"
    if (w := re.match(r"(?:only )?(\w+) peers?\b", t)) and w[1] in _NUMBER and w[1] != "no" and _NUMBER[w[1]] != less:
        return f"{less} priced lower, not {w[1]}"


def _axis(d: Doc) -> str | None:
    """The multiple the peers' picture stands on."""
    for sid, _bid, _b, m in _blocks(d, "scatter"):
        if sid == "peers":
            return {"P/E": "pe", "P/B": "pb", "EV/EBITDA": "ev_ebitda", "P/EV": "p_ev"}.get(str((m.get("circles") or {}).get("y_word") or m.get("y_label") or "").split(" (")[0])
    return None


@claim(r"^(None|Only one|Only two) of its (\w+) peers ha(?:s|ve) (a P/E|a P/B|an EV/EBITDA)")
def _few_have(d, ln, m):
    k = {"a P/E": "pe", "a P/B": "pb", "an EV/EBITDA": "ev_ebitda"}[m[3]]
    n = len(_peer_rows(d, k)[0])
    if not n and m[1] != "None":          # a column of one figure isn't printed
        return None
    if {"None": 0, "Only one": 1, "Only two": 2}[m[1]] != n:
        return f"{n} have one"


@claim(r"^The (.+) quarter (?:brings|brought) <(\d+)> of|busiest quarter is (.+?), with <(\d+)>")
def _busiest(d, ln, m):
    c = ln.cells[int(m[2] or m[4])]
    stem = c["ref"].rsplit("Q", 1)[0]
    vals = [value(x) for r, x in d.cells.items() if re.fullmatch(re.escape(stem) + r"Q[1-4]", r) and value(x) is not None]
    if vals and value(c) is not None and value(c) < max(vals) - NEAR:
        return f"another quarter has {max(vals):g}"


# ---------- a theme's sentences ----------
def _layers(d: Doc, k: str) -> dict[str, float]:
    """Every part's printed figure of one kind ("revenue:sum", "ebitda:median")."""
    return {r.split(":")[1]: value(c) for r, c in d.cells.items() if r.startswith("layer:") and r.endswith(f":{k}") and value(c) is not None}


@claim(r"\{layer:([^}]+)\} is the largest part by revenue|largest by revenue is \{layer:([^}]+)\}")
def _largest_part(d, ln, m):
    x, v = m[1] or m[2], _layers(d, "revenue:sum")
    if x in v and v[x] < max(v.values()) - NEAR:
        return f"{max(v, key=v.get)} has more"


@claim(r"\{([^}:]+)\}(?: is the largest (?:company )?(?:of \{layer:([^}]+)\} )?by (market value|revenue)(?! of the )|, the largest company by (market value)( with a P/E)?)|the largest company by (market value), \{([^}:]+)\}|"
       r"\{([^}:]+)\} is the largest by revenue of the <\d+> companies with a figure in \{layer:([^}]+)\}")
def _largest_company(d, ln, m):
    who, part = m[1] or m[7] or m[8], m[2] or m[9]
    k = "revenue" if m[3] == "revenue" or m[8] else "cap"
    p = _parts(d)
    syms = p.of.get(part, []) if part else p.all()
    v = {s: x for s in syms if (x := d.v(f"co:{s}:{k}")) is not None and (not m[5] or d.v(f"co:{s}:pe") is not None)}
    if who in v and v[who] < max(v.values()) - NEAR:
        return f"{max(v, key=v.get)} has more"


@claim(r"\{([^}:]+)\} by revenue, <(\d+)>")
def _largest_by_revenue(d, ln, m):
    v = {s: x for s in _parts(d).all() if (x := d.v(f"co:{s}:revenue")) is not None}
    if m[1] in v and "largest" in ln.text and "largest of" not in ln.text and v[m[1]] < max(v.values()) - NEAR:
        return f"{max(v, key=v.get)} has more"


@claim(r"^(?:Largest of(?: the <\d+> of)?|The one of) <(\d+)> companies(?: with a figure)?: (.+?)\.")
def _largest_of(d, ln, m):
    names = re.findall(r"\{([^}]+)\}", m[2])
    part = ln.cells[int(m[1])]["ref"].split(":")[1]
    v = {s: x for s in _parts(d).of.get(part, []) if (x := d.v(f"co:{s}:revenue")) is not None}
    rest = [x for s, x in v.items() if s not in names]
    if v and all(n in v for n in names) and rest and max(rest) > min(v[n] for n in names) + NEAR:
        return "a larger one is not named"


@claim(r"\{([^}:]+)\} has the highest (EBITDA margin|return on assets) in \{layer:([^}]+)\}")
def _highest_in(d, ln, m):
    k = "ebitda" if m[2].startswith("EBITDA") else "roa"
    v = {s: x for s in _parts(d).of.get(m[3], []) if (x := d.v(f"co:{s}:{k}")) is not None}
    if m[1] in v and v[m[1]] < max(v.values()) - NEAR:
        return f"{max(v, key=v.get)} has more"


_MEASURE = {"EBITDA margin": "ebitda", "return on assets": "roa", "ROCE": "roce", "ROE": "roe", "net margin": "net", "P/E": "pe"}


@claim(r"^(.*)\{layer:([^}]+)\} (?:has the widest|leads(?: the parts)? on) (EBITDA margin|net margin|ROCE|ROE)|The widest margin is in \{layer:([^}]+)\}")
def _leads(d, ln, m):
    k, x = _MEASURE.get(m[3] or "EBITDA margin", ""), m[2] or m[4]
    v = _layers(d, f"{k}:median")
    shown = {y: c for y, c in v.items() if d.cells[f"layer:{y}:{k}:median"]["text"] != "few"}
    if x in shown and shown[x] < max(shown.values()) - NEAR:
        return f"{max(shown, key=shown.get)} has more"
    many = re.match(r"Of the (\w+) parts shown, ", m[1] or "")
    if many and (rows := [len(meta["rows"]) for *_, meta in _blocks(d, "scorecard") if meta.get("rows")]) and _NUMBER.get(many[1]) not in rows:        # ov r35's title, r36's check of it
        return f"{rows[0]} parts are shown, not {many[1]}"


@claim(r"^(?:Of the \w+ parts shown, )?\{layer:([^}]+)\} and \{layer:([^}]+)\} lead(?: the parts)? on ([^,]+), each with a median of <")
def _lead_both(d, ln, m):
    k = _MEASURE.get(m[3], "")
    said = {x: d.cells[f"layer:{x}:{k}:median"]["text"] for x in _layers(d, f"{k}:median")}
    best = max((v for x, v in _layers(d, f"{k}:median").items() if said[x] != "few"), default=None)
    if m[1] in said and m[2] in said and (said[m[1]] != said[m[2]] or abs(_layers(d, f"{k}:median")[m[1]] - best) > 0.05 + NEAR):
        return "the two don't lead together"


@claim(r"net margins\) (spend more than they earn|keep <\d+> of revenue as net profit): ")
def _bridge(d, ln, m):
    kept, costs, below = (d.v(f"theme:bridge_{k}:weighted") for k in ("net", "costs", "below"))
    left = None if costs is None or below is None else round(100 - costs - below, 6)          # (nil is nil, never -3.6e-15: an industry that kept 0.0% "spent more than it earned")
    if left is not None and (m[1].startswith("spend") != (left < 0) or m[1].startswith("keep") and kept is not None and abs(kept - left) > 0.15 + NEAR):
        return f"{left:g} of every hundred is left"


@claim(r"^(?:What the figures show: )?(.*?)\{layer:([^}]+)\} has the highest median ([^,]+), <(\d+)>, and \{layer:([^}]+)\} the lowest, <(\d+)>")
def _highest_lowest(d, ln, m):
    k = _MEASURE.get(m[3])
    if not k:
        return None
    v = _layers(d, f"{k}:median")
    named = re.findall(r"\{layer:([^}]+)\}", m[1])
    pool = {x: v[x] for x in v if (x in named if m[1].startswith("Of {") else x not in named if m[1].startswith("Leaving out") else True)}
    if "parts of" in m[1] or "Of the" in m[1] and "with a median" not in m[1]:
        pool = {x: v[x] for x in (m[2], m[5]) if x in v}
    if m[2] in pool and m[5] in pool and (pool[m[2]] < max(pool.values()) - NEAR or pool[m[5]] > min(pool.values()) + NEAR):
        return "another part is higher or lower"


@claim(r"\{layer:([^}]+)\} has a higher median ([^,]+?) than \{layer:([^}]+)\}, <(\d+)> against <(\d+)>")
def _higher(d, ln, m):
    a, b = ln.v(m[4]), ln.v(m[5])
    if a is not None and b is not None and a <= b:
        return f"{a:g} is not above {b:g}"


@claim(r"<(\d+)> of the operating profit comes from (.+)$")
def _pool_top(d, ln, m):
    names = re.findall(r"\{layer:([^}]+)\}", m[2])
    v = {r.split(":", 2)[2]: value(c) for r, c in d.cells.items() if r.startswith("pic:opshare:") and value(c) is not None}
    if not names or any(n not in v for n in names):
        return None
    if _off(sum(v[n] for n in names), ln.cells[int(m[1])], 0.0002):
        return f"they make {sum(v[n] for n in names):.1f}%"
    if max((x for n, x in v.items() if n not in names), default=0) > min(v[n] for n in names) + NEAR:
        return "a larger part is not named"


@claim(r"Weighted by what they sell, the companies together keep (more|less)")
def _weighted(d, ln, m):
    a, b = d.v("theme:ebitda:weighted") or d.v("theme:bridge_ebitda:weighted"), d.v("theme:ebitda:median")
    if a is not None and b is not None and (a > b) != (m[1] == "more"):
        return f"{a:g} together, {b:g} in the middle"


@claim(r"\{([^}:]+)\} leads with <(\d+)> of (?:the part's|its companies') ")
def _leads_part(d, ln, m):
    ref = str(ln.cells[int(m[2])].get("ref") or "")
    of = ref.split(":share:")[-1]
    more = [r for r, c in d.cells.items() if r.endswith(f":share:{of}") and (value(c) or 0) > (ln.v(m[2]) or 0) + NEAR]
    if f"co:{m[1]}:share:" not in ref or more:
        return f"{more[0].split(':')[1]} has more" if more else "the share is another company's"


@claim(r"[Oo]f the (\w+) largest by revenue(?P<both> with both figures)?, \{([^}]+)\} (?:grew fastest|shrank least), at <(\d+)>")
def _grower(d, ln, m):
    for *_, b, meta in _blocks(d, "scatter"):
        # the picture of growth alone: the page of a theme on the web draws its valuation as dots too, with another measure across
        pts = [p for p in meta.get("points") or [] if isinstance(p.get("size"), int | float)
               and str(((p.get("cells") or {}).get("x") or {}).get("ref") or "").endswith(":sales_3y")]
        top = sorted(pts, key=lambda p: -p["size"])[:_NUMBER.get(m[1], 10)]
        if top and m[3] in {p["key"] for p in top} and max(p["x"] for p in top) > next(p["x"] for p in top if p["key"] == m[3]) + NEAR:
            return "another of them grew faster"
        if top and pts and not m["both"] and any((g.get("size") or 0) > top[-1]["size"] for g in meta.get("dropped") or []):
            return "a larger company has no growth figure"


def _drawn_lines(d: Doc, key: str) -> list[dict]:
    """The chart a trend's title is on: the small multiples with a line of `key`."""
    for *_, meta in _blocks(d, "small_multiples"):
        gs = [g for g in meta.get("groups") or [] if g.get("points")]
        if any(g.get("key") == key for g in gs) and len(gs) > 1:
            yield gs


@claim(r"\{([^}:]+)\} has the (highest|lowest) (.+?)(?: of the [^,]*)?, <(\d+)>(?:; the median of the <(\d+)>|$)")
def _best_kpi(d, ln, m):
    ref = ln.cells[int(m[4])]["ref"]
    tail = ref.split(":", 2)[2] if ref.count(":") > 1 else ""
    for *_, meta in _blocks(d, "share_bars", "layer_bars"):
        rows = {i.get("key"): value(i.get("cell")) for i in meta.get("items") or [] if str((i.get("cell") or {}).get("ref") or "").endswith(tail) and tail}
        if m[1] in rows and None not in rows.values():
            top = (max if m[2] == "highest" else min)(rows.values())
            if abs(rows[m[1]] - top) > NEAR:
                return f"another has {top:g}"


@claim(r"\{(?:layer:)?([^}]+)\} (?:grew (?:fastest|faster)|shrank (?:least|less))(?: of the \w+ [a-z ]*?companies[a-z ]*?)?(?: over (\w+) years)?")
def _fastest(d, ln, m):
    if "largest by revenue" in ln.text:
        return None
    from .deepdive import tiny_base
    ref = next((c["ref"] for c in ln.cells if ":series@" in c["ref"] or ":hist:" in c["ref"]), "")
    for gs in _drawn_lines(d, m[1]):
        if not any(c["ref"] == ref for g in gs for p in g["points"] for c in [p.get("cell") or {}]):
            continue

        def years(g):
            a, z = (re.search(r"(\d{4})", str(g["points"][i]["label"])) for i in (0, -1))
            return max(int(z[1]) - int(a[1]), 1) if a and z else len(g["points"]) - 1

        def rate(g):
            a, z = g["points"][0]["value"], g["points"][-1]["value"]
            return (z / a) ** (1 / years(g)) if a and a > 0 and z >= 0 else 0.0
        me = next(g for g in gs if g.get("key") == m[1])
        faster = [g["name"] for g in gs if rate(g) > rate(me) + 1e-9 and tiny_base([p["value"] for p in g["points"]], len(g["points"]) - 1) is None]
        if faster:
            return f"{faster[0]} grew faster"
        if m[2] and _NUMBER.get(m[2]) != years(me):
            return f"{years(me)} years of growth, not {m[2]}"


@claim(r"\{layer:([^}]+)\} ends (\w+) years with the wide(?:st|r) (?:EBITDA|net) margin")
def _widest_end(d, ln, m):
    ref = next((c["ref"] for c in ln.cells if ":series@" in c["ref"]), "")
    for gs in _drawn_lines(d, m[1]):
        if any((p.get("cell") or {}).get("ref") == ref for g in gs for p in g["points"]):
            end = {g["key"]: g["points"][-1]["value"] for g in gs}
            if end[m[1]] < max(end.values()) - NEAR:
                return f"{max(end, key=end.get)} ends wider"


@claim(r"^<(\d+)> of <(\d+)> companies$|<(\d+)> of the <(\d+)> (?:measures|companies)|[Oo]f its <(\d+)> companies, <(\d+)> have")
def _count_of(d, ln, m):
    if any(c.get("kind") != "count" for c in ln.cells[:2]):
        return None
    a, b = (ln.v(x) for x in ([m[1], m[2]] if m[1] else [m[3], m[4]] if m[3] else [m[6], m[5]]))
    if a is not None and b is not None and a > b:
        return f"{a:g} of {b:g}"


@claim(r"parts make(?: it)? up|<(\d+)> parts, <(\d+)> with companies")
def _parts_up(d, ln, m):
    a, b = d.v("model:layers"), d.v("model:layers:counted")
    if a is not None and b is not None and b > a:
        return f"{b:g} parts of {a:g}"


# ---------- the check ----------
def _measure(ref: str) -> str:
    """What a comparison's figure is of, without its company and its year: "rs:net_margin", "pe"."""
    head = _plain(ref).split("~")[0].split("@")[0]
    return head.split(":", 2)[2] if head.startswith("co:") else head


def _ranked(d: Doc, ln: Line) -> str | None:
    """A comparison's title sets the largest figure of one measure against the smallest ("X kept the largest share of its sales …; Y the smallest"): what
    is wrong with it, "" when its figures bear it out, None when it is no such sentence. A loss is ranked by its sign, as it is written."""
    if d.kind not in COMPARE or not 1 <= len(ln.cells) <= 2 or any("~" not in str(c.get("ref")) for c in ln.cells) or len({_measure(c["ref"]) for c in ln.cells}) > 1:
        return None
    if not re.search(r"\b(?:the (?:most|least|highest|lowest|largest|smallest|fewest|same|larger|higher|slowest)|more|grew|fell|faster|fastest|slowest|nearest|earned|kept|than|against|made a net loss|"
                     r"lost|spent|generated|brought in|used|highest|lowest|have the same|had the same)\b|below nil", ln.text):
        return None
    what, said = _measure(ln.cells[0]["ref"]), set(_PERIOD.findall(ln.printed))
    of: dict[str, tuple[float, str, str]] = {}
    for r, c in d.cells.items():
        if "~" not in r or "#size" in r or _measure(r) != what or value(c) is None:
            continue
        sym, y = r.split("~")[1], r.split("~")[0].split("@")[-1]
        if (y in said or not said or not _PERIOD.search(y)) and (sym not in of or (y[-4:], y) > (of[sym][1][-4:], of[sym][1])):
            of[sym] = value(c), y, c["text"]
    ends = re.split(r"<\d+>", ln.text)
    sides = [re.findall(r"\{([^}:]+)\}", ends[0]), re.findall(r"\{([^}:]+)\}", "".join(ends[1:]))]
    for i, (c, pick) in enumerate(zip(ln.cells, (max, min), strict=False)):
        sym = c["ref"].split("~")[1]
        if sym not in of:
            return None
        if sym not in sides[i]:
            return f"the figure is {sym}'s"
        far = pick(of, key=lambda x: of[x][0])
        if of[far][2] != of[sym][2]:          # (two figures that print the same are the same)
            return f"{far} has {of[far][2]}, {sym} {of[sym][2]}"
    if len(ln.cells) == 1 and len({t for *_, t in of.values()}) > 1:
        return "they are not the same"
    return ""


def _ranks(d: Doc) -> Iterator[Fault]:
    for sid, bid, path, sp in d.lines:
        if path and path[-1] in _TITLES or not bid:
            if why := _ranked(d, ln := Line(sp)):
                yield Fault(sid, bid, _item(path), f"“{ln.printed[:140]}”: {why}")


def _face(d: Doc) -> Iterator[Fault]:
    """"X has the largest figure on five of these eight": counted again from the bars beside it."""
    if d.kind not in COMPARE:
        return
    for s in d.spec.get("sections") or []:
        rows = next((b["meta"]["measures"] for b in s.get("blocks") or [] if b.get("kind") == "face_bars" and (b.get("meta") or {}).get("measures")), None)
        ln = Line(s.get("headline_spans") or [])
        m = re.search(r"(?:each have|has) the larg(?:est|er) figure on (all )?(\w+) of these(?: (\w+))?", ln.text)
        if not rows or not m:
            continue
        led = dict.fromkeys(_companies(d), 0)
        for r in rows:
            got = {k: c for k, c in r["cells"].items() if value(c) is not None}
            top = max(got.values(), key=value)["text"] if got else ""
            first = [k for k, c in got.items() if c["text"] == top]
            if len(first) == 1:
                led[first[0]] += 1
        named, n, of = re.findall(r"\{([^}:]+)\}", ln.text[:m.start()]), _NUMBER.get(m[2]), _NUMBER.get(m[3]) if m[3] else len(rows)
        if of != len(rows) or n != max(led.values()) or sorted(named) != sorted(k for k, x in led.items() if x == n):
            yield Fault(str(s.get("id") or ""), "", (), f"“{ln.printed[:140]}”: the bars give {led} of {len(rows)}")


FIGURES: tuple[Rule, ...] = (_prints, _wholes, _company, _peers, _theme, _ranks, _face)


def _sentences(d: Doc) -> Iterator[Fault]:
    for sid, bid, path, sp in d.lines:
        ln = Line(sp)
        for pat, fn in CLAIMS:
            for m in pat.finditer(ln.text):
                if why := fn(d, ln, m):
                    yield Fault(sid, bid, _item(path), f"“{ln.printed[:140]}”: {why}")


def faults(kind: str, spec: dict) -> list[Fault]:
    """Every printed line of a document that its own figures do not bear out."""
    d = read(kind, spec)
    return list(dict.fromkeys(f for rule in (*FIGURES, _sentences) for f in rule(d)))


# the lists a line can be left out of and the rest still stands; the titles and notes that can go alone
_LINES = {"icons": ("items",), "kpi_tiles": ("tiles",), "seats": ("rows",)}
_TITLES = frozenset({"headline_spans", "web_headline", "headline"})
_NOTES = frozenset({"lead", "sub", "foot", "excluded_note", "how_to_read", "title", "missing", "coverage", "kept", "peer", "under"})


def _without(b: dict, path: tuple, name: str) -> bool:
    """Leaves one line out of a block (changed in place), if it can go alone."""
    at: dict = b
    for p in path[:-1]:
        at = at[p]
    last = path[-1] if path else None
    if isinstance(last, int):
        if not (path[:-1] == ("rows",) or path[:-1] and path[0] == "meta" and path[1] in _LINES.get(str(b.get("kind")), ())) or len(at) < 2:
            return False
        at[last] = None          # (taken out of its list once every line of the block is dealt with)
        return True
    if last in _TITLES:
        at[last] = name if isinstance(at[last], str) else [{"text": name}]
        return True
    if last in _NOTES:
        at[last] = "" if isinstance(at[last], str) else []
        return True
    return False


def mended(kind: str, spec: dict) -> tuple[dict, list[Fault]]:
    """(the document without the lines its own figures do not bear out, those lines). What can't go alone is left for `faults` to find again: its page is
    left out by engine_door.cleared."""
    bad = faults(kind, spec)
    if not bad:
        return spec, []
    out = copy.deepcopy(spec)
    for s in out.get("sections") or []:
        sid, name = str(s.get("id") or ""), str(s.get("title") or "")
        mine = [f for f in bad if f.section == sid]
        if any(not f.block for f in mine):
            s.update({"headline_spans": [{"text": name}]} if s.get("headline_spans") else {"headline": name})
        for b in s.get("blocks") or []:
            own = [f for f in mine if f.block and f.block == str(b.get("id") or "")]
            for path in {f.path for f in own}:
                _without(b, path, str(b.get("title") or "") or name)
            for where in {f.path[:-1] for f in own if f.path and isinstance(f.path[-1], int)}:
                at = b
                for p in where:
                    at = at[p]
                at[:] = [x for x in at if x is not None]
        _with_their_table(s)
    return out, bad


def _with_their_table(s: dict) -> None:
    """A row that left a table takes its bar out of the picture drawn from that table: the two name the same parts (C5), so a picture that kept it failed with
    its whole page."""
    rows = {b.get("id"): {r.get("key") for r in b.get("rows") or []} for b in s.get("blocks") or [] if b.get("kind") == "table"}
    for b in s.get("blocks") or []:
        m = b.get("meta") or {}
        if not m.get("members") or m.get("table") not in rows:
            continue
        gone = set(m["members"]) - rows[m["table"]]
        if not gone:
            continue
        for k, v in m.items():
            if isinstance(v, list):
                m[k] = [x for x in v if (x.get("key") if isinstance(x, dict) else x) not in gone]


_CLAIMING = re.compile(r"\b(?:every|largest|smallest|highest|lowest|fastest|slowest|widest|most|least|half(?!-year)|more than|less than|fewer|above|below|grew|fell|rose|shrank|higher|lower|leads?|only|"
                       r"none of|twice|times|all of)\b")


# sentences whose figures are held above by their ids, and whose words claim nothing more
_HELD = re.compile(r"^Dashed ring|^The <\d+> companies that file every figure|owes? more than (?:its|their) equity, of|^The three largest companies hold|"
                   r"^(?:Of|For|Spent for|Costs and losses for) every <\d+>|its peers are compared below|parts, and the largest companies of each|^Revenue at \{|^\{[^}]+\} has <\d+> of the (?:sales|income|revenue) of|^Of the <\d+> companies with a revenue figure, \{[^}]+\} has <\d+> of the (?:sales|income)|^\{[^}]+\} \(<\d+> compan")


def unproven(kind: str, spec: dict) -> list[str]:
    """The sentences with a claim in words and a figure in them that no rule here reads: for the tests and the reader of a new template."""
    d = read(kind, spec)
    skip = {_periods}
    return [ln.text for *_, sp in d.lines if (ln := Line(sp)).cells and not ln.quoted and _CLAIMING.search(ln.text) and not _HELD.search(ln.text)
            and not any(p.search(ln.text) for p, fn in CLAIMS if fn not in skip) and _ranked(d, ln) is None]
