"""E: words for the documents (plan 3.3: deck sentences, whole_clause, clip, short_label move here), the {slot} filling that puts the
model's numbers into rule-written text, and the narrative checks N1-N4 every surface and the gate run.

A template is text with slots; nothing else in it may be a figure:
- {agg:<id>}: any model id docs/refs.py resolves ("theme:ebitda:median", "theme:ebitda:series@Mar 2026", "co:TCS:roce", "header:prices_as_of");
  {agg:<id>|one|many}: a count and the noun it takes ("{agg:theme:members:count|company|companies}");
- {name:<SYM>}: a company's current name, from the model (never a former one: N2);
- {layer:<id>}: a layer's name; {theme}: the theme's name; {has} / {is} / {its}: the verb or pronoun the theme's name takes (N4).
`fill` returns the text as spans ([{"text"}, {"text", "ref", "value", "kind"}, {"text", "name"}]), or None when a slot's id has no plain value,
so a headline is always whole and never prints a dash for a number it was built around (N3).

Release 2 calls v1's sentence and prose rules (deck.sentences, whole_clause, prose_flag; guide_primer.numberless) rather than copying them,
so v1 and v2 read a sentence the same way while both run; release 3 moves their bodies here."""
from __future__ import annotations

import functools
import re
import weakref

from ..contracts import ThemeModel

SLOT = re.compile(r"\{(agg|name|layer):([^{}|]+)(?:\|([^{}|]*)\|([^{}|]*))?\}|\{(theme|has|is|its|Its)\}")
NUMBER_WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")


def number_word(n: int) -> str:
    """A small count in words (rule text never prints a digit of its own: N1)."""
    return NUMBER_WORDS[n] if 0 <= n < len(NUMBER_WORDS) else "many"
_PLACEHOLDER = re.compile(r"\{[^}]*\}|\[[^\]]*\]|\bTBD\b|\bTODO\b|\bXXX+\b|lorem ipsum|…|\.\.\.|<[^>]+>|\?\?|\bplaceholder\b", re.I)
# a program's empty value printed: matched in its own case only ("none of its plants" is English, "None" alone is not)
_EMPTY_VALUE = re.compile(r"(?<![\w-])(?:None(?! of\b)|null|NaN|nan|undefined|N/A|INSERT)(?![\w-])")
_PERIOD = re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (?:19|20)\d{2}\b")
_DATE = re.compile(r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) (?:19|20)\d{2}\b")
_DOUBLED = re.compile(r"\b([A-Za-z]{2,})\s+\1\b", re.I)
_DOUBLE_OK = {"had", "that", "very", "so", "no", "more", "many", "much", "far", "long"}
_A_AN = re.compile(r"\b(a|an)\s+([A-Za-z][\w-]*)", re.I)
_AN_CONSONANT = re.compile(r"^(?:eu|ewe|uni(?!n)|use|usu|uti|one|once|ure)", re.I)
_A_VOWEL = re.compile(r"^(?:hour|honest|honou?r|heir|[aeio]|u(?!ni|s|ti|re))", re.I)       # an acronym is read by its letters' names
_END_WORD = re.compile(r"\b(?:and|or|of|the|a|an|for|in|to|with|by|on|at|from|its|their|which|that|is|are|was|were|such as|including)$", re.I)


# ---------- words ----------
def sentences(text: str, limit: int) -> str:
    """Whole sentences up to `limit` characters (deck.sentences): never stops mid-sentence; "" when the first sentence alone is longer."""
    from ...deckkit import text as deck
    got = deck.sentences(text, limit)
    return "" if got.endswith("…") else got


def whole_clause(text: str, limit: int) -> str:
    from ...deckkit import text as deck
    return deck.whole_clause(text, limit)


# ov r1: what ends no sentence, though a full stop and a capital say so. One place for the theme's lines and the company's (docs/sections/base.sentences):
# a name's legal ending before a bracket ("Innodata Inc. (Nasdaq: INOD) is ..."), a title or a person's initials before a name ("Arthur J. Gallagher",
# "M/s. Lelon"), "U.S." before a name it is part of ("U.S. Food and Drug Administration", "U.S. GAAP")
_NO_END = re.compile(r"\b(?:Inc|Corp|Ltd|Co|plc|PLC|LLC|L\.P|N\.V|S\.A|U\.S|S\.E|A\.G)\.\s*$")
_TITLED = re.compile(r"\b(?:Mr|Mrs|Ms|Dr|Prof|St|Ste|No|Nos|vs|viz|Pvt|M/s)\.\s*$|"
                     r"(?:^|(?<!\d)\s)(?!U\.S|U\.K|N\.V|S\.A|B\.V|L\.P|A\.G|P\.C|D\.C|S\.E|A\.S|N\.A)[A-Z]\.(?:[A-Z]\.){0,3}\s*$")
_OF_US = re.compile(r"\bU\.S\.\s*$")
_US_NAMES = re.compile(r"(?:Food|Department|Government|GAAP|Treasury|Treasuries|Securities|Small Business|Army|Navy|Air Force|Dollar|Steel|Banc?\w*|Gold\w*|Federal|Congress|Virgin|"
                       r"Census|Postal|Nuclear|Customs|Patent|Supreme|Bankruptcy|District|Energy|Environmental|Centers|EPA|FDA|DOE|DoD|SEC|NRC|National|Geological|Physical|Coast|LNG)\b")


def ends_none(said: str, rest: str) -> bool:
    """Whether the full stop `said` closes on ends no sentence, `rest` being what follows it."""
    return bool(_NO_END.search(said) and rest[:1] == "(" or _TITLED.search(said) or _OF_US.search(said) and _US_NAMES.match(rest))


def split_sentences(text: str) -> list[str]:
    from ...deckkit import text as deck
    out: list[str] = []
    for s in (x.strip() for x in deck._SENT.split(re.sub(r"\s+", " ", str(text or "")).strip())):
        if s and out and ends_none(out[-1][-24:], s):
            out[-1] += " " + s
        elif s:
            out.append(s)
    return out


def join_and(xs) -> str:
    """int199: a list in a sentence: commas and one final "and" ("a, b and c"); when an item holds an "and" or a comma of its own
    ("offices and shops"), the items are set apart with semicolons ("households; offices and shops; and builders and projects"), so no
    item runs into the next."""
    xs = [str(x).strip() for x in xs or [] if str(x or "").strip()]
    if len(xs) <= 1:
        return xs[0] if xs else ""
    if any(re.search(r"\band\b|,", x) for x in xs):
        return f"{xs[0]}, and {xs[1]}" if len(xs) == 2 else "; ".join(xs[:-1]) + "; and " + xs[-1]
    return ", ".join(xs[:-1]) + " and " + xs[-1]


_SMALL_WORDS = frozenset({"a", "an", "and", "as", "at", "by", "for", "from", "in", "of", "on", "or", "the", "to", "with"})


def in_sentence(xs) -> list[str]:
    """fix200 (the live Cement guide: "Its main types: ordinary Portland Cement, portland Pozzolana Cement, portland Slag Cement"): items
    said inside a sentence keep their own capitals; an item's first letter goes to lower case only when the item is a plain common phrase
    ("Home builders" -> "home builders"). It keeps its capital when its first word is an acronym or has a capital after its first letter
    ("OPC", "Pan-India"), when the item is a name in title case (two or more words beyond the small ones and acronyms, each capitalised:
    "Ordinary Portland Cement", "Portland Slag Cement"; "Split AC" is a plain phrase), or when its first word is written with a capital inside any item of the list, so is a name
    ("Portland cement" beside "Ordinary Portland Cement")."""
    xs = [str(x).strip() for x in xs or [] if str(x or "").strip()]
    named = {w for x in xs for w in re.findall(r"[A-Za-z][\w-]*", x)[1:] if w[:1].isupper()}

    def one(x: str) -> str:
        words = re.findall(r"[A-Za-z][\w-]*", x)
        if not words or not words[0][:1].isupper():
            return x
        w0 = words[0]
        big = [w for w in words if w.lower() not in _SMALL_WORDS and not w.isupper()]       # an acronym ("AC") says nothing of the case
        # ov252: "R&D" and a place ("India formulations growth") are names too
        if any(c.isupper() for c in x.split()[0][1:]) or _PLACES.match(w0) or w0 in named or (len(big) >= 2 and all(w[:1].isupper() for w in big)):
            return x
        return x[:1].lower() + x[1:]
    return [one(x) for x in xs]


# the words of a theme's name that are names themselves, kept with their capital inside a sentence
_PLACES = re.compile(r"^(?:India|Indian|Indians|America|American|Americas|Europe|European|Asia|Asian|China|Chinese|Japan|Japanese|Korea|Korean|Mumbai|Delhi|"
                     r"Gulf|Texas|Florida|California|Permian|Bitcoin|Ethereum|Internet)$")


def theme_in_sentence(name: str) -> str:
    """R217: a theme's name inside a sentence: "Paper and Paperboard" -> "paper and paperboard" (the live guide's title read "How paper and
    Paperboard serves"), its acronyms, names with inner capitals and places kept ("IT services", "EPC contractors", "Indian pharma")."""
    def one(m):
        w = m.group(0)
        return w if any(c.isupper() for c in w[1:]) or _PLACES.match(w) else w[:1].lower() + w[1:]
    return re.sub(r"[A-Za-z][A-Za-z'&]*", one, str(name or ""))


def plural(name: str) -> bool:
    from ...deckkit.text import plural_name
    return plural_name(name)


# ---------- the checks (N1-N4) ----------
def figures_in(text: str) -> list[str]:
    """The figures a text states (N1): every digit run once years, periods ("Sep 2026"), dates and a rule's own number ("Section 234C") are
    set aside, and every share said in words ("two-thirds", "per cent")."""
    from ...deckkit import primer as P
    t = _DATE.sub(" ", _PERIOD.sub(" ", str(text or "")))
    t = P._YEAR.sub(" ", P._RULE_NO.sub(" ", t))
    got = re.findall(r"\d[\d,.]*", t)
    got += [m.group(0) for m in P._SHARE_WORDS.finditer(t)]
    return got


def without_name(text: str, name: str) -> str:
    """The text less the company's own name, whole or as it is called: the 2 of "Q2 Holdings" and the 66 of "Phillips 66" are no figures (Q2's own
    words had its whole deck refused under N1)."""
    for n in sorted({name or "", short_name(name) if name else ""}, key=len, reverse=True):
        if n:
            text = re.sub(re.escape(n), " ", text, flags=re.I)
    for w in {w.strip("(),.") for w in (name or "").split()}:
        if re.search(r"\d", w) and re.search(r"[A-Za-z]", w):          # ("F5", "L3Harris", "Q2" alone)
            text = re.sub(rf"(?<!\w){re.escape(w)}(?!\w)", " ", text, flags=re.I)
    return text


def figure_free(text: str) -> bool:
    return not figures_in(text)


def last_words(text: str, n: int = 8) -> str:
    """A text's last words, for a finding that says where a line was cut (" (“… to be held at”)"): the block's place alone never said which line."""
    w = str(text or "").split()
    return f" (“{'… ' if len(w) > n else ''}{' '.join(w[-n:])[-120:]}”)" if w else ""


def placeholder(text: str) -> str | None:
    """N3: a placeholder, markup, an ellipsis or text cut short; None when the text is whole."""
    t = str(text or "").strip()
    if not t:
        return None
    m = _PLACEHOLDER.search(t) or _EMPTY_VALUE.search(t)
    if m:
        return f"placeholder or cut text: {m.group(0)[:40]}"
    # a sentence closed by its full stop is whole ("... cannot pass them on."); a text that stops on a joining word without one was cut
    if t[-1:] not in ".!?" and _END_WORD.search(t.rstrip(" ,;:")) and len(t.split()) > 2:
        return f"ends on a joining word: {t.split()[-1]}"
    if t.count("(") != t.count(")"):
        return "a bracket left open"
    return None


# polish171: the counted nouns the documents print after a count, and a count of one printed with their plural ("1 companies") or one of
# several taking a plural verb ("1 of the 8 measures are not disclosed")
COUNT_NOUNS = ("companies", "parts", "measures", "banks", "lenders", "insurers", "hospitals", "tailwinds", "risks", "quarters", "years",
               "points", "issues", "members", "segments", "groups")
_ONE_PLURAL = re.compile(r"(?<![\d.,₹$+−-])\b1 (?:" + "|".join(COUNT_NOUNS) + r")\b")
_ONE_OF_ARE = re.compile(r"(?<![\d.,₹$+−-])\b1 of (?:the |its |their )?[\d,]+ \w+ (?:are|were|have|owe)\b")


def grammar(text: str, theme: str = "") -> str | None:
    """N4 (P1): a doubled word, "a" / "an" against the next word's sound, a sentence that starts in lower case, a count of one with a plural
    noun or one of several with a plural verb (polish171), or the theme's name with the wrong verb ("Private banks has")."""
    t = str(text or "").strip()
    if not t:
        return None
    m = _DOUBLED.search(t)
    if m and m.group(1).lower() not in _DOUBLE_OK:
        return f"doubled word: {m.group(0)}"
    for m in _A_AN.finditer(t):
        art, word = m.group(1).lower(), m.group(2)
        if word.isupper() and len(word) > 1:              # an acronym: by its first letter's name
            vowel = word[0] in "AEFHILMNORSX"
        else:
            vowel = bool(_A_VOWEL.match(word)) and not _AN_CONSONANT.match(word)
        if art == "a" and vowel:
            return f"\"a\" before a vowel sound: {m.group(0)}"
        if art == "an" and not vowel:
            return f"\"an\" before a consonant sound: {m.group(0)}"
    for s in split_sentences(t):
        if s[:1].islower():
            return f"a sentence starts in lower case: {s[:30]}"
    if m := _ONE_PLURAL.search(t):                          # polish171: "1 companies", "1 of the 8 measures are not disclosed"
        return f"a count of one with a plural: {m.group(0)}"
    if m := _ONE_OF_ARE.search(t):
        return f"one of several with a plural verb: {m.group(0)}"
    if theme:
        head = re.escape(re.sub(r"\s*\([^)]*\)\s*$", "", theme).strip())
        bad = r"(?:has|is|was)" if plural(theme) else r"(?:have|are|were)"
        for m in re.finditer(rf"\b{head}\s+{bad}\b", t):
            before = t[:m.start()].rstrip().split(" ")[-1] if t[:m.start()].strip() else ""
            if before[:1].isupper() and not re.search(r"[.!?:]$", before):
                continue                      # part of a longer proper name ("Apollo Hospitals is"), not the theme as subject
            return f"a {'plural' if plural(theme) else 'singular'} name with a {'singular' if plural(theme) else 'plural'} verb: {theme}"
    return None


def former_name(text: str, model: ThemeModel) -> str | None:
    """N2: a company's former name in the text (a name it no longer trades under), unless it is part of a current name also there."""
    t = str(text or "")
    for s, old in _former_of(model):
        if old in t and re.search(rf"(?<![\w&]){re.escape(old)}(?![\w&])", t):
            return f"former name of {s}: {old}"
    return None


_FORMER: list = [None, ()]          # us211: the last model's former names (a weak reference to it, [(symbol, former name)]), asked for each line


def _former_of(model: ThemeModel) -> tuple:
    ref, got = _FORMER
    if ref is None or ref() is not model:
        got = tuple((s, old) for s, mc in model.companies.items() for old in (str(x or "").strip() for x in mc.company.former_names or [])
                    if len(old) >= 3 and old.lower() not in (mc.company.name or "").lower())
        try:
            _FORMER[:] = [weakref.ref(model), got]
        except TypeError:                       # a stand-in that takes no weak reference: worked out each time
            pass
    return got


def problems(text: str, model: ThemeModel | None = None, theme: str = "", ai: bool = True) -> list[str]:
    """Every narrative problem of one text: N1 (AI text only), N2, N3, N4."""
    out = []
    if ai and figures_in(text):
        out.append("N1 figures: " + ", ".join(figures_in(text)[:3]))
    if model is not None and (w := former_name(text, model)):
        out.append("N2 " + w)
    if w := placeholder(text):
        out.append("N3 " + w)
    if w := grammar(text, theme):
        out.append("N4 " + w)
    return out


# ---------- slots ----------
_LEGAL_FORM = re.compile(r"[\s,]+(?:public (?:ltd|limited)(?: co(?:mpany)?)?|(?-i:S A|A S|N V|S p A)|"          # ov r1 ("Vodafone Group Public", "Turkcell Iletisim Hizmetleri A S")
                         r"ltd|limited|inc|incorporated|plc|llc|l\.?l\.?c|pvt|private|"
                         r"national association|"          # ov r1 ("Zions Bancorporation, National Association" on every title)
                         r"S\.?A\.?B\.?(?:\s+de\s+C\.?V)?|S\.?A\.?\s+de\s+C\.?V|(?-i:N\.?V|S\.?A|S\.?E|A\.?G|S\.?p\.?A|GmbH|B\.?V|AB|ASA|Oyj|KGaA|Tbk|Bhd|L\.?P))\.?,?$", re.I)
_CORP_WORD = re.compile(r"[\s,]+(corporation|corp|company|co)\.?,?$", re.I)
_SMALL = {"and", "of", "the", "for", "in", "on", "at", "to", "&"}


# ov r1 ("Cleveland-cliffs", "Xtra-gold Resources"): each half of a double name has its capital, but for a prefix ("Co-operative") and a joining word
_HYPHENED = re.compile(r"\b(?!(?:Co|Re|Pre|Non|Sub|Anti|Semi|E)-)([A-Z][\w.&']+-)(?!(?:and|of|the|for|in|on|at|to|de|du|la|le|n|un|ichi)\b)([a-z])(?=[a-z]{2})")


def _halves(name: str) -> str:
    if re.search(r"(?<![\w-])(?!(?:and|of|the|for|in|on|at|to|de|du)\b)[a-z]{3,}", name):
        return name                                      # words in small letters: a phrase, not a name ("Mini-mill steel, pipe and alloy makers")
    return _HYPHENED.sub(lambda x: x.group(1) + x.group(2).upper(), name)


def _cased(name: str) -> str:
    """A name filed all in capitals in ordinary case ("MICROSOFT CORP" -> "Microsoft Corp"); short words that are acronyms (KLA, NVE, IBM)
    and any name with a lower-case letter stay as filed."""
    from ...stock_pages import _IN_ACRONYMS, _KEEP_UPPER, _SPELLED, _WORDS3, _squash, as_written, spellings
    name = re.sub(r"\b[A-Z](?:\.[a-z])+\.", lambda x: x.group(0).upper(), name)          # ov r1 ("E.w. Scripps"): initials are capitals
    name = _halves(name)
    if re.search(r"[a-z]", name):
        return as_written(name) or name         # ov252: "Eog Resources", "Crisil": the one table of the names companies write their own way
    own = spellings()                       # Release 227: a word the US market list spells its own way ("Lam Research", "Eli Lilly", "AbbVie")
    out = []
    for i, w in enumerate(name.split(" ")):
        core = re.sub(r"[^A-Za-z]", "", w)
        if core in _SPELLED:                    # ov252: "Nvidia" beside the pages' "NVIDIA", "Icici Bank", "NNN Reit"
            out.append(w.replace(core, _SPELLED[core]))
        elif core in _KEEP_UPPER or core in _IN_ACRONYMS:
            out.append(w)
        elif i and core.lower() in _SMALL:
            out.append(w.lower())
        elif i and core.lower() in ("inc", "ltd", "corp", "co", "llc", "plc"):
            out.append(w[:1] + w[1:].lower())
        elif len(core) >= 3 and re.search(r"[a-z]", own.get(_squash(w), "")):
            out.append(w.replace(core, own[_squash(w)]) if core.isalpha() and core in w else own[_squash(w)])
        elif len(core) == 3 and core in _WORDS3 and len(name.split(" ")) > 1:          # ov252: "PAN American Silver", "MID Penn", "RED River"
            out.append(w[:1] + w[1:].lower())
        elif len(core) >= 4 and core.isalpha() and re.search(r"[AEIOU]", core[1:]):     # "DATA", "NVIDIA"; "HDFC", "IBM" stay
            out.append(w[:1] + w[1:].lower())
        else:
            out.append(w)
    t = _halves(" ".join(out))
    return as_written(t) or t


def _wordy(t: str) -> int:
    """How many words of two letters or more `t` has."""
    return len(re.findall(r"[^\W\d_]{2,}|\w*\d\w*", t))


@functools.lru_cache(maxsize=4096)          # us211: a theme's names, each read against every other's (D10): pure in the name
def short_name(name: str) -> str:
    """A company's name as the pages print it (round 4, the coordinator: "Birla" for Birla Corporation): its legal form left off ("Ltd",
    "Inc", "N.V."), "Corporation", "Corp" or "Company" left off only when at least two words of the name remain ("Indian Oil", never a bare
    family or group name: "Birla Corporation", "Welspun Corp", "Crypto Co" stay whole), or for a US-style filer whose one word is no
    ordinary English word ("Microsoft Corp" -> "Microsoft"; `_bare_ok`), initials closed up ("K C P Ltd" -> "KCP"), a name
    filed in capitals in ordinary case. Unambiguous by construction: never shorter than the words that name the company."""
    from ...deckkit import text as D
    full = re.sub(r"\s+", " ", D.clean_name(name or "")).strip()
    t = full
    while True:
        if re.search(r"\bthe [a-z]+ company\b[\s,]*(?:Inc|Ltd|Corp|PLC)?\.?$", t):
            t = re.sub(r"(?<=company)[\s,]+\w+\.?$", "", t)          # ov r1 ("TMC the metals"): "the metals company", in small letters, is what it calls itself
            break
        nxt = _LEGAL_FORM.sub("", t).strip(" ,")
        if nxt != t and _plain_word(nxt):
            break                                                  # "People Inc", "Premier Ltd", "Strategy Inc": a word alone names nothing
        if nxt == t:
            m = _CORP_WORD.search(t)
            if m and (_wordy(t[:m.start()]) >= 2 or _bare_ok(t[:m.start()].strip(" ,"), full)):
                nxt = t[:m.start()].strip(" ,")
            elif m and m.group(0) != " " + m.group(1):         # "Corp." / "Co.," -> "Corp" / "Co"
                nxt = t[:m.start()] + " " + m.group(1)
        if nxt == t or not nxt:
            break
        t = nxt
    t = t.strip(" ,;:-–&")
    if not _wordy(t):
        letters = re.sub(r"[\s.]", "", t)
        if re.fullmatch(r"[A-Z]{3,}", letters):              # "K C P" -> "KCP"
            t = letters
        else:
            t = full                                          # "T T Ltd", "B & A Ltd": its initials alone name nothing plain
    if re.search(r"[a-z]", full) and re.fullmatch(r"[A-Z]{3,5}", t):
        return t                     # ov252: "IFCI Ltd", "CEAT Ltd": a name filed in ordinary case writes its initials in capitals on purpose (a deck said "Ifci")
    return _cased(t) or full


_INDIAN_FORM = re.compile(r"\b(?:ltd|limited|pvt|private)\b\.?", re.I)


def common_words() -> frozenset:
    """Ordinary English words (narrative/common_words.txt, read from the golden themes' stored words)."""
    global _COMMON_WORDS
    try:
        return _COMMON_WORDS
    except NameError:
        import os
        with open(os.path.join(os.path.dirname(__file__), "common_words.txt"), encoding="utf-8") as fh:
            _COMMON_WORDS = frozenset(w.strip() for w in fh if w.strip() and not w.startswith("#"))
        return _COMMON_WORDS


def _plain_word(t: str) -> bool:
    """Whether `t` is one ordinary English word ("People", "Premier", "Take"), which alone names no company."""
    core = re.sub(r"[^A-Za-z]", "", t).lower()
    return _wordy(t) == 1 and core in common_words()


def _bare_ok(word: str, full: str) -> bool:
    """Whether "Corp" / "Company" may be left off to leave this one word: a filer whose legal form is only "Corp" or "Inc" (a US filer:
    "Microsoft Corp" -> "Microsoft"), the word no ordinary English word ("Crypto Co", "Perfect Corp", "Key Corp" stay whole); never a name
    with "Ltd" or "Limited", where "Corporation" is part of the name ("Birla Corporation Ltd", "Welspun Corp Ltd", "Quess Corp Ltd")."""
    core = re.sub(r"[^A-Za-z]", "", word).lower()
    return bool(core) and len(core) >= 3 and not _INDIAN_FORM.search(full) and core not in common_words()


def name_problem(full: str, short: str, others: dict[str, str] | None = None) -> str:
    """Why a printed short name does not name its company unambiguously ("" when it does): it is a single word left after dropping
    "Corporation" / "Corp" / "Company" / "Co" (a bare family, group or common word: "Birla", "Welspun", "Crypto"), it is another company's
    printed name in the same document (`others`: {symbol: full name}), or it still ends on a legal form it could drop."""
    s, f = str(short or "").strip(), re.sub(r"\s+", " ", str(full or "")).strip()
    if not s:
        return "no name printed"
    rest = f[len(s):] if f.lower().startswith(s.lower()) else ""
    if rest.strip(" ,.") and _plain_word(s):
        return f"'{s}' is an ordinary word left after dropping '{rest.strip(' ,.')}'"
    if _wordy(s) < 2 and re.match(r"^[\s,]+(?:corporation|corp|company|co)\b", rest, re.I) and not _bare_ok(s, f):
        return f"'{s}' drops '{rest.strip(' ,.')}' and leaves a bare name"
    for o_full in (others or {}).values():
        if o_full and o_full != f and short_name(o_full).lower() == s.lower():
            return f"'{s}' is also how {o_full} is printed"
    if _LEGAL_FORM.search(s) and _wordy(_LEGAL_FORM.sub("", s)) and not _plain_word(_LEGAL_FORM.sub("", s).strip(" ,")):
        return f"'{s}' keeps its legal form"
    return ""


def fill(template: str, model: ThemeModel) -> list[dict] | None:
    """The template's text as spans, every number a span naming its model id; None when a slot has no plain value or names nothing."""
    from ..docs import refs
    spans: list[dict] = []
    at = 0
    name = model.header.name
    layers = {x.def_.id: x.def_.name for x in model.layers}
    for m in SLOT.finditer(template):
        if m.start() > at:
            spans.append({"text": template[at:m.start()]})
        at = m.end()
        kind, arg, one, many, word = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if word:
            pl = plural(name)
            spans.append({"text": {"theme": name, "has": "have" if pl else "has", "is": "are" if pl else "is", "its": "their" if pl else "its",
                                   "Its": "Their" if pl else "Its"}[word]})
        elif kind == "name":
            mc = model.companies.get(arg)
            if mc is None:
                return None
            spans.append({"text": short_name(mc.company.name), "name": arg})
        elif kind == "layer":
            if arg not in layers:
                return None
            spans.append({"text": layers[arg], "layer": arg})
        else:
            if not refs.usable(model, arg):
                return None
            r = refs.resolve(model, arg)
            spans.append({"text": refs.display(model, arg), "ref": arg, "value": r.value, "kind": r.kind})
            if one is not None:                       # {agg:<id>|company|companies}: the noun its count takes
                spans.append({"text": " " + (one if r.value == 1 else many)})
    if at < len(template):
        spans.append({"text": template[at:]})
    return _merge(spans)


def _merge(spans: list[dict]) -> list[dict]:
    out: list[dict] = []
    for s in spans:
        if set(s) == {"text"} and out and set(out[-1]) == {"text"}:
            out[-1] = {"text": out[-1]["text"] + s["text"]}
        elif s["text"]:
            out.append(s)
    if out:
        out[0] = {**out[0], "text": out[0]["text"][:1].upper() + out[0]["text"][1:]} if set(out[0]) == {"text"} else out[0]
    return out


def joined(spans: list[dict] | None) -> str:
    return "".join(s["text"] for s in spans or [])


def slots(template: str) -> list[str]:
    return [m.group(2) for m in SLOT.finditer(template) if m.group(1) == "agg"]


def params(template: str, **kw) -> str:
    """A template with its <NAME> tokens replaced (a layer id, a series label) before its slots are filled."""
    for k, v in kw.items():
        template = template.replace(f"<{k}>", str(v))
    return template


def stopped(t: str) -> str:
    """The words with their full stop: one of their own stands, inside a closing quotation mark too (ov r1, Texas Instruments: "all over the world.”.")."""
    return t if not t or re.search(r"[.!?][”\"’']?$", t) else t + "."
