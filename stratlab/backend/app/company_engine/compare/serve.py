"""feat207cmp: serving a comparison (routes: GET /research/compare/deck?symbols=A,B&format=pdf|pptx and GET /research/compare/web).

Each company's model is the one its own deck serves (the company engine's serve._pick: the best graded version, built on the click from
what is stored, never an AI read: a comparison starts only a company's own statements page read when none is stored (no AI), so it
costs nothing a company deck's click would not). While any company's build runs the route answers 202 {"preparing", "retry_after", "message"} and the page asks again; a
company with nothing stored, or no build that passes its checks, is said plainly by name (its Final), never left out silently.

The file is drawn by the theme engine's layout and renderers as the company deck's is (files.pages_of: the cover, the pages, the source
line), kept in memory only with the company decks' files (serve._file_get/_file_put: FILES_KEPT, FILES_MAX_BYTES, FILES_TTL). The web page
is the deck's own sections, checked before it is served: no P0 of C1, C5 or C7 and parity with the deck (one id, one string). Never raises
into the route."""
from __future__ import annotations

import time
from typing import Any, Callable

from ... import engine_watch
from .. import serve as CS
from . import doc
from . import refs as R

RENDER = 2                       # bump when what the comparison's file or page prints changes (their keys in memory carry it)
POLL = 0.25


def preparing(names: list[str]) -> dict:
    who = doc.names_said(names) if names else "the companies"
    return {"preparing": True, "retry_after": CS.RETRY_AFTER, "message": f"Preparing the comparison: building {who} from their filings."}


def not_comparable(final: CS.Final, name: str) -> CS.Final:
    """A company that cannot be compared yet, said by name (its own deck's reason)."""
    if final.code == "figures_not_stored":
        return CS.Final(404, "figures_not_stored", f"{name}'s figures aren't stored yet, so it can't be compared yet. Pick another company "
                                                   "or try again later.")
    return CS.Final(final.status, final.code, f"{name} can't be compared just now: its deck isn't ready (its newest build did not pass our "
                                              "checks). Pick another company or try again later.")


def page_runner(r: str, sym: str) -> dict | None:
    """The company's own page read when none is stored (reads.page_runners' "page": the statements page, no AI); its peers' pages are not
    read for a comparison (it shows no peers). None when nothing is missing. Never raises."""
    try:
        from .. import reads
        got = reads.page_runners(r, sym)
        return {"page": got["page"]} if "page" in got else None
    except Exception as e:
        print("compare: page read not started:", type(e).__name__, str(e)[:120])
        return None


def pick_one(r: str, sym: str, name: str, store) -> Any:
    """The company's served model as its own deck's click picks it (serve._pick, waiting no time: the build runs in the background), its
    own page read first when none is stored."""
    return CS._pick(r, sym, name, store, None, 0.0, page_runner(r, sym))


def models_for(r: str, syms: list[str], names: dict[str, str], store=None, picker: Callable | None = None,
               wait: float = CS.CLICK_WAIT) -> R.CompareSet | dict | CS.Final:
    """Every company's served model (a CompareSet in the reader's order), or the 202 body while any build runs, or the Final of the first
    company that cannot be compared. Builds start together and wait up to `wait` seconds between them."""
    if store is None:
        from ...theme_engine.store import Store
        store = Store()
    pick = picker or (lambda sym: pick_one(r, sym, names.get(sym) or sym, store))
    got: dict[str, Any] = {}
    end = time.time() + max(0.0, wait)
    while True:
        for s in syms:
            if s in got and isinstance(got[s], CS.Picked):
                continue
            got[s] = pick(s)
            if isinstance(got[s], CS.Final):
                return not_comparable(got[s], names.get(s) or s)
        waiting = [s for s in syms if not isinstance(got[s], CS.Picked)]
        if not waiting:
            break
        if time.time() >= end:
            return preparing([names.get(s) or s for s in waiting])
        time.sleep(POLL)
    return R.CompareSet({s: got[s].model for s in syms}, list(syms))


def _key(cs: R.CompareSet, what: str, audience: str) -> tuple:
    from ..docs.sections import assumes as A
    from ..docs.sections import flags as F
    wide = ("assumes" if A.allowed(audience) else "") + ("+flags" if F.allowed(audience) else "")
    return ("compare", what, tuple(cs.order), tuple(CS.model_key(m) for m in cs.models), wide, RENDER)


def title_of(cs: R.CompareSet) -> str:
    return f"{doc.names_said([doc.Cmp(cs).short(s) for s in cs.order])}: company comparison"


def checks(spec: dict, cs: R.CompareSet) -> list:
    """The comparison's own checks on its document (or its JSON)."""
    from ...theme_engine.contracts import DocSpec
    return doc.check(DocSpec.model_validate(spec), cs)


def _tell_left(cs: R.CompareSet, left: list[dict], part: str) -> None:
    from ... import engine_door as D
    from ...theme_engine.contracts import Finding
    D.tell("comparison", cs.models[0].header.region, "+".join(cs.order), "",
           [Finding(code="Z0", severity="P0", subject=x["id"], message=f"“{x['title']}”: {x['why']}"[:300]) for x in left], part, left=True)


def file_of(cs: R.CompareSet, fmt: str, audience: str = "") -> bytes:
    """The comparison's file (PDF or PowerPoint) of a set of models: laid out and drawn as the company deck is. Raises on an error."""
    from ... import engine_door as D
    from ...theme_engine import files
    from ...theme_engine.contracts import to_json
    k = _key(cs, fmt, audience)
    body = CS._file_get(k)
    if body is None:
        pages, _spec, left = D.drawn(doc.KIND, {doc.KIND: to_json(doc.build(cs, audience))},
                                     lambda sp, gone: files.pages_of(sp, D.said(None, gone, doc.KIND)), lambda sp: checks(sp, cs))
        _tell_left(cs, left, "deck")
        body = D.checked(files.draw(pages, fmt, title_of(cs)))
        CS._file_put(k, body)
    return body


def page_of(cs: R.CompareSet, audience: str = "") -> dict:
    """The comparison's web page of a set of models: {"header", "docspec_web", "scenes", "warning", "web_grade"}, or {"engine_web_fallback"}
    when its checks find a P0 (the page is not served). Raises on a build error."""
    import json

    from ...theme_engine import serve_web
    from ...theme_engine.contracts import to_json
    from ...theme_engine.docs import spec as S
    k = _key(cs, "web", audience)
    body = CS._file_get(k)
    if body is None:
        from ... import engine_door as D
        both = doc.both(cs, audience)
        differ = S.parity([both[doc.KIND], both[doc.WEB_KIND]])
        try:
            got = D.cleared({doc.WEB_KIND: to_json(both[doc.WEB_KIND])}, lambda ds: checks(ds[doc.WEB_KIND], cs) + differ
                            + D.spec_faults(doc.WEB_KIND, ds[doc.WEB_KIND]))
        except D.Refused as e:
            D.tell("comparison", cs.models[0].header.region, "+".join(cs.order), "", e.findings, "web page")
            return {"engine_web_fallback": "gates"}
        js, left, found = got.docs[doc.WEB_KIND], got.left.get(doc.WEB_KIND) or [], got.findings
        _tell_left(cs, left, "web page")
        page = {**({"known_issues": D.said(None, left, doc.WEB_KIND)} if left else {}), "header": js["header"], "docspec_web": js, "scenes": serve_web.scenes_of(js), "warning": js["header"].get("warning") or "",
                "web_grade": "A" if not found else "B"}
        body = json.dumps(page, ensure_ascii=False, default=str).encode("utf-8")
        CS._file_put(k, body)
    return json.loads(body)


def v2_file(r: str, syms: list[str], fmt: str, names: dict[str, str], audience: str = "", store=None, picker=None,
            wait: float = CS.CLICK_WAIT) -> bytes | dict | CS.Final | None:
    """The served file's bytes, or the 202 body while a company's build runs, or a Final (a company that cannot be compared, or the file
    could not be drawn). None for a format it does not draw. Never raises."""
    if fmt not in CS.MIME:
        return None
    try:
        got = models_for(r, syms, names, store, picker, wait)
        if not isinstance(got, R.CompareSet):
            return got
        return file_of(got, fmt, audience)
    except Exception as e:
        from ... import engine_door as D
        if isinstance(e, D.Refused):
            D.tell("comparison", r, "+".join(syms), "", e.findings, "deck")
            return CS.Final(503, "compare_not_ready", "The comparison is being checked: a page of it did not pass our last check. We have been told. "
                                                      "No download was used up.")
        engine_watch.crashed("comparison", r, "+".join(syms), "", e, part="deck")
        return CS.Final(503, "compare_not_ready", "The comparison couldn't be made just now. We have been told; try again in a few minutes.")


def v2_web(r: str, syms: list[str], names: dict[str, str], audience: str = "", store=None, picker=None,
           wait: float = CS.CLICK_WAIT) -> dict:
    """The comparison's web page, or the 202 body, or {"engine_web_fallback": code, "message"} when it is not served. Never raises."""
    try:
        got = models_for(r, syms, names, store, picker, wait)
        if isinstance(got, dict):
            return got
        if isinstance(got, CS.Final):
            return {"engine_web_fallback": got.code, "message": got.message}
        return page_of(got, audience)
    except Exception as e:
        engine_watch.crashed("comparison", r, "+".join(syms), "", e, part="web page")
        return {"engine_web_fallback": "error", "message": "The comparison couldn't be shown just now. Try again in a few minutes."}
