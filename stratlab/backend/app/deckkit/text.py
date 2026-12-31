"""Text rules (rm199: moved unchanged from deck.py and guide_deck.py): whole sentences and clauses (`sentences`, `whole_clause`, `_SENT`), a
company's name as printed (`clean_name`), the prose check that keeps a cause or advice out of a line (`prose_flag`, `CAUSE_WORDS`), and
whether a theme's name is a plural (`plural_name`)."""
from __future__ import annotations

import re


_SENT_END = re.compile(r"(?<![A-Z]\.)(?<!\b[A-Z])(?<!\bInc)(?<!\bINC)(?<!\bCorp)(?<!\bLtd)(?<!\bCo)(?<!\bco)(?<!\bPvt)(?<!\bNo)(?<!\bSt)(?<!\bDr)"
                       r"(?<!\bvs)(?<!\bU\.S)(?<!\bReg)(?<!\bRegs)(?<!\bSec)(?<!\bRs)(?<!\bMr)(?<!\bMs)(?<!\bMrs)[.!?](?= )")


def sentences(text: str, limit: int) -> str:
    """Whole sentences up to `limit` characters: never stops mid-sentence."""
    text = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", text or "")).strip()
    cut = text[:limit]
    if len(text) <= limit and text[-1:] in ".!?":
        return text
    # r63e (the live R62 Railroads deck: C.H. Robinson's line printed as "C.H. Robinson Worldwide, Inc.", its sentence ended at "Inc."): a
    # full stop after a legal form or an initial ends no sentence
    end = max((m.start() for m in _SENT_END.finditer(cut)), default=-1)
    if len(text) <= limit:                   # short: drop only a trailing half-sentence ("…East and Africa. It is")
        return text[:end + 1] if end > 0 else text
    if end > 0:                              # R35: the whole sentences that fit, however few (never a second one cut to "…monoclonal…")
        return cut[:end + 1]
    more = re.search(r"[.!?](?=\s|$)", text[limit:int(limit * 1.5)])
    if more:                                 # one sentence a little over the limit is said whole
        return text[:limit + more.end()]
    return _no_joiner(cut[:cut.rfind(" ")] if " " in cut else cut) + "…"


_CLAUSE_END = re.compile(r"[,;:](?=\s)|\s[–—-](?=\s)|\s(?=\()|(?<=\))(?=\s)")


_CLAUSE_LEAD = re.compile(r"\s(?:and|or|which|that|who|where|while|including|such as|as well as|along with|with|through|across|for)\s", re.I)


def whole_clause(text: str, limit: int) -> str:
    """A description for a table cell (m2, live R32 decks: "…(technical grade and formulations)…", "…aero-engines, avionics…"): the whole
    sentences that fit `limit` characters, as sentences() keeps them; where the first sentence alone is longer, its whole clauses that
    fit, the trailing clause dropped at the last comma, semicolon, colon, dash, bracket or joining word ("and", "including", "which"),
    with no ellipsis and no bracket left open."""
    got = sentences(text, limit)
    if not got.endswith("…"):
        return got
    text = re.sub(r"\[\d+\]", "", re.sub(r"\s+", " ", text or "")).strip()
    cut = text[:limit + 1]

    def closed(t: str) -> str:
        t = _no_joiner(t)
        while t.count("(") > t.count(")"):               # a bracket the cut left open goes with the clause it opened
            t = _no_joiner(t[:t.rfind("(")])
        # deck101 (the live R99 Alcoholic beverages deck: "… one of the leading alcoholic beverages manufacturers in India engaged", the
        # sentence cut after a word that needs what follows it, and no ellipsis): such a word goes with the clause it opened
        while _DANGLING.search(t) and len(_DANGLING.sub("", t)) >= 24:
            t = _no_joiner(_DANGLING.sub("", t))
        # ov r1 (UltraTech Cement: "to ₹3,000 crore in a 3-year [window]", "that you've announced, all [of that]"): a cut's tail that needs the next word
        t = _TAIL.sub("", t) if len(_TAIL.sub("", t)) >= 24 else t
        # ov r1 (TCS: "is expected to reduce margin by about 50 [basis points]", "to support the AI-led [transformation]"): a number goes with its unit
        rest = text[len(t):] if text.startswith(t) else ""
        if re.match(r"\s+[a-z]", rest) and len(_BARE.sub("", t)) >= 24:
            t = _no_joiner(_BARE.sub("", t))
        # ov r1 (Kite Realty: "... and redevelopment of high-quality, open-air[, grocery-anchored shopping centers]"): describing words go with their noun
        if re.match(r",\s+[a-z]+-[a-z]+\s+[a-z]|\s+[a-z]", rest) and len(_DESCRIBING.sub("", t)) >= 24:
            t = _no_joiner(_DESCRIBING.sub("", t))
        return t.rstrip(" ,;:-–—(")
    least = max(24, int(limit * 0.4))
    for at in sorted({m.start() for rx in (_CLAUSE_END, _CLAUSE_LEAD) for m in rx.finditer(cut)}, reverse=True):
        if re.match(r"\s(?:and|&)\s+[A-Z]", text[at:]) and re.search(r"[A-Z][\w'-]*$", text[:at]):
            continue                                     # ov r1 ("... approved by the U.S. Food [and Drug Administration]"): a name is not cut at its "and"
        kept = closed(text[:at])                         # the latest place a clause ends, or a new one is joined on
        if re.match(r"\s*(?:and|or)\s", text[at:], re.I) and re.search(r"\s(?:and|or|&)\s+[A-Za-z-]+$", kept):
            kept = closed(re.sub(r"\s(?:and|or|&)\s+[A-Za-z-]+$", "", kept))      # "…properties and Management [and Hospitality…]": the pair goes together
        if len(kept) >= least:
            return kept
    return closed(got[:-1])


_DANGLING = re.compile(r"\s+(?:engaged|involved|focused|located|based|headquartered|used|known|specialis(?:ed|ing)|specializ(?:ed|ing)|primarily|"
                       r"mainly|principally|predominantly|largely|operating|is|are|was|were|being|has|have|which|that|who)$", re.I)


_TAIL = re.compile(r"\s+(?:(?:in|over|within|by|for|of|during|under)\s+)?an?\s+[\w.]+-(?:year|month|quarter|week|day)$|,\s*(?:all|some|most|both|each|any|also|so|then)$", re.I)
_BARE = re.compile(r"\s+(?:(?:by|to|of|at|from|over|under|above|about|around|nearly|some|approximately|up)\s+)*[₹$]?\d[\d,.]*$|"
                   r"\s+(?:to\s+\w+\s+|(?:by|with|for|of|as|in|on|through)\s+)?(?:(?:an?|the|its)\s+)?[\w-]+-(?:led|driven|based|powered|enabled)$", re.I)
_DESCRIBING = re.compile(r"\s+(?:of|in|for|to|with|by|on|from|at)\s+(?:(?:the|its|an?)\s+)?[a-z]+-[a-z]+(?:,\s+[a-z]+-[a-z]+)+$")
_JOINER = re.compile(r"[\s,;:(–-]+(?:and|or|of|the|a|an|for|in|to|with|by|on|at|from|under|between|against|per|via|into|upon|its|their|&)$", re.I)


def _no_joiner(text: str) -> str:
    """A cut text never ends on a joining word ("Pharma and…", "listed as…" stays; "of the…" doesn't): the words before it."""
    text = text.rstrip(" ,;:-–(")
    while _JOINER.search(text):
        text = _JOINER.sub("", text).rstrip(" ,;:-–(")
    return text


# ---------- m2 (outside review of the live R32 decks): the text itself is checked before a deck is stored ----------
# a doubled word ("outside the the theme"), doubled punctuation ("Inc.. Revenue"), a space before punctuation ("metals , alloys") and a
# hyphen broken off its word ("aero -engines") are repaired on every slide, whatever wrote the sentence (a template, a company's own
# description, a headline), and each repair is logged and counted in the gate. Generic: fixed patterns, no list of sentences.
# n1 (the outside review of the live R33 decks: "Diodes Inc /del/" on a slide): a filer's state or editing token ("/DE/", "/del/", "/NEW/",
# "\\MD\\"), a double space and a trailing comma are taken out of every name, and so of every text a slide shows (tidy_text, clean_name)
NAME_FIXES = (
    (re.compile(r"\s*[/\\][A-Za-z]{2,5}[/\\](?=[\s,.;:)]|$)|^[/\\][A-Za-z]{2,5}[/\\]\s*"), "", "filing token in a name"),
    (re.compile(r"(?<=\S) {2,}(?=\S)"), " ", "double space"),
    (re.compile(r"\s*,\s*$"), "", "trailing comma"),
    # fix20 (the live R75 US Steel and metals and US Telecom decks: "Southern Copper Corp/", "America Movil Sab De CV/"): a lone "/" a filer's
    # name ends on, after its legal form or at the end of a name (stock_pages.strip_registration drops it at the source)
    # (never "Plywood Boards/ Laminates", an industry's own words: only a slash before punctuation, a figure or the end)
    (re.compile(r"\b(Corp|Inc|Co|Ltd|CV|Corporation|Company|Incorporated|Limited|plc|PLC|Holdings|Group|SA|NV|AG|SE|LP|LLC)(\.?)/"
                r"(?=[,;:.)]|\s*$|\s+[^A-Za-z\s])"), r"\1\2", "filing token in a name"),
    (re.compile(r"(?<=[A-Za-z.])\s*/$"), "", "filing token in a name"),
)


def clean_name(name) -> str:
    """A company's name as a slide shows it: no filer's state or editing token, double space or trailing comma (NAME_FIXES)."""
    t = str(name or "").strip()
    for rx, to, _ in NAME_FIXES:
        t = rx.sub(to, t)
    return re.sub(r"(?<=[A-Za-z])\((?=[A-Za-z])", " (", t).strip()          # ov r1: "First Custodian Fund(I)"


# ---------- R27: the publication gate ----------
# before a deck is stored, a checklist runs over its slides; a failing sentence or figure is dropped (never shipped) and logged, and the result
# (pass or fail per item, what was dropped) is stored with the deck and shown in Admin -> Decks and library (the owner's outside review of the R26 decks)
CAUSE_WORDS = re.compile(r"\b(?:because|driven by|due to|owing to|thanks to|as a result of|caused by|on the back of|led by|attributable to|"
                         r"explained by|reflects?|reflecting|one-off gains?|boosted by|dragged by|weighed (?:on|down) by)\b", re.I)


# a business that buys or sells goods is a fact, not advice. n1 (the outside review of the live R33 Metals deck: "turning metal they buy into
# pipes" dropped as advice): "buy", "sell" and "accumulate" are advice only as a recommendation ("buy the stock", "a buy", "should sell",
# "accumulate on dips", "buy now"); every other use of them is a company's own trade and is read past
_TRADE_ADVICE = re.compile(
    r"\b(?:should|must|to consider|consider|a|strong|rated|rating|upgraded to|downgraded to|time to)"
    r"\s+(?:not\s+)?(?:buy|sell|accumulate)\b(?!-)"
    r"|\b(?:buy|sell|accumulate)\s+(?:(?:the|its|this|these|their|more|some|our)\s+)?(?:shares?|stocks?|stakes?|positions?|rating|calls?|signals?|"
    r"now|on (?:dips|weakness|strength|declines)|the dips?|the rally|for the long term)\b"
    r"|^\W*(?:buy|sell|accumulate)\b(?!-|s\b)", re.I)


_TRADE_VERBS = re.compile(r"\b(?:buy|sell)(?:s|ing|ers?|-?backs?)?\b|\bsold\b|\baccumulat\w*", re.I)


_SENT = re.compile(r"(?<=[.!?])(?<! St\.)(?<! Ft\.)(?<! Mt\.)\s+(?=[A-Z0-9⟦(†–])")


def prose_flag(text: str) -> str | None:
    """Why a line of prose can't ship (R27): an inferred cause ("because", "driven by", "one-off gain") or a word that turns a fact into advice
    or a forecast (blog_research.advice_words, the newsletters' list); None when it can. "Sells", "buyback" describe a business, not advice."""
    m = CAUSE_WORDS.search(text or "")
    if m:
        return f"cause: {m.group(0)}"
    from ..blog_research import advice_words
    m = _TRADE_ADVICE.search(text or "")
    if m:
        return f"advice or forecast: {m.group(0).strip()}"
    bad = advice_words({"title": _TRADE_VERBS.sub("", text or "")})
    return f"advice or forecast: {bad}" if bad else None


_ONE_THING = re.compile(r"(?:ss|us|is|ics|as|news)$", re.I)


def plural_name(name: str) -> bool:
    """guide183 (the live guides' p2: "Private banks has 20 listed companies", "Hospitals has 78", "Textiles has 96"): whether a theme's name
    is a plural ("Private banks", "Utilities (Indian power, ...)", "NBFCs"), read from its last word before any bracket; a name ending in a
    word like "travel", "Electronics" or "Gas" is one thing."""
    head = re.sub(r"\s*\([^)]*\)\s*$", "", str(name or "")).strip()
    last = re.sub(r"[^A-Za-z]", "", head.split()[-1]) if head.split() else ""
    return len(last) > 2 and last[-1] in "sS" and not _ONE_THING.search(last)
