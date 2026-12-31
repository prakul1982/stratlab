"""F: the company deck's page 17, "What moves the stock" (company plan section 4, phase 2): the share's closes against its index over the
window stored (model.price: a year of daily closes, else ten years of month ends; the index rebased to the share's first close), with its
results days and rating actions marked; how the share moved on each results day against the index; and the risks the company names in its
own documents (quote-checked, dated), with the sensitivities only where the company states them.

The lead picture is the price line when closes are stored, else the results-day moves. A company with neither, and no risk named, has no
page: it is named on the method page. Nothing here computes a number: every figure is a "px:*", "move:*" or "rating:*" id."""
from __future__ import annotations

from .... import results_react
from ....theme_engine.docs import spec as S
from ...gates.advice import banned_in
from ...narrative import headlines as H
from .base import CARDS_MIN, Ctx, card_cols, cell, quoted, raw, section, source_words, text, under_half, usable

MIN_CLOSES = 20
MONTHS_FROM = 24             # month-end closes are drawn over the years when there are at least this many; else the year's daily closes
MOVES_MOST = 12
RISKS_MOST = 5
RISK_WORDS = 180


MARK_DAYS = 7               # cdeck3b (builder A's request): markers of one kind this close are one marker (two agencies' actions a day apart)


def merged_markers(markers: list[dict], days: int = MARK_DAYS) -> list[dict]:
    """The markers with those of one kind within `days` of the one before kept as one (the first), so two triangles never sit on each
    other; the key under the chart names the kind once. Pure."""
    from datetime import date
    out: list[dict] = []
    last: dict = {}
    for mk in sorted(markers, key=lambda x: (str(x.get("date") or ""), str(x.get("key") or ""))):
        try:
            d = date.fromisoformat(str(mk.get("date"))[:10])
        except ValueError:
            continue
        prev = last.get(mk.get("key"))
        if prev is not None and (d - prev).days <= days:
            continue
        out.append(dict(mk))
        last[mk.get("key")] = d
    return out


def _closes(ctx: Ctx) -> tuple[str, list[dict]]:
    """("close" | "month", the points) of the window drawn: of the daily year and the month ends (MONTHS_FROM of them or more), the one the
    stored index covers most (the index is rebased over one window), the longer when they tie."""
    p = ctx.model.price
    on_index = {c.date for c in p.index_rebased if c.date}
    cands = []
    for field, xs, least in (("month", p.closes_month_end, MONTHS_FROM), ("close", p.closes, MIN_CLOSES)):
        pts = [{"date": c.date, "value": raw(ctx, f"px:{field}@{c.date}"), "cell": cell(ctx, f"px:{field}@{c.date}")}
               for c in xs if c.date and usable(ctx, f"px:{field}@{c.date}")]
        if len(pts) >= least:
            cands.append((sum(1 for x in pts if x["date"] in on_index), field == "month", field, sorted(pts, key=lambda x: x["date"])))
    if not cands:
        return "", []
    _n, _m, field, pts = max(cands, key=lambda c: (c[0], c[1]))
    return field, pts


def _index(ctx: Ctx, pts: list[dict]) -> list[dict]:
    if not pts:
        return []
    d0, d1 = pts[0]["date"], pts[-1]["date"]
    xs = [c for c in ctx.model.price.index_rebased if c.date and d0 <= c.date <= d1 and usable(ctx, f"px:index@{c.date}")]
    return sorted(({"date": c.date, "value": raw(ctx, f"px:index@{c.date}"), "cell": cell(ctx, f"px:index@{c.date}")} for c in xs),
                  key=lambda x: x["date"])


def _moves(ctx: Ctx) -> list[int]:
    ms = ctx.model.price.results_moves
    got = [i for i in range(len(ms)) if usable(ctx, f"move:date@{i}") and usable(ctx, f"move:pct@{i}")]
    return sorted(got, key=lambda i: ms[i].results_date)[-MOVES_MOST:]


def _risks(ctx: Ctx) -> list[tuple[int, dict]]:
    from ....theme_engine.narrative.text import figures_in, whole_clause
    out = []
    for i, r in enumerate(ctx.model.business.risks_named):
        t = " ".join(str(r.text or "").split())
        if t and not figures_in(t) and not banned_in(t):
            out.append((i, text(whole_clause(t, RISK_WORDS) if len(t) > RISK_WORDS else t, ai=True)))
        elif r.quote:
            q = " ".join(str(r.quote).split())
            out.append((i, quoted(whole_clause(q, RISK_WORDS) if len(q) > RISK_WORDS else q, "company")))
        if len(out) >= RISKS_MOST:
            break
    return out


def _out(mv) -> str:
    """When the results came out, for the row. ov r1 (HDFC Bank's results of Saturday 17 Oct 2026, "During market hours"): with neither close of the
    move that day's own, the market was shut that day."""
    if mv.when and mv.measured_to and mv.results_date and str(mv.results_date)[:10] not in (str(mv.measured_from)[:10], str(mv.measured_to)[:10]):
        return "With the market shut"
    return results_react.WHEN.get(mv.when, "–").capitalize()


def risks(ctx: Ctx):
    m = ctx.model
    field, pts = _closes(ctx)
    moves = _moves(ctx)
    named = _risks(ctx)
    if not pts and len(moves) < 2 and not named:
        ctx.omit("risks", "no past closes, results-day moves or named risks are stored for the company yet")
        return None
    blocks = []
    if pts:
        idx = _index(ctx, pts)
        markers = []
        for i in moves:
            markers.append({"date": m.price.results_moves[i].results_date, "key": "R", "name": "results day"})
        for i, r in enumerate(m.ratings):
            if usable(ctx, f"rating:date@{i}"):
                markers.append({"date": r.date, "key": "A", "name": "rating action"})
        markers = merged_markers(markers)
        span = "month ends" if field == "month" else "daily closes"
        iname = "its index"
        meta = {"line": [{"date": p["date"], "value": p["value"], "cell": p["cell"]} for p in pts], "line_name": "The share",
                "markers": markers}
        if len(idx) >= 2:
            meta.update(index=[{"date": p["date"], "value": p["value"], "cell": p["cell"]} for p in idx], index_name=iname)
        if len(idx) >= 2 and m.price.index_name:
            meta["index_name"] = m.price.index_name
        blocks.append(S.visual("price_events", "price_line", f"The share's {span}" + (f" against {iname}" if len(idx) >= 2 else ""), meta,
                               "The line is the share's close" + (f"; the grey line is {iname}, rebased to the share's first close"
                                                                  if len(idx) >= 2 else "") + ". Results days and rating actions are marked "
                               "under the chart.", min_h=3.0))
        said = [{"text": "Closes to "}, cell(ctx, f"px:{field}_to")]              # rel225: the last close drawn, never the page's own price date
        if len(idx) >= 2 and m.price.index_name:
            said += [{"text": "; the index is "}, {"text": m.price.index_name, "name": "index"}]
        blocks.append(S.words("price_dates", said + [{"text": "."}], priority=3))
    if len(moves) >= 2:
        own = [{"label": cell(ctx, f"move:date@{i}")["text"], "value": raw(ctx, f"move:pct@{i}"), "cell": cell(ctx, f"move:pct@{i}")}
               for i in moves]
        groups = [{"name": "The share, on its results", "key": "move", "points": own}]
        ix = [{"label": cell(ctx, f"move:date@{i}")["text"], "value": raw(ctx, f"move:index_pct@{i}"), "cell": cell(ctx, f"move:index_pct@{i}")}
              for i in moves if usable(ctx, f"move:index_pct@{i}")]
        if len(ix) >= 2:
            groups.append({"name": "The index, the same sessions", "key": "index", "points": ix})
        if not pts:
            blocks.append(S.visual("small_multiples", "results_moves", "How the share moved on its results days",
                                   {"groups": groups, "shared": True, "cols": len(groups)},
                                   "A point a results day, oldest on the left: the share's move on the results, and the index's beside it on the "
                                   "same scale.", min_h=2.6))
        # rel225 (Microsoft's results of 29 Jul 2026, out after the close, read -0.7%, that day's own move, beside a next session of +15.5%): the
        # move is of the session that answered the results, and the row names it
        ms = m.price.results_moves
        timed, spans = any(ms[i].when for i in moves), any(ms[i].measured_to for i in moves)
        rows = [S.row(f"m{i}", {"date": cell(ctx, f"move:date@{i}"), **({"when": text(_out(ms[i]))} if timed else {}),
                                **({k: cell(ctx, f"move:{k}@{i}") if usable(ctx, f"move:{k}@{i}") else text("–") for k in ("to", "from")} if spans else {}), "own": cell(ctx, f"move:pct@{i}"),
                                "ix": cell(ctx, f"move:index_pct@{i}") if usable(ctx, f"move:index_pct@{i}") else text("–")})
                for i in reversed(moves)]
        blocks.append(S.table("moves_table", "Results days: the share and the index", [S.col("date", "Results day"), *([S.col("when", "Out")] if timed else []),
                              *([S.col("to", "Close of"), S.col("from", "Against the close of")] if spans else []), S.col("own", "The share", True), S.col("ix", "The index", True)], rows,
                              "The change in the close: results out before the close, that day's against the day before's; results out after it, the "
                              "next session's against that day's; out with the market shut, the next session's against the last one's" + ("" if all(ms[i].when for i in moves) else "; where the time isn't known, the session "
                              "after against the session before") + ".", priority=2))
    if named:
        rows = []
        for i, c in named:
            r = m.business.risks_named[i]
            src = r.source_ref
            rows.append(S.row(f"risk:{i}", {"risk": c, "src": ({"text": source_words(src), "url": src.ref} if src and str(src.ref).startswith("http")
                                                               else text(source_words(src)))}))
        cards = [{"title": text(source_words(m.business.risks_named[i].source_ref)) if m.business.risks_named[i].source_ref else text("Its documents"),
                  "text": c} for i, c in named]
        lead = S.visual("icons", "risks_cards", "The risks the company names in its own documents", {"items": cards, "cols": card_cols(len(cards))},
                        "Each card is one risk as the company names it, read by AI from its presentations and reports and checked against its "
                        "own words; no figure is taken from these lines.", min_h=2.4)
        if not blocks and (len(named) < CARDS_MIN or under_half(lead)):
            # cfix191: too few to lead a page (one or two cards on an empty page): they join the filings page, whose cards leave it
            # room (base.join; deck.build places them, and the method page says where). gold196 (the recaptured MSFT, 19 Dec: three
            # one-line risks on a page of their own, 45% drawn, W6): so do cards too short to fill half a page
            ctx.join("risks", ("events",), S.table(
                "risks_named", "Risks the company names", [S.col("risk", "In its own documents"), S.col("src", "Where")], rows,
                "Read by AI from the company's presentations and reports and checked against its own words; no figure is taken from these "
                "lines.", priority=2), "no past closes or results-day moves are stored for the company yet, and the risks named in its "
                "documents are too few to fill a page of their own")
            return None
        if not blocks:              # no closes or results-day moves: the risks it names lead, a card each, with where it names them
            blocks.append(lead)
            return section("risks", "risks", "What moves the stock", H.first(m, [H.Name(ctx.sym), " names its own risks in its "
                                                                                  "documents; no past closes are stored for it yet"]), blocks)
        blocks.append(S.table("risks_named", "Risks the company names", [S.col("risk", "In its own documents"), S.col("src", "Where")], rows,
                              "Read by AI from the company's presentations and reports and checked against its own words; no figure is "
                              "taken from these lines.", priority=2))
    return section("risks", "risks", "What moves the stock", _headline(ctx, pts, moves), blocks)


def _headline(ctx: Ctx, pts: list[dict], moves: list[int]) -> list[dict] | None:
    m = ctx.model
    tries = []
    if moves:
        i = moves[-1]            # ov r1 ("moved -0.8% on the 11 Nov results day", results out after that day's close): the results moved it, on whichever session
        tries.append(["The share moved ", H.Ref(f"move:pct@{i}"), " on its results of ", H.Ref(f"move:date@{i}"), ", against ",
                      H.Ref(f"move:index_pct@{i}"), " for the index"])
        tries.append(["The share moved ", H.Ref(f"move:pct@{i}"), " on its latest results, of ", H.Ref(f"move:date@{i}")])
    if pts:
        tries.append(["The share closed at ", H.Ref(f"px:close@{pts[-1]['date']}"), " on its latest day stored, in a "
                      "year's range of ", H.Ref("px:low52"), " to ", H.Ref("px:high52")])
    return H.first(m, *tries)
