"""E: one line on each company: what it does, in words only (plan D10, RC6: descriptions picked by heuristics printed old names,
placeholders and cut text).

A blurb comes from the company's own words (its stored description: v1's own_line picks the sentence that says what it does) or, where
those say nothing usable, from a constrained AI answer (`prompt` / `from_ai`). Either way it is kept only when it passes every check:
- N1: no figure at all (no digit, not even a year, and no share said in words): a company line never carries a number;
- N2: no former name of any company in the theme, and not the company under an earlier name (theme_base.earlier_name, a short form of
  its current name aside) nor another company (theme_base.names_other, or a named subject sharing no word with its name);
- N3: whole sentences only: never cut, never an ellipsis, never a placeholder or markup;
- N4: grammar;
- no advice or forecast words (guide_primer's rules), at most LIMIT characters.
A company with no line that passes gets "" (the page says it has no description in its own words), never a half-line."""
from __future__ import annotations

import re

from ..contracts import ThemeModel
from . import text as T

LIMIT = 240
# a line that leans on one before it ("It also makes ...") is never a company's first line
_LEANS = re.compile(r"^(?:It|Its|They|Their|This|These|That|Those|He|She|Also|In addition|Additionally|Further|Furthermore|Moreover|Besides|"
                    r"The (?:company|group) also)\b", re.I)
_LEGAL = {"ltd", "limited", "inc", "incorporated", "corp", "corporation", "co", "company", "plc", "llc", "lp", "the", "and", "of", "&", "pvt",
          "private", "india", "holdings", "group"}
_SUBJECT = re.compile(r"^(.{2,80}?)\s+(?:is|are|was|has|have|operates|makes|manufactures|provides|offers|designs|develops|engages|engaged|,|\()", re.I)


def _words(t: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _LEGAL}


def _under_other_name(sentence: str, name: str) -> bool:
    """N2: the sentence opens on the company under a name it no longer has (theme_base.earlier_name), unless every word of that opening
    name is a word of its current one ("Adroit Industries" for Adroit Industries (India) Ltd is a short form, not an earlier name)."""
    from ...intel import theme_base as B
    if not B.earlier_name(sentence, name):
        return False
    m = _SUBJECT.match(sentence)
    if not m:
        return True
    return not (_words(m.group(1)) <= _words(name))


_SELF = {"we", "our", "bank", "firm", "trust", "reit", "partnership", "fund", "it", "they", "this", "entity", "issuer", "registrant"}


def _names_someone_else(sentence: str, name: str) -> bool:
    """N2: the sentence opens on a named subject none of whose words is in the company's name ("Vornado is a REIT" in Alexander's Inc's
    words); a subject that is the company itself ("The Company", "We", "The Bank") passes."""
    m = _SUBJECT.match(sentence)
    if not m or not m.group(1)[:1].isupper():
        return False
    subj = _words(m.group(1))
    if not subj or subj <= _SELF:
        return False
    return not (subj & _words(name)) and not any(w.isupper() and w.lower() in _words(name) for w in m.group(1).split())


def _without_name(s: str, name: str) -> str:
    if not name:
        return s
    for n in sorted({name, T.short_name(name)}, key=len, reverse=True):
        if n:
            s = re.sub(re.escape(n), " ", s, flags=re.I)
    return s


def _text_of(about) -> str:
    """A description as text: a stored profile may be a dict ({"profile": ...}) or its JSON."""
    import json
    if isinstance(about, str) and about.lstrip().startswith("{"):
        try:
            about = json.loads(about)
        except ValueError:
            return about
    if isinstance(about, dict):
        return str(about.get("profile") or about.get("description") or about.get("summary") or about.get("about") or "")
    return str(about or "")


def _sentences_ok(t: str, name: str, model: ThemeModel | None, limit: int) -> str:
    from ...intel import theme_base as B
    from ... import guide_primer as P
    keep = []
    for s in T.split_sentences(t):
        s = s.strip()
        if not s:
            continue
        s = s if s[-1:] in ".!?" else s + "."
        bare = _without_name(s, name)              # a name's own digits ("3M", "20 Microns") are no figure
        if re.search(r"\d", bare) or not T.figure_free(bare) or T.placeholder(s) or T.grammar(s) or P._advice_trade(s) or P.why_not(P._trade_words(bare)):
            continue
        if model is not None and T.former_name(s, model):
            continue
        if name and (B.names_other(s, name) or _under_other_name(s, name) or _names_someone_else(s, name)):
            continue
        if not keep and _LEANS.match(s):
            continue
        keep.append(s)
        if len(" ".join(keep)) >= limit:
            break
    out = ""
    for s in keep:
        nxt = (out + " " + s).strip()
        if len(nxt) > limit:
            break
        out = nxt
    return out


def from_words(about, name: str = "", model: ThemeModel | None = None, limit: int = LIMIT) -> str:
    """The company's own line (theme_base.own_line), whole and passing every check; "" when none does."""
    from ...intel import theme_base as B
    about = _text_of(about)
    if not about.strip() or about.startswith("From its own filings:"):
        return ""
    first = B.own_line(about, name)
    if first and not first.endswith("…") and B.own_words(first, name):
        got = _sentences_ok(first, name, model, limit)
        if got:
            return got
    return _sentences_ok(about, name, model, limit) if B.own_words(about, name) else ""


def prompt(name: str, layer: str, theme: str, about: str = "") -> tuple[str, str]:
    """(system, user) for one constrained AI line on a company: words only, current name, no figures, no advice."""
    system = ("You write one plain sentence, at most 25 words, on what a listed company does for a living. Use the company's current name "
              "exactly as given. No figures at all: no numbers, percentages, amounts, ranks or years. No opinion, advice or forecast. No other "
              "company's name. Return ONLY the sentence.")
    user = f"COMPANY: {name}\nPART OF THE THEME: {layer}\nTHEME: {theme}\nITS OWN WORDS: {str(about or '')[:600]}"
    return system, user


def from_ai(answer, name: str, model: ThemeModel | None = None, limit: int = LIMIT) -> str:
    """An AI line kept only when it passes every check and names the company by its current name, or no company at all."""
    t = re.sub(r"\s+", " ", str(answer or "")).strip().strip("\"'“”")
    if not t:
        return ""
    return _sentences_ok(t, name, model, limit)


def blurbs(model: ThemeModel, about: dict[str, str] | None = None, ai: dict[str, str] | None = None, limit: int = LIMIT) -> dict[str, str]:
    """{symbol: line} for every company in the model: its own words first, else its AI line, else ""."""
    about, ai = about or {}, ai or {}
    out = {}
    for s, mc in sorted(model.companies.items()):
        name = mc.company.name or s
        got = from_words(about.get(s), name, model, limit) or from_ai(ai.get(s), name, model, limit)
        out[s] = got
    return out


def problems(line: str, model: ThemeModel | None = None, name: str = "") -> list[str]:
    """Every narrative problem of one company line (N1-N4), as the gate reads it: the company's own name (its digits) set aside for N1."""
    out = T.problems(line, model, ai=False)
    if T.figures_in(_without_name(line, name)):
        out.insert(0, "N1 figures: " + ", ".join(T.figures_in(_without_name(line, name))[:3]))
    return out
