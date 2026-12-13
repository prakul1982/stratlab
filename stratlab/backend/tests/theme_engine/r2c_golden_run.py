"""r2c: the release 2 end-to-end gate run on the golden set: builder B's three DocSpecs (docs/web.all_three) for each golden theme, the
web page's visuals at both width classes (serve_web.scenes_of -> layout/blocks.scene_for), the analysis deck and the guide laid out as
decks (bridge.a_spec -> layout/blocks.to_sections -> paginate -> compose), and every documents' gate (gates/run.run_docs: B's
docs/spec.check, C2, C6, P1, P2, L1-L9), graded.

Run it whole: PYTHONPATH=. python -m tests.theme_engine.r2c_golden_run [slug ...] (prints one line a theme and a count by finding)."""
from __future__ import annotations

import collections
import sys

from app.theme_engine import serve_web
from app.theme_engine.contracts import GateReport, to_json
from app.theme_engine.docs import web
from app.theme_engine.gates import run
from tests.theme_engine import r2b_fixtures as F


def report(slug: str, layout: bool = True) -> GateReport:
    model, about = F.golden(slug)
    docs = {k: to_json(v) for k, v in web.all_three(model, about, None, F.golden_primer(slug)).items()}     # design r2: with its primer
    if not layout:
        return run.run_docs(model, docs)
    return run.run_docs(model, docs, scenes=serve_web.scenes_of(docs["web"]), paged=("analysis", "guide"))


def main(slugs: list[str]) -> None:
    for slug in slugs or F.golden_slugs():
        r = report(slug)
        by = collections.Counter((f.code, f.severity) for f in r.findings)
        print(f"{slug:24s} {r.grade:10s} {r.score:3d} {r.counts} {dict(sorted(by.items()))}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
