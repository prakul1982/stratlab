"""R211: a US company's industry measures out of its own earnings release (the exhibits 99 of its 8-K, item 2.02): the airline's revenue and cost
a seat mile, the insurer's combined ratio, the landlord's occupancy, the utility's customers. No US company's measures were ever read before: the
document collector (kpi_collect) reads Indian presentations, in rupees and Indian fiscal quarters.

What is read, in order of trust, for the measures the company's US lens asks (theme_engine/lens/us.json, `read`):
1. the release's own tables, by rule (us_tables: the HTML's grid, so a figure's period is its column's): a row that is the measure by name, or a
   column headed by it in the row of the whole company;
2. a sentence that states it for the quarter ("UnitedHealth Group's medical cost ratio was 88.4% for the third quarter 2026"), by rule;
3. only then, for the family's core measures neither gave, one AI read of the passages about them, on a click's own turn, counted and capped with
   the collector's (kpi_collect: CLICKS_MOST a day, the month's AI cap): each figure's quote must stand in the release word for word, hold the
   number and name the measure, and its sentence must not speak of another period or a plan.

A figure is kept only for the release's own quarter (or, a level, its last day), in the measure's unit, within its plausible range (F7), with the row
or sentence it stands in, the document's link and the day it was filed. Where a release states a ratio twice with different values (a segment's
beside the company's), the first table of the whole company wins; a measure marked `strict` is then left out instead. A row's other quarters are its
history.

Kept once a company in the settings store (KEY), in the shape of the collector's record, so the same readers take it (company_engine/figures/sector:
collected_pairs, collector_notes); read again when a newer release is filed. Bounded: at most DOCS exhibits of DOC_BYTES each, one company at a time
in the memory guard's turn, through the SEC client's own rate limit. Never raises into a page."""
from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone

from . import us_tables as T

KEY = "usrelease:v1:"
READER = 1                       # how a release is read: a record an earlier reader made is read again
DOC_BYTES = 6_000_000
DOCS = 3
DOC_DAYS = 200                   # a release filed this recently is the company's latest
SEASON_DAYS = 75                 # ... and one filed this soon after its quarter's end is the results' own
CHECK_HOURS = 20                 # the SEC's list of a company's filings looked at for a newer release at most this often
MAX_CHARS = 200_000              # the text sentences are read from, at most
SERIES_MOST = 12
QUOTE = 300
RETRY_HOURS = 24
AI_TRIES = 2
WINDOW = 260                     # characters around a sentence's figure looked through for another period's words

_WIDE = re.compile(r"consolidated|total company|worldwide|system-?wide|financial highlights|key (?:business|financial|operating|performance)|operating (?:statistics|highlights|data|metrics|results)"
                   r"|selected|summary|statistical|companywide|enterprise|firm-?wide", re.I)
_PART = re.compile(r"\bsegments?\b(?! (?:information|results|data))|by segment|\bdivision\b|\bsubsidiar\w+ only\b", re.I)
_PLACE = re.compile(r"\bU\.\s?S\.|\bunited states\b|\binternational\b|\bdomestic\b|\bamericas?\b|\beurope\b|\basia\b|\bcanada\b|\bEMEA\b", re.I)
_WHOLE = re.compile(r"\btotal\b|consolidated|\bcompany\b(?!-owned)|as reported", re.I)
_PLAN = re.compile(r"\b(?:guidance|outlook|expects?|expected|anticipat\w+|forecast\w*|target\w*|projected|estimates? of|will be|long-term|range of|at least|goal)\b", re.I)
_OTHER_PERIOD = re.compile(r"\b(?:full[- ]year|for the year|fiscal year|(?:twelve|nine|six)[- ]months?|nine-month|first (?:nine|six) months|year[- ]to[- ]date|YTD|first half|annual)\b", re.I)
_BEFORE_WORDS = re.compile(r"\b(?:compared (?:to|with)|versus|vs\.?|from|against|up from|down from|prior[- ]year)\b", re.I)
_DOWN = re.compile(r"\b(?:decreas\w+|declin\w+|down|fell|lower|reduc\w+|contract\w+|negative)\b", re.I)
_SCALE = ((r"\bin thousands|\(\s*thousands|thousands of|\b000s\b|\(000['’]?s?\)|[‘'’]000\b|\(thousands\)|\$000|thousands\)", 1e3),
          (r"\bin billions|billions of|\(\s*\$?\s*billions?|\(bill?ions\)|\$ ?billions|\$B\b", 1e9),
          (r"\bin millions|millions of|\(\s*\$?\s*millions?|\$ ?millions|\bdollars in millions|\(millions\)|\bMM\b|\$M\b|millions[,)]", 1e6))
_SCALES = tuple((re.compile(rx, re.I), k) for rx, k in _SCALE)
_FOOT = re.compile(r"\s*\((?:\d{1,2}|[a-z])\)(?:\s*,?\s*\((?:\d{1,2}|[a-z])\))*|[*†‡¹²³⁰⁴-⁹]+")

_wire: dict = {"sec": None, "ask": None}


def setup(sec=None, ask=None) -> None:
    """Where the SEC client comes from (main.py's, a callable giving it) and, in a test, the AI."""
    _wire.update(sec=sec, ask=ask)


def measures_of(family: str) -> dict[str, dict]:
    """{key: the measure's data} the family asks an earnings release for, its core ones first."""
    from ..theme_engine.lens import library
    d = library.us_data()
    fam = d["families"].get(family) or {}
    return {k: d["measures"][k] for k in [*fam.get("core", []), *fam.get("more", [])] if d["measures"][k].get("read")}


# ---------- one figure in its measure's unit ----------
def label_of(text: str) -> str:
    """A row's name as it is matched: its footnote marks, quotation marks and closing points left out."""
    t = str(text or "").replace("’", "'").replace("\u00a0", " ")
    t = re.sub(r"[“”\"®™]", "", t)
    t = _FOOT.sub("", t)
    t = re.sub(r"(?<=[a-z)%])\d{1,2}(?:,\d)*$", "", t.strip())
    return " ".join(t.split()).strip(" .:-–")


def _scale(*texts) -> float | None:
    """The scale said nearest: in the row's own words, else its section's, else the table's title."""
    for t in texts:
        got = {k for rx, k in _SCALES if rx.search(t or "")}
        if len(got) == 1:
            return got.pop()
        near = {k for rx, k in _SCALES if rx.search((t or "")[-400:])}
        if len(near) == 1:                         # the text before a table runs on from the page before it: the words nearest the table
            return near.pop()
        if got:                                    # "in millions, except shares in thousands": the first said is the amounts'
            return min(((rx.search(t).start(), k) for rx, k in _SCALES if rx.search(t)))[1]
    return None


def in_unit(kind: str, f: "T.Fig", r: "T.Row") -> float | None:
    """The figure in its measure's stored unit, or None when it is not said to be of that kind."""
    v, u, near = f.v, f.unit, f"{r.label} {f.head}"
    if kind == "pct":
        return v if u in ("%", "") and not re.search(r"\$|cents|\bbps\b|basis points", near, re.I) else None
    if u in ("%", "pt"):
        return None
    if kind in ("usd_m", "usd_abs"):
        k = _scale(r.label, r.section, r.title)
        v = abs(v) if kind == "usd_abs" else v
        return v * k / 1e6 if k is not None and u != "¢" and u != "x" else None
    if kind == "usd":
        return v if u in ("$", "") else None
    if kind == "usd_scaled":
        k = _scale(r.label, r.section, r.title) if v < 20_000 else 1.0
        return v * (k or 1.0) if u in ("$", "") else None
    if kind == "cents":
        if u == "¢" or re.search(r"cents|¢", near + r.title, re.I) and v >= 1:
            return v
        return v * 100 if 0 < v < 1 else v if u == "" and re.search(r"cents|¢", r.title, re.I) else None
    if u == "$":
        return None
    if kind == "x":
        return v if u in ("x", "") else None
    if kind == "days":
        return v
    if kind == "ktons_title":
        return v * (_scale(r.label, r.section, r.title) or 1.0) / 1e3
    if kind in ("count", "million", "thousand", "billion", "billion_scaled", "ktons", "twh", "thousand_raw"):
        k = _scale(r.label, r.section) or (_scale(r.title) if kind not in ("count", "thousand_raw") or not re.search(r"except|dollars|\$", r.title, re.I) and kind == "count" else None) or 1.0
        if kind == "count":
            return v * k
        if kind == "million":
            return v * k / 1e6 if v * k >= 1e4 else (v if k == 1.0 and re.search(r"million", near, re.I) else None)
        if kind == "thousand":
            return v * k / 1e3 if k != 1.0 or v >= 5000 else v
        if kind == "thousand_raw":
            return v * k / 1e3 if v * k >= 1000 else None
        if kind in ("billion", "billion_scaled"):
            return v * k / 1e9 if v * k >= 1e6 else (v if re.search(r"billion", f"{near} {r.section}", re.I) else None)
        if kind == "ktons":                        # "(Dollars in millions; tons in thousands)": the tons' own words
            said = re.search(r"\b(?:tons?|shipments)\b[^;.\n]{0,25}\b(thousands|millions)\b|\b(thousands|millions) of (?:\w+ )?tons", f"{near}\n{r.section}\n{r.title}", re.I)
            k = {"thousands": 1e3, "millions": 1e6}[(said.group(1) or said.group(2)).lower()] if said else 1.0
            return v * k / 1e3 if v * k >= 1000 else None
        if kind == "twh":
            t = f"{near} {r.section} {r.title}"
            for rx, m in ((r"\bTWh|billion k(?:Wh|ilowatt)|kWh[^\n]{0,20}billion|billions of kWh", 1.0), (r"\bGWh|gigawatt|millions? (?:of )?k(?:Wh|ilowatt)|kWh[^\n]{0,20}million", 1e-3),
                          (r"thousands? of MWh|MWh[^\n]{0,20}thousand", 1e-3), (r"\bMWh|megawatt", 1e-6)):
                if re.search(rx, t, re.I):
                    return v * m
            return None
    if kind in ("kboed", "kbd"):
        t = f"{near} {r.quote} {r.section} {r.title}"
        if re.search(r"\bMBO?EP?D\b|\bMBoe?/d|\bkoebd\b|\bkbd\b|\bMBPD\b|\bMBD\b|\bmbpd\b|thousand(?:s)?(?: of)? (?:net )?(?:oil[- ]equivalent |crude )?(?:barrels|boe|bbls?)", t, re.I):
            return v
        return v * 1000 if v < 30 and re.search(r"\bMMBO?E/?D|million (?:oil[- ]equivalent |net )*(?:barrels|boe)", t, re.I) else None
    if kind == "bcfd":
        if re.search(r"\bBcf|MMdth|\bTBtu", near, re.I):
            return v
        return v / 1000 if re.search(r"\bMMcf|\bBBtu|MMBtu", near, re.I) else None
    return None


# ---------- the tables ----------
def _accepts(per: str, col: "T.Col | None", c: "T.Ctx") -> bool:
    if col is None or col.end is None:
        return False
    return col.kind in {"quarter": ("quarter",), "point": ("point", "quarter"), "ttm": ("quarter", "point", "year"), "year": ("year",)}.get(per, ("quarter",))


def _hits(r: "T.Row", m: dict, c: "T.Ctx") -> tuple[list["T.Fig"], bool, dict] | None:
    """(the row's figures that are the measure, whether they are of a column that names no period, the pattern) for the first of its patterns the row
    is; None."""
    label = label_of(r.label)
    for a in m["read"].get("at") or []:
        if not re.search(a.get("row", ""), label, re.I) or (a.get("sect") and not any(re.search(a["sect"], x, re.I) for x in {r.section, r.section.split(" / ")[-1]})):
            continue
        if a.get("top") and not re.search(a["top"], f"{r.section} {r.over}", re.I):
            continue
        figs = [f for f in r.figs if not a.get("head") or re.search(a["head"], label_of(f.head), re.I)]
        dated = [f for f in figs if _accepts(m["period"], f.col, c)]
        if m["period"] == "point":                    # a level: never what was added in the quarter beside it, nor its average when the day's own is there
            dated = [f for f in dated if not re.search(r"\bnet (?:add|loss|gain)|\badditions\b", f.head, re.I)]
            dated = [f for f in dated if f.col.kind == "point"] or dated
        if any(f.col.end == c.own for f in dated):
            return dated, False, a
        if a.get("col") and (r.table is not None and r.table.end == c.own and r.table.kind in ("quarter", "point") or r.table is None and _unsaid(r)):
            loose = [f for f in figs if (f.col is None or f.col.kind == "change" and a["col"] != "level")
                     and not re.search(r"year[- ]to[- ]date|\bYTD\b|nine months|six months|\bvs\.?\b", f.head, re.I)]
            if loose:
                return loose, True, a
    return None


def _unsaid(r: "T.Row") -> bool:
    """Whether a table that names no period anywhere is the quarter's by the words right before it (Coca-Cola's "Revenues and Volume")."""
    before = r.title.split("\n" + r.over)[0][-420:] if r.over else r.title[-420:]
    return all(f.col is None or f.col.kind == "change" for f in r.figs) and bool(re.search(r"\bquarter\b", before, re.I)) and not _OTHER_PERIOD.search(before)


def _part_of(r: "T.Row", m: dict) -> bool:
    """Whether the section a row stands in is about a part of the company ("Aerospace Book-to-Bill"): it says the measure's words and a name more."""
    words = m["read"].get("words")
    if _PLACE.search(r.over):                      # "U.S. Upstream" over the columns
        return True
    here = r.section.split(" / ")[-1]
    if not words or not here or not re.search(words, here, re.I):
        return False
    return bool(re.search(r"[A-Za-z]{3,}", _PLAIN.sub(" ", re.sub(words, " ", label_of(here), flags=re.I))))


_PLAIN = re.compile(r"\b(?:total|consolidated|company|ratios?|the|and|of|for|in|per|by|average|net|gross|quarter\w*|period|ended?|months?|three|statistics|data|summary|operating|key|metrics|information|detail|"
                    r"rate|january|february|march|april|may|june|july|august|september|october|november|december|dollars|millions|thousands|billions|customers?|sales|volumes?|prices?|number|gigawatt|megawatt|kilowatt|hours?|[gmk]wh|total retail)\b", re.I)


def _one(figs: list["T.Fig"]) -> "T.Fig | None":
    """The one of a period's figures in a row that is the whole company's: the only one, else the one headed as the total; None when it can't be told."""
    if len({f.v for f in figs}) > 1:                    # beside it, the same at last year's exchange rates
        figs = [f for f in figs if not re.search(r"constant currency", f.head, re.I)] or figs
    if len({f.v for f in figs}) == 1:
        return figs[0]
    whole = [f for f in figs if _WHOLE.search(f.head)]
    return whole[0] if whole and len({f.v for f in whole}) == 1 else None


def from_tables(docs: list[tuple[str, str]], ms: dict[str, dict], c: "T.Ctx") -> dict[str, list[dict]]:
    """{measure: its points, the release's own quarter last} read off the release's tables. `docs`: [(link, html)], the release first."""
    found: dict[str, list[tuple]] = {}
    n = 0
    for link, html in docs:
        for t in T.parse(html):
            n += 1
            for r in T.rows(t, c):
                if not r.figs or len(r.label) > 160:
                    continue
                for key, m in ms.items():
                    if not m["read"].get("at"):
                        continue
                    got = _hits(r, m, c)
                    if got is None:
                        continue
                    figs, loose, how = got
                    kind, (lo, hi) = m["read"]["kind"], m["range"]
                    own = _one([f for f in figs if loose or f.col.end == c.own])
                    if own is None:
                        continue
                    v = in_unit(kind, own, r)
                    if v is None or not lo <= v <= hi:
                        continue
                    span = "point" if m["period"] == "point" else "quarter"
                    pts = [(c.own, v, own)]
                    if not loose:
                        for e in sorted({f.col.end for f in figs if f.col.end < c.own}):
                            f = _one([f for f in figs if f.col.end == e and f.col.kind == own.col.kind and (not own.head or bool(_WHOLE.search(f.head)) == bool(_WHOLE.search(own.head)))])
                            w = in_unit(kind, f, r) if f is not None else None
                            if w is not None and lo <= w <= hi:
                                pts.append((e, w, f))
                    title = f"{' '.join(r.title.split()[-60:])} {r.section}"
                    rank = (0 if not how.get("sect") and _part_of(r, m) or _PART.search(title) and not _WIDE.search(title) else 1, 1 if _WIDE.search(title) else 0)
                    found.setdefault(key, []).append((rank, n, round(v, 6), pts, span, r, link))
    out = {}
    for key, hits in found.items():
        m = ms[key]
        size = m["read"]["kind"] not in ("pct", "usd", "cents", "x", "days")
        best = max(h[0] for h in hits)
        top = [h for h in hits if (h[0][0] == best[0] if size else h[0] == best)]
        vals = {h[2] for h in top}
        if m["read"].get("strict") and (len({h[2] for h in hits}) > 1 and not best[1] or len(vals) > 1 or not best[0]):
            continue
        if len(vals) > 1 and not best[0]:
            continue                                      # only parts of the company, and they differ
        if len(vals) > 1 and size:
            hit = max(top, key=lambda h: (abs(h[2]), -h[1]))                 # a size: the whole is the largest, and no less than the rest together
            rest = sum(abs(v) for v in vals) - abs(hit[2])
            if abs(hit[2]) < 0.9 * rest and not hit[0][1] and hit[1] != min(h[1] for h in top):
                continue
        else:
            hit = min(top, key=lambda h: h[1])
        _rank, _n, _v, pts, span, r, link = hit
        out[key] = [{"end": e.isoformat(), "v": round(w, 4), "span": span, "stated": f"{f.shown}{f.unit if f.unit in ('%', '¢', 'x') and f.unit not in f.shown else ''}",
                     "quote": r.quote[:QUOTE], "url": link} for e, w, f in sorted(pts, key=lambda p: p[0])][-SERIES_MOST:]
    return out


# ---------- the sentences ----------
_NUM = r"(?P<v>\$?\s?\d{1,3}(?:,\d{3})+(?:\.\d+)?|\$?\s?\d+(?:\.\d+)?)\s?(?P<u>%|percent\b|cents\b|¢|billion\b|million\b|thousand\b|x\b|times\b|days\b|basis points)?"
_QUARTERS = {1: r"first[- ]quarter|\bQ1\b|\b1Q", 2: r"second[- ]quarter|\bQ2\b|\b2Q", 3: r"third[- ]quarter|\bQ3\b|\b3Q", 4: r"fourth[- ]quarter|\bQ4\b|\b4Q"}


def _sentence(text: str, a: int, b: int) -> str:
    """The sentence (or the line of a list) a place in the text is in."""
    start = max((m.end() for m in re.finditer(r"[.!?]\s+(?=[A-Z“\"•])|\n|•", text[max(0, a - 500):a])), default=0) + max(0, a - 500)
    m = re.search(r"[.!?](?=\s+[A-Z“\"•]|\s*$)|\n|•", text[b:b + 400])
    return text[start:b + (m.start() if m else 200)]


def said_of_quarter(sentence: str, before: str, c: "T.Ctx") -> bool:
    """Whether a sentence speaks of the release's own quarter: it (or, when it names no period, the words right before it) names the quarter, and it
    names no longer period and no plan."""
    if _PLAN.search(sentence) or _OTHER_PERIOD.search(sentence):
        return False
    rx = re.compile(rf"{_QUARTERS[c.q]}|\bquarter\b|three months ended", re.I)
    if rx.search(sentence):
        others = "|".join(v for k, v in _QUARTERS.items() if k != c.q)
        return bool(re.search(_QUARTERS[c.q], sentence, re.I)) or not re.search(others, sentence, re.I)
    return bool(rx.search(before[-WINDOW:])) and not _OTHER_PERIOD.search(before[-WINDOW:])


def _value(kind: str, raw: str, unit: str) -> float | None:
    u, v = (unit or "").lower(), float(re.sub(r"[^\d.]", "", raw))
    k = {"billion": 1e9, "million": 1e6, "thousand": 1e3}.get(u, 1.0)
    if kind == "pct":
        return v if u in ("%", "percent") else None
    if u in ("%", "percent", "basis points"):
        return None
    if kind in ("usd_m", "usd_abs"):
        return v * k / 1e6 if "$" in raw and k > 1 else None
    if kind in ("usd", "usd_scaled"):
        return v * k if "$" in raw else None
    if kind == "cents":
        return v if u in ("cents", "¢") else None
    if kind == "million":
        return v * k / 1e6 if v * k >= 1e4 else None
    if kind == "thousand":
        return v * k / 1e3 if v * k >= 1000 else None
    if kind == "count":
        return v * k
    if kind == "x":
        return v if u in ("x", "times") else None
    if kind == "days":
        return v if u == "days" or v > 5 else None
    if kind in ("kboed", "kbd"):
        return v * k / 1e3 if v * k >= 1000 else None
    if kind == "bcfd":
        return None
    return v * k / 1e9 if kind in ("billion", "billion_scaled") and k > 1 else None


_LINK = re.compile(r"\b(?:was|were|is|of|at|to|totall?ed|reached|by|increas\w+|decreas\w+|declin\w+|grew|rose|fell|improv\w+|up|down|stood|approximately|exceeded|record|represent\w*|accounted)\b|[+:]\s*$", re.I)
_COMPANY = re.compile(r"\b(?:global|consolidated|total company|company-?wide|worldwide|enterprise|system-?wide|the company's)\b", re.I)


def _led(text: str, led: str, m: dict, c: "T.Ctx") -> list[tuple]:
    """[(whole, value, sentence)] of sentences whose figure stands before the measure's name ("driven by a 53% increase in volume"; "served 48.3 million
    people"): `led` names it v, its unit u and its direction w. A growth is taken only from a sentence about the whole company's revenue."""
    out = []
    kind, (lo, hi) = m["read"]["kind"], m["range"]
    for hit in re.finditer(led, text, re.I):
        g = hit.groupdict()
        sentence = _sentence(text, hit.start(), hit.end())
        lead = sentence[:max(0, sentence.find(hit.group(0)))]
        if len(sentence) > 700 or not said_of_quarter(sentence, text[max(0, hit.start() - WINDOW):hit.start()], c):
            continue
        whole = bool(_COMPANY.search(lead))
        if m["unit"] == "% chg" and (not whole or _PLACE.search(lead)):
            continue
        v = _value(kind, g["v"], g.get("u") or "")
        if v is None:
            continue
        v = -v if g.get("w") and _DOWN.search(g["w"]) else v
        if lo <= v <= hi:
            out.append((whole, round(v, 4), " ".join(sentence.split())))
    return out


def from_words(text: str, ms: dict[str, dict], c: "T.Ctx", link: str) -> dict[str, list[dict]]:
    """{measure: [its point]} a sentence of the release states for its own quarter (`say`: the words it is stated in, its figure the first of its kind
    after them, before any word of comparison)."""
    out = {}
    for key, m in ms.items():
        say, led = m["read"].get("say"), m["read"].get("led")
        kind, (lo, hi) = m["read"]["kind"], m["range"]
        got: list[tuple[float, str]] = [*_led(text, led, m, c)] if led else []
        for hit in [] if not say else re.finditer(rf"(?:{say})(?P<mid>[^.;:$%•\n]{{0,70}}?(?:\d+ basis points to )?)\s*{_NUM}", text, re.I):
            sentence = _sentence(text, hit.start(), hit.end())
            mid = hit.group("mid")
            if not said_of_quarter(sentence, text[max(0, hit.start() - WINDOW):hit.start()], c) or _BEFORE_WORDS.search(re.sub(r"\bfrom\b.*?\bto\b", "", mid)) \
                    or re.search(r"\bex\b\.?|\bexcluding\b|\bconstant currency\b", mid, re.I) and "currency" not in say:
                continue
            lead = sentence[:max(0, sentence.find(hit.group(0)))][-80:]
            if re.search(r"\b(?:segment|excluding|except)\b", lead, re.I) or not _COMPANY.search(hit.group(0)) and (_PLACE.search(lead) or re.search(r"\bIn [A-Z]\w+,?\s", lead)):
                continue
            if len(sentence) > 700 or not (_LINK.search(hit.group(0)[:hit.start("v") - hit.start()]) or "(?=" in say):
                continue                               # a figure beside a name with no word between them: a chart's label, a run of tiles
            v = _value(kind, hit.group("v"), hit.group("u"))
            if v is None:
                continue
            if m["unit"] == "% chg" and _DOWN.search(mid):
                v = -v
            if lo <= v <= hi:
                got.append((bool(_COMPANY.search(hit.group(0)) or _COMPANY.search(sentence[:60])), round(v, 4), " ".join(sentence.split())))
        if got and (len({v for _w, v, _q in got}) == 1 or not m["read"].get("strict")):
            size = kind not in ("pct", "usd", "cents", "x", "days")
            whole, v, quote = max(got, key=lambda g: (g[0], abs(g[1]) if size else 0))
            out[key] = [{"end": c.own.isoformat(), "v": v, "span": "point" if m["period"] == "point" else "quarter", "stated": f"{v:g}", "quote": quote[:QUOTE], "url": link, **({"whole": True} if whole else {})}]
    return out


# ---------- the AI, for what neither gave ----------
SYSTEM = """You copy a US listed company's own operating figures out of passages of its latest quarterly earnings release.
Return {"figures": [{"key": "one of the keys listed", "value": "the number exactly as the passage writes it, digits and separators only",
  "unit": "its unit as the passage writes it (%, cents, $, $ million, billion, thousand, members, days, x)",
  "quote": "the shortest run of the passage's words that holds the figure and names the measure, copied character for character"}]}
Rules:
- Only the keys asked for, at most one figure each, for the company as a whole and for the quarter the release reports (never the year, the year to date,
  a year earlier, a segment, a guidance, an outlook or a target).
- Copy what is written; never work a figure out. The quote must hold the measure's own name and the number.
- Leave a key out when you are not sure. An empty list is a good answer.
- Reply with ONLY one JSON object."""


def ask_text(name: str, sym: str, ms: dict[str, dict], c: "T.Ctx", text: str) -> str:
    from . import kpi_collect as K
    keys = "\n".join(f"- {k}: {m['read']['ask']}" for k, m in ms.items())
    body = K.priority_windows(text, [m["read"].get("words") or re.escape(m["name"]) for m in ms.values()], 350, 12_000)
    return f"COMPANY: {name or sym} ({sym})\nTHE QUARTER: ended about {c.own:%B %Y}\nKEYS:\n{keys}\n\nPASSAGES:\n{body}"


def check_ai(m: dict, f: dict, text: str, packed, c: "T.Ctx") -> tuple[float | None, str]:
    """(the value in the measure's unit, "") of one of the AI's figures, or (None, why it is held)."""
    from . import kpi_collect as K
    quote = " ".join(str(f.get("quote") or "").split())[:400]
    w = K.written(str(f.get("value") or "").replace("$", ""))
    if w is None or not quote:
        return None, "no number, or no quote"
    at = K.locate(quote, text, packed)
    if at is None:
        return None, "its quote is not in the release word for word"
    if not any(abs(abs(w[1]) - v) < 1e-9 for pct in (True, False) for _s, v in K.numbers(quote, pct)):
        return None, "the figure is not in its quote"
    rd = m["read"]
    if not re.search(rd.get("words") or rd.get("say") or ".", quote, re.I):
        return None, "its quote does not name the measure"
    if not said_of_quarter(quote if len(quote) > 60 else _sentence(text, *at), text[max(0, at[0] - WINDOW):at[0]], c):
        return None, "its words do not say the quarter, or speak of another period or a plan"
    u = str(f.get("unit") or "").strip().lower()
    near = f"{quote} {u}"
    word = next((x for x in ("billion", "million", "thousand", "percent", "%", "cents", "days") if x in u), "x" if u in ("x", "times") else "")
    if word and not re.search(re.escape(word) if word != "x" else r"\d ?x\b|times", text[max(0, at[0] - 700):at[1] + 120], re.I):
        return None, f"its unit ({word}) is not written beside it"
    v = _value(rd["kind"], ("$" if "$" in near else "") + f"{abs(w[1])}", word)
    if v is None:
        return None, f"its unit is not the measure's: {u or 'none'}"
    v = -v if w[1] < 0 or m["unit"] == "% chg" and _DOWN.search(quote) and not re.search(r"increas|grew|up\b|growth", quote, re.I) else v
    lo, hi = m["range"]
    return (round(v, 4), "") if lo <= v <= hi else (None, f"F7: {v:g} is outside {lo:g} to {hi:g}")


def from_ai(name: str, sym: str, ms: dict[str, dict], c: "T.Ctx", text: str, link: str, ask) -> tuple[dict[str, list[dict]], list[dict]]:
    from ..ai_providers import extract_json
    from . import kpi_collect as K
    raw = ask(SYSTEM, ask_text(name, sym, ms, c, text))
    got = extract_json(raw) if isinstance(raw, str) else (raw or {})
    packed, out, held = K.compact(text), {}, []
    for f in (got.get("figures") or [])[:K.MAX_FIGURES] if isinstance(got, dict) else []:
        key = str(f.get("key") or "") if isinstance(f, dict) else ""
        if key not in ms or key in out:
            continue
        v, why = check_ai(ms[key], f, text, packed, c)
        if v is None:
            held.append({"key": key, "value": str(f.get("value"))[:30], "why": why})
            continue
        out[key] = [{"end": c.own.isoformat(), "v": v, "span": "point" if ms[key]["period"] == "point" else "quarter",
                     "stated": f"{f.get('value')} {f.get('unit') or ''}".strip()[:60], "quote": " ".join(str(f["quote"]).split())[:QUOTE], "url": link}]
    return out, held


# ---------- the release itself ----------
def _day(v) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def fye_month(subs: dict) -> int:
    """The month a company's fiscal year closes, from the SEC's "0926" (a year that ends in a month's first days closes the month before)."""
    s = str((subs or {}).get("fiscalYearEnd") or "1231").zfill(4)
    m, d = int(s[:2] or 12), int(s[2:] or 31)
    m = m if 1 <= m <= 12 else 12
    return m if d > 7 else (m - 1 or 12)


def newest(subs: dict, today: date) -> dict | None:
    """The company's latest earnings release: the 8-K with item 2.02 of its latest reported quarter, the last one filed by the day its 10-Q or 10-K was
    (a later 8-K under the same item restates old figures); {"at", "accn", "doc"}, or None."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    rows = [(f, _day(d), a, p, str(i or "")) for f, d, a, p, i in zip(rec.get("form") or [], rec.get("filingDate") or [], rec.get("accessionNumber") or [],
                                                                      rec.get("primaryDocument") or [], rec.get("items") or [])]
    got = [r for r in rows if r[0] in ("8-K", "8-K/A") and "2.02" in r[4] and r[1] and (today - r[1]).days <= DOC_DAYS]
    if not got:
        return None
    fye = fye_month(subs)
    own = max(T.context(r[1], fye).own for r in got if (r[1] - T.context(r[1], fye).own).days <= SEASON_DAYS) if any(
        (r[1] - T.context(r[1], fye).own).days <= SEASON_DAYS for r in got) else None
    if own is not None:
        got = [r for r in got if T.context(r[1], fye).own == own and (r[1] - own).days <= SEASON_DAYS]
        reports = [r[1] for r in rows if r[0] in ("10-Q", "10-K") and r[1] and own < r[1] <= own + timedelta(days=100)]
        by = [r for r in got if not reports or r[1] <= min(reports) + timedelta(days=1)]
        got = by or got
    f = max(got, key=lambda r: r[1])
    return {"at": f[1].isoformat(), "accn": f[2], "doc": f[3]}


def _raw(client, url: str) -> str:
    """One exhibit's HTML from the SEC's archive, through the client's own rate limit, at most DOC_BYTES ("" for a larger one)."""
    from .net import SourceError
    if hasattr(client, "raw"):                      # a test's stand-in
        return client.raw(url)
    if not client.limit.take():
        raise SourceError(client.name, f"{client.name} is busy (our rate limit). Try again in a minute.", busy=True)
    with client.http.stream("GET", url) as r:
        client.check(r)
        buf = bytearray()
        for chunk in r.iter_bytes():
            buf += chunk
            if len(buf) > DOC_BYTES:
                return ""
    return bytes(buf).decode("utf-8", "replace")


def exhibits(client, cik: int, f: dict) -> list[tuple[str, str]]:
    """[(link, html)] of the release's exhibits, the press release before the supplement; the 8-K itself when it has none."""
    folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{f['accn'].replace('-', '')}/"
    idx = client._json(folder + "index.json")
    names = [str(i.get("name") or "") for i in ((idx.get("directory") or {}).get("item") or [])]
    htm = [n for n in names if n.lower().endswith((".htm", ".html")) and n.lower() != str(f["doc"]).lower() and not re.match(r"r\d+\.htm", n, re.I) and "-index" not in n.lower()]

    def order(n: str) -> tuple:                     # the press release, then its tables and supplement; slides and other exhibits last
        named = bool(re.search(r"99|earn|release|suppl|result|press|highl|table|financ|stat", n, re.I))
        later = bool(re.search(r"suppl|99[-_.]?[2-9]|99\d?[-_.]?[2-9]\b|99d[2-9]|stat", n, re.I))
        slides = bool(re.search(r"present|slides|commentary|deck", n, re.I)) or bool(re.match(r".*ex-?1\d{2}\.", n, re.I))
        return (slides, not named, later, n)
    out = []
    for n in sorted(htm, key=order)[:DOCS]:
        html = _raw(client, folder + n)
        if html:
            out.append((folder + n, html))
    return out or [(folder + f["doc"], _raw(client, folder + f["doc"]))]


def text_of(html: str) -> str:
    """The release's sentences: its text with tables left out (a table's words are read off its grid), a line a paragraph."""
    from html import unescape
    t = re.sub(r"(?is)<(script|style|ix:header)\b.*?</\1>", " ", html)
    t = re.sub(r"(?is)<table\b(?:(?!</?table\b).)*</table>", _table_words, t)
    t = re.sub(r"(?i)</?(?:p|div|br|li|tr|h[1-6])\b[^>]*>", "\n", t)
    t = unescape(re.sub(r"(?s)<[^>]+>", " ", t)).replace("\u00a0", " ").replace("\u200b", "")
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", t)).strip()


_ABOUT = re.compile(r"(?m)^\s*About (?!Non-GAAP|Forward|this\b|these\b|our\b|the (?:call|webcast|conference|presentation)|key\b|financial\b)[^\n]{2,70}\n+((?:[^\n]{40,}\n?){1,2})")
_IS_A = re.compile(r"(?m)^[^\n]{0,160}\((?:NYSE|Nasdaq|NASDAQ)[^)\n]{1,40}\)(?:,| is) ((?:a|an|the|one of the) (?![^\n]{0,60}\bended\b)[^\n.]{30,400}\.)")
ABOUT_CHARS = 900


def about_of(text: str) -> str:
    """The company's own words about itself in its release ("About ..."; "Acme (NYSE: ACM), a global provider of ..."), "" when it has none: what a
    SEC industry of many kinds ("business services, not elsewhere classified") is told apart by (company_engine/us_family)."""
    m = _ABOUT.search(text) or _IS_A.search(text)
    return " ".join(m.group(1).split())[:ABOUT_CHARS] if m else ""


def own_words(client, subs: dict, about: str, old: dict, open_: bool) -> dict:
    """{"about", "tenk"}: the release's words, and, where they leave the company's family open (`open_`), the opening of its annual report's business
    section beside them (the SEC client's own reader; once an annual report)."""
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    tenk = next((a for f, a in zip(rec.get("form") or [], rec.get("accessionNumber") or []) if f == "10-K"), "")
    kept = str(old.get("opening") or "") if tenk and old.get("tenk") == tenk else ""
    if open_ and tenk and not (old.get("tenk") == tenk) and hasattr(client, "business"):
        try:
            kept = " ".join(str((client.business(subs) or {}).get("text") or "").split())[:ABOUT_CHARS]
        except Exception as e:                        # an annual report that can't be read: its industry's name decides, tried again with the next release
            print("us release: annual report's opening not read:", type(e).__name__, str(e)[:100])
            tenk = str(old.get("tenk") or "")
    elif not open_ and old.get("tenk") != tenk:
        tenk = str(old.get("tenk") or "")
    return {"about": f"{about}\n{kept}".strip() if kept else about, "opening": kept, "tenk": tenk}


def _table_words(m: re.Match) -> str:
    """A table used for layout (a bullet beside its sentence) is text; one with figures in cells is not."""
    s = re.sub(r"(?s)<[^>]+>", " ", m.group(0))
    return m.group(0) if len(re.findall(r"\d", s)) < 12 or re.search(r"[a-z]{3,}(?: [a-z,]{2,}){9}", s) else "\n"


def read(sym: str, family: str, filed: date, docs: list[tuple[str, str]], fye: int, name: str = "", ask=None) -> dict:
    """The record of one release: {"doc", "measures", "series", "asked", "held", "own"} (see the module's note). `ask`: the AI, or None."""
    from . import kpi_collect as K
    texts = [(link, text_of(h)) for link, h in docs]
    c = T.context(filed, fye, texts[0][1][:6000] if texts else "")
    ms = measures_of(family)
    got, how = from_tables(docs, ms, c), {}
    how.update({k: "table" for k in got})
    for link, text in texts:
        for k, pts in from_words(text[:MAX_CHARS], ms, c, link).items():
            # a sentence that says it is the whole company's comes before a table's row, which may be a part's (Starbucks' US stores')
            if k not in got or how[k] == "table" and pts[-1].get("whole") and ms[k]["read"]["kind"] == "pct" and abs(pts[-1]["v"] - got[k][-1]["v"]) > 0.06:
                got[k], how[k] = pts, "words"
    held: list[dict] = []
    core = set(_core(family))
    left = {k: m for k, m in ms.items() if k not in got and k in core and m["read"].get("ask") and not m.get("calc")}
    asked_ai = False
    if left and ask is not None and texts:
        text = "\n".join(t for _l, t in texts)[:MAX_CHARS]
        ai, held = from_ai(name, sym, left, c, text, docs[0][0], ask)
        asked_ai = True
        for k, pts in ai.items():
            got[k], how[k] = pts, "ai"
    at = filed.isoformat()
    title = "Earnings release (8-K, exhibit 99)"
    src = lambda url: {"title": title, "at": at, "url": url, "kind": "release"}                    # noqa: E731
    measures, series = [], {}
    for k, pts in got.items():
        m, p = ms[k], pts[-1]
        e = date.fromisoformat(p["end"])
        measures.append({"key": k, "name": m["name"], "v": p["v"], "value": p["stated"], "stated": p["stated"], "unit": m["unit"], "end": p["end"], "span": p["span"],
                         "period": K.label_words(e, p["span"]), "label": K.label_words(e, p["span"]), "quote": p["quote"], "how": how[k], "source": src(p["url"])})
        series[k] = [{"end": x["end"], "v": x["v"], "span": x["span"], "source": {"at": at, "kind": "release", "url": x["url"]}} for x in pts]
    return {"v": 1, "reader": READER, "family": family, "own": c.own.isoformat(), "doc": {"url": docs[0][0] if docs else "", "title": title, "filed_at": at, "kind": "release"},
            "measures": measures, "series": series, "asked": sorted(ms), "held": held, "ai": asked_ai, "left": sorted(left) if left and not asked_ai else []}


def _core(family: str) -> list[str]:
    from ..theme_engine.lens import library
    return (library.us_data()["families"].get(family) or {}).get("core") or []


# ---------- what is kept, and when it is read ----------
def _db():
    from .. import db
    return db


def stored(sym: str) -> dict | None:
    try:
        v = json.loads(_db().get_setting(KEY + sym) or "null")
    except (ValueError, TypeError):
        return None
    return v if isinstance(v, dict) else None


def save(sym: str, rec: dict) -> None:
    _db().set_setting(KEY + sym, json.dumps(rec, ensure_ascii=False, separators=(",", ":")))


def due(sym: str, family: str = "", now: datetime | None = None, rec: dict | None = None) -> bool:
    """Whether the company's release is to be looked for (the store only): never read, read for another family or by an earlier reader, looked at over
    CHECK_HOURS ago, or its AI read still owed."""
    rec = stored(sym) if rec is None else rec
    now = now or datetime.now(timezone.utc)
    if not isinstance(rec, dict) or int(rec.get("reader") or 0) < READER or (family and rec.get("family") not in (family, None)):
        return True
    try:
        looked = datetime.fromisoformat(str(rec.get("looked")))
    except ValueError:
        return True
    return now - looked > timedelta(hours=CHECK_HOURS)


def run(sym: str, family: str, now: datetime | None = None, client=None, ask=None, ai: bool = True, place=None) -> dict:
    """The company's latest release looked for, and read when it is not the one kept: {"outcome": "read" | "same" | "none" | ...}. `ai` False: the
    rules only (a peer's read). `place(words)`: (the company's family with its release's own words about
    itself beside what is stored, whether they leave it open). Raises when the SEC can't be reached (nothing kept)."""
    from .. import memguard
    from . import kpi_collect as K
    now = now or datetime.now(timezone.utc)
    client = client or (_wire["sec"]() if callable(_wire["sec"]) else None)
    if client is None or not measures_of(family) and place is None:
        return {"outcome": "nothing asked"}
    old = stored(sym) or {}
    cik = client.cik(sym)
    subs = client.submissions(cik)
    f = newest(subs, now.date())
    look = now.isoformat(timespec="minutes")
    if f is None and str(subs.get("cik") or "") and hasattr(client, "predecessor"):        # a new holding company: its predecessor files the releases
        before = client.predecessor(cik, subs, sym)
        if before:
            cik, subs = before
            f = newest(subs, now.date())
    if f is None:
        save(sym, {**old, "reader": READER, "family": family, "looked": look, "none": "no earnings release (8-K, item 2.02) filed in the last months"})
        return {"outcome": "none"}
    tries = old.get("tried") or {}
    owed = bool(old.get("left")) and ai and int(tries.get("n") or 0) < AI_TRIES and now.timestamp() - float(tries.get("at") or 0) > RETRY_HOURS * 3600
    if place is not None and old.get("about"):
        family = place(old["about"])[0] or family
    same = old.get("accn") == f["accn"] and old.get("family") == family and int(old.get("reader") or 0) >= READER
    if same and not owed:
        save(sym, {**old, "looked": look})
        return {"outcome": "same"}
    asker = None
    if ai:
        asker = ask or _wire.get("ask") or K._default_ask
    with memguard.heavy("company measures: earnings release"):
        docs = exhibits(client, cik, f)
        said = {"about": next((a for a in (about_of(text_of(h)) for _l, h in docs) if a), "")}
        if place is not None:
            said = own_words(client, subs, said["about"], old, place(said["about"])[1])
            family = place(said["about"])[0] or family
        filed, fye = _day(f["at"]), fye_month(subs)

        def counted(system: str, text: str):          # asked only when something is left, and only within the collector's own caps
            if not K.ai_left() or not K.take("click", K.CLICKS_MOST, now):
                raise NoRoom
            return asker(system, text)
        why = ""
        try:
            rec = read(sym, family, filed, docs, fye, str(subs.get("name") or ""), counted if asker else None)
        except NoRoom:
            rec, why = read(sym, family, filed, docs, fye), "the day's or the month's AI reads are spent"
        except Exception as e:                        # an AI or a reply that failed: what the rules read is kept, the rest asked again later
            rec, why = read(sym, family, filed, docs, fye), f"{type(e).__name__}: {str(e)[:100]}"
    if why:
        rec["tried"] = {"n": int(tries.get("n") or 0) + (0 if "spent" in why else 1) if same else 1, "at": now.timestamp(), "why": why}
    if old.get("family") == family:                   # the quarters earlier releases stated stay in each measure's history
        rec["series"] = {**{k: v for k, v in (old.get("series") or {}).items() if k in rec["asked"] and k not in rec["series"]}, **{k: merged((old.get("series") or {}).get(k), v) for k, v in rec["series"].items()}}
    rec.update({"accn": f["accn"], "looked": look, "read_at": look, **said})
    save(sym, rec)
    return {"outcome": "read", "kept": len(rec["measures"]), "held": len(rec["held"]), "ai": rec["ai"], **({"why": why} if why else {})}


class NoRoom(Exception):
    """The day's or the month's AI reads are spent: the release is read by rule alone, the rest asked on a later day."""


def merged(old: list | None, new: list) -> list:
    """A measure's points with a newer release's: the newer release's figure wins a quarter both state."""
    by = {str(p.get("end")): p for p in old or [] if isinstance(p, dict) and p.get("end")}
    by.update({str(p["end"]): p for p in new})
    return [by[k] for k in sorted(by)][-SERIES_MOST:]
