"""The theme's downloaded analysis deck and industry guide drawn by the engine itself (polish171, the owner's ask: users download what the
engine graded).

Under mode "v2", when the dive served is an engine version (the new build or the last good one, best.py's choice), the deck and the guide a
user downloads are the engine's own documents: the model's DocSpecs (docs/web.all_three, with the companies' stored words and the kept
primer, exactly as the switch's grade builds them), laid out as the gates lay them out (gates/layout.laid_out: bridge.a_spec ->
layout/blocks -> paginate -> compose) and drawn by render/pdf.py or render/pptx.py. So the file is the one that was graded, page for page.
Under v1, shadow and v2data nothing here runs: v1's renderers (deck.py, guide_deck.py) draw the files exactly as before.

- The known-issues notice of the version served (known_issues.py, "known_issues" on the dive) is on the file as on v1's: a line on the
  first page, "Under review: N known issues, listed on the last page", and the last page(s), "Known issues", each item with where it is,
  now with the file's own page numbers (a finding on a page of the document says that page; a company or a part named is looked up in the
  file's pages).
- A Free plan's file (`marked`) says "Made with StratLab · stratlab.studio" and the theme's public link on every page's foot.
- Files are made on demand, as v1's are, and kept only where theme_routes keeps v1's (DECK_CACHE, bounded, and the shared store); their key
  carries `key_part` (the renderer and the versions of the stages the documents are made by), so a file of one version or renderer is
  never served for another.
- Never raises: on any error `file_for` returns None and the route answers "not ready" (rm199: never v1's file)."""
from __future__ import annotations

from typing import Any

RENDER = 1                 # bump when what these files print changes without a stage version moving (the cover line, the issues page)
KINDS = ("analysis", "guide")
ISSUES_TITLE = "Known issues"
ISSUES_HEAD = ["What is being reviewed", "Where"]
MIME = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def renders(r: str, theme: str, m: dict | None, dive: dict | None, env: dict | None = None) -> bool:
    """Whether the theme's files are the engine's own: mode v2 and an engine version served (not v1's dive, nor its fallback)."""
    dive = dive or {}
    if not dive.get("engine_key") or dive.get("engine_fallback") in ("v1", "not_ready") or dive.get("engine_served") in ("v1", "none"):
        return False
    from . import serve
    return serve.served_mode(r, serve.theme_id(theme, m), env) == "v2"


def key_part(r: str, theme: str, m: dict | None, dive: dict | None, env: dict | None = None) -> tuple:
    """What a deck's or guide's key adds when the engine draws it (theme_routes.deck_file, guide_file): the renderer and the versions of
    the stages its documents are made by (narrative, docspec, layout; the model is in the key already); nothing otherwise."""
    if not renders(r, theme, m, dive, env):
        return ()
    from .versions import STAGE_VERSION as V
    return ("render", "engine", f"f{RENDER}", f"n{V['narrative']}.d{V['docspec']}.l{V['layout']}")


# ---------- the documents ----------
def model_of(dive: dict, profile: dict | None, store) -> Any:
    """The model the served dive was made from (its engine_key), as the viewer is shown it (plan_gate: gated without business updates)."""
    from . import plan_gate
    from .contracts import ThemeModel
    raw = store.get_model(dive["engine_key"])
    if raw is None:
        return None
    model = ThemeModel.model_validate(raw)
    return plan_gate.for_viewer(model, plan_gate.allowed(profile), store)


def document(model, kind: str, about: dict | None, primer: dict | None) -> dict:
    """The model's DocSpec of `kind` as JSON, built exactly as the switch's grade builds it (serve_web.doc_builders)."""
    from . import serve_web
    return serve_web._json(serve_web.doc_builders(about, primer)[kind](model))


def page_text(scene) -> str:
    """Every word printed on a page, in drawing order (a name wrapped over two lines of one text reads whole)."""
    from .layout.scene import Text
    return " ".join(" ".join(it.lines) for it, *_ in scene.walk() if isinstance(it, Text))


def _pages_said(pages: list[int]) -> str:
    ps = [str(p) for p in sorted(set(pages))]
    if len(ps) == 1:
        return f"page {ps[0]}"
    if len(ps) > 4:
        return f"pages {', '.join(ps[:4])} and {len(ps) - 4} more"
    return f"pages {', '.join(ps[:-1])} and {ps[-1]}"


def issue_rows(pages: list, ki: dict) -> list[list[str]]:
    """The last page's rows, [what, where]: an item naming a company or a part (and saying no page of its own) says the pages of this
    file that print it, as v1's deck does (deck.issue_rows)."""
    from .narrative.text import short_name
    texts = [page_text(p) for p in pages]
    rows = []
    for it in ki.get("items") or []:
        where = str(it.get("where") or "Throughout")
        if not it.get("pages") and not it.get("doc_pages") and it.get("find"):
            # a company is printed by its short name ("3B Blackbio DX" for "3B Blackbio DX Ltd", narrative/text.short_name)
            names = {str(nm) for nm in it["find"] if nm} | {short_name(str(nm)) for nm in it["find"] if nm}
            found = [i + 1 for i, t in enumerate(texts) if any(nm and nm in t for nm in names)]
            if found:
                where = f"{where}: {_pages_said(found)}"
        rows.append([str(it.get("what") or ""), where])
    if ki.get("more"):
        n = int(ki["more"])
        rows.append([f"{n} further point{'s' if n != 1 else ''} of the kinds above, being reviewed too.", "Throughout"])
    return rows


def _issue_chunks(rows: list[list[str]], intro_h: float) -> list[list[list[str]]]:
    """The rows split over as few pages as hold them whole."""
    from .layout import tokens as tk
    from .layout.table import TableSpec, measure_table
    t = TableSpec(ISSUES_HEAD, rows, [False, False], name_col=len(ISSUES_HEAD))
    lay = measure_table(t, tk.CONTENT_W)
    room = tk.CONTENT_H - intro_h - lay.head_h
    chunks, cur, used = [], [], 0.0
    for row, h in zip(rows, lay.row_h):
        if cur and used + h > room:
            chunks.append(cur)
            cur, used = [], 0.0
        cur.append(row)
        used += h
    if cur:
        chunks.append(cur)
    return chunks or [[]]


def issue_pages(rows: list[list[str]], count: int, intro: str, start: int, of: int, footer: str) -> list:
    """The "Known issues" page(s) as scenes in the documents' own frame, numbered from `start` of `of`."""
    from .layout import measure as ms
    from .layout import tokens as tk
    from .layout.paginate import PagePlan, _frame
    from .layout.table import TableSpec, table_scene
    intro_h = (len(ms.wrap(intro, tk.BODY, tk.CONTENT_W)) * ms.lh(tk.BODY) + tk.S3) if intro else 0.0
    chunks = _issue_chunks(rows, intro_h)
    out = []
    head = f"{count} point{'s' if count != 1 else ''} in this version our checks flagged, in plain words, with where each is"
    for k, chunk in enumerate(chunks):
        title = ISSUES_TITLE + (f" ({k + 1} of {len(chunks)})" if len(chunks) > 1 else "")
        sc = _frame(PagePlan(section="known-issues", title=title, headline=head, kind="appendix"), start + k, of, footer)
        y = tk.CONTENT_Y
        if intro:
            sc.text(tk.CONTENT_X, y, tk.CONTENT_W, intro, tk.BODY, color=tk.C["ink2"], role="prose")
            y += intro_h
        if chunk:
            sc.place(tk.CONTENT_X, y, table_scene(TableSpec(ISSUES_HEAD, chunk, [False, False], name_col=len(ISSUES_HEAD)), tk.CONTENT_W,
                                                  "known-issues"))
        sc.meta.update({"page_kind": "known_issues", "section": "known-issues"})
        out.append(sc)
    return out


def cover_line(scene, line: str) -> None:
    """The notice's line on the first page, on the kicker's row at the right, in the accent."""
    from .layout import measure as ms
    from .layout import tokens as tk
    from .layout.paginate import KICKER_Y
    w = min(tk.CONTENT_W * 0.6, ms.width(line, tk.KICKER, True) + 0.05)
    scene.text(tk.PAGE_W - tk.MARGIN - w, KICKER_Y, w, line, tk.KICKER, max_lines=1, h=ms.lh(tk.KICKER), bold=True, color=tk.C["accent"],
               align="right", role="notice")


def footer_of(spec: dict, mark: str | None) -> str:
    """The pages' source line (gates/layout.source_line); a Free plan's file leads it with the mark, keeping the period when the line
    holds both, else the mark and "Not investment advice."."""
    from .gates.layout import source_line
    from .layout import measure as ms
    from .layout import tokens as tk
    src = source_line(spec)
    if not mark:
        return src
    h = (spec or {}).get("header") or {}

    def txt(k):
        c = h.get(k)
        return str(c.get("text") or "") if isinstance(c, dict) else ""
    fy, px = txt("figures_as_of"), txt("prices_as_of")
    short = "; ".join(x for x in (f"filings to {fy}" if fy else "", f"closes of {px}" if px else "") if x)
    room = tk.CONTENT_W - 1.0
    for cand in (f"{mark} · {src}", f"{mark} · {short[:1].upper() + short[1:]}. Not investment advice." if short else "",
                 f"{mark} · Not investment advice."):
        if not cand:
            continue
        if ms.width(cand, tk.SMALL) <= room:
            return cand
    return mark


def pages_of(spec: dict, ki: dict | None = None, mark: str | None = None) -> list:
    """The document's pages as served: laid out as the gates lay it out (the same pages, the same order), with the known-issues line and
    page(s) when the version has any, the mark on a Free plan's file."""
    from .bridge import a_spec
    from .layout import blocks
    from .layout import measure as ms
    from .layout import tokens as tk
    from .layout.paginate import compose, paginate
    sp = a_spec(spec)
    pg = paginate(blocks.to_sections(sp))
    footer = footer_of(spec, mark)
    items = (ki or {}).get("items") or []
    if not items:
        return compose(pg, footer)
    count = int(ki.get("count") or len(items))
    intro = str(ki.get("intro") or "")
    # the pages are drawn once to find where each name is printed (their text does not depend on the page count), then numbered
    body = compose(pg, footer)
    rows = issue_rows(body, ki)
    intro_h = (len(ms.wrap(intro, tk.BODY, tk.CONTENT_W)) * ms.lh(tk.BODY) + tk.S3) if intro else 0.0
    extra = len(_issue_chunks(rows, intro_h))
    body = compose(pg, footer, extra=extra)
    of = len(body) + extra
    cover_line(body[0], str(ki.get("line") or f"Under review: {count} known issue{'s' if count != 1 else ''}, listed on the last page"))
    return body + issue_pages(rows, count, intro, len(body) + 1, of, footer)


def draw(pages: list, fmt: str, title: str) -> bytes:
    from .render import pdf, pptx
    return pdf.render(pages, title=title) if fmt == "pdf" else pptx.render(pages)


def title_of(kind: str, sector: str) -> str:
    return f"{sector}: theme deep dive" if kind == "analysis" else f"{sector}: how the industry works"


def file_for(kind: str, fmt: str, r: str, theme: str, m: dict, dive: dict, profile: dict | None, marked: bool = False,
             primer: dict | None = None, store=None, readers=None) -> bytes | None:
    """The engine's file of `kind` ("analysis" | "guide") in `fmt` ("pdf" | "pptx") for the served dive, or None (not an engine version,
    no model kept, or any error: the route then answers "not ready", rm199)."""
    if kind not in KINDS or fmt not in MIME or not (dive or {}).get("engine_key"):
        return None
    try:
        from . import serve
        from .store import Store
        store = store if store is not None else Store()
        model = model_of(dive, profile, store)
        if model is None:
            return None
        about, kept_primer = serve.words_for(r, theme, m, model, readers if readers is not None else serve._readers(r, theme))
        spec = document(model, kind, about, primer if primer is not None else kept_primer)
        sector = (m or {}).get("sector") or theme
        mark = None
        if marked:
            from ..deckkit import mark as deck
            mark = f"{deck.MADE_WITH} · {deck.theme_address(r, sector)}"
        return draw(pages_of(spec, dive.get("known_issues"), mark), fmt, title_of(kind, sector))
    except Exception as e:                      # the download never breaks: the route answers "not ready" (rm199)
        print("theme engine: file not drawn:", type(e).__name__, str(e)[:160])
        return None
