"""F: the company deck's page 3, "Segments" (company plan section 4, phase 2): the company's revenue by reported segment over the periods
stored (model.segments, builder A's figures/segments.py), a bar a period split by segment, with each segment's revenue and EBIT by period in
a table. A conglomerate (header.diversified) also gets the latest period as tiles by area (a treemap). A company that reports one segment,
or none stored, has no page: it is named on the method page with why ("one reported segment", "not disclosed", "not stored yet").

Segments are matched across periods by name (as the company names them, never renamed); a segment's name is the company's words (a quoted
cell: its digits are part of the name). Nothing here computes a number: every figure is a
"seg:<share|revenue|ebit|ebit_margin>@<period>.<segment>" id."""
from __future__ import annotations

import re

from ....data_rules import NOT_FOUND_IN
from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .. import refs as R
from .. import drawn as DR
from .base import Ctx, cell, quoted, raw, section, source_words, usable

PERIODS_MOST = 6                 # bars on the page
TABLE_PERIODS = 4
TREEMAP_FROM = 3
LATEST = "Latest stated"         # a split the company stated with no period named (builder A's figures/segments.py: label "")
# live206: what a split's shares are of, in words (model SegmentPeriod.share_of): (in a sentence, the block's title)
SHARE_WORDS = {"revenue": ("revenue", "Revenue"), "loans": ("the loan book", "The loan book"), "aum": ("assets under management", "Assets under management"),
               "premium": ("premium", "Premium"), "order_book": ("the order book", "The order book"), "volume": ("volume", "Volume"),
               "mix": ("the business, by its own split", "The business")}
OMIT_WHY = {"one_segment": "the company reports one segment", "not_disclosed": "no split of its revenue by segment was " + NOT_FOUND_IN[4:],
            "not_read_yet": "its segments are not in the documents read so far"}


def _key(name: str) -> str:
    return " ".join(str(name or "").lower().split())


def periods(ctx: Ctx) -> list[tuple[int, str, list[tuple[int, object]]]]:
    """[(period index, label, [(segment index, row)])] oldest first, each period with two or more segments that have a share or revenue."""
    out = []
    n = len(ctx.model.segments.periods)
    for pi, p in enumerate(ctx.model.segments.periods):
        lab = R.segment_label(p.period_end, p.label) or (LATEST if n == 1 else "")
        rows = [(si, s) for si, s in enumerate(p.segments) if s.name and (usable(ctx, f"seg:share@{pi}.{si}") or usable(ctx, f"seg:revenue@{pi}.{si}"))]
        if lab and len(rows) >= 2:
            out.append((pi, lab, rows))
    out.sort(key=lambda x: str(ctx.model.segments.periods[x[0]].period_end or ""))
    seen, uniq = set(), []
    for x in reversed(out):                 # one entry a period (the latest stored of a period kept)
        if x[1] not in seen:
            seen.add(x[1])
            uniq.append(x)
    return list(reversed(uniq))


def _of(ctx: Ctx, f: str) -> tuple[str, str]:
    """What the page's figures are of: revenue, or what the stated shares are of when they are of something else (one period only: a split
    the document read states has no other beside it)."""
    ps = ctx.model.segments.periods
    return SHARE_WORDS.get(ps[0].share_of if f == "share" and ps else "revenue", SHARE_WORDS["revenue"])


def _field(ctx: Ctx, ps) -> str:
    """The measure the bars are drawn in: the share of revenue when every period drawn has it for its segments, else revenue."""
    if all(any(usable(ctx, f"seg:share@{pi}.{si}") for si, _s in rows) for pi, _l, rows in ps):
        return "share"
    return "revenue"


def says_share(ctx: Ctx, name: str) -> bool:
    """ov r1 (HDFC Bank: "Not found in the documents read so far: Retail share of loans", a page after "Retail loans was 53.0% of the loan book"):
    whether the page's split states a measure named "<part> share of <what>"."""
    m = re.fullmatch(r"([A-Za-z][\w &-]*?) share of (loans|revenue)", str(name or "").strip())
    ps = periods(ctx) if m else []
    if not ps or _field(ctx, ps) != "share" or ("loan" in _of(ctx, "share")[0]) != (m.group(2) == "loans"):
        return False
    want = set(m.group(1).lower().split())
    return any(want <= set(re.findall(r"[a-z&-]+", str(s.name).lower())) for _si, s in ps[-1][2])


def segments(ctx: Ctx):
    m = ctx.model
    ps = periods(ctx)
    if not ps:
        st = m.segments.state if m.segments.state in OMIT_WHY else "not_read_yet"
        if m.segments.periods and st == "ok":
            st = "one_segment"
        why = OMIT_WHY[st]
        if st == "not_disclosed" and m.segments.periods:
            why = "the company names its segments but states no share of revenue for them"
        ctx.omit("segments", why)
        return None
    ps = ps[-PERIODS_MOST:]
    f = _field(ctx, ps)
    groups = []
    for pi, lab, rows in ps:
        items = [{"name": s.name, "value": raw(ctx, f"seg:{f}@{pi}.{si}"), "cell": cell(ctx, f"seg:{f}@{pi}.{si}")} for si, s in rows
                 if usable(ctx, f"seg:{f}@{pi}.{si}")]
        if len(items) >= 2:
            groups.append({"name": lab, "items": items})
    if not groups:
        ctx.omit("segments", OMIT_WHY["not_read_yet"])
        return None
    of, title = _of(ctx, f)
    what = f"share of {of}" if f == "share" else "revenue"
    blocks = []
    last_pi, last_lab, last_rows = ps[-1]
    if m.header.diversified and len(last_rows) >= TREEMAP_FROM:
        items = [{"name": s.name, "value": raw(ctx, f"seg:{f}@{last_pi}.{si}"), "cell": cell(ctx, f"seg:{f}@{last_pi}.{si}")}
                 for si, s in last_rows if usable(ctx, f"seg:{f}@{last_pi}.{si}")]
        blocks.append(S.visual("treemap", "segments_latest", f"Its businesses, {last_lab.lower() if last_lab == LATEST else last_lab}, by {what}", {"items": items},
                               "Each tile's area is the segment's part of " + ("the company's revenue" if of == "revenue" else of) + " in the period.", min_h=2.6))
    if len(groups) >= 2 or not blocks:
        blocks.append(S.visual("segment_mix", "segments_by_period", f"{title} by segment, a bar a period ({what})",
                               {"groups": groups, "items": [x for g in groups[-1:] for x in g["items"]]},
                               "A bar a period, split by the segments the company reports, in its own names; the figures are as "
                               "the company reported them.", priority=1 if not blocks else 2, min_h=2.4 if len(groups) > 1 else 1.6))
    # rel247: the latest split as tiles, each with its share; the periods' bars are on the page behind when there is more than one
    now = [{"name": s.name, "cell": cell(ctx, f"seg:{f}@{last_pi}.{si}")} for si, s in last_rows if usable(ctx, f"seg:{f}@{last_pi}.{si}")]
    drawn = DR.settled(DR.parts(ctx, now, of, "as last stated" if last_lab == LATEST else f"in {last_lab}"))
    if drawn is not None:
        behind = len(groups) >= 2
        blocks = [drawn.model_copy(update={"meta": {**drawn.meta, "deck_only": True}}),
                  *(DR.own_page(b, [{"text": f"{title} by segment, period by period"}]) if behind and b.kind == "segment_mix" else
                    b.model_copy(update={"meta": {**b.meta, "web_only": True}}) for b in blocks)]
    table = _table(ctx, ps)
    if drawn is not None and len(table.columns) == 2 and len(now) == len(table.rows):          # a name and its one share: each is on its tile
        table = table.model_copy(update={"meta": {**table.meta, "web_only": True}})
    blocks.append(table)
    if src := next((p.source_ref for p in reversed(m.segments.periods) if p.source_ref and p.source_ref.ref), None):
        blocks.append(S.words("segments_source", [{"text": "Source: the company's segment reporting, "},
                                                 ({"text": source_words(src).lower(), "url": src.ref} if str(src.ref).startswith("http")
                                                  else {"text": source_words(src).lower()}), {"text": "."}], priority=3))
    return section("segments", "segments", "Segments", _headline(ctx, ps, f), blocks)


def _table(ctx: Ctx, ps):
    """A row a segment: its revenue (else its share) in each of the latest periods, then its profit before interest and tax (EBIT) in the
    latest period and the first where the company reports it."""
    f = "revenue" if any(usable(ctx, f"seg:revenue@{pi}.{si}") for pi, _l, rows in ps for si, _s in rows) else "share"
    shown = ps[-TABLE_PERIODS:]
    ebit = [(pi, lab, rows) for pi, lab, rows in shown if any(usable(ctx, f"seg:ebit@{pi}.{si}") for si, _s in rows)]
    ebit = ([ebit[0]] if len(ebit) > 1 else []) + ebit[-1:]
    names: list[str] = []
    for _pi, _lab, rows in shown:
        for _si, s in rows:
            if _key(s.name) not in [_key(n) for n in names]:
                names.append(s.name)
    cols_def = [(f, pi, lab, rows) for pi, lab, rows in shown] + [("ebit", pi, lab, rows) for pi, lab, rows in ebit]
    # cdeck2a follow-up: the latest EBIT period's margin, where the company discloses it (model SegmentRow.ebit_margin)
    cols_def += [("ebit_margin", pi, lab, rows) for pi, lab, rows in ebit[-1:]
                 if any(usable(ctx, f"seg:ebit_margin@{pi}.{si}") for si, _s in rows)]
    out = []
    for n in names:
        cells = {"seg": quoted(n, "company")}
        for k, (fld, pi, _lab, rows) in enumerate(cols_def):
            si = next((si for si, s in rows if _key(s.name) == _key(n)), None)
            ref = f"seg:{fld}@{pi}.{si}" if si is not None else ""
            cells[f"c{k}"] = cell(ctx, ref) if ref and usable(ctx, ref) else {"text": "–"}
        out.append(S.row(_key(n), cells))
    word = {"revenue": "Revenue", "share": "Share"}[f]
    of, title = _of(ctx, f)
    head = {"ebit": "EBIT", "ebit_margin": "EBIT margin"}
    cols = [S.col("seg", "Segment")] + [S.col(f"c{k}", f"{head.get(fld, word)}, {lab}", True)
                                         for k, (fld, _pi, lab, _r) in enumerate(cols_def)]
    how = ("Revenue as the company reported it for each segment" if f == "revenue" else "Each segment's share of the company's revenue" if of == "revenue"
           else f"Each segment's share of {of}, as the company states it") + \
        ("; EBIT is the segment's profit before interest and tax, where the company reports it, and its margin is EBIT over the "
         "segment's revenue." if ebit else ".")
    return S.table("segments_table", f"{title} by segment and period", cols, out, how, priority=2)


def _headline(ctx: Ctx, ps, f: str) -> list[dict] | None:
    m = ctx.model
    pi, lab, rows = ps[-1]
    si, s = max(rows, key=lambda x: raw(ctx, f"seg:{f}@{pi}.{x[0]}") or float("-inf"))
    name = H.Quote(" ".join(str(s.name).split()))
    of = _of(ctx, f)[0]
    words = []
    for fpi, flab, frows in ps[:-1]:
        fsi = next((i for i, x in frows if _key(x.name) == _key(s.name)), None)
        if fsi is None:
            continue
        if f == "share":
            words.append([name, " made up " if str(s.name).strip().endswith("s") else " was ", H.Ref(f"seg:share@{pi}.{si}"), f" of {of} in ", lab, ", against ",
                          H.Ref(f"seg:share@{fpi}.{fsi}"), " in ", flab])
        words.append([name, " brought in ", H.Ref(f"seg:revenue@{pi}.{si}"), " in ", lab, ", against ",
                      H.Ref(f"seg:revenue@{fpi}.{fsi}"), " in ", flab])
        break
    when = " in " + lab if lab != LATEST else ", as the company last stated it"
    # (HDFC Bank: "Retail loans was 53.0% of the loan book")
    words.append([name, " made up " if str(s.name).strip().endswith("s") else " was ", H.Ref(f"seg:share@{pi}.{si}"), f" of {of}" + when])
    words.append([name, " brought in ", H.Ref(f"seg:revenue@{pi}.{si}"), " of revenue" + when])
    return H.first(m, *words)
