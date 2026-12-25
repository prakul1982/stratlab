"""F: the tailwinds and risks (lens/claims: one selection for every document, C4, N5-N7) and the dated events of the companies counted."""
from __future__ import annotations

import re

from ...contracts import DocSection
from ...lens import claims as CL
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, counted_layers

NOTE = "Dated source: a dated headline or filing from a listed outlet mentions it (not a check of it). General background: AI, no source."
EVENT_WORDS = {"results_due": "Results due", "results_filed": "Results filed", "action": "Corporate action", "red_flag": "Red flag",
               "fund_raise": "Fund raise", "insider_buy": "Insider buying", "pledge": "Pledge"}
LINE_MAX = 16          # the dated events drawn on the line (all of them are in the table)


def claim_items(ctx: Ctx) -> list[dict]:
    m = ctx.model
    shown = CL.for_model(m)
    items = []
    for side, xs, key in (("tailwind", shown.tailwinds, "tailwinds"), ("risk", shown.risks, "risks")):
        for i, c in enumerate(xs):
            src = c.get("source") if CL.dated(c) else None
            item = {"key": f"{key}:{i}", "side": side, "claim": S.text_cell(c["text"], ai=True),
                    "tag": S.text_cell("Dated source" if src else "General background")}
            if src:
                cite = []          # design round 1: the date and the outlet (the headline itself ran the page over)
                if src.get("at"):
                    cite.append(S.ref_cell(m, f"claim:{key}:{i}:at"))
                if src.get("outlet"):
                    if src.get("at"):
                        cite.append({"text": " · "})
                    cite.append({"text": str(src["outlet"]), "outlet": True})
                item["source"] = {"outlet": src.get("outlet"), "url": src.get("url")}
                item["cite"] = cite
            items.append(item)
    # one of each in turn, as the deck's page reads (v1): tailwind, risk, tailwind, ...
    tw = [x for x in items if x["side"] == "tailwind"]
    rk = [x for x in items if x["side"] == "risk"]
    out = []
    for i in range(max(len(tw), len(rk))):
        out += ([tw[i]] if i < len(tw) else []) + ([rk[i]] if i < len(rk) else [])
    return out


def claims(ctx: Ctx) -> DocSection | None:
    """Tailwinds and risks; in the analysis deck and on the page, with the questions the figures raise (design round 1: they had a page of
    their own beside the findings, now on the cover)."""
    from .overview import question_items
    items = claim_items(ctx)
    asks = question_items(ctx) if ctx.kind != "guide" else []       # the guide asks its questions on a page of its own (with a primer)
    if not items:
        ctx.omit("claims", "the map names no tailwind or risk that passes the checks")
        return None
    blocks = [S.visual("icons", "claims", "Tailwinds and risks", {"claims": True, "items": items, "cols": 2},
                       "Tailwinds on the left, risks on the right, those with a dated source first.", excluded_note=NOTE, min_h=3.0)]
    if asks:            # the questions as lines under the claims (each comes from a figure that stands out; the figures do not answer it)
        from ...contracts import Block
        head = "A question the figures raise, which they do not answer:" if len(asks) == 1 else \
            "Questions the figures raise, which they do not answer:"
        rows = [{"key": "questions_raised:head", "spans": [{"text": head}]}]
        rows += [{"key": a["key"], "spans": list(a["text"])} for a in asks]
        blocks.append(Block(kind="text", id="questions_raised", title="Questions the figures raise", rows=rows,
                            data_refs=[sp["ref"] for r in rows for sp in r["spans"] if sp.get("ref")], priority=3, min_h=0.4))
    return S.section("claims", "claims", "Tailwinds and risks", H.for_section("claims", ctx.model), blocks)


EVENTS_MIN = 3
# Release 228 (the analyst's F30: "Corporate action · Corporate action" on every US dividend): what an action is, off the front of its words; its
# amount stays out (a page prints no figure without its source)
_ACTION = re.compile(r"\s*(interim dividend|final dividend|special dividend|dividend|stock split|split|bonus issue|bonus|rights issue|rights|buyback|demerger|spin-?off|"
                     r"merger|income distribution|distribution)\b", re.I)


def action_name(words: str) -> str:
    m = _ACTION.match(words)
    return m.group(1)[:1].upper() + m.group(1)[1:].lower() if m else ""


def events(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    counted = {s for x in counted_layers(ctx) for s in x.members}
    rows = []
    for s in sorted(m.events):
        if s not in counted:
            continue
        for i, e in enumerate(m.events[s]):
            if not e.get("date"):
                continue
            words = str(e.get("text") or "").strip()
            text = words if words and not S.numbers_in(words) else (e.get("kind") == "action" and action_name(words)) or EVENT_WORDS.get(e.get("kind"), "Event")
            rows.append(S.row(f"{s}:{i}", {"on": S.ref_cell(m, f"co:{s}:event:{i}:date"), "name": S.name_cell(m, s),
                                           "kind": S.text_cell(EVENT_WORDS.get(e.get("kind"), "Event")), "what": S.text_cell(text)},
                              date=e["date"]))
    if not rows:
        ctx.omit("events", "no dated event of a company counted")
        return None
    rows.sort(key=lambda r: (r["date"], r["key"]))
    # R211 (the owner's Automotive deck, page 22: "Bosch, 23 Dec, Corporate action" twice and one results day on a page of its own): the same company's
    # same event of a day is one, and fewer than EVENTS_MIN of them are no page
    seen: set = set()
    rows = [r for r in rows if not ((k := (r["key"].split(":")[0], r["date"], r["cells"]["kind"]["text"], r["cells"]["what"]["text"])) in seen or seen.add(k))]
    if len(rows) < EVENTS_MIN:
        ctx.omit("events", "too few dated events of the companies counted to fill a page")
        return None
    items = [{"key": r["key"], "date": r["cells"]["on"], "name": r["cells"]["name"], "kind": r["cells"]["kind"]} for r in rows[:LINE_MAX]]
    # gold190 (live US software and semiconductors, analysis page 22 "a continued page of 'Events'"): the line's cards (a date, a name, a
    # kind) drawn two to a row needed more than a page from 11 events on, so the line was cut in two and its second half had a page of its
    # own (D2); up to eight stay two to a row (as before), up to twelve three, sixteen four, so that the line always fits one page
    # (layout: 4.85 in of 5.28 for twelve or sixteen cards of the longest names)
    cols = 2 if len(items) <= 8 else 3 if len(items) <= 12 else 4
    blocks = [S.visual("event_line", "event_line", "Dated events", {"items": items, "members": [i["key"] for i in items], "table": "events_table",
                                                                   "cols": cols,
                                                                   "dropped": [{"member": r["key"], "why": "beyond the first sixteen"}
                                                                               for r in rows[LINE_MAX:]]},
                       "Each mark is one company's dated event: results due or filed, a corporate action or a red flag."),
              S.table("events_table", "Events", [S.col("on", "Date", True), S.col("name", "Company"), S.col("kind", "Kind"),
                                                S.col("what", "What")], rows)]
    return S.section("events", "events", "Events", H.for_section("events", m), blocks)
