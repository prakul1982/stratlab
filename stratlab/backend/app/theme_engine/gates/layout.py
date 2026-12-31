"""H: the layout gates L1-L9 (plan 5) folded into the gate report. The checks themselves are builder A's (layout/checks.py: `check` over a
document's laid-out pages, `check_scene` over one visual); this module calls them and says plainly when they could not run.

- `pages`: the page scenes of a document (paginate.compose), with its `pagination` and the `required` sections (L4, L6, L8 and the
  paginator's problems are page-level);
- `docs`: whole documents (the analysis deck's and the guide's DocSpecs, builder B's): each laid out as the deck is (bridge.a_spec ->
  layout/blocks.to_sections -> paginate -> compose) and checked page by page, every section of the document required (L8);
- `scenes`: the web page's visuals as scene JSON, {block id: {"wide": scene, "narrow": scene}} (serve's v2 page): each width class is
  checked on its own (L1, L2, L3, L5, L7, L9), with the class in the subject.

layout/ is imported when a check runs, so this module loads in a checkout without it; then no L check runs and `incomplete_notes` says so
(the grade is "incomplete", never A-C)."""
from __future__ import annotations

from typing import Any

from ..contracts import Finding


def available() -> bool:
    try:
        from ..layout import checks  # noqa: F401
        from ..layout import scene  # noqa: F401
    except ImportError:
        return False
    return True


def incomplete_notes() -> list[str]:
    return [] if available() else ["layout: layout/checks.py is not in this build, so L1-L9 were not run"]


def _scene(x: Any):
    from ..layout.scene import Scene
    return x if isinstance(x, Scene) else Scene.from_dict(x)


def laid_out(spec: Any):
    """(page scenes, pagination, required section ids) of a B document laid out as the deck is."""
    from ..bridge import a_spec
    from ..layout import blocks
    from ..layout.paginate import compose, paginate
    sp = a_spec(spec)
    pg = paginate(blocks.to_sections(sp), floor=body_floor(spec))
    return compose(pg, source_line(spec), subject=subject_of(spec)), pg, list(sp.required), list(sp.appendix_blocks)


def body_floor(spec: Any) -> int:
    """ui197 round 2: the least number of body pages a document of its kind keeps (gates/design BODY_PAGES), the floor two short pages
    sharing one never goes under; 0 (no such merge) for a kind with none."""
    from ..contracts import Contract, to_json
    from .design import BODY_PAGES
    d = to_json(spec) if isinstance(spec, Contract) else dict(spec or {})
    return int((BODY_PAGES.get(str(d.get("kind") or "")) or (0, 0))[0])


def subject_of(spec: Any) -> str:
    """ui197: what a document is about, named over each page's title ("HDFC Bank Ltd", "Cement"): its header's name."""
    from ..contracts import Contract, to_json
    d = to_json(spec) if isinstance(spec, Contract) else dict(spec or {})
    return str((d.get("header") or {}).get("name") or "")


def source_line(spec: Any) -> str:
    """The source line at the foot of every page (design round 1): where the figures come from and the dates they are as of, the
    document header's own strings (the model's cells), so every page states its period."""
    from ..contracts import Contract, to_json
    from ..layout.paginate import SOURCE
    d = to_json(spec) if isinstance(spec, Contract) else dict(spec or {})
    h = d.get("header") or {}

    def txt(k):
        c = h.get(k)
        return str(c.get("text") or "") if isinstance(c, dict) else ""
    fy, px = txt("figures_as_of"), txt("prices_as_of")
    parts = [f"company filings (years to {fy})" if fy else "company filings", f"exchange closes {'to' if h.get('prices_to') else 'of'} {px}" if px else "exchange closes"]
    return f"Source: {' and '.join(parts)}; StratLab analysis. Not investment advice." if (fy or px) else SOURCE


def check_doc(kind: str, spec: Any) -> list[Finding]:
    """L1-L9 on one document's pages; each finding's subject names the document ("analysis:page 3"). The tables of an appendix-only
    section (laid out in A's appendix, no section page of their own) must each be on a page (L8)."""
    from ..layout import checks
    from . import design
    pages, pg, required, appendix = laid_out(spec)
    out = [f.model_copy(update={"subject": f"{kind}:{f.subject}"}) for f in checks.check(pages, pg, required)]
    out += design.page_checks(kind, pages, pg)          # design round 1: D1-D4
    placed = {pl.block for p in pg.pages for pl in p.placements}
    for bid in appendix:
        if bid not in placed:
            out.append(Finding(code="L8", severity="P1", subject=f"{kind}:{bid}", message="appendix table on no page"))
    return out


def check(pages: list | None = None, pagination=None, required: list[str] | tuple = (), scenes: dict[str, Any] | None = None,
          docs: dict[str, Any] | None = None) -> list[Finding]:
    if not available():
        return []
    from ..layout import checks
    out: list[Finding] = []
    for kind, spec in sorted((docs or {}).items()):
        if spec is not None:
            out += check_doc(kind, spec)
    if pages is not None:
        out += checks.check([_scene(p) for p in pages], pagination, required)
    for bid, by_class in sorted((scenes or {}).items()):
        classes = by_class.items() if isinstance(by_class, dict) and not {"w", "h", "items"} <= set(by_class) else [("", by_class)]
        for cls, sc in classes:
            subject = f"web:{bid}" + (f":{cls}" if cls else "")
            out += checks.check_scene(_scene(sc), subject)
    uniq, keys = [], set()
    for f in out:
        k = (f.code, f.subject, f.message)
        if k not in keys:
            keys.add(k)
            uniq.append(f)
    return uniq
