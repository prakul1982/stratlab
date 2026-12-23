"""H: W1-W8, what a reader of the company deck sees on its pages that the other checks did not read (cfix191: the live MARUTI deck graded
A 100 with every one of these on its pages). Each is P1, and any of them holds the deck's grade under A (READER_CODES,
gates/run.held_under_a): a page a reader finds wrong is never a clean build, whatever else it scores.

- W1 a unit said twice: a figure's own unit followed by the same unit in words ("31.8x times earnings", "12.0% per cent");
- W2 an axis whose unit is not its measure's: a chart's axis label names a unit the figures on it are not in ("P/E (%)" over multiples);
- W3 the company missing from its own comparison: in a table of the company beside its peers, the company's cell is "–" where the model
  holds its figure for that measure (its ROCE and ROE "–" while page 7 draws them); a column that only one of four or more rows fills
  (every peer's five-year sales growth "–"); a chart that says "The company is marked" with no dot of the company's;
- W4 a sentence of ours printed twice in a section ("Arithmetic on today's price, not a forecast." twice in a row);
- W5 a count of one with a plural ("1 changes of its officers filed", "1 were met"), and a lender's "Revenue ... were" (its "Sales ... were"
  with the noun changed and the verb not);
- W6 a half-empty page: a page whose cards, tiles or lines need under half of it, their boxes stretched to fill it (the layout's own fill,
  D1, reads the boxes, so a page of one card reads as full);
- W7 (fix200) a title's figure its own chart draws differently: the title states a measure of the company's (its cash from operations to
  net profit) that a chart on the same page draws, as a figure the chart does not draw (the live MSFT deck: "131.0% of net profit over
  five years", the years added up, over a chart whose latest point read 136.8%). hist201: an industry measure too ("kpi:gnpa@Sep 2026"):
  a lender page's title states the latest and first periods its chart draws, never another period's figure; a family median is no
  measure of the company's;
- W8 (depth210) an industry page without the industry's figures: the company's own industry measures (the lens section's table of every
  measure) with a figure for under half of those it lists (the live MARUTI deck, A 100, over a page of "not stored yet" and "not
  disclosed"). A measure that does not apply to the company, or is not filed in its market, is not counted.

Pure: each reads the document's JSON (and the model for W3, the laid-out pages for W6). Nothing here changes a document."""
from __future__ import annotations

import re
from typing import Any, Iterator

from ...theme_engine.contracts import Contract, Finding, to_json

READER_CODES = frozenset({"W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"})
NO_FIGURE = "the industry page is left out, with a figure for none of the"        # W8 with no figure at all (run.EMPTY_SCORE)
HALF_MEASURES = 0.5             # W8: the share of the industry's measures listed that must have a figure
MEASURES_MIN = 4                # ... on a page that lists at least this many
SENTENCE_WORDS = 3
ONE_ROW_MIN = 4                 # W3: a column only one row fills, in a table of this many rows or more
HALF = 0.5                      # W6: a page its blocks' drawn content fills under half of
# W6: the visuals whose drawn content does not grow with their box (cards, tiles, a diagram's boxes, a words block): a page of them is as
# full as they need, never as their stretched box; a chart's lines, bars and dots spread over whatever height it is given
FIXED_KINDS = frozenset({"icons", "kpi_tiles", "nodes", "lanes"})

DOUBLED = [(re.compile(r"\d\s?x\s+times\b", re.I), "a multiple's x followed by 'times'"),
           (re.compile(r"%\s*(?:per\s?cent|percent)\b", re.I), "a % followed by 'per cent'"),
           (re.compile(r"\b(?:cr|crore)\s+crores?\b", re.I), "crore said twice"),
           (re.compile(r"\blakh\s+(?:cr\s+)?lakhs?\b", re.I), "lakh said twice"),
           (re.compile(r"\bpts\s+(?:percentage\s+)?points\b", re.I), "points said twice"),
           (re.compile(r"\bdays\s+days\b", re.I), "days said twice"),
           (re.compile(r"₹\s?[\d.,]+(?:\s*(?:cr|lakh cr|crore))?\s+rupees\b", re.I), "a ₹ amount followed by 'rupees'")]
# W5: words that end in "s" and are singular
SINGULAR_S = frozenset({"business", "series", "news", "analysis", "basis", "status", "process", "gas", "bus", "plus", "less", "its", "this",
                        "was", "has", "is", "as", "us", "yes", "thus", "focus", "bonus", "census", "lens", "access", "class", "loss",
                        "address", "progress", "success", "crisis", "thesis", "chassis", "corpus"})
ONE_PLURAL = re.compile(r"(?<![\d.,+\-−/])\b1\s+(?:([a-z]+s)\b|(?:[a-z]+\s+)?(were)\b)")
SINGULAR_WERE = re.compile(r"\bRevenue\b[^.;:]{0,40}?\bwere\b")
UNIT_IN_LABEL = re.compile(r"\(([^()]*)\)\s*(?:→)?\s*$")
SCATTER_DEFAULT_UNIT = "%"      # theme viz/points.margin_growth's own default, used when the block names none (bridge passes meta's)
QUOTED = ("outlet", "name", "quote", "words")


def _f(code: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity="P1", subject=subject, message=message[:300])


def _doc(spec: Any) -> dict:
    return to_json(spec) if isinstance(spec, Contract) else dict(spec or {})


def _is_spans(x) -> bool:
    return isinstance(x, list) and bool(x) and all(isinstance(s, dict) and isinstance(s.get("text"), str) for s in x)


def _joined(spans: list[dict]) -> str:
    """Spans as printed, another's words (a filing's title, a holder's name, a quote) left out: they are not ours to check."""
    return "".join(" … " if any(k in s for k in QUOTED) else str(s.get("text") or "") for s in spans)


def _texts_in(x, where: str) -> Iterator[tuple[str, str]]:
    if _is_spans(x):
        yield where, _joined(x)
        return
    if isinstance(x, dict):
        if isinstance(x.get("text"), str) and not x.get("ref") and not any(k in x for k in QUOTED):
            yield where, x["text"]
        for k, v in x.items():
            if isinstance(v, (dict, list)):
                yield from _texts_in(v, f"{where}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _texts_in(v, f"{where}[{i}]")


def texts(section: dict) -> Iterator[tuple[str, str]]:
    """(where, text) of every piece of words a section prints as we wrote it, figures in their place: its headline, its blocks' titles,
    how-to-read lines and notes, and the words in their rows and pictures (a words block's spans read whole)."""
    sid = section.get("id") or ""
    if section.get("headline"):
        yield f"{sid}.headline", str(section["headline"])
    for b in section.get("blocks") or []:
        base = f"{sid}.{b.get('id') or b.get('kind')}"
        for k in ("title", "how_to_read", "excluded_note"):
            if b.get(k):
                yield f"{base}.{k}", str(b[k])
        for name in ("rows", "meta"):
            if name == "rows" and b.get("kind") == "table":
                continue                    # a table's cells are figures and names, a row each: their repeats are its rows
            yield from _texts_in(b.get(name), f"{base}.{name}")


def prose(section: dict) -> Iterator[tuple[str, str]]:
    """The section's sentences of our own (W4): its how-to-read lines, notes and words blocks (a title, a card or a table's row is a
    label, said once where it stands)."""
    sid = section.get("id") or ""
    for b in section.get("blocks") or []:
        base = f"{sid}.{b.get('id') or b.get('kind')}"
        for k in ("how_to_read", "excluded_note"):
            if b.get(k):
                yield f"{base}.{k}", str(b[k])
        if b.get("kind") == "text":
            for r in b.get("rows") or []:
                if _is_spans(r.get("spans")):
                    yield f"{base}.words", _joined(r["spans"])


# ---------- W1 ----------
def w1(spec: dict) -> list[Finding]:
    out = []
    for s in spec.get("sections") or []:
        for where, t in texts(s):
            for rx, what in DOUBLED:
                if m := rx.search(t):
                    out.append(_f("W1", f"company:{where}", f"a unit said twice ({what}): '…{t[max(0, m.start() - 30):m.end() + 20]}…'"))
    return out


# ---------- W2 ----------
def _cell_unit(c) -> str:
    t = str((c or {}).get("text") or "").strip() if isinstance(c, dict) else ""
    if t.endswith("%"):
        return "%"
    if re.search(r"\d\s?x$", t):
        return "x"
    return ""


def _shown(label: str, meta: dict) -> str:
    """The axis label as drawn (bridge passes the block's "unit"; without one the scatter's own default is drawn after the label)."""
    unit = meta["unit"] if "unit" in meta else SCATTER_DEFAULT_UNIT
    return f"{label} ({unit})" if unit else label


def w2(spec: dict) -> list[Finding]:
    out = []
    for s in spec.get("sections") or []:
        for b in s.get("blocks") or []:
            meta = b.get("meta") or {}
            if b.get("kind") != "scatter" or not isinstance(meta.get("points"), list):
                continue
            for axis in ("x", "y"):
                shown = _shown(str(meta.get(f"{axis}_label") or ""), meta)
                m = UNIT_IN_LABEL.search(shown)
                said = (m.group(1).strip() if m else "")
                units = {_cell_unit((p.get("cells") or {}).get(axis)) for p in meta["points"] if isinstance(p, dict)} - {""}
                if said in ("%", "x") and len(units) == 1 and said not in units:
                    out.append(_f("W2", f"company:{s.get('id')}.{b.get('id')}",
                                  f"the {axis} axis is labelled '{shown}' but its figures are in {units.pop()}"))
                elif said in ("%", "x") and len(units) > 1:
                    out.append(_f("W2", f"company:{s.get('id')}.{b.get('id')}", f"the {axis} axis '{shown}' carries figures in {sorted(units)}"))
    return out


# ---------- W3 ----------
def _holds(model, key: str) -> bool:
    """Whether the model holds the company's own figure of `key`: a valuation figure, a ratio over years or a yearly ratio's latest year
    (read here from the model's parts, never through the document's ids)."""
    if model is None:
        return False
    fv = getattr(model.valuation, key, None) if key in ("cap", "pe", "pb", "ev_ebitda", "div_yield") else None
    if fv is None:
        fv = (model.ratios.values or {}).get(key)
    if fv is None:
        ser = (model.ratios.series or {}).get(key) or []
        fv = ser[-1] if ser else None
    return fv is not None and fv.usable()


def _blank(c) -> bool:
    return isinstance(c, dict) and not c.get("ref") and str(c.get("text") or "").strip() in ("–", "-", "")


def w3(spec: dict, model=None) -> list[Finding]:
    out = []
    sym = str(((spec.get("header") or {}).get("symbol")) or (model.header.symbol if model is not None else ""))
    for s in spec.get("sections") or []:
        for b in s.get("blocks") or []:
            subj = f"company:{s.get('id')}.{b.get('id')}"
            meta = b.get("meta") or {}
            if b.get("visual") and "company is marked" in str(b.get("how_to_read") or "").lower():
                if sym and not any(isinstance(p, dict) and p.get("symbol") == sym for p in meta.get("points") or []):
                    out.append(_f("W3", subj, f"the chart says the company is marked, but no dot is {sym}'s"))
            if b.get("kind") != "table":
                continue
            rows = [r for r in b.get("rows") or [] if isinstance(r, dict) and isinstance(r.get("cells"), dict)]
            cols = [c.get("id") for c in b.get("columns") or [] if c.get("numeric")]
            own = next((r for r in rows if r.get("key") == sym), None)
            if own is not None and len(rows) >= 4:          # the company's row among its peers'
                for k in cols:
                    filled = [r for r in rows if not _blank(r["cells"].get(k))]
                    if _blank(own["cells"].get(k)) and filled and _holds(model, k):
                        out.append(_f("W3", subj, f"the company's own {k} is '–' beside its peers' while the model holds it"))
                    elif len(rows) >= ONE_ROW_MIN and len(filled) == 1:
                        out.append(_f("W3", subj, f"the column {k} is filled by one row of {len(rows)}"))
            if "own" in {c.get("id") for c in b.get("columns") or []}:      # a measure a row: the company's own figure beside the peers'
                for r in rows:
                    if _blank(r["cells"].get("own")) and _holds(model, str(r.get("key") or "")):
                        out.append(_f("W3", subj, f"the company's own {r.get('key')} is '–' beside its peers' median while the model "
                                                  "holds it"))
    return out


# ---------- W4 ----------
def w4(spec: dict) -> list[Finding]:
    from ..docs.sections.base import sentence_key, sentences
    out = []
    for s in spec.get("sections") or []:
        seen: dict[str, str] = {}
        for where, t in prose(s):
            for x in sentences(t):
                k = sentence_key(x)
                if x.rstrip()[-1:] not in ".!?" or len(k.split()) < SENTENCE_WORDS:
                    continue
                if k in seen:
                    out.append(_f("W4", f"company:{where}", f"a sentence printed twice (first at {seen[k]}): '{x.strip()[:90]}'"))
                else:
                    seen[k] = where
    return out


# ---------- W5 ----------
def w5(spec: dict) -> list[Finding]:
    out = []
    for s in spec.get("sections") or []:
        for where, t in texts(s):
            for m in ONE_PLURAL.finditer(t):
                word = m.group(1) or m.group(2)
                if m.group(1) and (word in SINGULAR_S or word.endswith("ss")):
                    continue
                out.append(_f("W5", f"company:{where}", f"a count of one with a plural: '…{t[max(0, m.start() - 20):m.end() + 10]}…'"))
            if m := SINGULAR_WERE.search(t):
                out.append(_f("W5", f"company:{where}", f"a singular with a plural verb: '…{t[m.start():m.end() + 10]}…'"))
    return out


# ---------- W6 ----------
def page_need(pg) -> list[tuple[int, float, float]]:
    """(page number, drawn fill, box fill) of each body page: a block of FIXED_KINDS (or words) counts the height it needs, any other its
    box (laid out as served: theme gates/layout.laid_out)."""
    from ...theme_engine.layout.grid import CONTENT
    out = []
    for n, plan in enumerate(pg.pages, 1):
        if plan.kind == "appendix" or not plan.placements:
            continue
        drawn = box = 0.0
        for pl in plan.placements:
            b = pg.blocks.get(pl.block)
            area = pl.box.w * pl.box.h
            box += area
            if b is not None and (b.kind in ("text", "tiles") or b.vkind in FIXED_KINDS):
                drawn += pl.box.w * min(pl.box.h, b.need(pl.box.w))
            else:
                drawn += area
        out.append((n, drawn / CONTENT.area, box / CONTENT.area))
    return out


def w6(spec: dict) -> list[Finding]:
    from ...theme_engine.gates.layout import laid_out
    _pages, pg, _req, _app = laid_out(spec)
    out = []
    for n, drawn, box in page_need(pg):
        if drawn < HALF <= box:
            out.append(_f("W6", f"company:page {n}", f"half empty: its cards and words fill {drawn:.0%} of the page, their boxes stretched to "
                                                     f"{box:.0%}"))
        elif drawn < HALF:
            out.append(_f("W6", f"company:page {n}", f"half empty: its content fills {drawn:.0%} of the page"))
    return out


# ---------- W7 ----------
SPAN_YEARS = re.compile(r"_\d+y$")


def _refs(x, out: set) -> set:
    if isinstance(x, dict):
        if isinstance(x.get("ref"), str):
            out.add(x["ref"])
        for v in x.values():
            _refs(v, out)
    elif isinstance(x, list):
        for v in x:
            _refs(v, out)
    return out


def _own_measure(ref: str, sym: str) -> str | None:
    """The company's own measure a figure's id names, its period and span left off ("rs:cfo_to_profit@Jun 2026" and
    "co:MSFT:cfo_to_profit_5y" are both "cfo_to_profit"); None for a peer's, a median's or another's figure."""
    head, _, rest = ref.partition(":")
    if head in ("rs", "st", "q"):
        key = rest
    elif head == "co" and sym and rest.startswith(f"{sym}:"):
        key = rest[len(sym) + 1:]
    elif head == "kpi" and ":median" not in rest:      # hist201: an industry measure of the company's, never its family median
        key = "kpi:" + rest
    else:
        return None
    return SPAN_YEARS.sub("", key.split("@", 1)[0]) or None


def w7(spec: dict, model=None) -> list[Finding]:
    sym = str(getattr(getattr(model, "header", None), "symbol", "") or "")
    out = []
    for s in spec.get("sections") or []:
        drawn = set()
        for b in s.get("blocks") or []:
            if b.get("kind") != "table":
                drawn |= _refs(b.get("meta"), set())
        by_measure: dict[str, set] = {}
        for r in drawn:
            k = _own_measure(r, sym)
            if k:
                by_measure.setdefault(k, set()).add(r)
        for sp in s.get("headline_spans") or []:
            r = sp.get("ref") if isinstance(sp, dict) else None
            r = r.removesuffix("#size") if isinstance(r, str) else r          # R211: a fall's size is the figure drawn (docs/refs.SIZE)
            k = _own_measure(r, sym) if isinstance(r, str) else None
            if k and k in by_measure and r not in by_measure[k]:
                out.append(_f("W7", f"company:{s.get('id')}", f"the title states {k} as '{sp.get('text')}' ({r}), a figure its chart does "
                                                               f"not draw (the chart draws {sorted(by_measure[k])[-1]})"))
    return out


# ---------- W8 ----------
NOT_COUNTED = ("not applicable", "not filed")


def industry_measures(spec: dict, model=None) -> tuple[int, int] | None:
    """(measures with a figure, measures listed) of the document's industry page, or None when it has none: read from its table of every
    measure (a row's latest is a figure of the model's or the words why it has none). With the model, the figures of its filed accounts (EBITDA
    margin, inventory days: the lens files' "accounts" measures) count neither way: RELIANCE's six made up for the eight of its refineries."""
    s = next((s for s in spec.get("sections") or [] if s.get("kind") == "lens" and s.get("id") == "lens"), None)
    tables = [b for b in (s or {}).get("blocks") or [] if b.get("id") == "lens_table"]
    if s is None and any(o.get("id") == "lens" for o in spec.get("omitted") or []):
        # R211: with none read the page is not drawn (docs/sections/lens.py), and the document is still held for it: counted from the model's own list
        kpis = getattr(getattr(model, "lens", None), "kpis", None) or []
        return 0, sum(1 for k in kpis if k.source_kind not in ("accounts", "page") and k.gap not in ("source_unavailable", "not_filed_in_market"))
    if not tables:
        return None
    accounts = {k.id for k in getattr(getattr(model, "lens", None), "kpis", None) or [] if k.source_kind == "accounts"}
    cells = [(r.get("cells") or {}).get("latest") for r in tables[0].get("rows") or [] if r.get("key") not in accounts]
    has = [bool(_refs(c, set())) for c in cells if not _joined_cell(c).lower().startswith(NOT_COUNTED)]
    return sum(has), len(has)


def _joined_cell(c) -> str:
    return _joined(c) if isinstance(c, list) else str(c.get("text") or c.get("display") or "") if isinstance(c, dict) else str(c or "")


def w8(spec: dict, model=None) -> list[Finding]:
    got = industry_measures(spec, model)
    if got is None or got[1] < MEASURES_MIN or got[0] >= got[1] * HALF_MEASURES:
        return []
    if not got[0]:
        return [_f("W8", "company:lens", f"{NO_FIGURE} {got[1]} measures looked for")]
    return [_f("W8", "company:lens", f"the industry page has a figure for {got[0]} of the {got[1]} measures it lists: under half of them")]


def check(spec: Any, model=None, laid: bool = True) -> list[Finding]:
    """W1-W8 on one company document (W6 only when it is laid out)."""
    js = _doc(spec)
    out = w1(js) + w2(js) + w3(js, model) + w4(js) + w5(js) + w7(js, model) + w8(js, model)
    if laid:
        out += w6(js)
    return out
