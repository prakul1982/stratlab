"""F: the company deck's page 4, "The industry's own measures" (company plan section 4; brought into phase 1 at the owner's ask: a
company's industry measures are always on its deck: ARPOB, occupancy and beds for a hospital; CASA, NIM and GNPA for a bank).

Which measures: the company's lens family's own measures (the lens file's KPIs that are not read off the statements page: those are on the
other pages), in the lens file's order, then any measure the model holds that the lens file does not name. A measure the model holds with
a value in some period prints its latest value, the family median when the model holds one, and a line over its periods; a measure the
family has and the model does not (or holds as not disclosed) is printed as "Not disclosed", by name, never dropped and never a zero.

The page is drawn whenever the company has a family with measures: even when none is disclosed, the page names them (the lead tiles say
"Not disclosed"). Nothing here computes a number: every figure is a "kpi:<id>@<period>" or "kpi:<id>:median" id of the model."""
from __future__ import annotations

from ....theme_engine.docs import spec as S
from ...narrative import headlines as H
from .base import Ctx, cell, raw, section, text, usable

TILES_MOST = 6
TILES_WITH_LINES = 4
LINES_MOST = 6
POINTS_MOST = 12
NOT_DISCLOSED = "Not disclosed"
STATEMENT_SOURCES = frozenset({"page"})            # read off the statements: on the financial pages already


def family_measures(family: str) -> list[dict]:
    """The family's own measures as its lens file names them: [{"id", "name", "unit", "definition", "period", "source_kind"}]."""
    if not family:
        return []
    try:
        from ....theme_engine.lens import library
        d = next((x for x in library.load_raw().values() if x.get("family") == family), None) or {}
    except Exception:
        return []
    out = []
    for k in d.get("kpis") or []:
        if not isinstance(k, dict) or not k.get("id") or k.get("source_kind") in STATEMENT_SOURCES:
            continue
        out.append({"id": str(k["id"]), "name": str(k.get("name") or k["id"]), "unit": str(k.get("unit") or ""),
                    "definition": str(k.get("definition") or ""), "period": str(k.get("period") or ""),
                    "source_kind": str(k.get("source_kind") or "")})
    return out


def measures(ctx: Ctx) -> list[dict]:
    """The page's measures in order: the family's, each with the model's KPI (or None), then the model's others. A measure is "shown"
    when the model has at least one period of it with a plain value."""
    held = {k.id: k for k in ctx.model.lens.kpis}
    fam = family_measures(ctx.family)
    out = []
    for m in fam:
        k = held.pop(m["id"], None)
        out.append({**m, "name": (k.name if k and k.name else m["name"]), "unit": (k.unit if k and k.unit else m["unit"]), "kpi": k})
    for kid, k in held.items():
        out.append({"id": kid, "name": k.name or kid.replace("_", " ").capitalize(), "unit": k.unit, "definition": "", "period": "",
                    "source_kind": "", "kpi": k})
    for m in out:
        k = m["kpi"]
        labs = [v.period.label for v in (k.values if k else []) if v.period.label and usable(ctx, f"kpi:{k.id}@{v.period.label}")]
        m["labels"] = list(dict.fromkeys(labs))[-POINTS_MOST:]
        m["shown"] = bool(m["labels"]) and (k is None or k.status != "not_disclosed" or bool(m["labels"]))
        m["median"] = bool(k) and usable(ctx, f"kpi:{k.id}:median")
    return out


def _label(m: dict) -> str:
    u = m["unit"]
    return f"{m['name']} ({u})" if u and u not in ("%", "x", "% chg") else m["name"]


def _name_cell(m: dict) -> dict:
    """A measure's name as the lens file spells it (its digits, as in "13th-month persistency", are part of the name, never a figure)."""
    return {"text": _label(m), "name": m["id"]}


def _tile(ctx: Ctx, m: dict) -> dict:
    if not m["shown"]:
        return {"label": _label(m), "value": text(NOT_DISCLOSED), "sub": [{"text": "not in the company's filings read so far"}],
                "series": []}
    kid, last = m["id"], m["labels"][-1]
    sub = [{"text": f"{last}"}]
    if m["median"]:
        sub += [{"text": "; family median "}, cell(ctx, f"kpi:{kid}:median")]
    return {"label": _label(m), "value": cell(ctx, f"kpi:{kid}@{last}"), "sub": sub,
            "series": [raw(ctx, f"kpi:{kid}@{lab}") for lab in m["labels"]]}


def lens(ctx: Ctx):
    fam = ctx.family
    ms = measures(ctx)
    if not ms:
        ctx.omit("lens", "the company's industry has no measures of its own in the library yet" if fam else
                 "the company's industry is not known yet")
        return None
    shown = [m for m in ms if m["shown"]]
    hidden = [m for m in ms if not m["shown"]]
    multi = sum(1 for m in shown if len(m["labels"]) >= 2) >= 2
    # with lines over time to draw, the tiles are the disclosed measures (at most TILES_WITH_LINES) and the rest are named in a line
    # under them; else every measure has its tile, the undisclosed ones saying so
    tiled = shown[:TILES_WITH_LINES] if multi else (shown + hidden)[:TILES_MOST]
    tiles = [_tile(ctx, m) for m in tiled]
    rest = [m for m in ms if m not in tiled and not m["shown"]] if multi else []
    word = fam.replace("_", " ")
    blocks = [S.visual("kpi_tiles", "lens_tiles", f"The {word} measures, latest period", {"tiles": tiles},
                       "Each tile is one of the industry's own measures: its latest value as the company disclosed it, the period it is "
                       "for and the family median where enough companies disclose it. Not disclosed: the company has not given it in "
                       "the filings read so far.", min_h=1.9)]
    groups = []
    for m in shown:
        if len(m["labels"]) < 2:
            continue
        pts = [{"label": lab, "value": raw(ctx, f"kpi:{m['id']}@{lab}"), "cell": cell(ctx, f"kpi:{m['id']}@{lab}")} for lab in m["labels"]]
        groups.append({"name": _label(m), "key": m["id"], "points": pts})
        if len(groups) >= LINES_MOST:
            break
    if rest:
        spans = [{"text": "Not disclosed in the filings read so far: "}]
        for i, m in enumerate(rest):
            spans += ([{"text": ", " if i < len(rest) - 1 else " and "}] if i else []) + [_name_cell(m)]
        blocks.append(S.words("lens_missing", spans + [{"text": "."}], priority=2))
    if len(groups) >= 2:
        blocks.append(S.visual("small_multiples", "lens_lines", "The measures over time", {"groups": groups, "shared": False, "cols": 2},
                               "A small chart a measure, each on its own scale, a point a period as the company disclosed it.",
                               priority=2, min_h=2.4))
    rows = []
    for m in ms:
        kid = m["id"]
        if m["shown"]:
            last = m["labels"][-1]
            got = {"latest": cell(ctx, f"kpi:{kid}@{last}"), "period": text(last),
                   "median": cell(ctx, f"kpi:{kid}:median") if m["median"] else text("–")}
        else:
            got = {"latest": text(NOT_DISCLOSED), "period": text("–"), "median": text("–")}
        rows.append(S.row(kid, {"m": _name_cell(m), "what": text(m["definition"] if m["definition"] and not _digits(m["definition"]) else "–"),
                                **got}))
    lines = len(groups) >= 2                # with the lines on the page, the full list is in the appendix (one page, never continued)
    blocks.append(S.table("lens_table", f"Every {word} measure", [S.col("m", "Measure"), S.col("what", "What it is"),
                          S.col("latest", "Latest", True), S.col("period", "Period"), S.col("median", "Family median", True)], rows,
                          "As the company disclosed it in its results, presentations or regulatory filings; the family median is printed "
                          "only where enough companies of the family disclose the measure.", priority=3 if lines else 2, appendix=lines))
    return section("lens", "lens", "The industry's own measures", _headline(ctx, shown), blocks)


def _digits(t: str) -> bool:
    return any(ch.isdigit() for ch in str(t or ""))


def _headline(ctx: Ctx, shown: list[dict]) -> list[dict] | None:
    m, sym = ctx.model, ctx.sym
    for x in shown:
        kid, last = x["id"], x["labels"][-1]
        name = x["name"]
        if _digits(name):
            continue
        ws = []
        if x["median"]:
            ws.append([name + " was ", H.Ref(f"kpi:{kid}@{last}"), " in " + last + ", against a family median of ",
                       H.Ref(f"kpi:{kid}:median")])
        if len(x["labels"]) >= 2:
            first = x["labels"][0]
            ws.append([name + " was ", H.Ref(f"kpi:{kid}@{last}"), " in " + last + ", from ", H.Ref(f"kpi:{kid}@{first}"), " in " + first])
        ws.append([name + " was ", H.Ref(f"kpi:{kid}@{last}"), " in " + last])
        got = H.first(m, *ws)
        if got:
            return got
    return H.first(m, ["What ", H.Name(sym), " discloses of its industry's own measures"])
