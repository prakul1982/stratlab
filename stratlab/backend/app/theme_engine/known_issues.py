"""The known-issues notice (serve170): what a reader is told when the version of a theme being served still has a P0 finding.

Only P0 findings make the notice (P1 and P2 never do), and only those of the version actually served (best.py's choice). It goes away by
itself: a version with no P0 carries no notice. Each finding is said in plain, calm investor language (`PLAIN`, by the check's code; the
code itself is never the only text), with where it is: a page of the analysis deck when the grade read the served deck's own pages (v1's
deck, graded by the reviewer), else the company, the part of the value chain or the document it concerns. polish171: under mode v2 the
served deck and guide are the engine's own laid-out documents (files.py), the ones graded, so a finding on a page of one says that page
("The analysis deck: page 3"), and the file looks the companies and parts named up in its own pages; under v2data the files are still
v1's, so no engine page number is said. Findings that say the same thing are one item, their places listed together.

{"count": items, "p0": P0 findings, "line": the cover's line, "intro": the page's and the web notice's lead, "items": [{"what", "where",
"find": [names the deck looks for on its pages], "pages": [page numbers, v1's deck only], "doc_pages": {document: [pages], v2 only}}],
"source": "v2" | "v1"}."""
from __future__ import annotations

import re

ITEMS_MAX = 12            # items listed (the count still says how many there are)
PLACES_MAX = 3            # places named an item, then "and N more"
INTRO = ("Our automatic checks flagged the points below in this version. They are being reviewed, and this notice goes away by itself "
         "once a version without them is published.")

PLAIN = {
    "M1": "We are re-checking that a company counted in the theme does the theme's business, from its own description.",
    "M2": "A company may sit in the wrong part of the value chain; its placement is being re-checked.",
    "M3": "More companies, or more revenue, sit in the catch-all \"Other\" group than our rules allow.",
    "M5": "A part of the value chain has too few companies with figures for its medians to be relied on.",
    "M7": "A large company usually considered for this theme has not been decided on yet.",
    "M8": "A supplier, a customer or a diversified group may be counted in the theme's totals.",
    "M11": "Some companies' roles in the theme differ from our reviewed list.",
    "F1": "Some company figures may come from an older filing than the latest one stored.",
    "F2": "A total may leave out the market value of a large company.",
    "F3": "A figure outside the usual range for this kind of business may be included in a median.",
    "F5": "A diversified group may be counted with its whole-company figures, not only its business in this theme.",
    "F6": "A subsidiary's figures may be counted alongside its parent's, so they would count twice.",
    "F8": "A quarter may be labelled with a different period from the one its figures cover.",
    "F9": "A figure may combine different units or currencies.",
    "C1": "A printed figure may not match the figures the theme is built from.",
    "C2": "The same figure may be printed differently in different places.",
    "C3": "A headline figure may not match the latest point of its own chart.",
    "C4": "A count of companies printed may not match the theme's own count.",
    "C5": "A chart and its table may show different sets of companies.",
    "P1": "A figure may differ between the web page and the decks.",
    "L1": "Some text or a chart may be cut off on the page.",
    "L2": "Some text may be printed smaller than our readable minimum.",
    "L3": "A number or a name may break awkwardly across lines.",
    "L5": "Labels on a chart may overlap.",
    "N1": "A written description may contain a figure that is not checked against the data.",
    "N2": "A company may be named by an outdated or unfamiliar name.",
    "N3": "Some text may be unfinished or cut short.",
}
OTHER = "One of our checks did not pass on this version and is being reviewed."
DOCS = {"analysis": "The analysis deck", "guide": "The industry guide", "web": "The theme's web page"}
_PAGE = re.compile(r"^page\s+(\d+)$", re.I)


def code_of(f: dict) -> str:
    """A finding's check, "L3" of the engine's "L3" or the reviewer's "L3 wrapped-number"."""
    return str(f.get("code") or "").split(" ", 1)[0].strip().upper()


def what_of(f: dict) -> str:
    return PLAIN.get(code_of(f), OTHER)


def names_of(model) -> dict:
    """{"companies": {symbol: name}, "layers": {layer id: name}} of a ThemeModel (or its JSON), for saying where a finding is."""
    if model is None:
        return {"companies": {}, "layers": {}}
    if isinstance(model, dict):
        comps = {s: ((c or {}).get("company") or {}).get("name") or s for s, c in (model.get("companies") or {}).items()}
        layers = {((x or {}).get("def") or {}).get("id"): ((x or {}).get("def") or {}).get("name") for x in model.get("layers") or []}
    else:
        comps = {s: (c.company.name or s) for s, c in (model.companies or {}).items()}
        layers = {x.def_.id: x.def_.name for x in model.layers or []}
    return {"companies": {k: v for k, v in comps.items() if k and v}, "layers": {k: v for k, v in layers.items() if k and v}}


def where_of(f: dict, names: dict | None, side: str) -> tuple[str, list[str], list[int]]:
    """(where, in words; names the deck may find on its pages; page numbers of the served deck) of one finding."""
    names = names or {}
    comps, layers = names.get("companies") or {}, names.get("layers") or {}
    subj = str(f.get("subject") or "").strip()
    if side == "v1":
        m = _PAGE.match(subj)
        if m and int(m.group(1)) > 0:
            return f"Page {int(m.group(1))} of the analysis deck", [], [int(m.group(1))]
        return "Throughout the analysis deck", [], []
    if subj in comps:
        return comps[subj], [comps[subj]], []
    if subj in layers:
        return f"The “{layers[subj]}” part of the value chain", [layers[subj]], []
    if subj.lower() == "other":
        return "The “Other” group", [], []
    head, _, rest = subj.partition(":")
    if head in DOCS:
        if rest.startswith("counts:"):
            return f"{DOCS[head]}: its company counts", [], []
        return DOCS[head], [], []
    if head == "counts":
        return "The company counts", [], []
    for part in re.split(r"[:.]", subj):
        if part in layers:
            return f"The “{layers[part]}” part's figures", [layers[part]], []
        if part in comps:
            return comps[part], [comps[part]], []
    return "The theme's figures", [], []


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _places(wheres: list[str]) -> str:
    seen = list(dict.fromkeys(w for w in wheres if w))
    if not seen:
        return "Throughout"
    if len(seen) <= PLACES_MAX:
        return _and(seen)
    return ", ".join(seen[:PLACES_MAX]) + f" and {len(seen) - PLACES_MAX} more"


def _pages_words(pages: list[int]) -> str:
    ps = [str(p) for p in sorted(set(pages))]
    if len(ps) == 1:
        return f"Page {ps[0]} of the analysis deck"
    if len(ps) > 6:
        return f"Pages {', '.join(ps[:6])} and {len(ps) - 6} more of the analysis deck"
    return f"Pages {_and(ps)} of the analysis deck"


def doc_page_of(f: dict) -> tuple[str, int] | None:
    """polish171: (document, page number) of a finding the engine's layout gates made on one page of a document ("analysis:page 3"),
    else None."""
    head, _, rest = str(f.get("subject") or "").strip().partition(":")
    m = _PAGE.match(rest.strip())
    if head in DOCS and m and int(m.group(1)) > 0:
        return head, int(m.group(1))
    return None


def _on_pages(pages: list[int]) -> str:
    ps = [str(p) for p in sorted(set(pages))]
    if len(ps) == 1:
        return f"page {ps[0]}"
    if len(ps) > 6:
        return f"pages {', '.join(ps[:6])} and {len(ps) - 6} more"
    return f"pages {_and(ps)}"


def items_of(findings: list[dict], names: dict | None = None, side: str = "v2", paged: bool = False) -> list[dict]:
    """The P0 findings as plain items, one an explanation, their places together, in the order they first come. polish171: `paged`
    (the served files are the engine's own laid-out documents, mode v2): a finding on a page of a document says that page, the page the
    served file prints it on ("The analysis deck: page 3"), and the item keeps them as {document: [pages]} ("doc_pages")."""
    groups: dict[str, dict] = {}
    for f in findings or []:
        if not isinstance(f, dict) or str(f.get("severity")) != "P0":
            continue
        what = what_of(f)
        where, find, pages = where_of(f, names, side)
        g = groups.setdefault(what, {"what": what, "wheres": [], "find": [], "pages": [], "n": 0, "doc_pages": {}})
        g["n"] += 1
        g["wheres"].append(where)
        g["find"] += [x for x in find if x not in g["find"]]
        g["pages"] += [p for p in pages if p not in g["pages"]]
        dp = doc_page_of(f) if paged and side == "v2" else None
        if dp:
            g["doc_pages"].setdefault(dp[0], [])
            if dp[1] not in g["doc_pages"][dp[0]]:
                g["doc_pages"][dp[0]].append(dp[1])
    out = []
    for g in groups.values():
        wheres = g["wheres"]
        if g["doc_pages"]:
            said = {DOCS[k]: f"{DOCS[k]}: {_on_pages(v)}" for k, v in g["doc_pages"].items()}
            wheres = [said.get(w, w) for w in wheres]
        where = _pages_words(g["pages"]) if g["pages"] and side == "v1" and all(w.startswith("Page") for w in g["wheres"]) else _places(wheres)
        item = {"what": g["what"], "where": where, "find": g["find"][:8], "pages": sorted(g["pages"])[:12], "n": g["n"]}
        if g["doc_pages"]:
            item["doc_pages"] = {k: sorted(v)[:12] for k, v in g["doc_pages"].items()}
        out.append(item)
    return out


def line(count: int) -> str:
    return f"Under review: {count} known issue{'s' if count != 1 else ''}, listed on the last page"


def notice(graded: dict | None, names: dict | None = None, side: str = "v2", paged: bool = False) -> dict | None:
    """The notice for the served version's grade (switch.summary's shape: "counts", "findings"), or None when it has no P0. `paged`: the
    served files are the engine's own documents (items_of)."""
    if not graded:
        return None
    findings = [f for f in graded.get("findings") or [] if isinstance(f, dict)]
    p0 = int((graded.get("counts") or {}).get("P0") or 0) or sum(1 for f in findings if str(f.get("severity")) == "P0")
    if not p0:
        return None
    items = items_of(findings, names, side, paged)
    if not items:                      # P0s counted whose findings were not kept: said as one item, never left out
        items = [{"what": OTHER, "where": "Throughout", "find": [], "pages": [], "n": p0}]
    return {"count": len(items), "p0": p0, "line": line(len(items)), "intro": INTRO, "items": items[:ITEMS_MAX],
            "more": max(0, len(items) - ITEMS_MAX), "source": side}


def digest(n: dict | None) -> str:
    """A short digest of a notice (the deck's and guide's file keys carry it, so a file is never kept with another version's list)."""
    if not n:
        return ""
    import hashlib
    import json
    raw = json.dumps([n.get("count"), [(x.get("what"), x.get("where")) for x in n.get("items") or []]], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
