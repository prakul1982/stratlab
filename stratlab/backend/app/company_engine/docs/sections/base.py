"""F: what every company deck section builder shares: the context (the model, its family and what the deck left out) and small helpers
that make the theme engine's blocks (theme docs/spec) through this engine's ids (docs/refs). Nothing here computes a number: every
figure is a ref'd cell the model holds (C1), and a chart is one measure (C7)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ....theme_engine.contracts import Block, DocSection
from ....theme_engine.docs import spec as S
from ....theme_engine.narrative.text import ends_none
from ....stock_pages import plain_industry
from ...contracts import CompanyModel
from .. import refs as R

LENDERS = frozenset({"banks", "nbfc", "mortgage_reits"})
INSURERS = frozenset({"insurance", "life_insurance", "mortgage_insurance"})
DISCLAIMER = ("For information only: reported figures, filed facts and the company's own words, with their sources. Not investment advice, "
              "not a recommendation and not a valuation.")
_FIGURES = "Every figure comes from the stored filings and closes, worked out once and checked against its source."
AI_USE = "How AI was used: AI read the company's documents and wrote the description of the business in plain words; it wrote no figure. " + _FIGURES
# ov252: said only where it is so: a deck with no such description has words AI read from the company's documents (its customers, risks or plans), or none
AI_READ = "How AI was used: AI read the company's documents for what they say of its customers, risks and plans; it wrote no figure. " + _FIGURES
AI_NONE = "How AI was used: no words in this deck are written by AI. " + _FIGURES

# cdeck3b (builder A's rating-letter read, figures/ratings.read_letters): said where a rating in the model was read from the agency's letter
AI_LETTERS = (" Where a rating filing's summary named no action, AI read the agency's rating letter; a read is kept only when the sentence it "
              "copies stands in the letter word for word and the app's own rules read the same action from it.")
LETTER_KIND = "rating_letter_ai"


# cdeck5b (phase 5, flags/annual/extract.py): said where a check printed for this reader rests on the annual report's facts
AI_ANNUAL = (" AI also read the annual report's auditor's report and notes for the checks of the filings; a fact is kept only when the "
             "words it quotes stand on the page it names and its figure is in them, and nothing it could not find is guessed.")


def annual_printed(model, audience: str = "") -> bool:
    """Whether this reader's deck prints a check resting on the annual report (pages 19 and 20 are drawn for COMPANY_FLAGS_AUDIENCE)."""
    if getattr(model, "annual_report", None) is None:
        return False
    from .flags import allowed
    return allowed(audience) and any(fa.source.kind == "annual_report" for f in list(model.flags) + list(model.positives) for fa in f.facts)


def ai_use(model, audience: str | None = None) -> str:
    """The AI-use line (S3: on the cover and the method page): AI_USE where the deck prints a description AI wrote, else AI_READ or AI_NONE, and the rating letters' read when a rating of the model came from one
    (source_ref.kind "rating_letter_ai"). The method page (`audience` given) adds the annual report's read when a check this reader gets
    rests on it; the cover keeps its line as it was (a longer cover line moves the paginator, cdeck3b)."""
    read = any(getattr(r.source_ref, "kind", "") == LETTER_KIND for r in getattr(model, "ratings", []) or [] if r.source_ref is not None)
    from .opening import own_words
    b = model.business
    use = AI_USE if own_words(Ctx(model)) else AI_READ if b.customers or b.drivers or b.risks_named or b.capex_plans else AI_NONE
    return use + (AI_LETTERS if read else "") + (AI_ANNUAL if audience is not None and annual_printed(model, audience) else "")


@dataclass
class Ctx:
    model: CompanyModel
    omitted: list[dict] = field(default_factory=list)
    deferred: list[dict] = field(default_factory=list)
    # cdeck2b: who the deck is drawn for ("" | "basic" | "pro" | "owner" | "admin"): page 13, what the price assumes, is drawn only for
    # COMPANY_ASSUMES_AUDIENCE and above (docs/sections/assumes.allowed); the measures the lender or insurer pages draw over time (their
    # lines are there, not again on the industry page) and the measures those pages lead with (the industry page's title is another's)
    audience: str = ""
    on_variants: set = field(default_factory=set)
    variant_heads: set = field(default_factory=set)
    unread: list = field(default_factory=list)          # the reads the click started that have not landed (reads.not_read)
    joins: list = field(default_factory=list)           # cfix191: a page's few items joining another body page (`join`)

    @property
    def sym(self) -> str:
        return self.model.header.symbol

    @property
    def family(self) -> str:
        return self.model.header.family or self.model.lens.family or ""

    @property
    def lender(self) -> bool:
        return self.family in LENDERS

    @property
    def holding(self) -> bool:
        """rel215: a company the exchange files as a holding company, read as a financial company is (on its book value and the return on it):
        it makes no loans of its own, so its pages never call it a lender or ask a lender's measures of it."""
        return self.lender and self.model.stakes.holding_company

    @property
    def insurer(self) -> bool:
        return self.family in INSURERS

    @property
    def years(self) -> list[str]:
        return [y.label for y in self.model.statements.years]

    @property
    def Y(self) -> str:
        return self.years[-1] if self.years else ""

    @property
    def quarters(self) -> list[str]:
        return [q.label for q in self.model.quarterly.quarters]

    def omit(self, sid: str, why: str) -> None:
        self.omitted.append({"kind": sid, "id": sid, "why": why})

    def join(self, sid: str, into: tuple[str, ...], block: Block, why: str) -> None:
        """cfix191: a page's few items (too few for a page of their own) join the first of `into`'s body pages the deck draws, so the body
        keeps them and no near-empty page is drawn (deck.build places them and names the page on the method page; with none of `into`
        drawn they go to the appendix)."""
        self.joins.append({"id": sid, "into": tuple(into), "block": block, "why": why})

    def defer(self, sid: str, why: str) -> None:
        """A page this phase does not draw for the company's family (the lender variants of pages 7-9 come in phase 2)."""
        self.deferred.append({"kind": sid, "id": sid, "why": why})
        self.omit(sid, why)


def cell(ctx: Ctx, ref: str) -> dict:
    return S.ref_cell(ctx.model, ref, R)


def safe(ctx: Ctx, ref: str) -> dict:
    return S.safe_cell(ctx.model, ref, R)


def stated(ctx: Ctx, ref: str) -> dict:
    """A table's cell: the figure, or the mark of why there is none. ov r1 (Nano Nuclear: a margin of minus thousands of per cent stood as "–", "not
    stored"): one that is not meaningful or does not apply says so."""
    if R.usable(ctx.model, ref):
        return cell(ctx, ref)
    try:
        return text(said if (said := R.display(ctx.model, ref)) in ("n.m.", "n.a.") else "–")
    except R.UnknownRef:
        return text("–")


def usable(ctx: Ctx, ref: str) -> bool:
    return R.usable(ctx.model, ref)


def raw(ctx: Ctx, ref: str):
    v = R.value(ctx.model, ref)
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def text(t: str, **kw) -> dict:
    return S.text_cell(t, **kw)


def sec_industry(name: str) -> str:
    """The SEC's industry title as a reader says it (stock_pages.plain_industry), without what it says it is not (ov r1: "Biological products, (no diagnostic
    substances)", printed inside a bracket of its own)."""
    return re.sub(r"\s*,?\s*\((?:no|not|except)\b[^)]*\)", "", plain_industry(name), flags=re.I)


def name_cell(ctx: Ctx, sym: str) -> dict:
    from ...narrative.headlines import short_name
    return {"text": short_name(ctx.model, sym), "name": sym}


def quoted(t: str, src: str = "filing") -> dict:
    """Another's words printed as they are (a filing's title, a holder's name): never read for a figure of ours (theme spec PROPER).
    sweep198: words the store kept cut, with an ellipsis at their end, are printed to their last whole clause (uncut)."""
    from ...words import rejoined, uncut, whole_end
    t = uncut(str(t or ""))
    return {"text": rejoined(whole_end(t) if src == "filing" else t), "outlet": src}


def cell_words(t: str | None) -> str:
    """ov r1 ("promoter (Bank or financial institution)", "planned"): a cell's words start with a capital, as every other cell's do."""
    t = str(t or "").strip() or "–"
    return t if t[1:2].isupper() else t[:1].upper() + t[1:]



def years_with(ctx: Ctx, prefix: str, most: int = 10) -> list[str]:
    """The latest `most` years whose `<prefix>@<year>` id has a plain value, oldest first."""
    return [y for y in ctx.years if usable(ctx, f"{prefix}@{y}")][-most:]


def points(ctx: Ctx, prefix: str, labels: list[str]) -> list[dict]:
    return [{"label": lab, "value": raw(ctx, f"{prefix}@{lab}"), "cell": cell(ctx, f"{prefix}@{lab}")} for lab in labels
            if usable(ctx, f"{prefix}@{lab}")]


def group(ctx: Ctx, name: str, prefix: str, labels: list[str], key: str = "") -> dict | None:
    pts = points(ctx, prefix, labels)
    return {"name": name, "key": key or prefix, "points": pts} if len(pts) >= 2 else None


# rel225 (F31): a US company's lines as its own filings name them, never the Indian accounts' words
US_LINES = {"Net worth": "Shareholders' equity", "Borrowings": "Debt", "Fixed assets": "Property, plant and equipment", "Profit before tax": "Pretax income",
            "Net profit": "Net income", "Sales": "Revenue", "Capital work in progress, share of fixed assets": "Construction in progress, share of plant",
            "Cash from operations to net profit": "Cash from operations to net income", "Other income, share of profit before tax": "Other income, share of pretax income"}


def us_line(ctx: Ctx, label: str) -> str:
    return US_LINES.get(label, label) if ctx.model.header.region == "US" else label


def year_table(ctx: Ctx, bid: str, title: str, labels: list[str], rows_def: list[tuple[str, str]], how: str = "", appendix: bool = False,
               priority: int = 2) -> Block | None:
    """A table a column a year, a row a line: rows_def [(label, id prefix)], each cell "<prefix>@<year>" (a dash where the model has none)."""
    rows = []
    for lab, prefix in rows_def:
        if not any(usable(ctx, f"{prefix}@{y}") for y in labels):
            continue
        rows.append(S.row(prefix, {"line": text(us_line(ctx, lab)), **{f"y{i}": safe(ctx, f"{prefix}@{y}") for i, y in enumerate(labels)}}))
    if not rows:
        return None
    cols = [S.col("line", "Line")] + [S.col(f"y{i}", y, True) for i, y in enumerate(labels)]
    return S.table(bid, title, cols, rows, how, priority=priority, appendix=appendix)


def section(sid: str, kind: str, title: str, headline: list[dict] | None, blocks: list[Block]) -> DocSection | None:
    blocks = said_once([b for b in blocks if b is not None])
    if not blocks:
        return None
    from ...narrative.headlines import plain
    return S.section(sid, kind, title, headline or plain(title), blocks)


# ---------- cfix191: a sentence of ours is said once on a section's pages ----------
_SENTENCE = re.compile(r"[^.!?]*[.!?]+(?=\s+[A-Z\u2018\u201c'\"(]|\s*$)\s*")     # an end: a capital after it, or the text's end
SENTENCE_WORDS = 3                 # a sentence of fewer words ("n.a.", "Source.") is a mark, not a sentence: never dropped


def sentence_key(t: str) -> str:
    return " ".join(str(t or "").lower().split()).rstrip(".!? ")


def sentences(t: str) -> list[str]:
    """A text's sentences, each with the space after it (the text's own characters: "".join gives the text back)."""
    t = str(t or "")
    out, at = [], 0
    for m in _SENTENCE.finditer(t):
        if ends_none(t[max(at, m.end() - 24):m.end()], t[m.end():m.end() + 40]):          # ov r1: "Innodata Inc." alone on its cover, of "Innodata Inc. (Nasdaq: INOD) is ..."
            continue
        if m.end() > at:
            out.append(t[at:m.end()])
            at = m.end()
    if at < len(t):
        out.append(t[at:])
    return out


def _once(t: str, seen: set) -> str:
    keep = []
    for x in sentences(t):
        k = sentence_key(x)
        whole = x.rstrip()[-1:] in ".!?"
        if whole and len(k.split()) >= SENTENCE_WORDS:
            if k in seen:
                continue
            seen.add(k)
        keep.append(x)
    return "".join(keep).strip() if keep != sentences(t) else t


def said_once(blocks: list[Block]) -> list[Block]:
    """The blocks with every sentence of our own words said once (the live MARUTI deck's "Arithmetic on today's price, not a forecast."
    twice in a row, and once more on the page before): a how-to-read line's, an excluded note's or a words block's sentence already said
    earlier in the section is left out (a words block left with nothing is dropped). Tables, cards and others' words are not ours to cut
    (gates/reading W4 reads a sentence printed twice on a page)."""
    seen: set = set()
    out = []
    for b in blocks:
        upd = {}
        for f in ("how_to_read", "excluded_note"):
            t = getattr(b, f) or ""
            got = _once(t, seen) if t else t
            if got != t:
                upd[f] = got
        if b.kind == "text":
            rows, changed = [], False
            for r in b.rows:
                sp = []
                for x in r.get("spans") or []:
                    if isinstance(x, dict) and set(x) == {"text"}:
                        got = _once(x["text"], seen)
                        changed |= got != x["text"]
                        if got:
                            sp.append({"text": got + (" " if got != x["text"] and x["text"].endswith(" ") else "")})
                        continue
                    sp.append(x)
                rows.append({**r, "spans": sp})
            if changed:
                if not any(str(x.get("text") or "").strip() for r in rows for x in r.get("spans") or [] if isinstance(x, dict)):
                    continue
                upd["rows"] = rows
        out.append(b.model_copy(update=upd) if upd else b)
    return out


# cfix191 (the live MARUTI deck's pages 2, 15 and 16, half empty): a list of cards fills a page only when it has CARDS_TWO_UP or more, two to
# a row; a shorter list is one card to a row, down the page, and fewer than CARDS_MIN cards lead no page (the section lists them in the
# appendix and the method page says so), as the named holders lead the ownership page only from three (gates/reading W6)
CARDS_TWO_UP = 6
CARDS_MIN = 3


def card_cols(n: int) -> int:
    """How many cards to a row in a list of `n` (two from CARDS_TWO_UP, else one)."""
    return 2 if n >= CARDS_TWO_UP else 1


def on_first_page(sec: DocSection | None, ids: set[str] | None = None) -> bool:
    """gold196: whether a section's blocks (or those of `ids`) are all laid out on its first page, by the paginator's own measure (theme
    gates/layout.laid_out on the section alone), so a section can keep on its page what fits there and send the rest to the appendix."""
    from ....theme_engine.contracts import DocSpec
    from ....theme_engine.gates.layout import laid_out
    if sec is None:
        return False
    want = set(ids) if ids is not None else {b.id for b in sec.blocks if not (b.meta or {}).get("appendix")}
    _p, pg, _r, _a = laid_out(DocSpec(kind="company", theme_id=sec.id, sections=[sec]))
    first = next((p for p in pg.pages if p.section == sec.id and p.kind != "appendix"), None)
    return first is not None and {pl.block for pl in first.placements} >= want


def under_half(block: Block) -> bool:
    """gold196: whether a block alone on a page draws under half of it (gates/reading W6's measure: the height its content needs at the
    page's full width, over the page's content area), so a list of short cards does not lead a page of its own."""
    from ....theme_engine.bridge import any_block
    from ....theme_engine.contracts import to_json
    from ....theme_engine.layout import blocks as LB
    from ....theme_engine.layout.paginate import CONTENT
    from ...gates.reading import HALF
    need = LB.to_layout_block(any_block(to_json(block))).need(CONTENT.w)
    return need * CONTENT.w < HALF * CONTENT.area


def tile(ctx: Ctx, ref: str, label: str, sub=None, series: list | None = None) -> dict | None:
    if not usable(ctx, ref):
        return None
    return {"label": label, "value": cell(ctx, ref), "sub": sub or [], "series": [v for v in (series or []) if v is not None]}


def dated(ctx: Ctx) -> list[dict]:
    """"at the 15 Dec 2026 close": a price's or a multiple's date (S4), the header's cell (the words close around it, so no line ends on
    a joining word once its figure is set aside: N3)."""
    return [{"text": "at the "}, cell(ctx, "header:prices_as_of"), {"text": " close"}] if usable(ctx, "header:prices_as_of") else []


def years_behind(ctx: Ctx, rid: str) -> list[str]:
    """ov r1 (Sun Pharma: "Sales grew +7.5% a year over ten years" over six bars that grew 11.8% a year): the years a growth rate stands on, its base
    year to its last ("sales_cagr_10y": eleven year-ends)."""
    m = re.search(r"_(\d+)y$", rid)
    return ctx.years[-int(m[1]) - 1:] if m else ctx.years


def series(ctx: Ctx, prefix: str, labels: list[str]) -> list[float]:
    return [raw(ctx, f"{prefix}@{y}") for y in labels if usable(ctx, f"{prefix}@{y}")]


DOC_WORDS = {"presentation": "Investor presentation", "investor_presentation": "Investor presentation", "transcript": "Call transcript",
             "annual_report": "Annual report", "results": "Results filing", "filing": "Exchange filing", "page": "Filed statements",
             "description": "The company's description", "kpi_collect": "Investor presentation", "document": "The company's documents",
             "sector_metrics": "Results filing", "business": "The company's documents", "doc": "The company's documents"}


def source_words(src) -> str:
    """A source's kind in words ("Investor presentation"), never its id or URL (printed as a link where one is)."""
    k = str(getattr(src, "kind", "") or "").lower()
    return DOC_WORDS.get(k, "The company's documents")


def top_line(ctx: Ctx, words: str) -> str:
    """web203 (the owner on HDFC Bank's page: its peers' column said "Sales growth, five years"): a lender's or an insurer's top line is its
    revenue, as the deck's lens names it everywhere else (narrative/headlines.revenue_words), never its "sales"; anyone else's words as they are."""
    if not (ctx.lender or ctx.insurer):
        return words
    return words.replace("Sales", "Revenue").replace("sales", "revenue")
