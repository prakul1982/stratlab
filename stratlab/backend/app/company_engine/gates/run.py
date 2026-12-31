"""H: the company deck's gates run together, graded as the theme engine grades (theme gates/run.grade: score = 100 - 3 x P1 - P2; A >= 95,
B >= 85, C >= 70; any P0 is an F and the build is not published). Company plan section 7.

`docs(model, spec)` runs the checks a company document answers to:
- C1, C2, C4, C5, C7 and L6 through this engine's ids (theme gates/consistency with `refs_module` = company docs/refs);
- L1-L9 and D1-D4 on the laid-out pages (theme gates/layout.check_doc: the same layout the served file is drawn from; D4's company range
  is 16-26 body pages);
- D5 (a title states a finding), D7 (no empty section), D12 (no two titles state the same finding) and the empty-column check, the theme's
  design checks that read the document alone (the others read a theme's model);
- N1 (no figure in AI words), N2 (no former name of the company), N3 (no placeholder or cut text), N4 (grammar, P1), the theme's
  narrative tests run over this document's words;
- S1-S4 (gates/advice.py);
- cdeck3b: X1-X9 (gates/flags.py) on the checks of the filings the document prints (pages 19 and 20, for COMPANY_FLAGS_AUDIENCE), the
  held ones (`held`: the build's, Built.flags) never among them;
- cfix191: W1-W6 (gates/reading.py), what a reader sees on the pages: a unit said twice, an axis in another unit than its figures, the
  company missing from its own comparison, a sentence printed twice, a count of one with a plural, a half-empty page; fix200: W7, a title's
  figure its chart draws differently; depth210: W8, an industry page with figures for under half of its measures. Any of them holds
  the grade under A (`held_under_a`: grade B at best, its score at most HELD_SCORE), so a deck with one is never promoted (switch's
  PROMOTE_GRADE): the live MARUTI deck carried all six and graded A 100.

cdeck4b: `parity(model, {"company": deck, "company_web": page})` is P1 between the deck and its web page (one id prints one string in
both; every fact the deck prints is on the page), run before a web page is served (serve.v2_web).

`whole(built, ...)` is one build's whole grade: its model's report (the K checks, gates/company.py, made by the pipeline) with its
documents' (theme gates/run.combined). A document that cannot be built or laid out is said in `incomplete` (never a pass). The F checks
of the theme (piece hash, ranges, units) are the model's K checks here (K1, K7), so they are not run twice."""
from __future__ import annotations

from typing import Any

from ...theme_engine.contracts import Contract, Finding, GateReport, to_json
from ...theme_engine.gates.run import _sorted, combined, grade, refused

DOC = "company"
EMPTY_SCORE = 88                # depth210 (the live SIEMENS deck: A 97 over nine cards of "Not stored yet"): the best score of a deck whose industry page
                                # holds no figure at all
HELD_SCORE = 94                 # cfix191: the best score of a deck with a reader-visible defect (W1-W6): under A's 95


def _f(code: str, sev: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity=sev, subject=subject, message=message[:300])


def _json(spec: Any) -> dict:
    return to_json(spec) if isinstance(spec, Contract) else dict(spec or {})


def design_checks(spec: dict, kind: str = DOC) -> list[Finding]:
    """D5, D7, D12 and the empty-column check (theme gates/design, the checks that read the document alone)."""
    from ...theme_engine.gates import design as D
    out = D.repeat_findings(kind, spec) + D.empty_column_findings(kind, spec)
    for s in spec.get("sections") or []:
        subj = f"{kind}:{s.get('id') or ''}"
        if s.get("kind") not in D.NO_FINDING_OK and not D.states_finding(s.get("headline_spans") or []):
            out.append(D._f("D5", subj, f"the title states no finding: '{s.get('headline') or s.get('title')}'"))
        if s.get("kind") not in D.NO_FINDING_OK and not any(b.get("visual") or b.get("kind") == "table" for b in s.get("blocks") or []):
            out.append(D._f("D7", subj, "an empty section: no picture and no table"))
    return out


def _ai(x, out: list) -> None:
    if isinstance(x, dict):
        if x.get("ai") and isinstance(x.get("text"), str):
            out.append(x.get("bare", x["text"]))
        for v in x.values():
            _ai(v, out)
    elif isinstance(x, list):
        for v in x:
            _ai(v, out)


def narrative_checks(model, spec: dict, kind: str = DOC) -> list[Finding]:
    """N1-N4 (theme narrative/text's tests) over this document's words."""
    import re

    from ...theme_engine.docs import spec as S
    from ...theme_engine.narrative import text as T
    olds = [str(o).strip() for o in (model.header.former_names or []) if len(str(o).strip()) >= 3
            and str(o).strip().lower() not in (model.header.name or "").lower()]
    out = []

    def look(where: str, t: str, grammar: bool):
        if not t:
            return
        for old in olds:
            if re.search(rf"(?<![\w&]){re.escape(old)}(?![\w&])", t):
                out.append(_f("N2", "P0", where, f"former name of {model.header.symbol}: {old}"))
        if w := T.placeholder(t):
            out.append(_f("N3", "P0", where, w + T.last_words(t)))
        # R211 ("Moody's Ratings upgraded its rating of the company..." read as opening in lower case): a figure or a name left out of the front
        # of a sentence leaves the space behind it, and what follows it opens nothing
        if grammar and (w := T.grammar(f"X{t}" if t[:1] == " " else t, "")):
            out.append(_f("N4", "P1", where, w))
    for s in spec.get("sections") or []:
        sid = s.get("id") or ""
        look(f"{kind}:{sid}.headline", s.get("headline") or "", True)
        for b in s.get("blocks") or []:
            base = f"{kind}:{sid}.{b.get('id') or b.get('kind')}"
            for t in (b.get("title"), b.get("how_to_read"), b.get("excluded_note")):
                look(base, t or "", True)
            meta = dict(b.get("meta") or {})
            for k in ("headline_spans", "web_headline"):           # deck241: a page's title kept on its block is read as a section's is, whole
                look(f"{base}.{k}", S.joined_text(meta.pop(k, None) or []), True)
            for name, x in (("rows", b.get("rows")), ("meta", meta)):
                for w, t in S._span_texts(x, f"{base}.{name}"):         # a list of spans is read whole, its figures left out
                    look(w, t, len(t.split()) >= 6 and t[-1:] in ".?!")
            got: list = []
            _ai(b, got)
            for d in (T.without_name(x, model.header.name or "") for x in got):
                if T.figures_in(d):
                    out.append(_f("N1", "P0", base, "figures in AI text: " + ", ".join(T.figures_in(d)[:3])))
    return out


def docs(model, spec: Any, kind: str = DOC, laid: bool = True, held: list | None = None) -> GateReport:
    """The documents' gates on one company document (see the module's note), graded."""
    from ...theme_engine import hashing
    from ...theme_engine.gates import consistency as C
    from ..docs import refs as R
    from . import advice
    from . import flags as X
    from . import reading as W
    js = _json(spec)
    findings = C.check(model, {kind: js}, None, refs_module=R)
    findings += design_checks(js, kind) + narrative_checks(model, js, kind) + advice.check(js) + X.check_doc(model, js, held)
    findings += W.check(js, model, laid=False)
    from ...theme_engine.gates import money as M
    findings += M.check(js, model.header.region, kind, model.header.unit or "")
    notes = []
    if laid:
        try:
            from ...theme_engine.gates import layout as L
            findings += L.check_doc(kind, js) + W.w6(js)
        except Exception as e:
            notes.append(f"layout: not laid out ({type(e).__name__}: {str(e)[:120]})")
    r = held_under_a(grade(_sorted(findings), notes))
    return r.model_copy(update={"stage": "docs", "input_hash": hashing.model_hash(model)})


def held_under_a(r: GateReport) -> GateReport:
    """cfix191: a report with a reader-visible defect (gates/reading W1-W8) graded B at best, its score at most HELD_SCORE; any other
    grade (B, C, F, incomplete) is as the findings make it."""
    from .reading import NO_FIGURE, READER_CODES
    if any(f.code == "W8" and f.message.startswith(NO_FIGURE) for f in r.findings) and r.grade in ("A", "B"):
        return r.model_copy(update={"grade": "B", "score": min(r.score, EMPTY_SCORE)})
    if r.grade == "A" and any(f.code in READER_CODES for f in r.findings):
        return r.model_copy(update={"grade": "B", "score": min(r.score, HELD_SCORE)})
    return r


def model_report(built) -> GateReport:
    """The model's own report (the pipeline's: the K checks); an empty one, said as incomplete, when the build carries none."""
    rep = getattr(built, "report", None)
    if isinstance(rep, GateReport):
        return rep
    return GateReport(stage="model", grade="incomplete", incomplete=["model: no K checks ran on this build (gates/company.py)"])


def cleared(model, all_docs: dict, kind: str = DOC, laid: bool = True, held: list | None = None, more=None) -> tuple[dict, list[dict], GateReport]:
    """ov252 (one door): (the documents as they may be served, the sections of `kind` left out, its GateReport): a section whose figures or words
    fail is left out and said in the report (Z0), the rest checked again (engine_door.cleared); one that can't be cleared is graded as it is.
    `more(documents)`: further findings of the same check (the page's parity with the deck)."""
    from ... import engine_door as D
    last: dict = {}

    def check(ds: dict) -> list:
        rep = docs(model, ds[kind], kind, laid, held)
        extra = D.spec_faults(kind, ds[kind]) + (list(more(ds)) if more else [])
        if extra:
            rep = held_under_a(grade(_sorted(list(rep.findings) + extra), rep.incomplete)).model_copy(update={"stage": rep.stage, "input_hash": rep.input_hash})
        last["rep"] = rep
        last.setdefault("first", rep)
        return rep.findings
    try:
        got = D.cleared(all_docs, check)
    except D.Refused:
        return all_docs, [], last["first"]
    left, rep = got.left.get(kind) or [], last["rep"]
    if left:
        rep = held_under_a(grade(_sorted(list(rep.findings) + D.note_left(got.left)), rep.incomplete)).model_copy(update={"stage": rep.stage, "input_hash": rep.input_hash})
    return got.docs, left, rep


def whole(built, spec: Any = None, kind: str = DOC) -> GateReport:
    """One build's whole grade: the model's report with its document's (spec: the build's DocSpec, else made here from the model)."""
    try:
        if spec is None:
            from ..docs import deck
            spec = deck.build(built.model)
        d = cleared(built.model, {kind: _json(spec)}, kind, held=getattr(built, "flags", None))[2]
    except Exception as e:
        from ...engine_watch import place
        d = GateReport(stage="docs", incomplete=[f"documents: not built ({type(e).__name__}: {str(e)[:120]}) at {place(e)}"], grade="incomplete")
    return held_under_a(refused(combined(model_report(built), d)))


# ---------- cdeck4b (company plan 2.1, phase 4 "done when": parity between the company deck and its web page) ----------
PARITY_KINDS = ("company", "company_web")


def _shared(d: dict) -> dict:
    """A deck's JSON less the pictures drawn for the deck alone and the titles they brought (theme docs/spec.web_sections, over JSON)."""
    out = []
    for s in d.get("sections") or []:
        bs = s.get("blocks") or []
        own = any((b.get("meta") or {}).get("web_headline") for b in bs)
        out.append({**s, **({"headline_spans": [], "headline": ""} if own else {}), "blocks": [b for b in bs if not (b.get("meta") or {}).get("deck_only")]})
    return {**d, "sections": out}


def parity(model, docs: dict) -> list[Finding]:
    """P1 between the deck ("company") and the web page ("company_web") one model makes (theme gates/parity.p1's rule over these kinds):
    - (P0) an id both print prints the same string in both, and a count both print is the same number;
    - (P1) the page shows every fact the deck shows: an id the deck prints that the page does not is a parity gap.
    The documents are read as theme consistency.printed reads them."""
    from collections import defaultdict

    from ...theme_engine.gates.consistency import as_dict, count_value, printed
    by_ref: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for kind in PARITY_KINDS:
        if docs.get(kind) is None:
            continue
        for p in printed(_json(docs[kind])):
            by_ref[p.ref].setdefault(kind, {}).setdefault(p.text, p.where)
    # deck241: a picture drawn for the deck alone (meta "deck_only") and the title it brings hold ids of their own (a hundredth part of sales):
    # what is missing from the page is read from the deck's other blocks, what differs from all of them
    shared = {p.ref for p in printed(_shared(_json(docs["company"])))} if docs.get("company") is not None else set()
    out = []
    for ref, kinds in sorted(by_ref.items()):
        texts = {t for by in kinds.values() for t in by}
        if len(kinds) >= 2 and len(texts) > 1:
            said = "; ".join(f"{k} '{t}' ({w})" for k in PARITY_KINDS if k in kinds for t, w in sorted(kinds[k].items()))
            out.append(_f("P1", "P0", ref, f"{ref} differs between the deck and the web page: {said}"))
        elif docs.get("company_web") is not None and "company" in kinds and "company_web" not in kinds and ref in shared:
            w = next(iter(kinds["company"].values()))
            out.append(_f("P1", "P1", ref, f"{ref} is printed in the deck ({w}) and not on the web page: a parity gap"))
    counts: dict[str, dict[str, int]] = defaultdict(dict)
    for kind in PARITY_KINDS:
        if docs.get(kind) is None:
            continue
        for key, v in (as_dict(_json(docs[kind])).get("counts") or {}).items():
            n = count_value(v)
            if n is not None:
                counts[key][kind] = n
    for key, by in sorted(counts.items()):
        if len(set(by.values())) > 1:
            out.append(_f("P1", "P0", f"counts:{key}", f"the deck and the web page count {key} differently: "
                          + ", ".join(f"{k} {by[k]}" for k in PARITY_KINDS if k in by)))
    return out
