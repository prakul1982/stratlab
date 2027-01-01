"""F: the sector lens (plan section 7): the theme's family (by revenue, C6; lens/library places each layer in a family) read through its
lens file: the family's KPI tiles and every KPI with its median or an explicit "not disclosed" (never a blank, never a stand-in figure),
the segment mix (reported splits mapped onto the family's taxonomy, else the parts' revenue mapped onto it, the basis said), who sells
what, seasonality from the kept quarters, who leads each part, and working capital. The guide's "numbers that matter" shows the same
blocks (`lens_blocks`), so the page, the deck and the guide print the same lens and the same counts (C4: spec.counts holds the KPI counts).
A part of another family keeps its own measures in its own section.

lens174 (the owner, 16 Dec): the lens page shows the family's core measures (tiles, table, the line of those not stored); its extended
measures are in the appendix's table of measures on the deck and the page, each with its median or "not stored" (appendix.notes_block,
`extended_figure`), and in the guide's measure cards."""
from __future__ import annotations

import re

from ....data_rules import NOT_FOUND
from ...contracts import Block, DocSection
from ...lens import library as LIB
from ...gates.design import SCOPE_MIN
from ...narrative import headlines as H
from ...narrative import text as T
from .. import refs
from .. import spec as S
from .base import Ctx, count_spans, counted_layers, groups_apart, mostly_lenders, raw, usable

FAMILY_NAMES = {"banks": "Banks", "nbfc": "Non-bank lenders", "insurance": "Insurers", "it_services": "IT services", "pharma": "Pharmaceuticals",
                "hospitals": "Hospitals", "fmcg": "Consumer staples", "autos": "Automobiles", "chemicals": "Chemicals", "power": "Power",
                "telecom": "Telecom", "textiles": "Textiles", "durables": "Consumer durables", "real_estate": "Real estate",
                "metals": "Metals and mining", "capital_goods": "Capital goods", "cement": "Cement", "semiconductors": "Semiconductors",
                "reits": "Real estate investment trusts", "software": "Software"}
NOT_DISCLOSED = NOT_FOUND.lower()          # in what we have read: never "the companies don't give it" (data_rules)
LENS_TABLE_MAX = 8   # vet: the deck's lens table longer than this lists only the measures its tiles do not show
TILES = 4            # one row of tiles (design round 1: two rows pushed the lens table off its page)
PLAIN_UNITS = ("%", "% chg", "x", "₹ crore", "$ million")      # units the printed value already says


def family_name(fam: str) -> str:
    sp = LIB.get(fam)
    if sp is not None:
        return sp.name
    return FAMILY_NAMES.get(fam, fam.replace("_", " ").capitalize() if fam else "")


# families whose name already is what its companies are ("banks"), and the ones that drop their s before "companies" ("chemical companies")
_ARE = {"airlines", "asset_managers", "banks", "capital_markets", "insurance", "nbfc", "reits"}
_ONE = {"autos": "automobile", "auto_components": "auto component", "chemicals": "chemical", "hospitals": "hospital", "hotels": "hotel", "medtech": "medical device", "pharma": "pharmaceutical",
        "ports": "port and terminal", "semiconductors": "semiconductor", "textiles": "textile"}


def family_companies(fam: str) -> str:
    """A family's companies in a sentence: "banks", "chemical companies", "IT services companies" (ov r1: "of the 7 pharmaceuticals with a figure")."""
    n = _ONE.get(fam) or family_name(fam)
    n = n if n[1:2].isupper() else n[:1].lower() + n[1:]
    return n if fam in _ARE or n.endswith("companies") else f"{n} companies".strip()


def any_company(m, rows: list[dict]) -> str:
    """Whom these measures, found for none of the lens's family, are missing for: "any company counted", or the family's own companies where one of another
    family has one of them. ov r1 (Capital markets: "Not stored for any company counted: ROE, P/E", with two of another family that have both)."""
    sp = LIB.get(m.lens.family)
    read = [k for k in (sp.kpis if sp else []) if k.id in {r["id"] for r in rows}]
    found = any((v := LIB.figure_of(c.figures, k)) is not None and v.usable() for c in m.companies.values() if c.decision.counted() for k in read)
    return f"any of the theme's {family_companies(m.lens.family)}" if found else "any company counted"


def kpi_rows(ctx: Ctx) -> list[dict]:
    """The theme family's KPIs with their status (model.lens.kpi_status, lens/library)."""
    # (a stored theme's definitions are read again: LIB.means, so one built before a definition was put right prints today's)
    return [{**k, "definition": LIB.means(k)} for k in (ctx.model.lens.kpi_status or {}).get(ctx.model.lens.family) or []]


def core_rows(ctx: Ctx) -> list[dict]:
    """lens174 (owner, 16 Dec): the family's core measures, the ones the lens page shows (its tiles, table and line)."""
    return [k for k in kpi_rows(ctx) if k.get("core", True)]


def extended_figure(ctx: Ctx, k: dict) -> list[dict]:
    """lens174: an extended measure's figure as the appendix prints it after its definition: its median and how many disclose it (or
    "few"), else that no company counted has it stored."""
    m = ctx.model
    if k["status"] == "populated" and too_few(m, k):
        return [{"text": " Found for "}] + _of_spans(ctx, k["ref"]) + [{"text": ": too few for a median."}]
    if k["status"] == "populated" and refs.usable(m, k["ref"]):
        return [{"text": " Median "}, S.ref_cell(m, k["ref"]), {"text": ", "}] + _of_spans(ctx, k["ref"]) + \
            [{"text": f", {LIB.period_text(k).lower()}, {LIB.source_text(k).lower()}."}]
    return [{"text": f" Not stored for {any_company(m, [k])}."}]


def _measure(k: dict) -> str:
    # ov r1 ("Receivable days (days)", "Units sold (units)"): a unit the name already says isn't said again
    unit = str(k["unit"] or "")
    return k["name"] if unit in PLAIN_UNITS or re.search(rf"\b{re.escape(unit)}\b", k["name"], re.I) else f"{k['name']} ({unit})"


def _of_spans(ctx: Ctx, ref: str) -> list[dict]:
    """"3 of 12 companies": the counts as ref'd spans."""
    m = ctx.model
    of = S.ref_cell(m, ref + "#of")
    return [S.ref_cell(m, ref + "#n"), {"text": " of "}, of, {"text": " company" if of["value"] == 1 else " companies"}]


def generic_tiles(ctx: Ctx) -> list[dict]:
    """The measures any family has (release 2): capital spending, concentration and the theme's medians."""
    m = ctx.model
    tiles = []
    if usable(ctx, "lens:capex_intensity"):
        tiles.append({"label": "Capital spending, share of revenue (median)", "value": S.ref_cell(m, "lens:capex_intensity"), "sub": []})
    if usable(ctx, "theme:cap:top3"):
        tiles.append({"label": "Three largest, share of market value", "value": S.ref_cell(m, "theme:cap:top3"), "sub": []})
    lender = "theme:nii_assets:median" in m.aggregates
    for k, lab in ((("gnpa", "Gross NPA (median)"), ("nii_assets", "NII / assets (median)"), ("deposit_growth", "Deposit growth (median)"))
                   if lender else (("roce", "ROCE (median)"), ("cfo_to_profit", "Cash from operations / profit (median)"))):
        if usable(ctx, f"theme:{k}:median"):
            tiles.append({"label": lab, "value": S.ref_cell(m, f"theme:{k}:median"),
                          "sub": count_spans(ctx, f"theme:{k}:median#n", "company", "companies")})
    return tiles


def tile_order(m, pop: list[dict]) -> list[dict]:
    """vet (live private banks: a "Net interest margin (median)" tile of 1 of 26 banks): the disclosed measures in the lens file's order,
    those with a median to print first (refs.usable: enough companies, and enough of the group: Release 236); lens174: among them, the
    family's core measures before its extended ones."""
    return sorted(pop, key=lambda k: (not refs.usable(m, k["ref"]), not k.get("core", True)))


def not_disclosed_note(names: list[str], wider: int = 0, found: list[str] | None = None, whom: str = "any company counted") -> str:
    """The measures no company counted has stored, in one line (named, never shown as a figure; what each is: in the appendix). ov r1
    (Renewable energy: "found so far: 4 of the 14", and six named as not stored): the family's wider measures not stored are counted with them; `found`: the wider ones that are, which no row here shows (Ports and
    shipping: "found so far: 3 of the 15" over a table of two): "ten of twelve wider ones"."""
    if not names:
        return ""             # every main measure found: a line on the wider ones alone would only take a page to itself
    n = len(found or [])
    more = "" if not wider else f"{T.number_word(wider)} of {T.number_word(wider + n)} wider ones" if n else f"{T.number_word(wider)} wider measure{'' if wider == 1 else 's'}"
    return f"Not stored for {whom}: " + ", ".join(names) + ((", and " if len(names) > 1 else " and ") + more if more else "") + "." + (
        f" The wider measure{'' if n == 1 else 's'} found {'is' if n == 1 else 'are'} in the appendix." if n and not wider else "")


def lens_tiles(ctx: Ctx) -> list[dict]:
    """The family's KPI tiles: its disclosed measures in the lens file's order (the median and how many disclose it); with none disclosed,
    its first measures, each saying "not disclosed". A theme with no family gets the measures any family has."""
    rows = core_rows(ctx)
    if not kpi_rows(ctx):
        return generic_tiles(ctx)
    # polish171: a tile is a median, so only of a measure at least three companies disclose (docs/refs.MEDIAN_MIN_N)
    pop = tile_order(ctx.model, [k for k in rows if k["status"] == "populated" and refs.usable(ctx.model, k["ref"])])
    if pop:
        return [{"key": k["id"], "label": _measure(k) + " (median)", "value": S.ref_cell(ctx.model, k["ref"]), "sub": _of_spans(ctx, k["ref"]),
                 "direction": k["direction"]} for k in pop[:TILES]]
    return [{"key": k["id"], "label": _measure(k), "value": S.text_cell(TOO_FEW if too_few(ctx.model, k) else NOT_DISCLOSED), "sub": [],
             "direction": k["direction"], "not_disclosed": True} for k in rows[:4]]


TOO_FEW = "too few to compare"


def too_few(m, k: dict) -> bool:
    """polish171: a measure some companies disclose but too few for a median (refs.MEDIAN_MIN_N): its median prints "too few"."""
    if k.get("status") != "populated":
        return False
    try:
        return refs.resolve(m, k["ref"]).state == "too_few"
    except refs.UnknownRef:
        return False


def has_figure(m, k: dict) -> bool:
    """Whether a page prints a figure of the measure: its median, or that too few have it."""
    return k["status"] == "populated" and refs.usable(m, k["ref"]) or too_few(m, k)


def kpi_table(ctx: Ctx, bid: str, defs: bool = True) -> Block | None:
    """The family's core measures (lens174): each one's median, or "not disclosed", how many companies disclose it, its period and its
    source; `defs`: what each measure is (design round 1: the lens page prints the figures, the appendix what each measure is)."""
    m = ctx.model
    rows = core_rows(ctx)
    if not rows:
        return None
    out = []
    for k in rows:
        ok = k["status"] == "populated" and refs.usable(m, k["ref"])
        if not defs and not ok and not too_few(m, k):
            continue           # design round 2: a measure no company has stored is one honest line under the table, not a row of its own
        if defs:
            out.append(S.row(k["id"], {"kpi": S.text_cell(_measure(k)), "what": S.text_cell(k["definition"])}, status=k["status"]))
            continue
        out.append(S.row(k["id"], {"kpi": S.text_cell(_measure(k)),
                                   "value": S.ref_cell(m, k["ref"]) if ok or too_few(m, k) else S.text_cell(NOT_DISCLOSED),
                                   "n": S.ref_cell(m, k["ref"] + "#n"), "of": S.ref_cell(m, k["ref"] + "#of"),
                                   "period": S.text_cell(LIB.period_text(k)),
                                   "source": S.text_cell(LIB.source_text(k))},
                         status=k["status"]))
    if defs:
        return S.table(bid + ":defs", f"{family_name(m.lens.family)}: what each measure of this industry means",
                       [S.col("kpi", "Measure"), S.col("what", "What it is")], out, priority=3, appendix=True)
    lost = lambda k: not has_figure(m, k)      # noqa: E731
    nd = [k for k in rows if lost(k)]
    wider = [k for k in kpi_rows(ctx) if not k.get("core", True)]
    note = not_disclosed_note([_measure(k) for k in nd], sum(1 for k in wider if lost(k)), [k["name"] for k in wider if k["status"] == "populated"],
                              any_company(m, nd + [k for k in wider if lost(k)]))
    if not out:
        return None
    return S.table(bid, f"{family_name(m.lens.family)}: the measures the companies disclose",
                   [S.col("kpi", "Measure"), S.col("value", "Median", True), S.col("n", "Found for", True), S.col("of", "Of", True),
                    S.col("period", "Period"), S.col("source", "Source")], out,
                   "Each row is one of the family's measures: the median of the companies with a figure for it (\"few\" where "
                   "they are too few or too small to compare). What each measure is: in the appendix." if any(too_few(m, k) for k in rows) else
                   "Each row is one of the family's measures: the median of the companies with a figure. What each measure is: in the "
                   "appendix.",
                   excluded_note=note, priority=2)


TREEMAP_FROM = 3         # design round 2: segments from which the mix is a treemap (it fills its box at any height; one
#                          stacked bar sat in the middle of a tall box)


def _seg_name(ctx: Ctx, tid: str) -> str:
    seg = next((g for g in (ctx.model.lens.segments or {}).get("taxonomy") or [] if g["id"] == tid), None)
    return seg["name"] if seg else "Other segments"


TREEMAP_HOW = {"reported": "Each area is a segment's share of the revenue the companies with a split report, mapped onto the family's "
                           "segments.",
               "layers": "Each area is the revenue of the part or parts named on it, as a share of the revenue of all the parts drawn (no "
                         "company's own split by segment is stored)."}
MIX_MIN_COMPANIES = 3      # design round 3: a segment mix needs at least this many companies with a split
MIX_MIN_REVENUE = 0.5      # ... and at least this share of the theme's revenue
MATRIX_MIN_ROWS = 3        # who sells what: at least this many companies (round 4: with their own segment split stored)
MATRIX_MIN_COLS = 2        # ... and at least two segments to tell them apart


def coverage(ctx: Ctx) -> dict:
    """design round 3: how much of the theme the segment mix covers: {"ok", "n", "of", "share", "spans"}: the companies whose revenue
    the mix is made of (the family's segment total's members), out of those it could have been, and their share of the theme's revenue;
    `spans` says it in the model's counts ("3 of 27 companies") for the title that opens the mix."""
    m = ctx.model
    fam = m.lens.family
    ref = f"family:{fam}:seg:revenue:sum"
    a = m.aggregates.get(ref)
    tot = raw(ctx, "theme:revenue:sum")
    if a is None or not a.value or not tot:
        return {"ok": False, "n": 0, "of": 0, "share": 0.0, "spans": []}
    share = a.value / tot
    ok = a.n >= MIX_MIN_COMPANIES and share >= MIX_MIN_REVENUE
    spans = ([S.ref_cell(m, ref + "#n"), {"text": " of "}, S.ref_cell(m, ref + "#of"), {"text": " company" if a.of == 1 else " companies"}]
             if a.n < a.of else [])
    return {"ok": ok, "n": a.n, "of": a.of, "share": share, "spans": spans}


def parts_named(ctx: Ctx, x: dict) -> str:
    """rel225 (the live Paper page drew JK Paper's and West Coast's office papers as "Packaging board and kraft, 56.1%"): an area worked out from the
    parts is called by its parts' own names, one or two of them; by the kind of business they map onto when there are more."""
    mine = set(x.get("members") or [])
    names = list(dict.fromkeys(re.sub(r" \((?:larger|smaller)\)$", "", y.def_.name) for y in ctx.model.layers if mine & set(y.members)))
    return " and ".join(n if not i else (n[:1].lower() + n[1:] if n[1:2].islower() else n) for i, n in enumerate(names)) if 0 < len(names) <= 2 else x["name"]


def _area_name(ctx: Ctx, x: dict, basis: str) -> str:
    """What an area of the mix is called; ov r1 (Aerospace: "Not mapped to a segment 45.2%"): what is placed in none of the family's segments is the others, in plain words."""
    if x["id"] == "unmapped":
        return "Other segments"
    return x["name"] if basis == "reported" else parts_named(ctx, x)


def segment_blocks(ctx: Ctx, prefix: str) -> list[Block]:
    """The segment mix and who sells what, each a visual; either one the model cannot show says "not disclosed" and why."""
    m = ctx.model
    seg = m.lens.segments or {}
    if not seg:
        return []
    out: list[Block] = []
    mix = [x for x in seg.get("mix") or [] if refs.usable(m, x["share_ref"])]
    cov = coverage(ctx)
    if seg.get("basis") in ("reported", "layers") and mix and not cov["ok"]:
        # design round 3: one company's split is not the family's mix: too few companies, or too little of the revenue, report segments
        out.append(S.words(f"{prefix}segment_mix", [{"text": "Segment mix: not found for enough companies (fewer than three, or "
                                                             "under half the revenue, have a split stored)."}],
                           priority=3, span=6))
        mix = []
    elif seg.get("basis") in ("reported", "layers") and mix and len([x for x in mix if (raw(ctx, x["share_ref"]) or 0) >= 0.5]) < 2:
        # R213 (the live Medical devices deck: a page of one bar, "at 100.0% of their revenue"): one segment is no mix
        out.append(S.words(f"{prefix}segment_mix", [{"text": f"Segment mix: all of it is one segment, {mix[0]['name'][:1].lower() + mix[0]['name'][1:]}, so there "
                                                             "is no mix to draw."}], priority=3, span=6))
        mix = []
    elif seg.get("basis") == "layers" and len([x for x in mix if not x["id"].startswith("part:")]) < 2:
        pass          # ov r1 (Aerospace: two parts in one box beside "Not mapped to a segment"): the parts' revenue, said better on the value chain's page
    elif seg.get("basis") in ("reported", "layers") and mix:
        items = [{"key": x["id"], "name": _area_name(ctx, x, seg["basis"]), "value": raw(ctx, x["share_ref"]), "cell": S.ref_cell(m, x["share_ref"]),
                  "amount": S.ref_cell(m, x["ref"])} for x in mix]
        how = ("Each bar is a segment's share of the revenue the companies report by segment, their segment names mapped onto the "
               "family's segments." if seg["basis"] == "reported" else
               "Each bar is the revenue of the part or parts named beside it, as a share of the revenue of all the parts drawn (no company's "
               "own split by segment is stored).")
        # design round 2: many segments read better as areas (a treemap) than as a long list of thin bars
        kind = "treemap" if len(items) >= TREEMAP_FROM else "segment_mix"
        out.append(S.visual(kind, f"{prefix}segment_mix",
                            ("Segment mix: " if seg["basis"] == "reported" else "The parts by kind of business: ") + family_name(m.lens.family),
                            {"items": items, "basis": seg["basis"], "family": m.lens.family, "coverage": cov["spans"]},
                            TREEMAP_HOW[seg["basis"]] if kind == "treemap" else how, priority=3, span=6))
        if seg["basis"] == "layers" and (left := groups_apart(ctx, margins=False)):
            out.append(S.words(f"{prefix}segment_left", [{"text": left[0]["text"].lstrip()}, *left[1:]], priority=3, span=6))
    elif not out:
        out.append(S.words(f"{prefix}segment_mix", [{"text": "Segment mix: " + NOT_DISCLOSED + ". No company of the family has a segment "
                                                             "split stored, and the parts do not map onto the family's segments."}],
                           priority=3, span=6))
    mx = seg.get("matrix") or {}
    own = [r for r in mx.get("rows") or [] if any((v or {}).get("basis") == "segment" for v in (r.get("marks") or {}).values())]
    if mx.get("cols") and (len(mx["cols"]) < MATRIX_MIN_COLS or len(own) < MATRIX_MIN_ROWS):
        # round 4: a matrix read only from the parts the companies are counted in restates the parts' pages (cement's showed ACC selling no
        # grey cement and left UltraTech out; software's had one column, every row marked)
        out.append(S.words(f"{prefix}who_sells_what", [{"text": "Who sells what: not found for enough companies to compare (fewer than "
                                                                "three companies have a split of their own)."}],
                           priority=4, span=6))
    elif mx.get("cols") and len(mx.get("rows") or []) < MATRIX_MIN_ROWS:
        out.append(S.words(f"{prefix}who_sells_what", [{"text": "Who sells what: not found for enough companies to compare (fewer than "
                                                                "three companies)."}],
                           priority=4, span=6))
    elif mx.get("cols"):
        cols = [{"id": c, "name": _seg_name(ctx, c)} for c in mx["cols"]]
        rows = [{"key": r["symbol"], "name": S.name_cell(m, r["symbol"]),
                 "marks": {c: {"text": "●", "basis": r["marks"][c]["basis"]} for c in mx["cols"] if c in r["marks"]}} for r in mx["rows"]]
        dropped = [{"member": s, "why": "beyond the largest by revenue"} for s in mx.get("dropped") or []]
        out.append(S.visual("matrix", f"{prefix}who_sells_what", "Who sells what", {"cols": cols, "rows": rows, "dropped": dropped,
                                                                                    "family": m.lens.family},
                            "A dot marks a segment a company sells in: from its own reported segments where stored, else from the part it "
                            "is counted in; the largest by revenue of those with either.", priority=4, span=6))
    else:
        out.append(S.words(f"{prefix}who_sells_what", [{"text": "Who sells what: " + NOT_DISCLOSED + ". Neither the companies' segments "
                                                                "nor their parts map onto the family's segments."}], priority=4, span=6))
    return out


LENDER_FAMILIES = frozenset({"banks", "nbfc"})
STRONG_SEASON = 5.0          # points between a year's busiest and quietest quarter that make a lender's season worth a page


def strong_season(items: list[dict]) -> bool:
    vals = [i["value"] for i in items if isinstance(i.get("value"), (int, float))]
    return len(vals) == 4 and max(vals) - min(vals) >= STRONG_SEASON


def seasonality_items(ctx: Ctx) -> list[dict]:
    m, got = ctx.model, H.seasons(ctx.model)
    return [{"label": H.QUARTER_SHORT[q], "q": int(q[1]), "value": got[q], "cell": S.ref_cell(m, f"lens:seasonality:{q}")}
            for q in ("Q1", "Q2", "Q3", "Q4") if q in got]


def tiles_block(ctx: Ctx, bid: str, title: str, span: int = 12, priority: int = 1) -> Block | None:
    tiles = lens_tiles(ctx)
    if not tiles:
        return None
    m = ctx.model
    how = ("Each tile is the median of the companies counted with a figure for it, and how many have one."
           if kpi_rows(ctx) else "Each tile is a median of the companies counted, or the share the largest hold.")
    return S.visual("kpi_tiles", bid, title, {"tiles": tiles, "family": m.lens.family}, how, span=span, priority=priority, min_h=1.4)


def halves(t: Block) -> list[Block]:
    """rel247 (the owner on the live Private banks guide: slide 11 half empty): with twelve measures beyond the tiles the table was too tall for
    the page under them and went to the back, leaving its page four tiles and its lines; a guide's long table is two short ones side by side."""
    k = (len(t.rows) + 1) // 2
    return [t.model_copy(update={"rows": t.rows[:k], "span": 6, "excluded_note": ""}),          # (the line of those not stored: under both)
            t.model_copy(update={"id": t.id + ":2", "title": "", "rows": t.rows[k:], "span": 6, "how_to_read": ""})]


LENS_IDS = {"sec": "sector_lens", "mix": "lens_mix", "season_sec": "lens_season", "tiles": "lens_tiles", "kpis": "lens_kpis", "seg": "lens_",
            "season": "seasonality", "peers": "peer_shares", "wc": "working_capital"}
NUMBERS_IDS = {"sec": "numbers", "mix": "numbers_mix", "season_sec": "numbers_seasons", "tiles": "numbers_tiles", "kpis": "numbers_kpis_table",
               "seg": "numbers_", "season": "numbers_season", "peers": "numbers_peer_shares", "wc": "numbers_working_capital"}


def _mix_headline(ctx: Ctx, mix_block: Block | None) -> list[dict]:
    """"<segment> is the largest segment, with <share> of the family's revenue" from the mix's own cells; else the lens headline."""
    m = ctx.model
    items = (mix_block.meta.get("items") if mix_block is not None and mix_block.visual else None) or []
    named_ = [i for i in items if i.get("key") != "unmapped"]
    best = max(named_, key=lambda i: i.get("value") or 0, default=None)
    if best and best.get("cell", {}).get("ref"):
        scope = (mix_block.meta.get("coverage") or []) if mix_block is not None else []
        # rel225 (the live Paper page: "Packaging board and kraft is the largest segment of paper and packaging, with 56.1% of its revenue", every
        # integrated mill, JK Paper's office papers among them, only because the part is called "paper and board mills"): a share worked out from the
        # parts is said of the part, by its own name, never of a segment no company reports
        if mix_block.meta.get("basis") != "reported":
            # ov r1 (Payment networks: "56.1% of the revenue of the companies counted", the card issuers' left out): whose revenue it is a share of
            a = m.aggregates.get(best["cell"]["ref"])
            whose = [{"text": "the companies counted"}] if a is None or not a.of or a.of >= (refs.value(m, "theme:members:count") or 0) else \
                [{"text": "the "}, S.ref_cell(m, best["cell"]["ref"] + "#of"), {"text": f" {family_companies(m.lens.family)}"}]
            return [{"text": f"{best['name']}: "}, best["cell"], {"text": " of the revenue of "}] + (scope or whose)
        if scope:            # design round 3: the title says whose split it is, never the whole family's from a subset
            return ([{"text": f"{best['name']} is the largest segment of the "}] + scope +
                    [{"text": " with a segment split, at "}, best["cell"], {"text": " of their revenue"}])
        return [{"text": f"{best['name']} is the largest segment of {family_name(m.lens.family).lower() or 'the business'}, with "},
                best["cell"], {"text": " of its revenue"}]
    return H.for_section("sector_lens", m)


def _lens_headline(ctx: Ctx) -> list[dict]:
    """The lens page's finding: its first two disclosed measures' medians, and how many of its measures no company discloses (else the
    lens counts' headline)."""
    m = ctx.model
    # vet (live private banks: "Median CASA ratio 31.6% and net interest margin 3.3%" from 7 of 29 banks, D8): a measure leads the title only
    # from a median of at least BEST_MIN_N companies, and one that fewer than two thirds of the companies disclose says whose it is
    pop = [k for k in core_rows(ctx) if k["status"] == "populated" and refs.usable(m, k["ref"]) and _kpi_n(m, k["ref"])[0] >= H.BEST_MIN_N][:2]
    if not pop:
        return H.for_section("sector_lens", m)
    fam_n = family_companies(m.lens.family)
    spans: list[dict] = []
    # ov r1 (US Media: "Median revenue growth +13.2% and EBITDA margin 0.2%", of its 6 software companies, the theme's own median margin being 7.5%): a
    # family that is a part of the companies counted is named with its number, never read as the theme
    of0, counted = _kpi_n(m, pop[0]["ref"])[1], refs.value(m, "theme:members:count")
    part = bool(of0 and counted and of0 < counted)          # (US Homebuilders: 14 of 21, "Median EBITDA margin 10.5%" beside the theme's 8.2%)
    if part:
        spans += [{"text": "Of the "}, S.ref_cell(m, pop[0]["ref"] + "#of"), {"text": f" {fam_n}, "}]
    for i, k in enumerate(pop):
        name = k["name"] if not k["name"][1:2].islower() else k["name"][:1].lower() + k["name"][1:]
        spans += ([{"text": " and "}] if i else []) + [{"text": ("" if i else "median " if part else "Median ") + name + " "}, S.ref_cell(m, k["ref"])]
        n, of = _kpi_n(m, k["ref"])
        if of and n < of * SCOPE_MIN:
            spans += [{"text": " (of the "}, S.ref_cell(m, k["ref"] + "#n"), {"text": f" {fam_n if not i and not part else ''}".rstrip() + " with a figure)"}]
    found, lost = ("lens:kpis_main:count", "lens:kpis_main_not:count") if "lens:kpis_main:count" in m.aggregates else ("lens:kpis_populated:count", "lens:kpis_not_disclosed:count")
    nd, of = refs.value(m, lost), refs.value(m, found + "#of")
    main = "main measure" if of != len(kpi_rows(ctx)) else "measure"          # ov266 ("3 of the 15 measures" over a table of two): the ones this page lists
    if isinstance(nd, (int, float)) and nd and of and nd * 2 > of:
        # R217 (the live Paper page led with "15 of the 18 measures are not disclosed"): where most are not, the title says what there is
        spans += [{"text": "; found so far: "}, S.ref_cell(m, found), {"text": " of the "}, S.ref_cell(m, found + "#of"), {"text": f" {main}s of the industry"}]
    elif isinstance(nd, (int, float)) and nd:
        spans += [{"text": "; "}, S.ref_cell(m, lost), {"text": " of the "}, S.ref_cell(m, found + "#of"),
                  {"text": f" {main}{'s' if of != 1 else ''}" + (" was " if nd == 1 else " were ") + NOT_FOUND.lower()}]
    return spans


def _kpi_n(m, ref: str) -> tuple[int, int]:
    """(companies a lens measure's median is of, companies it could cover); (0, 0) when the model holds no such aggregate."""
    a = (m.aggregates or {}).get(str(ref).split("@")[0])
    return (int(a.n or 0), int(a.of or 0)) if a is not None else (0, 0)


def _opens(b: Block, spans: list[dict]) -> Block:
    """A block that may open a page of its own, with that page's action title (its finding, from the model's cells)."""
    return b.model_copy(update={"meta": {**b.meta, "headline_spans": spans}})


def sector_lens(ctx: Ctx, ids: dict | None = None, title: str = "") -> list[DocSection] | None:
    """The sector lens (design round 1: it ran to five pages, four of them "continued"): the family's measures as tiles, its segment mix
    and who sells what, its seasons and who leads each part, laid out page after page as they fit, each picture that opens a page
    carrying that page's own finding; every measure of the lens with its definition, period and source is in the appendix."""
    m = ctx.model
    ids = ids or LENS_IDS
    fam_ = family_name(m.lens.family)
    tiles = tiles_block(ctx, ids["tiles"], f"{fam_}: the industry's measures" if fam_ else "The business's measures")
    season = seasonality_items(ctx)
    own_season = None
    if season and m.lens.family in LENDER_FAMILIES and not strong_season(season) and ids is not NUMBERS_IDS:
        # polish171: a lender's quarters move with its book, not a season: the deck and the page draw them only when the season is
        # strong. The guide keeps them on its lens page (they share it with the lines saying what is not shown, which a lender's lens page
        # has no room for; alone they made a page 13% full)
        season = []
    if tiles is None and not season:
        ctx.omit(ids["sec"], "the model holds none of the business's own measures")
        return None
    seg = segment_blocks(ctx, ids["seg"])
    found = any(k["status"] == "populated" and refs.usable(m, k["ref"]) for k in core_rows(ctx)) or not kpi_rows(ctx)
    if not season and not any(b.visual for b in seg) and not found:
        ctx.omit(ids["sec"], "none of the business's own measures was found")          # ov252: a page of tiles that all said "not found"
        return None
    seg_vis = [b for b in seg if b.visual]
    seg_words = [b for b in seg if not b.visual]
    # R217: what the page holds in plain words, and the season's page its own name (the contents list said "Sector lens: Telecom" twice)
    # ov r1 (US REITs: "Real estate investment trusts · Real estate investment trusts: the measures that matter"): a theme's name isn't said twice
    title = title or (f"{fam_}: the measures that matter" if fam_ and fam_.lower() != str(m.header.name or "").lower() else "The measures that matter")
    if not found and seg_vis:
        # ov r1 (the same page: four tiles of "not found" over the mix, under "15 measures of its own, none of them found so far"): the mix alone, its finding above it
        tiles, title = None, "What the industry sells"
    blocks: list[Block] = []
    if tiles is not None:
        blocks.append(tiles)
        if (t := kpi_table(ctx, ids["kpis"], defs=False)) is not None:
            shown = {x.get("key") for x in tiles.meta.get("tiles") or []}
            rest = [r for r in t.rows if r.get("key") not in shown]
            if rest and len(rest) < len(t.rows) and (ids is NUMBERS_IDS or len(t.rows) > LENS_TABLE_MAX):
                # round 4: in the guide, the measures beyond the tiles (a bank's ten ran the table and its line off the page); vet: in the
                # deck and the page too when the table is longer than LENS_TABLE_MAX rows (live private banks: the whole table of twelve, the
                # tiles' four again, went to the appendix and left the tiles alone on a page 49% full); a short table stays whole beside them
                t = t.model_copy(update={"rows": rest, "title": t.title.replace("the measures the companies disclose",
                                                                                "the other measures the companies disclose")})
            blocks += halves(t) if ids is NUMBERS_IDS and len(t.rows) > LENS_TABLE_MAX else [t]
    if seg_vis:
        # design round 3: who sells what alone takes the page's width, so its columns carry their segments' names
        # with the mix beside it, the mix takes a third and who sells what two thirds (a treemap reads at any width; the matrix's columns
        # need the room to be named)
        blocks += [b.model_copy(update={"priority": 2, "span": 12 if len(seg_vis) == 1 else (8 if b.kind == "matrix" else 4)})
                   for b in seg_vis]
        first = seg_vis[0]
        if first.kind in ("segment_mix", "treemap"):
            spans = _mix_headline(ctx, first)
        else:                     # who sells what alone: led by the largest company it reads
            rows_ = first.meta.get("rows") or []
            spans = ([{"text": "Who sells what, from "}, S.name_cell(m, rows_[0]["key"]),
                      {"text": " down"}] if rows_ else H.for_section("sector_lens", m))
        blocks[len(blocks) - len(seg_vis)] = _opens(blocks[len(blocks) - len(seg_vis)], spans)
    if season:
        from . import pictures as P
        sb = S.visual("seasonality", ids["season"], "The share of a year's revenue that each three months bring",
                      {"quarters": season, "n": S.ref_cell(m, "lens:seasonality:n")},
                      "Each column is three months' share of its company's last four quarters' revenue, the median company; "
                      "equal columns mean no season." + P.apart(season), span=12, priority=1 if not blocks else 2)
        dial = P.dial(ctx, ids["season"], season, priority=sb.priority)
        sb = dial if dial is not None else sb        # deck241: the year as a dial, when all four quarters are kept
        if blocks and (seg_vis or dial is not None or ids is not NUMBERS_IDS):
            # polish171 (both live decks: the busiest-quarter chart shared a page with another finding's picture or table): the seasons
            # are a page of their own, under their own finding, so whatever sits on a page supports its title
            own_season = S.section(ids["season_sec"], ids["sec"], "Busy and quiet quarters", H.season_headline(m), [sb])
        else:                    # the guide's lens with no picture of its own beside its table: the seasons open its second page
            blocks.append(_opens(sb, H.season_headline(m)) if blocks else sb)
    # polish171 (both live decks: "who leads each part", shares of the parts' revenue, beside the busiest-quarter chart): a table on a page
    # supports that page's finding; the parts' leaders and their shares are each part's own page's finding, so they are not repeated here
    # design round 3: the lines saying what is not shown stay on the lens page, after its pictures (alone at the back, or first on a
    # page, they made a page 4% full or a page with no finding)
    # round 42 (IN Non-bank lenders: "Working-capital days are not stored yet"): a lender has no stock and no customers' bills to count days of
    wc = {} if mostly_lenders(ctx, [x.def_.id for x in counted_layers(ctx)]) else m.lens.working_capital or {}
    wc_line = {"key": ids["wc"], "spans": [{"text": "Working-capital days are not stored yet, so they are not shown."}]}
    seg_words = [b.model_copy(update={"priority": 2, "span": 12 // max(len(seg_words), 1)}) for b in seg_words]     # side by side
    if wc.get("state") == "unavailable" and seg_words:      # the lines stay together on the lens page, under its pictures
        seg_words[-1] = seg_words[-1].model_copy(update={"rows": list(seg_words[-1].rows) + [wc_line]})
    elif wc.get("state") == "unavailable":
        seg_words = [S.words(ids["wc"], wc_line["spans"], priority=2)]
    # round 4: one mix and its lines side by side (the mix alone took the page's width and pushed the lines to a page of their own)
    mixes = [i for i, b in enumerate(blocks) if b.kind in ("segment_mix", "treemap")]
    if len(seg_vis) == 1 and mixes and seg_words:
        i = mixes[0]
        words = seg_words[0]
        for extra in seg_words[1:]:
            words = words.model_copy(update={"rows": list(words.rows) + list(extra.rows)})
        # rel247: the mix takes its page's width, its lines under it (beside it they left half the slide empty); ov r1: the deck's too, as the guide's
        blocks[i] = blocks[i].model_copy(update={"span": 12})
        blocks.insert(i + 1, words.model_copy(update={"span": 12}))
        seg_words = []
    blocks += seg_words
    head = _lens_headline(ctx) if tiles is not None else blocks[0].meta["headline_spans"] if seg_vis else H.season_headline(m)
    sec = S.section(ids["sec"], ids["sec"], title, head, blocks)
    return [sec] + ([own_season] if own_season is not None else [])


_MON = {m: i for i, m in enumerate(("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"))}


def _month(label: str) -> int | None:
    mo, _, yr = str(label).partition(" ")
    return int(yr) * 12 + _MON[mo[:3]] if mo[:3] in _MON and yr.isdigit() else None


def _gaps(labels: list[str]) -> list[str]:
    """The quarters missing between the labels ("Dec 2025" between "Sep 2025" and "Mar 2026"), in order with them (round 4: the line was
    drawn as one step across the missing quarter, the axis spacing the two as if consecutive)."""
    out: list[str] = []
    for lb in labels:
        if out and _month(out[-1]) is not None and _month(lb) is not None:
            k = _month(out[-1]) + 3
            while k < _month(lb) and len(out) < 40:
                out.append(f"{list(_MON)[k % 12]} {k // 12}")
                k += 3
        out.append(lb)
    return out


def quarter(ctx: Ctx) -> DocSection | None:
    m = ctx.model
    sid = "theme:quarter_sales:series"
    s = m.series.get(sid)
    pts = [p for p in (s.points if s else []) if p.value is not None]
    if len(pts) < 2:
        ctx.omit("quarter", "too few quarters reported by the same companies")
        return None
    if s.n < refs.MEDIAN_MIN_N:          # ov r1 round 41 (Textiles: a page for the ₹104 cr of two companies of 329)
        ctx.omit("quarter", "fewer than three companies report every quarter")
        return None
    items = [{"label": p.label, "value": p.value, "cell": S.ref_cell(m, f"{sid}@{p.label}")} for p in pts]
    have = {it["label"]: it for it in items}
    every = _gaps([it["label"] for it in items])
    missing = [lb for lb in every if lb not in have]
    if sum(1 for a, b in zip(every, every[1:]) if a in have and b in have) < 2:
        # round 4: with every other quarter missing (air conditioners: Sep 2025, Mar 2026, Sep 2026) the line is three lone dots
        ctx.omit("quarter", "too few consecutive quarters reported by the same companies")
        return None
    line_items = [have.get(lb) or {"label": lb, "value": None, "cell": None} for lb in every]     # a gap breaks the line
    blocks = [S.visual("time_line", "quarters", "Revenue of the same companies, quarter by quarter",
                       {"points": line_items, "headline": items[-1]["cell"], "members": list(s.members)},
                       "One line: the companies that report every quarter shown, their revenue added; labelled by the quarter's last month"
                       + ("; a break in the line is a quarter not every one of them reports." if missing else "."))]
    blocks.append(S.table("quarter_table", "Quarterly revenue", [S.col("q", "Quarter to"), S.col("sales", "Revenue", True)],
                          [S.row(p["label"], {"q": S.text_cell(p["label"]), "sales": p["cell"]}) for p in items]))
    return S.section("quarter", "quarter", "The latest quarters", H.for_section("quarter", m), blocks)
