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


# ---------- weak lines (design round 1: the owner saw a person's biography as Apollo Hospitals' line) ----------
_HONORIFIC = re.compile(r"^(?:Mr|Mrs|Ms|Dr|Shri|Smt|Sri|Late|Prof|Sir)\.?\s", re.I)
_PERSON = re.compile(r"\b(?:renowned|visionary|founder|co-founder|founded by|chairman|chairperson|chairwoman|promoter of|born|architect of|"
                     r"pioneer of|his|her|he|she|himself|herself|son of|daughter of)\b", re.I)
_BOILER = re.compile(r"\b(?:(?:is|are)\s+(?:primarily\s+|mainly\s+)?(?:engaged\s+)?in\s+the\s+business\s+of|engaged\s+in\s+the\s+business|"
                     r"carries\s+on\s+(?:the\s+)?business|is\s+a\s+company\s+engaged\s+in|business\s+overview|company\s+overview|"
                     r"(?:is|are)\s+in\s+the\s+business)\b", re.I)
_VERBS = re.compile(r"\b(?:is|are|was|has|have|makes?|manufactures?|provides?|offers?|operates?|runs?|owns?|develops?|designs?|sells?|"
                    r"supplies|supply|produces?|builds?|trades?|deals?|distributes?|engaged|speciali[sz]es?|serves?|focuses|imports?|exports?|"
                    r"invests?|lends?|insures?|generates?|transmits?|mines?|refines?|processes|delivers?|manages?|holds?|leases?|rents?|"
                    r"acquires?|markets?|explores?|brews?|retails?|prints?|ships?|carries|transports?|treats?|tests?|grows?|processes|"
                    r"constructs?|executes?|installs?|maintains?|licenses?|publishes?|broadcasts?|hosts?|connects?|caters?|underwrites?)\b", re.I)
_SHORT_WORDS = 5
# round 2 (the coordinator: "Fortis Healthcare is a hospital." is not a line): "<name> is a(n) <kind> (company)" and nothing more
_ONLY_KIND = re.compile(r"(?:is|are)\s+(?:an?|the|one of the)\s+(?:[\w&'’\-]+\s*,?\s*){1,7}", re.I)


def weak(line: str, name: str = "") -> str:
    """Why a company's line is too weak to print ("" when it is a plain sentence on what the company does): a person's biography (an
    honorific, a person's role or pronoun, or an opening subject that is a person's name and not the company), a name or a list with no
    sentence (too few words, or no verb saying what it does), boilerplate ("is in the business of", "Business Overview:"), cut text, or
    a line that never says whose it is ("The company ...")."""
    t = re.sub(r"\s+", " ", str(line or "")).strip()
    if not t:
        return "no line"
    bare = _without_name(t, name).strip(" ,.")         # an honorific or an abbreviation inside the company's own name is its name
    lead = " ".join((T.split_sentences(bare) or [bare])[:2])
    hon = _HONORIFIC.match(bare)
    nxt = _words(re.sub(r"['’]s\b", "", bare[hon.end():] if hon else "").split(" ")[0])
    if hon and any(a.startswith(b) or b.startswith(a) for a in nxt for b in _words(name) if len(a) > 2 and len(b) > 2):
        hon = None                                       # "Dr. Agarwal's Health Care" is the company's name, not a person's title
    if hon or _PERSON.search(lead):
        return "a person's biography, not what the company does"
    m = re.match(r"^((?:[A-Z][a-z]+\.?\s){1,3}[A-Z][a-z]+),", t)
    if m and not (_words(m.group(1)) & _words(name)):
        return "opens on a person's name, not the company's"
    if _ONLY_KIND.fullmatch(bare.strip(" .")) and len(re.findall(r"[A-Za-z&]+", bare)) <= 9:
        return "only restates its industry, not what it runs or sells"
    if len(re.findall(r"[A-Za-z]+", bare)) < 3 or not _VERBS.search(bare):
        return "a name or a list, not a sentence on what the company does"
    if _BOILER.search(t):
        return "boilerplate ('in the business of'), not what the company does"
    if t[-1:] not in ".!?" or "…" in t or re.search(r"\b(?:etc|e\.g|i\.e)\.?$", t):
        return "cut or unfinished text"
    if re.match(r"^The\s+(?:company|group|firm|entity)\b", t, re.I) or re.match(r"^The\s+\w+\s+(?:verticals?|business(?:es)?)\s+of\s+the\s+company",
                                                                               t, re.I):
        return "never says whose line it is"
    return ""


_THE_COMPANY = re.compile(r"^The\s+(?:Company|company|Group|group)(?:['’]s)?\b")


def named(line: str, name: str) -> str:
    """A line that opens on "The Company" with the company's short name in its place (its own words, said of it by name)."""
    t = str(line or "").strip()
    m = _THE_COMPANY.match(t)
    if not m or not name:
        return t
    short = T.short_name(name)
    return short + ("'s" if m.group(0).endswith(("'s", "’s")) else "") + t[m.end():]


def _a(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


_NOUNS = ("provider", "providers", "manufacturer", "maker", "bank", "company", "producer", "operator", "distributor", "trader", "developer",
          "insurer", "lender", "reit", "trust", "retailer", "hospital", "hospitals", "fund", "exchange", "broker", "utility")


def plain(word: str) -> str:
    """A name in running text, in lower case but for its acronyms ("IT services", "private sector bank")."""
    return " ".join(x if len(x) > 1 and x.isupper() else x.lower() for x in str(word or "").strip().split())


def fallback(model: ThemeModel, sym: str) -> str:
    """A plain line from what the model holds for a company with no line of its own that is strong enough: its listed industry and its
    largest reported segment ("Apollo Hospitals Enterprise is a hospital company."); "" with no industry stored. No figure, its current
    name, never invented (the part it is in is said by the page it is printed on)."""
    mc = model.companies.get(sym)
    if mc is None:
        return ""
    short = T.short_name(mc.company.name or sym)
    ind = mc.company.industry_path[-1] if mc.company.industry_path else ""
    ind = plain(re.sub(r"^(?:Services|Retail|Wholesale)-|^Other\s+|\s*\(.*\)$", "", ind).replace("-", " ").strip())
    what = (f"{_a(ind)} {ind}" if ind.split()[-1:] and ind.split()[-1].lower() in _NOUNS else f"{_a(ind)} {ind} company") if ind else "a listed company"
    if not ind:
        return ""
    out = f"{short} is {what}"
    segs = [g for g in mc.company.segments if g.name and g.share_pct is not None]
    if segs:
        out += f"; its largest segment is {plain(max(segs, key=lambda g: g.share_pct).name)}"
    out += "."
    return out if not re.search(r"\d", _without_name(out, mc.company.name or sym)) and not T.placeholder(out) else ""


def blurbs(model: ThemeModel, about: dict[str, str] | None = None, ai: dict[str, str] | None = None, limit: int = LIMIT) -> dict[str, str]:
    """{symbol: line} for every company in the model: its own words first (each sentence in turn), else its AI line, each only when it is
    not weak (`weak`); else "" (round 2: a line that only restates the industry is weak, so `fallback` is no longer printed)."""
    about, ai = about or {}, ai or {}
    out = {}
    for s, mc in sorted(model.companies.items()):
        name = mc.company.name or s
        got = ""
        for cand in (from_words(about.get(s), name, model, limit), from_ai(ai.get(s), name, model, limit), *_each(about.get(s), name, model, limit)):
            cand = named(cand, name)
            if cand and not weak(cand, name) and not problems(cand, model, name):
                got = cand
                break
        out[s] = got        # round 2: no stand-in line from the industry (it only restated it); the page drops the card instead
    return out


_ABBR = re.compile(r"(?:\b(?:Dr|Mr|Mrs|Ms|Ltd|Inc|Co|Corp|No|Nos|St|Pvt|Bros|Jr|Sr|vs|approx|U\.S|e\.g|i\.e)|\b[A-Z])\.$")


def first_sentence(t: str) -> str:
    """The first sentence of `t`, an abbreviation's or an initial's full stop ("Dr.", "Ltd.", "C.") not taken for its end."""
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    for m in re.finditer(r"[.!?](?=\s+[A-Z“\"(])", t):
        if not _ABBR.search(t[:m.end()]):
            return t[:m.end()]
    return t


def _each(about, name: str, model, limit: int) -> list[str]:
    """Each sentence of the company's own words that passes the checks on its own, in order (the first line may be a biography and the
    second say what the company does)."""
    t = _text_of(about)
    if not t.strip() or t.startswith("From its own filings:"):
        return []
    out = []
    for sent in T.split_sentences(t)[:6]:
        got = _sentences_ok(sent, name, model, limit)
        if got:
            out.append(got)
    return out


def short(line: str, most: int = 170) -> str:
    """A line's first sentence when it is at most `most` characters, else the whole line when it is; "" otherwise (never cut)."""
    t = str(line or "").strip()
    first = first_sentence(t)
    if first and len(first) <= most:
        return first if first[-1:] in ".!?" else first + "."
    return t if len(t) <= most else ""


def problems(line: str, model: ThemeModel | None = None, name: str = "") -> list[str]:
    """Every narrative problem of one company line (N1-N4), as the gate reads it: the company's own name (its digits) set aside for N1."""
    out = T.problems(line, model, ai=False)
    if T.figures_in(_without_name(line, name)):
        out.insert(0, "N1 figures: " + ", ".join(T.figures_in(_without_name(line, name))[:3]))
    return out
