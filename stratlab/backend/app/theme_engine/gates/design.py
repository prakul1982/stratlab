"""H: the design checks (design round 1, the owner's "no issues" acceptance, design brief): what makes a deck look unfinished or weak even when
every figure is right. Each is a finding, so the whole gate grades it and the golden whole-gate test enforces it.

On a document's laid-out pages (`pages`: the analysis deck and the guide, as gates/layout lays them out):
- D1 (P1) a page under 60% full (the brief: "none under about 60% full"; L4 keeps its own 45% floor);
- D2 (P1) a "continued" page: a page a section could not fit on one and that has no finding of its own (or a title saying "continued");
- D3 (P1) the same kind of chart leading two pages in a row ("no two plain bar charts in a row"); round 2: word cards too (icons, lanes,
  nodes), so the guide is covered as the deck is;
- D4 (P1) a deck's body (its pages before the appendix) outside its range: the analysis deck 22-30 pages, the guide at most 22 (guide201:
  15 before the beginner's explainer's eight pages: what it makes, how, its types, where each rupee goes, why, the words, the questions), and with
  its primer's pages (how each part earns) at least 12 (round 2: the appendix keeps every company, owner decision 10, and is not counted);
On the documents themselves (`docs`: DocSpecs or their JSON):
- D5 (P1) a page title that states no finding: a section's headline with no figure, company, part or primer statement in it (the
  appendix aside): a label ("Ownership") or a template's words alone;
- D6 (P1) a weak company line printed: a person's biography, a name or a list, boilerplate, cut text: one that does not prove itself (app/one_sentence);
- D7 (P1) an empty section: no picture and no table, or the page of a part with no company counted;
- D8 (P1, round 3) a title that generalises from a subset: it cites a figure of under two thirds of the companies without saying whose,
  or says "all the companies" over a figure some lack;
- D9 (P1, round 3) a thin-coverage page: a segment mix from fewer than three companies or under half the revenue, who sells what from
  fewer than three companies or with a column not named; round 4: who sells what with fewer than three companies' own segment split (read
  only from their parts, it restates them) or fewer than two segments; and (on the pages) its columns drawn as numbers;
- D10 (P1, round 4: "Birla" for Birla Corporation) a company's printed name that does not name it unambiguously: a bare single word left
  after dropping "Corporation" / "Corp" / "Company", another company's printed name, or a legal form left on (narrative/text.name_problem);
  a profile page's kicker is its printed name too;
- D11 (P1, round 4) a treemap tile with no name of its own in it (numbered with a key, or blank): the smallest are folded into "Other (n)"
  and named in a line under the map instead.
- D12 (P1, vet round 2) two titles of one document that state the same finding (the same two or more model figures cited).
- D13 (P1, polish171: live hospitals "bed occupancy median 68.0%" from 1 of 50 companies) a median printed that fewer than MEDIAN_MIN_N
  companies make: the house rule is that a median needs three; under that the companies' own figures are shown, or "too few to compare".
polish171, the classes of problem read on the live hospital and private-bank decks:
- D14 (P1) a price date that is not the data's: the theme's price date (header, every page's source line) other than the latest close a
  quorum of its companies share (model/build.prices_as_of), or a title naming a company "at the close of" a date that is not its own;
- D15 (P1) a figure under check printed as its out-of-range number ("−10,880.0%") rather than n.m. (docs/refs.out_of_range);
- D16 (P1) a table column with no figure in it ("–" or n.a. on every row);
- D17 (P1, on the pages) a caption that says what is not drawn: the cover tiles' "line under a margin" with no line drawn;
- D18 (P1, on the pages) a chart with ranges (whiskers) and no labelled value axis;
- D19 (P1) a lender's page charting its cash from operations (it swings with deposits and loans: its own measures are drawn instead);
- D20 (P1, on the pages) the seasons drawn on a page beside another picture or a table (a table on a page supports its finding).
guide201, the guide's explainer (owner, 19 Dec):
- D21 (P2) an icon key the library does not draw (viz/icons: drawn as a neutral dot), counted a key;
- D22 (P1) how each part earns told with steps that would fit any business, or the same steps given to two parts;
- D23 (P2) the words to know with fewer than ten words (guide_primer.GLOSSARY_MIN).
- D24 (P1, depth210: a deck graded A 100 over an industry page of "not disclosed") an industry page without the industry's figures: a sector
  lens page with a median (of three companies or more) for under half of the family's measures it lists. Listed once a document."""
from __future__ import annotations

import re
from typing import Any

from ..contracts import Finding

MIN_FILL = 0.60
MAX_PAGES = {"analysis": 32, "guide": 24}          # guide201: 24 (the explainer's pages)          # (round 1; kept for reference)
BODY_PAGES = {"analysis": (22, 30), "guide": (12, 22)}   # round 2 (the coordinator): body pages only; the appendix keeps every company
BODY_PAGES["company"] = (16, 26)    # cdeck0 (company plan 3.2 and section 4, additive): a company deck's body; its appendix keeps every statement
# deck241 (the owner's approved decks): one picture a part and one a company, page after page, so that the parts are read against one another
SERIES_LEADS = frozenset({"part share", "price profit"})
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
        if any(g.meta.get("heads") == "key" for g in _scenes(sc)):
            out.append(_f("D9", subj, "who sells what with its columns numbered, not named"))
        for g in _scenes(sc):
            if g.kind == "treemap" and (why := treemap_unlabelled(g)):
                out.append(_f("D11", subj, why))
        scs = list(_scenes(sc))
        for g in scs:
            if g.kind == "kpi_tiles" and "line under" in (g.how_to_read or "") and not _drawn(g, "spark"):
                out.append(_f("D17", subj, "the tiles' caption speaks of a line no tile draws"))
            if _drawn(g, "range") and not _drawn(g, "tick"):
                out.append(_f("D18", subj, f"{g.id or g.kind}: ranges drawn with no labelled value axis"))
        if any(g.kind in ("seasonality", "year_dial") for g in scs) and any(g.kind in ("table", "share_bars", "layer_bars", "scatter", "treemap",
                                                                            "segment_mix", "matrix", "valuation_dots") for g in scs):
            out.append(_f("D20", subj, "the seasons share their page with another finding's picture or table"))
        lead = None
        if plan.kind == "section" and plan.placements:
            b = pg.blocks.get(plan.placements[0].block)
            if b is not None and b.kind in ("visual", "tiles"):
                lead = _visual_kind(b)
        if lead and lead == prev and lead not in SERIES_LEADS:
            out.append(_f("D3", subj, f"leads with a {lead}, as the page before it does"))
        prev = lead if plan.kind == "section" else None
    lo, hi = BODY_PAGES.get(kind, (0, 0))
    body = sum(1 for p in pg.pages if p.kind != "appendix")
    if hi and body > hi:
        out.append(_f("D4", kind, f"{body} body pages, more than {hi}"))
    primer = any(sid == "earns" for p in pg.pages for sid in (p.sections or [p.section]))
    if lo and body < lo and (kind in ("analysis", "company") or primer):
        out.append(_f("D4", kind, f"{body} body pages, fewer than {lo}"))
    return out


def _drawn(g, role: str) -> bool:
    """Whether a scene draws an item of `role` (a text with words, or any other primitive)."""
    for it in getattr(g, "items", []) or []:
        if getattr(it, "role", "") != role:
            continue
        lines = getattr(it, "lines", None)
        if lines is None or any(str(x).strip() for x in lines):
            return True
    return False


def treemap_unlabelled(g) -> str:
    """D11 (round 4): a treemap tile drawn with no name of its own inside it (a number and a key, or nothing)."""
    from ..layout.scene import Rect, Text
    if g.meta.get("key"):
        return f"a treemap with {len(g.meta['key'])} tiles numbered and named in a key"
    tiles = [it.box() for it in g.items if isinstance(it, Rect) and it.role in ("highlight", "cell")]
    names = [it for it in g.items if isinstance(it, Text) and it.role == "label" and any(ln.strip() for ln in it.lines)]
    bare = [b for b in tiles if not any(b.contains(t.ink(), 0.02) and re.search(r"[A-Za-z]", " ".join(t.lines)) for t in names)]
    return f"a treemap with {len(bare)} of {len(tiles)} tiles carrying no name" if bare else ""


def _scenes(sc):
    """Every scene drawn on a page (its blocks' scenes, nested in groups)."""
    for it in getattr(sc, "items", []) or []:
        inner = getattr(it, "scene", None)
        if inner is not None:
            yield inner
            yield from _scenes(inner)


def _visual_kind(b) -> str:
    """What kind of picture a layout block draws (its visual's name; the bar charts as one kind): the paginator's own reading (tel183: it
    picks another lead by the same rule, layout/paginate.lead_kind)."""
    from ..layout.paginate import lead_kind
    return lead_kind(b) or ""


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


SCOPE_MIN = 2 / 3           # design round 3: a title citing a figure of fewer than this share of the companies it could cover says whose
SCOPE_SAYS = re.compile(r"that (?:disclose|report|file)|with (?:the|a|that|those) (?:figure|figures|split|segment)|with a segment split|"
                        r"every year|the same companies|with all three|that discloses|of the companies that|with three years|maps onto a segment", re.I)
ALL_SAYS = re.compile(r"\ball (?:the )?companies\b|\ball of (?:them|the companies)\b", re.I)
MIX_KINDS = ("segment_mix", "treemap")


def _partial(model, ref: str):
    """The aggregate a ref cites when it covers only part of the companies it could ((n, of) with n < of), else None."""
    if not isinstance(ref, str) or "#" in ref or ref.startswith(("co:", "header:", "model:", "claim")):
        return None
    a = (model.aggregates or {}).get(ref.split("@")[0])
    if a is None or a.method in ("count", "share") or not a.of:
        return None
    return (a.n, a.of) if a.n < a.of else None


def scope_findings(model, subj: str, spans: list) -> list[Finding]:
    """D8 (design round 3): a title must describe the companies its figures cover: one citing a figure of under two thirds of the
    companies it could cover says whose ("that disclose it", "with a segment split", "3 of 27 companies"), and none says "all the
    companies" over a figure some of them lack."""
    spans = [x for x in spans or [] if isinstance(x, dict)]
    text = "".join(str(x.get("text") or "") for x in spans)
    part = [(x.get("ref"), _partial(model, x.get("ref"))) for x in spans]
    part = [(r, p) for r, p in part if p]
    if not part:
        return []
    out = []
    scoped = bool(SCOPE_SAYS.search(text)) or any(str(x.get("ref") or "").endswith(("#n", "#of")) for x in spans)
    thin = [(r, p) for r, p in part if p[0] < p[1] * SCOPE_MIN]
    if thin and not scoped:
        r, (n, of) = thin[0]
        out.append(_f("D8", subj, f"the title generalises from {n} of {of} companies ({r}) without saying whose: '{text[:90]}'"))
    if ALL_SAYS.search(text):
        r, (n, of) = part[0]
        out.append(_f("D8", subj, f"the title says all the companies over a figure {n} of {of} have ({r}): '{text[:90]}'"))
    return out


HALF_MEASURES = 0.5
MEASURES_MIN = 4


def lens_figures(model) -> tuple[int, int]:
    """D24: (measures with a figure, measures listed) of the theme's sector lens page: its family's core measures (the ones the page shows); a
    figure is a median of MEDIAN_MIN_N companies or more (under that the page prints "few")."""
    lens = getattr(model, "lens", None)
    rows = [k for k in ((getattr(lens, "kpi_status", None) or {}).get(getattr(lens, "family", "")) or []) if k.get("core", True)]

    def has(k) -> bool:
        a = (getattr(model, "aggregates", None) or {}).get(str(k.get("ref") or "").split("@")[0])
        return k.get("status") == "populated" and (a is None or (a.n or 0) >= MEDIAN_MIN_N)
    return sum(1 for k in rows if has(k)), len(rows)


def lens_findings(model, subj: str, s: dict) -> list[Finding]:
    """D24 on a document's sector lens section."""
    if s.get("kind") != "sector_lens":
        return []
    n, of = lens_figures(model)
    if of < MEASURES_MIN or n >= of * HALF_MEASURES:
        return []
    return [_f("D24", subj, f"the industry page has a figure for {n} of the {of} measures it lists: under half of them")]


def coverage_findings(model, subj: str, blocks: list) -> list[Finding]:
    """D9 (design round 3): a segment mix is drawn only from at least three companies with a split and half the theme's revenue; who
    sells what from at least three companies, its columns named."""
    from ..docs.sections.lens import MATRIX_MIN_COLS, MATRIX_MIN_ROWS, MIX_MIN_COMPANIES, MIX_MIN_REVENUE
    out = []
    for b in blocks:
        k = b.get("kind")
        meta = b.get("meta") or {}
        if k in MIX_KINDS and meta.get("family"):
            a = (model.aggregates or {}).get(f"family:{meta['family']}:seg:revenue:sum")
            tot = (model.aggregates or {}).get("theme:revenue:sum")
            share = (a.value / tot.value) if a is not None and a.value and tot is not None and tot.value else 0.0
            if a is None or a.n < MIX_MIN_COMPANIES or share < MIX_MIN_REVENUE:
                out.append(_f("D9", f"{subj}.{b.get('id')}", f"a segment mix from {a.n if a else 0} companies and {share:.0%} of the revenue"))
        if k == "matrix":
            rows, cols = meta.get("rows") or [], meta.get("cols") or []
            own = [r for r in rows if any(isinstance(v, dict) and v.get("basis") == "segment" for v in (r.get("marks") or {}).values())]
            if len(rows) < MATRIX_MIN_ROWS:
                out.append(_f("D9", f"{subj}.{b.get('id')}", f"who sells what from {len(rows)} companies"))
            elif len(own) < MATRIX_MIN_ROWS:          # round 4: read only from the parts, it restates them
                out.append(_f("D9", f"{subj}.{b.get('id')}", f"who sells what with {len(own)} companies' own segment split"))
            if len(cols) < MATRIX_MIN_COLS:
                out.append(_f("D9", f"{subj}.{b.get('id')}", f"who sells what with {len(cols)} segment column"))
            if any(not str((c or {}).get("name") or "").strip() or str((c or {}).get("name")).strip().isdigit() for c in cols):
                out.append(_f("D9", f"{subj}.{b.get('id')}", "who sells what with a column not named"))
    return out


def _names(x, out: list):
    if isinstance(x, dict):
        if x.get("name") and isinstance(x.get("text"), str) and isinstance(x.get("name"), str):
            out.append((x["name"], x["text"]))
        for v in x.values():
            _names(v, out)
    elif isinstance(x, list):
        for v in x:
            _names(v, out)


def name_findings(model, subj: str, section: dict, seen: set) -> list[Finding]:
    """D10 (round 4): every company name printed in a section (a span or cell naming it, a profile's kicker) names it unambiguously."""
    from ..narrative.text import name_problem
    others = {s: mc.company.name or s for s, mc in model.companies.items()}
    got: list = []
    _names(section, got)
    if section.get("kind") == "profile":
        got.append((str(section.get("id") or "").split(":", 1)[-1], section.get("title") or ""))
    out = []
    for sym, text in got:
        mc = model.companies.get(sym)
        if mc is None or (sym, text) in seen:
            continue
        seen.add((sym, text))
        why = name_problem(mc.company.name or sym, text, others)
        if why:
            out.append(_f("D10", f"{subj}:{sym}", f"a company's printed name is ambiguous ({why})"))
    return out


def finding_key(spans: list) -> frozenset:
    """vet round 2 (D12): what a title states, as the model figures it cites (counts and the header's dates aside): two titles citing the
    same figures state the same finding, however they are worded."""
    refs_ = set()
    for x in spans or []:
        r = x.get("ref") if isinstance(x, dict) else None
        if isinstance(r, str) and r and "#" not in r and not r.startswith(("header:", "model:", "claim")) and not r.endswith(":count"):
            refs_.add(r.split("@")[0])
    return frozenset(refs_)


def repeat_findings(kind: str, spec) -> list[Finding]:
    """D12 (vet round 2): no two titles of one document state the same finding (live IT services: "The parts side by side" and "How the
    parts earn" both titled with the same part's 49.6% median EBITDA margin against 14.9%). Each section's title and each page-opening
    block's title are read; a title citing a single figure is not compared (one figure is a fact many pages may lead with)."""
    out, seen = [], {}
    for s in _sections(spec):
        titles = [(s.get("id") or "", s.get("headline_spans") or [])]
        titles += [(f"{s.get('id')}.{b.get('id')}", (b.get("meta") or {}).get("headline_spans") or []) for b in s.get("blocks") or []
                   if (b.get("meta") or {}).get("headline_spans")]
        for where, spans in titles:
            k = finding_key(spans)
            if len(k) < 2:
                continue
            if k in seen and seen[k] != where.split(".")[0]:
                out.append(_f("D12", f"{kind}:{where}", f"the title states the same finding as {kind}:{seen[k]}: "
                                                           f"'{''.join(str(x.get('text') or '') for x in spans)[:90]}'"))
            seen.setdefault(k, where.split(".")[0])
    return out


MEDIAN_MIN_N = 3          # polish171: the house rule: a median of fewer companies is never printed


def _refs_printed(x, where: str = ""):
    """(where, ref, text) of every printed cell under `x` (a section's spans, a block's rows or meta)."""
    if isinstance(x, dict):
        if isinstance(x.get("ref"), str) and isinstance(x.get("text"), str):
            yield where, x["ref"], x["text"]
        for k, v in x.items():
            if isinstance(v, (dict, list)):
                yield from _refs_printed(v, f"{where}.{k}" if where else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _refs_printed(v, f"{where}[{i}]")


def thin_medians(model, kind: str, spec: Any) -> list[Finding]:
    """D13: each median printed (a cell naming a median aggregate; its counts "#n", "#of" aside) that fewer than MEDIAN_MIN_N companies
    make, one finding a section and median."""
    out, seen = [], set()
    aggs = getattr(model, "aggregates", None) or {}
    for s in _sections(spec):
        sid = s.get("id") or ""
        for where, ref, text in _refs_printed({"h": s.get("headline_spans") or [], "b": s.get("blocks") or []}):
            if "#" in ref or not re.search(r"\d", text):          # its counts, and a median printed as "too few", are no median
                continue
            a = aggs.get(ref.split("@")[0])
            if a is None or a.method != "median" or a.value is None or not 0 < int(a.n or 0) < MEDIAN_MIN_N or (sid, a.id) in seen:
                continue
            seen.add((sid, a.id))
            out.append(_f("D13", f"{kind}:{sid}", f"a median of {a.n} compan{'y' if a.n == 1 else 'ies'} printed ({a.id})"))
    return out


def price_date_findings(model, kind: str, spec: Any) -> list[Finding]:
    """D14 (see the module's note)."""
    from ..model.build import prices_as_of
    out = []
    comps = getattr(model, "companies", None) or {}
    closes = [mc.figures.close.date for mc in comps.values() if mc.decision.counted() and mc.figures and mc.figures.close.date]
    want = prices_as_of(closes)
    have = getattr(getattr(model, "header", None), "prices_as_of", None)
    if closes and have != want:
        out.append(_f("D14", f"{kind}:header", f"the price date is {have}, the companies' latest shared close is {want}"))
    for s_ in _sections(spec):
        spans = s_.get("headline_spans") or []
        names = [x.get("name") for x in spans if isinstance(x, dict) and x.get("name")]
        dated = [x for x in spans if isinstance(x, dict) and x.get("ref") == "header:prices_as_of"]
        if dated and len(names) == 1 and names[0] in comps:
            f = comps[names[0]].figures
            own = f.close.date if f else None
            if own and own != have:
                out.append(_f("D14", f"{kind}:{s_.get('id')}", f"the title dates {names[0]}'s close {have}; its own close is {own}"))
    return out


def raw_marked(model, kind: str, spec: Any) -> list[Finding]:
    """D15 (see the module's note)."""
    from ..docs import refs
    from ..figures import marks
    out, seen = [], set()
    for s_ in _sections(spec):
        for _w, ref, text in _refs_printed({"h": s_.get("headline_spans") or [], "b": s_.get("blocks") or []}):
            if not ref.startswith("co:") or not re.search(r"\d", text) or ref.count(":") != 2 or ref in seen:
                continue
            _, sym, key = ref.split(":", 2)
            fv = refs.company_figure(model, sym, key)
            if fv is not None and marks.mark_of(fv) in ("check", "unreconciled"):
                kind_ = refs.resolve(model, ref).kind
                if refs.out_of_range(fv.value, kind_, fv.flags) and text.strip() != "n.m.":
                    seen.add(ref)
                    out.append(_f("D15", f"{kind}:{s_.get('id')}", f"{ref} printed raw: {text}"))
    return out


def empty_column_findings(kind: str, spec: Any) -> list[Finding]:
    """D16 (see the module's note)."""
    from ..docs.spec import empty_columns
    out = []
    for s_ in _sections(spec):
        for b in s_.get("blocks") or []:
            if b.get("kind") == "table" and (gone := empty_columns(b.get("columns") or [], b.get("rows") or [])):
                out.append(_f("D16", f"{kind}:{s_.get('id')}.{b.get('id')}", f"columns with no figure: {', '.join(gone)}"))
    return out


def lender_cash_findings(model, kind: str, spec: Any) -> list[Finding]:
    """D19 (see the module's note)."""
    out = []
    aggs = getattr(model, "aggregates", None) or {}
    comps = getattr(model, "companies", None) or {}
    for s_ in _sections(spec):
        if s_.get("kind") != "profile":
            continue
        sym = str(s_.get("id") or "").split(":", 1)[-1]
        mc = comps.get(sym)
        if mc is None or f"layer:{mc.decision.layer_id}:nii_assets:median" not in aggs:
            continue
        for b in s_.get("blocks") or []:
            if b.get("kind") == "small_multiples" and any(g.get("key") == "cfo" for g in (b.get("meta") or {}).get("groups") or []):
                out.append(_f("D19", f"{kind}:{s_.get('id')}", "a lender's page charts its cash from operations"))
    return out


def explainer_findings(kind: str, spec: Any) -> list[Finding]:
    """guide201: D21-D23 on a guide's explainer (see the module's note)."""
    from ...deckkit import primer as GP          # int199: rm199 moved guide_primer to deckkit.primer
    from ..viz import icons as I
    out: list[Finding] = []
    seen: list = []
    # D23 reads a guide built on the explainer's primer (PRIMER_VERSION 4): a primer kept before it asked for eight words at most
    explained = any(s.get("id") in ("makes", "making", "types") for s in _sections(spec))
    for s in _sections(spec):
        sid = s.get("id") or ""
        for b in s.get("blocks") or []:
            meta = b.get("meta") or {}
            drawn = (meta.get("items") or []) if meta.get("drawn") else (meta.get("steps") or []) if b.get("kind") == "nodes" else []
            for it in drawn:
                if isinstance(it, dict) and it.get("icon") != I.FALLBACK and not I.known(it.get("icon")):
                    out.append(Finding(code="D21", severity="P2", subject=f"{kind}:{sid}.{b.get('id')}",
                                       message=f"icon '{it.get('icon') or ''}' is not drawn by the library (a neutral dot)"))
                elif isinstance(it, dict) and it.get("icon") == I.FALLBACK:
                    out.append(Finding(code="D21", severity="P2", subject=f"{kind}:{sid}.{b.get('id')}", message="no icon named (a neutral dot)"))
            if b.get("id") in ("earns", "earns_more"):
                for part in meta.get("parts") or []:
                    steps = [{"title": _plain_text(x.get("title"))} for x in part.get("steps") or []]
                    names = {x["title"].lower() for x in steps}
                    if steps and GP.generic_steps(steps):
                        out.append(_f("D22", f"{kind}:{sid}:{part.get('key')}", "steps that would fit any business: "
                                      + ", ".join(x["title"] for x in steps)[:120]))
                    elif names and any(len(names & o) * 3 >= 2 * min(len(names), len(o)) for o in seen):
                        out.append(_f("D22", f"{kind}:{sid}:{part.get('key')}", "the same steps as another part: "
                                      + ", ".join(x["title"] for x in steps)[:120]))
                    if names:
                        seen.append(names)
            if b.get("id") == "glossary" and explained and len(meta.get("items") or []) < GP.GLOSSARY_MIN:
                out.append(Finding(code="D23", severity="P2", subject=f"{kind}:{sid}",
                                   message=f"{len(meta.get('items') or [])} words to know, fewer than {GP.GLOSSARY_MIN}"))
    return out


def _plain_text(c) -> str:
    if isinstance(c, dict):
        return str(c.get("text") or "")
    if isinstance(c, list):
        return "".join(_plain_text(x) for x in c)
    return str(c or "")


def doc_checks(model, docs: dict) -> list[Finding]:
    """D5-D10 and D12-D16 and D19 on each document; guide201: D21-D23 on the guide; depth210: D24 on the sector lens page."""
    from ... import one_sentence, what_it_does
    out: list[Finding] = []
    named: set = set()
    for kind, spec in sorted((docs or {}).items()):
        if spec is None or isinstance(spec, str):
            continue
        out += repeat_findings(kind, spec)
        out += thin_medians(model, kind, spec)
        out += price_date_findings(model, kind, spec) + raw_marked(model, kind, spec) + empty_column_findings(kind, spec)
        out += lender_cash_findings(model, kind, spec)
        if kind == "guide":
            out += explainer_findings(kind, spec)
        for s in _sections(spec):
            sid = s.get("id") or ""
            subj = f"{kind}:{sid}"
            if s.get("kind") not in NO_FINDING_OK and not states_finding(s.get("headline_spans") or []):
                out.append(_f("D5", subj, f"the title states no finding: '{s.get('headline') or s.get('title')}'"))
            blocks = s.get("blocks") or []
            out += scope_findings(model, subj, s.get("headline_spans") or [])
            for b in blocks:
                if (b.get("meta") or {}).get("headline_spans"):
                    out += scope_findings(model, f"{subj}.{b.get('id')}", b["meta"]["headline_spans"])
                if b.get("id") in ("findings", "questions", "questions_raised"):        # the figures' own findings are titles too
                    for it in (b.get("meta") or {}).get("items") or []:
                        if isinstance(it.get("text"), list):
                            out += scope_findings(model, f"{subj}.{b.get('id')}:{it.get('key')}", it["text"])
            out += coverage_findings(model, subj, blocks) + lens_findings(model, subj, s)
            out += name_findings(model, subj, s, named)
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
                why = "" if what_it_does.OURS.match(text) else one_sentence.why_not(text, (mc.company.name if mc else "") or sym, sym)
                if why:
                    out.append(_f("D6", f"{subj}:{sym}", f"a weak company line ({why}): '{text[:80]}'"))
    return out
