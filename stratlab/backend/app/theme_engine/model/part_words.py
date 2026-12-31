"""C: a part's own words, held to the companies counted in it (ov252, the live Gold miners deck: "Major gold producers ... mine and sell gold, with the
largest multi-mine gold producer alongside small exploration shells and a nuclear fuel supplier", over a part that counts Agnico Eagle alone).

A part's description is written once, of the companies its first map held; its companies are then checked one by one, and some leave. A sentence that
names a company the part doesn't count, by its name or as the one of its kind ("a nuclear fuel supplier", "one member is a trading conglomerate"), is cut
back to the words before it when those are a sentence, else left out; and so is any later sentence on what only that company does. Pure text work: a
kind is known by the words of the counted companies themselves (name, industry, segments, the evidence they were placed by)."""
from __future__ import annotations

import re

from ..universe import text as W

_ONE = (r"supplier|maker|producer|conglomerate|operator|company|firm|lender|bank|distributor|developer|manufacturer|miner|refiner|trader|provider|owner|insurer|"
        r"broker|retailer|builder|business|explorer|utility|carrier")
_KIND = re.compile(rf"\b(?:alongside|with|and|plus|including|as well as|mix of)\s+(?:a(?!\s+(?:few|number|lot|mix|range|share|smaller|handful)\b)|an|one)\s+((?:[\w-]+\s+){{1,5}}?(?:{_ONE}))\b|"
                   r"\bone (?:member|company|of them) is (?:a|an)\s+([^.,;]+)|\b([\w-]+)-focused\s+(?:members?|companies|company|firms?)\b", re.I)
_BARE = {"a", "an", "one", "single", "few", "pure", "play", "largest", "large", "small", "smaller", "bigger", "listed", "state", "multi", "major", "leading", "foreign",
         "unrelated", "member", "focused", "mix"} | {w for w in _ONE.split("|")}


def _content(t: str) -> set[str]:
    out = {W.stem(w) for w in re.findall(r"[A-Za-z]{3,}", t.replace("-", " ")) if w.lower() not in _BARE and w.lower() not in W.GENERIC}
    return out


def _sentences(t: str) -> list[str]:
    from ..narrative.text import split_sentences
    return [s.strip() for s in split_sentences(t) if s.strip()]


def _head(s: str, at: int) -> str:
    """The words of a sentence before its clause at `at`, when they are a sentence of their own on the part's companies; else ""."""
    cut = max(s.rfind(x, 0, at) for x in (",", ";", " - "))
    head = s[:cut].strip(" ,;") if cut > 0 else ""
    return head + "." if len(head.split()) >= 4 and re.match(r"(?:These|They|The|This layer|Companies|Producers|Makers|Banks|Firms)\b", head) else ""


_BARE_VERB = re.compile(r"^(Make|Sell|Provide|Operate|Build|Supply|Produce|Manufacture|Offer|Own|Run|Distribute|Develop|Refine|Generate|Extract|Mine|Install|Assemble) (?=[a-z])")


def with_subject(definition: str) -> str:
    """ov r1 ("Make adhesives, sealants, resins, masterbatches and plastic compounds ...", under a part's name): a part's words that begin with what its
    companies do read as an order to the reader; they are given their subject."""
    return _BARE_VERB.sub(lambda m: f"These companies {m.group(1).lower()} ", str(definition or ""))


def of_counted(definition: str, words: dict[str, str], others: list[str]) -> str:
    """`definition` without what it says of companies the part doesn't count. `words` {counted company: its own words}; `others`: the names of the
    theme's companies that are not counted in the part. Unchanged when the part counts none (nothing to hold it to)."""
    if not definition or not words:
        return definition
    have = [_content(x) for x in words.values()]
    names = [n for n in others if len(n) >= 4]
    out, gone = [], set()
    for s in _sentences(definition):
        hit = [m.start() for n in names for m in [re.search(rf"(?<!\w){re.escape(n)}(?!\w)", s)] if m]
        for m in _KIND.finditer(s):
            kind = _content(next(g for g in m.groups() if g))
            if kind and not any(2 * len(kind & h) >= len(kind) and kind & h for h in have):
                hit.append(m.start())
                gone |= {w for w in kind if not any(w in h for h in have)}
        if hit:
            s = _head(s, min(hit))
        if s and not (gone and _content(s) & gone):
            out.append(s)
    return " ".join(out) if out != _sentences(definition) else definition


_WHO = re.compile(rf"(?:{_ONE}|companie|utilitie)s$", re.I)


def held_items(items: list[str], words: dict[str, str]) -> list[str]:
    """A part's "Includes ..." list without the kinds of company it counts none of ("fuel suppliers"); goods and services stay as written."""
    if not items or not words:
        return items
    have = [_content(x) for x in words.values()]
    ok = lambda x: not _WHO.search(x.strip()) or not _content(x) or any(_content(x) & h for h in have)        # noqa: E731
    got = [x for x in items if ok(x)]
    return items if len(got) == len(items) else got
