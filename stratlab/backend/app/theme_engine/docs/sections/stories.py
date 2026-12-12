"""F: the tailwinds and risks (lens/claims: one selection for every document, C4, N5-N7) and the dated events of the companies counted."""
from __future__ import annotations

from ...contracts import DocSection
from ...lens import claims as CL
from ...narrative import headlines as H
from .. import spec as S
from .base import Ctx, counted_layers

NOTE = ("Dated source: a dated headline or filing from a listed outlet mentions it; it is not a check of the claim. General background: "
        "written by AI from general knowledge, with no dated source.")
EVENT_WORDS = {"results_due": "Results due", "results_filed": "Results filed", "action": "Corporate action", "red_flag": "Red flag",
               "fund_raise": "Fund raise", "insider_buy": "Insider buying", "pledge": "Pledge"}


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
                cite = []
                head = str(src.get("headline") or "").strip()
                if head and not S.numbers_in(head):
                    cite.append({"text": head + " · "})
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
    items = claim_items(ctx)
    if not items:
        ctx.omit("claims", "the map names no tailwind or risk that passes the checks")
        return None
    blocks = [S.visual("icons", "claims", "Tailwinds and risks", {"claims": True, "items": items, "cols": 2},
                       "Tailwinds on the left, risks on the right, those with a dated source first.", excluded_note=NOTE, min_h=3.0)]
    return S.section("claims", "claims", "Tailwinds and risks", H.for_section("claims", ctx.model), blocks)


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
            text = words if words and not S.numbers_in(words) else EVENT_WORDS.get(e.get("kind"), "Event")
            rows.append(S.row(f"{s}:{i}", {"on": S.ref_cell(m, f"co:{s}:event:{i}:date"), "name": S.name_cell(m, s),
                                           "kind": S.text_cell(EVENT_WORDS.get(e.get("kind"), "Event")), "what": S.text_cell(text)},
                              date=e["date"]))
    if not rows:
        ctx.omit("events", "no dated event of a company counted")
        return None
    rows.sort(key=lambda r: (r["date"], r["key"]))
    items = [{"key": r["key"], "date": r["cells"]["on"], "name": r["cells"]["name"], "kind": r["cells"]["kind"]} for r in rows[:16]]
    blocks = [S.visual("event_line", "event_line", "Dated events", {"items": items, "members": [i["key"] for i in items], "table": "events_table",
                                                                   "dropped": [{"member": r["key"], "why": "beyond the first sixteen"}
                                                                               for r in rows[16:]]},
                       "Each mark is one company's dated event: results due or filed, a corporate action or a red flag."),
              S.table("events_table", "Events", [S.col("on", "Date", True), S.col("name", "Company"), S.col("kind", "Kind"),
                                                S.col("what", "What")], rows)]
    return S.section("events", "events", "Events", H.for_section("events", m), blocks)
