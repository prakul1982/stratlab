"""ov252 (the owner, December 2026: "ONE DOOR"): the last check of every deck, guide, workbook, comparison, list and brief before it leaves
the server, a kept copy as much as one just made.

A file is made, checked as it is (`doc_pages`, `workbook`, `lists`), and only then given its slip (`checked`): the file's own hash under
today's checks (`CHECK`: this module's version and both engines' gates). `answer` is the only maker of a file's response: a file with no
slip of today's is not sent (`NotChecked`), whatever route asks and wherever the file was kept. A copy kept in the shared store brings its
slip with it (`slip_of` in its row, `admit` when it is read): one checked by an earlier release's checks is not taken, it is made again.

What is checked, on the very pages of the file: the document's own gates (each printed figure against the model it names, counts, charts against
their tables, words, advice; no P0), the pages as laid out (nothing cut, overlapping, too small or in two pieces), and here what no gate reads: every
number on a finished page is one the document holds; no empty value, nil amount, symbol beside a figure, placeholder, table of dashes, empty section,
recommendation or data supplier's name.

A line whose figures do not come to what it prints (adds_up: a sum, a share, a median, a growth, a rank worked out again) is left out alone, and Admin told.
What happens when a document fails (`cleared`): the faulty section is left out, and the file says so on its cover and its last page. When the fault is in no
section, in one a document can't be without, or in more than SHARE of them, the file is refused (`Refused`): the caller serves an older version that
passes the same check, else says the deck is being checked; nothing is counted or charged, and engine_watch tells Admin.

Quick and small: a check is a fraction of a second on a file being drawn; for a file already checked it is one hash (a millisecond). Only
hashes are held (SLIPS of them), never a file."""
from __future__ import annotations

import hashlib
import math
import re
import threading
from collections import Counter, OrderedDict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

from fastapi import HTTPException
from fastapi.responses import Response

VERSION = 2                       # ov r1: every figure and sentence worked out again from the document's own figures (adds_up)
SLIPS = 2000                      # hashes held (32 bytes each, a few hundred KB at most)
SHARE = 0.2                       # more of a document's sections than this at fault is a document at fault
ROUNDS = 3
# a document can't be without these: what it is, how to read it, and the notices on them
NEEDED = frozenset({"cover", "method", "value_chain"})
# findings the gates grade (P1) and a reader must never get: a word in two pieces, an empty section, a table column with no figure, a figure under
# check printed as its out-of-range number, a median of fewer than three companies
NEVER = frozenset({"L3", "D7", "D13", "D15"})

_lock = threading.Lock()
_slips: "OrderedDict[str, None]" = OrderedDict()


class NotChecked(HTTPException):
    """A file that no check of today's passed was about to be sent: said plainly (503), nothing counted or charged for it."""

    def __init__(self, filename: str):
        super().__init__(503, {"code": "being_checked", "message": f"{filename.rsplit('.', 1)[0]} is being checked. We have been told. No download was used up; "
                                                                   "try again in a few minutes."})


class Refused(RuntimeError):
    """The document itself fails: nothing of it is served. `findings`: why."""

    def __init__(self, findings: list):
        self.findings = list(findings)
        super().__init__("; ".join(f"{f.code} {f.subject}: {f.message}"[:200] for f in self.findings[:3]) or "no finding")


# ---------- the slip ----------
def check_key() -> str:
    """Today's checks: this module's version with both engines' gates."""
    from .company_engine import versions as CV
    from .theme_engine import versions as TV
    return f"{VERSION}.{TV.version('gates')}.{CV.version('gates')}"


def _sha(body: bytes) -> str:
    return hashlib.sha256(check_key().encode() + body).hexdigest()


def checked(body: bytes) -> bytes:
    """`body` given its slip: said only by what has just checked it."""
    with _lock:
        k = _sha(body)
        _slips[k] = None
        _slips.move_to_end(k)
        while len(_slips) > SLIPS:
            _slips.popitem(last=False)
    return body


def has_slip(body: bytes | None) -> bool:
    if not body:
        return False
    k = _sha(body)
    with _lock:
        return k in _slips


def slip_of(body: bytes) -> str:
    """What a kept copy's row holds beside it."""
    return _sha(body) if has_slip(body) else ""


def admit(body: bytes | None, slip: str | None) -> bytes | None:
    """A copy read from the shared store, if today's checks passed that very file; else None (it is made again)."""
    return checked(body) if body and slip and slip == _sha(body) else None


def answer(body: bytes, media_type: str, filename: str, headers: dict | None = None):
    """The response a file leaves in: the only one (tests/test_ov_one_door.py). Made before a download is counted, so a file refused here counts nothing."""
    if not has_slip(body):
        from . import engine_watch
        engine_watch.missing("door", "", filename[:60], filename, "a file that no check passed was about to be sent; it was not", part="last check")
        raise NotChecked(filename)
    return Response(body, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{filename}"', **(headers or {})})


# ---------- what no reader may be shown ----------
_NIL = re.compile(r"(?<![\w.,])[-−]?(?:[₹$€£]|Rs\.?)\s?0(?:\.0+)?(?![\d.,]*\d)")
_SYMBOL = re.compile(r"[†‡§¶※‖]|(?<=[\d%x])\s?\*")
_EMPTY = re.compile(r"^(?:No|Not any|There (?:are|is) no) (?:companies|company|members?)\b[^.]*\b(?:placed|listed|counted) here\b|\bplaced here\b", re.I)
_DASH = frozenset({"", "–", "-", "—", "−", "n.a.", "n/a", "na"})
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_RATING = re.compile(r"(?<![\w-])(?:target price|price target|strong buy|(?:buy|sell|hold) rating|undervalued|overvalued|multibagger|must own|top pick|outperform|"
                     r"underperform|we recommend|(?:should|time to|good) (?:buy|sell)|fair value of|upside of)(?![\w-])", re.I)


def words_fault(t: str) -> str | None:
    """What is wrong with one printed text, or None."""
    from .theme_engine.narrative import text as T
    if m := T._PLACEHOLDER.search(t) or T._EMPTY_VALUE.search(t):
        return f"an empty value or a placeholder: {m.group(0)[:30]}"
    if m := _NIL.search(t):
        return f"a nil amount: {m.group(0)}"
    if m := _SYMBOL.search(t):
        return f"a symbol beside a figure: {m.group(0).strip()}"
    return "words that say a part is empty" if _EMPTY.search(t) else None


def ours_fault(t: str) -> str | None:
    """What is wrong with one text of our own words (never another's headline or a company's name)."""
    from .branding import public_text
    if m := _RATING.search(t):
        return f"reads as a recommendation: {m.group(0)}"
    said = public_text(t, owner=True)
    if said != t and said.replace("the SEC's filing system", "EDGAR").replace("The SEC", "SEC EDGAR") != t:
        return "names a data supplier"
    return None


def _strings(x: Any) -> Iterator[str]:
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list | tuple):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, int | float) and not isinstance(x, bool):
        yield f"{x:,}"


def _numbers(x: Any) -> set[str]:
    return {n.rstrip(",").replace(",", "") for t in _strings(x) for n in _NUMBER.findall(t)}


_DRAWN = re.compile(r"\(n=(\d+)\)")
_TURN = re.compile(r"\s*\((\d+) of (\d+)\)$")


def _turns(pages: list) -> set[str]:
    """The titles of a table that runs over several pages and counts them itself ("... (7 of 11)"): its page's own number, true where the pages of that title are
    as many as it says and this is the one it says. ov266: the "7" stood in no document of a deck, and a theme's every company left it."""
    from .theme_engine.layout.scene import Text
    runs: dict[tuple[str, int], list[tuple[int, str]]] = {}
    for sc in pages:
        for it, *_ in sc.walk():
            if isinstance(it, Text) and it.role == "title" and (m := _TURN.search(t := " ".join(it.lines))):
                runs.setdefault((t[:m.start()], int(m.group(2))), []).append((int(m.group(1)), t))
    return {t for (_name, of), got in runs.items() if [k for k, _t in got] == list(range(1, of + 1)) for _k, t in got}


def _lengths(x: Any) -> set[int]:
    """How many rows each list of a document has, and how many of them each of its groups has (a chart's dots, part by part)."""
    if isinstance(x, dict):
        return set().union(*(_lengths(v) for v in x.values())) if x else set()
    if not isinstance(x, list | tuple):
        return set()
    groups = Counter(str(v["group"]) for v in x if isinstance(v, dict) and v.get("group"))
    return {len(x), *groups.values()}.union(*(_lengths(v) for v in x))


def _f(code: str, subject: str, message: str):
    from .theme_engine.contracts import Finding
    return Finding(code=code, severity="P0", subject=subject, message=message[:300])


def _cell(c: Any) -> str:
    if isinstance(c, dict):
        return str(c.get("text") if c.get("text") is not None else "")
    return "".join(_cell(x) for x in c) if isinstance(c, list) else "" if c is None else str(c)


def spec_faults(kind: str, spec: dict) -> list:
    """Z1 our own words, Z2 a table with no figure in it, Z9 a figure or a sentence that the document's own figures do not bear out (adds_up), on a document
    before it is drawn (a page's included)."""
    from . import adds_up
    from .company_engine.gates import advice
    out = [_f("Z9", f"{kind}:{x.section}", x.what) for x in adds_up.faults(kind, spec)]
    for s in spec.get("sections") or []:
        sid = s.get("id") or ""
        for where, t in advice.ours(s):
            if w := ours_fault(t) or words_fault(t):
                out.append(_f("Z1", f"{kind}:{sid}", f"{w}: '{t[:80]}'"))
        for b in s.get("blocks") or []:
            cols = [c.get("id") for c in b.get("columns") or [] if isinstance(c, dict) and c.get("numeric")]
            rows = [r.get("cells") if isinstance(r.get("cells"), dict) else r for r in b.get("rows") or [] if isinstance(r, dict)]
            if cols and rows and all(_cell(r.get(c)).strip().lower() in _DASH for r in rows for c in cols):
                out.append(_f("Z2", f"{kind}:{sid}", f"a table with no figure in it: {b.get('title') or b.get('id') or ''}"))
    return out


def _refs(x: Any) -> Iterable[str]:
    if isinstance(x, dict):
        if isinstance(x.get("ref"), str):
            yield x["ref"]
        for v in x.values():
            yield from _refs(v)
    elif isinstance(x, list):
        for v in x:
            yield from _refs(v)


def figureless(kind: str, spec: dict) -> list:
    """Z2 for a whole deck that counts companies and has no figure of any of them: a list of names in a deck's clothes, made before the figures were read.
    A guide explains a business in words and may."""
    refs = set(_refs(spec))
    if kind == "guide" or not refs or any(":count" not in r and not r.startswith("model:") for r in refs):
        return []
    return [_f("Z2", kind, "no figure of any company in it")]


def page_faults(kind: str, pages: list, holds: Any, known: tuple = (), first: int = 0) -> list:
    """Z3 what a finished page says that it may not, Z4 a number on it that its document doesn't hold (a chart's own scale and the page's number aside)."""
    from .theme_engine.layout.scene import Text
    have, drawn, turns = _numbers([holds, list(known)]), _lengths(holds), _turns(pages)
    out = []
    for n, sc in enumerate(pages, first):
        subj = f"{kind}:page {n}"
        words = [(it, " ".join(it.lines)) for it, *_ in sc.walk() if isinstance(it, Text)]
        alone = {int(t) for _, t in words if t.isdigit() and len(t) < 3}
        steps = next(k for k in range(1, 101) if k not in alone)          # 1, 2, 3, 4 standing alone on a page number its own steps
        for it, t in words:
            if w := words_fault(t):
                out.append(_f("Z3", subj, f"{w}: '{t[:80]}'"))
            if it.role == "title" and t in turns:
                t = _TURN.sub("", t)
            t = _DRAWN.sub(lambda m: "" if int(m.group(1)) in drawn else m.group(0), t)          # "(n=56)": how many a chart draws, counted from its own rows
            if it.role in ("tick", "footer", "notice") or sc.meta.get("page_kind") == "known_issues" or t.isdigit() and 0 < int(t) < steps:
                continue
            if lost := [x for x in _NUMBER.findall(t) if x.rstrip(",").replace(",", "") not in have]:
                out.append(_f("Z4", subj, f"{lost[0]} is on the page and not in its document: '{t[:80]}'"))
    return out


# ---------- documents: their faulty sections left out, or refused ----------
@dataclass
class Clear:
    """What passed: the documents, the sections left out of each ({"id", "title", "why"}), and the findings that block nothing."""
    docs: dict[str, dict]
    left: dict[str, list[dict]] = field(default_factory=dict)
    findings: list = field(default_factory=list)


def blocks(f) -> bool:
    return f.severity == "P0" or f.code in NEVER


def pages_at(kind: str, spec: dict) -> dict[int, list[str]]:
    """{page number: the sections drawn on it}, laid out as the gates lay a document out: read only when a fault is said of a page."""
    from .theme_engine.gates.layout import laid_out
    return at_of(laid_out(spec)[0], 1)


def at_of(pages: list, first: int = 0) -> dict[int, list[str]]:
    return {n: [x for x in (sc.meta.get("sections") or [sc.meta.get("section")]) if x] for n, sc in enumerate(pages, first)}


def _sections(f, docs: dict, at: Callable[[str], dict]) -> tuple[str, list[str]]:
    """(document, its sections) a finding is in: "analysis:trend_margin/chart", "analysis:trend_margin.chart.rows[0]", "analysis:page 7" or
    "web:<block>:wide"; ("", []) when it is in none."""
    kind, _, rest = str(f.subject or "").partition(":")
    if kind not in docs:                         # a check of one document alone may leave its name out ("segments.segments_table.rows[0]")
        if len(docs) > 1:
            return "", []
        kind, rest = next(iter(docs)), str(f.subject or "")
    if m := re.match(r"page (\d+)$", rest):
        return kind, at(kind).get(int(m.group(1))) or []
    secs = docs[kind].get("sections") or []
    inside = lambda i: i and (rest == i or rest.startswith((f"{i}/", f"{i}.", f"{i}:")))          # noqa: E731
    for i in sorted((str(s.get("id") or "") for s in secs), key=len, reverse=True):
        if inside(i):
            return kind, [i]
    return kind, [s["id"] for s in secs if any(inside(str(b.get("id") or "")) for b in s.get("blocks") or [])][:1]


def _mended(kind: str, spec: dict) -> dict:
    """The document without the lines that do not add up from its own figures (adds_up.mended), each said to Admin. What can't go alone is found again by
    `spec_faults`, and its page left out."""
    from . import adds_up, engine_watch
    out, bad = adds_up.mended(kind, spec)
    h = spec.get("header") if isinstance(spec.get("header"), dict) else {}
    sid = str(h.get("symbol") or spec.get("theme_id") or "")
    who = ("company" if kind in adds_up.COMPANY else "comparison" if kind.startswith("compare") else "theme", str(h.get("region") or ""), sid)
    part = f"{kind}, a line left out"
    if bad:
        tell(*who, str(h.get("name") or sid), [_f("Z9", f"{kind}:{x.section}", x.what) for x in bad], part)
    elif sid:
        engine_watch.passed(*who, part=part)
    return out


def cleared(docs: dict[str, dict], check: Callable[[dict[str, dict]], list], at: Callable[[str, dict], dict] = pages_at,
            needed: frozenset = NEEDED) -> Clear:
    """The documents as they may be served: checked (`check`: their findings), the faulty sections left out and the rest checked again. `at`
    says which sections each page of a document draws. `Refused` when that can't clear them."""
    docs = {k: _mended(k, d) for k, d in docs.items()}
    left: dict[str, list[dict]] = {}
    total = {k: len(d.get("sections") or []) for k, d in docs.items()}
    bad: list = []
    for _ in range(ROUNDS):
        found = check(docs)
        bad = [f for f in found if blocks(f)]
        if not bad:
            return Clear(docs, left, found)
        memo: dict[str, dict] = {}
        now = docs
        at_ = lambda k: memo[k] if k in memo else memo.setdefault(k, at(k, now[k]))          # noqa: E731, B023
        out: dict[str, dict[str, str]] = {}
        for f in bad:
            kind, ids = _sections(f, docs, at_)
            if any(i in needed for i in ids):
                raise Refused(bad)
            for i in ids:
                place = str(f.subject or "").partition(":")[2]          # (the block and its row, where the finding names them: ov r32)
                out.setdefault(kind, {}).setdefault(i, f"{f.code} {f'at {place}: ' if place and place != i else ''}{f.message}")
        if not out:
            raise Refused(bad)
        # one that names no section ("the same figure prints two ways") may go with the section at fault: the rest is checked again
        for kind, ids in out.items():
            if len(left.get(kind) or []) + len(ids) > max(1, int(total[kind] * SHARE)):
                raise Refused(bad)
            secs = docs[kind]["sections"]
            left.setdefault(kind, []).extend({"id": s["id"], "title": str(s.get("title") or s["id"]), "why": ids[s["id"]]} for s in secs if s.get("id") in ids)
            docs = {**docs, kind: {**docs[kind], "sections": [s for s in secs if s.get("id") not in ids]}}
    raise Refused(bad)


def note_left(left: dict[str, list[dict]]) -> list:
    """The sections left out as findings of the build's grade (P1, Z0): said to Admin, never silently gone."""
    from .theme_engine.contracts import Finding
    return [Finding(code="Z0", severity="P1", subject=f"{k}:{x['id']}", message=f"“{x['title']}” left out: {x['why']}"[:400]) for k, xs in left.items() for x in xs]


LEFT_INTRO = "A page whose figures or words did not pass our last check is left out of this copy. It comes back by itself once it passes."


def said(notice: dict | None, left: list[dict], doc: str = "") -> dict | None:
    """The known-issues notice with the pages left out of `doc`: on the cover's line and the last page of a file, on a web page's notice."""
    if not left:
        return notice
    n = len(left)
    items = [{"what": f"“{x['title']}” is left out: it did not pass our last check and is being looked at.", "where": "Left out", "find": [], "pages": [],
              "n": 1, "doc": doc} for x in left]
    was = notice or {"count": 0, "p0": 0, "items": [], "more": 0, "source": "v2"}
    line = str((notice or {}).get("line") or f"{n} page{'s' if n != 1 else ''} left out, listed on the last page")
    return {**was, "count": int(was.get("count") or 0) + n, "line": line, "intro": " ".join(x for x in (was.get("intro"), LEFT_INTRO) if x),
            "items": items + list(was.get("items") or [])}


def own_notice(notice: dict | None, doc: str) -> dict | None:
    """The notice without what was left out of another document (a page's own is not its deck's)."""
    items = [x for x in (notice or {}).get("items") or [] if x.get("doc") in (None, "", doc)]
    if not notice or len(items) == len(notice.get("items") or []):
        return notice
    n = int(notice.get("count") or 0) - (len(notice["items"]) - len(items))
    if n <= 0:
        return None
    from .theme_engine import known_issues as KI
    return {**notice, "count": n, "items": items, "line": KI.line(n), "intro": KI.INTRO}


def tell(kind: str, region: str, sid: str, name: str, findings: list, part: str, left: bool = False) -> None:
    """Admin's alert for a page left out or a file refused. Never raises."""
    from . import engine_watch
    if findings:
        got = engine_watch.of_findings([f.model_copy(update={"severity": "P0"}) for f in [f for f in findings if blocks(f)] or findings])
        engine_watch.refused(kind, region, sid, name, got, part=f"{part}, a page left out" if left else part)


def drawn(kind: str, docs: dict, lay: Callable[[dict, list], list], check: Callable[[dict], list], known: tuple = ()) -> tuple[list, dict, list[dict]]:
    """One document's finished pages, checked as they will be drawn: (pages, the document, its sections left out). `lay(document, left)` makes the
    pages (the cover, the body and the notice's pages), `check(document)` is the document's own gates; `known`: what the pages may say beside the
    document (the notice, a Free plan's mark). `Refused` when it can't be cleared."""
    from .theme_engine.layout.checks import check_scene
    held: dict[str, Any] = {}

    def look(ds: dict) -> list:
        spec = ds[kind]
        held["pages"] = pages = lay(spec, held.get("left") or [])
        out = figureless(kind, spec) + list(check(spec)) + spec_faults(kind, spec) + page_faults(kind, pages, spec, known)
        for n, sc in enumerate(pages):
            out += [f.model_copy(update={"subject": f"{kind}:page {n}"}) for f in check_scene(sc, f"page {n}")]
        return out
    got = cleared(docs, look, at=lambda k, d: at_of(held["pages"]))
    left = got.left.get(kind) or []
    pages = held["pages"]
    if left:                                    # numbered again with the page that says what is left out, and read once more
        held["left"] = left
        bad = [f for f in look(got.docs) if blocks(f)]
        if bad:
            raise Refused(bad)
        pages = held["pages"]
    return pages, got.docs[kind], left


# ---------- lists and workbooks ----------
def _bad_number(v: Any) -> bool:
    return isinstance(v, float) and not math.isfinite(v)


_NO_VALUE = re.compile(r"[-+−₹$]?(?:None|null|NaN|nan|undefined|inf)(?:%|x| ?crore| ?bn| ?m)?")


def lists(rows: list, what: str = "list") -> list:
    """A table's faults (a CSV, a brief's table): an empty value printed as a word, a number that is no number, no row at all."""
    out = []
    if not rows:
        out.append(_f("Z5", what, "no row in it"))
    for i, r in enumerate(rows):
        for c in r:
            if _bad_number(c) or isinstance(c, str) and _NO_VALUE.fullmatch(c.strip()):
                out.append(_f("Z5", what, f"row {i + 1} prints {c!r}"))
    return out


def finite(x: Any, what: str) -> Any:
    """An answer made of figures (the X-ray's), if every number in it is one; else Refused."""
    def bad(v: Any, at: str) -> str | None:
        if isinstance(v, dict):
            return next((w for k, y in v.items() if (w := bad(y, f"{at}.{k}"))), None)
        if isinstance(v, list | tuple):
            return next((w for i, y in enumerate(v) if (w := bad(y, f"{at}[{i}]"))), None)
        return at if _bad_number(v) else None
    if w := bad(x, what):
        raise Refused([_f("Z5", what, f"no number at {w}")])
    return x


def xray(x: dict) -> dict:
    """A portfolio X-ray's answer (the page's and its PDF's): every figure is a number (`finite`), and its shares, its top 5 and 10 and what separates a
    return from an index's are recomputed; else Refused. A finding names the place, never the person's figure (an alert is Admin's)."""
    out: list[str] = []
    near = lambda a, b, tol: a is None or b is None or abs(a - b) <= tol          # noqa: E731
    finite(x, "xray")
    for kind, rows in (x.get("mix") or {}).items():
        if isinstance(rows, list) and rows and all(isinstance(p, dict) and {"value", "pct"} <= p.keys() for p in rows):
            total = sum(p["value"] or 0 for p in rows)
            if total and not all(near(p["pct"], (p["value"] or 0) / total * 100, 0.11) for p in rows):
                out.append(f"mix.{kind}")
    c = x.get("concentration") or {}
    if total := c.get("total"):
        rows = c.get("holdings") or []
        if not all(near(h.get("pct"), (h.get("value") or 0) / total * 100, 0.06) for h in rows):
            out.append("concentration.holdings")
        for n in (5, 10):
            if (top := c.get(f"top{n}")) and not near(top.get("value"), sum(h.get("value") or 0 for h in rows[:n]), 0.01 * n + 1e-6 * total):
                out.append(f"concentration.top{n}")
    for market in ("india", "us"):
        b = (x.get("xirr") or {}).get(market) or {}
        for i in b.get("index") or []:
            if None not in (b.get("xirr"), i.get("xirr"), i.get("gap_pp")) and not near(i["gap_pp"], (b["xirr"] - i["xirr"]) * 100, 0.11):
                out.append(f"xirr.{market}.{i.get('key')}")
    if out:
        raise Refused([_f("F10", f"xray:{w}", "does not add up from its own parts") for w in out])
    return x


_FIGURE = re.compile(r"(?P<cur>[₹$])\s?(?P<a>\d[\d,]*(?:\.\d+)?)(?P<unit>\s(?:crore|lakh)\b|m\b)?|(?P<b>\d[\d,]*(?:\.\d+)?)(?=%|\spoints\b)")
_UNITS = {"crore": 1e7, "lakh": 1e5, "m": 1e6}


def _leaves(x: Any) -> Iterator[float]:
    if isinstance(x, dict | list | tuple):
        for v in x.values() if isinstance(x, dict) else x:
            yield from _leaves(v)
    elif isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x):
        yield abs(float(x))


def report(pages: list, holds: Any, made: Any = ()) -> list:
    """The faults of a report's finished pages drawn straight from an answer (the X-ray's PDF): a word or symbol no reader may be shown (Z3), an amount
    or a percent that no figure of the answer (`holds`), or of what the report adds up itself (`made`), rounds to (Z4), text cut, too long for its
    place or over other text (Z8), and a page with nothing on it (Z2). A finding never quotes the page: it is a person's own."""
    from bisect import bisect_left

    from .theme_engine.layout.scene import Text, label_overlaps
    have, said = sorted({v * k for v in _leaves([holds, list(made)]) for k in (1.0, 100.0)}), _numbers(holds)

    def known(n: str, unit: str) -> bool:
        plain = n.replace(",", "")
        if plain in said:
            return True
        v, half = float(plain) * _UNITS.get(unit, 1.0), 0.5 * 10 ** -len(plain.partition(".")[2]) * _UNITS.get(unit, 1.0)
        if unit:                                  # an axis's or a tile's short form keeps three figures
            half = max(half, v * 0.006)
        i = bisect_left(have, v - half * 1.001)
        return i < len(have) and have[i] <= v + half * 1.001
    out = []
    for n, sc in enumerate(pages):
        subj, texts = f"report:page {n}", [it for it, *_ in sc.walk() if isinstance(it, Text)]
        body = [it for it in texts if it.role not in ("footer", "tick") and not it.head]
        if not body and not n == 0:
            out.append(_f("Z2", subj, "a page with nothing on it"))
        if sc.overflow or sc.cut or label_overlaps(sc):
            out.append(_f("Z8", subj, "text cut, too long for its place or over other text"))
        for it in texts:
            t = " ".join(it.lines)
            if words_fault(t):
                out.append(_f("Z3", subj, "an empty value, a nil amount, a placeholder or a symbol"))
            if it.role in ("footer", "tick"):
                continue
            if any(not known(m["a"] or m["b"], (m["unit"] or "").strip()) for m in _FIGURE.finditer(t)):
                out.append(_f("Z4", subj, "an amount or a percent that is not in the report's own figures"))
    return out


def table(body: bytes, rows: list, what: str) -> bytes:
    """A CSV's or a brief's file given its slip when its rows pass (`lists`); else Refused."""
    if bad := lists(rows, what):
        raise Refused(bad)
    return checked(body)


_XL_TEXT = re.compile(r"<t(?: [^>]*)?>([^<]*)</t>")
_XL_CELL = re.compile(r"<c ([^>]*?)(?:/>|>(.*?)</c>)", re.S)
_XL_VALUE = re.compile(r"<v>([^<]*)</v>")


def workbook(body: bytes, needs: list[tuple[str, float]] = (), names: list[str] = ()) -> list:
    """A finished Excel file's faults, read back from the file itself: a cell that is an error or no number, a word for an empty value, a symbol, a nil
    amount written as text, an empty sheet, one of `names` on no sheet, or one of `needs` ((what, value) of the model it was made from) in no cell.
    One sheet is read at a time."""
    import html
    import io
    import zipfile
    out, texts, seen = [], set(), set()
    want = [(k, float(v)) for k, v in needs]
    with zipfile.ZipFile(io.BytesIO(body)) as z:
        if z.testzip():
            return [_f("Z6", "workbook", "the file is damaged")]
        for n in sorted(z.namelist()):
            if not (n.startswith("xl/worksheets/sheet") or n == "xl/sharedStrings.xml"):
                continue
            x = z.read(n).decode("utf-8")
            for t in _XL_TEXT.findall(x):
                t = html.unescape(t)
                texts.add(t)
                if t.strip() in ("None", "null", "NaN", "nan", "undefined") or _SYMBOL.search(t):
                    out.append(_f("Z6", f"workbook:{n[14:-4]}", f"prints '{t[:60]}'"))
            if n == "xl/sharedStrings.xml":
                continue
            cells = 0
            for a, inner in _XL_CELL.findall(x):
                cells += bool(inner)
                if 't="str"' in a and (m := _XL_VALUE.search(inner)):
                    texts.add(html.unescape(m.group(1)))
                    if m.group(1).strip() in ("None", "null", "NaN", "nan", "undefined"):
                        out.append(_f("Z6", f"workbook:{n[14:-4]}", f"prints '{m.group(1)}'"))
                elif 't="e"' in a:
                    out.append(_f("Z6", f"workbook:{n[14:-4]}", f"an error in a cell: {inner[:60]}"))
                elif (m := _XL_VALUE.search(inner)) and 't="' not in a:
                    try:
                        v = float(m.group(1))
                        if not math.isfinite(v):
                            raise ValueError
                        seen |= {k for k, w in want if abs(v - w) <= max(0.006, abs(w) * 1e-6)}
                    except ValueError:
                        out.append(_f("Z6", f"workbook:{n[14:-4]}", f"no number in a cell: {m.group(1)[:30]}"))
            if not cells:
                out.append(_f("Z6", f"workbook:{n[14:-4]}", "an empty sheet"))
    everything = "\n".join(texts).casefold()            # a sheet may keep a name as it was filed ("OOMA INC") where a page prints "Ooma"
    out += [_f("Z7", "workbook", f"{x} is counted and on no sheet") for x in names if x and x.casefold() not in everything][:5]
    out += [_f("Z7", "workbook", f"{k} is {v:,} in the model and in no cell") for k, v in want if k not in seen][:5]
    return out
