"""Management report card (India): what the management said it would deliver on past earnings calls, set against
what the reported numbers later showed.

The AI only pulls out targets the company stated, with a quote and the call it came from. Checking them is arithmetic on
the reported numbers: growth, margins, profit growth, free cash flow and the filed capex. Nothing here is an opinion on the
stock; it is a record of statements and results.

Release 236: a promise is settled only by the measure it names. An operating margin (after depreciation) is never set against an EBITDA margin,
a net one or a gross one; one that doesn't say which margin it is, or whose measure we don't hold, is not scored and says why (MEASURES,
measure_of). A figure's unit is the one its own words put beside it (said_beside): a count of people is never a percentage."""
import json
import re
import time
from datetime import date, datetime, timezone

from . import db, half_years
from .ai_providers import AIError, complete, extract_json, salvage_items
from .deepdive import RULES, customer_problems, readable, unread
from .docs import quote_found, ranked_windows
from .kite_service import ist_date

PRESENTATIONS = 3              # results presentations read as well as the calls
MAX_CALLS = 6                  # earnings calls read, spread over the last two years (the default)
YEARS = (1, 5)                 # how far back a read may go, in years


def calls_for(years: int) -> int:
    """Earnings calls read for a look-back of `years`: about four a year at first, fewer per year further back, up
    to twelve (each is one AI request on the free quota)."""
    return {1: 4, 2: 6, 3: 9}.get(years, 12)

GUIDANCE = """You pull out the targets an Indian listed company's management gave on its earnings calls: what they said a
number WOULD be for a future year or quarter. Examples: "revenue growth of 15-18% in FY26", "EBITDA margin of about 20%
next year", "capex of Rs 1,500 crore in FY25".
Return {"guidance": [{"metric": "revenue_growth | profit_growth | ebitda_growth | operating_profit_growth | operating_margin | ebitda_margin | margin | net_margin | gross_margin | roe | capex | fcf_conversion | other",
  "low": number or null, "high": number or null, "unit": "% | crore | number",
  "period": "FY26 or Q2 FY26 (Indian financial year ending in March)", "what": "the target in one short line",
  "scope": "company | segment", "segment": "the business or segment it is about, or null",
  "quote": "short exact quote", "source": "S1"}]}
- Only what MANAGEMENT (the CEO, CFO, MD or other company executives) said. Never an analyst's question or request
  ("can you add ... sir"), an analyst's estimate, or the moderator. If an analyst suggests a number and management only
  agrees vaguely, leave it out.
- Only forward-looking targets for a period that had NOT ended when it was said. Not past results: "our CAGR has been 20%
  for the last 20 years" or "we grew 18% last year" is history, not a target, so leave it out.
- Percentages are written as said: 20% is 20 (never 0.2), "30 to 50%" is low 30, high 50.
- A target about one business, brand or segment only ("30-50% growth in the enterprise business") has scope "segment" and
  the segment's name; one about the whole company has scope "company".
- The call date is given. Turn "this year", "current year", "this fiscal" into that Indian financial year (April to March)
  and "next year" into the one after. Example: a call on 2025-08-10 is in FY26, so "next year" is FY27. If the period
  can't be pinned down, use null.
- An EBITDA margin is "ebitda_margin"; an operating or EBIT margin is "operating_margin"; use "margin" only when the call doesn't say
  which it means; a PAT, net profit or net margin is "net_margin"; a gross margin is "gross_margin"; free cash flow as a share of net
  profit is "fcf_conversion"; a count (people hired, stores opened) is "other" with unit "number"; return on equity is "roe"; EBITDA growth is "ebitda_growth". Growth is year-on-year in %. Capex is in Rs crore.
- A single figure goes in "low" with "high" null; "about 20%" is low 20. A range fills both.
- Qualitative promises (a launch, a plant start, debt reduction) use metric "other" with low and high null.
- "quote" must be copied word for word from the excerpt, 6 to 25 words. Don't paraphrase it.
- Up to 12 items. "source" is the label of the excerpt it came from.
""" + RULES

GUIDANCE_WORDS = [r"guidance", r"we expect", r"we are targeting", r"target", r"going forward", r"next year", r"this year",
                  r"FY ?'?\d\d", r"outlook", r"margin", r"growth of", r"capex", r"crore", r"double[- ]digit", r"aspir"]

METRICS = {"revenue_growth": "Revenue growth", "profit_growth": "Profit growth", "ebitda_growth": "EBITDA growth", "operating_profit_growth": "Operating profit growth",
           "pretax_profit_growth": "Growth in profit before tax", "margin": "Margin", "operating_margin": "Operating margin", "ebitda_margin": "EBITDA margin",
           "pretax_margin": "Margin before tax", "fcf_conversion": "Free cash flow as a share of net profit", "fcf_margin": "Free cash flow as a share of sales",
           "net_margin": "Net margin", "gross_margin": "Gross margin", "roe": "Return on equity", "roce": "Return on capital employed",
           "capex": "Capex", "revenue": "Revenue", "profit": "Profit", "ebitda": "EBITDA", "operating_profit": "Operating profit",
           "pretax_profit": "Profit before tax", "fcf": "Free cash flow", "other": "Other promise"}
AMOUNTS = ("capex", "revenue", "profit", "ebitda", "operating_profit", "pretax_profit", "fcf")      # measures that are money, never a percentage
AMOUNT_TOLERANCE = 0.02        # a revenue or profit amount target is met at its low end less 2% (a rounded figure said on a call)


# ---------- units ----------
_CRORE = re.compile(r"\b(?:crore|cr)\b|₹|\brs\.?\s|\binr\b", re.I)
_MILLION = re.compile(r"\$|\b(?:million|billion|usd)\b", re.I)
_PCT = re.compile(r"%|\bper ?cent\b|\bbasis points\b|\bbps\b", re.I)
_MULTIPLE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:x|times)\b", re.I)      # "3x or 4x of our overall growth": a multiple, not a percentage


def said_as_pct(g: dict) -> bool:
    """Whether the target's own low figure is written as a percentage in its words ("growth of 2% to 3%", "2 to 3 percent")."""
    lo = g.get("low")
    if lo is None or abs(float(lo)) >= 1000:
        return False
    return bool(re.search(rf"(?<![\d.,$₹]){re.escape(f'{abs(float(lo)):g}')}(?:\.0+)?\s?(?:(?:to|and|-|–)\s?\d[\d.]*\s?)?(?:%|per ?cent\b)",
                          f"{g.get('what') or ''} . {g.get('quote') or ''}", re.I))


_BESIDE = re.compile(r"\s?(?:(?P<pct>%|per ?cent\b|percentage points?\b)|(?P<bps>bps\b|basis points?\b)|(?P<crore>crores?\b|cr\b)|(?P<lakh>lakhs?\b)|(?P<million>(?:million|billion|mn|bn)\b)|"
                     r"(?P<x>x\b|times\b))", re.I)
_ON = re.compile(r"\s?(?:plus|or more)?\s?(?:to|and|-|–|—)\s?(?:₹|\$|rs\.?\s?|inr\s?)?\d[\d,]*(?:\.\d+)?", re.I)
_MONEY_BEFORE = re.compile(r"(?:(?P<crore>₹|\brs\.?|\binr)|(?P<million>\$|\busd))\s?$", re.I)
_YEAR_BEFORE = re.compile(r"(?:\bfy|\bq[1-4]|\bin|\bby|\bfiscal(?: year)?|\byear)\s?'?$", re.I)


def said_beside(g: dict) -> str | None:
    """Release 236: the unit the target's own words put beside its figure: "%", "bps", "crore", "million", "x", or "" for a plain number ("over 20,000
    freshers"), so a count never reads as a percentage whatever unit the reader of the call wrote. None: the words don't have the figure in digits."""
    lo = g.get("low")
    if lo is None:
        return None
    for text in (str(g.get("what") or ""), str(g.get("quote") or "")):
        for m in _NUM.finditer(text):
            if float(m.group(0).replace(",", "") or 0) != abs(float(lo)) or _YEAR_BEFORE.search(text[:m.start()]) and 1990 <= abs(float(lo)) <= 2100:
                continue
            rest = text[m.end():]
            on = _ON.match(rest)                                    # "20 to 22%", "Rs 40,000–50,000 crore"
            u = _BESIDE.match(rest) or (_BESIDE.match(rest[on.end():]) if on else None)
            before = _MONEY_BEFORE.search(text[:m.start()])
            if u:
                return {"pct": "%", "lakh": "crore"}.get(u.lastgroup, u.lastgroup) if not (u.lastgroup == "million" and before and before.lastgroup == "crore") else "crore"
            return before.lastgroup if before else ""
    return None


_COUNTED = re.compile(r"\s?(?:\+\s?)?(?P<n>gigawatt[- ]hours?|megawatt[- ]hours?|gwh|mwh|gigawatts?|megawatts?|gw|mw|mtpa|million tonnes|million tons|tonnes|tons|"
                      r"branches|stores|outlets|showrooms|hospitals|clinics|beds|rooms|keys|people|employees|freshers|vehicles|aircraft|planes|units|"
                      r"homes|plants|cities|customers|subscribers)\b", re.I)
_COUNT_SHORT = {"gigawatt": "GW", "megawatt": "MW", "gw": "GW", "mw": "MW", "gwh": "GWh", "mwh": "MWh", "mtpa": "MTPA"}


_THOUSANDS = {"gigawatt": "MW", "gigawatts": "MW", "gw": "MW", "gwh": "MWh"}      # a figure kept in thousandths of the words' own unit ("2.5 GW", kept as 2,500)


def counted_in(g: dict) -> str:
    """ov r1 (Tata Power: "What it named: 800 to 900", "What was filed: 419"): what a plain number counts, in the target's own words beside its figure
    ("commission almost 800 megawatts to 900 megawatts": "MW"); "" where they name none."""
    for text in (str(g.get("what") or ""), str(g.get("quote") or "")):
        for m in _NUM.finditer(text):
            if g.get("low") is None or (x := float(m.group(0).replace(",", "") or 0)) not in (v := abs(float(g["low"])), v / 1000):
                continue
            rest = text[m.end():]
            on = _ON.match(rest)
            u = _COUNTED.match(rest) or (_COUNTED.match(rest[on.end():]) if on else None)
            if u:
                w = re.sub(r"\s+", " ", u.group("n").lower().replace("-", " "))
                if x != v:                                          # ov r1 (Tata Power: "about 2.5 GW" kept as 2,500 and printed "2500%")
                    if w in _THOUSANDS:
                        return _THOUSANDS[w]
                    continue
                hour = w.endswith(("hour", "hours"))
                return _COUNT_SHORT.get(w) or (_COUNT_SHORT.get(w.split(" ")[0].rstrip("s"), "") + ("h" if hour else "") if "watt" in w else w)
    return ""


# ov r1: the reader's own remark that the unit it had to choose is wrong ("(count, not crore)", "(million, not %)", "(a per-ton figure, not crore)")
_NOTE = re.compile(r"\s*\([^()]*\bnot (?:in |a |an )?(?P<not>crores?|%|percent(?:age)?|per cent)\)", re.I)
_VOIDED = {**dict.fromkeys(("crore", "crores"), ("crore", "cr", "rs crore", "inr crore")), **dict.fromkeys(("%", "percent", "percentage", "per cent"), ("%", "percent", "pct"))}
_A_UNIT = re.compile(r"\bper (?:metric )?(?P<u>tons?|tonnes?|litres?|units?|barrels?|bags?|kg|room|bed|sq\.? ?(?:ft|feet)|square (?:foot|feet))\b", re.I)


def a_unit(g: dict) -> str:
    """ov r1: what an amount is told for each of ("EBITDA per metric ton of ₹500": "ton"), or "": such a figure is never crore or millions of the company's."""
    what = _NOTE.sub("", str(g.get("what") or ""))
    m = _A_UNIT.search(what)
    if g.get("low") is None or not m or said_beside(g) not in ("crore", "million", "") or str(g.get("unit") or "") in ("%", "percent", "x", "bps") or _BIG.search(what):
        return ""
    return re.sub(r"s$", "", m.group("u").lower())


_BIG = re.compile(r"\b(?:crores?|cr|lakhs?|millions?|billions?|mn|bn)\b", re.I)


def unit_of(g: dict) -> str:
    """A target's unit: "%", "crore" (rupees), "million" (dollars or a foreign filer's own) or "" (a plain number, such as
    a count), from what the AI gave, else from the words of the target itself. A target in rupees crore is never printed
    as a percentage (DD-050: "INR 40,000–50,000 crore" read "Target 40000–50000%")."""
    given = str(g.get("unit") or "").strip().lower()
    beside = said_beside(g)
    if beside == "bps":
        return "bps"
    if a_unit(g):
        return ""                                    # ov r1 (UltraTech: "EBITDA per metric ton of ₹500", printed "500 crore")
    if beside in (None, "") and counted_in(g):
        return ""                                    # ov r1: its own words count something else ("2.5 GW", "2,800 branches")
    note = _NOTE.search(str(g.get("what") or ""))
    if note and given in _VOIDED[note.group("not").lower()]:
        return beside if beside in ("million", "x") else ""      # ov r1 (Bajaj Finance: "New loans of 60 to 62 million (million, not %)", printed "60 to 62%")
    if beside == "" and given in ("%", "percent", "pct", "", "number") and str(g.get("metric") or "other") == "other":
        return ""                                    # Release 236 (Infosys: "hire over 20,000 freshers" shown as "20,000%"): a plain number in its own words
    if given in ("%", "percent", "pct"):
        given = "%"
    elif given in ("crore", "cr", "rs crore", "inr crore"):
        given = "crore"
    elif given in ("million", "$ million", "usd million"):
        given = "million"
    elif given in ("x", "times", "multiple"):
        given = "x"
    elif given in ("bps", "basis points"):
        given = "bps"
    else:
        given = ""
    def said_in(text: str) -> str:
        return "%" if _PCT.search(text) else "crore" if _CRORE.search(text) else "million" if _MILLION.search(text) else "x" if _MULTIPLE.search(text) else ""
    # the target's own line first ("20% margin"), its quote only when the line gives no unit
    said = said_in(str(g.get("what") or "")) or said_in(str(g.get("quote") or ""))
    if given in ("%", "crore", "million") and said_as_pct(g):
        return "%"                                   # R212 (Coca-Cola: "EPS growth of 2% to 3% versus $2.88" kept as 2 to 3 million)
    if given == "%" and said in ("crore", "million", "x"):
        return said                                  # the AI's "%" for an amount the target itself gives in money (or a multiple)
    if given == "crore" and beside == "million":
        return "million"                             # ov r1 (Sun Pharma: "US$ 100 million ... (amount is in US dollars, not crore)" printed as "100 crore")
    if given == "crore" and said == "million":
        return said                                  # R211 (Deere's deck: "5000 to 5500 crore"): dollars, whatever unit the form offered
    return given or said


_REVENUE_WORDS = re.compile(r"\b(revenue|revenues|sales|top ?line|turnover|income from operations)\b", re.I)
_PROFIT_WORDS = re.compile(r"\b(net profit|profit after tax|pat|net income|earnings|bottom ?line)\b", re.I)
# Release 236: the profit a target is about, each a measure of its own (operating profit is after depreciation, EBITDA before it)
MEASURES = {"ebitda": re.compile(r"\b(?:operating\s+)?(?:ebitda|ebitdar|pbdit|pbildt)\b", re.I),
            "operating": re.compile(r"\b(?:ebit|pbit|operating\s+(?:profits?|income|earnings|margins?))\b", re.I),
            "pretax": re.compile(r"\b(?:pbt|profits? before tax|pre-?\s?tax\s+(?:profits?|income|margins?|earnings))\b", re.I),
            "gross": re.compile(r"\bgross\s+(?:profits?|margins?|profit\s+margins?)\b", re.I),
            "net": re.compile(r"\b(?:pat|net profits?|net margins?|net profit margins?|profits? after tax|net income|bottom ?line)\b", re.I)}
MARGIN_OF = {"ebitda": "ebitda_margin", "operating": "operating_margin", "pretax": "pretax_margin", "gross": "gross_margin", "net": "net_margin"}
GROWTH_OF = {"ebitda": "ebitda_growth", "operating": "operating_profit_growth", "pretax": "pretax_profit_growth", "gross": "other", "net": "profit_growth"}
AMOUNT_OF = {"ebitda": "ebitda", "operating": "operating_profit", "pretax": "pretax_profit", "gross": "other", "net": "profit"}
MARGINS, GROWTHS = (*MARGIN_OF.values(), "margin"), ("revenue_growth", *[v for v in GROWTH_OF.values() if v != "other"])
_FCF = re.compile(r"\b(?:free cash ?flows?|fcf)\b", re.I)
_CASH_OF_EBITDA = re.compile(r"\bebitda\b", re.I)
_OF_SALES = re.compile(r"\bmargins?\b|\b(?:of|to) (?:revenues?|sales)\b", re.I)


def measure_of(g: dict) -> str | None:
    """The one profit measure a target's words name (a key of MEASURES): its own line first, then the quote. With two in a line, the one its figure
    stands nearest to; None when none is named, or the words don't settle which."""
    for text in (str(g.get("what") or ""), str(g.get("quote") or "")):
        at = {k: [(m.start(), m.end()) for m in rx.finditer(text)] for k, rx in MEASURES.items()}
        at = {k: v for k, v in at.items() if v}
        if len(at) == 1:
            return next(iter(at))
        if at:
            lo = g.get("low")
            figs = [(m.start(), m.end()) for m in _NUM.finditer(text) if lo is not None and float(m.group(0).replace(",", "") or 0) == abs(float(lo))]
            gap = sorted((min(max(a - e, s - z, 0) for a, z in spots for s, e in figs), k) for k, spots in at.items()) if figs else []
            return gap[0][1] if gap and gap[0][0] < gap[1][0] else None
    return None


_GROWTH_WORDS = re.compile(r"\b(growth|grow|growing|grew|cagr|increase)\b", re.I)
_ROE_WORDS = re.compile(r"\b(roe|return on equity|return on net ?worth)\b", re.I)
_ROCE_WORDS = re.compile(r"\b(roce|roic|return on capital( employed)?|return on invested capital)\b", re.I)


def as_amount(metric: str, unit: str, what: str) -> str:
    """A growth or margin target given as an amount of money is an amount target: EBITDA, revenue or profit when it says so (the
    reported numbers check it), else "other"."""
    if unit in ("crore", "million") and (metric in TOLERANCE or metric in ("other", "ebitda", "operating_profit", "pretax_profit")):
        if _FCF.search(what):
            return "fcf"
        m = measure_of({"what": what})
        if m and m != "net" and not _REVENUE_WORDS.search(what):
            return AMOUNT_OF[m]
        if metric in AMOUNTS:
            return metric
        rev, prof = _REVENUE_WORDS.search(what), _PROFIT_WORDS.search(what)
        if metric == "other":
            return "revenue" if rev and not prof else "profit" if prof and not rev else "other"
        return "revenue" if rev else "profit" if prof else "other"
    return metric


def kind_of(metric: str, unit: str, text: str, g: dict | None = None) -> str:
    """The measure a target is about, from its own words as well as the AI's label: a "PAT margin" is a net margin, never the
    operating margin it was filed under; "growth in the topline" is revenue growth, not profit growth (the report card showed both). Release 236: and
    an operating margin is one, an EBITDA margin another; a margin whose words name none stays "margin" (not said which), unless its reader knew."""
    if unit in ("x", "bps"):
        return "other"                                    # a multiple of another figure ("3x our overall growth"), or a change of so many basis points
    g = g or {"what": text}
    named = measure_of(g)
    line = str(g.get("what") or "") if _FCF.search(str(g.get("what") or "")) else text
    if unit == "%" and _FCF.search(line) and metric in ("other", "profit_growth", "net_margin", "margin", "fcf_conversion", "fcf_margin") and not _CASH_OF_EBITDA.search(line):
        if MEASURES["net"].search(line) or re.search(r"\bof (?:the |our )?profits?\b", line, re.I):
            return "fcf_conversion"
        return "fcf_margin" if _OF_SALES.search(line) and not _GROWTH_WORDS.search(line) else "other"
    loose = metric == "other" and unit == "%"             # a percentage the AI left unlabelled: the words decide
    if metric in ("other", "roe", "roce") and unit == "%":
        if _ROCE_WORDS.search(text):
            return "roce"
        if _ROE_WORDS.search(text):
            return "roe"
    if metric in MARGINS or (loose or metric in GROWTHS and not _GROWTH_WORDS.search(text)) and re.search(r"\bmargins?\b", text, re.I):
        return MARGIN_OF[named] if named else metric if metric in MARGINS else "margin"
    if metric in GROWTHS or loose and _GROWTH_WORDS.search(text):
        for words in (str(g.get("what") or ""), text):
            fam = {"revenue_growth"} if _REVENUE_WORDS.search(words) else set()
            fam |= {GROWTH_OF[k] for k, rx in MEASURES.items() if rx.search(words)}
            if not fam and _PROFIT_WORDS.search(words):
                fam = {"profit_growth"}                   # "earnings growth"
            if len(fam) == 1:
                return fam.pop()                          # one measure named: that one
            if fam:
                break
    return metric


# management speaking about the company: a call's quote with none of these is commentary (an economy's GDP mix, an
# analyst's number read back), not a target (DD-050: a "retail mix 60%" target from a remark on GDP's consumption share)
_OURS = re.compile(r"\b(we|we'?re|we'?ll|we'?ve|our|ours|us|i|i'?m|i'?d)\b", re.I)


_MACRO = re.compile(r"\b(gdp|economy|economic|inflation|industry|industry's|sector|system|country|nation|monsoon|government|rbi|repo)\b", re.I)


def ours(quote: str, name: str = "") -> bool:
    """Whether a quote is a target of the company's own: not one about the economy, the industry or the system with no
    word of the company in it (we, our, its name). A plain "EBITDA margin should be about 20% in FY26" stands."""
    if not _MACRO.search(quote or ""):
        return True
    words = [w for w in re.findall(r"[A-Za-z]{4,}", name or "") if w.lower() not in ("limited", "india", "company", "corporation")]
    return bool(_OURS.search(quote or "")) or any(w.lower() in (quote or "").lower() for w in words[:2])
# percentage points; capex uses 10%
TOLERANCE = {"revenue_growth": 1.0, "profit_growth": 2.0, "ebitda_growth": 2.0, "operating_profit_growth": 2.0, "pretax_profit_growth": 2.0, "margin": 0.5,
             "operating_margin": 0.5, "ebitda_margin": 0.5, "pretax_margin": 0.5, "net_margin": 0.2, "roe": 1.0, "fcf_conversion": 2.0, "fcf_margin": 0.5}


# ---------- what a target is, said again from its own words (the same pass for a new read and for a card stored earlier) ----------
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[float]:
    out = []
    for m in _NUM.findall(text or ""):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def rescale(low: float | None, high: float | None, text: str) -> tuple[float | None, float | None]:
    """A percentage as management said it: "CAGR of 20%" is 20, not the fraction 0.2 a model sometimes returns (the card printed
    "Target 0.2%" and "0.3-0.5%" for "30% to 50% growth"). A figure that isn't in the words but is a power of ten away from one that
    is, is rescaled; with no digits in the words at all ("twenty percent") a fraction is read as a percentage."""
    if low is None:
        return low, high
    nums = numbers_in(text)
    near = lambda x: any(abs(x - n) <= max(0.051, n * 1e-6) for n in nums)           # noqa: E731
    if near(low) and (high is None or near(high)):
        return low, high
    if not nums:
        return (low * 100, None if high is None else high * 100) if 0 < abs(low) <= 1 and (high is None or 0 < abs(high) <= 1) else (low, high)
    for f in (100, 10, 1000, 10000):
        if near(low * f) and (high is None or near(high * f)):
            return round(low * f, 4), None if high is None else round(high * f, 4)
    return low, high


_HISTORY = re.compile(r"\b(?:has|have|had) (?:been|grown|delivered|achieved|clocked|reported)\b|\b(?:for|over|in|during) (?:the )?(?:last|past|previous) \w+ (?:years?|quarters?|decades?)\b|"
                      r"\bwe (?:grew|delivered|achieved|clocked|reported|did)\b|\bsince (?:19|20)\d\d\b|\bso far\b", re.I)
_AHEAD = re.compile(r"\b(?:will|would(?! have)|shall|should|expect\w*|target\w*|guid\w*|aim\w*|aspir\w*|plan\w*|going forward|next|coming|confident|strive|envision\w*|"
                    r"intend\w*|endeavou?r\w*|looking (?:to|at)|hope|project\w*|anticipat\w*|ahead)\b|\bwe(?:'ll| are going to)\b", re.I)
_ASKED = re.compile(r"\?\s*$|\b(?:sir|ma'?am|madam)\b", re.I)


_SPEAKER = re.compile(r"^(?:[A-Z][a-z.]+(?: [A-Z][a-z.]*){1,3}|Management|Moderator): ")
_SPOKEN = re.compile(r"^(?:(?:and|so|but|now|well|actually|basically|okay|ok|yes|yeah|see|you see|lastly|again|obviously|therefore)\b,? )+", re.I)
_TO_THEM = re.compile(r"\bwhen you (?:say|said)\b|\byou (?:are|were|have been|had)? ?(?:talk|say|said|mention|guid|indicat)\w*", re.I)
WORDS_KEPT = 160               # of a sentence kept as the target's own line (outlook_guidance)


def raw_line(g: dict) -> bool:
    """Whether a target's line is the sentence of its document, not a line written for it."""
    what, quote = (" ".join(str(g.get(k) or "").split()) for k in ("what", "quote"))
    return len(what) >= 25 and what == quote[:WORDS_KEPT].strip()


def unclear(g: dict) -> bool:
    """ov r1 (Apollo Hospitals: "we have been guiding on this point that 13.1% in this year should be ... upwards of 17%, 18%", kept as a target of 13.1%;
    HDFC Life: an analyst's "when you say that the VNB growth will be ...", a target of 24.2%): a sentence taken whole from a call, spoken to the
    management, or with more than one percentage in it: which one is the target is a guess, and what is guessed is not said."""
    if not raw_line(g) or str(g.get("unit") or "") not in ("%", "percent"):
        return False
    quote = str(g.get("quote") or "")
    return bool(_TO_THEM.search(quote)) or len(_PCT_RANGE.findall(quote)) > 1


def spoken_away(what: str) -> str:
    """A sentence of a call without its speaker's name and the words that only open it ("Nitin Agarwal: Actually, We are looking at": "We are looking at")."""
    t = _SPOKEN.sub("", _SPEAKER.sub("", what.strip()))
    return t[:1].upper() + t[1:] if t else what


def is_target(g: dict) -> bool:
    """Whether a pulled-out line is a target management gave: not a question or a request from an analyst ("are we expecting 10% to
    15% growth in the topline?", "add the brand-wise revenue, sir"), and not a statement about the past ("our CAGR has been 20% for
    last 20 years") with nothing in it that looks ahead."""
    quote = str(g.get("quote") or "")
    if _ASKED.search(quote) and not _OURS.search(quote.replace("?", " ")) or quote.strip().endswith("?"):
        return False
    if _HISTORY.search(quote) and not _AHEAD.search(quote):
        return False
    return not past_result(g) and not unclear(g)


_PAST_VERB = re.compile(r"\b(?:was|were|grew|delivered|rose|fell|increased|decreased|declined|achieved|reported|posted|totall?ed|generated|spent|invested|done|did|clocked|registered|recorded)\b", re.I)
_LOOKS_ON = re.compile(r"\b(?:guidance|outlook|forecast\w*|estimate\w*|range|to be)\b", re.I)
_CLAUSE = re.compile(r"(?<!\d)[,;]|[,;](?!\d)|\.\s|\n|\band (?=(?:is|are|we|it|raised|expects?|full)\b)", re.I)


def past_result(g: dict) -> bool:
    """R212 (the live NEE, LLY and DAL cards): the figure itself is told as done ("FPL's capital expenditures were approximately $2.4 billion for the
    third quarter, and full-year ... are expected"; "we delivered 56% revenue growth in the first quarter and raised our guidance"): its own clause
    has a past verb before the figure and nothing that looks ahead."""
    lo = g.get("low")
    if lo is None:
        return False
    v = abs(float(lo))
    for clause in _CLAUSE.split(str(g.get("quote") or "")):
        for m in _NUM.finditer(clause):
            x = float(m.group(0).replace(",", "") or 0)
            if any(abs(x * k - v) < 0.001 for k in (1, 1000)):
                before = clause[:m.start()]
                return bool(_PAST_VERB.search(before)) and not _AHEAD.search(clause) and not _LOOKS_ON.search(clause)
    return False


_GENERIC = {"our", "the", "this", "that", "overall", "entire", "whole", "total", "your", "its", "their", "my", "a", "any", "each", "every",
            "company", "consolidated", "standalone", "same", "core", "main", "other", "new", "existing", "current", "whole", "combined", "of", "in", "and"}
_SEGMENT = re.compile(r"\b([A-Za-z][\w\-&]*(?: [A-Za-z][\w\-&]*)?) (?:business|segment|division|vertical|brand|category)\b", re.I)


def segment_of(g: dict) -> str | None:
    """The business a target is about when it isn't the whole company ("30-50% growth in enterprise business"): the reported numbers are
    the company's, so they can't settle it."""
    given = str(g.get("segment") or "").strip()
    if str(g.get("scope") or "").lower() == "segment" and given:
        return given[:60]
    if str(g.get("scope") or "").lower() == "company":
        return None
    for m in _SEGMENT.finditer(f"{g.get('what') or ''}. {g.get('quote') or ''}"):
        words = [w for w in m.group(1).split() if w.lower() not in _GENERIC]
        if words:
            return " ".join(words)[:60]
    return None


# R212: what a filed total can't settle, read from the target's own line
_A_SHARE = re.compile(r"\bper (?:diluted |common )?share\b|\ba share\b|\bEPS\b", re.I)
_ADJUSTED = re.compile(r"\bnon[- ]?gaap\b|\badjusted\b|\borganic\w*|\bcomparable\b|\bcurrency[- ]neutral\b|\bconstant[- ]currency\b|\bcore (?:eps|earnings|profit|ffo|operating)\b|"
                       r"\bunderlying\b|\bexcluding\b|\bperformance margin\b", re.I)
_FFO = re.compile(r"\bffo\b|\bdividends?\b", re.I)
_REPORTED = re.compile(r"\bcomparable to\b|\bnot adjusted\b", re.I)
_VOLUME = re.compile(r"\b(aum|assets under management|loan book|order (?:book|inflow|intake)s?|volumes?|deposits?|advances|bookings|backlog|arr)\b", re.I)
_MEASURE = re.compile(r"\b(?:net )?(?:revenues?|sales|top ?line|turnover|capex|capital (?:expenditures?|investments?|spending)|(?:expected )?investments?)\b", re.I)
_PLAIN = set("""total net gross overall consolidated consolidate company companys group groups full year years yearly annual annually quarter quarters quarterly half first second
third fourth fiscal fy calendar next this last current coming the a an of in for and to its our their on about around approximately roughly at least more than over up down low mid high
single double digit digits teens percent worldwide global reported standalone gaap operating operational expected expects expect target targeted targets guidance guided guide outlook
forecast projected planned plans plan aim aims strong robust healthy steady sustained profitable medium long near short term revenue growth grow growing increase range corridor
january february march april may june july august september october november december spring summer autumn fall winter reach achieve deliver delivering cross crossing maintain
continue continued incremental additional cumulative average cagr compound rate by with as per management managements will be is are q1 q2 q3 q4 h1 h2 usd inr rs crore million billion
income new record capital organic adjusted comparable non yoy between each every from through towards toward closer rest remainder remaining same both""".split())


def per_share(g: dict) -> bool:
    """A target for each share: an amount of a few dollars or rupees, or growth in it. No filed total settles it (UnitedHealth's "$24.65 to $25.15 per share"
    was set beside a profit of $12.1 bn and called met)."""
    if g.get("low") is None or not _A_SHARE.search(str(g.get("what") or "")):
        return False
    return g.get("metric") in ("profit_growth", "revenue_growth", "ebitda_growth") or g.get("unit") in ("million", "crore") and abs(float(g["low"])) < 1000


def part_of(g: dict, nums: dict) -> str | None:
    """The part of the company a revenue or spending target is about, from the words its own line puts before the measure ("FPL full-year capital
    investments", "Production & Precision Ag net sales", "Strategic capital revenue"): words that are neither plain ones nor the company's name."""
    if g.get("metric") not in ("revenue", "revenue_growth", "capex"):
        return None
    what = str(g.get("what") or "")
    m = _MEASURE.search(what)
    head = what[:m.start()] if m else ""
    own = {w.lower() for w in re.findall(r"[A-Za-z]+", " ".join(nums.get("names") or []))}
    words = re.findall(r"[A-Za-z][A-Za-z&]*(?:['’]s)?", head)
    left = [w for w in words if (b := re.sub(r"['’]s$", "", w).lower()) not in _PLAIN and b not in own and len(b) > 1]
    if not left or len(words) > 8 or len(left) > 4:
        return None                          # a whole sentence before the measure is no name
    if len(left) == 1 and left[0].islower():
        return None                          # one plain word this list doesn't have names no business
    return re.sub(r"['’]s\b", "", " ".join(head.split(left[0], 1)[1:2] and (left[0] + head.split(left[0], 1)[1]).split()[:len(left) + head.count("&")]))[:60].strip() or None


def out_of_reach(g: dict, nums: dict) -> str | None:
    """Why the company's filed totals can't settle a target that has a figure and a period, or None."""
    what = str(g.get("what") or "")
    if per_share(g):
        return WHY["share"]
    if g.get("metric") in ("other", "gross_margin", "roce"):
        return None
    if _ADJUSTED.search(what) and not _REPORTED.search(what):
        return WHY["adjusted"]
    m = _VOLUME.search(what)
    if m and g.get("metric") == "revenue_growth" and not re.search(r"\b(?:revenues?|sales|turnover|income)\b", what, re.I):
        return f"A target for {m.group(1) if m.group(1).isupper() else m.group(1).lower()}, which the reported revenue doesn't show."
    part = part_of(g, nums)
    return f"A target for one part of the company ({part}); the reported numbers are for the whole company." if part else None


def beaten(g: dict, dc: dict) -> bool:
    """Whether the result the company itself stated is at or above the target's low end, for a measure where more is better."""
    lo, a, what = g.get("low"), dc.get("actual"), str(g.get("what") or "")
    if lo is None or a is None or a < lo or not (a < 1000) == (lo < 1000):
        return False
    return g.get("metric") in (*(k for k in AMOUNTS if k != "capex"), *TOLERANCE, "gross_margin", "roce") or per_share(g) or bool(_FFO.search(what)) \
        or unit_of(g) == "%" and bool(re.search(r"\b(?:growth|margin|return)\b", what, re.I))


def in_millions(low, high, text: str) -> tuple:
    """R211: a dollar target given as its words write it in billions ("$5.0 to 5.5 billion", low 5) in millions, as the reported numbers are.
    Only a figure the words themselves put beside "billion"; one already in millions is not found there, so it is never raised twice."""
    def beside(v) -> bool:
        return v is not None and bool(re.search(rf"(?<![\d.,]){re.escape(f'{float(v):g}')}(?:\.0+)?\s?(?:(?:to|and|-|–)\s?\$?\s?\d[\d.,]*\s?)?(?:billion|bn)\b", text, re.I))
    k = 1000 if beside(low) or beside(high) else 1
    return tuple(None if v is None else v * k for v in (low, high)) if k > 1 and all(v is None or v < 1000 for v in (low, high)) else (low, high)


def with_figure(g: dict) -> dict:
    """Release 236 (Infosys: "free cash flows to be above 100% of net profit", kept as a plan with no figure): a percentage that both the target's own line
    and its quote state is its figure, whatever the reader of the call left out."""
    if g.get("low") is not None:
        return g
    both = [{(m.group(1) or m.group(3), m.group(2)) for m in _PCT_RANGE.finditer(str(g.get(k) or ""))} for k in ("what", "quote")]
    if len(both[0]) != 1 or both[0] != both[1]:
        return g
    lo, hi = next(iter(both[0]))
    return {**g, "low": float(lo), "high": float(hi) if hi else None, "unit": "%"}


_ASIDE = re.compile(r"\s*\((?:the )?(?:amounts?|figures?|units?) (?:is|are) in [^)]*\)", re.I)      # ov r1: the reader's own note on the unit, no word of the company's
_DOLLARS = re.compile(r"\$|\busd\b|\bdollars?\b", re.I)


def in_dollars(g: dict) -> bool:
    """ov r1: an amount in millions that its own words give in dollars."""
    return str(g.get("unit") or "") == "million" and bool(_DOLLARS.search(f"{g.get('what') or ''} {g.get('quote') or ''}"))


def fix(g: dict) -> dict | None:
    """One pulled-out target as management said it: its measure and unit read again from its own words, a percentage written as a
    percentage, nothing kept that isn't a target of the company's. Applied to a new read and to a card stored before (no second reading
    of the call needed), so it must give the same answer when applied twice. None: not a target."""
    if not is_target(g):
        return None
    text = f"{g.get('what') or ''} {g.get('quote') or ''}"
    g = with_figure(g)
    unit = unit_of(g)
    metric = kind_of(str(g.get("metric") or "other"), unit, text, g)
    metric = "other" if a_unit(g) else as_amount(metric, unit, str(g.get("what") or ""))
    low, high = g.get("low"), g.get("high")
    if unit in ("%", "") and metric in (*TOLERANCE, "gross_margin", "roce", "other") and low is not None:
        low, high = rescale(low, high, text)
    if unit == "million":
        low, high = in_millions(low, high, text)
    seg = segment_of(g)
    line = spoken_away(str(g.get("what") or "")) if raw_line(g) else str(g.get("what") or "")
    line = _NOTE.sub("", _ASIDE.sub("", line)).strip()
    if line and line != g.get("what"):
        g = {**g, "what": line}
    return {**g, "metric": metric, "low": low, "high": high, "unit": unit, **({"segment": seg} if seg else {})}


# ---------- periods ----------
def _fy(s: str) -> int | None:
    n = int(s)
    return 2000 + n if n < 100 else n if 2000 <= n <= 2100 else None


def fy_of(d: date, fye: int = 3) -> int:
    """The financial year a date falls in, named by the year it ends: with India's year ending in March (fye 3),
    2025-08-10 is FY26; with Apple's ending in September (fye 9), 2025-10-15 is FY2026."""
    return d.year + 1 if d.month > fye else d.year


def _month_end(y: int, m: int) -> date:
    import calendar as cal
    return date(y, m, cal.monthrange(y, m)[1])


def quarter_after(d: date, fye: int = 3, step: int = 0) -> dict:
    """The fiscal quarter `d` falls in (step 0), or the one `step` quarters later, as a period."""
    fy = fy_of(d, fye)
    months_into = (d.month - fye - 1) % 12            # 0 for the first month of the fiscal year
    q = months_into // 3 + step
    return {"kind": "Q", "fy": fy + q // 4, "q": q % 4 + 1}


def parse_period(text: str | None, said: date | None = None, fye: int = 3) -> dict | None:
    """'FY26', 'FY2025-26', 'Q2 FY26', '2QFY26', 'Q2FY2026' → {"kind": "FY"|"Q", "fy": 2026, "q": 2}. With the call date,
    'this year' / 'current fiscal' / 'next year' are resolved too."""
    raw = str(text or "").lower()
    if said is not None:
        if re.search(r"\b(?:next|coming|following) (?:fiscal |financial )?quarter\b", raw):
            return quarter_after(said, fye, 1)
        if re.search(r"\b(?:this|current) (?:fiscal |financial )?quarter\b", raw):
            return quarter_after(said, fye, 0)
        if re.search(r"\bnext (?:financial |fiscal )?year\b|\bnext fiscal\b", raw):
            return {"kind": "FY", "fy": fy_of(said, fye) + 1}
        if re.search(r"\b(?:this|current) (?:financial |fiscal )?year\b|\b(?:this|current) fiscal\b", raw):
            return {"kind": "FY", "fy": fy_of(said, fye)}
    s = re.sub(r"\s+", "", str(text or "").upper())
    m = re.search(r"(?:Q([1-4])|([1-4])Q)FY'?(\d{2,4})(?:[-/](\d{2,4}))?", s)
    if m:
        fy = _fy(m.group(4) or m.group(3))
        return {"kind": "Q", "fy": fy, "q": int(m.group(1) or m.group(2))} if fy else None
    m = re.search(r"FY'?(\d{2,4})(?:[-/](\d{2,4}))?", s) or re.search(r"(20\d\d)[-/](\d{2,4})", s)
    if m:
        fy = _fy(m.group(2) or m.group(1))
        return {"kind": "FY", "fy": fy} if fy else None
    return None


def period_end(p: dict, fye: int = 3) -> date:
    """The last day of a financial year or quarter, for a year ending in month `fye`."""
    months_before = 0 if p["kind"] == "FY" else 3 * (4 - p["q"])
    m = fye - months_before
    y = p["fy"]
    while m <= 0:
        m, y = m + 12, y - 1
    return _month_end(y, m)


def period_label(p: dict) -> str:
    return f"FY{p['fy'] % 100:02d}" if p["kind"] == "FY" else f"Q{p['q']} FY{p['fy'] % 100:02d}"


def _table_label(p: dict, fye: int = 3) -> str:
    """The column label the fundamentals tables use: 'Mar 2026', 'Sep 2025' (the month the period ends)."""
    return period_end(p, fye).strftime("%b %Y")


# ---------- the AI read ----------
def _f(v):
    try:
        f = float(str(v).replace(",", ""))
        return f if abs(f) < 1e7 else None
    except (TypeError, ValueError):
        return None


def clean(d: dict, labels: dict, texts: dict | None = None, fye: int = 3, voice: str | None = None) -> list[dict]:
    """`texts` (label → full text) checks each quote really is in the call it's credited to. `voice` (the company's name):
    a call's quote must be management speaking about the company (see ours)."""
    out = []
    for g in (d.get("guidance") or [])[:15]:
        if not isinstance(g, dict):
            continue
        label = str(g.get("source") or "").strip().upper()
        src = labels.get(label)
        what = str(g.get("what") or "").strip()
        if not src or not what:
            continue                                    # every promise must come from a call we read
        if texts is not None and not quote_found(str(g.get("quote") or ""), texts.get(label, "")):
            continue                                    # the quote isn't in that call: treated as made up
        if voice is not None and not ours(str(g.get("quote") or ""), voice):
            continue                                    # not the company's own target (DD-050)
        said = date.fromisoformat(src["at"][:10])
        per = parse_period(g.get("period"), said, fye) or parse_period(g.get("what"), said, fye)
        metric = str(g.get("metric") or "other").lower().replace(" ", "_")
        metric = metric if metric in METRICS else "other"
        low, high = _f(g.get("low")), _f(g.get("high"))
        if low is None and high is not None:
            low, high = high, None
        if low is not None and high is not None and high < low:
            low, high = high, low
        if metric != "other" and low is None:
            metric = "other"
        if per and period_end(per, fye) <= said:
            continue                                    # said after the period ended: a result, not a promise
        row = fix({**g, "metric": metric, "low": low, "high": high, "what": what, "quote": str(g.get("quote") or "")})
        if row is None:
            continue                                    # an analyst's question or a statement about the past: not a target
        out.append({"metric": row["metric"], "low": row["low"], "high": row["high"], "unit": row["unit"], "period": period_label(per) if per else None,
                    "what": what[:200], "quote": str(g.get("quote") or "")[:300], "said_at": src["at"],
                    "source": {"title": src["title"], "at": src["at"], "url": src["url"]}, **({"segment": row["segment"]} if row.get("segment") else {})})
    return out


# ---------- numeric guidance read from the words themselves (no AI): a release's or call's outlook sentence ----------
_METRIC_WORDS = [("net_margin", re.compile(r"\b(?:net|pat) margins?\b", re.I)), ("gross_margin", re.compile(r"\bgross margins?\b", re.I)),
                 ("margin", re.compile(r"\b(?:ebitda|operating|ebit) margins?\b|\bmargins?\b", re.I)),
                 ("revenue_growth", re.compile(r"\b(?:revenue|sales|top ?line|turnover)\b[^.%]{0,40}\b(?:growth|grow|grew|increase)\b|\b(?:growth|grow)\b[^.%]{0,30}\b(?:revenue|sales|top ?line)\b", re.I)),
                 ("ebitda_growth", re.compile(r"\b(?:ebitda|operating profit|operating income|ebit)\b[^.%]{0,40}\b(?:growth|grow|increase)\b", re.I)),
                 ("profit_growth", re.compile(r"\b(?:profit|pat|earnings|net income)\b[^.%]{0,40}\b(?:growth|grow|increase)\b", re.I)),
                 ("roe", _ROE_WORDS)]
_PCT_RANGE = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:%|per ?cent)?\s*(?:-|–|—|to|and)\s*(\d{1,3}(?:\.\d+)?)\s*(?:%|per ?cent)|(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*(?:%|per ?cent)", re.I)
_PM = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s*(billion|million|bn|mn)\b[^.]{0,40}?(?:plus or minus|\+/-|±)\s*(\d+(?:\.\d+)?)\s*%", re.I)
_CAPEX = re.compile(r"\bcapex\b|capital expenditures?|capital spending", re.I)
_AMOUNT = re.compile(r"(?:rs\.?|inr|₹|\$)\s?(\d[\d,]*(?:\.\d+)?)\s*(crore|cr|billion|million|bn|mn)\b", re.I)
_QWORD = {"first": 1, "second": 2, "third": 3, "fourth": 4}
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z₹$\"'(])")
_FY_SAID = re.compile(r"\bfiscal(?: year)?\s*'?(20\d\d|\d\d)\b|\bFY\s?'?(20\d\d|\d\d)\b", re.I)
_Q_SAID = re.compile(r"\b(first|second|third|fourth) quarter(?: of)?(?: (?:fiscal|the fiscal year|FY))?\s*'?(20\d\d|\d\d)?", re.I)
_NO_FIGURES = re.compile(r"\b(?:no|not)\b[^.]{0,30}\bguidance\b|\bdoes not (?:provide|give)\b|\bnot (?:provide|giving|give)\b", re.I)


def sentence_period(text: str, said: date, fye: int = 3) -> dict | None:
    """The period a sentence names: 'Q2 FY26', 'the second quarter of fiscal 2027', 'fiscal 2026', 'FY26', 'next quarter', 'next year'."""
    per = parse_period(text, said, fye)
    if per:
        return per
    m = _Q_SAID.search(text)
    if m:
        y = m.group(2)
        fy = _fy(y) if y else None
        if fy is None:                                 # "the fourth quarter": the next one of that number from the saying
            fy = fy_of(said, fye)
            if period_end({"kind": "Q", "fy": fy, "q": _QWORD[m.group(1).lower()]}, fye) <= said:
                fy += 1
        return {"kind": "Q", "fy": fy, "q": _QWORD[m.group(1).lower()]}
    m = _FY_SAID.search(text)
    if m:
        fy = _fy(m.group(1) or m.group(2))
        return {"kind": "FY", "fy": fy} if fy else None
    return None


def outlook_guidance(text: str, said: date, fye: int = 3, us: bool = False) -> list[dict]:
    """Numeric guidance found in a document's words with no AI: a sentence that looks ahead, names a measure and a figure (a percentage, a
    range, "$43.0 billion, plus or minus 2%", a capex amount) and a period. Each carries the sentence as its quote, so it is checked like any
    other target. A document that says it gives no guidance gives none."""
    out = []
    for raw in _SENTENCE.split(" ".join((text or "").split())):
        sent = raw.strip()
        if not 25 <= len(sent) <= 400 or not _AHEAD.search(sent) or _NO_FIGURES.search(sent):
            continue
        if _HISTORY.search(sent) and not _AHEAD.search(sent) or sent.endswith("?"):
            continue
        per = sentence_period(sent, said, fye)
        if not per or period_end(per, fye) <= said:
            continue
        base = {"period": period_label(per), "what": sent[:WORDS_KEPT], "quote": sent[:300]}
        m = _PM.search(sent)
        if m:                                           # "revenue is expected to be $43.0 billion, plus or minus 2%"
            v = float(m.group(1).replace(",", "")) * (1000 if m.group(2).lower() in ("billion", "bn") else 1)
            pm = float(m.group(3)) / 100
            metric = "revenue" if _REVENUE_WORDS.search(sent) else "other"
            out.append({**base, "metric": metric, "low": round(v * (1 - pm), 1), "high": round(v * (1 + pm), 1), "unit": "million"})
            continue
        if _CAPEX.search(sent):
            a = _AMOUNT.search(sent)
            if a:
                v = float(a.group(1).replace(",", ""))
                u = a.group(2).lower()
                v = v * 1000 if u in ("billion", "bn") else v
                out.append({**base, "metric": "capex", "low": v, "high": None, "unit": "million" if u in ("billion", "million", "bn", "mn") else "crore"})
            continue
        metric = next((k for k, rx in _METRIC_WORDS if rx.search(sent)), None)
        pm = _PCT_RANGE.search(sent)
        if not metric or not pm:
            continue
        low, high = (float(pm.group(1)), float(pm.group(2))) if pm.group(2) else (float(pm.group(3)), None)
        out.append({**base, "metric": metric, "low": low, "high": high, "unit": "%"})
    return out[:12]


def pick_calls(docs_list: list[dict], n: int = MAX_CALLS) -> list[dict]:
    """Up to n call transcripts spread over the look-back, so older promises (now checkable) are included."""
    calls = sorted([d for d in docs_list if d["kind"] == "transcript"], key=lambda d: d["at"], reverse=True)
    if len(calls) <= n:
        return calls
    return [calls[round(i * (len(calls) - 1) / (n - 1))] for i in range(n)]


class NoCalls(Exception):
    """No call transcript could be read: nothing to send to the AI, and nothing to charge for."""
    def __init__(self, problems: list[str]):
        super().__init__("no readable calls")
        self.problems = problems


PER_CALL = 16000            # characters of each call sent to the AI: the passages richest in guidance


def merge_guidance(read: list[dict], own: list[dict]) -> list[dict]:
    """The AI's targets plus those found in the words, a target both found once (same measure, period and low end)."""
    have = {(g["metric"], g["period"], g["low"]) for g in read}
    return read + [g for g in own if (g["metric"], g["period"], g["low"]) not in have]


def read_call(symbol: str, name: str, d: dict, text: str, ai) -> list[dict]:
    """One call, one AI request: small enough for the free models to read carefully."""
    labels, texts = {"S1": {"title": d["title"], "at": d["at"], "url": d["url"], "kind": d["kind"]}}, {"S1": text}
    excerpt = ranked_windows(text, GUIDANCE_WORDS, limit=PER_CALL)
    what = "earnings call transcript"
    head = (f"COMPANY: {name} ({symbol}, NSE)\nCALL DATE: {d['at'][:10]} (that is FY{fy_of(date.fromisoformat(d['at'][:10])) % 100:02d})\n\n"
            f"[S1] {what}: {d['title']}\n{excerpt}")
    raw = complete(GUIDANCE, head, gemini=ai[0], anthropic=ai[1], max_tokens=3000, kind="long")
    try:
        parsed = extract_json(raw)
    except AIError:
        parsed = {"guidance": salvage_items(raw, "guidance")}       # a reply cut off mid-list keeps what's complete
    # what the words themselves state (a figure, a period, a forward cue) is added to what the AI pulled out (ai117, 021)
    own = clean({"guidance": [{**g, "source": "S1"} for g in outlook_guidance(text, date.fromisoformat(d["at"][:10]))]}, labels, texts, voice=name)
    return merge_guidance(clean(parsed, labels, texts, voice=name), own)


def read(symbol: str, name: str, docs_list: list[dict], docs_api, ai, hosts: tuple[str, ...] = (), years: int = 2) -> dict:
    picked = pick_calls(docs_list, calls_for(years))
    rest = [d for d in docs_list if d["kind"] == "transcript" and d not in picked]
    out = {"guidance": [], "problems": [], "read": []}
    pairs = readable(docs_api, picked + rest, len(picked), out["problems"], hosts)
    # ai117 (021): results presentations hold the outlook too (a quarter's release, the CFO's commentary): the latest few are read as well
    decks = sorted([d for d in docs_list if d["kind"] == "presentation"], key=lambda d: d["at"], reverse=True)[:PRESENTATIONS]
    deck_pairs = readable(docs_api, decks, len(decks), out["problems"], hosts) if decks else []
    if not pairs:
        raise NoCalls(out["problems"])
    pairs.sort(key=lambda p: p[0]["at"], reverse=True)
    failed, last = 0, None
    for d, text in pairs:
        try:
            out["guidance"] += read_call(symbol, name, d, text, ai)
            out["read"].append({"kind": d["kind"], "at": d["at"], "title": d["title"]})
        except AIError as e:                     # one call the AI couldn't read mustn't sink the others
            failed, last = failed + 1, e
            out["problems"].append(unread(d["title"], e, "the AI couldn't read it this time"))
    if pairs and failed == len(pairs):
        raise last                               # none read: the endpoint reports busy (try later) or failed
    # the presentations are read for the outlook they state in words, no AI request (ai117, 021)
    for d, text in deck_pairs:
        labels = {"S1": {"title": d["title"], "at": d["at"], "url": d["url"], "kind": d["kind"]}}
        own = clean({"guidance": [{**g, "source": "S1"} for g in outlook_guidance(text, date.fromisoformat(d["at"][:10]))]}, labels, {"S1": text}, voice=name)
        out["guidance"] = merge_guidance(out["guidance"], own)
        out["read"].append({"kind": d["kind"], "at": d["at"], "title": d["title"]})
    settle(out, pairs + deck_pairs, ai, name, 3)
    out["years"] = years
    return out


# ---------- settling targets from what the company said later ----------
SETTLE = """You check whether a company's management delivered on targets it gave, using ONLY what the company itself
said LATER in the excerpts (later earnings calls, releases or presentations).
For each TARGET (id, what was promised, the target, the period), look for a later statement of the ACTUAL result for
that same measure and that same period. Return ONLY JSON:
{"results": [{"id": "T1", "actual": number, "met": true or false, "quote": "the exact words giving the actual result",
  "source": "S2"}]}
- Leave a target out when no excerpt states its actual result for that period. Never estimate or work one out.
- "quote" is copied word for word from the excerpt and contains the actual number.
- "actual" is that number, in the target's unit (a percentage as 14.5 for 14.5%; crore or million as written).
- "met" compares the actual with the target as it was promised: within a range, at least, at most, or about.
- A statement made BEFORE the period ended is not an actual result."""


def _numbers(text: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"-?\d[\d,]*(?:\.\d+)?", text or "")]


def settle(out: dict, pairs: list[tuple[dict, str]], ai, name: str, fye: int, today: date | None = None) -> None:
    """Targets whose period has ended, looked up in the documents filed after it: one AI request; a result counts
    only when its quote is really in that document, contains the number, and was said after the period ended."""
    today = today or ist_date()
    docs = sorted(pairs, key=lambda p: p[0]["at"])
    due = []
    for i, g in enumerate(out["guidance"]):
        per = parse_period(g.get("period"), None, fye)
        if not per or g.get("low") is None:
            continue
        end = period_end(per, fye)
        if end < today and any(d["at"][:10] > end.isoformat() for d, _ in docs):
            due.append((f"T{len(due) + 1}", i, end))
    if not due:
        return
    due = due[:15]
    labels, texts, parts = {}, {}, []
    words = sorted({w for _, i, _ in due for w in re.findall(r"[A-Za-z][A-Za-z\-]{3,}", out["guidance"][i]["what"])}
                   | {"actual", "achieved", "delivered", "reported", "grew", "came in", "year ended", "full year"})
    first_end = min(e for _, _, e in due)
    later = [(d, t) for d, t in docs if d["at"][:10] > first_end.isoformat()][-6:]
    for n, (d, text) in enumerate(later, 1):
        lab = f"S{n}"
        labels[lab], texts[lab] = d, text
        parts.append(f"[{lab}] {d['kind']} filed {d['at'][:10]}: {d['title']}\n{ranked_windows(text, words, limit=6000)}")
    lines = []
    for tid, i, end in due:
        g = out["guidance"][i]
        u = unit_of(g)
        tgt = f"{g['low']}" + (f" to {g['high']}" if g.get("high") is not None else "") + (
            " %" if u == "%" else " (money, in the company's currency units)" if u in ("crore", "million") or g["metric"] == "capex" else "")
        lines.append(f"{tid}: {g['what']} | target {tgt} | period {g['period']} (ended {end.isoformat()})")
    try:
        raw = complete(SETTLE, f"COMPANY: {name}\n\nTARGETS:\n" + "\n".join(lines) + "\n\nEXCERPTS:\n" + "\n\n".join(parts),
                       gemini=ai[0], anthropic=ai[1], max_tokens=2500, kind="long")
        try:
            got = extract_json(raw).get("results") or []
        except AIError:
            got = salvage_items(raw, "results")
    except AIError as e:
        out["problems"].append(unread("Checking targets against later documents", e, "didn't finish this time"))
        return
    ends = {tid: (i, end) for tid, i, end in due}
    for r in got:
        if not isinstance(r, dict) or r.get("id") not in ends or r.get("source") not in labels:
            continue
        i, end = ends[r["id"]]
        d, quote = labels[r["source"]], str(r.get("quote") or "")[:300]
        try:
            actual = float(r.get("actual"))
        except (TypeError, ValueError):
            continue
        if (d["at"][:10] <= end.isoformat() or not quote_found(quote, texts[r["source"]])
                or not any(abs(x - actual) < 0.051 for x in _numbers(quote)) or not isinstance(r.get("met"), bool)):
            continue                             # not after the period, not really said, or not the number quoted
        out["guidance"][i]["doc_check"] = {"actual": actual, "met": r["met"], "quote": quote,
                                           "source": {"title": d["title"], "at": d["at"], "url": d["url"]}}


# ---------- checking against the numbers ----------
def _ratio(a, b):
    return a / b * 100 if a is not None and b else None


def _actual(metric: str, per: dict, nums: dict) -> float | None:
    label = _table_label(per, nums.get("fye") or 3)
    if per["kind"] == "FY":
        rows = nums.get("years") or []
        idx = next((i for i, r in enumerate(rows) if r["year"] == label), None)
    else:
        rows = (nums.get("quarters") or []) if half_years.per(nums) == 3 else []          # a half-year settles no quarter's promise
        idx = next((i for i, r in enumerate(rows) if r["quarter"] == label), None)
    if idx is None:
        return None
    r = rows[idx]
    back = 1 if per["kind"] == "FY" else 4                                  # the year before; a quarter against the same quarter a year before
    prev = rows[idx - back] if idx >= back else None

    def ebitda(x):
        if x and x.get("op") is not None:
            return x["op"]
        return x["sales"] * x["opm"] / 100 if x and x.get("sales") is not None and x.get("opm") is not None else None
    if metric == "ebitda_margin":
        return r.get("opm")
    if metric in ("operating_margin", "pretax_margin"):
        return _ratio(r.get("op_income" if metric == "operating_margin" else "pbt"), r.get("sales"))
    if metric in ("operating_profit", "pretax_profit"):
        return r.get("op_income" if metric == "operating_profit" else "pbt")
    if metric in ("operating_profit_growth", "pretax_profit_growth"):
        k = "op_income" if metric == "operating_profit_growth" else "pbt"
        a0, a1 = (prev or {}).get(k), r.get(k)
        return (a1 / a0 - 1) * 100 if a0 and a0 > 0 and a1 is not None else None
    if metric in ("fcf", "fcf_conversion", "fcf_margin"):
        base = r.get("profit" if metric == "fcf_conversion" else "sales")
        return r.get("fcf") if metric == "fcf" else _ratio(r.get("fcf"), base) if base and base > 0 else None
    if metric == "net_margin":
        return _ratio(r.get("profit"), r.get("sales"))
    if metric == "roe":
        return r.get("roe") if per["kind"] == "FY" else None
    if metric == "capex":
        return r.get("capex") if per["kind"] == "FY" else None             # an amount, as reported for the year (DD-050)
    if metric in ("revenue", "profit"):
        return r.get("sales" if metric == "revenue" else "profit")
    if metric == "ebitda":
        return ebitda(r)
    if metric == "ebitda_growth":
        e0, e1 = ebitda(prev), ebitda(r)
        return (e1 / e0 - 1) * 100 if e0 and e0 > 0 and e1 is not None else None
    key = "sales" if metric == "revenue_growth" else "profit"
    p0 = prev.get(key) if prev else None
    return (r[key] / p0 - 1) * 100 if r.get(key) is not None and p0 and p0 > 0 else None


# why a target the reported numbers can't settle is left unsettled, in one short line
WHY = {"qualitative": "A plan, with no figure the reported numbers could settle.",
       "which_margin": "It doesn't say which margin it means (operating, EBITDA, net or gross), so it isn't set against any one of them.",
       "change": "A change in basis points, not a level: nothing filed to set it against.",
       "towards": "It said it would move towards this level, not that it would reach it in the period, so it isn't scored.",
       "multiple": "A multiple of another figure: nothing in the reported numbers to set it against.",
       "no_period": "No year or quarter was named, so there is no reported figure to set it against.",
       "gross_margin": "Gross margin isn't in the reported tables.",
       "roce": "Return on capital employed by year isn't in the reported tables.",
       "share": "An amount for each share; the reported numbers here are the company's totals.",
       "adjusted": "An adjusted measure of the company's own; the reported numbers are the figures as filed.",
       "bank": "A lender's margin and capex aren't in its reported tables."}


def check(g: dict, nums: dict, today: date | None = None) -> dict:
    """One promise against the numbers: met, missed, pending (not reported yet) or unchecked (not a number we have, with the reason)."""
    today = today or ist_date()
    g = fix(g) or g                  # the same reading of its words as a new read gets (a card stored before it was made)
    per = parse_period(g.get("period"))
    us = (nums.get("unit") or "").endswith("million")      # US filings, in dollars or a foreign filer's own currency
    money = "million" if us else "crore"
    unit = "million" if us and g.get("unit") == "crore" else g.get("unit") or ""
    unit = money if g["metric"] in AMOUNTS else "%" if g["metric"] in (*TOLERANCE, "gross_margin", "roce") else unit
    res = {**g, "actual": None, "result": "unchecked", "unit": unit, "label": "" if g["metric"] == "other" else METRICS.get(g["metric"], "")}
    if per_share(g) and unit in ("million", "crore"):
        res["each"] = True               # an amount for each share: the pages print it as one, never as millions
    dc = g.get("doc_check")
    if dc and not dc.get("met") and beaten(g, dc):
        dc = {**dc, "met": True}     # R212 (Coca-Cola's "2% to 3%", 4% delivered, and NextEra's $3.71 on "$3.45 to $3.70": "missed"): beating it is met, as below

    def undone(why: str, **extra):    # unsettled by the numbers; the company's own later statement of the result settles it, quote checked
        r = {**res, "why": why, **extra}
        return {**r, "actual": dc["actual"], "result": "met" if dc["met"] else "missed", "settled_by": dc, "why": None} if dc else r
    if g.get("low") is None:
        return undone(WHY["qualitative"], qualitative=True)
    if g.get("segment"):
        return undone(f"A target for one business ({g['segment']}); the reported numbers are for the whole company.")
    if g["metric"] == "other":
        return undone(WHY["multiple"] if g.get("unit") == "x" else WHY["change"] if g.get("unit") == "bps" else WHY["no_period"] if not per else "Not one of the measures in the reported numbers.")
    if g["metric"] in ("gross_margin", "roce"):
        return undone(WHY[g["metric"]])
    if not per:
        return undone(WHY["no_period"])
    if nums.get("bank") and g["metric"] in ("margin", "ebitda_margin", "operating_margin", "capex", "fcf", "fcf_conversion", "fcf_margin"):
        return undone(WHY["bank"])
    if g["metric"] == "margin":
        return undone(WHY["which_margin"])
    why = out_of_reach(g, nums)
    if why:
        return undone(why)
    if g["metric"] in MARGINS and per["kind"] == "FY" and _EXIT.search(f"{g.get('what') or ''}"):
        per = {"kind": "Q", "fy": per["fy"], "q": 4}      # Release 236: the margin it wants to leave the year with is the last quarter's
    a = _actual(g["metric"], per, nums)
    if g["metric"] in MARGINS and dc and a is not None and abs(a - dc["actual"]) > 0.5:
        a = None                         # R212 (Delta: 9.4% in its own release, 10.5% worked out here): the company's own statement of the margin it promised
    if a is None and dc:
        return undone("")
    if a is None:
        # quarterly results come out within ~45 days of the quarter, annual ones within ~60
        if (today - period_end(per, nums.get("fye") or 3)).days < 75:
            res["result"] = "pending"
            return res
        res["why"] = (f"{METRICS[g['metric']]} for {period_label(per)} isn't in the reported numbers we hold." if _held(per, nums)
                      else f"The reported numbers don't have {period_label(per)}.")
        return res
    res["actual"] = round(a, 1)
    how = measured(g["metric"], us)
    if how:
        res["measured"] = how
    # met: at the target or the range's low end, less the tolerance (beating it is met too)
    if g["metric"] == "capex":
        ok = g["low"] * 0.9 <= a <= (g.get("high") or g["low"]) * 1.1      # a spend target is a band: overspending misses it
    elif g["metric"] in AMOUNTS:
        ok = a >= g["low"] * (1 - AMOUNT_TOLERANCE)                         # at least the target (its low end), less rounding
    else:
        ok = a >= g["low"] - TOLERANCE[g["metric"]]
    if not ok and _TOWARDS.search(f"{g.get('what') or ''} . {g.get('quote') or ''}"):
        return {**res, "why": WHY["towards"]}
    res["result"] = "met" if ok else "missed"
    return res


_EXIT = re.compile(r"\bexit\b", re.I)
_TOWARDS = re.compile(r"\b(?:inch|mov|get|edg|climb|shift|work|progress|head)\w*\b[^.\d]{0,30}\b(?:closer|nearer|towards?)\b", re.I)


def kept_year(y: dict, us: bool) -> dict:
    """Release 236: a year as a stored page or a theme keeps it, in the shape `check` reads: with the operating profit after depreciation worked out from
    the lines it keeps (India), so a promise is settled by the same measure on every page. The capex amount isn't kept there, so none is made."""
    op, dep = y.get("op"), y.get("dep")
    return {**{k: y.get(k) for k in ("year", "sales", "profit", "opm", "roe", "op", "pbt")}, "capex": None, "fcf": None,
            "op_income": None if us or op is None or dep is None else round(op - dep, 2)}


def _held(per: dict, nums: dict) -> bool:
    """Whether the reported numbers have the period at all."""
    key = ("years", "year") if per["kind"] == "FY" else ("quarters", "quarter")
    return any(r.get(key[1]) == _table_label(per, nums.get("fye") or 3) for r in nums.get(key[0]) or [])


def measured(metric: str, us: bool) -> str | None:
    """Release 236: what a figure that isn't filed under this name was worked out from, for the card and the deck to say beside it."""
    if metric in ("operating_margin", "operating_profit", "operating_profit_growth"):
        return ("From the filed operating income." if us else
                "Worked out from the filed figures: operating profit after depreciation, before interest, other income and one-off items.")
    if metric in ("fcf", "fcf_conversion", "fcf_margin"):
        return "Worked out from the filed figures: cash from operations less capital spending" + (", as a share of net profit." if metric == "fcf_conversion"
                                                                                                  else ", as a share of sales." if metric == "fcf_margin" else ".")
    return "Before depreciation, interest and tax." if metric == "ebitda_margin" else None


SCORE_MIN = 5          # Release 236: settled targets a share of them met is worked out from; under it only the counts are given ("100% met" was one target)


def _dedupe(items: list[dict]) -> list[dict]:
    """The same target repeated on later calls counts once: the first time it was said, noting a later change."""
    first: dict[tuple, dict] = {}
    rest = []
    said = set()
    for g in sorted(items, key=lambda g: g["said_at"]):
        if g["metric"] == "other" or not g["period"]:
            k = (" ".join(str(g.get("what") or "").lower().split()), g.get("period"), g.get("low"), g.get("high"))
            if g.get("low") is None or k not in said:          # R212: the same line in two releases is one target
                rest.append(g)
            said.add(k)
            continue
        k = (g["metric"], g["period"])
        if k not in first:
            first[k] = {**g, "revised": None}
        elif (g["low"], g["high"]) != (first[k]["low"], first[k]["high"]):
            first[k]["revised"] = {"low": g["low"], "high": g["high"], "at": g["said_at"], "quote": g["quote"]}
    return sorted(list(first.values()) + rest, key=lambda g: g["said_at"], reverse=True)


def no_verdict_note(numeric: int, settled: int, pending: int, read: int) -> str | None:
    """The card says plainly why it has no verdict: no numeric guidance in what was read, or guidance none of whose period has been reported yet.
    None when at least one target is settled."""
    if settled:
        return None
    docs = f"the {read} documents read" if read > 1 else "the document read" if read else "the documents read"
    if not numeric:
        return f"No numeric guidance was found in {docs}: management gave no figure for a future period (or none that can be quoted)."
    if pending == numeric:
        return f"{numeric} numeric target{'s' if numeric != 1 else ''} found; none is for a period whose results are reported yet."
    return f"{numeric} numeric target{'s' if numeric != 1 else ''} found; the reported numbers don't have a figure to settle any of them."


def view(stored_card: dict | None, nums: dict, today: date | None = None) -> dict | None:
    if not stored_card:
        return None
    # a card read before the voice check keeps no remark about the economy as the company's target (DD-050); one read before targets were
    # read twice keeps no analyst's question or statement of the past (fix), and shows a percentage as management said it
    kept = [x for x in (fix(g) for g in stored_card.get("guidance") or [] if ours(str(g.get("quote") or ""))) if x]
    rows = [check(g, nums, today) for g in _dedupe(kept)]
    met = sum(r["result"] == "met" for r in rows)
    missed = sum(r["result"] == "missed" for r in rows)
    checked = met + missed
    plain = sum(r["result"] == "unchecked" and bool(r.get("qualitative")) for r in rows)
    numeric = sum(g.get("low") is not None for g in kept)
    return {"note": no_verdict_note(numeric, checked, sum(r["result"] == "pending" for r in rows), len(stored_card.get("read") or [])),
            "numeric": numeric, "rows": rows, "met": met, "missed": missed, "pending": sum(r["result"] == "pending" for r in rows),
            "unchecked": sum(r["result"] == "unchecked" for r in rows) - plain, "no_figure": plain,
            "score": round(met / checked * 100) if checked >= SCORE_MIN else None, "read": stored_card.get("read") or [],
            "problems": customer_problems(stored_card.get("problems")), "at": stored_card.get("at"), "years": stored_card.get("years") or 2}


# ---------- stored reads ----------
def _key(symbol: str) -> str:
    return f"deep:card:v3:{symbol}"   # v3: transcripts behind company-site links are read


def stored(symbol: str) -> dict | None:
    try:
        v = json.loads(db.get_setting(_key(symbol)) or "null")
    except (ValueError, TypeError):
        return None
    return v if isinstance(v, dict) and v.get("at") else None


def store(symbol: str, card: dict) -> dict:
    v = {**card, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ts": time.time()}
    db.set_setting(_key(symbol), json.dumps(v, ensure_ascii=False))
    return v


# ---------- US companies: guidance in earnings releases ----------
GUIDANCE_US = """You pull out the targets a US listed company's management gave in its earnings press releases: what they
said a number WOULD be for a future quarter or fiscal year. Examples: "revenue growth in the low double digits for
fiscal 2026", "operating margin of 30% to 31% in the fourth quarter", "capital expenditures of about $14 billion".
Return {"guidance": [{"metric": "revenue_growth | profit_growth | operating_margin | ebitda_margin | margin | net_margin | gross_margin | capex | fcf_conversion | other",
  "low": number or null, "high": number or null, "unit": "% | million | number",
  "period": "FY2026 or Q3 FY2026 (the company's own fiscal year)", "what": "the target in one short line",
  "quote": "short exact quote", "source": "S1"}]}
- Only forward-looking targets for a period that had NOT ended when the release was published. Not past results.
- Percentages are written as said: 20% is 20 (never 0.2). A net or GAAP margin is "net_margin", a gross margin "gross_margin".
- The company's fiscal year end and the release date are given. Turn "the fourth quarter", "next quarter", "the full
  year" and "fiscal 2026" into Qn FYyyyy or FYyyyy in the COMPANY'S fiscal year (named by the calendar year it ends in).
- An operating margin is "operating_margin", an adjusted or plain EBITDA margin "ebitda_margin"; use "margin" only when the release doesn't say
  which it means. A count (stores opened, people hired) is "other" with unit "number". Growth is year-on-year in %. Capex is in $ million ($1.2 billion is 1200).
- Revenue given as a dollar range (e.g. "$94 billion to $97 billion") is not a growth rate: use metric "other" with unit
  "million" and the amounts in $ million ($94 billion is 94000), so it can be checked against the reported revenue.
- A single figure goes in "low" with "high" null; a range fills both. "Low to mid single digits" is low 1, high 5.
- "quote" must be copied word for word from the excerpt, 6 to 25 words. Don't paraphrase it.
- Up to 12 items. "source" is the label of the excerpt it came from.
""" + RULES

GUIDANCE_WORDS_US = [r"outlook", r"guidance", r"expects?", r"anticipates?", r"forecast", r"fiscal (?:year )?20\d\d",
                     r"(?:first|second|third|fourth) quarter", r"full[- ]year", r"capital expenditures", r"margin", r"growth"]


def read_us(symbol: str, name: str, docs_list: list[dict], sec_api, ai, fye: int, years: int = 2) -> dict:
    """The report card's reads for a US company: up to six earnings releases (exhibit 99 of the 8-K) over two years,
    one AI request each, with periods in the company's own fiscal year."""
    releases = sorted([d for d in docs_list if d["kind"] == "earnings_release"], key=lambda d: d["at"], reverse=True)
    n = calls_for(years)
    if len(releases) > n:
        releases = [releases[round(i * (len(releases) - 1) / (n - 1))] for i in range(n)]
    out = {"guidance": [], "problems": [], "read": []}
    pairs = []
    for d in releases:
        try:
            url, text = sec_api.release_doc(d)
        except Exception as e:
            out["problems"].append(unread(f"{d['title'][:48]} {d['at'][:10]}", e))
            continue
        if len(text) >= 400:
            pairs.append(({**d, "url": url}, text))
    if not pairs:
        raise NoCalls(out["problems"] or ["No earnings release was found in the last two years."])
    month = date(2000, fye, 1).strftime("%B")
    failed, last = 0, None
    for d, text in pairs:
        said = date.fromisoformat(d["at"][:10])
        labels, texts = {"S1": {"title": d["title"], "at": d["at"], "url": d["url"], "kind": d["kind"]}}, {"S1": text}
        head = (f"COMPANY: {name} ({symbol}, US). Its fiscal year ends in {month}.\nRELEASE DATE: {d['at'][:10]} (in FY{fy_of(said, fye)})\n\n"
                f"[S1] earnings release: {d['title']}\n{ranked_windows(text, GUIDANCE_WORDS_US, limit=PER_CALL)}")
        try:
            raw = complete(GUIDANCE_US, head, gemini=ai[0], anthropic=ai[1], max_tokens=3000, kind="long")
            try:
                parsed = extract_json(raw)
            except AIError:
                parsed = {"guidance": salvage_items(raw, "guidance")}
            own = clean({"guidance": [{**g, "source": "S1"} for g in outlook_guidance(text, said, fye, us=True)]}, labels, texts, fye)
            out["guidance"] += merge_guidance(clean(parsed, labels, texts, fye), own)
            out["read"].append({"kind": d["kind"], "at": d["at"], "title": d["title"]})
        except AIError as e:
            failed, last = failed + 1, e
            out["problems"].append(unread(d["title"], e, "the AI couldn't read it this time"))
    if failed == len(pairs):
        raise last
    settle(out, pairs, ai, name, fye)
    out["years"] = years
    return out
