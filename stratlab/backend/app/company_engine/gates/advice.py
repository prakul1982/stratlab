"""H: the advice line (company plan sections 7 "S" and 9): a company deck states filed facts with their sources, never an opinion on the
security. Each check reads the DocSpec's printed words (titles, headlines, how-to-read lines, column labels, cells and spans), never the
model, so it runs on any company document.

- S1 (P0): no target price, rating or recommendation words, and none of the plan's banned words for named companies (9.2), in any of our
  words. Another's words printed as they are (a filing's title, a holder's name: cells marked "outlet" or "name") are theirs, not ours;
  words AI wrote (cells marked "ai") are ours and are checked.
- S2 (P0): the valuation pages (peers, valuation, what the price assumes, and the cover's tiles) hold history and arithmetic over named
  inputs only: no "fair value", "upside", "cheap" or "undervalued", and no single base case.
- S3 (P0): the disclaimer and the AI-use line are on the cover and on the method page.
- S4 (P1): every price and multiple carries its date: a section printing one prints the close it is as of (the header's prices date or
  the company's close date).

`banned_in(text)` is the one test of words, used by the section builders to keep AI-written lines that would fail S1 off the page."""
from __future__ import annotations

import re
from typing import Any, Iterator

from ...theme_engine.contracts import Contract, Finding, to_json

# 9.2's banned words for named companies, and the recommendation words of 9.1 (whole words, any case)
BANNED = ("fraud", "fraudulent", "manipulation", "siphon", "siphoned", "siphoning", "diversion", "scam", "shady", "suspicious", "cooked",
          "window dressing", "red flag", "red flags", "governance failure", "risky management", "avoid", "sell", "buy", "target", "targets",
          "undervalued", "overvalued", "cheap", "expensive", "fair value", "upside", "downside target", "target price", "price target",
          "accumulate", "outperform", "underperform", "overweight", "underweight", "strong buy", "recommend", "recommended",
          "we recommend", "buy rating", "sell rating", "hold rating", "multibagger", "must own", "top pick")
VALUATION_WORDS = ("fair value", "upside", "downside", "cheap", "cheaper", "undervalued", "overvalued", "intrinsic value", "base case",
                   "should trade", "re-rating", "rerating", "worth more", "worth less", "price target", "target price", "mispriced")
VALUATION_SECTIONS = frozenset({"cover", "peers", "valuation", "assumes"})
DATED_SECTIONS_EXEMPT = frozenset({"appendix"})
DISCLAIMER_KEY = "Not investment advice"
AI_KEY = "How AI was used"
NEEDS_NOTICE = ("cover", "method")
PRICE_KEYS = frozenset({"cap", "pe", "pb", "ev_ebitda", "div_yield", "close", "p_ev"})
DATE_REFS = ("header:prices_as_of", "px:close_to", "px:month_to")          # rel225: the day of the last close a chart draws dates it too
OTHERS = ("outlet", "name", "layer")         # another's words or a proper name, printed as they are

_rx = {}


def _compiled(words: tuple[str, ...]) -> re.Pattern:
    if words not in _rx:
        _rx[words] = re.compile(r"(?<![\w-])(" + "|".join(re.escape(w).replace(r"\ ", r"[\s-]+") for w in sorted(words, key=len, reverse=True))
                                + r")(?![\w-])", re.I)
    return _rx[words]


def banned_in(text: str, words: tuple[str, ...] = BANNED) -> list[str]:
    """The banned words (lower case, in order, each once) a text says."""
    seen = []
    for m in _compiled(words).finditer(str(text or "")):
        w = " ".join(m.group(1).lower().replace("-", " ").split())
        if w not in seen:
            seen.append(w)
    return seen


def _f(code: str, sev: str, subject: str, message: str, refs: list[str] | None = None) -> Finding:
    return Finding(code=code, severity=sev, subject=subject, message=message[:300], refs=refs or [])


def _doc(spec: Any) -> dict:
    return to_json(spec) if isinstance(spec, Contract) else dict(spec or {})


def _cells(x: Any, where: str) -> Iterator[tuple[str, dict]]:
    """(where, cell) for every printed cell (a dict with a "text") inside a block's rows or meta."""
    if isinstance(x, dict):
        if isinstance(x.get("text"), str):
            yield where, x
        for k, v in x.items():
            if not (k == "text" and isinstance(v, str)):
                yield from _cells(v, f"{where}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _cells(v, f"{where}[{i}]")


def ours(section: dict) -> Iterator[tuple[str, str]]:
    """(where, words) of every piece of a section that is our wording: its title, headline words, block titles, how-to-read lines and
    column labels, and every cell that is not a figure (a ref'd cell prints a number) nor another's words."""
    sid = section.get("id") or ""
    yield f"{sid}.title", str(section.get("title") or "")
    for i, sp in enumerate(section.get("headline_spans") or []):
        if isinstance(sp, dict) and not sp.get("ref") and not any(k in sp for k in OTHERS):
            yield f"{sid}.headline[{i}]", str(sp.get("text") or "")
    for b in section.get("blocks") or []:
        base = f"{sid}.{b.get('id') or b.get('kind')}"
        for t in (b.get("title"), b.get("how_to_read"), b.get("excluded_note")):
            if t:
                yield base, str(t)
        for c in b.get("columns") or []:
            yield f"{base}.columns", str(c.get("label") or "")
        for name in ("rows", "meta"):
            for where, c in _cells(b.get(name), f"{base}.{name}"):
                if c.get("ref") or any(k in c for k in OTHERS):
                    continue
                yield where, c["text"]


def _refs(x: Any) -> Iterator[str]:
    if isinstance(x, dict):
        r = x.get("ref")
        if isinstance(r, str) and r:
            yield r
        for v in x.values():
            yield from _refs(v)
    elif isinstance(x, list):
        for v in x:
            yield from _refs(v)


def named(doc: dict) -> tuple[str, ...]:
    """ov r1 (Target Hospitality: its whole deck was held, its cover saying "target"): every company the document names, in full and as its pages
    print it, the longest first: a word of a company's own name is no word of ours."""
    from ...theme_engine.narrative.text import short_name
    full = {str((doc.get("header") or {}).get("name") or "")}
    for s in doc.get("sections") or []:
        full |= {str(s.get("title") or "")} if (s.get("kind") or s.get("id")) == "cover" else set()
        full |= {c["text"] for b in s.get("blocks") or [] for k in ("rows", "meta") for _, c in _cells(b.get(k), "") if c.get("name")}
    full = {x.strip() for x in full if x.strip()}
    return tuple(sorted(full | {short_name(x) for x in full}, key=lambda x: (-len(x), x)))


def without(text: str, names: tuple[str, ...]) -> str:
    """The text with those names left out (in the names' own letters: "a target" beside Target Corp is still our word)."""
    for n in names:
        if n and n in text:
            text = re.sub(r"(?<![\w-])" + re.escape(n) + r"(?!\w)", " ", text)
    return text


def s1(spec: Any) -> list[Finding]:
    out = []
    doc = _doc(spec)
    names = named(doc)
    for s in doc.get("sections") or []:
        for where, t in ours(s):
            got = banned_in(t) and banned_in(without(t, names))
            if got:
                out.append(_f("S1", "P0", f"company:{where}", f"recommendation or banned words: {', '.join(got)}: '{t[:90]}'"))
    return out


def s2(spec: Any) -> list[Finding]:
    out = []
    doc = _doc(spec)
    names = named(doc)
    for s in doc.get("sections") or []:
        if (s.get("kind") or s.get("id")) not in VALUATION_SECTIONS:
            continue
        for where, t in ours(s):
            got = banned_in(t, VALUATION_WORDS) and banned_in(without(t, names), VALUATION_WORDS)
            if got:
                out.append(_f("S2", "P0", f"company:{where}", f"a valuation page speaks of a value of its own: {', '.join(got)}: '{t[:90]}'"))
    return out


def _says(section: dict, key: str) -> bool:
    return any(key.lower() in t.lower() for _w, t in ours(section))


def s3(spec: Any) -> list[Finding]:
    secs = {s.get("kind") or s.get("id"): s for s in _doc(spec).get("sections") or []}
    out = []
    for kind in NEEDS_NOTICE:
        s = secs.get(kind)
        if s is None:
            out.append(_f("S3", "P0", f"company:{kind}", f"no {kind} page to carry the disclaimer and the AI-use line"))
            continue
        for key, what in ((DISCLAIMER_KEY, "the disclaimer"), (AI_KEY, "the AI-use line")):
            if not _says(s, key):
                out.append(_f("S3", "P0", f"company:{s.get('id')}", f"{what} is not on the {kind} page"))
    return out


def price_ref(ref: str, symbols: set[str] | None = None) -> bool:
    """Whether an id prints a price or a multiple: a company's or a peer's market value, multiple, yield or close, the peers' median of
    one, or the 52-week range."""
    if ref.startswith(("px:", "val:")):          # cdeck2b: the multiple over the months drawn too
        return True
    if ref.startswith("co:"):
        parts = ref.split(":", 2)
        return len(parts) == 3 and parts[2].split("#")[0] in PRICE_KEYS
    return False


def _dated(section: dict) -> bool:
    for r in _refs(section):
        if r in DATE_REFS or r.endswith(":close_date"):
            return True
    return False


def s4(spec: Any) -> list[Finding]:
    out = []
    for s in _doc(spec).get("sections") or []:
        if (s.get("kind") or "") in DATED_SECTIONS_EXEMPT:
            continue
        priced = sorted({r for r in _refs(s) if price_ref(r)})
        if priced and not _dated(s):
            out.append(_f("S4", "P1", f"company:{s.get('id')}", f"prices or multiples with no date on the page: {', '.join(priced[:4])}",
                          priced[:8]))
    return out


def check(spec: Any) -> list[Finding]:
    """S1-S4 on one company document."""
    return s1(spec) + s2(spec) + s3(spec) + s4(spec)
