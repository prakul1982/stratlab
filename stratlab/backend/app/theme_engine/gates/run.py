"""H: the gates run together, with the grade (plan 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, else F; any P0 is an F and
blocks publishing (passed False).

r1m: a report with no P0 whose checks lacked what they test is graded "incomplete", never A-C (`incomplete`): no counted member with
figures (the F checks and M3/M6's revenue shares test nothing), revenue for under half of the counted members, no must-consider list read
(M7 tests nothing), or a conglomerate member with no stored segment (F5 counts none of it). The score is still computed; `passed` still
means no P0 (publishing is the THEME_ENGINE flag's, per theme), and the report says what is missing.

r2c (release 2): the documents' gates, consistency C1-C6, parity P1-P2 and layout L1-L9, run on the DocSpecs and scenes made from one model
(`run_docs`), graded the same way; `combined` grades the model's and the documents' findings together (one score, one grade). A check whose
module or resolver is not in the build is said in `incomplete` (the grade is then "incomplete", never A-C)."""
from __future__ import annotations

from collections import Counter

from .. import hashing
from ..contracts import CompanyFigures, Finding, GateReport, Membership, ThemeModel, to_json
from . import figures as F
from . import membership as M

SEVERITY_ORDER = {"P0": 0, "P1": 1, "P2": 2}


def grade(findings: list[Finding], incomplete: list[str] | None = None) -> GateReport:
    c = Counter(f.severity for f in findings)
    score = max(0, 100 - 3 * c["P1"] - c["P2"])
    g = "F" if c["P0"] else "incomplete" if incomplete else "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"
    return GateReport(stage="run", findings=findings, counts={k: c[k] for k in ("P0", "P1", "P2")}, score=score, grade=g, passed=not c["P0"],
                      incomplete=list(incomplete or []))


def incomplete(mem: Membership, figs: dict[str, CompanyFigures] | None) -> list[str]:
    """What the checks needed and the build did not have (see the module's note), each said with the checks it leaves untested."""
    figs = figs or {}
    out = []
    counted = sorted(d.symbol for d in mem.decisions if d.counted())

    def usable(s, key=None):
        f = figs.get(s)
        if f is None:
            return False
        return any(v.usable() for v in f.figures.values()) if key is None else bool(key in f.figures and f.figures[key].usable())
    if counted:
        if not any(usable(s) for s in counted):
            out.append(f"figures: none of the {len(counted)} counted members has stored figures, so the figures checks (F1-F9) and the "
                       "revenue shares of M3 and M6 test nothing")
        else:
            no_rev = [s for s in counted if not usable(s, "revenue")]
            if len(no_rev) * 2 > len(counted):
                out.append(f"revenue: {len(no_rev)} of the {len(counted)} counted members have no revenue figure, so the revenue checks (M3, "
                           "M6, F2, F5) read under half of the theme")
    if not any(r.source in ("must_list", "index_list") for r in mem.recall_report):
        out.append("must-lists: no must-consider list (a curated or index list) was read for this theme, so M7 tests nothing")
    congl = sorted(d.symbol for d in mem.decisions if d.role == "conglomerate_segment")
    seg_ev = {d.symbol for d in mem.decisions if any(e.kind == "segment" for e in d.evidence)}
    no_seg = [s for s in congl if s not in seg_ev]
    if no_seg:
        out.append(f"segments: {len(no_seg)} conglomerate member(s) ({', '.join(no_seg[:5])}{'...' if len(no_seg) > 5 else ''}) have no stored "
                   "segment, so F5 counts none of them: they are listed, in no total")
    return out


def run_gates(mem: Membership, model: ThemeModel, figs: dict[str, CompanyFigures], pieces: dict[str, str] | None = None,
              descriptions: dict | None = None, previous: Membership | None = None) -> GateReport:
    findings = M.check(mem, model, descriptions, previous) + F.check(model, figs, pieces)
    findings.sort(key=lambda f: (f.severity, f.code, f.subject))
    r = grade(findings, incomplete(mem, figs))
    return r.model_copy(update={"input_hash": hashing.model_hash(model)})


def _sorted(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (SEVERITY_ORDER.get(f.severity, 9), f.code, f.subject, f.message))


def run_docs(model: ThemeModel, docs: dict, scenes: dict | None = None, pages: list | None = None, pagination=None,
             required: list[str] | tuple = (), resolver=None, paged: tuple[str, ...] = ()) -> GateReport:
    """The documents' gates (C, P, L) on what one model made: `docs` {"web" | "analysis" | "guide": DocSpec or its JSON}, the web's visual
    `scenes` ({block id: {"wide", "narrow"}}), a document's laid-out `pages` (with its pagination and required sections), and the
    documents named in `paged` ("analysis", "guide") laid out as decks here and checked page by page (L1-L9)."""
    from . import consistency as C
    from . import layout as L
    from . import parity as P
    findings = C.check(model, docs, resolver) + P.check(model, docs, resolver)       # no resolver: builder B's spec checks (consistency)
    findings += F.f4_docs(model, {k: v for k, v in docs.items() if v is not None and not isinstance(v, str)}) if _has_docs(docs) else []
    if _has_docs(docs):                                  # design round 1: D5-D7 (titles that state a finding, company lines, empty sections)
        from . import design
        findings += design.doc_checks(model, {k: v for k, v in docs.items() if v is not None and not isinstance(v, str)})
        from . import money                              # rel225: no rupee sign, crore or lakh in a US theme's documents
        for k, v in docs.items():
            if v is not None and not isinstance(v, str):
                findings += money.check(v if isinstance(v, dict) else to_json(v), model.header.region, k)
    findings += L.check(pages, pagination, required, scenes, {k: docs.get(k) for k in paged if docs.get(k) is not None})
    notes = C.incomplete_notes(resolver or C.Resolver())
    if scenes or pages is not None or paged:
        notes += L.incomplete_notes()
    r = grade(_sorted(findings), notes)
    return r.model_copy(update={"stage": "docs", "input_hash": hashing.model_hash(model)})


def _has_docs(docs: dict) -> bool:
    """Whether the documents are DocSpecs (or their JSON): F4's documents' half reads their sections."""
    return any(isinstance(v, dict) and "sections" in v or hasattr(v, "sections") for v in (docs or {}).values())


NOTHING_TO_READ = ("documents: not built", "figures: none")


def refused(report: GateReport) -> GateReport:
    """A build whose documents could not be made, or none of whose companies has a figure, is no build to serve (the owner, December 2026: "a deck offered
    while graded incomplete"): a P0, so the last good build stands and Admin is told, where it was a note beside a grade that passed."""
    why = [n for n in report.incomplete if n.startswith(NOTHING_TO_READ)]
    if not why or any(f.code == "X0" for f in report.findings):
        return report
    r = grade([Finding(code="X0", severity="P0", subject=n.split(":")[0], message=n) for n in why] + list(report.findings), report.incomplete)
    return r.model_copy(update={"stage": report.stage, "input_hash": report.input_hash})


def combined(*reports: GateReport) -> GateReport:
    """One grade over several reports' findings (e.g. the model's run_gates and its documents' run_docs)."""
    findings = _sorted([f for r in reports for f in r.findings])
    notes = [n for r in reports for n in r.incomplete]
    r = grade(findings, notes)
    hashes = {x.input_hash for x in reports if x.input_hash}
    return r.model_copy(update={"stage": "combined", "input_hash": hashes.pop() if len(hashes) == 1 else ""})
