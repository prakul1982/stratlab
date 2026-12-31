"""F: the company deck's DocSpec (kind "company", company plan section 4): the cover (0), what the filings show (1), the business (2),
segments (3), the industry's own measures (4), sales and profit (5), margins and returns (6), profit into cash (7), working capital (8), the
balance sheet (9), the quarters (10), peers and valuation (11), valuation over time (12), what the price assumes (13, for its audience only),
management: said and done (14), who owns it (15), who is buying and selling (16), what moves the stock (17), filings and events (18),
method and sources (22) and the appendix. A lender's or an insurer's own pages (asset quality, funding, capital; solvency, persistency)
take the place of 7-9. Picture-first: every page but the appendix leads with a visual. A page with no figure to show is left out and named
on the method page, never drawn empty, and no page asks the reader to press a button (one click: plan 6.3). The family's lens "company"
block may skip a page (`skip`) and names a lender's or insurer's pages (`pages`).

Pure in the model: the same model gives the same DocSpec (the leak test builds A, B, A and compares). Laid out and drawn by the theme
engine (bridge.a_spec -> layout -> render), as files.py does for the served file."""
from __future__ import annotations

from ...theme_engine.contracts import DocSpec
from ...theme_engine.docs import spec as S
from ..contracts import CompanyModel
from . import refs as R
from .sections import assumes, closing, flags, lenders, lens, management, market, one_offs, opening, positives, risks, segments, stakes, statements, trades, us_pages, valuation
from .sections.base import Ctx

# cdeck2b (company plan section 4, phase 2): segments (3), the industry's measures (4), a lender's or insurer's own pages in place of 7-9,
# valuation over time (12), what the price assumes (13, its audience only), management (14), trades (16) and what moves the stock (17)
SECTIONS = (opening.cover, opening.findings, opening.business, segments.segments, stakes.stakes, lens.lens, statements.financials, statements.margins,
            lenders.variants, statements.cash, us_pages.returned, statements.working_capital, statements.balance, statements.quarters, statements.seasons, market.peers,
            valuation.valuation, assumes.assumes, management.management, market.ownership, trades.trades, risks.risks, market.events,
            flags.flags, positives.positives, closing.method, closing.appendix)
# cdeck3b (company plan section 4, phase 3): what most investors miss (19) and the overlooked positives (20), for COMPANY_FLAGS_AUDIENCE only
# R210 (the owner, 23 Dec, on BHARTIARTL's: "its kinda useless"): page 21, what changed since the last deck, is no longer drawn. The card itself
# (model.changes, changes.py) is still made: the results-day notes, their emails and the portfolio X-ray read it.
LEADS_FAMILY = {"share_bars": "bars", "layer_bars": "bars", "event_line": "icons"}     # as the layout names them (D3)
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
        else:
            # cdeck2b: no later page fits (the last pages of the body): the page moves back to the nearest earlier place between two
            # pages of other kinds
            lead = _lead(out[i])
            for k in range(i - 1, 1, -1):
                if out[k].kind not in FIXED and _lead(out[k - 1]) != lead and _lead(out[k]) != lead:
                    out.insert(k, out.pop(i))
                    break
    return out


def skipped(model: CompanyModel) -> set[str]:
    try:
        from ...theme_engine.lens import library
        return set(library.company_block(model.header.family or model.lens.family, model.header.region).get("skip") or [])
    except Exception:
        return set()


def build(model: CompanyModel, ctx: Ctx | None = None, audience: str = "", unread: list[str] | None = None) -> DocSpec:
    """The deck's DocSpec. `audience` ("" | "basic" | "pro" | "owner" | "admin"): who it is drawn for; page 13 (what the price assumes) is
    in it only for COMPANY_ASSUMES_AUDIENCE and above (sections/assumes.allowed). The served and graded deck is the one for no audience.
    `unread`: the reads the click started that have not landed (reads.not_read), named on the method page as not read yet. cdeck3b: pages
    19 and 20 (what most investors miss, the overlooked positives) are in it only for COMPANY_FLAGS_AUDIENCE and above
    (sections/flags.allowed); for other readers the method page says they come in a later release."""
    ctx = ctx or Ctx(model, audience=audience)
    ctx.unread = list(unread or [])
    skip = skipped(model)
    lenders.prepare(ctx)
    built = []
    for fn in SECTIONS:
        name = fn.__name__
        if name in skip:
            ctx.omit(name, "not a page of this family's deck")
            continue
        if name == "method":
            continue                      # last of the body: it lists what the others left out
        got = fn(ctx)
        for sec in (got if isinstance(got, list) else [got]):
            if sec is not None:
                built.append(one_offs.with_note(ctx, sec))            # rel225: a quarter or a year lifted by a one-off gain, said where it is printed
    built = _joined(ctx, built)
    meth = closing.method(ctx)
    body = [s for s in built if s.kind != "appendix"]
    app = [s for s in built if s.kind == "appendix"]
    sections = varied(body) + ([meth] if meth is not None else []) + app
    h = model.header
    header = {"name": h.name, "symbol": h.symbol, "region": h.region, "family": h.family, "basis": h.basis, "engine_version": h.engine_version,
              "unit": R.amount_unit(model)}         # rel225: what its money is counted in, for the web charts' axes
    for k in ("prices_as_of", "figures_as_of", "latest_filing_at", "built_at"):
        if R.usable(model, f"header:{k}"):
            header[k] = S.ref_cell(model, f"header:{k}", R)
    # ov r1 (round 32, one of the four points: a median P/E always says its price day): a company with no close of its own still stands beside its peers'
    # multiples, so the foot of its pages says the day of theirs
    if "prices_as_of" not in header and R.usable(model, R.PEERS_DAY):
        header["prices_as_of"] = S.ref_cell(model, R.PEERS_DAY, R)
    return DocSpec(kind="company", theme_id=f"{h.region}:{h.symbol}", sections=sections, header=header, counts=S.counts(model, R),
                   omitted=[{**o, "title": closing.page_name(ctx, o["id"])} for o in ctx.omitted])          # Release 227: never "working_capital"


def _joined(ctx: Ctx, built: list) -> list:
    """cfix191: each page's few items (Ctx.join) placed at the foot of the first body page of theirs the deck draws, the page they would
    have had named on the method page with where they are; with none drawn, in the appendix."""
    from ...theme_engine.docs import spec as S
    from .sections.closing import SECTION_WORDS
    out = list(built)
    for j in ctx.joins:
        k = next((i for i, s in enumerate(out) if s.kind in j["into"] and s.kind != "appendix"), None)
        if k is not None:
            out[k] = out[k].model_copy(update={"blocks": list(out[k].blocks) + [j["block"]]})
            ctx.omit(j["id"], f"{j['why']}; they are on the page '{SECTION_WORDS.get(out[k].kind, out[k].title)}'")
        else:
            b = j["block"].model_copy(update={"meta": {**j["block"].meta, "appendix": True}, "priority": 3})
            out.append(S.section(j["id"], "appendix", "Appendix", [{"text": "Appendix"}], [b]))
            ctx.omit(j["id"], f"{j['why']}; they are listed in the appendix")
    return out


def body_pages(spec) -> int:
    """About how many body pages the deck takes (a section a page), for the method page's own count and the tests."""
    return sum(1 for s in spec.sections if s.kind != "appendix")
