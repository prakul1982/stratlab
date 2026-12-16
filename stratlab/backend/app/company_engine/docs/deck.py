"""F: the company deck's DocSpec (kind "company", company plan section 4, phase 1's pages): the cover (0), what the filings show (1), the
business (2), sales and profit (5), margins and returns (6), profit into cash (7), working capital (8), the balance sheet (9), the quarters
(10), peers and valuation (11), who owns it (15), filings and events (18), method and sources (22) and the appendix. Picture-first: every
page but the appendix leads with a visual. A page with no figure to show is left out and named on the method page; pages 7-9 of a lender
or insurer wait for their own variants (phase 2). The family's lens "company" block may skip a page (`skip`).

Pure in the model: the same model gives the same DocSpec (the leak test builds A, B, A and compares). Laid out and drawn by the theme
engine (bridge.a_spec -> layout -> render), as files.py does for the served file."""
from __future__ import annotations

from ...theme_engine.contracts import DocSpec
from ...theme_engine.docs import spec as S
from ..contracts import CompanyModel
from . import refs as R
from .sections import closing, lens, market, opening, statements
from .sections.base import Ctx

SECTIONS = (opening.cover, opening.findings, opening.business, lens.lens, statements.financials, statements.margins, statements.cash,
            statements.working_capital, statements.balance, statements.quarters, market.peers, market.ownership, market.events,
            closing.method, closing.appendix)
LEADS_FAMILY = {"share_bars": "bars", "layer_bars": "bars"}
FIXED = frozenset({"cover", "findings", "business", "method", "appendix"})


def _lead(sec) -> str:
    b = sec.blocks[0] if sec.blocks else None
    return LEADS_FAMILY.get(b.kind, b.kind) if b is not None and b.visual else ""


def varied(sections: list) -> list:
    """No two pages in a row lead with the same kind of picture (D3): a page that would follow one of its own kind swaps with the next
    page that does not; the opening and closing pages keep their places."""
    out = list(sections)
    for i in range(1, len(out)):
        if out[i].kind in FIXED or not _lead(out[i]) or _lead(out[i]) != _lead(out[i - 1]):
            continue
        for j in range(i + 1, len(out)):
            if out[j].kind not in FIXED and _lead(out[j]) != _lead(out[i - 1]) and (j + 1 >= len(out) or _lead(out[j + 1]) != _lead(out[i])):
                out.insert(i, out.pop(j))
                break
    return out


def skipped(model: CompanyModel) -> set[str]:
    try:
        from ...theme_engine.lens import library
        return set(library.company_block(model.header.family or model.lens.family).get("skip") or [])
    except Exception:
        return set()


def build(model: CompanyModel, ctx: Ctx | None = None) -> DocSpec:
    ctx = ctx or Ctx(model)
    skip = skipped(model)
    built = []
    for fn in SECTIONS:
        name = fn.__name__
        if name in skip:
            ctx.omit(name, "not a page of this family's deck")
            continue
        if name == "method":
            continue                      # last of the body: it lists what the others left out
        sec = fn(ctx)
        if sec is not None:
            built.append(sec)
    meth = closing.method(ctx)
    body = [s for s in built if s.kind != "appendix"]
    app = [s for s in built if s.kind == "appendix"]
    sections = varied(body) + ([meth] if meth is not None else []) + app
    h = model.header
    header = {"name": h.name, "symbol": h.symbol, "region": h.region, "family": h.family, "basis": h.basis, "engine_version": h.engine_version}
    for k in ("prices_as_of", "figures_as_of", "latest_filing_at", "built_at"):
        if R.usable(model, f"header:{k}"):
            header[k] = S.ref_cell(model, f"header:{k}", R)
    return DocSpec(kind="company", theme_id=f"{h.region}:{h.symbol}", sections=sections, header=header, counts=S.counts(model, R),
                   omitted=list(ctx.omitted))


def body_pages(spec) -> int:
    """About how many body pages the deck takes (a section a page), for the method page's own count and the tests."""
    return sum(1 for s in spec.sections if s.kind != "appendix")
