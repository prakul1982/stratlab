"""H: the design checks (design round 1, the owner's "no issues" acceptance, design brief): what makes a deck look unfinished or weak even when
every figure is right. Each is a finding, so the whole gate grades it and the golden whole-gate test enforces it.

On a document's laid-out pages (`pages`: the analysis deck and the guide, as gates/layout lays them out):
- D1 (P1) a page under 60% full (the brief: "none under about 60% full"; L4 keeps its own 45% floor);
- D2 (P1) a "continued" page: a page a section could not fit on one and that has no finding of its own (or a title saying "continued");
- D3 (P1) the same kind of chart leading two pages in a row ("no two plain bar charts in a row"); round 2: word cards too (icons, lanes,
  nodes), so the guide is covered as the deck is;
- D4 (P1) a deck's body (its pages before the appendix) outside its range: the analysis deck 22-30 pages, the guide at most 15, and with
  its primer's pages (how each part earns) at least 12 (round 2: the appendix keeps every company, owner decision 10, and is not counted);
On the documents themselves (`docs`: DocSpecs or their JSON):
- D5 (P1) a page title that states no finding: a section's headline with no figure, company, part or primer statement in it (the
  appendix aside): a label ("Ownership") or a template's words alone;
- D6 (P1) a weak company line printed: a person's biography, a name or a list, boilerplate, cut text (narrative/blurbs.weak);
- D7 (P1) an empty section: no picture and no table, or the page of a part with no company counted."""
from __future__ import annotations

from typing import Any

from ..contracts import Finding

MIN_FILL = 0.60
MAX_PAGES = {"analysis": 32, "guide": 18}          # (round 1; kept for reference)
BODY_PAGES = {"analysis": (22, 30), "guide": (12, 15)}   # round 2 (the coordinator): body pages only; the appendix keeps every company
NO_FINDING_OK = frozenset({"appendix"})


def _f(code: str, subject: str, message: str) -> Finding:
    return Finding(code=code, severity="P1", subject=subject, message=message)


def page_checks(kind: str, pages: list, pg) -> list[Finding]:
    """D1-D4 on one document's laid-out pages (paginate.compose's scenes and the pagination)."""
    out: list[Finding] = []
    prev = None
    for n, (sc, plan) in enumerate(zip(pages, pg.pages), 1):
        subj = f"{kind}:page {n}"
        fill = sc.meta.get("fill")
        if fill is not None and fill < MIN_FILL:
            out.append(_f("D1", subj, f"{fill:.0%} full, under {MIN_FILL:.0%}"))
        if plan.kind == "continuation" or "continued" in f"{plan.title} {plan.headline}".lower():
            out.append(_f("D2", subj, f"a continued page of '{plan.title}'"))
        lead = None
        if plan.kind == "section" and plan.placements:
            b = pg.blocks.get(plan.placements[0].block)
            if b is not None and b.kind in ("visual", "tiles"):
                lead = _visual_kind(b)
        if lead and lead == prev:
            out.append(_f("D3", subj, f"leads with a {lead}, as the page before it does"))
        prev = lead if plan.kind == "section" else None
    lo, hi = BODY_PAGES.get(kind, (0, 0))
    body = sum(1 for p in pg.pages if p.kind != "appendix")
    if hi and body > hi:
        out.append(_f("D4", kind, f"{body} body pages, more than {hi}"))
    primer = any(sid == "earns" for p in pg.pages for sid in (p.sections or [p.section]))
    if lo and body < lo and (kind == "analysis" or primer):
        out.append(_f("D4", kind, f"{body} body pages, fewer than {lo}"))
    return out


BARS = frozenset({"share_bars", "layer_bars"})        # one family to the eye: "no two plain bar charts in a row"
WORD_CARDS = frozenset({"icons", "lanes", "nodes"})   # word cards (round 1 left them out of D3; round 2 reads them as any picture)


def _visual_kind(b) -> str:
    """What kind of picture a layout block draws (its visual's name; the bar charts as one kind)."""
    k = getattr(b, "vkind", "") or b.kind
    return "bar chart" if k in BARS else k.replace("_", " ")


def _sections(spec: Any) -> list[dict]:
    from ..contracts import Contract, to_json
    d = to_json(spec) if isinstance(spec, Contract) else dict(spec)
    return d.get("sections") or []


def states_finding(spans: list[dict]) -> bool:
    """Whether a headline says something: a model figure, a company or a part by name, or a primer statement (AI words), not template
    words alone."""
    return any(isinstance(s, dict) and (s.get("ref") or s.get("name") or s.get("layer") or s.get("ai")) for s in spans or [])


def _blurbs(x, out: list):
    if isinstance(x, dict):
        if x.get("of") and isinstance(x.get("text"), str):
            out.append((x["of"], x["text"]))
        for v in x.values():
            _blurbs(v, out)
    elif isinstance(x, list):
        for v in x:
            _blurbs(v, out)


def doc_checks(model, docs: dict) -> list[Finding]:
    """D5-D7 on each document."""
    from ..narrative import blurbs as BL
    out: list[Finding] = []
    for kind, spec in sorted((docs or {}).items()):
        if spec is None or isinstance(spec, str):
            continue
        for s in _sections(spec):
            sid = s.get("id") or ""
            subj = f"{kind}:{sid}"
            if s.get("kind") not in NO_FINDING_OK and not states_finding(s.get("headline_spans") or []):
                out.append(_f("D5", subj, f"the title states no finding: '{s.get('headline') or s.get('title')}'"))
            blocks = s.get("blocks") or []
            if s.get("kind") not in NO_FINDING_OK and not any(b.get("visual") or b.get("kind") == "table" for b in blocks):
                out.append(_f("D7", subj, "an empty section: no picture and no table"))
            if s.get("kind") == "layer":
                lid = sid.split(":", 1)[-1]
                x = next((x for x in model.layers if x.def_.id == lid), None)
                if x is not None and not x.members:
                    out.append(_f("D7", subj, "the page of a part with no company counted"))
            got: list = []
            _blurbs(blocks, got)
            seen = set()
            for sym, text in got:
                if (sym, text) in seen:
                    continue
                seen.add((sym, text))
                mc = model.companies.get(sym)
                why = BL.weak(text, mc.company.name if mc else "")
                if why:
                    out.append(_f("D6", f"{subj}:{sym}", f"a weak company line ({why}): '{text[:80]}'"))
    return out
