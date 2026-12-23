"""F: the company deck's page 20, "Overlooked positives" (company plan section 4, phase 3): capacity commissioned, approvals and licences,
rating upgrades, debt repaid and the promoter group's market purchases, each with its filing (flags/rules.py's positive checks). Drawn
for the same readers as page 19 (sections/flags.allowed); with none filed the page is not drawn (nothing is missing: X7 asks for it only
when a positive stands out)."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...flags import rules as RL
from ...narrative import headlines as H
from . import flags as FL
from .base import CARDS_MIN, Ctx, cell, section, text, usable


def _opened(spans: list[dict]) -> list[dict]:
    """A fact as a line of its own in the table: its first letter a capital (a card's reads on from its name)."""
    if not spans or not str(spans[0].get("text") or "")[:1].islower() or spans[0].get("ref"):
        return spans
    t = spans[0]["text"]
    return [{**spans[0], "text": t[:1].upper() + t[1:]}, *spans[1:]]


def positives(ctx: Ctx):
    m = ctx.model
    if not FL.allowed(ctx.audience):
        return None
    got = [p for p in m.positives if RL.stands_out(p)]
    if not got:
        return None                   # none filed: nothing is missing (page 19's table lists every check), so not named on the method page
    items, found = [], []
    for p in got:
        i0 = FL.lead_facts(p)[0]
        fa = p.facts[i0]
        d = next((s for s in ("date", "end") if s in fa.slots and usable(ctx, f"flf:{s}@{p.id}.{i0}")), None)
        items.append({"date": cell(ctx, f"flf:{d}@{p.id}.{i0}") if d else text(fa.slots.get("end") or p.period.label or ""),
                      "name": text(FL._name(p)), "kind": FL.fact_spans(ctx, p, [i0])})
        found.append(S.row(f"positive:{p.id}", {"date": items[-1]["date"], "what": items[-1]["name"], "fact": _opened(items[-1]["kind"]),
                                                "src": FL._source_cell(fa)}))
    if len(got) < CARDS_MIN:
        # R210 (the owner's look at BHARTIARTL's deck: a page for one rating upgrade): one or two are lines, not a page of their own: they join
        # the page of the checks they balance
        ctx.join("positives", ("flags", "events", "ownership"), S.table(
            "positives_table", "Filed positives", [S.col("date", "Date"), S.col("what", "What"), S.col("fact", "As filed"), S.col("src", "Source")],
            found, "Capacity commissioned, approvals, rating upgrades, debt repaid and the "
            + ("insiders'" if ctx.model.header.region == "US" else "promoters'") + " market purchases of the last three years.",
            priority=2), "too few to fill a page of their own")
        return None
    blocks = [S.visual("event_line", "positives_line", "Filed positives, newest first", {"items": items, "cols": 1 if len(items) <= 3 else 2},
                       "Each card is one positive as filed: its date or period, what it is and the filing's own words.", min_h=2.0)]
    blocks.append(FL.readings_table(ctx, got, "positives_readings"))
    src = FL.sources_table(ctx, got, "positives_sources", appendix=False)
    if src is not None:
        blocks.append(src)
    i0 = FL.lead_facts(got[0])[0]
    d0 = next((x for x in ("date", "end") if x in got[0].facts[i0].slots and usable(ctx, f"flf:{x}@{got[0].id}.{i0}")), None)
    word = "positive" if len(got) == 1 else "positives"
    hl = H.first(m, [H.Ref("flags:positives"), f" overlooked {word} filed in the last three years, the latest on ", H.Ref(f"flf:{d0}@{got[0].id}.{i0}")]
                 if d0 else None, [H.Ref("flags:positives"), f" overlooked {word} filed in the last three years"])
    return section("positives", "positives", "Overlooked positives", hl, blocks)
