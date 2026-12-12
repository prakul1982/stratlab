"""F: the appendix: every company the theme names, counted or listed, with each figure in its state (the full companies appendix stays:
owner decision 10), and the sections left out of the document with why."""
from __future__ import annotations

from ...contracts import DocSection
from ...narrative import headlines as H
from .. import spec as S
from .base import NOTE_STATES, Ctx, by_revenue

KEYS = ("revenue", "ebitda", "net", "roce", "roe", "pe", "cap")
ROLE = {"core": "Counted", "conglomerate_segment": "Counted by segment", "adjacent": "Listed: adjacent", "supplier": "Listed: supplier",
        "customer": "Listed: customer", "unconfirmed": "Listed: under review", "excluded": "Left out"}


def appendix(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    rows = []
    for x in m.layers:
        for s in by_revenue(ctx, list(x.members) + list(x.adjacent)):
            d = m.companies[s].decision
            role = ROLE.get(d.role, d.role) if (d.counted() or d.role != "core") else "Listed: low confidence"
            if d.role == "conglomerate_segment" and s not in x.members:
                role = "Listed: segment not attributed"
            cells = {"name": S.name_cell(m, s), "part": S.layer_cell(m, x.def_.id), "role": S.text_cell(role)}
            for k in KEYS:
                cells[k] = S.ref_cell(m, f"co:{s}:{k}")
            rows.append(S.row(s, cells))
    if not rows:
        ctx.omit("appendix", "no company named")
        return None
    cols = [S.col("name", "Company"), S.col("part", "Part"), S.col("role", "Counted or listed")] + [S.col(k, S.fmt.label(k), True) for k in KEYS]
    blocks = [S.table("companies", "Every company's figures", cols, rows, NOTE_STATES, appendix=True)]
    return S.section("appendix", "appendix", "Appendix", H.for_section("appendix", m), blocks)
