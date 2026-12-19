"""sweep198: another's stored words as the company engine prints them (a filing's name, a call's quote).

uncut: words the store kept cut, with an ellipsis at their end, printed to their last whole clause. Used wherever another's words are
printed (docs/sections/base.quoted, flags/wording's quoted slots)."""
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
        return body[:ends[-1]].rstrip(" ,;:–—-")
    return body.rstrip(" ,;:–—-")
