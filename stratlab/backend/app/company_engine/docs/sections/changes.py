"""F: the company deck's page 21, "What changed since the last deck" (company plan section 4 row 21, phase 4), drawn first (after the cover)
when the company has an earlier published version: the card changes.py makes (model.changes): new results against the quarter before
and a year before, promises settled, holding and pledge changes, rating actions filed, the industry's own measures with a later period,
the results filing, and (COMPANY_FLAGS_AUDIENCE only, as pages 19 and 20) the checks of the filings that stand out now or no longer do.

Picture-first: tiles of the changes lead, then the results table and a table of the other changes. Every figure is a "chg:*" or "chgn:*"
id of the model (C1); the company's and the agencies' words are quoted as theirs. A deck with no earlier version has no page and says
nothing (nothing is missing); one whose card holds nothing for its reader has no page and the method page says so."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from . import flags as FLP
from .base import Ctx, cell, on_first_page, quoted, safe, section, text, usable

ACTION_WORDS = {"upgrade": "upgraded", "downgrade": "downgraded", "reaffirm": "reaffirmed", "watch": "put on watch", "withdrawn": "withdrawn",
                "not_cooperating": "marked issuer not cooperating", "assigned": "assigned"}
TILES_MOST = 6
ROWS_ON_PAGE = 5                 # the other changes on the page (filings first); every one in the appendix when there are more
ORDER = ("filing", "rating", "pledge", "flag", "hold:promoter", "promise", "hold", "biz")


def _rank(key: str) -> int:
    return next((i for i, p in enumerate(ORDER) if key.startswith(p)), len(ORDER))


def _card(ctx: Ctx) -> dict | None:
    c = ctx.model.changes
    return c if isinstance(c, dict) and c.get("schema") else None


def shows_flags(ctx: Ctx) -> bool:
    return FLP.allowed(ctx.audience)


def count(ctx: Ctx, c: dict) -> int:
    k = dict(c.get("counts") or {})
    if not shows_flags(ctx):
        k["flags_new"] = k["flags_cleared"] = 0
    return sum(int(v or 0) for n, v in k.items() if n != "total")


def _tiles(ctx: Ctx, c: dict) -> list[dict]:
    res = c.get("results") or {}
    tiles = []
    for line, label in (("sales", _sales_word(ctx)), ("profit", "Net profit")):
        if usable(ctx, f"chg:now@{line}"):
            sub = [{"text": f"in {res.get('quarter')}"}]
            if usable(ctx, f"chg:yoy@{line}"):
                sub = [{"text": f"in {res.get('quarter')}; "}, cell(ctx, f"chg:yoy@{line}"), {"text": f" on {res.get('year_ago_quarter')}"}]
            elif usable(ctx, f"chg:qoq@{line}"):
                sub = [{"text": f"in {res.get('quarter')}; "}, cell(ctx, f"chg:qoq@{line}"), {"text": f" on {res.get('prev_quarter')}"}]
            tiles.append({"label": label, "value": cell(ctx, f"chg:now@{line}"), "sub": sub, "series": []})
    hold = c.get("holding") or {}
    if usable(ctx, "chg:hold_pts@promoter"):
        tiles.append({"label": "Promoter holding", "value": cell(ctx, "chg:hold_pts@promoter"),
                      "sub": [{"text": f"{hold.get('since_quarter')} to {hold.get('quarter')}"}], "series": []})
    if usable(ctx, "chg:pledge_pts"):
        p = c.get("pledge") or {}
        tiles.append({"label": "Promoter shares pledged", "value": cell(ctx, "chg:pledge_pts"),
                      "sub": [{"text": f"{p.get('since_quarter')} to {p.get('quarter')}"}], "series": []})
    k = c.get("counts") or {}
    if k.get("promises_met") or k.get("promises_missed"):
        tiles.append({"label": "Promises settled", "value": cell(ctx, "chgn:promises_met"),
                      "sub": [{"text": "met; "}, cell(ctx, "chgn:promises_missed"), {"text": " missed"}], "series": []})
    if k.get("ratings"):
        tiles.append({"label": "Rating actions", "value": cell(ctx, "chgn:ratings"), "sub": [{"text": "filed since the last deck"}], "series": []})
    for b in c.get("business") or []:
        if len(tiles) >= TILES_MOST:
            break
        if usable(ctx, f"chg:biz_now@{b['id']}"):
            tiles.append({"label": str(b.get("name") or b["id"])[:40], "value": cell(ctx, f"chg:biz_now@{b['id']}"),
                          "sub": [{"text": f"in {b.get('period')}"}], "series": []})
            break
    if shows_flags(ctx) and (k.get("flags_new") or k.get("flags_cleared")) and len(tiles) < TILES_MOST:
        tiles.append({"label": "Checks now standing out", "value": cell(ctx, "chgn:flags_new"),
                      "sub": [cell(ctx, "chgn:flags_cleared"), {"text": " no longer"}], "series": []})
    return tiles[:TILES_MOST]


def _results_table(ctx: Ctx, c: dict):
    res = c.get("results")
    if not res:
        return None
    rows = []
    for r in res.get("rows") or []:
        ln = r["line"]
        rows.append(S.row(f"res:{ln}", {"line": text(_sales_word(ctx) if ln == "sales" else r.get("name") or ln), "now": cell(ctx, f"chg:now@{ln}"),
                                        "prev": safe(ctx, f"chg:prev@{ln}"),
                                        "qoq": safe(ctx, f"chg:qoq@{ln}"),
                                        "ago": safe(ctx, f"chg:year_ago@{ln}"),
                                        "yoy": safe(ctx, f"chg:yoy@{ln}")}))
    cols = [S.col("line", "Line"), S.col("now", res.get("quarter") or "Latest", True), S.col("prev", res.get("prev_quarter") or "Quarter before", True),
            S.col("qoq", "Change", True), S.col("ago", res.get("year_ago_quarter") or "A year before", True), S.col("yoy", "Change", True)]
    src = "the results filing (XBRL)" if res.get("source") == "results_filing" else "the stored statements"
    return S.table("changes_results", "The new quarter against the one before and a year before", cols, rows,
                   f"As reported, {res.get('basis') or 'consolidated'}, from {src}; the margin's changes are in points, the others in per cent; "
                   "a dash where no figure is stored or the base is nil or negative.", priority=1)


DASH = {"text": "–"}


def _row(key: str, what: dict, detail: list, when: dict | None = None, url: str = ""):
    """One change: what it is, the change in figures and words, its date (a cell of the model) and its filing's link."""
    return S.row(key, {"what": what, "detail": detail, "date": when or DASH,
                       "src": {"text": "Filing", "url": url} if str(url or "").startswith("http") else DASH})


def _other_rows(ctx: Ctx, c: dict) -> list:
    rows = []
    hold = c.get("holding") or {}
    for r in hold.get("rows") or []:
        cat = r["category"]
        rows.append(_row(f"hold:{cat}", text(f"{r.get('name')} holding"),
                         [cell(ctx, f"chg:hold_pts@{cat}"), {"text": ": from "}, cell(ctx, f"chg:hold_from@{cat}"),
                          {"text": f" in {hold.get('since_quarter')} to "}, cell(ctx, f"chg:hold_to@{cat}"), {"text": f" in {hold.get('quarter')}"}]))
    p = c.get("pledge")
    if p:
        rows.append(_row("pledge", text("Promoter shares pledged"),
                         [cell(ctx, "chg:pledge_from"), {"text": f" of the promoter group's shares in {p.get('since_quarter')} to "},
                          cell(ctx, "chg:pledge_to"), {"text": f" in {p.get('quarter')}"}]))
    for i, pr in enumerate(c.get("promises") or []):
        rows.append(_row(f"promise:{i}", text("Promise met" if pr.get("result") == "met" else "Promise missed"),
                         [quoted(_cut(pr.get("what"), 90), "company")],
                         cell(ctx, f"chg:promise_on@{i}") if usable(ctx, f"chg:promise_on@{i}") else None))
    for i, r in enumerate(c.get("ratings") or []):
        who = " ".join(x for x in (r.get("agency"), r.get("instrument")) if x)
        what = ACTION_WORDS.get(str(r.get("action") or ""), str(r.get("action") or "").replace("_", " "))
        detail = [quoted(who or "The agency", "filing"), {"text": f": {what}"}]
        if r.get("rating"):
            detail += [{"text": ", now "}, quoted(r["rating"], "filing")]
        rows.append(_row(f"rating:{i}", text("Rating action"), detail,
                         cell(ctx, f"chg:rating_date@{i}") if usable(ctx, f"chg:rating_date@{i}") else None, r.get("url") or ""))
    for b in c.get("business") or []:
        k = b["id"]
        if not usable(ctx, f"chg:biz_now@{k}"):
            continue
        detail = [cell(ctx, f"chg:biz_now@{k}"), {"text": f" in {b.get('period')}"}]
        if usable(ctx, f"chg:biz_since@{k}"):
            detail += [{"text": "; the last deck had "}, cell(ctx, f"chg:biz_since@{k}"), {"text": f" in {b.get('since_period')}"}]
        rows.append(_row(f"biz:{k}", quoted(str(b.get("name") or k)[:60], "company"), detail))
    if shows_flags(ctx):
        fl = c.get("flags") or {}
        # "flag:<id>:..." rows name the check printed (gates/flags X9 reads them: each is a check of the model)
        for f in fl.get("new") or []:
            rows.append(_row(f"flag:{f['id']}:new", text("Check of the filings"),
                             [text(f"{f.get('name')}: stands out now")]))
        for f in fl.get("cleared") or []:
            rows.append(_row(f"flag:{f['id']}:cleared", text("Check of the filings"), [text(f"{f.get('name')}: no longer stands out")]))
    fil = c.get("filing")
    if fil and usable(ctx, "chg:filing_date"):
        rows.append(_row("filing", text("Results filing"), [quoted(str(fil.get("title") or "Financial results")[:90], "filing")],
                         cell(ctx, "chg:filing_date"), fil.get("url") or ""))
    return rows


def _sales_word(ctx: Ctx) -> str:
    """A lender's or an insurer's top line is its revenue (the deck's own word for it), anyone else's its sales."""
    return "Revenue" if ctx.lender or ctx.insurer else "Sales"


def _cut(t, n: int) -> str:
    from ....theme_engine.narrative.text import whole_clause
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else whole_clause(t, n)


def changes(ctx: Ctx):
    c = _card(ctx)
    if c is None:
        return None                     # no earlier version: nothing is missing, so the method page says nothing
    if not count(ctx, c):
        ctx.omit("changes", "nothing new is filed or stored since the last deck")
        return None
    tiles = _tiles(ctx, c)
    blocks = []
    if tiles:
        blocks.append(S.visual("kpi_tiles", "changes_tiles", "What changed since the last deck", {"tiles": tiles},
                               "Each tile is one change since the deck before this one: the new quarter's figure and its change on a year "
                               "before, a holding's move in points, or a count of what was filed.", min_h=1.6))
    blocks.append(_results_table(ctx, c))
    rows = _other_rows(ctx, c)
    if not [b for b in blocks if b is not None] and not rows:
        ctx.omit("changes", "nothing new is filed or stored since the last deck")
        return None
    # gold196 (the recaptured golden set, 19 Dec: the results filings' margin and EPS rows made the results table taller, and the five
    # other changes no longer fitted under it: their table went to the appendix whole): the page keeps as many of them as fit beside the
    # tiles and the results (filings first), at least ROWS_LEAST, every one in the appendix when some are left off
    sec = None
    for n in range(min(ROWS_ON_PAGE, len(rows)), ROWS_LEAST - 1, -1):
        sec = section("changes", "changes", "What changed since the last deck", _headline(ctx, c), blocks + _other_tables(rows, n))
        if n <= ROWS_LEAST or on_first_page(sec):
            break
    return sec or section("changes", "changes", "What changed since the last deck", _headline(ctx, c), blocks)


ROWS_LEAST = 2


def _other_tables(rows: list, n: int) -> list:
    """The other changes on the page (the first `n`, filings first, in their order) and, when some are left off, every one in the appendix."""
    if not rows:
        return []
    cols = [S.col("what", "What"), S.col("detail", "Since the last deck"), S.col("date", "Date"), S.col("src", "Source")]
    first = sorted(range(len(rows)), key=lambda i: (_rank(rows[i]["key"]), i))[:n]
    out = [S.table("changes_other", "What else changed, as filed", cols, [rows[i] for i in sorted(first)],
                   "Holdings are shares of the company at each quarter's end; ratings and promises are as filed and said"
                   + ("; every change is in the appendix." if len(rows) > n else "."), priority=2)]
    if len(rows) > n:
        out.append(S.table("changes_all", "Every change since the last deck", cols, rows, priority=3, appendix=True))
    return out


def _n(c: dict, k: str) -> int:
    return int((c.get("counts") or {}).get(k) or 0)


def _headline(ctx: Ctx, c: dict) -> list[dict] | None:
    m = ctx.model
    res = c.get("results") or {}
    q, ya, pq = res.get("quarter"), res.get("year_ago_quarter"), res.get("prev_quarter")
    since = ["Since the deck of ", H.Ref("chg:since"), ", "]
    top = _sales_word(ctx).lower()
    rat, met, biz = _n(c, "ratings"), _n(c, "promises_met"), _n(c, "business")
    return H.first(m,
                   since + ["the results for " + str(q) + " were filed: " + top + " of ", H.Ref("chg:now@sales"), ", ", H.Ref("chg:yoy@sales"),
                            " on " + str(ya)] if q and ya else None,
                   since + ["the results for " + str(q) + " were filed: " + top + " of ", H.Ref("chg:now@sales"), ", ", H.Ref("chg:qoq@sales"),
                            " on " + str(pq)] if q and pq else None,
                   since + ["the results for " + str(q) + " were filed: " + top + " of ", H.Ref("chg:now@sales")] if q else None,
                   since + ["the promoter group's holding moved by ", H.Ref("chg:hold_pts@promoter")],
                   since + ["the promoter shares pledged went from ", H.Ref("chg:pledge_from"), " to ", H.Ref("chg:pledge_to")],
                   since + [H.Ref("chgn:ratings"), " rating action was filed" if rat == 1 else " rating actions were filed"] if rat else None,
                   since + [H.Ref("chgn:promises_met"), " promise was met and " if met == 1 else " promises were met and ",
                            H.Ref("chgn:promises_missed"), " missed"] if c.get("promises") else None,
                   since + [H.Ref("chgn:business"), " of the industry's own measures has a later figure" if biz == 1 else
                            " of the industry's own measures have a later figure"] if biz else None,
                   since + [H.Ref("chgn:flags_new"), " checks of the filings stand out now and ", H.Ref("chgn:flags_cleared"),
                            " no longer do"] if shows_flags(ctx) and (_n(c, "flags_new") or _n(c, "flags_cleared")) else None)
