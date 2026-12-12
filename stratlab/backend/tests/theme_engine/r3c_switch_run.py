"""r3c: the switch-over's verdict on the golden set, end to end (not collected by pytest; about 20-50 s a theme for v1's deck):
v1's analysis deck made from the theme's captured v1 dive and reviewed (v1_grade: the reviewer's deterministic pass on the PDF), the
engine's whole gate on the golden model (the model's M and F gates with its three documents' C, P, N and L1-L9: switch.whole_gate), and
switch.judge's verdict (v2 with no P0, B or better and at least v1's grade).

Run it: PYTHONPATH=. python -m tests.theme_engine.r3c_switch_run [slug ...] (one line a theme, then each v2 P0)."""
from __future__ import annotations

import contextlib
import sys
import time
from types import SimpleNamespace

from app.theme_engine import store, switch, v1_grade
from app.theme_engine.gates.run import run_gates
from tests.theme_engine import r2b_fixtures as F


def golden_model(slug: str):
    """r2b_fixtures.golden's model, with each member's figures put through the figures stage's family bounds (figures/bounds.apply, as
    figures/company.company_figures does in production; the fixture reads the capture's rows without them, which the M and F gates would
    report as F3 P0s that a live build never has)."""
    from app.theme_engine.contracts import Claims
    from app.theme_engine.figures import bounds
    from app.theme_engine.model.build import build_model
    from tools import golden as G
    d = G.inputs(slug)
    model, about = F.golden(slug)
    mem, comps = G.membership_of(d)
    fam = {x.id: x.family for x in mem.layers}
    figs = {}
    for s, mc in model.companies.items():
        f = mc.figures
        if f is None:
            continue
        family = fam.get(mc.decision.layer_id or "", "")
        figs[s] = f.model_copy(update={"figures": bounds.apply(f.figures, family, f.history), "lender": bounds.apply(f.lender, family)})
    m = d.get("map") or {}
    model = build_model(mem, comps, figs, F.WHEN, claims=Claims(tailwinds=list(m.get("tailwinds") or []), risks=list(m.get("risks") or [])))
    return d, mem, model, figs, about


def verdict(slug: str) -> tuple[dict | None, dict, bool | None, str, float]:
    from tools import golden as G
    d = G.inputs(slug)
    st = store.Store(store.MemoryBackend())
    v1_grade._builds.clear()                     # the hourly budget is the server's, not this run's
    t = time.time()
    v1 = v1_grade.grade(d["region"], d["theme"], d["map"], d["dive"], st, kept_reader=lambda r, q: None,
                        turn=lambda: contextlib.nullcontext(True))
    took = time.time() - t
    d, mem, model, figs, about = golden_model(slug)
    rep = run_gates(mem, model, figs, None)
    v2 = switch.summary(switch.whole_gate(SimpleNamespace(model=model, report=rep, model_key="golden"), (about, d.get("primer"))))
    v1s = switch.summary(v1) if v1 else None
    ok, why = switch.judge(v1s, v2)
    return v1s, v2, ok, why, took


def main(slugs: list[str]) -> None:
    for slug in slugs or F.golden_slugs():
        v1, v2, ok, why, took = verdict(slug)
        a = f"v1 {v1['grade']} {v1['score']} {v1['counts']} ({took:.0f}s)" if v1 else "v1 none"
        print(f"{slug:20s} {a} | v2 {v2['grade']} {v2['score']} {v2['counts']} | passes={ok} {why}", flush=True)
        for f in v2["findings"]:
            if f["severity"] == "P0":
                print("    P0", f["code"], f["subject"], f["message"][:160], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
