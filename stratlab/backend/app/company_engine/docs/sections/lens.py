"""F: the company deck's page 4, "The industry's own measures" (company plan section 4; brought into phase 1 at the owner's ask: a
company's industry measures are always on its deck: ARPOB, occupancy and beds for a hospital; CASA, NIM and GNPA for a bank).

Which measures: the company's lens family's own measures (the lens file's KPIs that are not read off the statements page: those are on the
other pages), in the lens file's order, then any measure the model holds that the lens file does not name. A measure the model holds with
a value in some period prints its latest value, the family median when the model holds one, and a line over its periods; a measure the
family has and the model does not is printed by name with why, never dropped and never a zero: the model's reason (figures/sector.py,
`LensKpi.gap` and its figure's first flag) in plain words: "Not stored yet" (none of its sources is stored for the company yet, or a figure
read and held by the collector's check), "Not found" (looked for in the stored sources; the company may still give it) or "Not applicable" (a one-business
measure of a diversified company). A reason's own dates and counts are left out of the words (they would be numbers with no id: C1).

R211: the page is drawn when at least one of the measures has a figure; the measures without one are named in one line, and with none read the
page is left out and the method page names what was looked for. Nothing here computes a number: every figure is a "kpi:<id>@<period>" or "kpi:<id>:median" id of the model."""
from __future__ import annotations

import re

from ....theme_engine.docs import spec as S
from ....theme_engine.narrative.text import in_sentence
from ...narrative import headlines as H
from ....data_rules import NOT_FOUND, NOT_FOUND_IN
from .. import drawn as DR
from .base import Ctx, cell, raw, section, text, usable
from .segments import says_share

TILES_MOST = 6
TILES_WITH_LINES = 4
TALL_H = 3.4                     # depth210: the least height of two rows of tiles that lead a page with no charts
TILES_A_ROW = 3                  # depth210: tiles side by side with no charts under them
TABLE_DEF_WORDS = 60             # a definition in the appendix table of every measure
WHY_WORDS = 48                   # a measure's reason for no value in the appendix table
DEF_WORDS = 90                  # a measure's definition on the page, past which its asides go
LINE_MIN = 3                     # cdeck2b: a measure is drawn over time from three periods (as its tile's own line is; two are in the table)
LINES_MOST = 6
POINTS_MOST = 12
OTHERS_ON_PAGE = 8
NAMES_MOST = 6                   # depth210: measures with no figure named in the page's line of them, a reason
TILE_HOW = 66                    # depth210: characters of a tile's period and arithmetic over the charts of the page: two lines of a tile a quarter wide
PAGE_ROWS_WITH_TILES = 8         # deep206deck: ... and under a row of tiles
ON_SPLIT = "on_split"            # ov r1: a share the page of its segments or regions prints (`_of_the_split`)
NOT_DISCLOSED = NOT_FOUND          # the state "not_disclosed" in words: looked for, never "the company doesn't give it" (data_rules)
STATUS = {"not_disclosed": NOT_DISCLOSED, "not_read_yet": "Not found yet", "source_unavailable": "Not applicable",
          "not_filed_in_market": "Not filed in this market", ON_SPLIT: "On another page"}
# depth210 (the owner: "Not stored yet" is our word, not a reader's): what the page says before the names of the measures with no figure
LINE = {**{k: v for k, v in STATUS.items() if k != ON_SPLIT}, "not_disclosed": NOT_FOUND_IN[0].upper() + NOT_FOUND_IN[1:], "not_read_yet": "Not found in the documents read so far"}
SHORT = {"not_disclosed": "not in what we have read", "not_read_yet": "not in the documents read so far", "source_unavailable": "does not apply here",
         "not_filed_in_market": "not filed in this market", ON_SPLIT: "on the Segments page"}
FALLBACK = {"not_disclosed": "looked for in the company's stored filings and documents, not found",
            "not_read_yet": "none of the documents that state it has been read yet", "source_unavailable": "does not apply to the company",
            "not_filed_in_market": "not filed in this market"}
PREFIXES = ("not stored yet: ", "not disclosed: ")
ACCOUNTS = frozenset({"accounts"})                 # any company's filed accounts give it: after the industry's own measures
STATEMENT_SOURCES = frozenset({"page"})            # read off the statements: on the financial pages already


def other_market(k: dict, region: str | None) -> bool:
    """deep206deck (a US bank's industry page named CASA ratio and gross NPA, an Indian bank's filings' measures): a lens measure only
    another market's filings state ("markets" in the lens file) is no measure of this company's industry here."""
    mk = k.get("markets") if isinstance(k, dict) else None
    return bool(region and mk and region not in mk)


def family_measures(family: str, region: str | None = None) -> list[dict]:
    """The family's own measures as its lens file names them: [{"id", "name", "unit", "definition", "period", "source_kind"}]; with
    `region`, the measures another market's filings alone state are left out (other_market)."""
    if not family:
        return []
    d = _file(family, region)
    out = []
    for k in d.get("kpis") or []:
        if not isinstance(k, dict) or not k.get("id") or k.get("source_kind") in STATEMENT_SOURCES or other_market(k, region):
            continue
        out.append({"id": str(k["id"]), "name": str(k.get("name") or k["id"]), "unit": str(k.get("unit") or ""),
                    "definition": str(k.get("definition") or ""), "period": str(k.get("period") or ""),
                    "source_kind": str(k.get("source_kind") or "")})
    return out


def _file(family: str, region: str | None = None) -> dict:
    """The family's lens file as data; R211: a US company's is its US one (its measures, names and units are what US companies report)."""
    try:
        from ....theme_engine.lens import library
        return library.raw(family, region or "")
    except Exception:
        return {}


def _raw_kpi(family: str, kid: str) -> dict:
    return next((k for k in _file(family).get("kpis") or [] if isinstance(k, dict) and k.get("id") == kid), {})


# deep206web (HDFCBANK live: "Every banks measure", "The other banks measures disclosed"): a family's name is a plural noun ("banks",
# "non-bank lenders", "insurers"), so the titles name it after "for", never as an adjective.
def family_word(fam: str, region: str | None = "") -> str:
    """lens200: the family as the page's titles say it, its lens file's own name in a sentence ("oil and gas", "non-bank lenders", "IT
    services"), never its id with the underscores dropped ("oil gas", "nbfc"); the id's words when the library has no file for it."""
    try:
        from ....theme_engine.lens import library
        sp = library.get(fam, region or "")
    except Exception:
        sp = None
    name = sp.name if sp is not None and sp.name else str(fam or "").replace("_", " ")
    return name if name[:2].isupper() or name[1:2] == "&" else name[:1].lower() + name[1:]


def in_family(word: str) -> str:
    """A family's name before the word "family" ("drug and biotech companies" -> "the drug and biotech family")."""
    return re.sub(r"\s+(?:companies|company)$", "", word)


LEASES_OUT = "leases left out"


def said_name(name: str, k) -> str:
    """The measure's name as printed: a net debt worked out without the leases (figures/worked.net_debt) says so in its name, not only in the
    appendix (IndiGo's live deck, 26 Dec: "Net debt −₹49,769 cr" on one page, borrowings of ₹77,749 cr, mostly aircraft leases, on another)."""
    out = k is not None and k.worked is not None and any(LEASES_OUT in w for w in k.worked.words)
    return f"{name}, {LEASES_OUT}" if out and LEASES_OUT not in name else name


def measures(ctx: Ctx) -> list[dict]:
    """The page's measures in order: the family's, each with the model's KPI (or None), then the model's others. A measure is "shown"
    when the model has at least one period of it with a plain value."""
    region = ctx.model.header.region
    held = {k.id: k for k in ctx.model.lens.kpis}
    fam = family_measures(ctx.family, region)
    for x in family_measures(ctx.family):          # deep206deck: another market's measure is not shown as one the model holds either
        if other_market(_raw_kpi(ctx.family, x["id"]), region):
            held.pop(x["id"], None)                # (its Indian lens says which; a US company's own measures have ids of their own)
    out = []
    for m in fam:
        k = held.pop(m["id"], None)
        # int199: the unit as the company's market says it (a US company's rupee units in dollars), the lens file's when the model has none
        from ....theme_engine.lens.library import local_unit
        unit = k.unit if k and k.unit else local_unit(m["unit"], ctx.model.header.region)
        out.append({**m, "name": said_name(k.name if k and k.name else m["name"], k), "unit": unit, "kpi": k})
    for kid, k in held.items():
        if k.source_kind in STATEMENT_SOURCES:            # a statements figure (EBITDA margin, ROCE, P/B): on its own page already
            continue
        name = said_name(k.name or kid.replace("_", " ").capitalize(), k)
        # depth210: a measure of another reported business says whose it is ("Retail: Stores")
        out.append({"id": kid, "name": f"{k.part}: {name}" if k.part else name, "unit": k.unit, "definition": k.definition if k.part else "",
                    "period": "", "source_kind": "", "kpi": k})
    # depth210: the measures only the industry (or another of the company's businesses) has lead; those of any company's accounts (RELIANCE's
    # EBITDA margin and inventory days took its page's tiles before its throughput, subscribers and ARPU) come after them
    out.sort(key=lambda m: bool(m["kpi"] is not None and m["kpi"].source_kind in ACCOUNTS))
    # ov r1 (Sun Pharma: "Not found in what we have read: US share of revenue", a page after the split that prints it at 29%): a share the segments' page
    # prints, with no period stated for it, is that page's: its row here says so, and it is not said to be missing
    for m in out:
        k = m["kpi"]
        # the measure's periods, oldest first by their end: its history (builder A's, phase 2: up to twelve periods) with its values
        # one point a period: the same figure stated under two wordings of one period ("Sep 2026" and "Quarter to Sep 2026") is one
        # point, under the wording the model's own value carries
        src = (list(k.history) + list(k.values)) if k else []
        own = {v.period.label for v in (k.values if k else [])}
        by_end: dict[str, str] = {}
        for v in src:
            lab = v.period.label
            if not lab or not usable(ctx, f"kpi:{k.id}@{lab}"):
                continue
            e = str(v.period.end or "") or lab
            if e not in by_end or lab in own:
                by_end[e] = lab
        m["labels"] = [by_end[e] for e in sorted(by_end)][-POINTS_MOST:]
        m["shown"] = bool(m["labels"]) and (k is None or k.status != "not_disclosed" or bool(m["labels"]))
        m["median_ref"] = median_ref(ctx, k, m["labels"][-1] if m["labels"] else "")
        m["median"] = bool(m["median_ref"])
        m["gap"] = (k.gap if k and k.gap in STATUS else "not_disclosed") if not m["shown"] else None
        m["why"] = reason(k, m["gap"]) if not m["shown"] else ""
        if not m["shown"] and (_of_the_split(k) or says_share(ctx, m["name"])) and not any(o.get("id") == "segments" for o in ctx.omitted):
            m["gap"], m["why"] = ON_SPLIT, SHORT[ON_SPLIT]
        m["held"] = bool(k and not m["shown"] and ("held by the collector" in _flag(k) or _flag(k).startswith("F7:")))
    return out


def median_ref(ctx: Ctx, k, last: str) -> str:
    """The family median to print beside a measure: its own (LensKpi.family_median), else its median in its latest period when three or
    more companies of the family disclose it (LensKpi.medians, builder A's); "" when neither."""
    if k is None:
        return ""
    if usable(ctx, f"kpi:{k.id}:median"):
        return f"kpi:{k.id}:median"
    if last and usable(ctx, f"kpi:{k.id}:median@{last}"):
        return f"kpi:{k.id}:median@{last}"
    return ""


def _of_the_split(k) -> bool:
    vs = (list(k.history) + list(k.values)) if k is not None else []
    return bool(k is not None and any(v.usable() and v.basis == "segment" for v in k.values) and not any(v.period.label for v in vs if v.usable()))


def _flag(k) -> str:
    return str(k.values[0].flags[0]) if k is not None and k.values and k.values[0].flags else ""


def reason(k, gap: str | None) -> str:
    """Why a measure has no value, in plain words: the model's reason with its own dates, counts and brackets left out (cut at the first
    clause that still holds a digit), else the gap's own words."""
    import re
    t = _flag(k)
    for pre in PREFIXES:
        if t.lower().startswith(pre):
            t = t[len(pre):]
    t = re.sub(r"\s*\([^)]*\)", "", t).strip()
    if _digits(t):
        keep = []
        for part in t.split(": "):
            if _digits(part):
                break
            keep.append(part)
        t = ": ".join(keep).strip()
    t = " ".join(t.split()).rstrip(".:;, ")
    return t or FALLBACK.get(gap or "not_disclosed", FALLBACK["not_disclosed"])


_SPAN = re.compile(r"^\s*(\d+)\s+months?\s+to\s+", re.I)
_MONTH_YEAR = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}\b")
# ov r1 (HDFC Life: "Six months to Sep 2026" and "half year to Sep 2026" on one page of cards): one wording, with the capital the read ones have; `mid` lowers it
SPAN_WORDS = {"3": "Quarter to ", "6": "Six months to ", "9": "Nine months to ", "12": "Year to "}


def mid(t: str) -> str:
    """A period's words inside a sentence: "quarter to Sep 2026", never "in Quarter to Sep 2026" (a month's name keeps its capital)."""
    t = str(t or "")
    return t[:1].lower() + t[1:] if t[:3] not in {m[:3] for m in ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                                                                   "Nov", "Dec")} else t


_BALANCE_OVER = re.compile(r"^\s*((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2}),\s*over the (?:fiscal )?year to "
                           r"((?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (?:19|20)\d{2})\s*$", re.I)


def period_words(label: str) -> str:
    """A measure's period as printed: its month and year, with a span said in words ("6 months to Sep 2026, annualised" prints "Six months
    to Sep 2026, annualised"): no digit is printed that is not a period's month and year (C1). int198: a balance over a year's flow (US
    inventory days, "Dec 2025, over the fiscal year to Dec 2025") is said once, "Year to Dec 2025", so a tile's period stays on one line;
    a balance dated before the year's end keeps both ("Sep 2025; year to Dec 2025")."""
    b = _BALANCE_OVER.match(str(label or ""))
    if b:
        return f"Year to {b.group(2)}" if b.group(1) == b.group(2) else f"{b.group(1)}; year to {b.group(2)}"
    t = _SPAN.sub(lambda m: SPAN_WORDS.get(m.group(1), "Months to "), str(label or ""))
    if _digits(_MONTH_YEAR.sub("", t)):
        got = _MONTH_YEAR.findall(t)
        return got[-1] if got else "–"
    return t


# deep206web (TCS live: "Deal wins (total contract value) ($ million)" printed beside "$9.6 bn"; "Inventory days (days)", "Headcount
# (count)"): a measure's name carries its unit only where its printed figure doesn't say it already: not a ratio or a change, not an
# amount in the market's money (the figure prints "₹4,120 cr", "$9.6 bn"), not a plain count, not a unit its name already says.
_SAID_UNITS = ("%", "x", "% chg", "₹ crore", "$ million", "count")


def _label(m: dict) -> str:
    u = m["unit"]
    if not u or u in _SAID_UNITS or re.search(rf"\b{re.escape(u)}\b", m["name"], re.I):
        return m["name"]
    if u[0] in "₹$" and u[1:2] == " " and re.search(rf"\b{re.escape(u[2:])}\b", m["name"], re.I):
        return f"{m['name']} ({u[0]})"                 # R211: "Core FFO a share ($)", never "a share ($ a share)"
    return f"{m['name']} ({u})"


def _name_cell(m: dict) -> dict:
    """A measure's name as the lens file spells it (its digits, as in "13th-month persistency", are part of the name, never a figure)."""
    return {"text": _label(m), "name": m["id"]}


def line_group(ctx: Ctx, m: dict) -> dict:
    """A measure's panel of a small-multiples chart: a point a period it holds (its latest last: the same "kpi:<id>@<period>" its tile and
    table print), the family median beside its name and (hist201) the family's median in each of its periods, a dashed line, where three
    or more companies of the family hold that period (LensKpi.medians, "kpi:<id>:median@<period>"); a period with fewer is a gap in it."""
    kid = m["id"]
    pts = [{"label": period_words(lab), "value": raw(ctx, f"kpi:{kid}@{lab}"), "cell": cell(ctx, f"kpi:{kid}@{lab}")} for lab in m["labels"]]
    g = {"name": _label(m), "key": kid, "points": pts}
    if m["median"]:                         # cdeck2b (company plan section 4, page 4): the family median, a dashed line in the panel
        g["median"] = cell(ctx, m["median_ref"])
    line = [cell(ctx, f"kpi:{kid}:median@{lab}") if usable(ctx, f"kpi:{kid}:median@{lab}") else None for lab in m["labels"]]
    if sum(1 for x in line if x is not None) >= 2:
        g["median_line"] = line
    return g


HISTORY_WORDS = {0: "No", 1: "One", 2: "Two"}


NOT_DRAWN = ", so none of them is drawn over time here; "        # (rel247: the drawn cards show the periods held)


def history_note(ms: list[dict], which: str = "these measures") -> str:
    """hist201: with no measure over LINE_MIN periods or more, a plain sentence that the history fills as quarters are read (how many
    periods the deepest measure holds, in words: no digit that is not a figure, C1), the note line under the page's tiles or table (never a
    block of its own: the TCS fixture's industry page left a page of it alone), never a line drawn from too few points; "" when a measure
    has a line."""
    most = max((len(m["labels"]) for m in ms), default=0)
    if most >= LINE_MIN:
        return ""
    # web205 (owner: "'One period of these measures is stored so far…' shows while a chart with several periods is drawn"): the note says
    # only what this block holds, the latest period of each measure, and that none of these is drawn over time here
    return (f" {HISTORY_WORDS.get(most, 'One')} period{'' if most == 1 else 's'} of {which} {'has' if most == 1 else 'have'} been read so far"
            f"{NOT_DRAWN}the history fills as quarters are read.")


WORKED_LINE = "How the figures worked out here were reached is in the appendix."


def _said_on_tile(ctx: Ctx, m: dict, lined: bool) -> bool:
    """Whether a worked-out measure's arithmetic is said on its tile: over the page's charts only when two lines hold it (a third made the
    tiles two rows and sent the charts to a page of their own: Tata Steel's, JPMorgan's); else it is in the appendix, the tile says it is worked out and the line under the tiles where (WORKED_LINE)."""
    how = arithmetic(ctx, m)
    return bool(how) and (not lined or len(period_words(m["labels"][-1])) + 2 + sum(len(x["text"]) for x in how) <= TILE_HOW)


def is_share(m: dict) -> bool:
    """Whether a measure is a share of a whole (a per cent, never a change)."""
    return m["unit"] == "%"


def card(ctx: Ctx, m: dict, t: dict, lined: bool = False) -> dict:
    """rel247: a measure's tile as a card of the drawn page: its figure, its period, its industry's median, and its periods when no chart
    under it draws them; a worked-out measure keeps the words its tile says it with."""
    kid, last = m["id"], m["labels"][-1]
    how = any(x.get("ref") and x.get("ref") != m["median_ref"] for x in t["sub"])
    return {"name": {"text": _label(m), "name": kid}, "cell": cell(ctx, f"kpi:{kid}@{last}"), "share": is_share(m), "change": "chg" in m["unit"], "times": m["unit"] == "x",
            "when": t["sub"] if how else [{"text": period_words(last)}] + ([{"text": ", worked out"}] if arithmetic(ctx, m) else []),
            "median": cell(ctx, m["median_ref"]) if m["median"] and not how else None,
            "series": [] if lined else [{"label": period_words(lab), "cell": cell(ctx, f"kpi:{kid}@{lab}")} for lab in m["labels"][-6:]]}


def _tile(ctx: Ctx, m: dict, lined: bool = False, in_table: bool = False) -> dict:
    if not m["shown"]:
        sub = "read, held by a check" if m["held"] else SHORT.get(m["gap"], SHORT["not_disclosed"])
        return {"label": _label(m), "value": text(STATUS.get(m["gap"], NOT_DISCLOSED)), "sub": [{"text": sub}], "series": []}
    kid, last = m["id"], m["labels"][-1]
    sub = [{"text": period_words(last)}]
    if m["median"]:
        sub += [{"text": "; family median "}, cell(ctx, m["median_ref"])]
    if not in_table and (how := arithmetic(ctx, m)):              # depth210: a worked-out figure says what it was worked out from, under it
        sub += [{"text": ": "}] + _inside(how) if _said_on_tile(ctx, m, lined) else [{"text": ", worked out"}]
    return {"label": _label(m), "value": cell(ctx, f"kpi:{kid}@{last}"), "sub": sub,
            "series": [raw(ctx, f"kpi:{kid}@{lab}") for lab in m["labels"]]}


def arithmetic(ctx: Ctx, m: dict) -> list[dict]:
    """depth210: how a worked-out measure was worked out, as a sentence of the model's own figures ("Revenue of ₹53,338 cr over 696,654
    vehicles sold"); [] for a measure the company states."""
    k = m["kpi"]
    w = k.worked if k is not None else None
    if w is None or len(w.words) != len(w.parts) + 1:
        return []
    out = [{"text": w.words[0]}] if w.words[0] else []
    for i in range(len(w.parts)):
        ref = f"kpi:{k.id}:part:{i}"
        if not usable(ctx, ref):
            return []
        out.append(cell(ctx, ref))
        if w.words[i + 1]:
            out.append({"text": w.words[i + 1]})
    return out


def _inside(spans: list[dict]) -> list[dict]:
    """Spans said inside a sentence: the first word in lower case, unless it is an abbreviation ("EBITDA")."""
    t = spans[0]["text"] if spans and "ref" not in spans[0] else ""
    return [{**spans[0], "text": t[:1].lower() + t[1:]}] + spans[1:] if t and not t[1:2].isupper() else spans


def worked_table(ctx: Ctx, ms: list[dict], bid: str, appendix: bool = False):
    """The arithmetic of the measures of `ms` that are worked out, a row each, or None."""
    rows = [S.row(m["id"], {"m": _name_cell(m), "how": how}) for m in ms if m["shown"] and (how := arithmetic(ctx, m))]
    if not rows:
        return None
    return S.table(bid, "How the worked-out measures were worked out", [S.col("m", "Measure"), S.col("how", "From the company's own filed figures")], rows,
                   "The company does not state these itself where we read: each is arithmetic on figures it filed, all of one period and one "
                   "set of accounts.", priority=3 if appendix else 2, appendix=appendix)


def lens(ctx: Ctx):
    fam = ctx.family
    ms = measures(ctx)
    if not ms:
        ctx.omit("lens", "the company's industry has no measures of its own in the library yet" if fam else
                 "the company's industry is not known yet")
        return None
    shown = [m for m in ms if m["shown"]]
    hidden = [m for m in ms if not m["shown"]]
    if not shown:
        # R211 (the owner: a page of boxes that each say "not found" tells a reader nothing): with no figure the page is not drawn, in either
        # market; the method page names the measures looked for
        ctx.omit("lens", "a holding company makes no loans of its own, so a lender's measures say nothing of it" if ctx.holding else none_words([m for m in hidden if m["gap"] != ON_SPLIT] or hidden))
        return None
    multi = sum(1 for m in shown if len(m["labels"]) >= LINE_MIN) >= 2
    groups = []
    for m in shown:
        if len(m["labels"]) < LINE_MIN or m["id"] in ctx.on_variants:      # cdeck2b: a lender's or insurer's own pages draw these over time
            continue
        groups.append(line_group(ctx, m))
        if len(groups) >= LINES_MOST:
            break
    # with lines over time to draw, the tiles are the disclosed measures (at most TILES_WITH_LINES) and the rest are named in a line
    # under them; else every measure has its tile, the undisclosed ones saying so
    lined = len(groups) >= 2
    # cdeck2b: with no lines on this page (a lender's or insurer's own pages draw them), the disclosed measures each have a tile
    # deep206deck (42 of 92 sampled decks drew a page of tiles that each said "Not stored yet"): a tile is a measure with a figure; the
    # measures with none are rows of the page's table of every measure (its latest, or why it has none, and what it is), never a tile
    tiled = shown[:TILES_WITH_LINES] if lined else shown[:TILES_MOST]
    tiles = [_tile(ctx, m, lined) for m in tiled]
    rest = [m for m in ms if m not in tiled and not m["shown"] and m["gap"] != ON_SPLIT]
    tall = len(tiles) > TILES_A_ROW and any(len(t["series"]) >= 2 for t in tiles) and not ctx.on_variants and not multi and len(groups) < 2
    if len(tiles) > TILES_A_ROW and not lined and not tall and not multi and not ctx.on_variants:
        # the page's table under the tiles says each one's arithmetic in its row: said on the tiles too, it made them two rows and left no
        # room for the table (Maruti's five)
        tiles = [_tile(ctx, m, in_table=True) for m in tiled]
    word = family_word(fam, ctx.model.header.region)
    few = 0 < len(tiles) <= 2 and not lined and not multi and len(groups) < 2 and not ctx.on_variants
    blocks = [] if not tiles else [S.visual("kpi_tiles", "lens_tiles", f"Measures for {word}, latest period", {"tiles": tiles},
                       "Each tile is one of the industry's own measures: its latest value as the company disclosed it, the period it is "
                       "for and the family median where enough companies disclose it. A measure with no value says why: not found yet, "
                       "not found in what we have read (the company may still give it elsewhere) or not applicable.",
                       (history_note(shown) if shown and len(groups) < 2 and not ctx.on_variants else "").strip(),
                       min_h=1.6 if lined else TALL_H if tall or few else 2.3 if any(len(t["series"]) >= 2 for t in tiles) else 1.9,
                       # deep206deck: one or two tiles sit beside the page's table of every measure, never one tile across the page
                       span=FEW_SPAN if few else 12)]
    # rel247: the same measures drawn: a share as a hundred seats, any other as its figure with its periods beside it
    if blocks:
        cards = [card(ctx, m, t, lined) for m, t in zip(tiled, tiles)]
        blocks = DR.lead(DR.seats(ctx, "lens_seats", cards, 1.9 if lined or not (tall or few) else TALL_H), blocks,
                         note=blocks[0].excluded_note.replace(NOT_DRAWN, "; "))
    rest_table = None
    # depth210 (`tall`): over a second row of tiles that draw their last periods there is no room for the table (it went to a page of its own or was dropped, and the measures without a
    # figure with it): they are named in a line, as over the charts
    # R211: nor where the company's own pages (a lender's, an insurer's) draw them: those tables hold each one, and this page says which page has which
    if not multi and len(groups) < 2 and not tall and not (ctx.on_variants and len(tiles) > TILES_A_ROW):
        # cdeck2b: with no lines to draw, what each measure on the tiles is, in a table on the page (every measure, with its value or why
        # it has none, is in the appendix)
        def what(m):
            if how := arithmetic(ctx, m):           # depth210: a worked-out measure's row says what it was worked out from
                return how
            d = " ".join(str(m["definition"] or "").split())
            return text(_short(d, DEF_WORDS)) if d and not _digits(d) else None
        # R211: the measures with a figure, a row each: its latest, its period and what it is; the others are named in one line under it
        listed = shown[:PAGE_ROWS_WITH_TILES]
        rrows = [S.row(m["id"], {"m": _name_cell(m), "latest": cell(ctx, f"kpi:{m['id']}@{m['labels'][-1]}"),
                                 "period": text(period_words(m["labels"][-1])), "what": what(m) or text("–")})
                 for m in listed]
        if rrows:
            cols = [S.col("m", "Measure"), S.col("latest", "Latest"), S.col("period", "Period"), S.col("what", "What it is")]
            rest_table = S.table("lens_rest", f"Measures for {word}: each one's latest figure and meaning", cols, rrows,
                                 "Every measure of the family, with why any has no value, is in the appendix." if len(ms) > len(listed) or hidden
                                 else "", priority=2, span=12 - FEW_SPAN if few else 12)
            rest = [m for m in rest if m not in listed]
    if rest:
        spans = []
        for gap in LINE:
            ms_ = [m for m in rest if m["gap"] == gap]
            if not ms_:
                continue
            spans.append({"text": (" " if spans else "") + LINE[gap] + ": "})
            # int198: the measures with no value are one compact line, their names only (units and why are in the table of every
            # measure), so a family with many such measures (retail names eleven) never pushes the page's charts onto a second page
            # depth210: at most NAMES_MOST of them by name (a bank's thirteen took three lines and sent its charts to a second page)
            named = ms_ if len(ms_) <= NAMES_MOST + 1 else ms_[:NAMES_MOST]
            for i, m in enumerate(named):
                last = i == len(named) - 1 and len(named) == len(ms_)
                spans += ([{"text": " and " if last else ", "}] if i else []) + [{"text": m["name"], "name": m["id"]}]
            spans.append({"text": "." if len(named) == len(ms_) else " and others."})
        names_line = S.words("lens_missing", spans + [{"text": " Why each has no value is in the table of every measure."}], priority=2)
        if rest_table is None:
            blocks.append(names_line)
    if rest_table is not None:
        blocks.append(rest_table)
        if rest:
            blocks.append(names_line)
    if len(groups) < 2 and ctx.on_variants:
        # cdeck2b: a lender's or insurer's measures over time are on its own pages: which page draws which
        from . import lenders as LV
        vrows = []
        for pid, vms in LV.plan(ctx).items():
            names = []
            for i, vm in enumerate(vms):
                names += ([{"text": ", "}] if i else []) + [_name_cell(vm)]
            vrows.append(S.row(pid, {"page": text(LV.page_words(ctx, pid)[0]), "names": names}))
        if vrows:
            blocks.append(S.table("lens_pages", "Where each measure is drawn over time", [S.col("page", "Page"), S.col("names", "Measures")],
                                  vrows, "Each of these pages draws its measures period by period, with the family median.", priority=2))
    if len(groups) >= 2:
        blocks.append(S.visual("small_multiples", "lens_lines", "The measures over time", {"groups": groups, "shared": False,
                                                                                          "cols": min(len(groups), 4) if len(groups) <= 4 else 3},
                               "A small chart a measure, each on its own scale, a point a period as the company disclosed it"
                               + ("; the dashed line is the family median." if any(g.get("median") or g.get("median_line") for g in groups)
                                  else "."),
                               priority=2, min_h=1.9))

    # depth210: the arithmetic of the worked-out measures on the tiles and in the table is said there; of the others, in the appendix
    rows_on = {r["key"] for r in (rest_table.rows if rest_table is not None else [])}
    calc = [m for m in shown if m["id"] in rows_on or (m in tiled and _said_on_tile(ctx, m, lined))]
    if any(m not in calc and arithmetic(ctx, m) for m in tiled):
        at = next((b for b in blocks if b.id == "lens_missing"), None)
        if at is not None:
            at.rows[0]["spans"].append({"text": " " + WORKED_LINE})
        else:
            blocks.insert(1, S.words("lens_missing", [{"text": WORKED_LINE}], priority=2))
    if (t := worked_table(ctx, [m for m in shown if m not in calc], "lens_worked_more", appendix=True)) is not None:
        blocks.append(t)
    rows = []
    for m in ms:
        kid = m["id"]
        if m["shown"]:
            last = m["labels"][-1]
            got = {"latest": cell(ctx, f"kpi:{kid}@{last}"), "period": text(period_words(last)),
                   "median": cell(ctx, m["median_ref"]) if m["median"] else text("–")}
        else:
            got = {"latest": text(STATUS.get(m["gap"], NOT_DISCLOSED)), "period": text("–"), "median": text("–")}
        # one line a row where it can be (a table of every measure on as few appendix pages as it takes, each full): the definition cut
        # short, the reason in the gap's few words when the model's own would run long
        why = m["why"] if m["why"] and len(m["why"]) <= WHY_WORDS else SHORT.get(m["gap"] or "", "") if m["why"] else ""
        rows.append(S.row(kid, {"m": _name_cell(m), "what": text(_short(m["definition"], TABLE_DEF_WORDS) if m["definition"] and not _digits(m["definition"]) else "–"),
                                **got, "why": text(why[:1].upper() + why[1:] + "." if why else "–")}))
    lines = len(groups) >= 2 or len(ms) > TILES_MOST     # with the lines on the page, the full list is in the appendix (one page, never continued)
    on_page = {r["key"] for r in (rest_table.rows if rest_table is not None else [])}
    others = [r for r, m in zip(rows, ms) if m["shown"] and m not in tiled and m["id"] not in ctx.on_variants
              and m["id"] not in on_page][:OTHERS_ON_PAGE]
    if len(groups) < 2 and others:          # no lines to draw: the disclosed measures the tiles leave out are listed on the page
        blocks.append(S.table("lens_more", f"The other measures disclosed for {word}", [S.col("m", "Measure"), S.col("latest", "Latest"),
                              S.col("period", "Period"), S.col("median", "Family median")],
                              [S.row(r["key"], {k: r["cells"][k] for k in ("m", "latest", "period", "median")}) for r in others],
                              "Every measure, with what it is and why any has no value, is in the appendix.", priority=2))
    # cdeck2b: a line a measure (what each is, is on the page above: lens_rest and the tiles' own words), so the whole list sits on as few
    # appendix pages as it takes, each full
    tcols = [S.col("m", "Measure"), S.col("latest", "Latest")]
    tcols += [S.col("period", "Period")] if shown else []                      # cdeck2b: no column that no row fills
    tcols += [S.col("median", "Family median")] if any(m["median"] for m in ms) else []
    tcols += [S.col("why", "Why no value")] if hidden else []
    blocks.append(S.table("lens_table", f"Every measure for {word}", tcols, rows,
                          "As the company disclosed it in its results, presentations or regulatory filings; the family median is printed "
                          "only where enough companies of the family disclose the measure.", priority=3 if lines else 2, appendix=lines))
    return section("lens", "lens", "The industry's own measures", _headline(ctx, shown, {g["key"] for g in groups} if len(groups) >= 2 else set()),
                   blocks)


FEW_SPAN = 4                     # deep206deck: the columns one or two tiles take beside the table of every measure


def none_words(ms: list[dict]) -> str:
    """R211: why the page is not drawn, for the method page: the measures looked for, by name (no name with a digit: a digit is a figure)."""
    names = in_sentence([m["name"] for m in ms if not _digits(m["name"])][:NAMES_MOST])
    named = f" ({', '.join(names)})" if names else ""
    return f"none of the measures its industry reports{named} was found in the documents read so far"


# what a definition can lose and still be the definition: whose words it is, when it is read, an aside
_ASIDE = re.compile(r"(?<! or)(?:;[^;]*|:[^:]*|\s*\([^()]*\)|, (?:as|where|when) [^,]*(?:, \w+ \w+)?|,? (?:at the (?:quarter|period|year)'s end|in the (?:period|quarter|year))|"
                    r", (?:the last (?:four|twelve) \w+|the latest year|annualised|a year's rate))$")


def _short(t: str, n: int) -> str:
    """A definition without its asides, the last first, until it is within n characters. ov r1 ("Borrowings less cash and liquid investments at the
    period's", "... against the same", "Dividends paid and shares bought back over cash"): no more of it is cut, however long: the row takes a second line."""
    t = " ".join(str(t or "").split()).rstrip(".")
    while len(t) > n and (less := _ASIDE.sub("", t).rstrip(".,;:")) != t and " " in less:
        t = less
    return t


def _digits(t: str) -> bool:
    return any(ch.isdigit() for ch in str(t or ""))


_AFTER_NOUN = re.compile(r"\s+(?:of|on|in|to|per|a|over|under|being|sold|held|won|filed|pending|served|handled|distributed|reached)\b.*$", re.I)


def _was(name: str) -> str:
    """depth210: "was" or "were" for a measure's name by its own noun ("Units sold were", "Cost of funds was", "NII / assets was")."""
    n = _AFTER_NOUN.sub("", re.sub(r"\s*\(.*?\)", "", str(name or ""))).strip()
    return "were" if "/" not in n and re.search(r"[a-z]s$", n) and not n.endswith("ss") else "was"


_UNIT_SAID = {"MTPA": "million tonnes a year"}


def unit_around(unit: str, name: str = "") -> tuple[str, str]:
    """depth210 (the owner: "Crude throughput was 20.6" says no unit): the words a title prints before and after a measure's figure for a unit its
    format does not print: ("", " million tonnes"), ("₹", " a month"). None for one it does (%, x, crore), for a plain count, and for one the
    measure's own name says ("Units sold were 235,478")."""
    u = str(unit or "").strip()
    if not u or u in ("%", "x", "% chg", "₹ crore", "$ million", "count"):
        return "", ""
    if u[0] in "₹$":
        return u[0], u[1:] if u[1:2] in ("", " ") else " " + u[1:]
    word = _UNIT_SAID.get(u, u)
    return "", "" if re.search(rf"\b{re.escape(word)}\b", name, re.I) else " " + word


def in_period(label: str) -> str:
    """" in the quarter to Sep 2026", " in Sep 2026": a period inside a title's sentence."""
    t = mid(period_words(label))
    return " in " + ("the " if re.match(r"(?:quarter|half year|six months|nine months|year|months) to\b", t) else "") + t


def said(m: dict, ref: str, unit: bool = True) -> list:
    """A measure's figure in a title, with its unit's words around it (`unit` False: only what stands before it, where the unit was just said)."""
    a, b = unit_around(m["unit"], m["name"])
    return ([a] if a else []) + [H.Ref(ref)] + ([b] if b and unit else [])


def moved(ctx: Ctx, m: dict) -> bool:
    """R211: whether a measure's first and latest drawn figures print differently ("was 2.5%, from 2.5%" says nothing)."""
    a, b = (cell(ctx, f"kpi:{m['id']}@{m['labels'][i]}") for i in (0, -1))
    return a.get("text") != b.get("text")


def titled(m: dict, was: str, median: bool = False, first: str = "") -> list:
    """depth210: a measure's title in words: its latest figure and period, then the family median or its first drawn period's figure."""
    kid, last = m["id"], m["labels"][-1]
    out = [f"{m['name']} {was} ", *said(m, f"kpi:{kid}@{last}"), in_period(last)]
    if median:
        return [*out, ", against a family median of ", *said(m, m["median_ref"], False)]
    return [*out, ", from ", *said(m, f"kpi:{kid}@{first}", False), in_period(first)] if first else out


def _headline(ctx: Ctx, shown: list[dict], drawn: set | None = None) -> list[dict] | None:
    """The page's title: its lead measure's latest value against the family median, or from its first period when the page draws that
    measure's line (hist201, W7: never a period's figure the page does not draw), else its latest value."""
    m, sym = ctx.model, ctx.sym
    heads = [x for x in shown if x["id"] not in ctx.variant_heads] or shown       # cdeck2b: a lender page leads with the others
    for x in heads:
        kid, name = x["id"], x["name"]
        if _digits(name):
            continue
        ws = []
        if x["median"]:
            ws.append(titled(x, _was(name), median=True))
        if len(x["labels"]) >= LINE_MIN and kid in (drawn or set()) and moved(ctx, x):
            ws.append(titled(x, _was(name), first=x["labels"][0]))
        ws.append(titled(x, _was(name)))
        got = H.first(m, *ws)
        if got:
            return got
    return H.first(m, ["What ", H.Name(sym), " discloses of its industry's own measures"])
