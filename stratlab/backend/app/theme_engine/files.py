"""The theme's downloaded analysis deck and industry guide drawn by the engine itself (polish171, the owner's ask: users download what the
engine graded).

When the dive served is an engine version (the new build or the last good one, best.py's choice), the deck and the guide a user downloads
are the engine's own documents (rm199: the only ones; v1's renderers are gone): the model's DocSpecs (docs/web.all_three, with the companies' stored words and the kept
primer, exactly as the switch's grade builds them), laid out as the gates lay them out (gates/layout.laid_out: bridge.a_spec ->
layout/blocks -> paginate -> compose) and drawn by render/pdf.py or render/pptx.py. So the file is the one that was graded, page for page.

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

from collections.abc import Callable
from typing import Any

RENDER = 1                 # bump when what these files print changes without a stage version moving (the cover line, the issues page)
KINDS = ("analysis", "guide")
ISSUES_TITLE = "Known issues"
ISSUES_HEAD = ["What is being reviewed", "Where"]
MIME = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def renders(r: str, theme: str, m: dict | None, dive: dict | None, env: dict | None = None) -> bool:
    """Whether the dive served is an engine version the files can be drawn from (not "not ready", rm199)."""
    dive = dive or {}
    return bool(dive.get("engine_key")) and dive.get("engine_fallback") not in ("v1", "not_ready") and dive.get("engine_served") not in ("v1", "none")


def key_part(r: str, theme: str, m: dict | None, dive: dict | None, env: dict | None = None) -> tuple:
    """What a deck's or guide's key adds when the engine draws it (theme_routes.deck_file, guide_file): the renderer and the versions of
    the stages its documents are made by (narrative, docspec, layout; the model is in the key already); nothing otherwise."""
    if not renders(r, theme, m, dive, env):
        return ()
    return ("render", "engine", *drawn_by())


def drawn_by() -> tuple[str, str]:
    """The renderer and the versions of the stages a file is drawn by today. Release 232: kept with each file (theme_routes.drawn_file),
    so the sample deck drawn by an earlier release is known to be one (theme_routes.refresh_sample)."""
    from .versions import STAGE_VERSION as V
    return f"f{RENDER}", f"n{V['narrative']}.d{V['docspec']}.l{V['layout']}"


# ---------- the documents ----------
def model_of(dive: dict, profile: dict | None, store) -> Any:
    """The model the served dive was made from (its engine_key), as the viewer is shown it (plan_gate: gated without business updates)."""
    from . import plan_gate
    from .contracts import model_from_json
    raw = store.get_model(dive["engine_key"])
    if raw is None:
        return None
    model = model_from_json(raw)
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


def issue_pages(rows: list[list[str]], count: int, intro: str, start: int, of: int, footer: str, subject: str = "") -> list:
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
        sc = _frame(PagePlan(section="known-issues", title=title, headline=head, kind="appendix"), start + k, of, footer,
                    subject)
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
    """The notice's line on the cover, on the mark's row at the right."""
    from .layout import measure as ms
    from .layout import tokens as tk
    w = min(tk.CONTENT_W * 0.6, ms.width(line, tk.KICKER, True) + 0.05)
    scene.text(tk.PAGE_W - tk.MARGIN - w, COVER_MARK_Y + 0.12, w, line, tk.KICKER, max_lines=1, h=ms.lh(tk.KICKER), bold=True,
               color=tk.C["brand"] if scene.bg == tk.C["dark"] else tk.C["accent"], align="right", role="notice")


# ---------- ui197: the cover, as the v1 decks drew it ----------

COVER_MARK_Y = 0.5
REGION = {"IN": "India", "US": "United States"}
KIND_WORDS = {"company": "COMPANY DEEP DIVE", "analysis": "THEME DEEP DIVE", "guide": "INDUSTRY GUIDE",
              "compare": "COMPANY COMPARISON"}         # feat207cmp (additive): the comparison deck's cover
def deck_document(model, kind: str, about: dict | None, primer: dict | None, prices=None) -> dict:
    """The document a download draws. deck241: the analysis deck with the share prices the server already keeps beside the model (market.py,
    `prices` its reader: the past-year page and the price over the profit); the document as it was graded when none are kept, when the priced
    one has a blocking finding of the gates, or on any error: a price never costs a download."""
    from .gates import run
    for m, spec in _drawable(model, kind, about, primer, prices):
        if m is model:
            return spec
        try:
            bad = [f for f in run.run_docs(m, {kind: spec}).findings if f.severity == "P0"]
            if not bad:
                return spec
            print("theme engine: the priced deck not used:", bad[0].code, bad[0].subject[:80], bad[0].message[:120])
        except Exception as e:
            print("theme engine: the priced deck not made:", type(e).__name__, str(e)[:160])
    return document(model, kind, about, primer)


def _drawable(model, kind: str, about: dict | None, primer: dict | None, prices=None):
    """(the model, its document) a download may be drawn from, the best first: with the kept share prices, then as it was graded."""
    if kind == "analysis":
        try:
            from . import market
            m = market.priced(model, prices or market.read)
            spec = document(m, kind, about, primer) if m is not model else None
        except Exception as e:
            spec = None
            print("theme engine: the priced deck not made:", type(e).__name__, str(e)[:160])
        if spec is not None:
            yield m, spec
    yield model, document(model, kind, about, primer)


def checked_pages(model, kind: str, spec: dict, ki: dict | None, mark: str | None = None) -> tuple[list, list[dict]]:
    """ov252 (one door): the document's pages as they will be drawn, checked (engine_door.drawn), a faulty section left out and said on them, with
    the sections left out; engine_door.Refused when it can't be cleared."""
    from .. import engine_door as D
    from .gates import run
    notice = D.own_notice(ki, kind)
    pages, _spec, left = D.drawn(kind, {kind: spec}, lambda sp, gone: pages_of(sp, D.said(notice, gone, kind), mark),
                                 lambda sp: run.run_docs(model, {kind: sp}, paged=(kind,)).findings)
    return pages, left


def _pages_for(model, kind: str, about: dict | None, primer: dict | None, ki: dict | None, mark: str | None, say) -> list:
    from .. import engine_door as D
    why: Exception | None = None
    for m, spec in _drawable(model, kind, about, primer):
        try:
            pages, left = checked_pages(m, kind, spec, ki, mark)
        except D.Refused as e:
            why = why or e
            continue
        except Exception as e:                  # a price never costs a download
            if m is model:
                raise
            why = why or e
            continue
        if left:
            say(left)
        elif m is model and why is not None:
            say([{"id": "prices", "title": "share prices", "why": str(why)}])
        return pages
    raise why


COVER_TILES = 6


def _plain(v) -> str:
    """The text of a cell, a list of spans or a string."""
    if isinstance(v, dict):
        return str(v.get("text") or "")
    if isinstance(v, list):
        return "".join(_plain(x) for x in v)
    return "" if v is None else str(v)


def cover_facts(spec: dict) -> dict:
    """What the cover prints, all of it the document's own words and figures: the name, the kicker (the listing and the kind of
    document), the description (a company's "What it does", else the cover section's headline), the cover tiles' labels and values, and
    the date the document was made."""
    d = spec or {}
    h = d.get("header") or {}
    kind = str(d.get("kind") or "")
    secs = d.get("sections") or []
    sec = next((x for x in secs if x.get("id") == "cover"), None) or (secs[0] if secs else {})
    sym, region = str(h.get("symbol") or ""), str(h.get("region") or "")
    if kind == "company":
        where = (f"NSE: {sym}" if region == "IN" else sym) if sym else REGION.get(region, region)
    else:
        where = REGION.get(region, region)
    kicker = " · ".join(x for x in (where, KIND_WORDS.get(kind, "")) if x).upper()
    about = ""
    tiles: list[tuple[str, str]] = []
    subs: list[str] = []
    for b in sec.get("blocks") or []:
        if (b.get("kind") == "kpi_tiles" or (b.get("meta") or {}).get("tiles")) and not tiles:
            for t in (b.get("meta") or {}).get("tiles") or []:
                v = _plain(t.get("value")).strip()
                if v and v not in ("–", "-"):
                    tiles.append((str(t.get("label") or ""), v))
                    subs.append(_plain(t.get("sub")).strip())
        if b.get("kind") == "table" and not about:
            for r in b.get("rows") or []:
                if r.get("key") == "about":
                    about = _plain((r.get("cells") or {}).get("text")).strip()
    about = about or _plain(sec.get("headline_spans") or sec.get("headline")).strip()
    built = _plain(h.get("built_at")).strip()
    whose = "the company's own words" if kind == "company" else "the companies' own words"
    foot = f"Prepared {built} with StratLab. " if built else "Prepared with StratLab. "
    # ov r32 (every theme's cover: "Median P/E 22.3x", the page with no source line, and no day said): a market value or a multiple says its closes' day
    priced = _plain(h.get("prices_as_of")).strip()
    foot += f"Prices {'to' if h.get('prices_to') else 'at'} the close of {priced}. " if priced and priced not in ("–", "-") else ""
    foot += f"Reported figures and {whose}. Not investment advice."
    name = str(h.get("name") or sec.get("title") or "")
    if name.isupper() and len(name) > 6:            # a name filed in capitals ("MICROSOFT CORP") in ordinary case, as the pages print it
        from .narrative.text import short_name
        name = short_name(name)
    return {"name": name, "kicker": kicker, "about": about, "tiles": tiles[:COVER_TILES],
            "subs": subs[:COVER_TILES], "foot": foot}


def _sentences(text: str) -> list[str]:
    import re
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹$])", text) if x.strip()]


# deck241: the deck kinds with a drawn cover of their own: document kind ("analysis", "guide", "company", "compare") -> its drawing,
# `fn(spec, facts) -> Scene | None` (`facts`: cover_facts(spec), every word and figure the plain cover prints, which a drawn cover must
# print too). A drawing returns None when the document has no figures for it; the plain cover below is then used, as for a kind without a
# drawing. Two rows are written over any cover by `pages_of` and stay clear: the known-issues line on the mark's row, at the right
# (`cover_line`), and a Free plan's mark on the line over the foot's rule.
COVERS: dict[str, Callable[[dict, dict], Any]] = {}


def register_cover(kind: str, draw_cover: Callable[[dict, dict], Any]) -> Callable[[dict, dict], Any]:
    """The cover drawing of a kind of document (one a kind: a later one takes its place)."""
    COVERS[kind] = draw_cover
    return draw_cover


def _city(spec: dict, facts: dict) -> Any:
    """deck241: the theme deck's and the guide's cover, a building a company (viz/bold.skyline)."""
    from .viz import bold
    return bold.skyline(spec, facts)


register_cover("analysis", _city)
register_cover("guide", _city)


def _company_cover(spec: dict, facts: dict) -> Any:
    from .viz import bold_company
    return bold_company.company_cover(spec, facts)


def _compare_cover(spec: dict, facts: dict) -> Any:
    from .viz import bold_company
    return bold_company.split_cover(spec, facts)


register_cover("company", _company_cover)       # the share price as a range of hills
register_cover("compare", _compare_cover)       # a slanted panel a company


def cover_page(spec: dict) -> Any:
    """The document's cover: its kind's drawing (COVERS), else the plain one, also when the drawing has nothing to draw or fails."""
    draw_cover = COVERS.get(str((spec or {}).get("kind") or ""))
    if draw_cover is not None:
        try:
            sc = draw_cover(spec, cover_facts(spec))
            if sc is not None:
                sc.meta.update({"page_kind": "cover", "section": "cover"})
                return sc
        except Exception as e:                  # a cover never costs a download
            from .. import engine_watch
            h = (spec or {}).get("header") or {}
            kind = str(spec.get("kind") or "")
            engine_watch.crashed({"company": "company", "compare": "comparison"}.get(kind, "theme"), str(h.get("region") or ""),
                                 str(h.get("symbol") or h.get("theme_id") or h.get("name") or ""), str(h.get("name") or ""), e, part="cover (the plain one is used)")
    return plain_cover(spec)


def plain_cover(spec: dict) -> Any:
    """The plain cover (the v1 decks' first slide): dark, the StratLab mark and name, the listing and kind in the mark's green, the name large
    in the serif, the description in whole sentences, a row of figure cards and the line saying what the document is. Unnumbered: the
    pages after it keep the numbers the grade gave them."""
    from .layout import brand
    from .layout import measure as ms
    from .layout import tokens as tk
    from .layout.scene import Scene
    f = cover_facts(spec)
    C = tk.C
    sc = Scene(tk.PAGE_W, tk.PAGE_H, kind="page", id="cover", bg=C["dark"])
    M, W = tk.MARGIN, tk.CONTENT_W
    brand.mark(sc, M, COVER_MARK_Y, 0.62)
    sc.text(M + brand.mark_width(0.62) + 0.12, COVER_MARK_Y + 0.1, 3.0, "StratLab", 19, head=True, color=C["on_dark"], role="brand")
    y = 1.55
    if f["kicker"]:
        sc.text(M, y, W, f["kicker"], 12, max_lines=1, bold=True, color=C["brand"], role="kicker")
        y += ms.lh(12) + tk.S2
    size = next((z for z in (40, 36, 32, 28) if ms.fit_lines(f["name"], z, W - 1.0, 1, head=True)[1]), 28)
    t = sc.text(M, y, W - 1.0, f["name"], size, max_lines=2, head=True, color=C["on_dark"], role="title")
    y += t.need_h() + tk.S4
    tile_h = 1.15 if f["tiles"] else 0.0
    tiles_y = tk.PAGE_H - 0.8 - tk.S4 - tile_h
    room = tiles_y - tk.S5 - y
    aw = min(W * 0.66, 8.6)
    paras = _sentences(f["about"])
    while paras:
        z = ms.fit([" ".join(paras)], aw, room, 14, 12)
        if z is not None:
            sc.text(M, y, aw, " ".join(paras), z, color=C["dark_muted"], role="about")
            break
        paras = paras[:-1]
    n = len(f["tiles"])
    if n:
        gap = tk.S3
        tw = min(2.1, (W - gap * (n - 1)) / n)
        pad = 0.14
        # feat207cmp: every figure of the row at one size, the largest all of them fit (a short figure is never set larger than its neighbours)
        one = min(next((z for z in (24, 22, 20, 18, 16, 14, 12) if ms.width(v, z, head=True) <= tw - 2 * pad), 12) for _l, v in f["tiles"])
        for i, (lab, val) in enumerate(f["tiles"]):
            x = M + i * (tw + gap)
            sc.rect(x, tiles_y, tw, tile_h, C["dark2"], stroke=C["dark_line"], stroke_w=0.75, radius=0.06, role="tile")
            if ms.fit_lines(lab, tk.SMALL, tw - 2 * pad, 2)[1]:      # a label on up to two lines ("Return on capital employed")
                sc.text(x + pad, tiles_y + pad, tw - 2 * pad, lab, tk.SMALL, max_lines=2, color=C["dark_muted"], role="label")
            vz = one
            sc.text(x + pad, tiles_y + tile_h - pad - ms.lh(vz), tw - 2 * pad, val, vz, max_lines=1, head=True, color=C["on_dark"],
                    role="number")
    fy = tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER
    sc.line(M, fy, tk.PAGE_W - M, fy, C["dark_line"], 0.75, role="rule")
    sc.text(M, fy + 0.06, W, f["foot"], tk.SMALL, max_lines=1, color=C["dark_muted"], role="footer")
    sc.meta.update({"page_kind": "cover", "section": "cover"})
    return sc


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
    short = "; ".join(x for x in (f"filings to {fy}" if fy else "", f"closes {'to' if h.get('prices_to') else 'of'} {px}" if px else "") if x)
    room = tk.CONTENT_W - 1.0
    for cand in (f"{mark} · {src}", f"{mark} · {short[:1].upper() + short[1:]}. Not investment advice." if short else "",
                 f"{mark} · Not investment advice."):
        if not cand:
            continue
        if ms.width(cand, tk.SMALL) <= room:
            return cand
    return mark


def pages_of(spec: dict, ki: dict | None = None, mark: str | None = None) -> list:
    """The document's pages as served: ui197, the cover first (unnumbered), then the pages laid out as the gates lay them out (the same
    pages, the same order and numbers), with the known-issues line (on the cover) and page(s) when the version has any, the mark on a Free
    plan's file (on the cover's foot too)."""
    from .bridge import a_spec
    from .gates.layout import body_floor, subject_of
    from .layout import blocks
    from .layout import measure as ms
    from .layout import tokens as tk
    from .layout.paginate import compose, paginate
    sp = a_spec(spec)
    pg = paginate(blocks.to_sections(sp), floor=body_floor(spec))
    footer = footer_of(spec, mark)
    subject = subject_of(spec)
    cover = cover_page(spec)
    if mark:
        cover.text(tk.MARGIN, tk.PAGE_H - tk.MARGIN / 2 - tk.FOOTER - ms.lh(tk.SMALL) - tk.S1, tk.CONTENT_W, mark, tk.SMALL, max_lines=1,
                   color=tk.C["dark_muted"], role="footer")
    items = (ki or {}).get("items") or []
    if not items:
        return [cover] + compose(pg, footer, subject=subject)
    count = int(ki.get("count") or len(items))
    intro = str(ki.get("intro") or "")
    # the pages are drawn once to find where each name is printed (their text does not depend on the page count), then numbered
    body = compose(pg, footer, subject=subject)
    rows = issue_rows(body, ki)
    intro_h = (len(ms.wrap(intro, tk.BODY, tk.CONTENT_W)) * ms.lh(tk.BODY) + tk.S3) if intro else 0.0
    extra = len(_issue_chunks(rows, intro_h))
    body = compose(pg, footer, extra=extra, subject=subject)
    of = len(body) + extra
    cover_line(cover, str(ki.get("line") or f"Under review: {count} known issue{'s' if count != 1 else ''}, listed on the last page"))
    return [cover] + body + issue_pages(rows, count, intro, len(body) + 1, of, footer, subject)


def draw(pages: list, fmt: str, title: str) -> bytes:
    from .render import pdf, pptx
    return pdf.render(pages, title=title) if fmt == "pdf" else pptx.render(pages)


def title_of(kind: str, sector: str) -> str:
    return f"{sector}: theme deep dive" if kind == "analysis" else f"{sector}: how the industry works"


def _failed(r: str, theme: str, m: dict | None, e: BaseException, part: str) -> None:
    from .. import engine_watch
    from . import serve
    engine_watch.crashed("theme", r, serve.theme_id(theme, m), (m or {}).get("_library") or theme, e, part=part)


def workbook_for(r: str, theme: str, m: dict, dive: dict, profile: dict | None, made, store=None) -> bytes | None:
    """wb211: the served dive's model as an Excel workbook (docs/workbook.py): the model its deck and page are drawn from, as the viewer's
    plan is shown it, with the same known-issues notice; None (no engine version, no model kept, any error: "not ready") as `file_for`."""
    if not (dive or {}).get("engine_key"):
        return None
    try:
        from .docs import workbook
        from .store import Store
        model = model_of(dive, profile, store if store is not None else Store())
        if model is None:
            return None
        from .. import engine_door as D
        body = workbook.to_bytes(model, made, D.own_notice(dive.get("known_issues"), "workbook"))
        if bad := D.workbook(body, *_holds(model)):                  # ov252: read back from the finished file
            D.tell("theme", r, model.header.theme_id, model.header.name, bad, "workbook")
            return None
        return D.checked(body)
    except Exception as e:                      # the download never breaks: the route answers "not ready" (rm199)
        _failed(r, theme, m, e, "workbook")
        return None


def look(model, about: dict, name: str, made) -> tuple[dict[str, list[dict]], list]:
    """ov252 (the nightly check, app/engine_nightly.py): the theme's two documents and its workbook made as a download makes them and thrown away:
    ({kind: the pages left out}, what fails)."""
    from .. import engine_door as D
    from .docs import workbook
    left: dict[str, list[dict]] = {}
    bad: list = []
    for kind in KINDS:
        try:
            pages, left[kind] = checked_pages(model, kind, document(model, kind, about, None), None)
            draw(pages, "pdf", name)
        except D.Refused as e:
            bad += e.findings
        pages = None
    return left, bad + D.workbook(workbook.to_bytes(model, made), *_holds(model))


def _holds(model) -> tuple[list[tuple[str, float]], list[str]]:
    """What a theme's workbook must hold of its model: the theme's totals and count, and every company counted."""
    from .narrative.text import short_name
    out = [(i, a.value) for i in ("theme:revenue:sum", "theme:cap:sum") if (a := model.aggregates.get(i)) is not None and a.value is not None]
    return out, [short_name(model.companies[s].company.name) for x in model.layers for s in x.members if model.companies[s].company.name]


def _older_good(store, r: str, tid: str, key: str, words, profile: dict | None) -> Any:
    """The last good build's model, when it is another one and passes today's checks (best.good_candidate grades it again); else None."""
    from . import best, plan_gate
    cand, model = best.good_candidate(store, r, tid, key, words)
    return plan_gate.for_viewer(model, plan_gate.allowed(profile), store) if model is not None and cand and not best.p0(cand) else None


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
        from .. import engine_door as D
        from .. import engine_watch
        readers = readers if readers is not None else serve._readers(r, theme)
        sector = (m or {}).get("sector") or theme
        tid, name = serve.theme_id(theme, m), (m or {}).get("_library") or theme
        mark = None
        if marked:
            from ..deckkit import mark as deck
            mark = f"{deck.MADE_WITH} · {deck.theme_address(r, sector)}"

        def pages_from(model, ki):
            about, kept_primer = serve.words_for(r, theme, m, model, readers)
            gone: list = []
            got = _pages_for(model, kind, about, primer if primer is not None else kept_primer, ki, mark, gone.extend)
            if gone:
                from .contracts import Finding
                D.tell("theme", r, tid, name, [Finding(code="Z0", severity="P0", subject=f"{kind}:{x['id']}", message=f"“{x['title']}”: {x['why']}"[:300])
                                               for x in gone], kind, left=True)
            else:
                engine_watch.passed("theme", r, tid, part=f"{kind}, a page left out")
            return got
        try:
            pages = pages_from(model, dive.get("known_issues"))
            engine_watch.passed("theme", r, tid, part=kind)
        except D.Refused as e:                  # ov252: an older version only when it passes today's check; else none
            D.tell("theme", r, tid, name, e.findings, kind)
            older = _older_good(store, r, tid, dive["engine_key"], lambda x: serve.words_for(r, theme, m, x, readers), profile)
            if older is None:
                return None
            pages = pages_from(older, None)
        return D.checked(draw(pages, fmt, title_of(kind, sector)))
    except Exception as e:                      # the download never breaks: the route answers "not ready" (rm199)
        _failed(r, theme, m, e, kind)
        return None
