"""F: the company deck's page 13, "What the price assumes" (company plan section 4, phase 2; plan 9.1): arithmetic on today's price, not a
forecast. The grid (model.valuation.assumes, builder A's model/valuation.py) is the profit growth a year over ten years that today's price
needs at stated discount rates and exit multiples; beside it, the growth the company delivered over three, five and ten years and its
family's median. Never a single value or a base case (S2): the whole grid, every input named.

The page is drawn only for COMPANY_ASSUMES_AUDIENCE and above (admin, then owner, then Pro, then Basic, as the owner opens it after a
lawyer's read; default admin): `allowed(audience)`. Left out of any other reader's deck, it is not named on the method page (the page is
not missing for them: it is not theirs yet). Nothing here computes a number: every figure is an "assume:*" id."""
from __future__ import annotations

import os

from ....data_rules import growth_means
from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .base import Ctx, cell, dated, raw, section, usable

AUDIENCES = ("basic", "pro", "owner", "admin")       # widest first
DEFAULT_AUDIENCE = "admin"


def required(env: dict | None = None) -> str:
    env = os.environ if env is None else env
    got = str(env.get("COMPANY_ASSUMES_AUDIENCE") or DEFAULT_AUDIENCE).strip().lower()
    return got if got in AUDIENCES else DEFAULT_AUDIENCE


def allowed(audience: str, env: dict | None = None) -> bool:
    """Whether a reader of `audience` ("basic" | "pro" | "owner" | "admin"; "" for none) gets the page."""
    a = str(audience or "").strip().lower()
    return a in AUDIENCES and AUDIENCES.index(a) >= AUDIENCES.index(required(env))


def audience_of(profile: dict | None, is_admin: bool = False) -> str:
    """A reader's audience: "admin" for the site's admins (the owner among them), else their plan ("pro" | "basic"), else ""."""
    if is_admin:
        return "admin"
    plan = str((profile or {}).get("plan") or "").lower()
    return "pro" if plan.startswith("pro") else "basic" if plan.startswith("basic") else ""


def _grid(ctx: Ctx) -> tuple[list[tuple[int, float]], list[float], list[float]]:
    rows = [(i, r) for i, r in enumerate(ctx.model.valuation.assumes.grid) if usable(ctx, f"assume:rate@{i}") and usable(ctx, f"assume:multiple@{i}")]
    rates = sorted({r.discount_rate for _i, r in rows})
    mults = sorted({r.exit_multiple for _i, r in rows})
    return rows, rates, mults


def assumes(ctx: Ctx):
    if not allowed(ctx.audience):
        return None
    m, sym = ctx.model, ctx.sym
    rows, rates, mults = _grid(ctx)
    a = m.valuation.assumes
    if len(rows) < 2 or not any(usable(ctx, f"assume:growth@{i}") for i, _r in rows):
        why = " ".join(str(a.why or "").split()).rstrip(".")
        ctx.omit("assumes", why if why and not any(ch.isdigit() for ch in why) else "the arithmetic on today's price is not stored for the company yet")
        return None
    book = a.grows == "book" or (not a.grows and (ctx.lender or ctx.insurer))
    # deep206deck: a share's growth when the model says it a share (the multiple is a price over a share's book value or earnings)
    grow = ("growth in book value a share" if book else "growth in earnings a share") if a.per_share else \
        ("book value growth" if book else "profit growth")
    at = {(r.discount_rate, r.exit_multiple): i for i, r in rows}
    first_of_rate = {rate: next(i for i, r in rows if r.discount_rate == rate) for rate in rates}
    first_of_mult = {mu: next(i for i, r in rows if r.exit_multiple == mu) for mu in mults}
    # a row a discount rate, a column an exit multiple: each row's name and each column's label is the model's own cell (C1)
    cols = [{"id": f"m{j}", "label": cell(ctx, f"assume:multiple@{first_of_mult[mu]}"), "better": "higher"} for j, mu in enumerate(mults)]
    sc_rows = []
    for rate in rates:
        cells = {}
        for j, mu in enumerate(mults):
            i = at.get((rate, mu))
            if i is not None:
                cells[f"m{j}"] = cell(ctx, f"assume:growth@{i}")
        sc_rows.append({"key": f"r{rates.index(rate)}", "name": cell(ctx, f"assume:rate@{first_of_rate[rate]}"), "cells": cells})
    blocks = [S.visual("scorecard", "assumes_grid", f"The {grow} a year over ten years today's price needs", {"rows": sc_rows, "cols": cols,
                       # web205: drawn as a heatmap, its axes named (the web page's corner and column header)
                       "heat": True, "row_axis": "Discount rate", "col_axis": "Exit multiple",
                       # R211: the multiple the grid starts from, for the page's own inputs (frontend lib/priceAssumes.ts); a bare number, never drawn
                       "metric": a.metric or "pe",
                       "start": raw(ctx, f"co:{sym}:{a.metric or 'pe'}") if usable(ctx, f"co:{sym}:{a.metric or 'pe'}") else None},
                       "A row a discount rate, a column an exit multiple: each cell is the growth a year for ten years that would make "
                       "today's price add up at those inputs; the darker the cell, the higher the growth it needs. Arithmetic on today's "
                       "price, not a forecast.", min_h=2.0)]
    t_rows = []
    for i, r in rows:
        t_rows.append(S.row(f"g{i}", {"rate": cell(ctx, f"assume:rate@{i}"), "mult": cell(ctx, f"assume:multiple@{i}"),
                                      "growth": cell(ctx, f"assume:growth@{i}") if usable(ctx, f"assume:growth@{i}") or _nm(ctx, i)
                                      else {"text": "–"}}))
    blocks.append(S.table("assumes_table", f"The {grow} needed at each pair of inputs", [S.col("rate", "Discount rate", True),
                          S.col("mult", "Exit multiple", True), S.col("growth", f"{grow.capitalize()} needed a year", True)], t_rows,
                          "Marked n.m. where no growth rate makes the arithmetic add up.", priority=3,
                          # cfix191 (the live MARUTI deck's page 15: the delivered growth and the inputs line alone on a second, half-empty
                          # page): the grid's own figures as a table go to the appendix, so the grid, what was delivered and the inputs
                          # share one page
                          appendix=True))
    tiles = []
    for ref, label in (("assume:history@3y", "Delivered, three years"), ("assume:history@5y", "Delivered, five years"),
                       ("assume:history@10y", "Delivered, ten years"), ("assume:family_median", "Family median, five years")):
        if usable(ctx, ref):
            tiles.append({"label": label, "value": cell(ctx, ref), "sub": [{"text": "a year" if a.per_share else f"{grow} a year"}], "series": []})
    if tiles and len(tiles) < 3 and usable(ctx, f"co:{sym}:{a.metric or 'pe'}"):
        # us211: one growth across a whole page: today's own multiple, the one the grid starts from, stands beside it
        tiles.append({"label": "Today's " + ("P/B" if (a.metric or "pe") == "pb" else "P/E"), "value": cell(ctx, f"co:{sym}:{a.metric or 'pe'}"),
                      "sub": dated(ctx), "series": []})
    if tiles:
        blocks.append(S.visual("kpi_tiles", "assumes_history", f"The {grow} the company delivered", {"tiles": tiles},
                               # web205: the family median's words only beside a family median tile (the notes say what is drawn)
                               "Compound growth a year over the years named, from the filed statements"
                               + ("; the family median is over the same years." if usable(ctx, "assume:family_median") else "."),
                               priority=2, min_h=1.5))
    named = [n for n in a.inputs_named if n and not any(ch.isdigit() for ch in n)]
    words = [{"text": "Arithmetic on today's price, not a forecast. "}]
    if a.issued:
        # deep206deck: new shares issued in the years shown are said, so a reader knows why the company's own total grew faster
        words.append({"text": f"New shares were issued in the year to {' and '.join(a.issued[-2:])} (a merger or a large issue): "
                              + ("the growth delivered is a share's, so they are counted in it. " if a.per_share else
                                 "the company's total growth includes what they brought. ")})
    if a.note and not any(ch.isdigit() for ch in a.note):
        words.append({"text": " ".join(a.note.split()).rstrip(".") + ". "})
    if named:
        words.append({"text": "Inputs: " + "; ".join(named) + ". "})
    words.append({"text": growth_means("multiple", book=book)})
    blocks.append(S.words("assumes_inputs", words, priority=3))
    return section("assumes", "assumes", "What the price assumes", _headline(ctx, rows, rates, mults, at, grow), blocks)


def _nm(ctx: Ctx, i: int) -> bool:
    from .. import refs as R
    try:
        return R.resolve(ctx.model, f"assume:growth@{i}").state == "not_meaningful"
    except R.UnknownRef:
        return False


def _headline(ctx: Ctx, rows, rates, mults, at, grow: str) -> list[dict] | None:
    mid_rate = rates[len(rates) // 2]
    tries = []
    ends = {str(r.exit_basis).rpartition("_")[2] for r in ctx.model.valuation.assumes.grid} & {"low", "high"}
    first = [mults[len(mults) // 2]] if ends and len(mults) == 3 else []  # us211: a median with its low and high beside it: the median leads
    # rel225 (NVIDIA's headline stood on an exit at 58.4x, its own ten-year median, with its peers' at 35.5x; Microsoft's on its peers'): one rule, the
    # lower of the medians leads
    for mu in first + [x for x in mults if x not in first]:
        i = at.get((mid_rate, mu))
        if i is None:
            continue
        for hist in ("5y", "10y", "3y"):
            words = {"5y": "five", "10y": "ten", "3y": "three"}[hist]
            tries.append(["At a ", H.Ref(f"assume:rate@{i}"), " discount rate and an exit multiple of ", H.Ref(f"assume:multiple@{i}"),
                          ", today's price needs " + grow + " of ", H.Ref(f"assume:growth@{i}"), " a year; it was ",
                          H.Ref(f"assume:history@{hist}"), " over " + words + " years"])
        tries.append(["At a ", H.Ref(f"assume:rate@{i}"), " discount rate and an exit multiple of ", H.Ref(f"assume:multiple@{i}"),
                      ", today's price needs " + grow + " of ", H.Ref(f"assume:growth@{i}"), " a year for ten years"])
    return H.first(ctx.model, *tries)
