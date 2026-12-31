"""sweep198: another's stored words as the company engine prints them (a filing's name, a call's quote).

uncut: words the store kept cut, with an ellipsis at their end, printed to their last whole clause, and never to a word that wants another (whole_end). Used wherever another's words are
printed (docs/sections/base.quoted, flags/wording's quoted slots).
rejoined: words a PDF's text broke in two, put together again."""
from __future__ import annotations

import re

_CUT = re.compile(r"\s*(?:…|\.{3,})\s*$")
_CLAUSE_END = re.compile(r"[,;:]\s|\s[–—-]\s|\.\s")
CLAUSE_MIN = 24


def uncut(t: str) -> str:
    """Stored words that end in an ellipsis, as their last whole clause. The store cuts a long filing's name at a word and marks it "…"
    (AUROPHARMA's "... at Unit-IV of APL Healthcare Limited, a…"), and a call's quote can trail off ("... within the span of this
    year...": RELIANCE); a printed ellipsis is a cut the reader cannot see past (L1). The words before the last clause break (a comma,
    semicolon, colon, dash or full stop) when at least CLAUSE_MIN characters stand before it; else the words with the ellipsis taken
    off (the store cuts at a whole word). Words with no ellipsis at their end are returned as they are."""
    if not _CUT.search(t or ""):
        return t
    body = _CUT.sub("", t).rstrip()
    ends = [m.start() for m in _CLAUSE_END.finditer(body + " ") if m.start() >= CLAUSE_MIN]
    if ends:
        return whole_end(body[:ends[-1]].rstrip(" ,;:–—-"))
    return whole_end(body.rstrip(" ,;:–—-"))


# the words another word must follow, and the short forms that open one ("i.e", "viz", "no")
_JOINS = re.compile(r"(?:^|[\s,;:–—-]+)(?:and|or|of|the|a|an|for|in|to|with|by|on|at|from|its|their|which|that|is|are|was|were|such as|including|under|between|pursuant|i\.?e|e\.?g|viz|w\.?e\.?f)"
                    r"[\s,;:.–—-]*$", re.I)
_PAIRS = (("(", ")"), ("[", "]"), ("\u201c", "\u201d"))


def whole_end(t: str) -> str:
    """ov r32 (Vedanta's filings of its split: "Notice of the meeting of the equity shareholders to be held at", "'Change in the Corporate Office Address of ... of the
    Company i.e"): another's words that stop with no mark, on a word that wants another after it or inside a bracket or a quotation never closed, are printed to the
    last word that ends something. For a filing's title (a speaker does say "the plant we turned on"). Words that end on a full stop but "i.e.", and ones with nothing
    left before the join, are as they are."""
    was = t = str(t or "")
    if t.rstrip()[-1:] in (".", "!", "?") and not re.search(r"\b(?:i\.?e|e\.?g|viz|w\.?e\.?f)\.$", t.rstrip(), re.I):
        return was
    for _ in range(8):
        now = t.rstrip()
        for a, b in _PAIRS:
            if now.count(a) > now.count(b) and (i := now.rfind(a)) >= CLAUSE_MIN:
                now = now[:i].rstrip(" ,;:–—-")
        got = _JOINS.sub("", now)
        now = got if len(got.split()) >= 3 else now
        if now == t.rstrip():
            break
        t = now
    if t[:1] in "'\u2018" and not re.search(r"['\u2019](?:\W|$)", t[1:]) and len(t) > CLAUSE_MIN:          # a quotation mark that is never closed
        t = t[1:]
    return t if t.strip() else was


# the short words of the language, which stand alone; any other piece of one to three small letters beside its other half is a broken word
_SHORT = frozenset("""a i am an as at be by do go he if in is it me my no of oh ok on or re so to tv up us vs we act add age ago aid aim air all and any
are art ask ate bad bag bar bed big bit box boy bus but buy can cap car cut day did due end era far fee few fit fix for fun gas get got had has her him his
hit hot how its job key kit lab law let lot low man map may men met mid mix net new non nor not now off oil old one our out own par pay per pie pit pre put
ran raw red rid run saw say sea see set she sit six sub sum sun tax tea ten the tie tin tip too top try two use via war was way web who why win yes yet you""".split())


_SAID = frozenset(("expect", "expected", "believe", "confident", "guidance", "quarter", "momentum", "margins", "improve", "continue"))      # a call's own words


def _known(w: str, itself: bool = False) -> bool:
    from ..theme_engine.narrative.text import common_words
    w, known = w.lower(), common_words() | _SAID
    if itself:
        return len(w) >= 4 and w in known
    return len(w) >= 4 and (w in known or w + "s" in known or w + "ed" in known or w + "ing" in known or w[:-1] in known and w[-1:] == "s")


# two letters a PDF's font draws as one, as its text layer wrongly names them ("eƯorts", "acƟon")
_LIGATURES = {"Ư": "ff", "Ɵ": "ti", "Ʃ": "tt", "ƫ": "tti", "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
_LIGATURE = re.compile("(?<=[A-Za-z])[" + "".join(_LIGATURES) + "](?=[a-z]|\\b)|[ﬀﬁﬂﬃﬄ]")


def rejoined(t: str) -> str:
    """ov r1 (HDFC Life's calls: "as the ba se starts to kick in ... on a 2 -year CAGR basi s", "wit h our distribution partners"): a word the
    document's text broke in two is one word again where the two pieces make a word and one of them is none; a space before a comma, a full
    stop or the hyphen of "2-year" goes."""
    def broken(a: str, b: str) -> bool:
        if not (re.fullmatch(r"[A-Za-z]?[a-z]*", a) and re.fullmatch(r"[a-z]+", b)) or not a or min(len(a), len(b)) > 3:
            return False
        if any(x.lower() in _SHORT or min(len(a), len(b)) == 1 and _known(x, True) for x in (a, b)):          # "Company s", "S and P": a word stands there already
            return False
        return _known(a + b)
    out: list[str] = []
    for w in _LIGATURE.sub(lambda m: _LIGATURES[m.group(0)], str(t or "")).split(" "):
        bare = re.sub(r"[.,;:?!)]+$", "", w)
        if out and broken(out[-1], bare):
            out[-1] += w
        else:
            out.append(w)
    t = " ".join(out)
    return re.sub(r"(?<=\d) -(?=[a-z]{3})", "-", re.sub(r"(?<=\w) (?=[.,;](?:\s|$))", "", t))
