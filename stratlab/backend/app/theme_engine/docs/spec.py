"""F: the shapes a DocSpec is built from, the counts every surface prints, and the checks a DocSpec answers to (C1-C5, N1-N7, the lead
visual). The section builders (docs/sections) make Blocks only through the helpers here, so every printed number is a cell or a span that
names its model id.

Cells (Block.rows[i]["cells"][column id], and the items of a visual's meta):
- a figure: {"text": display string, "ref": model id, "value": raw value, "kind": fmt kind, "state": figure state} (`ref_cell`);
- a company: {"text": its short current name, "name": SYM} (`name_cell`); a layer: {"text": its name, "layer": id};
- words: {"text"} (`text_cell`), with "ai": True when written by AI (N1 applies), "url" for a link; a company's line (`blurb_cell`):
  {"text", "of": SYM, "bare": the words without its name}, so the digits of a name ("3i Infotech") are never read as a figure.
Rows: {"key": symbol | layer id | item id, "cells": {column id: cell}, "note"?}. Columns: [{"id", "label", "numeric"}].
Visual blocks (visual=True, kind in VISUAL_KINDS) carry their items in `meta` in the shape builder A's viz/ functions take, each number
beside its display cell: e.g. layer_bars meta {"layers": [{"name", "median", "lo", "hi", "n", "cells": {"median": cell, ...}}]}; a visual
that pairs with a table names it (meta["table"]) and its members (meta["members"]) and those it drops (meta["dropped"]: [{"member",
"why"}]) so C5 can be checked. A section's first block is a visual (picture-first), except the kinds in NO_LEAD_VISUAL.

Checks (each returns contracts.Finding; builder C's gates call `check` and `parity`):
- C1 (P0): every printed number is a ref'd cell or span whose text equals refs.display(model, ref) now (a reproduce check); a number in
  plain text (outside a period label, a year, a rule's own number or an acronym such as Q1 or CET1) is a finding;
- C2 (P0, `parity` over several specs): one ref prints one string on every surface;
- C3 (P0): a series headline names the series' last point;
- C4 (P0): spec.counts equal counts(model), the same on every surface;
- C5 (P0): a chart's members are its table's members minus the chart's declared drops;
- N1-N4 on words (N1 on AI words only), N5-N7 on the claims shown; L6 (P1): each section leads with a visual."""
from __future__ import annotations

import re
from typing import Any, Iterator

from ..contracts import Block, DocSection, DocSpec, Finding, ThemeModel
from . import fmt, refs

VISUAL_KINDS = frozenset({
    "kpi_tiles", "value_chain", "share_bars", "layer_bars", "seasonality", "money_flow", "time_line", "scatter", "segment_mix", "matrix",
    "waterfall", "ownership_bars", "valuation_dots", "icons", "lanes", "nodes", "event_line", "small_multiples", "scorecard", "treemap",
    "price_events",                     # cdeck2b (company plan section 4, additive): a dated line with its index, band and markers
    "value_map", "profit_pool", "year_bubbles", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial",     # deck241: viz/bold.py
    "parts_map", "coins_over", "ground", "tracks", "cash_flow", "towers", "day_squares", "seats", "hundred_shares", "dated_line",      # rel247: viz/bold_account
    "coins", "face_bars",               # deck241 (the approved deck pictures): a hundred coins of sales; a comparison's measures face to face
    "flag_strip"})                      # cdeck3b (company plan section 4, page 19, additive): a check a row against the family's p10-p90
NO_LEAD_VISUAL = frozenset({"appendix"})
_PERIOD = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (?:19|20)\d{2}\b")
_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_TOKEN = re.compile(r"\b(?:[A-Z]{1,5}\d{1,2}[A-Z]?|\d[A-Z]{1,2})\b")          # Q1, H1, FY26, CET1, 5G, 2W
_RULE_NO = re.compile(r"\b(?:Sections?|Rules?|Regulations?|Articles?|Schedule|Chapter|Clause|Form|Part|Title|Ind AS|IFRS|ASC|Basel)\s+"
                      r"[0-9]+[A-Za-z]{0,2}(?:\s*\([0-9A-Za-z]+\))*", re.I)


# ---------- cells, rows, blocks ----------
def ref_cell(model: ThemeModel, ref: str, refs_module=None) -> dict:
    """A figure's cell. cdeck0 (company plan 3.2, additive): `refs_module` is the id resolver to read it through (the company engine's
    docs/refs.py, which has this module's API: resolve, display, value, usable, UnknownRef); None is the theme's own, as before."""
    R = refs_module or refs
    r = R.resolve(model, ref)
    return {"text": R.display(model, ref), "ref": ref, "value": r.value, "kind": r.kind, "state": r.state}


def safe_cell(model: ThemeModel, ref: str, refs_module=None) -> dict:
    """A figure's cell, or the "–" of a figure the model does not hold (no ref: nothing to reproduce). ov r1 (US Insurance's guide: "–", not stored, for the
    median net margin of Verisk and Guidewire): a part of one or two companies has no median worked out, so it is "few" where they have the figure."""
    R = refs_module or refs
    try:
        return ref_cell(model, ref, refs_module)
    except R.UnknownRef:
        return {"text": fmt.TOO_FEW if R is refs and refs.of_few(model, ref) else fmt.DASH}


def text_cell(text: str, ai: bool = False, **kw) -> dict:
    return {"text": str(text or ""), **({"ai": True} if ai else {}), **kw}


def blurb_cell(model: ThemeModel, sym: str, text: str) -> dict:
    """A company's line: its words, and ("bare") the same words with its own name left out, which the checks read (a name's digits, as in
    "3i Infotech", are no figure)."""
    from ..narrative.blurbs import _without_name
    mc = model.companies.get(sym)
    return {"text": text, "of": sym, "bare": _without_name(text, mc.company.name if mc else "")}


_SHARED: dict[int, tuple[object, frozenset]] = {}


def shared_names(model: ThemeModel) -> frozenset:
    """deep206deck (US Regional banks: two companies each printed "First Bancorp", two "Farmers & Merchants Bancorp", D10): the printed
    names more than one company of the model shares, lower case; kept for the last few models built (bounded)."""
    from ..narrative.text import short_name
    k = id(model.companies)
    got = _SHARED.get(k)
    if got is not None and got[0] is model.companies:
        return got[1]
    seen: dict[str, int] = {}
    for mc in model.companies.values():
        n = short_name(mc.company.name or "").lower()
        if n:
            seen[n] = seen.get(n, 0) + 1
    out = frozenset(n for n, c in seen.items() if c > 1)
    if len(_SHARED) >= 8:
        _SHARED.clear()
    _SHARED[k] = (model.companies, out)
    return out


def name_cell(model: ThemeModel, sym: str) -> dict:
    from ..narrative.text import short_name
    mc = model.companies.get(sym)
    if not mc:
        return {"text": sym, "name": sym}
    t = short_name(mc.company.name)
    if t.lower() in shared_names(model):        # deep206deck: a name two companies share is printed with the company's symbol
        t = f"{t} ({sym})"
    return {"text": t, "name": sym}


def layer_cell(model: ThemeModel, layer_id: str) -> dict:
    name = next((x.def_.name for x in model.layers if x.def_.id == layer_id), layer_id)
    return {"text": name, "layer": layer_id}


def col(cid: str, label: str, numeric: bool = False) -> dict:
    return {"id": cid, "label": label, "numeric": numeric}


def row(key: str, cells: dict, **kw) -> dict:
    return {"key": key, "cells": cells, **kw}


def _refs_in(x) -> list[str]:
    out: list[str] = []
    for _, _, r in _walk(x, ""):
        if r and r not in out:
            out.append(r)
    return out


EMPTY_CELLS = frozenset({"", fmt.DASH, "n.a."})


def _cell_text(c) -> str:
    if isinstance(c, dict):
        return str(c.get("text") or "")
    if isinstance(c, list):
        return "".join(str(x.get("text") or "") for x in c if isinstance(x, dict))
    return str(c or "")


def empty_columns(columns: list[dict], rows: list[dict]) -> list[str]:
    """polish171 (live private banks: an EV/EBITDA column of "–" on every row): the numeric columns no row has a figure in ("–" or n.a.
    on every row)."""
    body = [r for r in rows if isinstance(r, dict) and isinstance(r.get("cells"), dict)]
    if not body:
        return []
    return [c["id"] for c in columns if c.get("numeric") and all(_cell_text(r["cells"].get(c["id"])).strip() in EMPTY_CELLS for r in body)]


def table(bid: str, title: str, columns: list[dict], rows: list[dict], how_to_read: str = "", excluded_note: str = "", priority: int = 2,
          span: int = 12, appendix: bool = False) -> Block:
    gone = set(empty_columns(columns, rows))          # polish171: a column with no figure in it says nothing: it is not printed
    if gone:
        columns = [c for c in columns if c["id"] not in gone]
        rows = [{**r, "cells": {k: v for k, v in r["cells"].items() if k not in gone}} if isinstance(r.get("cells"), dict) else r
                for r in rows]
    return Block(kind="table", id=bid, title=title, columns=columns, rows=rows, data_refs=_refs_in(rows), priority=priority, span=span,
                 min_h=0.4 + 0.25 * min(len(rows), 5), splittable=len(rows) > 5, how_to_read=how_to_read, excluded_note=excluded_note,
                 meta={"appendix": True} if appendix else {})


def visual(kind: str, bid: str, title: str, meta: dict, how_to_read: str, excluded_note: str = "", priority: int = 1, span: int = 12,
           min_h: float = 2.2) -> Block:
    if kind not in VISUAL_KINDS:
        raise ValueError(f"not a visual kind: {kind}")
    return Block(kind=kind, id=bid, title=title, meta=meta, data_refs=_refs_in(meta), priority=priority, span=span, min_h=min_h,
                 how_to_read=how_to_read, excluded_note=excluded_note, visual=True)


_DECKS = ("web_headline", "web_only", "web_note", "again")


def _on_web(b: Block) -> Block:
    """A block as the web page has it, without the marks that are the deck's. ov r1 (round 33): `web_note` is the section's sentence where the deck says it
    under a picture of its own (company_engine one_offs.with_note)."""
    if not any(b.meta.get(k) for k in _DECKS):
        return b
    note = " ".join(x for x in (b.excluded_note, b.meta.get("web_note")) if x)
    return b.model_copy(update={"excluded_note": note, "meta": {k: v for k, v in b.meta.items() if k not in _DECKS}})


def web_sections(sections: list) -> list:
    """deck241: the web page's sections of a deck's: the pictures drawn for the deck alone (meta "deck_only") left out, a section left with
    nothing with them; a page whose title the deck's own picture took (its lead's meta "web_headline") keeps the title it had. rel247: a chart
    the deck draws another way, every figure of it on the drawing (meta "web_only"), is the page's and not the deck's (bridge.a_spec)."""
    out = []
    for s in sections:
        head = next((b.meta["web_headline"] for b in s.blocks if b.meta.get("web_headline")), None)
        kept = [_on_web(b) for b in s.blocks if not b.meta.get("deck_only")]
        if not kept:
            continue
        if head:                # Release 246: the deck's page behind carries that title too; on the web it is the section's, said once
            kept = [b.model_copy(update={"meta": {k: v for k, v in b.meta.items() if k != "headline_spans"}}) if b.meta.get("headline_spans") == head else b
                    for b in kept]
        if head or len(kept) != len(s.blocks) or any(a is not b for a, b in zip(kept, s.blocks)):
            from ..narrative.text import joined
            s = s.model_copy(update={"blocks": kept, **({"headline_spans": head, "headline": joined(head)} if head else {})})
        out.append(s)
    return out


def words(bid: str, spans: list[dict], title: str = "", priority: int = 3, span: int = 12) -> Block:
    """A short text block: spans (text.fill's shape)."""
    return Block(kind="text", id=bid, title=title, rows=[{"key": bid, "spans": spans}], data_refs=[s["ref"] for s in spans if s.get("ref")],
                 priority=priority, span=span, min_h=0.4)


def joined_text(spans: list[dict]) -> str:
    """Spans as one plain text (a words block's line moved under a picture: round 4)."""
    return "".join(str(x.get("text") or "") for x in spans or [] if isinstance(x, dict))


def section(sid: str, kind: str, title: str, headline_spans: list[dict], blocks: list[Block]) -> DocSection:
    from ..narrative.text import joined
    return DocSection(id=sid, kind=kind, title=title, headline=joined(headline_spans), headline_spans=headline_spans, blocks=blocks)


# ---------- the counts every surface prints (C4, parity) ----------
COUNT_REFS = {"members": "theme:members:count", "layers": "model:layers", "listed": "model:listed", "with_revenue": "theme:revenue:sum#n",
              "tailwinds": "claims:tailwinds", "risks": "claims:risks", "dated": "claims:dated",
              "lens_kpis": "lens:kpis_populated:count#of", "lens_disclosed": "lens:kpis_populated:count",
              "lens_not_disclosed": "lens:kpis_not_disclosed:count"}


def counts(model: ThemeModel, refs_module=None) -> dict[str, dict]:
    """{name: {"ref", "value", "text"}}: the counts every document prints, resolved once from the model. cdeck0: through `refs_module`
    when given (its own COUNT_REFS when it has them), else the theme's, as before."""
    R = refs_module or refs
    out = {}
    for k, r in getattr(R, "COUNT_REFS", COUNT_REFS).items():
        try:
            out[k] = {"ref": r, "value": R.value(model, r), "text": R.display(model, r)}
        except R.UnknownRef:
            continue
    return out


# ---------- the printed-number walk ----------
PROPER = ("name", "layer", "outlet")              # a cell that is a name: its digits are part of it ("3M", "20 Microns", "36Kr")


def _walk(x, where: str, proper: bool = False) -> Iterator[tuple[str, str, str | None]]:
    """(where, text, ref) for every printed piece of text in a block's rows or meta (any dict holding "text"); a name's text is yielded
    with the ref "name:" (C1 reads no number in it)."""
    if isinstance(x, dict):
        if isinstance(x.get("text"), str):
            yield where, (x["text"] if x.get("ref") else x.get("bare", x["text"])), x.get("ref") or ("name:" if any(k in x for k in PROPER) else None)
        for k, v in x.items():
            # a "value" holding a printed cell (a KPI tile's {"text", "ref"}) is walked; a raw number under it is not printed text
            if k in ("text", "ref", "kind", "state", "url", "name", "layer", "ai", "outlet", "bare", "of") or (k == "value" and not isinstance(v, (dict, list))):
                continue
            yield from _walk(v, f"{where}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _walk(v, f"{where}[{i}]")


def sentence(t: str) -> str:
    """A note as a sentence: its first letter upper case, a full stop at its end; "" stays ""."""
    t = str(t or "").strip()
    return (t[:1].upper() + t[1:] + ("" if t[-1:] in ".!?" else ".")) if t else ""


def _span_texts(x, where: str) -> Iterator[tuple[str, str]]:
    """(where, words) of a block's rows or meta, a list of spans joined into one text (checked whole, never as fragments); names left out."""
    if isinstance(x, list) and x and all(isinstance(v, dict) and isinstance(v.get("text"), str) and not set(v) - {"text", "ref", "value", "kind",
                                                                                                             "state", "name", "layer", "ai", "outlet", "url"}
                                         for v in x):
        yield where, "".join("" if (v.get("ref") or any(k in v for k in PROPER)) else v["text"] for v in x)
        return
    if isinstance(x, dict):
        if isinstance(x.get("text"), str) and not x.get("ref") and not any(k in x for k in PROPER):
            yield where, x["text"]
        for k, v in x.items():
            if k not in ("text", "ref", "kind", "state", "url", "name", "layer", "ai", "outlet", "bare", "of") and not (k == "value" and not isinstance(v, (dict, list))):
                yield from _span_texts(v, f"{where}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _span_texts(v, f"{where}[{i}]")


def printed(spec: DocSpec) -> Iterator[tuple[str, str, str | None, dict]]:
    """(where, text, ref, the dict it came from) for everything a DocSpec prints: headlines, titles, how-to-read lines, cells, spans and
    visual items."""
    for k, c in (spec.counts or {}).items():
        yield f"counts.{k}", c.get("text", ""), c.get("ref"), c
    for k, c in (spec.header or {}).items():
        if isinstance(c, dict):
            yield f"header.{k}", c.get("text", ""), c.get("ref"), c
    for si, s in enumerate(spec.sections):
        yield f"{s.id}.title", s.title, "name:" if s.kind in ("layer", "profile") else None, {}   # design r2: a profile is titled by its company
        for i, sp in enumerate(s.headline_spans):
            yield f"{s.id}.headline[{i}]", sp.get("text", ""), sp.get("ref") or ("name:" if any(k in sp for k in PROPER) else None), sp
        for b in s.blocks:
            base = f"{s.id}.{b.id or b.kind}"
            for t in (b.title, b.how_to_read, b.excluded_note):
                if t:
                    yield base, t, None, {}
            for c in b.columns:
                yield f"{base}.columns", str(c.get("label") or ""), None, {}
            for src, name in ((b.rows, "rows"), (b.meta, "meta")):
                for w, t, r in _walk(src, f"{base}.{name}"):
                    yield w, t, r, {}


def numbers_in(text: str) -> list[str]:
    """The numbers a piece of text prints once period labels, years, rules' own numbers and acronyms with a digit are set aside."""
    t = _RULE_NO.sub(" ", _TOKEN.sub(" ", _YEAR.sub(" ", _PERIOD.sub(" ", str(text or "")))))
    return re.findall(r"\d[\d,.]*", t)


def _f(code: str, sev: str, subject: str, message: str, refs_: list[str] | None = None) -> Finding:
    return Finding(code=code, severity=sev, subject=subject, message=message[:300], refs=refs_ or [])


def own_names(spec: DocSpec) -> list[str]:
    """sweep198: the document's own subject's name as it is printed (spec.header's name and its short form), longest first, when it holds a
    digit: its digits are part of the name, never a figure (One 97 Communications Ltd, PAYTM: its cover's title and "One 97 Communications
    in figures" failed C1). Empty for a name with no digit, so nothing else is read differently."""
    name = (spec.header or {}).get("name")
    if not isinstance(name, str) or not any(ch.isdigit() for ch in name):
        return []
    from ..narrative.text import short_name
    return sorted({n for n in (name.strip(), short_name(name)) if n}, key=len, reverse=True)


def c1(spec: DocSpec, model: ThemeModel, refs_module=None) -> list[Finding]:
    R = refs_module or refs
    out = []
    own = own_names(spec)
    for where, text, ref, _ in printed(spec):
        if ref == "name:":
            continue
        if ref:
            try:
                want = R.display(model, ref)
            except R.UnknownRef:
                out.append(_f("C1", "P0", where, f"names no model id: {ref}", [ref]))
                continue
            if text != want:
                out.append(_f("C1", "P0", where, f"prints {text!r}, the model gives {want!r}", [ref]))
        elif nums := numbers_in(_without(text, own)):
            out.append(_f("C1", "P0", where, f"a number with no model id: {', '.join(nums[:3])} in {text[:80]!r}"))
    return out


def _without(text: str, names: list[str]) -> str:
    for n in names:
        text = text.replace(n, " ")
    return text


def c3(spec: DocSpec, model: ThemeModel) -> list[Finding]:
    out = []
    for s in spec.sections:
        for sp in s.headline_spans:
            r = sp.get("ref") or ""
            if "@" in r:
                sid, _, lab = r.partition("@")
                se = model.series.get(sid)
                pts = [p for p in (se.points if se else []) if p.value is not None]
                if not pts or pts[-1].label != lab:
                    out.append(_f("C3", "P0", s.id, f"the headline names {lab}, the series ends {pts[-1].label if pts else 'nowhere'}", [r]))
    return out


def c4(spec: DocSpec, model: ThemeModel, refs_module=None) -> list[Finding]:
    want = counts(model, refs_module)
    if {k: v.get("text") for k, v in (spec.counts or {}).items()} != {k: v["text"] for k, v in want.items()}:
        return [_f("C4", "P0", spec.kind, "the document's counts differ from the model's")]
    return []


def c5(spec: DocSpec) -> list[Finding]:
    out = []
    for s in spec.sections:
        tables = {b.id: b for b in s.blocks if b.kind == "table"}
        for b in s.blocks:
            tid = b.meta.get("table") if b.visual else None
            if not tid:
                continue
            t = tables.get(tid)
            if t is None:
                out.append(_f("C5", "P0", f"{s.id}.{b.id}", f"its table {tid} is not in the section"))
                continue
            keys = {r["key"] for r in t.rows}
            dropped = {d["member"] for d in b.meta.get("dropped") or []}
            members = set(b.meta.get("members") or [])
            if members != keys - dropped:
                out.append(_f("C5", "P0", f"{s.id}.{b.id}", f"chart members differ from the table's less its drops: "
                                                            f"{sorted(members ^ (keys - dropped))[:5]}"))
    return out


def lead_visuals(spec: DocSpec) -> list[Finding]:
    return [_f("L6", "P1", s.id, "the section does not lead with a visual") for s in spec.sections
            if s.kind not in NO_LEAD_VISUAL and not (s.blocks and s.blocks[0].visual)]


def narrative(spec: DocSpec, model: ThemeModel) -> list[Finding]:
    """N1 on AI words; N2 and N3 on every piece of words printed; N4 on headlines, titles, how-to-read lines and longer words."""
    from ..narrative import text as T
    out = []

    def look(where: str, text: str, grammar: bool):
        if not text:
            return
        if w := T.former_name(text, model):
            out.append(_f("N2", "P0", where, w))
        if w := T.placeholder(text):
            out.append(_f("N3", "P0", where, w + T.last_words(text)))
        if grammar and (w := T.grammar(text, model.header.name)):
            out.append(_f("N4", "P1", where, w))
    for s in spec.sections:
        look(f"{s.id}.headline", s.headline, True)
        for b in s.blocks:
            base = f"{s.id}.{b.id or b.kind}"
            for t in (b.title, b.how_to_read, b.excluded_note):
                look(base, t, True)
            for src, name in ((b.rows, "rows"), (b.meta, "meta")):
                for w, t in _span_texts(src, f"{base}.{name}"):
                    look(w, t, len(t.split()) >= 6 and t[-1:] in ".?!")
            for d in _ai_texts(b):
                if T.figures_in(d):
                    out.append(_f("N1", "P0", base, "figures in AI text: " + ", ".join(T.figures_in(d)[:3])))
    return out


def _ai_texts(b: Block) -> list[str]:
    out = []

    def go(x):
        if isinstance(x, dict):
            if x.get("ai") and isinstance(x.get("text"), str):
                out.append(x.get("bare", x["text"]))
            for v in x.values():
                go(v)
        elif isinstance(x, list):
            for v in x:
                go(v)
    go(b.rows)
    go(b.meta)
    return out


def claims_checks(spec: DocSpec, model: ThemeModel) -> list[Finding]:
    """N5-N7 over the claims block(s) the spec shows: every cited source allowlisted, no ended scheme, the lists balanced."""
    from ..lens import claims as CL
    out = []
    shown = CL.for_model(model)
    for s in spec.sections:
        for b in s.blocks:
            if b.meta.get("claims") is None:
                continue
            tw = [i for i in b.meta["items"] if i.get("side") == "tailwind"]
            rk = [i for i in b.meta["items"] if i.get("side") == "risk"]
            for i in tw + rk:
                src = i.get("source")
                if src and not CL.allowed_source(src):
                    out.append(_f("N5", "P1", f"{s.id}.{b.id}", f"a source not on the allowlist: {src.get('outlet')}"))
                if CL.ended_scheme(i["claim"]["text"], CL.day_of(model), model.header.region):
                    out.append(_f("N6", "P1", f"{s.id}.{b.id}", "a claim names a scheme that has ended"))
            if (w := CL.balance_problem(tw, rk, shown.of)):
                out.append(_f("N7", "P1", f"{s.id}.{b.id}", w))
            if (len(tw), len(rk)) != (len(shown.tailwinds), len(shown.risks)):
                out.append(_f("C4", "P0", f"{s.id}.{b.id}", "the claims shown differ from the model's selection"))
    return out


# ---------- C7 (design round 3): one chart, one measure ----------
# visuals whose values are different measures by design: tiles, a bridge's steps, a flow's arrows, cards
C7_EXEMPT = frozenset({"kpi_tiles", "waterfall", "money_flow", "value_chain", "icons", "lanes", "nodes", "event_line", "matrix",
                       # deck241: a large picture sets a measure beside another on purpose: sales against margin, a price over a profit
                       "value_map", "profit_pool", "part_share", "price_profit", "parts_flow", "hundred_note", "year_dial", "year_bubbles",
                       # deck241: the coins are the parts of one amount; each row of the facing bars is its own scale and says so
                       "coins", "face_bars",
                       # rel247: sales over the profit they left, a year's cash by where it went, a row a measure on its own scale
                       "parts_map", "coins_over", "ground", "tracks", "cash_flow", "towers", "day_squares", "seats", "hundred_shares", "dated_line"})
C7_OWN_PANEL = frozenset({"groups"})       # small multiples: each panel is its own chart (a profile's revenue beside its margin)


def measure_of(ref: str) -> str:
    """The measure a model id is a value of: an aggregate's metric and method ("ebitda:median", whatever its scope), a company's figure
    ("roa"), its lens measure ("gnpa"), a year of its history ("sales"), its share of its part ("share")."""
    base = str(ref).split("#")[0].split("@")[0]
    p = base.split(":")
    if p[0] == "co" and len(p) >= 3:
        if p[2] == "kpi" and len(p) >= 5:
            return p[4]
        if p[2] in ("hist", "counted") and len(p) >= 4:          # (counted: the same measure, of the one business a group is counted by)
            return p[3]
        return p[2]
    if len(p) >= 2 and re.fullmatch(r"Q[1-4]|FY\d{2,4}|[A-Z][a-z]{2} \d{4}|\d{4}", p[-1]):      # one period of a measure
        return p[-2]
    return ":".join(p[-2:]) if len(p) >= 3 else base


def _slots(x, path: str, out: dict):
    if isinstance(x, dict):
        if isinstance(x.get("ref"), str) and x.get("ref"):
            out.setdefault(path, set()).add(measure_of(x["ref"]))
            return
        for k, v in x.items():
            if k in ("coverage", "headline_spans", "web_headline", "headline", "n", "sub"):
                continue
            _slots(v, f"{path}.{k}", out)
    elif isinstance(x, list):
        own = path.rsplit(".", 1)[-1] in C7_OWN_PANEL
        for i, v in enumerate(x):
            _slots(v, f"{path}[{i if own else ''}]", out)


def c7(spec: DocSpec) -> list[Finding]:
    """C7 (P0): a chart whose plotted values (the cells in one place of its data: every bar's median, every dot's x) are of more than one
    measure (an EBITDA margin drawn beside returns on assets): one chart is one measure; a part with another is left out with a note."""
    out = []
    for s in spec.sections:
        for b in s.blocks:
            if not b.visual or b.kind in C7_EXEMPT:
                continue
            slots: dict[str, set] = {}
            _slots(b.meta, "", slots)
            for path, ms_ in slots.items():
                if len(ms_) > 1:
                    out.append(_f("C7", "P0", f"{s.id}.{b.id}", f"one chart, several measures at {path or 'its values'}: {', '.join(sorted(ms_))}"))
    return out


def check(spec: DocSpec, model: ThemeModel, refs_module=None) -> list[Finding]:
    """Every check one DocSpec answers to on its own. cdeck0 (company plan 3.2, additive): with `refs_module` (another engine's resolver,
    e.g. the company engine's docs/refs.py) the checks that read a model only through ids run through it (C1, C4, C5, C7, L6); the
    theme-shaped ones (C3 on the theme's series, N1-N7 on its companies and claims) are that engine's own gates' to run. Without it,
    exactly as before."""
    if refs_module is not None:
        return c1(spec, model, refs_module) + c4(spec, model, refs_module) + c5(spec) + c7(spec) + lead_visuals(spec)
    return (c1(spec, model) + c3(spec, model) + c4(spec, model) + c5(spec) + c7(spec) + narrative(spec, model) + claims_checks(spec, model)
            + lead_visuals(spec))


def parity(specs: list[DocSpec]) -> list[Finding]:
    """C2 and C4 across surfaces: one ref, one string; one set of counts."""
    out = []
    seen: dict[str, tuple[str, str]] = {}
    for sp in specs:
        for where, text, ref, _ in printed(sp):
            if not ref or ref == "name:":
                continue
            if ref in seen and seen[ref][0] != text:
                out.append(_f("C2", "P0", ref, f"{seen[ref][1]} prints {seen[ref][0]!r}, {sp.kind}:{where} prints {text!r}", [ref]))
            seen.setdefault(ref, (text, f"{sp.kind}:{where}"))
    first = {k: v.get("text") for k, v in (specs[0].counts if specs else {}).items()}
    for sp in specs[1:]:
        if {k: v.get("text") for k, v in sp.counts.items()} != first:
            out.append(_f("C4", "P0", sp.kind, f"counts differ from {specs[0].kind}'s"))
    return out


def as_dict(x: Any) -> Any:
    from ..contracts import to_json
    return to_json(x)
