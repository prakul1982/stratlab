"""H: consistency invariants (plan 5, C1-C6) on the documents built from one model (the web, analysis and guide DocSpecs).

C1 (P0) every printed number maps to a model id, and the id reproduces it: display(model, ref) == the printed text; a figure printed with no
        id (a headline span, a numeric table cell) is a finding too.
C2 (P0) the same id prints the same display string everywhere in a document (across documents it is parity's P1).
C3 (P0) a series headline equals the series' last point (the "38.2x headline next to a 37.6x chart" defect).
C4 (P0) the counts a document prints (its `counts`: members, layers, listed, tailwinds, risks, or any count with a ref) are the model's.
C5 (P0) a chart's members are its table's members minus the chart's declared exclusions, each with a reason.
C6 (P1) the guide's family is the model's dominant family by revenue (never by company count).

What a document prints is read generically (`printed`), so the checks hold whatever the block kinds: any dict in a section's headline
spans, a block's rows or a block's meta that has a "ref" and a "text" (or "display") is a printed figure; a plain string in a column the
block marks numeric, or a headline span with no ref, that holds a figure is a printed number with no id.

Documents are DocSpec contracts or their JSON (dicts), so the checks read the release 2 DocSpec fields (headline_spans, columns, meta,
counts, header) whether or not the contract in this checkout has them.

Ids resolve through docs/refs.py (builder B), imported when a check runs; without it the reproduce half of C1 and C4's claim counts are
not run, and `incomplete_notes` says so (the grade is then "incomplete", never A-C).

With builder B's docs/spec.py in the build (and no resolver handed in), each document's own checks are B's `spec.check` (C1 reproduce,
C3, C4 against spec.counts(model), C5 by the table's row keys less the chart's declared drops, N1-N7, L6), the ones the section builders
are written to; this module adds what no single document's check sees: C2 within a document and C6 on the guide, and its own reproduce
check (C1) on any id B's did not name (B's walk does not read a cell under a "value" key, as a KPI tile's is). A resolver handed in
(a test's) runs this module's own C1-C5 instead, on documents of any block shape."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from ..contracts import Contract, Finding, ThemeModel, to_json

_DATE = re.compile(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}\b")
_PERIOD = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (?:19|20)\d{2}\b|\b(?:FY|CY|H|Q)[1-4]?\s?'?\d{2,4}\b|"
                     r"\bQ[1-4]\b|\bH[12]\b|\b(?:19|20)\d{2}(?:-\d{2})?\b")
_DIGIT = re.compile(r"\d")


# ---------- reading a document ----------
def as_dict(spec: Any) -> dict:
    if spec is None:
        return {}
    if isinstance(spec, Contract):
        return to_json(spec)
    return dict(spec)


@dataclass(frozen=True)
class Printed:
    ref: str
    text: str
    where: str                 # "<section id>/<block id or kind>" or "<section id>/headline"
    headline: bool = False     # in a section headline, or a block's meta["headline"]


def _cell_text(c: dict) -> str | None:
    for k in ("text", "display"):
        if isinstance(c.get(k), str):
            return c[k]
    return None


def _walk(x: Any, where: str, headline: bool, out: list[Printed]) -> None:
    if isinstance(x, dict):
        ref, text = x.get("ref"), _cell_text(x)
        if isinstance(ref, str) and ref and text is not None:
            out.append(Printed(ref, text, where, headline))
        for k, v in x.items():
            if k in ("ref", "text", "display"):
                continue
            _walk(v, where, headline or k == "headline", out)
    elif isinstance(x, list):
        for v in x:
            _walk(v, where, headline, out)


def block_where(sec: dict, b: dict) -> str:
    return f"{sec.get('id', '')}/{b.get('id') or b.get('kind', '')}"


def printed(spec: Any) -> list[Printed]:
    """Every (ref, printed text) the document shows, in reading order."""
    d = as_dict(spec)
    out: list[Printed] = []
    _walk(d.get("header") or {}, "header", False, out)
    for sec in d.get("sections") or []:
        _walk(sec.get("headline_spans") or [], f"{sec.get('id', '')}/headline", True, out)
        for b in sec.get("blocks") or []:
            w = block_where(sec, b)
            _walk(b.get("rows") or [], w, False, out)
            _walk(b.get("meta") or {}, w, False, out)
    return out


def has_figure(text: str) -> bool:
    """Whether a text states a number once dates, periods and years are set aside (docs/spec.numbers_in when the build has it, so the
    gates and the section builders read a number the same way)."""
    try:
        from ..docs.spec import numbers_in
    except ImportError:
        numbers_in = None
    if numbers_in is not None:
        return bool(numbers_in(_DATE.sub(" ", str(text or ""))))
    t = _PERIOD.sub(" ", _DATE.sub(" ", str(text or "")))
    return bool(_DIGIT.search(t))


def unmapped(spec: Any) -> list[tuple[str, str]]:
    """Figures printed with no model id: (where, text)."""
    d = as_dict(spec)
    out = []
    for sec in d.get("sections") or []:
        for sp in sec.get("headline_spans") or []:
            if isinstance(sp, dict) and not sp.get("ref") and not sp.get("name") and has_figure(sp.get("text") or ""):
                out.append((f"{sec.get('id', '')}/headline", sp.get("text") or ""))
        for b in sec.get("blocks") or []:
            numeric = [c.get("id") for c in b.get("columns") or [] if isinstance(c, dict) and c.get("numeric")]
            for row in b.get("rows") or []:
                if not isinstance(row, dict):
                    continue
                cells = row.get("cells") if isinstance(row.get("cells"), dict) else row
                for cid in numeric:
                    v = cells.get(cid)
                    if isinstance(v, str) and has_figure(v):
                        out.append((block_where(sec, b), v))
                    elif isinstance(v, dict) and not v.get("ref") and has_figure(_cell_text(v) or ""):
                        out.append((block_where(sec, b), _cell_text(v) or ""))
    return out


# ---------- resolving ids ----------
class Resolver:
    """The one way from a model id to its display string (docs/refs.py). `available` is False when that module is not in this checkout:
    then `known` answers from the model's own keys and `display` is None (no reproduce check). `Resolver(False)` never imports it."""

    def __init__(self, refs_module=None):
        if refs_module is False:
            refs_module = None
        elif refs_module is None:
            try:
                from ..docs import refs as refs_module          # builder B
            except ImportError:
                refs_module = None
        self.refs = refs_module
        self.available = refs_module is not None

    def known(self, model: ThemeModel, ref: str) -> bool:
        if self.refs is not None:
            try:
                self.refs.resolve(model, ref)
                return True
            except KeyError:
                return False
        return _known_plain(model, ref)

    def display(self, model: ThemeModel, ref: str) -> str | None:
        if self.refs is None:
            return None
        try:
            return self.refs.display(model, ref)
        except KeyError:
            return None

    def value(self, model: ThemeModel, ref: str):
        if self.refs is None:
            return None
        try:
            return self.refs.resolve(model, ref).value
        except KeyError:
            return None


def _known_plain(model: ThemeModel, ref: str) -> bool:
    if "@" in ref:
        sid, _, lab = ref.partition("@")
        s = model.series.get(sid)
        return bool(s) and any(p.label == lab for p in s.points)
    if ref.startswith("co:"):
        return ref.split(":")[1] in model.companies
    if ref.startswith(("header:", "model:", "claims:", "lens:")):
        return True
    return ref.partition("#")[0] in model.aggregates


def incomplete_notes(resolver: Resolver) -> list[str]:
    if resolver.available:
        return []
    return ["consistency: docs/refs.py is not in this build, so C1's reproduce check (each printed number against its id's display) and "
            "C4's claim counts were not run; ids were checked only against the model's keys"]


# ---------- the checks ----------
def _f(code: str, severity: str, subject: str, message: str, refs: Iterable[str] = ()) -> Finding:
    return Finding(code=code, severity=severity, subject=subject, message=message, refs=list(refs))


def _in(kind: str, f: Finding) -> Finding:
    """A finding of docs/spec.check with its document's name first, as this module's own have (ov252: the last check leaves out the section of that
    document, so it must know which)."""
    s = str(f.subject or "")
    return f if s == kind or s.startswith(f"{kind}:") else f.model_copy(update={"subject": f"{kind}:{s}"})


def c1(model: ThemeModel, kind: str, spec: Any, resolver: Resolver) -> list[Finding]:
    out = []
    seen = set()
    for p in printed(spec):
        key = (p.ref, p.text, p.where)
        if key in seen:
            continue
        seen.add(key)
        if not resolver.known(model, p.ref):
            out.append(_f("C1", "P0", f"{kind}:{p.where}", f"'{p.text}' names {p.ref}, which is not in the model", [p.ref]))
            continue
        want = resolver.display(model, p.ref)
        if want is not None and want != p.text:
            out.append(_f("C1", "P0", f"{kind}:{p.where}", f"'{p.text}' where {p.ref} prints '{want}'", [p.ref]))
    for where, text in unmapped(spec):
        out.append(_f("C1", "P0", f"{kind}:{where}", f"'{text}' is printed with no model id"))
    return out


def c2(kind: str, spec: Any) -> list[Finding]:
    texts: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for p in printed(spec):
        texts[p.ref][p.text].append(p.where)
    out = []
    for ref, by in sorted(texts.items()):
        if len(by) > 1:
            said = "; ".join(f"'{t}' at {', '.join(sorted(set(ws)))}" for t, ws in sorted(by.items()))
            out.append(_f("C2", "P0", f"{kind}:{ref}", f"{ref} prints differently: {said}", [ref]))
    return out


def last_point(model: ThemeModel, sid: str) -> str | None:
    s = model.series.get(sid)
    if s is None:
        return None
    pts = [p for p in s.points if p.value is not None]
    return pts[-1].label if pts else None


def c3(model: ThemeModel, kind: str, spec: Any) -> list[Finding]:
    out = []
    for p in printed(spec):
        if not p.headline or "@" not in p.ref:
            continue
        sid, _, lab = p.ref.partition("@")
        last = last_point(model, sid)
        if last is not None and lab != last:
            out.append(_f("C3", "P0", f"{kind}:{p.where}", f"headline '{p.text}' is {sid} at {lab}, not its last point ({last})", [p.ref]))
    return out


COUNT_REFS = {"layers": "model:layers", "listed": "model:listed", "tailwinds": "claims:tailwinds", "risks": "claims:risks"}


def counted_members(model: ThemeModel) -> int:
    return len({s for ml in model.layers for s in ml.members})


def model_count(model: ThemeModel, key: str, v: Any, resolver: Resolver) -> int | None:
    """The model's value of a document's count, or None when the model has no way to say it (then nothing is checked). cdeck0 (company
    plan 3.2, additive): a resolver whose refs module says its own counts (`model_count(model, key, v)`, the company engine's) answers
    them; the theme's refs module has none, so a theme's counts are read as before."""
    own = getattr(resolver.refs, "model_count", None)
    if callable(own):
        return own(model, key, v)
    if key == "members":
        return counted_members(model)
    ref = v.get("ref") if isinstance(v, dict) else None
    ref = ref or COUNT_REFS.get(key)
    if ref is None:
        return None
    if ref == "model:layers":
        return len([x for x in model.layers if x.members or x.adjacent])
    if ref == "model:listed":
        return len({s for x in model.layers for s in x.adjacent})
    got = resolver.value(model, ref)
    return None if got is None else int(got)


def count_value(v: Any) -> int | None:
    v = v.get("value") if isinstance(v, dict) else v
    try:
        return None if v is None or isinstance(v, bool) else int(v)
    except (TypeError, ValueError):
        return None


def c4(model: ThemeModel, kind: str, spec: Any, resolver: Resolver) -> list[Finding]:
    out = []
    for key, v in sorted((as_dict(spec).get("counts") or {}).items()):
        got, want = count_value(v), model_count(model, key, v, resolver)
        if got is not None and want is not None and got != want:
            out.append(_f("C4", "P0", f"{kind}:counts:{key}", f"prints {got} {key}, the model has {want}"))
    return out


def _members(b: dict) -> list[str] | None:
    meta = b.get("meta") or {}
    if isinstance(meta.get("members"), list):
        return [str(s) for s in meta["members"]]
    syms = [r.get("symbol") or r.get("key") for r in b.get("rows") or [] if isinstance(r, dict) and (r.get("symbol") or r.get("key"))]
    return [str(s) for s in syms] if syms else None


def _excluded(b: dict) -> dict[str, str]:
    """A chart's declared exclusions, {symbol: why}, from its meta["excluded"] ([{"symbol", "why"}] or symbols)."""
    out: dict[str, str] = {}
    meta = b.get("meta") or {}
    for e in list(meta.get("excluded") or []) + list(meta.get("dropped") or []):
        if isinstance(e, dict) and (e.get("symbol") or e.get("member")):
            out[str(e.get("symbol") or e.get("member"))] = str(e.get("why") or "")
        elif isinstance(e, str):
            out[e] = ""
    return out


def _pairs(sec: dict) -> list[tuple[dict, dict]]:
    """A section's (chart, table) pairs: a chart names its table (meta["table"]), or shares a data ref with one, or is the section's only
    chart with members beside its only table with members."""
    blocks = [b for b in sec.get("blocks") or [] if _members(b) is not None]
    charts = [b for b in blocks if b.get("visual")]
    tables = [b for b in blocks if not b.get("visual") and (b.get("kind") == "table" or b.get("columns"))]
    out = []
    for c in charts:
        named = (c.get("meta") or {}).get("table")
        t = next((t for t in tables if named and t.get("id") == named), None)
        t = t or next((t for t in tables if set(c.get("data_refs") or []) & set(t.get("data_refs") or [])), None)
        if t is None and len(charts) == 1 and len(tables) == 1 and not named:
            t = tables[0]
        if t is not None:
            out.append((c, t))
    return out


def c5(kind: str, spec: Any) -> list[Finding]:
    out = []
    for sec in as_dict(spec).get("sections") or []:
        for c, t in _pairs(sec):
            chart, table = set(_members(c) or []), set(_members(t) or [])
            exc = _excluded(c)
            w = block_where(sec, c)
            extra = sorted(chart - table)
            missing = sorted(table - chart - set(exc))
            both = sorted(chart & set(exc))
            no_why = sorted(s for s, why in exc.items() if s in table and not why.strip())
            if extra:
                out.append(_f("C5", "P0", f"{kind}:{w}", f"chart shows {', '.join(extra)}, not in its table {t.get('id') or ''}".rstrip(), extra))
            if missing:
                out.append(_f("C5", "P0", f"{kind}:{w}", f"chart leaves out {', '.join(missing)} with no declared exclusion", missing))
            if both:
                out.append(_f("C5", "P0", f"{kind}:{w}", f"chart both shows and excludes {', '.join(both)}", both))
            if no_why:
                out.append(_f("C5", "P0", f"{kind}:{w}", f"exclusion with no reason: {', '.join(no_why)}", no_why))
    return out


def family_by_revenue(model: ThemeModel) -> str | None:
    """The family whose counted layers hold the most revenue (layer revenue sums), each layer in the family the lens places it in
    (model.lens.layer_families, release 3; else its LayerDef's); None when no layer has a family and revenue."""
    tot: dict[str, float] = defaultdict(float)
    placed = model.lens.layer_families or {}           # release 3: the lens's own placement of each layer (lens/library.family_for)
    for ml in model.layers:
        fam = (placed.get(ml.def_.id) or {}).get("family") or ml.def_.family
        a = model.aggregates.get(f"layer:{ml.def_.id}:revenue:sum")
        if fam and a is not None and a.value is not None:
            tot[fam] += a.value
    if not tot:
        return None
    return max(sorted(tot), key=lambda k: tot[k])


def guide_family(spec: Any) -> str | None:
    """The family the guide reads: its header's, else the first block that names one (docs/sections/guide.py numbers: meta["family"])."""
    d = as_dict(spec)
    if (d.get("header") or {}).get("family"):
        return str(d["header"]["family"])
    for sec in d.get("sections") or []:
        for b in sec.get("blocks") or []:
            fam = (b.get("meta") or {}).get("family")
            if isinstance(fam, str) and fam:
                return fam
    return None


def c6(model: ThemeModel, spec: Any) -> list[Finding]:
    stated = guide_family(spec)
    want = family_by_revenue(model)
    if not stated or want is None or stated == want:
        return []
    return [_f("C6", "P1", "guide:header:family", f"the guide reads the {stated} family; by revenue the theme is {want}")]


def spec_module():
    """builder B's docs/spec.py, or None when the build does not have it."""
    try:
        from ..docs import spec
    except ImportError:
        return None
    return spec


def check(model: ThemeModel, docs: dict[str, Any], resolver: Resolver | None = None, refs_module=None) -> list[Finding]:
    """C1-C6 over the documents ({"web": spec, "analysis": spec, "guide": spec}; any may be missing): docs/spec.check per document when
    the build has it and no resolver is handed in (see the module's note), else this module's own C1-C5; then C2 within each document and
    C6 on the guide.

    cdeck0 (company plan 3.2, additive): `refs_module` is another engine's id resolver (the company engine's docs/refs.py, with
    docs/refs.py's API): docs/spec.check runs through it, and this module's own C1 and C4 use `Resolver(refs_module)`. Without it (every
    theme caller), exactly as before."""
    if refs_module is not None:
        resolver = resolver or Resolver(refs_module)
        S = spec_module()
        out: list[Finding] = []
        for kind, spec in docs.items():
            if spec is None:
                continue
            if S is not None:
                from ..contracts import DocSpec
                got = S.check(spec if isinstance(spec, DocSpec) else DocSpec.model_validate(as_dict(spec)), model, refs_module)
                got = [_in(kind, f) for f in got]
                named = {r for f in got if f.code == "C1" for r in f.refs}
                out += got + [f for f in c1(model, kind, spec, resolver) if f.refs and not set(f.refs) <= named]
            else:
                out += c1(model, kind, spec, resolver) + c4(model, kind, spec, resolver) + c5(kind, spec)
            out += c2(kind, spec)
        return out
    S = spec_module() if resolver is None else None
    resolver = resolver or Resolver()
    out: list[Finding] = []
    for kind, spec in docs.items():
        if spec is None:
            continue
        if S is not None:
            from ..contracts import DocSpec
            got = S.check(spec if isinstance(spec, DocSpec) else DocSpec.model_validate(as_dict(spec)), model)
            got = [_in(kind, f) for f in got]
            # this module's reproduce check as well, for what B's walk does not read (a kpi tile's "value" cell): only its findings on
            # ids B's C1 did not already name
            named = {r for f in got if f.code == "C1" for r in f.refs}
            out += got + [f for f in c1(model, kind, spec, resolver) if f.refs and not set(f.refs) <= named]
        else:
            out += c1(model, kind, spec, resolver) + c3(model, kind, spec) + c4(model, kind, spec, resolver) + c5(kind, spec)
        out += c2(kind, spec)
    if docs.get("guide") is not None:
        out += c6(model, docs["guide"])
    return out
