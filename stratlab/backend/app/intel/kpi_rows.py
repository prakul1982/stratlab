"""depth210: a presentation's own table rows read by rule, before any AI is asked (Siemens' "Order Backlog 419.8 470.3 +12.0%" under "3M Sep 2025
3M Sep 2026", Reliance's "Throughput 20.8 20.6" under "Volume (in MMT) Q2 FY26 Q2 FY27": figures its deck called "not stored yet" while the
document states them in a plain table).

What is taken: a line that starts with a measure's own name and nothing else but words that change nothing ("Total", "Consolidated", a unit in
brackets), followed by its figures; the figure of the document's own quarter, told by the period headings above the row, the axis under it or
the row's own words. Every one then goes through the collector's own checks (kpi_collect.check_figure: the quote word for word, the column, the
unit written beside it, no plan or target, the plausible range), exactly as an AI's answer does; nothing here is kept on its own word.

One figure a measure (`_one`): a document states a row for the company and again for its parts (a segment's order inflow, a subsidiary's
deliveries). Rows said to be consolidated come first; then a size (an amount, tonnes, a count) is the largest stated for the period, as
sector_ops reads one; a share or a price the rows disagree on is left out. A size is left out too when another row of the same name could not be
read and holds a larger figure and not this one (`_hidden`: Bharti Airtel's quarterly report, whose company-wide capex sits in a row of eight
columns no rule can place and its mobile business's in a plain one: the part is never printed as the whole). No AI, no network, no state: the text comes from the caller."""
from __future__ import annotations

import re
from datetime import date

from . import kpi_collect as C

MAX_ROWS = 400                   # rows of one document tried, at most
LABEL_MOST = 90                  # characters of a row's own name, at most
NEAR = 600                       # characters above a row where its table's unit is looked for
SPAN_ORDER = ("quarter", "point", "half", "nine_months", "year")
SIZES = frozenset({"money", "mtonnes", "count", "million", "mw", "gwh", "msqft", "billion", "mmscmd", "usd_m"})

# the names of the measures kpi_catalog gives no words of its own (the sector_ops profile measures), and of "ebitda_q"
NAMES = {
    "orders_held": r"(?:unexecuted )?order ?(?:book|backlog)(?: position)?|orders? (?:in|on) hand|unexecuted orders?",
    "orders_won": r"new orders?|order (?:inflows?|intake|bookings?|wins?)|orders? (?:inflows?|received|booked|won)",
    "mw_installed": r"(?:installed|operational|operating) capacity|capacity (?:installed|in operation|operational)",
    "generation": r"(?:gross |power |net )?generation|units generated|power generated",
    "cuf": r"plant load factor|\bPLF\b|\bCUF\b|capacity utili[sz]ation factor",
    "headcount": r"head ?count|(?:number of )?employees|employee strength|total employees",
    "attrition": r"(?:voluntary |LTM )*attrition(?: rate)?",
    "presales": r"pre-?sales(?: value)?|sales bookings?|booking value",
    "collections": r"collections",
    "room_occ": r"(?:average )?occupancy(?: rate)?", "arr": r"average room rate|\bARR\b|\bADR\b", "revpar_in": r"RevPAR",
    "casa": r"(?:domestic )?\bCASA\b(?:\s*(?:ratio|share|%))*",
    "stores": r"^(?:number of |no\.? of |total |retail )*stores\b(?: count)?|store count",
    "tpv": r"\bGMV\b|\bTPV\b|(?:total |gross )?payment volume", "take_rate": r"take rate",
    "plf": r"(?:passenger )?load factor|\bPLF\b", "yield_km": r"(?:passenger )?yield", "ask": r"\bASKs?\b", "ebitda_q": r"(?:reported |operating )?EBITDA",
}
NOT_NAMES = {"collections": r"efficien"}
# words of a row's name that leave the measure what it is
_FILLER = re.compile(r"\b(?:total|the|of|for|in|at|as|on|and|end|closing|period|quarter|exit|company|group|consolidated|reported|overall|value|ratio|"
                     r"level|numbers?|nos|crores?|cr|billions?|bn|millions?|mn|mio|lakhs?|inr|rs|usd|us|mt|mnt|mmt|mtpa|tonnes?|tons?|per|month|months|day|bbl|"
                     r"barrel|x|times|days|gb|mw|gw|mus?|bus?|gwh|mmscmd|sq|ft|sqft|msf|percent|rate|units?)\b", re.I)
_LINE = re.compile(r"^[^\w(]*(?:\d{1,2}[a-z]?[.)]?\s+(?=[A-Za-z]{3}))?(?P<label>[A-Za-z][^\n]*?)\s*(?=(?:[₹`$(+\-−–:~>]\s*|\b(?:Rs|INR|USD)\.?\s*)*\d)", re.I)
# a figure and its unit alone on a line, as a tile prints one under (or over) its name: "₹ 1477 bn", "542.4 Mn", "38.2%"
_VALUE_LINE = re.compile(r"\s*(?:(?:₹|`|\$|~|>|<|Rs\.?|INR|USD)\s*)*\d[\d,]*(?:\.\d+)?\s*(?:%|\+|\*)?\s*(?:[A-Za-z/'’.]{1,8}\s*){0,3}\+?\s*$", re.I)
# a row that is its measure on another footing, or a sentence that goes on after its figure: left to the read
_OTHER = re.compile(r"\bexcl|\bex[- ]|\badjusted\b|\bnormali[sz]ed\b|pro ?-?forma|\bstandalone\b|\blast year\b|\bincl|;", re.I)
_BAD_LOANS = re.compile(r"\bG?N?NPAs?\b|stressed|delinquen", re.I)
# a figure alone after its name, with no table to say whose it is, is not taken for what a division has too, nor when only "about" is said
_PART_TOO = re.compile(r"share|growth|margin|occ|net_debt|plf|cuf|reali[sz]ation|capacity_util")
_ABOUT = re.compile(r"\d\s*(?:[A-Za-z%]+\s*)?\+|[~<>≈]|\b(?:over|above|nearly|about|around|almost|more than)\b", re.I)
PROSE_WORDS = 3                  # words after a row's last figure, at most
_AFTER_LAST = re.compile(r"^.*\d", re.S)
_BRACKET = re.compile(r"\([^()]*\)|\[[^\][]*\]")
_RUPEE = r"(?:₹|`|\brs\b\.?|\binr\b)"
_BIG = r"(?:lakh\s*(?:crores?|crs?\b)|crores?|\bcrs?\b\.?|billions?|\bbn\b|millions?|\bmn\b|\bmio\b)"
UNITS = {
    "money": rf"{_RUPEE}\s*(?:in\s+)?{_BIG}|(?:in\s+)?{_RUPEE}[^\n\d]{{0,6}}{_BIG}|\blakh\s*(?:crores?|crs?)\b|\bcrores?\b|\bcrs?\b",
    "mtonnes": r"million\s*(?:metric\s*)?(?:tonnes?|tons?|t)\b|\bmn\s*t\b|\bmnt\b|\bmmt\b|\bmtpa\b|\bmt\b|lakh\s*(?:tonnes?|t)\b",
    "mw": r"\b(?:GW|MW)\b", "gwh": r"\b(?:TWh|BUs?|billion units|GWh|MUs?|million units)\b", "gb": r"\bGBs?\b", "days": r"\bdays?\b", "years": r"\b(?:years?|yrs?)\b",
    "mmscmd": r"mmscmd|mmscm\s*/\s*d", "usd_rate": r"(?:\$|us\$|\busd\b)\s*(?:/|per)\s*(?:bbls?|barrel)", "usd_m": r"(?:us\s?\$|\$|\busd\b)\s*(?:in\s+)?(?:billions?|bn|millions?|mn)\b",
    "lakh": rf"{_RUPEE}\s*(?:in\s+)?(?:lakhs?|crores?|cr|millions?|mn)\b", "msqft": r"(?:million|mn|mio|lakh)\s*sq\.?\s*f(?:ee)?t\.?|\bmsf\b",
    "billion": r"\bbillions?\b|\bbn\b", "million": r"\bmillions?\b|\bmn\b|\bmio\b|\bmln\b|\blakhs?\b|\bcrores?\b|\b000['’]?s\b|\bbillions?\b|\bbn\b",
}


def names_of(it) -> tuple[str, str]:
    """(the words a row's name must be, the words it must not say) for one of the collector's measures; ("", "") for one with none."""
    from ..theme_engine.figures import kpi_catalog as K
    k = K.BY_KEY.get(it.key)
    if it.key in NAMES:
        return NAMES[it.key], NOT_NAMES.get(it.key, "")
    return (k.names or "", k.not_names or "") if k is not None else ("", "")


def measure_of(name: str, family: str) -> str:
    """The key of the family's profile measure (one of NAMES) a stated measure's name is, "" when it is none's (figures/sector_reads: a document
    read's "Order Book", stored under its name alone)."""
    return next((it.key for it in C.PROFILE_ITEMS.get(family, ()) if it.key in NAMES and is_name(name, *names_of(it))), "")


def is_name(label: str, names: str, not_names: str) -> bool:
    """Whether a row's name is the measure's: its words say it, and nothing is left but `_FILLER`'s and brackets of a unit or a period."""
    bare = " ".join(_BRACKET.sub(" ", label).split())
    if not names or _OTHER.search(label) or (not_names and re.search(not_names, label, re.I)):
        return False
    for t in (bare, label):
        m = re.search(names, t, re.I)
        if m is None or m.end() == m.start():
            continue
        rest = t[:m.start()] + " " + t[m.end():]
        for _d, _s, a, b in reversed(C.labels(rest)):
            rest = rest[:a] + " " + rest[b:]
        if not re.search(r"[A-Za-z]", _FILLER.sub(" ", rest)):
            return True
    return False


def unit_of(kind: str, line: str, above: str, below: str) -> str | None:
    """The unit written for a row: in its own words, else the nearest above it, else under it; None when none of the measure's kind is."""
    if kind == "pct":
        return "%" if "%" in line or re.search(r"per ?cent", line, re.I) else None
    if kind == "rate":
        return None if re.search(r"\$|\busd\b", line, re.I) else "₹" if re.search(_RUPEE, line + " " + above[-300:], re.I) else None
    if kind == "count":
        m = re.search(r"\b(?:lakhs?|millions?|mn|crores?)\b|\b000['’]?s\b", line, re.I)
        return m.group(0) if m else ""
    if kind == "x":
        return "x" if re.search(r"\d\s*(?:x|×)(?![a-z])|\btimes\b", line, re.I) else None
    rx = UNITS.get(kind)
    if rx is None:
        return None
    hit = re.search(rx, line, re.I)
    if hit is None and kind in ("million", "billion"):
        # people and transactions: the scale of the row, or of a heading that is not one of money
        got = [m for m in re.finditer(rx, above[-250:], re.I) if not re.search(_RUPEE + r"[^\n]{0,8}$", above[-250:][:m.start()], re.I)]
        return got[-1].group(0) if got else None
    if hit is None:
        got = list(re.finditer(rx, above, re.I))
        hit = got[-1] if got else re.search(rx, below, re.I)
    return " ".join(hit.group(0).split()) if hit else None


def _tokens(line: str, pct: bool) -> list[str]:
    """The row's figures as they are to be read: with the sign or the bracket each is written in."""
    out, at = [], 0
    for shown, _v in C.numbers(line, pct):
        i = line.find(shown, at)
        if i < 0:
            continue
        neg = re.search(r"(?:[-−–]|\()\s*(?:₹|`|Rs\.?)?\s*$", line[:i]) and not re.search(r"\w\s*[-−–]\s*$", line[:i])
        out.append(("-" if neg else "") + shown.lstrip("+-"))
        at = i + len(shown)
    return out


def _dated(line: str, above: str, own: date) -> bool:
    """Whether a share standing alone is dated the document's own quarter by its line or the title right above it ("Share of Domestic Deposits as on
    Sep 26" over "CASA: 38.32%"), and is no change in points."""
    if re.search(r"\bbps\b|basis points", line, re.I):
        return False
    # "as on Sep 26": a month and a two-figure year, which the headings' reader leaves alone (it may be a day)
    spoken = re.search(rf"\b{own:%b}[a-z]*\.?\s*['’-]?\s*{own:%y}\b", f"{above}\n{line}", re.I)
    return bool(spoken) or any((d.year, d.month) == (own.year, own.month) for d, *_ in C.labels(f"{above}\n{line}"))


def _change(line: str, before: str) -> str | None:
    """A row's change on the year: its one percentage, under a heading row whose one change column is on the year ("YoY"); else None."""
    pct, head = _tokens(line, True), next((x for x in reversed(before.split("\n")) if len(C.labels(x)) >= 2), "")
    if len(pct) != 1 or len(re.findall(r"y-?\s?o-?\s?y", head, re.I)) != 1 or re.search(r"q-?\s?o-?\s?q|bps|chg|change|growth", re.sub(r"\([^)]*\)", "", head), re.I):
        return None
    return f"{pct[0]}% YoY"


def _periods(line: str, before: str, after: str, n: int, own: date) -> list[tuple[date, str]]:
    """The periods a row's figures are of, those ending the document's own quarter, a quarter first."""
    said = [(d, s) for d, s, _, _ in C.labels(line)]
    heads = said or C.axis(after, n) or C.heading(before)
    got = [h for h in dict.fromkeys(heads) if (h[0].year, h[0].month) == (own.year, own.month)]
    if not heads and n == 1:
        got = [(own, "point")]
    return sorted(got, key=lambda h: SPAN_ORDER.index(h[1]))


def _tile(lines: list[str], i: int) -> bool:
    """Whether line `i` is a tile's name with its figure alone on the next line. Not when a figure stands alone on the line before it too:
    whether such a page writes a name over its figure or under it can't be told."""
    if i + 1 >= len(lines) or re.search(r"\d", lines[i]) or not re.search(r"[A-Za-z]{3}", lines[i]) or not _VALUE_LINE.fullmatch(lines[i + 1]):
        return False
    after = next((x for x in lines[i + 2:i + 5] if x.strip()), "")
    if not re.search(r"[A-Za-z]", after) and re.search(r"\d", after):                  # a chart's run of figures, not a tile
        return False
    prev = next((x for x in reversed(lines[max(0, i - 3):i]) if x.strip()), "")
    return not _VALUE_LINE.fullmatch(prev) or bool(re.search(r"yoy|qoq|growth", prev, re.I))


def _hidden(it, best: dict, kept: dict, unread: list[tuple[list[float], str | None]]) -> bool:
    """Whether a row of the measure that could not be read may be the whole this figure is a part of: it holds a larger figure, not this one."""
    raw = abs(C.written(best["value"])[1])
    for vals, unit in unread:
        in_unit = [v for v in (C.in_unit(it.kind, x, unit, unit)[0] for x in vals) if v is not None] if unit else []
        nums, own = (in_unit, abs(kept["v"])) if in_unit else (vals, raw)
        if any(x > own * 1.01 for x in nums) and not any(abs(x - own) <= 0.005 * own for x in nums):
            return True
    return False


def _one(it, got: list[tuple[dict, dict]], unread: list) -> dict | None:
    """The one figure of the rows kept for a measure (see the module's note), as asked of the collector's checks; None when they disagree."""
    best = min(SPAN_ORDER.index(k["span"]) for _f, k in got)
    got = [x for x in got if SPAN_ORDER.index(x[1]["span"]) == best]
    group = [x for x in got if x[1].get("basis") == "consolidated"]
    got = group or got
    if it.kind not in SIZES:
        return got[0][0] if len({x[1]["v"] for x in got}) == 1 else None
    if len({x[1]["v"] for x in got}) > 1 and any(x[1]["v"] <= 0 for x in got):
        return None
    f, kept = max(got, key=lambda x: x[1]["v"])
    return None if _hidden(it, f, kept, unread) else f


def figures(text: str, its, filed: date, packed=None) -> list[dict]:
    """The document's own rows of the measures `its`, in the shape an AI's answer has ({"key", "value", "unit", "period", "quote"}), one a
    measure, each one kept by check_figure. Never raises for a line it can't read."""
    own = C.own_period(filed)
    if own is None or not text:
        return []
    packed = packed or C.compact(text)
    named = [(it, *names_of(it)) for it in its if not it.plan]
    found: dict[str, list] = {}
    unread: dict[str, list] = {}                          # rows with the measure's name that no rule could place
    tried, at = 0, 0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        start, at = at, at + len(line) + 1
        m = _LINE.match(line)
        label, tile = m.group("label") if m else "", m is None and _tile(lines, i)
        if tile:
            label, line = line, line + "\n" + lines[i + 1]
        if not label or len(label) > LABEL_MOST or tried >= MAX_ROWS or len(re.findall(r"[A-Za-z]{2,}", _AFTER_LAST.sub("", line))) > PROSE_WORDS:
            continue
        for it, names, nots in named:
            if not is_name(label, names, nots) or (_BAD_LOANS.search(label) and "npa" not in it.key):
                continue
            tried += 1
            end = start + len(line)
            above, below = text[max(0, start - NEAR):start], text[end:end + C.AFTER]
            if tile and it.kind != "count" and not re.search(r"[A-Za-z%]", lines[i + 1]):
                continue                             # its unit is not written with it
            toks = _tokens(line, it.kind == "pct")
            alone = len(toks) == 1 and (it.kind == "pct" or not C.numbers(line, True))
            # a figure alone carries its unit itself: the page's other tables' unit is not its own (L&T's "Order Inflow 34", a chart's label)
            if alone and it.kind in ("pct", "rate", "x") and not _dated(line, lines[i - 1] if i else "", own):
                continue                             # a share in a sentence of its own: whose it is, only its page says (SBI's rural banks' margin)
            unit = unit_of(it.kind, re.sub(r"\d[\d,.]*", " ", line) if alone and it.kind != "x" else line, "" if alone else above, "" if alone else below)
            if unit is None or not toks or (alone and (_PART_TOO.search(it.key) or _ABOUT.search(line))):
                if len(toks) > 1:
                    unread.setdefault(it.key, []).append(([abs(C.written(t)[1]) for t in toks], unit))
                continue
            quote = " ".join(line.split())
            change = _change(line, text[max(0, start - C.WINDOW):start]) if it.change and it.kind != "pct" else None
            for per in _periods(line, text[max(0, start - C.WINDOW):start], text[end:end + C.AFTER], len(toks), own):
                hits = []
                for t in dict.fromkeys(toks):
                    f = {"key": it.key, "value": t, "unit": unit, "period": C.canonical(*per), "quote": quote, "change": change}
                    kept, _why = C.check_figure(it, f, text, packed, filed)
                    if kept is not None:
                        hits.append((f, kept))
                if len(hits) == 1:
                    found.setdefault(it.key, []).append(hits[0])
                    break
            else:
                unread.setdefault(it.key, []).append(([abs(C.written(t)[1]) for t in toks], unit))
    by = {it.key: it for it in its}
    return [f for k, got in found.items() if (f := _one(by[k], got, unread.get(k, []))) is not None]
