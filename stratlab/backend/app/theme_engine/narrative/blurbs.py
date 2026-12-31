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
_SUBJECT = re.compile(r"^(.{2,80}?)\s+(?:is|are|was|has|have|operates|makes|manufactures|provides|offers|designs|develops|engages|engaged|"
                      r"deals|sells|produces|supplies|runs|owns|builds|trades|distributes|markets|serves|,|\()", re.I)   # round 4: more verbs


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
    # ov r1: "Dr. Agarwal’s Health Care" of "Dr Agarwals Health Care Ltd", "PathLabs" of "Path Labs"
    own = "".join(re.findall(r"[a-z0-9]+", name.lower()))
    return not (_words(m.group(1)) <= _words(name) or "".join(re.findall(r"[a-z0-9]+", re.sub(r"\b(?:limited|ltd)\b", "", m.group(1).lower()))) in own)


_SELF = {"we", "our", "bank", "firm", "trust", "reit", "partnership", "fund", "it", "they", "this", "entity", "issuer", "registrant"}


# ov r1 ("Steelcom Telecom Ltd deals in ..." of Steelman Telecom): a subject written with its legal form is a company's whole name
_WHOLE_NAME = re.compile(r"^(?:(?:Incorporated|Founded|Established|Formed|Started|Set up) (?:in|on) [^,]{4,30},\s+)?((?:[A-Z][\w&.'’-]*\s+){1,6}?)(?:Ltd|Limited|Inc|Corp|Corporation|PLC|Plc)\b")


def _names_someone_else(sentence: str, name: str) -> bool:
    """N2: the sentence opens on a named subject none of whose words is in the company's name ("Vornado is a REIT" in Alexander's Inc's
    words); a subject that is the company itself ("The Company", "We", "The Bank") passes."""
    if w := _WHOLE_NAME.match(sentence):
        first = [x for x in re.findall(r"[a-z0-9]+", w.group(1).lower()) if x != "the"][:1]
        own = [x for x in re.findall(r"[a-z0-9]+", name.lower()) if x != "the"]
        # (a heading run in before the name, "Business Profile Justo Realfintech Limited is ...", still says the name)
        if first and own and first[0] not in "".join(own) and own[0] not in "".join(re.findall(r"[a-z0-9]+", w.group(1).lower())):
            return True
    m = _SUBJECT.match(sentence)
    if not m or not m.group(1)[:1].isupper():
        return False
    subj = _words(m.group(1))
    if not subj or subj <= _SELF:
        return False
    return not (subj & _words(name)) and not any(w.isupper() and w.lower() in _words(name) for w in m.group(1).split())


_ITS_OWN = re.compile(r"\b(?:[Cc]ompany|[Ww]e|[Oo]ur|[Ii]ts?|Group|Corporation|Trust|Bank|Partnership|Fund)\b")


_AN_EVENT = re.compile(r"^(?:In|On|During|Since) (?:(?:early|late|mid) )?(?:[A-Z][a-z]+ )?(?:\d{1,2}, )?(?:19|20)\d\d,? .{0,80}?\b(?:entered|acquired|completed|signed|announced|closed|sold|issued|founded|changed|"
                       r"merged|became|began|was|were|received)\b|^[A-Z][\w&.'’ -]{1,40} began as\b")


def _letters_of(text: str, name: str, sym: str) -> bool:
    """Whether a text opens on the company's own letters: its symbol, or capitals its name spells in that order ("GF", "TMTG", "AITX")."""
    letters = re.sub(r"[^A-Z]", "", (re.match(r"[A-Z][A-Z&]{1,6}\b", text) or [""])[0])
    spelt = iter(re.sub(r"[^A-Z]", "", name.upper()))
    return bool(letters) and (letters == re.sub(r"[^A-Z]", "", sym.upper()) or letters[0] == name.upper()[:1] and all(c in spelt for c in letters))


def of_another_subject(sentence: str, name: str, sym: str = "") -> bool:
    """ov r1 (Palantir's whole "What it does": "Apollo is a cloud-agnostic, single control layer ..."; Marqeta: "TPV is the total dollar amount ..."; some 60 of
    the captured US companies, whose text is pieces of a filing): a first line on a product, a term, a person or another company, that no reader can tie to the
    company. The company's own letters ("GF is a leading ...", "AITX is a ...") are the company."""
    if not name:
        return False
    if _AN_EVENT.match(sentence) or re.match(r"^.{2,80}?\b(?:he|she)\b", sentence) or re.match(r"^(?:[A-Z][\w&.'’-]*\s+){1,6}(?:(?:is|are|has|have)\s+)?also\b", sentence):
        return True          # what it did once, a person, or a line that leans on one before it ("Capital One Financial also has agreements ...")
    if _VERBS.match(sentence):          # "Designs and sells optical parts ...": of the company, its name left out
        return False
    if not _names_someone_else(sentence, name):
        said = set(re.findall(r"[a-z0-9]+", sentence.lower()))          # ("With every tap, swipe, or payment, a lot happens behind the scenes."): of no one
        return not (_ITS_OWN.search(sentence) or said & _words(name) or sym.lower() in said or _letters_of(sentence, name, sym))
    who = _SUBJECT.match(sentence).group(1) if _SUBJECT.match(sentence) else sentence
    if _ITS_OWN.search(who):
        return False
    return not _letters_of(who, name, sym)


_STARTED = r"(?:Incorporated|Established|Founded|Formed|Started|Set up)\s?in\s?[^,]{4,30},\s+"
_ITS_START = re.compile(rf"^({_STARTED})?((?:(?:[A-Z][\w&.'’-]*|\((?!Formerly|Earlier|Now|Previously)[A-Z][\w ]{{1,20}}\))\s+){{1,6}}?)(Ltd|Limited)\b\.?")
# (the page's own descriptions of Indian companies open on the company; a US filing's first sentence may be a subsidiary's: "Busey Bank is ...")
_BARE_NAME = re.compile(r"^()((?:[A-Z][\w&'’-]*\s+){1,5}[A-Z][\w&'’-]*)()(?=\s+(?:is|was|manufactures|provides|offers|makes|operates|deals)\s)")
_NOT_A_NAME = re.compile(r"\b(?:Group|Company|Bank|Its?|The|This|Our|We|Business)\b")
_FORM = re.compile(r"\b(?:limited|ltd|company|co|corporation|corp|inc|plc|the)\b\.?")


def _opens_on(text: str, name: str, india: bool = False) -> tuple[str, str, str, float] | None:
    """(the words on its start, the name used, the rest, how near that name is to today's from 0 to 1) of a description that opens on the company under
    a name that isn't today's; None when it opens on today's name or on anything else."""
    import difflib
    m = _ITS_START.match(text or "")
    if not m and india and (m := _BARE_NAME.match(text or "")) and _NOT_A_NAME.search(m.group(2)):
        m = None
    if not m or not name:
        return None
    flat = lambda x: re.sub(r"[^a-z0-9]", "", _FORM.sub("", x.lower()))          # noqa: E731
    old, new = flat(m.group(2)), flat(name)
    letters = {"".join(w[0] for w in re.findall(r"[a-z0-9]+", x)) for x in (name.lower(), _FORM.sub("", name.lower()), re.sub(r"\b(?:limited|ltd|and|of)\b", "", name.lower()))}          # "IRCTC"
    typo = bool(m.group(3)) and 0 < abs(len(old) - len(new)) <= 2          # ov r1 ("Dhanlaxmi Fabric Ltd" of Dhanlaxmi Fabrics)
    if not old or old == new or (old in new or new in old) and not typo or old in letters:
        return None
    # (that name's letters in brackets go with it: "Amara Raja Batteries Limited (ARBL), the flagship company of ...")
    rest = re.sub(r"^\s*\([A-Z&]{2,8}\)", "", text[m.end():])
    aside = rest.lstrip().startswith(",") and not re.match(r"\s*,\s*(?:is|was|has|are)\b", rest)          # "BNK Capital Markets Ltd., setup in 1986, is ..."
    return m.group(1) or "", (m.group(2) + m.group(3)).strip(), (", " if aside else " ") + rest.lstrip(" ,"), difflib.SequenceMatcher(None, old, new).ratio()


SAME_SPELT = 0.85        # from this near, two names are one in two spellings ("CenturyEnka Ltd", "Ravindra Heights Ltd")


def under_which_name(text: str, name: str, india: bool = False) -> str:
    """ov r1 (Nurture Well Industries: "Incorporated in 1995, Integrated Industries Ltd is in the business of trading of food products."; Amara Raja Energy &
    Mobility: "Amara Raja Batteries Limited ... is the technology leader"; some 60 of the captured Indian companies): a description that opens on the
    company under another name than today's says so; one that only spells today's name in another way takes today's."""
    got = _opens_on(text, name, india)
    if not got:
        return text
    start, old, rest, near = got
    if not start and re.match(r"[ ,]*(?:\([^()]*\),?\s*)?(?:later|formerly|now)\b", rest):          # "Epitan Ltd, later renamed ...": it says so itself
        return text
    short = T.short_name(name)
    return start + (f"{short}{rest}" if near >= SAME_SPELT else f"{short}, described under the name {old}, {rest.lstrip(' ,')}")


def by_todays_name(text: str, name: str, india: bool = False) -> str:
    """The same for a company's one line on a theme's page, where there is no room to say which name: a name that shares a word with today's gives way to
    it (Samvardhana Motherson International: "Motherson Sumi Systems is engaged ..."); one that shares none stays, and its line isn't used."""
    got = _opens_on(text, name, india)
    if not got or got[3] < SAME_SPELT and not (_words(got[1]) - _words("Industries Technologies Systems Services Finance Capital Securities India")) & _words(name):
        return text
    return got[0] + T.short_name(name) + got[2]


_LEGAL_END = re.compile(r"\b(?:limited|ltd|inc|corp|corporation|company|co|plc)\b\.?", re.I)


def by_its_letters(text: str, name: str, sym: str = "") -> str:
    """ov r1 (Paos Industries: "... Soap & Detergent. PIL was engaged in ..."; a third of the captured Indian descriptions): letters the source shortens a
    company's name to, that no page explains, give way to its name, or to "The company" where a later sentence opens on them. Its symbol is on every page
    and stays; so do letters the text explains in brackets, and letters that no sentence is about ("API", "LED")."""
    words = [w for w in re.findall(r"[A-Za-z0-9]+", re.sub(r"\([^()]*\)", " ", name or "")) if w.lower() not in ("the", "of", "and")]
    if len(words) < 2:
        return text
    full = "".join(w[0] for w in words).upper()
    short = T.short_name(name)
    legal = bool(_LEGAL_END.fullmatch(words[-1]))
    known = {re.sub(r"[^A-Z0-9]", "", (sym or "").upper())} | set(re.findall(r"[A-Z0-9]{2,}", short))
    for letters in dict.fromkeys((full, full[:-1]) if legal else (full,)):
        if len(letters) < (2 if letters == full and legal else 3) or letters in known or f"({letters})" in text:
            continue
        it = rf"(?<![\w&(“\"/-]){re.escape(letters)}(?![\w&/])"
        opens = rf"(?:^|(?<=[.!?] )|(?<=[.!?])|(?<=, )){it}"
        if not re.search(rf"{opens}(?=['’]s\s|,\s|\s+(?:[a-z]+ly\s+)?(?:is|are|was|were|has|had|used|also|[a-z]+s|[a-z]+ed)\b)", text):
            continue
        text = re.sub(rf"((?:(?<=[.!?] )|(?<=[.!?]))){it}", "The company", text)
        text = re.sub(rf"{it}['’]s\b", short + ("’" if short.endswith("s") else "’s"), text)
        text = re.sub(it, short, text)
    return text


def _without_name(s: str, name: str) -> str:
    return T.without_name(s, name)


_A_WORDS_ARTICLE = re.compile(r"^\s*An? [a-z][\w-]*(?: [a-z][\w-]*){0,3}(?: \([^()]*\))? (?:is|are|refers to) (?:an?|the|any)\b")


def _text_of(about) -> str:
    """A description as text, "" for one that is an encyclopedia's article on a word of the company's name or ticker (ov r1: Shell plc's "A shell
    corporation is a company ... with no significant assets", so its line read "Shell companies may be registered to the address of a company that
    provides incorporation services"; a gold miner's "A mineral resource is a reasonable estimate ...")."""
    t = _stored_text(about)
    return "" if _A_WORDS_ARTICLE.match(t) else t


def _stored_text(about) -> str:
    """A stored profile may be a dict ({"profile": ...}) or its JSON."""
    import json
    if isinstance(about, str) and about.lstrip().startswith("{"):
        try:
            about = json.loads(about)
        except ValueError:
            return about
    if isinstance(about, dict):
        return str(about.get("profile") or about.get("description") or about.get("summary") or about.get("about") or "")
    return str(about or "")


# tel182: the next section's heading run into a stored description with no full stop between ("GTL Infrastructure Ltd provides passive
# telecom infrastructure sharing and energy management solutions Business"; 29 of the golden themes' descriptions end so)
_RUN_IN = re.compile(r"\s+Business(?:\s+(?:Overview|Segments?|Verticals?|Highlights?|Profile))?\s*[:…]?\s*$")


# ov r1 ("Hartford Creative Group has.", of "has, since January 2024, concentrated on ..."): a helping word with nothing after it
# (and one half put into plain verbs: "sells solar pumps, setting up ... & generation and sells power", "makes, machining & grinding of", "makes research &")
_HANGS = re.compile(r"& [a-z]+(?:ion|ing) and (?:sells|makes|distributes)\b|\b(?:makes|sells|provides), [a-z]+ing\b|\bmakes research\b|(?<!\bthey )(?<!\bit )(?<!\byou )(?<!\bwe )\b(?:has|have|had|is|are|was|were|be|been|will|can|may|to|of|its|the|an?|that|which)\.$")


def _sentences_ok(t: str, name: str, model: ThemeModel | None, limit: int) -> str:
    from ...intel import theme_base as B
    from ...deckkit import primer as P
    keep = []
    t = re.sub(r"\b(Ltd|Inc|Corp|Co|Pvt)\.\s+\(", r"\1 (", str(t or ""))        # "Asahi India Glass Ltd. (AIS) is": one sentence
    t = re.sub(r"(?<=[a-z]{3})\.(?=[A-Z][A-Za-z])", ". ", t)       # "touch-points.The ICICI group": two sentences, no space between
    for s in T.split_sentences(t):
        s = s.strip()
        if name and not keep and re.match(r"^It\s+(?:is|has|was|makes|manufactures|provides|operates|offers)\b", s):
            s = T.short_name(name) + s[2:]                      # "It is engaged in ..." after a first line that said nothing
        s = rewrite(s, name) if name else s                     # round 4: said plainly of the company by its printed name
        if not s:
            continue
        s = _RUN_IN.sub("", s) if s[-1:] not in ".!?" else s      # tel182: "... energy management solutions Business": a heading run in
        s = T.stopped(s)
        if name and _not_a_fact(s, name) or _HANGS.search(s):
            continue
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


def _only_kind(bare: str) -> bool:
    """A predicate that only names the company's kind ("is a hospital", "is among the leading cement companies in India"); one that says
    what it makes or serves ("is a manufacturer of polyester yarns and fibres") is more than its kind (round 4)."""
    if len(re.findall(r"[A-Za-z&]+", bare)) > 14:          # longer than either kind of line below
        return False
    m = _ONLY_KIND.fullmatch(bare)
    puff = re.match(r"^(?:is|are)\s+(?:one of|amongst|among)\s+(?:the|India['’]s|its)\b", bare, re.I)
    if not (m or puff) or len(re.findall(r"[A-Za-z&]+", bare)) > (14 if puff else 9):
        return False
    pred = re.sub(r"^(?:is|are)\s+(?:(?:one of|amongst|among)\s+(?:the|India['’]s|its)|an?|the)\s+", "", bare, flags=re.I)
    return not re.search(r"\bof\s+(?!India\b|the country\b)\w|\b(?:that|which|who)\s+\w", pred)


# ov252 (the Gold miners deck: "AngloGold Ashanti's legal and commercial name is AngloGold Ashanti plc.", "Franco Nevada is traded on the Toronto Stock Exchange"): a
# line on a company's name, listing, offices, dividends or its shares' exposure to a price is true, and says nothing of its business
_NOT_BUSINESS = re.compile(r"\b(?:Supervisory Board|Board of (?:Management|Directors|Trustees))\b|\b(?:board|governance) structure\b|"          # ov r1 (ASML: "has a two-tier board structure ...")
                           r"\b(?:legal|commercial|registered|corporate) name\b|\bagent for service\b|\b(?:primary|secondary) listings?\b|"
                           r"^(?:is|are|was|were)\s+(?:also\s+)?(?:publicly\s+)?(?:traded|listed|quoted)\b|"
                           r"^(?:shares?|stock|ADSs?|securities)\b.{0,60}\b(?:traded?|listed|quoted?)\b|"
                           r"\b(?:common|ordinary|capital) (?:stock|shares)\b.{0,60}\b(?:trades?|traded|trading|listed|quoted)\b|"          # ov r1 (NBT Bancorp's "What it does")
                           r"^(?:is|are|was)\s+(?:headquartered|located|domiciled|incorporated|registered|organi[sz]ed)\b[^,;]*$|"
                           r"\b(?:headquarters|head office|registered office)\b.{0,30}\b(?:is|are|located)\b|\b(?:executive|corporate|principal) offices?\b|"
                           r"\b(?:vision|mission|strategy|goal|purpose)(?: of\b[^.]{0,80}?)?\s+is\b|\breferred to (?:together|collectively|herein)\b|^Going forward\b|^During\b|\b(?:is|are) (?:also )?subject to\b|\borgani[sz]ed under (?:the laws|\w+ law)\b|"
                           r"^(?:is|are) (?:head-?quartered|based) in\b(?!.*\band [a-z]+s\b)|^(?:Our|The|Its|These)\s+(?:\w+\s+)?(?:banks?|brands?|subsidiar(?:y|ies))\b|"
                           r"^(?:is|are) an? (?:\w+ )?corporation\b|^(?:is|are) (?:largest|leading|first|only)\b|^(?:operates|sells|offers|provides) throughout\b|\bbrands? (?:is|are) (?:widely|well)[ -]known\b|\b(?:offers|provides|sells) (?:these|those|such)\b|"
                           r"^(?:is|are|was) (?:the |a )?(?:publicly[- ](?:traded|listed|held) )?(?:direct |indirect |ultimate )?(?:parent|holding company) of\b|"
                           r"^(?:has|have) (?:received|filed|applied|been (?:given|granted|awarded|conferred|notified))\b|^The (?:Ministry|Government|Govt|Reserve Bank)\b|"
                           # ov r1 (Murano: "has a national footprint and international outreach ..."; Studio City: "conducts its principal activities through its subsidiaries")
                           r"^(?:has|have) an? (?:[\w-]+ ){0,3}(?:footprint|presence|reach|outreach)\b|^conducts? (?:its|our) (?:\w+ )?(?:activities|business|operations) through\b(?![^.]*, which (?:is|are) an? )|"
                           r"^(?:is|was) sponsored by\b|^(?:is|are) trusted by\b[^,;]*$|^has been in business$|^has been an? (?:publicly traded company|\w+ in the industry)$|^(?:manufactures|makes|sells|trades|and|in|its|,|\s)+products$|"
                           r"\bdoing business as\b|\bis an? (?:\w+ )+corporation\W*$|"
                           r"\bare (?:both )?affiliates of\b|\bParentage\b|^(?:is )?currently a part of\b|^This (?:segment|division)\b|"          # Singer India, Tejas Networks, Boeing
                           r"\bis an? (?:\w+[ -]){0,3}(?:subsidiary|partnership|entity|company) through which\b|"          # Regency Centers, L.P. "is a subsidiary through which ..."
                           r"^(?:is|are) (?:an? |the )?(?:[\w-]+ ){0,2}subsidiary of\b(?!.*\band [a-z]+s\b)[^,;]*$|"          # "Kansai Nerolac Paints is subsidiary of ..."
                           r"\bpursuant to the\b[^.]{0,40}\bAct\b|"          # ov r1 ("Warner Music Group is the direct parent of WMG Holdings Corp")
                           r"^(?:has|have|had|offers?|provides?)\s+(?:full\s+|direct\s+)?exposure to\b|"
                           # ov r1 (Paccar's "What it does": "traces its predecessors to Seattle Car Manufacturing Company"; Kitex: "was incorporated in 1992 and is
                           # promoted by Mr. ..."): where it came from and who promotes it
                           r"^traces?\b.{0,40}\b(?:predecessors?|roots?|origins?|history|beginnings?|heritage|lineage)\b|"
                           r"^(?:was|is) (?:incorporated|founded|established|formed|set up)\b[^,;]{0,40}\b(?:is|was) promoted by\b|^(?:is|was) promoted by\b[^,;]*$|"
                           r"^(?:is|was) (?:surrounded by|no longer|now a subsidiary)\b|\bcredit rating of\b|^went about\b|^(?:is|are) headquarter\b|\bfree from\b.{0,30}\bcontrols\b|"
                           r"^is an? (?:\w+ )?company of (?:dedication|honesty|integrity|values|people|character)\b|\bcore values\b|"          # Medtronic's one line
                           # ov r1 (Maruti: "is now SMC's largest subsidiary"; Matternet: "has been engaged in organizational efforts and obtaining initial financing"; Wabtec:
                           # "has made a number of strategic acquisitions"; Jackpot Digital: "Previously, ... was called Bronx Minerals"; Ravindra Energy: "is accredited by")
                           r"\b(?:largest|biggest) subsidiary\W*$|\borgani[sz]ational efforts\b|^(?:Throughout the years,\s+)?(?:has|have) made (?:a number of |several |many )?(?:strategic )?acquisitions\b|"
                           r"^(?:Previously|Formerly|Earlier|Accordingly),|^is accredited by\b|\bgenerating no revenue\b|^views? (?:the|its|our)\b|"
                           r"^Inspired by\b|\bwhat (?:started|began) (?:with|as|in)\b|"          # Halliburton: "what started with a single product ... is now a global enterprise"
                           r"^(?:has|have)\s+(?:paid|declared)\b.{0,40}\bdividends?\b|\bfiscal year (?:ends?|ended|ending)\b|"
                           r"\bconsolidat\w+ (?:the )?(?:financial )?(?:results|statements|accounts)\b|\bin accordance with (?:U\.?S\.? )?(?:GAAP|IFRS)\b", re.I)          # Baidu


_CODE = re.compile(r"[{}]|https?://")


def _scraped(s: str) -> bool:
    """ov252 (Surana Solar: "{# https://...: 'Incorporated in 2006, ...": the door held the whole deck): a page's own mark-up in the text, not a sentence."""
    return bool(_CODE.search(s))


def stopped(s: str, name: str = "") -> bool:
    return bool(re.search(_STOPPED, re.sub(r"^(?:The )?[Cc]ompany\s+", "", _without_name(s, name).strip(" ,.")))) and not re.search(r"\b(?:presently|currently|now|today)\b", s)


_A_GROUP = re.compile(r"\b(?:The )?((?:[A-Z][\w&.'’-]*\s+){1,4})[Gg]roup\b")
_THE_GROUP = re.compile(r"^The [Gg]roup\b")


def of_its_group(sentence: str, before: str, name: str) -> bool:
    """ov r1 (GMR Power & Urban Infra: "GMR Group is an Indian multinational conglomerate ... The group was founded in 1978."; Adani Total Gas, Tejas Networks): a
    later sentence about the group a company belongs to, named in it or just before it, is not of the company. (A company that is itself called a group is it.)"""
    if not before.strip() or re.search(r"\bgroup\b", name, re.I):
        return False
    m = _A_GROUP.match(sentence)
    if m and not re.match(r"(?:The|This|Our)\s*$", m.group(1)) and re.match(r",?\s+(?:is|was|has|comprises|consists|includes|operates)\b", sentence[m.end():]):
        return True
    return bool(_THE_GROUP.match(sentence)) and any(not re.match(r"(?:The|This|Our)\s*$", g.group(1)) for g in _A_GROUP.finditer(before))


def not_business(s: str, name: str = "") -> bool:
    """Whether a sentence is of a company's name, listing, law or offices and says nothing of what it does (the company deck's own line asks it too)."""
    return _scraped(s) or bool(_NOT_BUSINESS.search(re.sub(r"^['’]s\s+", "", re.sub(r"^We\s+", "", _without_name(s, name).strip(" ,.")))))


def _not_a_fact(s: str, name: str) -> str:
    """Why one sentence says nothing of what the company does ("" when it does) (round 4): it only restates its industry ("is among the
    leading cement companies in India"), only says who owns it ("is a member of the Adani Group"), still reads as boilerplate, speaks as
    "we", or is garbled."""
    bare = _without_name(s, name).strip(" ,.")
    if not _VERBS.search(bare) or len(re.findall(r"[A-Za-z]+", bare)) < 3:
        return "no sentence"
    if _only_kind(bare):
        return "only restates its industry"
    if _OWNED.search(bare):
        return "only says who owns it"
    if _HISTORY.search(bare):
        return "its history, not what it does"
    if _NOT_BUSINESS.search(re.sub(r"^['’]s\s+", "", bare)):
        return "its name, listing or offices, not what it does"
    if re.match(r"^(?:is|are|was|were|has|have)\b", s, re.I):
        return "cut from its subject"
    if re.match(r"^(?:is|are|has|have)\s+also\b|^further\b", bare, re.I):          # ov r1 ("Alivus Life Sciences further operates in ...")
        return "leans on a line before it ('is also')"
    if _BOILER.search(s) or _ENGAGED.search(s):
        return "boilerplate"
    # ov r1 (Sadot Group: "Sadot Group is our parent company."; Darden: "GMRI, Inc. and certain other of our subsidiaries own ... our restaurants."): "our" too
    if re.match(r"^(?:We|Our)\b", s) or re.search(r"\b(?:we|us|we're|we've|our|ours)\b", s[1:]):
        return "speaks as 'we'"
    # ov r1 (Chemung: "Financial holding company status provided the Corporation with the flexibility"): a line that is not of the company by its name
    if re.search(r"\bthe (?:Company|Corporation)\b", s[1:]) and T.short_name(name).lower() not in s.lower():
        return "does not name the company"
    return garbled(s)


def from_words(about, name: str = "", model: ThemeModel | None = None, limit: int = LIMIT) -> str:
    """The company's own line (theme_base.own_line), whole and passing every check; "" when none does."""
    from ...intel import theme_base as B
    about = unheaded(_text_of(about))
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
_BOILER = re.compile(r"\b(?:with\s+a\s+passion|create\s+a\s+better\s+world|(?:is|are)\s+(?:primarily\s+|mainly\s+)?(?:engaged\s+)?in\s+the\s+business\s+of|engaged\s+in\s+the\s+business|"
                     r"carries\s+on\s+(?:the\s+)?business|is\s+a\s+company\s+engaged\s+in|business\s+overview|company\s+overview|"
                     r"(?:is|are)\s+in\s+the\s+business)\b", re.I)
_VERBS = re.compile(r"\b(?:is|are|was|has|have|makes?|manufactures?|provides?|offers?|operates?|runs?|owns?|develops?|designs?|sells?|"
                    r"supplies|supply|produces?|builds?|trades?|deals?|distributes?|engaged|speciali[sz]es?|serves?|focuses|imports?|exports?|"
                    r"invests?|lends?|insures?|generates?|transmits?|mines?|refines?|processes|delivers?|manages?|holds?|leases?|rents?|"
                    r"acquires?|markets?|explores?|brews?|retails?|prints?|ships?|carries|transports?|treats?|tests?|grows?|processes|"
                    r"constructs?|executes?|installs?|maintains?|licenses?|publishes?|broadcasts?|hosts?|connects?|caters?|underwrites?)\b", re.I)
# round 4: a line on the company's past ("was the first 'scheduled bank' in Kerala", "before acquiring its licence, operated as ...")
# ov r1 (Paos Industries: "was engaged in the business of manufacturing of Vanaspati Ghee ... but later it stopped"; Duroply: "used to be in the business of")
_STOPPED = r"^(?:was|were)\s+(?:\w+ly\s+)?(?:engaged|involved|in the business)\b|^(?:earlier\s+)?used to\b|^(?:has|have) historically\b"
_HISTORY = re.compile(r"^was\s+(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,4}(?:part|division|unit|arm)\s+of\b|^(?:was|were)\s+(?:(?:a\s+)?pioneers?|the\s+first|established|incorporated|founded|set up|formed|originally|earlier|formerly|promoted)\b|"
                      + _STOPPED + r"|"
                      r"\bbefore\s+(?:acquiring|becoming|converting|getting|receiving)\b|^(?:went into|was declared|has been granted)\b|\bhas evolved\b(?!.*\binto\b)", re.I)
_ENGAGED = re.compile(r"\b(?:is|are)\s+(?:[a-z]+ly\s+|also\s+)?(?:engaged|involved)\s+(?:involved\s+)?in\b", re.I)
# round 2 (the coordinator: "Fortis Healthcare is a hospital." is not a line): "<name> is a(n) <kind> (company)" and nothing more
# us211 (the live US software theme: minutes on one page's words): up to seven words, each ended by a space or a comma, so a line is read once
# (the words' run was a repeat of a repeat with nothing between them needed: a long line was tried in some millions of ways). The same lines match
_ONLY_KIND = re.compile(r"(?:is|are)\s+(?:an?|the|(?:one of|among|amongst) (?:the|India['’]s|its))\s+"
                        r"[\w&'’\-]+(?:(?:\s+,?\s*|,\s*)[\w&'’\-]+){0,6}\s*,?\s*", re.I)


_ELSEWHERE = re.compile(r"\b(?:listed|outlined|described|shown|defined|set out|set forth) (?:below|above|herein)\b|\b(?:following|above) table\b|\bas follows\b|\bthe following (?:[a-z-]+ ){0,4}(?:subsidiaries|segments|companies)\b|"
                        r"\b(?:of|in|to|for|from|at|with|accommodate) (?:these|those|such)\b", re.I)
_LAW = re.compile(r"\b(?:executive officers|subsidiary registrants?|separate,? (?:independent,? )?(?:legal )?entit\w+|believes|may or may not|partnership status|for tax \w* ?purposes|limited by shares|with limited liability|federal income tax|"
                  r"no material assets|has made the decision|(?:common|ordinary) (?:stock|shares?)\b.{0,30}\b(?:is|are) (?:listed|traded|quoted))\b", re.I)


def _not_its_own(t: str, name: str) -> str:
    """ov r1 (the lines of the US themes: "The digital economy continues to grow" for Digital Realty, "The executive officers of AEP ... are employees of AEPSC",
    "The Utility generates ..." for PG&E, "(the Bank) was the Company's principal subsidiary", "Evergy operates through the following ... subsidiaries listed
    below"): a line whose subject is another thing than the company, that points to words not on the page, or that is of its law and not its business."""
    first = first_sentence(t)
    if t.startswith("(") or _ELSEWHERE.search(first):
        return "points to words that are not on the page"
    if _LAW.search(_without_name(first, name)):
        return "of its legal form or its officers, not what it does"
    if name and re.match(r"(?!The (?:company|group|firm|entity|\w+ (?:verticals?|business(?:es)?) of the company)\b)(?:The|An?|Under|Each|[A-Z][a-z]+ing even|Value-added)\b", first, re.I):
        verb = _VERBS.search(first)
        said = " ".join(re.findall(r"[A-Z][\w&'’]*", first[:verb.start()] if verb else first))          # ("the digital economy" is not Digital Realty)
        if not _name_words(said) & _name_words(name):
            return "says something of another thing than the company"
    return ""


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
    if _only_kind(bare.strip(" .")):
        return "only restates its industry, not what it runs or sells"
    from ... import one_sentence
    if name and not one_sentence.why_not(t, name):          # a sentence that proves itself (every line printed now is one)
        return ""
    if len(re.findall(r"[A-Za-z]+", bare)) < 3 or not _VERBS.search(bare):
        return "a name or a list, not a sentence on what the company does"
    if _BOILER.search(t):
        return "boilerplate ('in the business of'), not what the company does"
    if re.match(r"^We\b", t):
        return "speaks as 'we', not of the company by name"
    if re.match(r"^The\s+Co\b\.?\s", t) or _ENGAGED.search(t):
        return "boilerplate opener ('The Co is engaged in'), not said plainly"
    if (g := garbled(t)):
        return f"garbled: {g}"
    if _NOT_BUSINESS.search(re.sub(r"^['’]s\s+", "", bare)):
        return "its name, listing or offices, not what it does"
    if (why := _not_its_own(t, name)):
        return why
    if any(_OWNED.search(_without_name(x, name).strip(" ,.")) for x in T.split_sentences(t)[:1]):
        return "only says who owns it, not what it does"
    if t[-1:] not in ".!?" or "…" in t or re.search(r"\b(?:etc|e\.g|i\.e|St|that|which|who|, [A-Z][a-z]|(?:through|with|of|its|their|and|by|for|from|the|a|an) proprietary|to individual|its|their|the|and|of|for|with|through|from|various|Rs|Re|(?:is|are) spread|with an? (?:\w+ )?presence|has an? product range|(?:provides|offers) (?:various|diversified|diverse) (?:services|products)|has grown|has been (?:partnering|associated with [\w.& -]+)| [a-z])\.?$", t) \
            or len(re.findall(r"(?<!\w)['‘](?=\w)", t)) > len(re.findall(r"(?<=[\w.])['’](?!\w)", t)):
        # ov r1 ("has received an initial Rs.", "a diversified lender with a presence.", "given IREDA the 'Navaratna Status."): cut before its figure, its place, its closing mark
        return "cut or unfinished text"
    if re.match(r"^The\s+(?:company|group|firm|entity)\b", t, re.I) or re.match(r"^The\s+\w+\s+(?:verticals?|business(?:es)?)\s+of\s+the\s+company",
                                                                               t, re.I):
        return "never says whose line it is"
    return ""


_THE_COMPANY = re.compile(r"^(?:The|Our)\s+(?:Company|company|Group|group)(?:['’]s)?\b")


_HEAD_WORDS = (r"(?:(?:Key|Core|Our|Brief)\s+)?(?:(?:Busines{1,2}|Buisness|Company|Products?|Industry)\s+(?:Overview|Profile|Portfolio)"
               r"|(?:Busines{1,2}|Company)\s+(?:Segments?|Verticals?|Highlights?|Operations?)(?=\s*:|\s+[a-e]\))|Milestones?(?=\s*:|\s+The\s+Co))"
               r"(?:\s*(?:&|and)\s+(?:[A-Z][a-z]+\s+)?[A-Z][a-z]+(?=\s*:))?")
_HEADING_IN = re.compile(rf"([.!?]?)\s*\*{{0,2}}\s*\b{_HEAD_WORDS}\s*\*{{0,2}}\s*(?::\s*)*\*{{0,2}}\s*(?<=[\s*])(?=[A-Z]|[a-e]\)\s)")
# ov r1 (KEI Industries: "... sells them in India and overseas Promoter: The company is promoted by the Gupta family"): any heading of a word or two that a
# colon ends, after a word in small letters that no list or name goes on from
_HEAD_MID = re.compile(r"(?<![\w'’-])(?!(?:namely|brand|as|and|the|of|in|by|for|with|is|are|called|or|to)\s)([a-z][\w-]*[a-z])\s+[A-Z][a-z]+(?: [A-Z][a-z]+){0,3}:\s+(?=(?:The|Its?|In|As) )")
# (and after a word with its capital, where the heading is one these texts use: "distribution of Electricity Parentage: The", "Original Equipment Manufacturers Product Offerings: The")
_HEAD_KNOWN = re.compile(r"(?<=[\w)])\s+(?:(?:Product|Service|Business|Key|Market|Core|Revenue|Geographic(?:al)?|Major|Global|Manufacturing|Company)\s+)?(?:Offerings?|Parentage|Promoters?|"
                         r"Objectives?|Accreditations?|Presence|Capabilit(?:y|ies)|Client(?:s|ele)?|Position|Leadership|Mix|Portfolio|Facilit(?:y|ies)|Acquisitions?|History|Background):\s+(?=(?:The|Its?|In|As) )")
# (and one that opens a sentence: "... and other segments. Business Offerings: The company is a leading provider of ...")
_HEAD_NEXT = re.compile(r"(?<=[.!?)])\s+[A-Z][a-z]+(?: (?:[A-Z][a-z]+|&|and|of)){0,4}:\s+(?=(?:The|Its?|In|As) )")
_ITEM = re.compile(r"(?:^|\s+)[a-e]\)\s+")                                   # "a) ..." opens a list
# a heading cut to its first word: a sentence of its own ("... in Chandigarh. Business. The company"), or after a word in small letters ("... organizations Business. The")
_STUB = re.compile(r"(?<=[.!?])\s+(?:Business|Company|Products?|Industry)(?:\s+(?:Overview|Profile))?\s*(?:[:.](?=\s|$)|$)")
_STUB_AFTER = re.compile(r"((?:^|\s)(?!(?:the|our|its|and|own|new)\s)(?:[a-z]{3,}|India)) Business(?=\.\s)")      # "in the Chemical Business." is no heading
_TITLE = re.compile(r"\s+[A-Z][a-z]+\s+[A-Z][a-z]+\s*:$")                   # "... research solutions Services Offered:"


_BARE = r"(?:purchase|sell|make|develop|design|manufacture|distribute|trade|export|import|provide|produce|operate|build|process|market|buy|install|refine)"
_VERB_LIST = re.compile(rf"\b({_BARE}s),\s+({_BARE})\s+(?:and|&)\s+({_BARE}s)\b", re.I)


_TWICE = re.compile(r"\b(is|are|was|has|the|of|and|an|in|to|for|with|by|on)\s+\1\b(?!-)")


def undoubled(text: str) -> str:
    """ov252 (Consolidated Construction Consortium: "... Limited is is an integrated ..."): a small word typed twice is printed once. Letter for letter, so
    "in In Vitro Fertilization" stays. ov r1: nor a verb and its own "-ing" ("offers offering diversified loans"); a "Non-" set apart from its word is
    joined to it, and a lone short name takes its article ("is NBFC that provides gold loans")."""
    t = re.sub(r"\b([a-z]{3,}?)(e?s)\s+\1ing\b", r"\1\2", _TWICE.sub(r"\1", str(text or "")))
    t = re.sub(r"\b([Nn]on)-\s+(?=[A-Za-z])", r"\1-", t)
    # ov r1 ("... Banking Operations.(Source : Company Web-site ) Business Profile", "markets.(Source : 201903 Annual Report Page No: 98)"): a note of where it was read
    t = re.sub(r"\s*\(\s*Source\s*:[^()]*\)\.?\s*", " ", t, flags=re.I).strip()
    # ov r1 ("Milestones The Co.enjoys", "Alcoholic Beverages /liquids", "manufactures, purchase and sells"): the company's word whole, a slash with its
    # words, and every verb of a list like its first and last
    t = re.sub(r"\b(The|the) Co\.\s*(?=[a-z]{3})", r"\1 Company ", t)
    t = re.sub(r"(?<![/-])\b([a-z]+ing)(?:/ | /| / )([a-z]+ing)\b(?!/)", r"\1 and \2", re.sub(r"\bIndias\b", "India's", t))          # "manufacturing/ trading of", "one of Indias leading"
    t = re.sub(r"(?<=[a-z]{3}) /\s?(?=[a-z]{3})", "/", t)
    # (Easy Trip Planners: "travel - related products ... under the flagship brand ''Ease My Trip''")
    t = re.sub(r"(?<=[a-z])\s?[-–] (?=(?:related|based|led|owned|focused|oriented|driven|linked|backed)\b)", "-", re.sub(r"''([^']{2,60})''", r"“\1”", t))
    t = _VERB_LIST.sub(lambda m: f"{m.group(1)}, {_third(m.group(2))} and {m.group(3)}", t)
    return re.sub(r"\b(is|are)\s+(?=([A-Z]{3,5})\s+(?:that|which|engaged|offering|providing)\b)", lambda m: f"{m.group(1)} {_an(m.group(2))} ", t)


def _an(letters: str) -> str:
    """The article before a short name said letter by letter ("an NBFC", "a REIT")."""
    return "an" if letters[0] in "AEFHILMNORSX" and not re.match(r"[^AEIOU][AEIOU]", letters) else "a"


def _before_the_list(t: str) -> str:
    """ov252 ("... Radiology Services Business Overview: a) MDRCL provides ... b) ..."): what a text says before its list; the list's first item when it
    opens on it. Items are notes, not the sentence before them."""
    m = _ITEM.search(t)
    if not m:
        return t
    head = t[:m.start()].rstrip()
    if not head:
        return _before_the_list(t[m.end():])
    if head.endswith(":"):
        cut = _TITLE.sub("", head)
        head = cut if cut != head else "".join(T.split_sentences(head)[:-1])
    return T.stopped(head)


# ov r1 (Cipla: "branded and generic formulations and APIs Cipla Limited is an Indian multinational"): a whole name with its legal ending and its own verb, right
# after a word that leads to no name, begins the next sentence
_NAME_AGAIN = re.compile(r"(\b(?!(?:and|of|the|by|as|with|for|from|in|at|to|that|than|its|our|which|on|via|under|name|named|called|known|company|when|where|while|then|formerly|because|believes?|says?|"
                         r"subsidiary|parent|or|but|since|whether|if|entity|between|like|including|today|former|among|through|firm|said|promoted|owned|group|so|brand) )[a-z][a-z-]{2,}|\b[A-Z]{2,}s) "
                         r"(?=(?:[A-Z](?:[\w&'’-]*|\.) ){1,5}?(?:Limited|Ltd\.?|Inc\.?|Corporation|Corp\.?) (?:is|was) )")


def unheaded(text: str) -> str:
    """ov252 ("... operates as an investment company Business Overview: Dhunseri Investments is ..."): a heading run into a company's text ends the
    sentence before it and is not printed, nor is one the text was cut at ("... in India. Business"), nor the list after it."""
    t = re.sub(r"(?<=\w)\*{2,}(?=\w)", " ", str(text or ""))          # ov r1: a text's own marks for bold ("food products, ** Bakery Products ... items**.")
    t = undoubled(re.sub(r"\s+([,;]|\.(?=\s|$))", r"\1", re.sub(r"\s{2,}", " ", re.sub(r"\*{2,}", "", t)))).strip()
    t = _HEADING_IN.sub(lambda m: (m.group(1) or ".") + " " if m.start() else "", t)
    t = _HEAD_NEXT.sub(" ", _HEAD_MID.sub(r"\1. ", _HEAD_KNOWN.sub(". ", t)))
    t = re.sub(r"(?<=[a-z]{2}) Parent (?:Organi[sz]ation|Company) (?=[A-Z][\w ]{1,40} is )(?<!the Parent Company )(?<!its Parent Company )", ". ", t)          # ov r1 (Nila Spaces)
    t = _NAME_AGAIN.sub(r"\1. ", t)
    t = re.sub(r"(?<=\w) -(?=(?:to|of|the)-)", "-", t)          # (Kaynes: "end -to-end")
    t = re.sub(r"^Incorporated in\s*,\s*", "", t)          # (Astron Multigrain: the year is missing in the text itself)
    t = re.sub(r"^Business\.\s+(?=[A-Z])", "", t)          # ov r1: "Business. Shriram Transport Finance Company Ltd is a part of ..."
    t = _STUB_AFTER.sub(r"\1", _STUB.sub("", _before_the_list(t)))
    return t if t[-1:] in ".!?" else _RUN_IN.sub("", t)


_HEAD_COLON = re.compile(r"^(?:[A-Z][\w&'’-]*|of|and|the|in|&)(?: (?:[A-Z][\w&'’-]*|of|and|the|in|&)){0,4}\s*:\s+(?=[A-Z])")


_SUBJECT_COMMA = re.compile(r"^((?:[A-Z][\w&.'’()-]*\s+){0,5}[A-Z][\w&'’()-]*), (?=(?:is|are|was|has|makes|manufactures|provides|offers|operates)\s)")


def _one_subject(line: str) -> str:
    """ov r1 ("UltraTech Cement, is the world's largest cement company", "Landstar, is a ..."): no comma between a name and its verb."""
    return _SUBJECT_COMMA.sub(r"\1 ", line)


def headless(line: str, name: str) -> str:
    """The line without a heading run into it, and with no comma between its name and its verb."""
    return _one_subject(_headless(line, name))


def _headless(line: str, name: str) -> str:
    """ov252 (step 5: "Service Offerings Angel One is India's largest ...", "MOFSL Group Services: The company offers ...", "Rating Services -
    ICRA is ..."): a heading run into the sentence after it goes: words with no verb of their own before the company's name or "The company"."""
    if (m := _HEAD_COLON.match(line)) and _VERBS.search(line[m.end():]) and not _LEANS.match(line[m.end():]):          # ov r1: "Market Position: UltraTech Cement, is the world's largest"
        return line[m.end():]
    first = re.escape(T.short_name(name).split(" ")[0]) if name else ""
    # "Market Position Garware is a leading producer", "Focus on Low-Income Financing Aadhar Housing Finance is": the name again after the heading's words
    if first and (m := re.match(rf"^(?:Market Position|Focus on [A-Z][\w-]*(?: [A-Z][\w-]*)?)\s+(?=(?:The (?:[Bb]ank|[Cc]ompany|[Gg]roup)|(?i:{first}))\b)", line)):
        return line[m.end():]
    m = re.match(rf"^((?:[A-Z][\w&'’]*|of|and|the|in|&|,)(?:,?\s+(?:[A-Z][\w&'’]*|of|and|the|in|&))*)(?::\s+|\s+[-–]\s+|\s+)(?=(?:The\s+(?:company|group)\s|(?i:{first or 'The company'})\b)[^.]*\b(?:is|are|has|offers|provides|makes|operates|lends|enjoys|sells|manufactures|produces|serves|runs)\b)", line)
    if not m or _VERBS.search(m.group(1)) or (first and ":" not in m.group(0) and re.search(rf"\b{first}\b", m.group(1), re.I)) or m.group(1).split()[-1] in ("of", "and", "the", "in", "&", "The"):
        return line
    return line[m.end():]


def named(line: str, name: str) -> str:
    """A line that opens on "The Company" with the company's short name in its place (its own words, said of it by name)."""
    t = headless(str(line or "").strip(), name)
    m = _THE_COMPANY.match(t)
    if not m or not name:
        return t
    short = T.short_name(name)
    return short + ("'s" if m.group(0).endswith(("'s", "’s")) else "") + t[m.end():]


_IT_SELF = re.compile(r"(?:the|our) (?:company|group|firm|bank|trust|fund|partnership|corporation|reit|issuer)\b", re.I)


def of_itself(line: str, name: str) -> str:
    """ov r1 (Apar Industries: "Contributing to India’s process of electrification it started from ..."; Saven: "As a technology consulting firm, it
    specializes in ..."; Adani Energy Solutions: "AESL, part of the Adani portfolio, is ..."; Paisalo: "Loans for individuals or small businesses ..."): a line
    printed with nothing before it says whom it speaks of. Its initials and an "it" after an opening phrase give way to its name; "" when the line's
    subject is something else (a client, a service, a person)."""
    t = str(line or "").strip()
    if not t or not name:
        return t
    short = T.short_name(name)
    parts = re.findall(r"[A-Za-z0-9]+", re.sub(r"['’.]", "", name))
    long = [w for w in parts if w.lower() not in ("and", "of", "the")]
    letters, spelt = "".join(w[0] for w in long).lower(), "".join(w if w.isupper() and len(w) < 4 else w[0] for w in long).lower()          # "SEVL" of Supertech EV Ltd
    own = {w.lower() for w in parts if len(w) >= 3 and w.lower() not in _LEGAL and w.lower() not in ("and", "the")} | {re.sub(r"[^a-z0-9]", "", short.lower())}
    m = re.match(r"^(?:Co\.|([A-Z]{2,7}))(?=(?:['’]s)?,? [a-z(])", t)
    if m and (not m.group(1) or len(m.group(1)) >= 2 and (letters.startswith(m.group(1).lower()) or spelt.startswith(m.group(1).lower()))):
        return short + t[m.end():]

    def says(x: str) -> bool:
        first = [re.sub(r"[^a-z0-9]", "", w) for w in re.sub(r"['’]s\b", "", x.lower()).split()[:4]]
        run = "".join(first)
        return any(w in own or len(w) >= 4 and any(w.startswith(o) or o.startswith(w) for o in own if len(o) >= 4) for w in first if w) \
            or any(run.startswith(o) for o in own if len(o) >= 4) or letters.startswith(first[0]) and len(first[0]) >= 3
    if says(t) or _IT_SELF.match(t) or t.lower().startswith(name.split()[0].lower()):
        return t
    for c in re.finditer(r",\s+", t[:220]):          # after its opening phrase
        rest = t[c.end():]
        if re.match(r"it\s", rest):
            return t[:c.end()] + short + rest[2:]
        if _IT_SELF.match(rest) or rest[:1].isupper() and says(rest):
            return t
    return ""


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


def candidates(model: ThemeModel, about: dict[str, str] | None = None, ai: dict[str, str] | None = None, limit: int = LIMIT) -> dict[str, list[str]]:
    """polish171: {symbol: every plain line of the company, best first} (`blurbs` takes the first): a page that needs a shorter line takes
    the company's next one before a smaller company's. Each is a sentence that proves itself (what_it_does.proved, the one gate of every page):
    of the company's own words, else of its AI line; what does not pass is not repaired."""
    from ... import what_it_does as W
    about, ai = about or {}, ai or {}
    out = {}
    for s, mc in sorted(model.companies.items()):
        name = mc.company.name or s
        short = T.short_name(name)
        told = lambda text: [x for x in W.own(text, model.header.region, name, s, short) if len(x) <= limit and not problems(x, model, name)
                             and not _only_kind(_without_name(x, name).strip(" ,."))]          # noqa: E731,B023
        got = told(_text_of(about.get(s))) or told(str(ai.get(s) or "").strip().strip("\"'“”"))
        # ov r1 round 41 (Arvind: "also manufactures a range of cotton shirting", what it adds to is no line of this page): the first is chosen among those kept
        one = W.first(got, name)
        out[s] = [one, *(x for x in got if x != one)] if one else []
    return out


_ITS_WORK = re.compile(r"^\W*(?:(?:also|primarily|mainly|currently)\s+)?(?:(?:offers|makes|manufactures|designs|sells|produces|provides|develops|supplies|operates|builds|owns|markets|franchises|mines|leases|serves|specializes|specialises|"
                       r"trades|processes|imports|exports|lends|insures|runs)\b|(?:is|are)\s+(?:an?|the|one of|among|India['’]s)\b(?!\s+(?:part|member|subsidiary|unit|division)\b))", re.I)


def said_first(lines: list[str], name: str = "") -> list[str]:
    """ov r1: where a company's first line says nothing of its work (what_it_does.worth, the one measure of it on every page) and another does, that
    one is first."""
    from ... import what_it_does as W
    if not lines or W.worth(lines[0]) > 0 or _ITS_WORK.match(_without_name(lines[0], name)) or re.search(r"\bfocus(?:es|ed)? on\b", lines[0]):
        return lines
    best = next((x for x in lines if W.worth(x) >= W.ENOUGH and not stopped(x, name) and " never " not in x), None)
    return [best] + [x for x in lines if x != best] if best else lines


def blurbs(model: ThemeModel, about: dict[str, str] | None = None, ai: dict[str, str] | None = None, limit: int = LIMIT) -> dict[str, str]:
    """{symbol: line} for every company in the model: its own words first (each sentence in turn), else its AI line, each only when it is
    not weak (`weak`); else "" (round 2: a line that only restates the industry is weak, so `fallback` is no longer printed; the page drops
    the card instead). us211: the first of its `candidates`, worked out once for both."""
    return first_lines(candidates(model, about, ai, limit))


def first_lines(cands: dict[str, list[str]]) -> dict[str, str]:
    return {s: (opening(got[0]) if got else "") for s, got in cands.items()}


def opening(line: str) -> str:
    """ov r1 (Kemper's one line: "Kemper also offers life and other insurance"): a company's only line on a page adds to nothing said before it."""
    return re.sub(r"^((?:[A-Z0-9][\w.&'’-]*\s+){1,5}(?:(?:is|are)\s+)?)also\s+(?=[a-z])", r"\1", line)


_ABBR = re.compile(r"(?:\b(?:viz|Dr|Mr|Mrs|Ms|Ltd|Inc|Co|Corp|No|Nos|St|Pvt|Bros|Jr|Sr|vs|approx|U\.S|e\.g|i\.e)|\b[A-Z])\.$")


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
    t = unheaded(_text_of(about))
    if not t.strip() or t.startswith("From its own filings:"):
        return []
    out = []
    for sent in T.split_sentences(re.sub(r"\b(Ltd|Inc|Corp|Co|Pvt)\.\s+\(", r"\1 (", t))[:6]:          # "Silvercorp Metals Inc. (Silvercorp) is": one sentence
        got, sent = _sentences_ok(sent, name, model, limit), plain_form(sent)
        if not got and len(sent) > limit:          # ov r1 (American Healthcare REIT, whose one line said nothing): a sentence too long for a line, in its whole clauses
            got = _sentences_ok(trimmed(sent, limit, name), name, model, limit)
        if not got and (cut := before_its_figure(sent, limit, name)):
            got = _sentences_ok(cut, name, model, limit)
        if got:
            out.append(got)
    return out


_COUNTED = re.compile(r",?\s+(?:in|across|through|into|under)\s+(?:(?:its|the)\s+)?(?:two|three|four|five|six|seven)\b[^.,;:]{0,60}(?:,\s*|\s+)(?:namely|viz\.?|i\.e\.?)\b.*$")


def before_its_figure(sent: str, limit: int = LIMIT, name: str = "") -> str:
    """ov r1 (Kyndryl: "... a leading provider of mission-critical enterprise technology services, offering ... to thousands of customers in more than 60 countries.";
    Solventum: "... an American health care company that was spun off from 3M on April 1, 2024."): a sentence no line may hold for its figure, as the whole clauses
    before it, where they say the work (what_it_does.worth); "" otherwise."""
    from ...what_it_does import ENOUGH, worth
    bare = sent.replace(name, "\u0001" * len(name)) if name else sent
    at = re.search(r"(?<![A-Za-z-])\d", bare)
    if at is None or at.start() < 30:
        return ""
    head = re.split(r"\s+that (?:was|were|has been)\b", sent[:at.start()])[0]
    got = head.rstrip(" ,;") + "." if len(head) < at.start() and len(head) <= limit else trimmed(sent, min(limit, at.start()), name)
    return got if got and worth(got) >= ENOUGH and not re.search(r"\d", _without_name(got, name)) else ""


def short(line: str, most: int = 170) -> str:
    """A line's first sentence when it is at most `most` characters, else the whole line when it is; "" otherwise (never cut)."""
    t = str(line or "").strip()
    first = first_sentence(t)
    if first and len(first) <= most:
        return T.stopped(first)
    return t if len(t) <= most else ""


_CLAUSE = re.compile(r"(?:,\s+(?:including|focusing|focused|catering|which|with|and|offering|serving|through|while|committed)\b|\s+(?:including|such as|"
                     r"through which|along with)\b|;\s)")


_SERIAL = re.compile(r",\s+and\b")


def lines_of(about, name: str = "", model: ThemeModel | None = None, limit: int = LIMIT) -> list[str]:
    """rel236: the company's own lines, that of its main business first: a description opens on what the company mainly does, so a sentence that
    lists what it makes or sells comes before a later one that says none of it (AMD's only line was on its low-latency networking, the second sentence of a description
    that opens on its processors)."""
    picked, each = from_words(about, name, model, limit), _each(about, name, model, limit)
    first = next((x for x in each if _SAYS_WHAT.search(_without_name(x, name)[:60])), "")
    at = lambda x: _text_pos(each, x)      # noqa: E731
    if first and picked and first.count(",") >= 2 and at(first) < at(picked) and not same_business(first, picked, name):
        return [first, picked, *each]
    return [x for x in (picked, *each) if x]


def same_business(a: str, b: str, name: str = "") -> bool:
    """Whether two lines of a company share a word of what it does beyond its name and the words any line says."""
    ws = lambda t: {_stem(w) for w in re.findall(r"[a-z]{4,}", _without_name(t, name).lower())} - _ANY_LINE      # noqa: E731
    return bool(ws(a) & ws(b))


_ANY_LINE = {"offer", "make", "manufacture", "design", "sell", "produce", "provide", "develop", "supplie", "operate", "build", "product", "solution", "service", "range", "wide",
             "leading", "company", "global", "that", "with", "from", "which", "including", "other", "their", "business", "customer", "various", "also", "such"}
_SAYS_WHAT = re.compile(r"^\W*(?:primarily |mainly )?(?:offers|makes|manufactures|designs|sells|produces|provides|develops|supplies|operates|builds)\b", re.I)


def _text_pos(each: list[str], line: str) -> int:
    """Which of the description's sentences a line opens on."""
    return next((i for i, x in enumerate(each) if line.startswith(x) or x.startswith(line)), len(each) if line not in each else each.index(line))


def fewer(line: str, most: int, name: str = "") -> str:
    """rel236: a line that lists what a company makes with only the first of the list, whole items and in its order, within `most` characters
    ("X offers AI accelerators, microprocessors and graphic processing units."); "" when it is no such list or fewer than two items fit."""
    first = first_sentence(str(line or "").strip()).rstrip(" .")
    items = re.split(r",\s+(?:and\s+)?|\s+and\s+(?=[^,]*$)", first)
    if len(items) < 4 or re.search(r"\s(?:at|in|across|from|through|used|with|for|to|that|which|involving|including)\s", items[0]) or not _SAYS_WHAT.search(_without_name(items[0], name)) or any(len(x.split()) > 6 or _VERBS.search(x) for x in items[1:-1]) or \
            any(x.startswith("such as ") for x in items):          # ov r1: "provides various services; such as personal banking; corporate banking"
        return ""
    for n in range(len(items) - 1, 1, -1):
        cand = T.join_and(items[:n]) + "."
        if len(cand) <= most and not weak(cand, name) and not T.grammar(cand):
            return cand
    return ""


def trimmed(line: str, most: int, name: str = "") -> str:
    """polish171 (live hospitals and private banks: the largest companies' lines left out for their length, a smaller company's printed
    instead): the line's first sentence within `most` characters (`short`), else that sentence up to its last clause boundary that keeps
    it within `most` ("AU Small Finance Bank provides a range of banking and financial services."), when what is left is still a plain line
    of the company's own words; "" otherwise (never cut mid-clause, never an ellipsis)."""
    got = short(line, most)
    if got:
        return got
    first = first_sentence(str(line or "").strip()).rstrip(" .")
    marks = list(_CLAUSE.finditer(first))
    cuts = []
    for i, m in enumerate(marks):
        # tel182: the ", and" of a list ("engineering, procurement, and construction (EPC) services") ends no clause: cut there, the line
        # read "provides engineering, procurement."
        # ov r1 ("business aviation; ship construction and repair.", "three reportable segments: Americas."): nor does a mark inside a list set out with a
        # colon or semicolons
        if ":" in first[:m.start()] or m.group(0).startswith(";") and sum(1 for x in marks if x.group(0).startswith(";")) > 1:
            continue
        if m.start() <= most - 1 and not (_SERIAL.match(m.group(0)) and "," in first[(marks[i - 1].end() if i else 0):m.start()]):
            cuts.append(m.start())
    for at in reversed(cuts):
        # (R R Kabel: "in two major segments, namely wires and cables.", the second of them cut off): a counted list is whole or not begun
        cand = _COUNTED.sub("", first[:at]).rstrip(" ,;") + "."
        # ov r1 ("focused on the acceleration, and scaling.", "transform workflows by manufacturing.", "metabolism in indications."): the words cut were what it said
        if re.search(r"(?:,? and|,|\bby|\bthrough) [a-z]+ing\.$|\bin (?:indications|areas|fields|sectors|products|services)\.$", cand):
            continue
        if len(cand) <= most and not weak(cand, name) and not T.grammar(cand):
            return cand
    return fewer(line, most, name)


def problems(line: str, model: ThemeModel | None = None, name: str = "") -> list[str]:
    """Every narrative problem of one company line (N1-N4), as the gate reads it: the company's own name (its digits) set aside for N1."""
    out = T.problems(line, model, ai=False)
    if T.figures_in(_without_name(line, name)):
        out.insert(0, "N1 figures: " + ", ".join(T.figures_in(_without_name(line, name))[:3]))
    return out


# ---------- rewriting a company's own line (round 4, the coordinator: "The Co is engaged in ...", "is engaged in the manufacturing and
# sale of Cement and Cement related product primarily across globe") ----------
# what a company does, as a noun or a gerund in its boilerplate ("the manufacturing and sale of"), and the verb that says it plainly
_ACTS = {
    "manufacture": "makes", "manufacturing": "makes", "making": "makes", "sale": "sells", "sales": "sells", "selling": "sells",
    "marketing": "markets", "trading": "trades in", "trade": "trades in", "distribution": "distributes", "distributing": "distributes",
    "production": "produces", "producing": "produces", "processing": "processes", "design": "designs", "designing": "designs",
    "development": "develops", "developing": "develops", "supply": "supplies", "supplying": "supplies", "installation": "installs",
    "installing": "installs", "rental": "rents out", "renting": "rents out", "export": "exports", "exporting": "exports", "import": "imports",
    "importing": "imports", "setting up": "sets up", "packing": "packs", "sourcing": "sources", "generation": "generates", "generating": "generates",
    "construction": "builds", "constructing": "builds", "building": "builds", "provision": "provides", "providing": "provides",
    "operation": "operates", "operating": "operates", "servicing": "services", "services": "services", "dealing": "deals in",
    "licensing": "licenses", "commercialization": "commercialises", "commercialisation": "commercialises", "publishing": "publishes",
    "publication": "publishes", "mining": "mines", "dyeing": "dyes", "spinning": "spins", "weaving": "weaves", "refining": "refines",
    "assembly": "assembles", "assembling": "assembles", "fabrication": "fabricates", "fabricating": "fabricates", "erection": "erects",
    "testing": "tests", "retailing": "retails", "printing": "prints", "financing": "finances", "lending": "lends", "leasing": "leases",
    "brewing": "brews", "exploration": "explores", "exploring": "explores", "owning": "owns", "running": "runs", "offering": "offers",
    "treating": "treats", "recycling": "recycles", "packaging": "packages", "converting": "converts", "engineering": "engineers",
    "maintenance": "maintains", "maintaining": "maintains", "procurement": "procures", "storage": "stores", "transportation": "transports",
    "transporting": "transports", "transmission": "transmits", "transmitting": "transmits", "acquisition": "acquires", "acquiring": "acquires", "management": "manages", "managing": "manages",
}
_ACT = "(?:" + "|".join(sorted(map(re.escape, _ACTS), key=len, reverse=True)) + ")"
# ov r1 ("Building materials", "packing activities", "manufacturing activities related to"): words that make the one before them a kind of thing, not a deed
_KIND_OF = r"(?:(?<=providing)|(?<=offering)|(?<=running)|(?<=owning)|(?<=operating)|(?!\s+(?:materials?|activit\w+|services?|business(?:es)?|solutions?|industry|sector|units?|facilit\w+|plants?)\b))"
_ACT_LIST = re.compile(rf"^(?:the\s+)?({_ACT}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)(?:the\s+)?{_ACT})*)\b{_KIND_OF}(\s+of\s+(?:the\s+)?)?", re.I)
_OPENER = re.compile(r"^(?:is|are)\s+(?:[a-z]+ly\s+|also\s+)?(?:(?:engaged|involved)(?:\s+(?:and\s+)?involved)?\s+in(?:to)?|in)\s+"
                     r"(?:the\s+)?(?:business\s+of\s+)?|^(?:does|carries\s+on(?:\s+the\s+business\s+of)?)\s+", re.I)
_MID_OPENER = re.compile(r"(?<=[a-z,)])(?<!\bis)(?<!\bare)(?<!\balso)(?<!ly)(\s+(?:is|are)(?:\s+also)?)?\s+(?:[a-z]+ly\s+)?engaged\s+in\s+(?:the\s+)?(?:business\s+of\s+)?"
                         rf"(?:the\s+)?({_ACT}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*)(?:the\s+)?{_ACT})*)\b{_KIND_OF}(\s+of\s+(?:the\s+)?)?", re.I)
_SUBJ_ANY = re.compile(r"^(?:The\s+Co\b\.?|The\s+Company\b|The\s+company\b|Company\b|The\s+Group\b|The\s+group\b|The\s+Bank\b|The\s+bank\b|"
                       r"(?:The\s+)?\(?the\s+[“\"]Company[”\"]\)?)", re.I)
_GARBLED = (
    (re.compile(r"\b(?:across|around|over|throughout|all over|in)\s+(?:globe|world)\b", re.I), "a missing 'the' ('across globe')"),
    (re.compile(r"\b(?:Buisness|bussiness|busines|Manufacturering|activites|compnay)\b", re.I), "a misspelt word"),
    (re.compile(r"\b(?:Business|Company|Corporate)\s+(?:Overview|Profile)\s*:", re.I), "a heading run into the line"),
    (re.compile(r"(?<=[a-z]{3}) (?:It|The [Cc]ompany|Company|This) (?:is|has|was|are)\b"), "two sentences run together"),
    (re.compile(r"\b([A-Z][a-z]{3,})\s+(?:and|&)\s+\1\b(?![\s-]*(?:related|based))"), "a word joined to itself ('Cement and Cement')"),
    (re.compile(r"['’]s\s+(?:is|are|focuses|provides|offers|makes|has|operates)\b"), "a possessive where its subject should be"),
    (re.compile(r"^(?:Ltd|Limited|Inc|Pvt|Private|Corp)\b"), "opens on a cut name"),
    (re.compile(r",\s+(?:the (?:group|company)|it|they)\s+(?:has|have|is|was|are)\b", re.I), "two sentences joined by a comma"),
    (re.compile(r"\s[A-Z]\.$"), "ends on a person's initial"),
    (re.compile(r"\bBusiness Brief\b|\ban a\b"), "a heading or an article run into the line"),          # ov r1 (Swastika Investmart, Hindcon Chemicals)
    (re.compile(r"[a-z],s\b"), "a comma inside a word ('preservative,s')"),          # ov r1 (Ganesh Benzoplast)
    # ov r1 ("is principal business activity of the company is Real Estate Development", "is a pharmaceutical company is an integrated", "designs develop and
    # manufacture", "related services. leading pharmaceutical Company:.", "Under the name of, Yogi Ltd.")
    (re.compile(r"\bis (?:(?!(?:that|which|what|who|where|when|as|and|or|but|because|whose|while|how|it)\b)[\w'’&-]+ ){1,8}is (?:an?|the|one|[A-Z])|\b(?:is|are|was) that [a-z]+s\b"), "two verbs for one subject"),
    (re.compile(r"[:,;]\s*\.|\.\.$|\bof,|\bviz\.?$|\bapprox\.?$|(?<=[a-z]{4})\. [a-z]{3,} |\b([A-Z]\w{3,}), \1 &"), "a stop out of its place"),
    # ov r1 (BCL Industries: "being a grain-based Ethanol producers")
    (re.compile(r"\ban? (?:(?!(?:of|and|or|to|for|by|with|from|that|which|in|on|supplier|partner|vendor)\b)[\w-]+ ){0,4}(?:producers|manufacturers|makers|suppliers|exporters|distributors|traders)(?=$|[.,;]| (?:of|in|and)\b)", re.I), "one of a kind told as many"),
)
_OWNED = re.compile(r"(?:^|\s)(?:is|are)\s+(?:now\s+)?(?:an?\s+|the\s+)?(?:(?:flagship|holding)\s+company\s+and\s+an?\s+)?(?:part|member|subsidiary|unit|division|company|flagship|associate)\s+(?:company\s+)?(?:of|in)\s+"
                    r"(?:the\s+)?[A-Z][\w.&\- ]*(?:Group|group|Limited|Ltd|Inc|Corporation)\b(?:\s+of\s+(?:companies|industries))?\.?$|^(?:belongs|is\s+owned|is\s+promoted)\b|"
                    r"(?:^|\s)(?:is|are)\s+(?:a\s+|the\s+)?(?:part|flagship\s+company|flagship)\s+of\s+(?:the\s+)?[\w.&\- ]{2,40}\s+group(?:\s+conglomerate)?,?\s+(?:which|that)\b", re.I)          # ov r1 (Torrent: "the flagship company of Torrent Group which also has presence in power ...")


def _common() -> frozenset:
    return T.common_words()


_OF_A_PLACE = re.compile(r"(?:Indi|Asi|Russi|Itali|Canadi|Braz\w*i|Austr\w*i|Persi|Arabi|Iran|Ameri|Afri|Europ|Germ|Mexi)(?:an|ans|can|cans|ean|a|ca)$|(?:British|English|Spanish|Turkish|Japanese|Chinese|"
                         r"French|Swedish|Danish|Dutch|Korean|Gulf|Delhi|Mumbai|Chennai|Bengaluru|Gujarat|Punjab|Kerala|Kolkata|Pune)$")


# ov r1 (Costco: "France, Sweden, Iceland, and new zealand"): the common words a place's name opens with
_BEFORE_A_PLACE = frozenset({"New", "North", "South", "East", "West", "Great", "United"})


def _lower_common(t: str) -> str:
    """An object filed in title case ("Cement and Ready Mix Concrete") in ordinary case; names and acronyms stay ("Chetak", "TP", "India"),
    but a capitalised word that follows an ordinary one in the same phrase goes with it ("cement Clinker" -> "cement clinker")."""
    # ov r1 ("fair and Handsome", "non-resident indian", "hotel hyatt regency chennai"): brands named as such, a place's word and two names on end stay
    m = re.search(r"\b(?:brands?|brand names?|names)\b[^.;]{0,30}?(?:\bsuch as\b|\blike\b|[-:–]|\bincluding\b)|\bunder the\b", t)
    t, kept = (t[:m.end()], t[m.end():]) if m else (t, "")
    out, prev, toks = [], False, re.split(r"(\s+)", t)
    names = {i for i in range(0, len(toks) - 2, 2) for a, b in [(toks[i], toks[i + 2])]
             if all(re.fullmatch(r"[A-Z][a-z]{2,}[,;.]?", x) and (re.sub(r"\W", "", x).lower() not in _common() or k == 0 and x in _BEFORE_A_PLACE) for k, x in enumerate((a, b)))
             and a[-1:].isalpha()}
    for i, tok in enumerate(toks):
        m = re.fullmatch(r"([A-Z][a-z]{2,})([,;.]?)", tok)
        if m and (i in names or i - 2 in names or _OF_A_PLACE.match(m.group(1))):
            out.append(tok)
            prev = False
        elif m and (m.group(1).lower() in _common() or prev):
            out.append(m.group(1).lower() + m.group(2))
            prev = not m.group(2)
        elif tok.strip():
            out.append(tok)
            prev = bool(re.fullmatch(r"[a-z][a-z\-]+", tok)) and tok not in ("and", "or", "of", "the", "in", "for", "with", "to")
        else:
            out.append(tok)
    return _hyphen_related("".join(out) + kept)


def _stem(w: str) -> str:
    w = w.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _name_words(t: str) -> set[str]:
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in _LEGAL}


def _verbs(acts: str) -> str | None:
    """'manufacturing and selling' -> 'makes and sells'; None when a word in it is not a known activity."""
    words = [w for w in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+|\s*&\s*", acts.strip()) if w]
    got = []
    for w in words:
        v = _ACTS.get(re.sub(r"^the\s+", "", w, flags=re.I).lower())
        if v is None:
            return None
        if v not in got:
            got.append(v)
    if not got:
        return None
    return T.join_and(got)          # int199: an item holding its own "and" is set apart with semicolons


def _activity(rest: str) -> str | None:
    """`rest` (what follows "is engaged in") said with plain verbs ("the manufacturing and sale of Cement" -> "makes and sells cement"),
    every later "and the sale of X" in it too; None when it does not open on a known activity with what it acts on."""
    m = _ACT_LIST.match(rest)
    if not m:
        return None
    verbs = _verbs(m.group(1))
    obj = rest[m.end():]
    gerund_only = all(w.lower().endswith("ing") for w in re.findall(r"[A-Za-z]+", m.group(1)) if w.lower() not in ("and", "the"))
    if verbs is None or not obj.strip() or (not m.group(2) and not gerund_only) or re.match(r"^\s*(?:and|&|,|or)\b", obj):
        return None                     # "engaged in Investment activities": not an activity with an object
    if verbs.endswith(" in") and re.match(r"^\s*in\s", obj):
        obj = re.sub(r"^\s*in\s", " ", obj)
    obj = re.sub(rf"\b(and|,)\s+(?:the\s+)?({_ACT}(?:(?:\s*,\s*(?:and\s+)?|\s+and\s+)(?:the\s+)?{_ACT})*)\s+of\s+(?:the\s+)?",
                 lambda x: f"{x.group(1)} {_verbs(x.group(2))} " if _verbs(x.group(2)) else x.group(0), obj, flags=re.I)
    if gerund_only:                     # "providing loans and making investments" -> "provides loans and makes investments"
        obj = re.sub(rf"\b(and|,)\s+({_ACT}){_KIND_OF}\s+(?!of\b)", lambda x: f"{x.group(1)} {_ACTS[x.group(2).lower()]} "
                     if x.group(2).lower().endswith("ing") else x.group(0), obj, flags=re.I)
    return f"{verbs} {_lower_common(obj.strip())}"


def _hyphen_related(t: str) -> str:
    return re.sub(r"\b(?!(?:and|or|the|for|with)\b)([a-z]{3,}) (related|based)\b(?=\s+(?!(?:out|in|at|on|to|with|from|upon)\b)[a-z])", r"\1-\2", t)


def rewrite(sentence: str, name: str) -> str:
    """One sentence of a company's own words said plainly of it by its printed name: an opening "The Co" / "The Company" / "We" / its
    filed name with its legal form ("Ramco Cements Ltd") becomes its short name; a boilerplate opener ("is engaged in the manufacturing
    and sale of", "is in the business of", "does trading of") becomes plain verbs ("makes and sells"); a bracketed aside with a figure
    ("(incorporated in 1936)") is left out. Its facts are kept as they are; what still reads as boilerplate is left for `weak` to refuse."""
    t = re.sub(r"\s+", " ", str(sentence or "")).strip()
    if not t or not name:
        return t
    short = T.short_name(name)
    t = re.sub(r"\s*\([^()]*\d[^()]*\)", "", t)                   # "(incorporated in 1936)", "(25 MMTPA)"
    t = re.sub(r"\s*\((?:[A-Z][A-Za-z&.\- ]{0,12}|the\s+[“\"][^”\"]+[”\"])\)", "", t)
    t = re.sub(r"\s*\((?:also known as|popularly known as|known as|hereinafter)\b[^()]*\)", "", t, flags=re.I)   # "(also known as HDFC)"   # "(NVCL)", "(J&K Bank)", (the "Company")
    t = plain_form(re.sub(r"\s+,", ",", t))
    t = re.sub(r"\b(provides?|offers?|has|have|with) (comprehensive|wide|diverse|broad|full|large|complete|diversified) range of\b", r"\1 a \2 range of", t)          # ov r1 (Tech Mahindra)
    t = re.sub(r"^(?:In particular|Specifically|Overall|In general|Generally), (?=[A-Za-z])", "", t)          # ov r1: "In particular, Martin Marietta supplies"
    t = re.sub(r"^(?:Incorporated|Established|Founded|Set up|Formed)\s+in\s+[^,]{2,40},\s*", "", t)   # "Incorporated in 1986, ..."
    # rel236 (AMD: "For data centers, we offer AI accelerators, microprocessors ..." was refused, and its line was its networking): whom it is for
    # said last
    if (m := re.match(r"^For ([^,.;]{3,60}), (?:we|(?:the|our) company) (?=[a-z]+ )", t)):
        t = "We " + t[m.end():].rstrip(" .") + f" for {m.group(1)}."
    head = re.match(r"^(.{2,140}?)\s(?=(?:is|are)\s)", t)
    if head:                     # "NTPC (National Thermal Power Corporation) Ltd along with its subsidiaries/ associates & JVs is ..."
        h = re.sub(r"\s*\([^()]{2,60}\)", "", head.group(1))
        h = re.sub(r"\s+(?:along\s+with|together\s+with|and)\s+its\s+(?:subsidiaries|group companies|associates)\b.*$", "", h)
        t = h + t[head.end(1):]
    if re.match(r"^(?:is|are|was|has|have)\b", t):
        return ""                                                # a fragment cut from its subject
    fig = re.search(r"\d", t)
    if fig:                                                        # "... with over 4 decades of experience": a closing aside with a figure
        cut = [m.start() for m in re.finditer(r",?\s+(?:with|having|since|from|across|for(?=\s+(?:over|more than|nearly|almost|about|the (?:last|past))\s))\s", t[:fig.start()])]
        if cut and re.match(r",?\s+(?:with|having)\s+(?:up to|less|fewer|under|below|between|at least|no more|a capacity)\b", t[cut[-1]:]) and re.search(r"\bthe (?:[\w'’]+ )?(?:leading|largest|biggest|only|first|top)\b", t[:cut[-1]]):
            return ""          # ov r1 ("Embraer is the leading manufacturer of jets", of "... with up to 150 seats"): the first of its kind only with what is cut
        if cut and len(re.findall(r"[A-Za-z]+", t[:cut[-1]])) >= 6:
            if re.match(r",?\s+for\s", t[cut[-1]:]) and re.match(r"(?:has|have) been\b", _without_name(t[:cut[-1]], name).strip()):
                return ""          # ("Hatsun has been in business", of "... for over 50 years"): the years were what it said
            t = t[:cut[-1]].rstrip(" ,")
            t = re.sub(r"(?:\s+at\s+(?:base\s+)?\w+)?\s+(?:ranging|starting|beginning|priced|dating|valued)$", "", t)          # ov r1: "home styles at base prices ranging"
            # "a business corporation that has, since 1925, been", "a company that was spun off from 3M in 2024", "projects, along with 1.2 GW"
            t = re.sub(r"(?:,?\s+(?:that|which)\s+(?:has|have|had|was|were|is|are)(?:\s+been(?:\s+in\s+operation)?|\s+spun\s+off)?|,?\s+(?:along|together|as well))$", "", t)
    # ov r1 (Premier Energies: "Premier Energies Limited specializes in ..."): its own name with its legal form is its name, whatever the verb
    t = re.sub(rf"^{re.escape(short)}(?:,?\s+(?:Limited|Ltd|Inc|Corp|Corporation|Company|Co|plc)\b\.?)+(?:,(?=\s+(?:is|are|was|has|have)\b))?(?=,?\s+[a-z])", lambda _m: short, t, flags=re.I)
    # ("Canadian Natural Resources Limited, or CNRL or Canadian Natural is a senior ..."): its short names left out
    t = re.sub(r"^([^,]{3,60}), or (?:[A-Z][\w&.]*\s?){1,4}(?:or (?:[A-Z][\w&.]*\s?){1,4})?(?<=\s)(?=(?:is|are)\s)", r"\1 ", t)
    subj_end = 0
    m = _SUBJ_ANY.match(t)
    if m and not re.match(r"\s+of\b", t[m.end():]):          # ov r1 ("The Bank of New York Mellon Corporation" is a name, not "the Bank")
        subj_end = m.end()
    else:
        verb = re.search(r"\s(?=(?:is|are|was|has|have|does|deals|operates|makes|manufactures|provides|offers|engages|produces|sells|"
                         r"supplies|runs|owns?|builds|trades|distributes|markets|designs|develops)\b)", t)
        for v in (verb, re.search(r",", t)):           # the subject up to its verb ("i3 Verticals, Inc. is"), else up to a comma
            if not v or not 0 < v.start() <= 90:
                continue
            head = t[:v.start()].rstrip(" ,")
            hw = _name_words(head)
            if hw and hw <= _name_words(name) | {"the"} and (head[:1].isupper() or head[:1] == short[:1]):
                subj_end = v.start()
                break
    if subj_end:
        t = short + re.sub(r"^,\s+(?=(?:is|are|was|has|have|manufactures|makes|provides|offers|operates|designs|develops|produces|sells)\b)",
                           " ", t[subj_end:])
    elif re.match(r"^We\s", t):
        t = _we(t, short)
        if not t:
            return ""
    body = t[len(short):] if t.startswith(short) else None
    if body is not None:
        lead = re.match(r"^((?:\s*,\s*(?:a|an|the|which is|incorporated|headquartered|based|part of)\b[^,]{2,90},)?)\s*", body)
        aside, rest = lead.group(1), body[lead.end():]
        o = _OPENER.match(rest)
        if o:
            act = _activity(rest[o.end():])
            if act:                                       # (what it "is also engaged in" is not what it mainly does: Newmont's copper, after its gold)
                also = "also " if "also" in o.group(0).lower().split() else ""
                t = f"{short}{aside} {also}{act}"
    # ov r1 ("Southern Copper believes Southern Copper Corporation is one of the largest ..."): what a company believes of itself, its name said once
    if (m := re.match(re.escape(short) + r"\s+(?:also\s+)?believes\s+(?:that\s+)?(.{1,60}?)\s+is\s+(?=(?:a|an|one|the|among)\b)", t)) and \
            (m.group(1).lower() in ("it", "the company") or _name_words(m.group(1)) <= _name_words(name) | {"the"}):
        t = f"{short} says it is {t[m.end():]}"
    if short.lower() not in t.lower():          # ov r1: "Through its two wholly owned title underwriting subsidiaries, ITIC and NITIC, the Company underwrites"
        t = re.sub(r", the (?:Company|Corporation) (?=[a-z]+s\b)", lambda _m: f", {short} ", t, count=1)
    t = _MID_OPENER.sub(_mid, t)
    t = re.sub(r"\s+([.,;:])(?=\s|$)", r"\1", re.sub(r"\s+", " ", t)).strip()
    # ov r1: "GlaxoSmithKline Pharmaceuticals research, manufacture and make available", "Reliance Communications own and operate": one company, one voice
    if (m := re.match(re.escape(short) + rf"\s+({_VERBS_OF_WORK}(?:, {_VERBS_OF_WORK})*,? and {_VERBS_OF_WORK})\b(?= \w)", t)):
        t = t[:m.start(1)] + re.sub(r"\b(?!and\b)[a-z]+", lambda v: _third(v.group(0)), m.group(1)) + t[m.end():]
    t = re.sub(rf"\bdoes\s+({_ACT})\s+of\s+(?=\w)", lambda m: (_verbs(m.group(1)) or "does") + " ", t, flags=re.I)          # "and does Generation of Power"
    t = re.sub(rf"^({re.escape(short)}), (?=is\b)", r"\1 ", t)          # "UltraTech Cement, is the world's largest"
    return t if not t or t.startswith(short) else t[:1].upper() + t[1:]


def _mid(m) -> str:
    """"a banking company engaged in providing banking services" -> "a banking company that provides banking services"."""
    verbs = _verbs(m.group(2))
    gerund_only = all(w.lower().endswith("ing") for w in re.findall(r"[A-Za-z]+", m.group(2)) if w.lower() not in ("and", "the"))
    if verbs is None or not (m.group(3) or gerund_only) or re.match(r"^\s*(?:and|&|,|or)\b", m.string[m.end():]) or \
            "are" in (m.group(1) or ""):        # a plural subject ("JSW Energy and its subsidiaries are engaged in") is left as it is
        return m.group(0)
    return f" {'also ' if m.group(1) and 'also' in m.group(1) else ''}{verbs} " if m.group(1) else f" that {verbs} "


_WE_VERB = {"are": "is", "have": "has", "do": "does", "were": "was", "go": "goes"}


_AS_IS = {"built", "grew", "sold", "made", "began", "became", "had", "did", "can", "could", "may", "might", "will", "would", "should", "must"}


def _third(v: str) -> str:
    low = v.lower()
    if low in _WE_VERB:
        return _WE_VERB[low]
    if low in _AS_IS or low.endswith("ed") and not re.search(r"(?:ee|embe|she|we)d$", low):          # ov r1 ("Relmada substantially redesigned"): said of the past, or a "will"
        return v
    if re.search(r"(?:s|sh|ch|x|z|o)$", low):
        return v + "es"
    if re.search(r"[^aeiou]y$", low):
        return v[:-1] + "ies"
    return v + "s"


# a verb said again after its first object ("acquire land and build homes"), before any word that opens a clause of its own
_VERB_LATER = re.compile(r"^((?:(?!\b(?:that|which|who|to|help\w*|can|may|will|where|so|and)\b)[^.;,])+\s+and\s+)((?:build|sell|make|develop|operate|manage|control|provide|offer|manufacture|"
                         r"distribute|design|own|lease|deliver|install|serve|produce|construct)(?:\s+(?:or|and)\s+(?:build|sell|operate|manage|control|own|lease|install|deliver))?)\b(?=\s+[a-z])")


_VERBS_OF_WORK = "(?:research|acquire|develop|redevelop|own|operate|manage|lease|build|sell|make|provide|design|manufacture|market|distribute)"
_BARE_LIST = re.compile(rf"(?<=, ){_VERBS_OF_WORK}(?:, {_VERBS_OF_WORK})*,? and {_VERBS_OF_WORK}\b(?= [a-z])")
_AND_BARE = re.compile(r"^((?:(?!\b(?:that|which|who|to|help\w*|can|may|will|where)\b)[^.;])+\s+and\s+)(report|conduct|do)\b(?=\s+(?:not\s+)?[a-z])")


def _we(t: str, short: str) -> str:
    """"We design, develop and sell chips for our customers." -> "<Name> designs, develops and sells chips for its customers."; "" when
    the sentence says "we" or "us" again (its verbs could not all be put right)."""
    m = re.match(r"^We\s+((?:also|now|(?!supply|apply|rely|comply)[a-z]+ly)\s+)?([a-z]+)((?:\s*,\s*[a-z]+)*(?:\s*,?\s+and\s+[a-z]+)?)\b", t)
    if not m:
        return ""
    rest = t[m.end():]
    if re.search(r"\b(?:we|us|ourselves|we're|we've)\b", rest, re.I):
        return ""
    first = _third(m.group(2))
    more = m.group(3) or ""
    if more:
        words = re.findall(r"[a-z]+", more)
        cand = [w for w in words if w != "and"]
        # a list of bare verbs ("design, develop and sell") is conjugated whole; a word list that is not all verbs is left for the check
        if not all(re.fullmatch(r"[a-z]{3,}", w) and not w.endswith(("ing", "ed", "ly", "tion", "s")) for w in cand):
            return ""
        for w in cand:
            more = re.sub(rf"\b{w}\b", _third(w), more, count=1)
    rest = _VERB_LATER.sub(lambda x: x.group(1) + re.sub(r"\b(?!(?:and|or)\b)[a-z]+", lambda v: _third(v.group(0)), x.group(2)), rest)          # ov r1: "acquires and develops land and build homes"
    # ov r1: "owns, operates, manages, provides lending for, acquire, develop and redevelop", "provides products and report results", "owns nothing and do not operate"
    rest = _BARE_LIST.sub(lambda x: re.sub(r"\b(?!and\b)[a-z]+", lambda v: _third(v.group(0)), x.group(0)), rest)
    rest = _AND_BARE.sub(lambda x: x.group(1) + _third(x.group(2)), rest)
    rest = re.sub(r"\bour\b", "its", rest)
    rest = re.sub(r"\bOur\b", "Its", rest)
    rest = re.sub(r"\bours\b", "its", rest)
    return f"{short} {(m.group(1) or '')}{first}{more}{rest}"


_FIRST_PERSON = re.compile(r"\b(?:we|us|we're|we've|our|ours|ourselves)\b", re.I)
_DEFINED = re.compile(r"\s*\((?:(?:collectively|together|hereinafter|herein|also|sometimes|the|or|and|as|referred to)\s*,?\s+)*[“\"][^()]*\)")


_FORMED = re.compile(r",? an? (?:[A-Z]\w+ ){1,3}(?:corporation|limited partnership|limited liability company|statutory trust|real estate investment trust|exempted company)"
                     r"(?: \([^)]*\))?,(?: (?:together with|and) its (?:consolidated |wholly[- ]owned )?subsidiaries,?)?(?= (?:is|are|was|has|owns|operates|through)\b)")
_GLOSSED = re.compile(r", or (?:an? |the )?[“\"]?[A-Z][A-Za-z&]*[A-Z]s?[”\"]?,(?= )")


_SPELLED = re.compile(r"((?:[A-Z][a-z]+ (?:(?:and|of|for|the) )?){4,}[A-Z][a-z]+)(?:,? or|,)? ?\((?:the )?[“\"]?([A-Z][A-Za-z]{3,}[A-Z]s?)[”\"]?\)")


def _called_by(m) -> str:
    """ov r1 (Caribou Biosciences: "a clinical-stage Clustered Regularly Interspaced Short Palindromic Repeats genome-editing biopharmaceutical company"): of a thing with a
    name of five words or more, the letters it gives are what anyone calls it (CRISPR). Its own letters only."""
    want, words = m.group(2).lower().rstrip("s"), re.findall(r"[A-Z][a-z]+", m.group(1))
    return m.group(2) if len(words) >= 5 and want[0] == words[0][0].lower() and _in_order(want, m.group(1).lower()) else m.group(0)


def _in_order(letters: str, words: str) -> bool:
    at = iter(words)
    return all(c in at for c in letters)


_BANK_ACT = re.compile(r",?(?:(?: and)? (?:is )?(?:registered|organi[sz]ed|regulated))? (?:under|pursuant to|as defined (?:by|in)) the (?:BHCA|BHC Act|GLB Act)\b(?! of)")
_GIVES_BHC = re.compile(r"\([“\"]?(?:BHC|FHC)[”\"]?\)")
_BHC = re.compile(r"\b(?:an? )?(BHC|FHC)\b(?! Act)")
_BANK_WORDS = {"BHC": "bank holding company", "FHC": "financial holding company"}


def plain_form(t: str) -> str:
    """ov r1 ("American Healthcare REIT, Inc., a Maryland corporation, is a self-managed real estate investment trust, or REIT, that acquires ..."): a line
    without its law form and without the letters it gives a thing of its own, and a US bank holding company in words ("KeyCorp is a BHC under the BHCA and
    one of the nation's largest ...")."""
    t = _BANK_ACT.sub("", str(t or ""))
    if not _GIVES_BHC.search(t):
        t = _BHC.sub(lambda m: ("a " if m.group(0)[0] in "aA" else "") + _BANK_WORDS[m.group(1)], t)
    return _GLOSSED.sub("", _FORMED.sub("", _SPELLED.sub(_called_by, str(t or ""))))


def tidy(text: str) -> str:
    """ov r1 ("the subsidiary bank.It has", "Finance Company(NBFC)", "Triumph Financial, Inc. (“we,” “Triumph Financial” or the “Company”)"): a text's missing
    spaces after a full stop and before a bracket put back, and a filing's defined terms in brackets left out."""
    t = re.sub(r"(?<=[a-z]{3})\.(?=[A-Z][a-z])", ". ", str(text or ""))
    t = re.sub(r"(?<=[A-Za-z]{3})\((?=[A-Z]{2,})", " (", t)
    t = re.sub(r"(?<=[a-z0-9]),(?=[A-Z][a-z]{2})", ", ", t)          # "Incorporated in 2000,Tejas Networks Ltd designs"
    t = re.sub(r"(?<=[a-z] )&(?=[A-Z][a-z]{2})", "& ", t)          # "IT Sales &Services" (ov r32)
    t = re.sub(r"\b(including|such as), (?=[a-z])", r"\1 ", t)          # "maritime-related services including, cargo handling"
    t = re.sub(r"(?<=[a-z]{3})(?: -|- )(?=(?:based|led|focused|driven|owned|related|grade|scale)\b)", "-", t)          # "a trading -led company"
    t = re.sub(r"^((?:(?!\b(?:an?|the|as|by|our|its|this)\b|[.!?] ).)*(?<![\w-])[a-z-]+s) Company(?=\.? *$|\. )", r"\1", t)          # "with secured business loans Company."
    t = re.sub(r"\bin (the )?manufacturer (?=(?:and|&) (?:sales?|exports?|supply|trading|marketing|distribution)\b)", r"in \1manufacture ", t)          # "is engaged in the manufacturer and sale of"
    t = plain_form(t)
    t = _one_subject(t)
    if t.count('"') % 2 == 0:
        t = re.sub(r'"([^"]+)"', lambda x: f'"{x.group(1).strip()}"', t)          # 'with " Mafatlal" being one of ...'
    return re.sub(r"\s+([.,;:])(?=\s|$)", r"\1", _DEFINED.sub("", t))


def by_name(sentence: str, name: str) -> str:
    """ov r1 ("What it does: We are a ..."): a sentence that speaks as "we" said of the company by its name; "" when it can't be put so, or tells its past
    ("We initially served ..."). Any other sentence as it is."""
    # "US" is a country and "we" a word: only the pronoun counts
    said = lambda t: any(m.group(0) != "US" for m in _FIRST_PERSON.finditer(t))          # noqa: E731
    if not said(sentence):
        return sentence
    if re.match(r"^We\s+(?:initially|originally|formerly|previously|commenced|began|started|were|was)\b", sentence):
        return ""
    t = rewrite(sentence.strip(), name)
    return "" if not t or said(t) else t + " "


def garbled(line: str) -> str:
    """Why a line reads as garbled or run together ("" when it does not): a missing article ("across globe"), a misspelling, a heading run
    into it ("Business Overview:"), two sentences with no stop between them, a word joined to itself ("Cement and Cement"), a cut name."""
    if _scraped(str(line or "")):
        return "a page's mark-up in it"
    for rx, why in _GARBLED:
        if rx.search(str(line or "")):
            return why
    return ""
