"""H: the gates run together, with the grade (plan 5): score = 100 - 3 x P1 - P2; A >= 95, B >= 85, C >= 70, else F; any P0 is an F and
blocks publishing (passed False)."""
from __future__ import annotations

from collections import Counter

from .. import hashing
from ..contracts import CompanyFigures, Finding, GateReport, Membership, ThemeModel
from . import figures as F
from . import membership as M


def grade(findings: list[Finding]) -> GateReport:
    c = Counter(f.severity for f in findings)
    score = max(0, 100 - 3 * c["P1"] - c["P2"])
    g = "F" if c["P0"] else "A" if score >= 95 else "B" if score >= 85 else "C" if score >= 70 else "F"
    return GateReport(stage="run", findings=findings, counts={k: c[k] for k in ("P0", "P1", "P2")}, score=score, grade=g, passed=not c["P0"])


def run_gates(mem: Membership, model: ThemeModel, figs: dict[str, CompanyFigures], pieces: dict[str, str] | None = None,
              descriptions: dict | None = None, previous: Membership | None = None) -> GateReport:
    findings = M.check(mem, model, descriptions, previous) + F.check(model, figs, pieces)
    findings.sort(key=lambda f: (f.severity, f.code, f.subject))
    r = grade(findings)
    return r.model_copy(update={"input_hash": hashing.model_hash(model)})
