"""A: the word rules stage A reads companies' own words with (plan 3.3: depth184's product_phrases, names_product, name_acronyms and
industry_far, rebuilt here as features; v1 keeps its own copies until release 3 removes it).

Everything here is pure text work on what it is given: no store, no AI."""
from __future__ import annotations

import re
import unicodedata

DESCRIBED_HEAD = 1000         # the opening of a description read for the product: where a company says what it does
QUOTE_MAX = 260               # a quote is a verbatim slice of the description of at most this many characters
REGION_WORDS = {"india", "indian", "us", "usa", "united", "states", "america", "american", "global", "world", "listed"}
# words of a name that say nothing of which business (theme_base.NAME_GENERIC, kept here so the engine does not read v1's module state)
GENERIC = {"and", "or", "of", "the", "for", "in", "to", "with", "by", "on", "from", "other", "others", "own", "their", "they", "them",
           "company", "companies", "firms", "players", "business", "businesses", "group", "groups", "service", "services", "product",
           "products", "goods", "consumer", "consumers", "customer", "customers", "client", "clients", "makers", "maker", "producers",
           "producer", "suppliers", "supplier", "providers", "provider", "sellers", "seller", "owners", "owner", "operators", "partners",
           "specialty", "speciality", "diversified", "integrated", "sized", "small", "smaller", "large", "larger", "mid", "scale", "wide",
           "broad", "general", "focused", "led", "based", "commercial", "segment", "segments", "related", "allied", "plus", "new",
           "solutions", "systems", "stocks", "stock", "sector", "theme", "industry", "industries", "space", "domestic"}
# r3m: the words any maker's goods are called by (v1's p0ac theme_base.WORDS_GENERIC, as p0ac wrote it): a theme word of these ("cooling
# components") never makes a layer's item the theme's product ("engineered components" of an auto-parts layer), and never is a layer's
# work said in a company's words
WIDE_WORDS = {"component", "components", "part", "parts", "equipment", "equipments", "product", "products", "system", "systems", "solution",
              "solutions", "service", "services", "material", "materials", "goods", "device", "devices", "accessory", "accessories",
              "trading", "trader", "traders", "room", "rooms", "unit", "units", "item", "items", "supplies", "supply", "inputs", "input",
              "makers", "maker", "manufacturer", "manufacturers", "manufacturing", "producer", "producers", "supplier", "suppliers",
              "provider", "providers", "players", "firms", "related", "allied", "works", "technology", "technologies", "platform", "platforms"}
_SUFFIXES = ("ations", "ation", "ings", "ing", "ers", "er", "ies", "es", "s", "ed")
_ACRONYM = re.compile(r"\b([A-Z]{2,5})(s?)\b")
# words of an official industry's name that say nothing of which business it is (depth184 _INDUSTRY_PLAIN)
INDUSTRY_PLAIN = {"product", "products", "service", "services", "equipment", "equipments", "industrial", "industries", "industry", "goods",
                  "consumer", "consumers", "allied", "other", "others", "diversified", "miscellaneous", "general", "commodit", "commodities",
                  "capital", "basic", "material", "materials", "durable", "durables", "discretionary", "staples", "manufactur",
                  "manufacturing", "trading", "holding"}


def norm(t) -> str:
    """Text as quotes are compared (gates.membership._norm's rule): lower case, punctuation as spaces, one space."""
    t = unicodedata.normalize("NFKC", str(t or ""))
    return " ".join(re.sub(r"[^\w%₹$.]+", " ", t.lower()).split())


def quote_in(quote: str, text: str) -> bool:
    """Whether `quote` appears verbatim in `text` (case and spacing aside), and is long enough to say something (12 characters)."""
    q = norm(quote)
    return len(q) >= 12 and q in norm(text)


def stem(w: str) -> str:
    """A word's stem for product phrases: its ending off ("conditioners" and "conditioning" one, "motorcycles" and "motorcycle" one)."""
    w = w.lower()
    for suf in _SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            w = w[:-len(suf)]
            break
    return w[:-1] if w.endswith("e") and len(w) >= 5 else w


def stems(text) -> list[str]:
    return [stem(w) for w in re.findall(r"[A-Za-z]+", str(text or ""))]


def word_set(text) -> set[str]:
    """Stems of a text's words of four letters or more, generic and region words aside."""
    return {stem(w) for w in re.findall(r"[A-Za-z]{4,}", str(text or "")) if w.lower() not in GENERIC and w.lower() not in REGION_WORDS}


def name_acronyms(name: str, theme: str) -> dict[str, list[str]]:
    """{acronym: the theme's words it stands for} for each acronym of `name` that is the initials of consecutive words of the theme's name
    ("AC": ["air", "conditioners"] of "Air conditioners (room ACs ...)")."""
    tw = re.findall(r"[A-Za-z]+", str(theme or ""))
    out: dict[str, list[str]] = {}
    for m in _ACRONYM.finditer(str(name or "")):
        a = m.group(1)
        for i in range(len(tw)):
            span = tw[i:i + len(a)]
            if len(span) == len(a) and "".join(w[0] for w in span).upper() == a and not any(w.isupper() for w in span):
                out[a] = [w.lower() for w in span]
                break
    return out


def theme_acronyms(theme: str) -> set[str]:
    """The acronyms a theme's name writes in capitals ("AC" of "room ACs", "IT", "NBFC", "HVAC"), a plural "s" aside; "US" too."""
    return {m.group(1) for m in _ACRONYM.finditer(str(theme or ""))}


def product_phrases(theme: str, layers=(), terms=()) -> list[dict]:
    """[{"words": [stems], "said": the phrase as written, "acronym": capitals or "", "of": "theme" | "layer" | "term"}]: the theme's product
    as its name says it (the words before a bracket, and each item inside it), each acronym the name spells out with the words it stands for,
    each item of a layer's name that carries a word of the theme's or an acronym, and each concept term given (`terms`, the AI's expansion,
    validated by recall.concept_terms). A one-word item of the theme's name stands alone ("Cement")."""
    theme = str(theme or "")
    head = re.split(r"\(", theme)[0]
    inside = re.findall(r"\(([^)]*)\)", theme)
    tw = {stem(w) for w in re.findall(r"[A-Za-z]{2,}", theme) if w.lower() not in GENERIC and w.lower() not in REGION_WORDS
          and w.lower() not in WIDE_WORDS}
    out, seen = [], set()

    def add(item: str, of: str):
        words = [w for w in re.findall(r"[A-Za-z]+", item) if w.lower() not in GENERIC and w.lower() not in REGION_WORDS]
        if not words:
            return
        acr = next((w.rstrip("s") for w in words if re.fullmatch(r"[A-Z]{2,5}s?", w)), "")
        spelled = name_acronyms(acr, theme).get(acr) if acr else None
        st = []
        for w in words:
            if acr and w.rstrip("s") == acr and spelled:
                st += [stem(x) for x in spelled]
            elif not re.fullmatch(r"[A-Z]{2,5}s?", w):
                st.append(stem(w))
        if of == "layer" and not acr and not (len(st) >= 2 and any(x in tw for x in st)):
            return          # a layer's item: two words or more, one of them the theme's, or an acronym
        if of == "theme" and len(st) == 1 and len(st[0]) < 4 and not acr:
            return
        if of in ("theme", "term") and len(st) == 1 and not acr and words[0].lower() in INDUSTRY_PLAIN:
            return          # design r2: a lone word that says no business ("Capital" of "Capital goods") is no product of its own
        k = (tuple(st), acr)
        if k not in seen and (st or acr):
            seen.add(k)
            p = {"words": st, "said": " ".join(words), "acronym": (acr + "s") if acr and spelled else acr, "of": of}
            if acr and not spelled and st:
                # vet (NCC, "turnkey EPC contracts ... end-to-end infrastructure solutions", counted in IT services' "IT infrastructure,
                # cloud and systems integration"): an acronym the theme's name does not spell out stays part of its phrase, said where the
                # item says it ("IT infrastructure", "small lending NBFCs"), never the other words alone
                p["lead" if words[0].rstrip("s") == acr else "trail"] = acr
            out.append(p)

    for item in [head] + [p for x in inside for p in re.split(r"\band\b|,|/|&", x)]:
        add(item, "theme")
    for name in layers or ():
        for item in re.split(r"\band\b|,|/|&", str(name or "")):
            add(item, "layer")
    for t in terms or ():
        add(str(t), "term")
    return out


def _word_spans(text: str) -> list[tuple[str, int, int]]:
    return [(stem(m.group(0)), m.start(), m.end()) for m in re.finditer(r"[A-Za-z]+", text)]


def find_phrase(text: str, phrases: list[dict], head: int = DESCRIBED_HEAD) -> tuple[dict, int, int] | None:
    """(the phrase, start, end) of the first of `phrases` the opening of `text` says: its words one after the other in any of their forms,
    or its acronym in capitals; None when it says none. Earliest position wins, so the principal business is read first."""
    t = str(text or "")[:head]
    ws = _word_spans(t)
    best = None
    for p in phrases:
        st = p["words"]
        if st:
            for i in range(len(ws) - len(st) + 1):
                if [w for w, _a, _b in ws[i:i + len(st)]] == st:
                    if p.get("lead") and not re.search(r"\b" + re.escape(p["lead"]) + r"s?[\s-]*$", t[:ws[i][1]]):
                        continue
                    if p.get("trail") and not re.match(r"[\s-]*" + re.escape(p["trail"]) + r"s?\b", t[ws[i + len(st) - 1][2]:]):
                        continue
                    if best is None or ws[i][1] < best[1]:
                        best = (p, ws[i][1], ws[i + len(st) - 1][2])
                    break
        if p.get("acronym"):
            m = re.search(r"\b" + re.escape(p["acronym"]) + r"\b", t)
            if m and (best is None or m.start() < best[1]):
                best = (p, m.start(), m.end())
    return best


def names_product(text: str, phrases: list[dict]) -> str:
    """The phrase of `phrases` the opening of a description says, as written in the theme's or layer's name; "" when it says none."""
    got = find_phrase(text, phrases)
    return got[0]["said"] if got else ""


_SENT_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9“\"(])")


def sentence_at(text: str, pos: int) -> tuple[int, int]:
    """The (start, end) of the sentence of `text` holding position `pos`."""
    text = str(text or "")
    start = 0
    for m in _SENT_END.finditer(text):
        if m.end() <= pos:
            start = m.end()
        else:
            return start, m.start()
    return start, len(text.rstrip())


# design r2: a clause that describes another company (a parent or group: "a subsidiary of Nirma Limited, a diversified conglomerate with
# interest in consumer products, cement, ..."): its words name that company's businesses, never this one's
_OTHER_CO = re.compile(r"\b(?:subsidiary|part|unit|arm|member|division) of\b|\b(?:promoted|owned|controlled) by\b|\bits parent\b", re.I)
_OTHER_SAYS = re.compile(r"\bconglomerate\b|\binterests? (?:in|across|spanning)\b|\bpresence (?:in|across)\b|\bbusinesses (?:in|across|of)\b",
                         re.I)


def own_words(text: str) -> str:
    """`text` with each clause that describes another company (its parent or group: a marker such as "a subsidiary of", then that company's
    interests) blanked to spaces, so positions keep; the rest of the sentence before the marker stays."""
    t = str(text or "")
    out = list(t)
    for m in _OTHER_CO.finditer(t):
        _s, e = sentence_at(t, m.start())
        if _OTHER_SAYS.search(t, m.end(), e):
            out[m.start():e] = " " * (e - m.start())
    return "".join(out)


# harness184 (the golden harness read the map's cut line before a company's whole stored description, unlike production: read whole, a theme's
# word anywhere in it placed the company, Info Edge's "99acres.com (online real estate)" among its brands a core residential developer, IndusInd
# Bank's "It is also India's 2nd largest microfinance lender" a core microfinance lender, Jyoti CNC's "tools for companies in Aerospace,
# Defence ..." a core defence maker): what a company states as its own business is its first business sentence, and a word of it said as
# whom it serves is its customers' business, never its own.
# A full stop after a legal form, an initial or an abbreviation ends no sentence ("Swan Mills Ltd. (SML), a manufacturer ..."); one after
# "R&D" does
_LEAD_END = re.compile(r"(?<![\s.][A-Z]\.)(?<!^[A-Z]\.)(?<!\bInc\.)(?<!\bINC\.)(?<!\bCorp\.)(?<!\bLtd\.)(?<!\bLTD\.)(?<!\bCo\.)(?<!\bPvt\.)(?<!\bNo\.)"
                       r"(?<!\bSt\.)(?<!\bDr\.)(?<=[.!?])\s+(?=[A-Z0-9“\"(])"
                       # a page's section heading run into the text with no full stop ("... Small Finance Bank Business Overview: CSFBL ...")
                       r"|\s+(?=(?:Business|Company|Corporate)\s+(?:Overview|Profile|Segments?|Verticals?|Divisions?|Model|Description|"
                       r"Footprint|Areas?|evolution)\b|Products?\s+(?:Offerings?|Portfolio|Profile|Range|&\s+Applications)\b|Parentage\b|"
                       r"Market\s+Position\b|Industries\s+Served\b|Key\s+Highlights?\b)")


def sentences(text: str) -> list[tuple[int, int]]:
    """harness184: the (start, end) of each sentence of `text`, a page's section heading run into it ending one too, positions kept."""
    t = str(text or "")
    out, start = [], 0
    for m in _LEAD_END.finditer(t):
        if t[start:m.start()].strip():
            out.append((start, m.start()))
        start = m.end()
    if t[start:].strip():
        out.append((start, len(t.rstrip())))
    return out


LEAD_MAX = 3                  # harness184: the sentences a description's opening runs to at most
# what a company does, besides v1's business words (theme_data.BUSINESS): "NCC Limited undertakes turnkey EPC contracts and BOT projects"
_DOES = re.compile(r"\b(?:undertak\w*|construct\w*|builds?|building|execut\w*|manag(?:es|ing)|owns|runs|lends|lending|financ(?:es|ing)|"
                   r"trad(?:es|ing)|invests?|investing)\b", re.I)


def lead_span(text: str) -> tuple[int, int]:
    """harness184: the (start, end) of a company's opening in `text`: its sentences from the first up to its first business sentence (v1's
    theme_data.business_sentence reading: one that names what it does, another company's name aside), at most LEAD_MAX, a sentence that
    tells only its history ("JFSL was originally incorporated as ... in July, 1999 under the Companies Act 1956": a word of its founding with
    no verb of what it does now) blanked out by the caller's reading (own_phrase); (0, 0) with no words."""
    spans = sentences(text)
    if not spans:
        return 0, 0
    from ...intel import theme_data as D
    t = str(text or "")
    end = spans[min(len(spans), LEAD_MAX) - 1][1]
    for a, b in spans[:LEAD_MAX]:
        said = D._NAMED_COMPANY.sub("another company", t[a:b])
        if (D.BUSINESS.search(said) or _DOES.search(said)) and not history_only(t, a, b):
            end = b
            break
    return spans[0][0], end


# a founding clause that opens a sentence ("Incorporated in 2003, GSS Infotech Ltd in the business of IT & ITES"): the rest is what it does
_FOUNDED_LEAD = re.compile(r"^\s*(?:originally\s+)?(?:incorporated|established|founded|set\s+up|formed|promoted)\b[^,.;]{0,60}?\b(?:in|on)\s+"
                           r"(?:\w+\s+)?(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?(?:1[89]|20)\d\d\s*,", re.I)


def history_only(text: str, a: int, b: int) -> bool:
    """harness184: whether the sentence [a, b) of `text` tells only the company's history (v1's business_sentence reading: a word of its
    founding and no verb of what it does now, another company's name aside), a founding clause it opens with read as no history."""
    from ...intel import theme_data as D
    s = D._NAMED_COMPANY.sub("another company", _FOUNDED_LEAD.sub("", str(text or "")[a:b]))
    return bool(D._HISTORY.search(s)) and not D._NOW_VERB.search(s)


_SELF_HEAD = re.compile(r"\s*(?:[A-Z][\w&-]*(?:\s+[A-Z&][\w&-]*){0,3}\s*:\s*)?")       # a run-in heading ("Market Position :")
_SELF_IS = re.compile(r"\b(?:is|are)\b")
_NAME_PLAIN = {"the", "limited", "ltd", "inc", "corp", "corporation", "company", "co", "india", "indian", "plc", "llc", "holdings", "group"}


def self_spans(text: str, name: str) -> list[tuple[int, int]]:
    """harness184: the sentences, in the opening of `text` (DESCRIBED_HEAD), in which the company names itself and says what it is (its
    name's first word opening the sentence, a run-in heading aside, and "is" or "are" within its first 200 characters: "Science
    Applications International Corporation (herein referred to as "SAIC" ...) is a leading provider of ... information technology
    ("IT") services"): its own account of its business as much as its first business sentence is."""
    words = [w for w in re.findall(r"[A-Za-z][\w&'-]*", str(name or "")) if w.lower() not in _NAME_PLAIN and len(w) >= 3]
    if not words:
        return []
    t = str(text or "")
    out = []
    for a, b in sentences(t):
        if a >= DESCRIBED_HEAD:
            break
        h = _SELF_HEAD.match(t, a)
        st = h.end() if h else a
        if t[st:st + len(words[0])].lower() == words[0].lower() and _SELF_IS.search(t[st:min(b, st + 200)]):
            out.append((a, b))
    return out


def opening(text: str, name: str = "") -> str:
    """harness184: a company's opening as own_phrase reads it (lead_span, its history aside, and each sentence in which it names itself and
    says what it is), the rest blanked, positions kept."""
    t = str(text or "")
    a, b = lead_span(t)
    work = list(" " * a + t[a:b])
    for x, y in sentences(t[:b]):
        if history_only(t, x, y):
            work[x:y] = " " * (y - x)
    for x, y in self_spans(t, name):
        if x >= b:
            work += list(" " * (x - len(work))) + list(t[x:y])
    return "".join(work)


def whom_blanked(text: str) -> str:
    """harness184: `text` with each word said as whom the company serves (for_whom) blanked, positions kept: its own words about its own
    business ("serving customers across the telecom and data centre sectors" says no telecom business of its own)."""
    t = str(text or "")
    out = list(t)
    for m in re.finditer(r"[A-Za-z][\w&'-]{2,}", t):
        if for_whom(t, m.start(), m.end()):
            out[m.start():m.end()] = " " * (m.end() - m.start())
    return "".join(out)


_LIST_OPEN = re.compile(r"\b(?:including|includes|such as|like|comprising|namely|viz\.?)\s", re.I)


def list_size(text: str, a: int) -> int:
    """harness184: the commas of the list the phrase at `a` is an item of, when its sentence (sentences) opens one before it in so many
    words ("including", "such as", "like", "comprising", "namely"): from that word to the sentence's end; 0 when none does. LG
    Electronics' "across key categories, including washing machines, refrigerators, panel televisions, inverter air conditioners and
    microwaves" is 3; Havells' "a wide spectrum of products, including Industrial & Domestic Circuit Protection Devices, Cables & Wires,
    Motors, Fans, ..." a dozen."""
    t = str(text or "")
    s, e = next(((x, y) for x, y in sentences(t) if x <= a < y), (a, a))
    opens = [m.end() for m in _LIST_OPEN.finditer(t, s, a)]
    return _ASIDE.sub(",", t[opens[-1]:e]).count(",") if opens else 0


# words that introduce whom a company serves, right before a list holding the phrase ("serving customers across the", "tools for companies in",
# "used by", "caters to industries like", "lending to")
_FOR_WHOM_HEAD = re.compile(r"\b(?:serv(?:e|es|ed|ing)|cater(?:s|ed|ing)?\s+to|used\s+(?:by|in|across)|for\s+(?:use\s+(?:by|in)\s+)?"
                            r"(?:(?:the|its|their|our|major|leading|key)\s+)?(?:companies|customers|clients|players|industries|sectors|OEMs|"
                            r"manufacturers|users)\s+(?:in|across|of|like|such\s+as|including)|(?:customers|clients|end[- ]users|industries|"
                            r"sectors|segments|markets)\s+(?:in|across|like|such\s+as|including|served|of)|industries\s+served|"
                            r"(?:suppl(?:y|ies|ying)|sell(?:s|ing)?|lend(?:s|ing)?|loans?|financ(?:e|es|ed|ing))\s+(?:(?:its|their)\s+products\s+)?"
                            r"to(?:\s+(?:the|its))?|financed\s+projects\s+across(?:\s+sectors\s+such\s+as)?)\s+", re.I)
# the words a list of industries may hold between its head and the phrase, or between the phrase and the noun that says they are customers
_LIST_WORD = re.compile(r"(?:[A-Za-z][\w&'’/.-]*|\d[\w+]*)$")
_LIST_STOP = {"to", "for", "of", "by", "with", "from", "which", "that", "who", "whose", "through", "via", "including", "such", "as", "is",
              "are", "was", "were", "its", "our", "their", "it", "we", "they", "has", "have", "provides", "offers", "makes", "manufactures"}
_CUSTOMER_NOUN = re.compile(r"industr(?:y|ies)|sectors?|customers?|clients?|end[- ]?users?|verticals?|markets?|segments?|providers?|"
                            r"organi[sz]ations?|networks?", re.I)
_LIST_MAX = 160
_TOKEN_RX = re.compile(r"[A-Za-z][\w&'’-]*(?:\.[A-Za-z][\w&'’-]*)*|\d[\w+]*|[,&/().;:]")


def _list_words(chunk: str) -> list[str] | None:
    """The words of a run of list items (commas, "and", "or", "&", "/" and brackets between), or None when anything else is in it."""
    ws = []
    for tok in re.split(r"[\s,;()]+|(?<=\w)/(?=\w)", chunk):
        if not tok or tok.lower() in ("and", "or", "&", "the", "etc", "etc.", "other", "others"):
            continue
        if tok.lower() in _LIST_STOP or not _LIST_WORD.match(tok):
            return None
        ws.append(tok)
    return ws


def for_whom(text: str, a: int, b: int) -> bool:
    """harness184: whether the phrase at [a, b) of `text` is said as whom the company serves, never its own business: it is an item of a
    list of industries a head word introduces ("serving customers across the telecom and data centre sectors", "tools for companies in
    Aerospace, Defence ...", "used by telecom service providers, utilities, governments, and defence networks", "lending to microfinance"),
    or of a list a customer noun closes ("to retail, SME and corporate customers", "in the aerospace, defense, energy, and oil and gas
    industries"). Read in its own sentence, never past a clause's end."""
    t = str(text or "")
    s, e = sentence_at(t, a)
    before = t[max(s, a - _LIST_MAX):a]
    cut = max(before.rfind(";"), before.rfind(":"))
    before = before[cut + 1:] if cut >= 0 else before
    heads = list(_FOR_WHOM_HEAD.finditer(before))
    if heads and _list_words(before[heads[-1].end():]) is not None:
        return True
    after = t[b:min(e, b + _LIST_MAX)]
    # the phrase's own words run on to the noun ("telecom service providers", "Telecom ducting segments") or a list closed by it
    n, listed = 0, False
    for tok in _TOKEN_RX.findall(after):
        low = tok.lower()
        if tok in ".;:" or low in _LIST_STOP:
            return False
        if tok in ",&/()" or low in ("and", "or"):
            listed = listed or tok in ",&" or low in ("and", "or")      # "OEM/ODM" is one thing, no list
            continue
        if low in ("the", "etc", "etc.", "other", "others"):
            continue
        if _CUSTOMER_NOUN.fullmatch(low):
            # whom it serves only when the phrase is one of a list ("retail, SME and corporate customers"): "a telecom operator" is its own
            # business, and so is a sentence that says what the company is ("X is a leading telecom and broadband operator")
            lead = t[s:a]
            return (listed or bool(re.search(r"(?:,|\band|&|\bor)\s*(?:the\s+)?$", lead))) and not re.search(
                r"\b(?:is|are|as)\s+(?:an?|the|one\s+of\s+the)\s+(?:[\w-]+\s+){0,4}$", lead)
        n += 1
        if n > 12:
            return False
    return False


_SECONDARY = re.compile(r"\b(?:also|apart from|besides|other than|in addition to|small presence (?:of|in)|minor)\b[^.;:]{0,60}$", re.I)


def secondary(text: str, a: int) -> bool:
    """harness184: whether the phrase at `a` names a business the company says is secondary to its own ("operates businesses mainly in the
    Industrial Chemicals, Fertilizers apart from the small presence of IT services", "It also manufactures advanced intermediates in
    Pharma"): in its sentence, within the clause before it."""
    t = str(text or "")
    s, _e = sentence_at(t, a)
    return bool(_SECONDARY.search(t[max(s, a - 80):a]))


def own_phrase(text: str, phrases: list[dict], whole: bool = False, served: bool = False, name: str = "") -> tuple[dict, int, int] | None:
    """harness184: (the phrase, start, end) of the first of `phrases` a company's own business sentence (lead_span) states as its business
    (`whole`: anywhere in the opening of its words, DESCRIBED_HEAD; `name`: and each sentence in which it names itself and says what it is,
    self_spans), never one said as whom it serves (for_whom; `served`: that one too) or as a secondary business of its own (secondary;
    `whole`: that one too); None when it states none. Positions are in `text`."""
    t = str(text or "")
    if not t.strip():
        return None
    # a sentence of its history is no account of its business now ("as Swan Mills Ltd., a textile maker"); one past the opening in which it
    # names itself and says what it is, is (`name`)
    work = t[:DESCRIBED_HEAD] if whole else opening(t, name)
    for _ in range(12):
        got = find_phrase(work, phrases, len(work))
        if not got:
            return None
        if whole or not secondary(t, got[1]):
            if not for_whom(t, got[1], got[2]) or (served and not long_list_item(t, got[1])):
                return got       # whom it serves, `served`: never one of a long list of sectors (L&T's "... Process Industries and Defence, ...")
        work = work[:got[1]] + " " * (got[2] - got[1]) + work[got[2]:]
    return None


def quote_around(text: str, a: int, b: int, most: int = QUOTE_MAX) -> str:
    """A verbatim slice of `text`: the sentence holding [a, b), cut to at most `most` characters around the match on word boundaries."""
    text = str(text or "")
    s, e = sentence_at(text, a)
    if e - s <= most:
        return text[s:e].strip()
    lo = max(s, a - most // 2)
    hi = min(e, lo + most)
    while lo > s and text[lo - 1].isalnum():
        lo += 1
    while hi < e and hi > b and text[hi].isalnum():
        hi -= 1
    return text[lo:hi].strip()


_VIA = re.compile(r"\b(?:through|via)\s+(?:its\s+|the\s+)?(?:(?:wholly[- ]owned|listed|unlisted|step[- ]down|banking|bank|insurance|"
                  r"lending|subsidiary|associate|arm|company|group)\s+){0,3}(?:[A-Z][\w&.'-]*\s+){1,4}$")


def via_subsidiary(text: str, a: int) -> bool:
    """vet (Centrum Capital, "a diversified financial-services group operating across banking through Unity Small Finance Bank, investment
    banking, ...", counted among the small finance banks): whether the phrase at `a` is the name of a company it runs its business
    "through" (a subsidiary or an associate, named in capitals right before the phrase), not its own business."""
    s, _e = sentence_at(text, a)
    return bool(_VIA.search(str(text or "")[s:a]))


_ASIDE = re.compile(r",\s+(?:an?|the)\s+[^,]{0,60}\b(?:company|group|subsidiary|enterprise|venture)\b[^,]{0,20},", re.I)
LONG_LIST = 4             # vet: commas in a sentence that make its list one of many things (NVIDIA's "hardware, systems, software, ...")


def long_list_item(text: str, a: int) -> bool:
    """vet: whether the phrase at `a` is one item of a long list (a sentence of LONG_LIST commas or more): one of many things a company
    brings together, not one of its few businesses (NBCC's "Project Management Consultancy, Engineering Procurement & Construction, and
    Real Estate" is three)."""
    s, e = sentence_at(text, a)
    # an aside naming whose company it is (", an MP Birla Group company,") is no item of its list
    said = _ASIDE.sub(",", str(text or "")[s:e])
    return list_item(text, a) and said.count(",") >= LONG_LIST


def list_item(text: str, a: int) -> bool:
    """Whether the phrase at position `a` is one item of a list of products in its sentence (two commas or more before it in that
    sentence): "washing machines, refrigerators, panel televisions, inverter air conditioners" says ACs as one product among many."""
    s, _e = sentence_at(text, a)
    # harness184: a closed bracket before it is an aside, never items of a list (SAIC's "(herein referred to as "SAIC," the "Company,"
    # "we," "us," or "our") is a leading provider of ... information technology ("IT") services")
    before = re.sub(r"\([^()]*\)", lambda m: " " * len(m.group(0)), str(text or "")[s:a])
    # harness184: a founding clause it opens with ("Incorporated in 2003, Le Merite Exports Ltd is in the business of manufacturing,
    # purchase and sale of textiles") is no item of a list
    before = _FOUNDED_LEAD.sub(lambda m: " " * len(m.group(0)), before)
    # r3m: an acronym in brackets right after the words it spells ("engineering, procurement, and construction (EPC)") names them as one
    # thing: their commas are no list of products
    acr = re.match(r"[A-Z]{2,5}", str(text or "")[a:])
    if acr and before.endswith("("):
        words = re.findall(r"[A-Za-z]+", before)
        n = len(acr.group(0))
        lead = [w for w in words if w.lower() not in ("and", "or", "of", "the", "&")][-n:]
        if len(lead) == n and "".join(w[0] for w in lead).upper() == acr.group(0):
            first = before.rfind(lead[0])
            before = before[:max(first, 0)]
    if before.count(",") >= 2:
        return True
    # "soda ash, salt and packaged foods": the last item of a list of two or more, after "and" or "or"
    return before.count(",") == 1 and bool(re.search(r",[^,]{1,40}\s(?:and|or)\s+$", before))


def _istems(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z]+", str(text or "").lower()):
        if len(w) < 4:
            continue
        out.add(w[:-2] if w.endswith("es") and len(w) > 5 else w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def industry_text(industry) -> str:
    if isinstance(industry, (list, tuple, set)):
        return " ".join(str(x) for x in industry)
    return str(industry or "").replace(">", " ")


def industry_far(industry, theme: str, layer_names, kin) -> bool:
    """depth184's feature: whether a company's official industry is far from the theme's work: it is none of `kin` (the official industries
    of the members confirmed on their own words) and no word of it (words any industry uses aside) is a word of the theme's name, of a layer's
    name or of a kin industry (five letters alike, or the whole of a shorter word). False with no industry (missing data removes no one)."""
    own = {w for w in _istems(industry_text(industry)) if w not in INDUSTRY_PLAIN}
    if not own:
        return False
    kin_text = [industry_text(k) for k in kin or ()]
    if any(" ".join(industry_text(industry).lower().split()) == " ".join(k.lower().split()) for k in kin_text):
        return False
    near = _istems(" ".join([str(theme or "")] + [str(x or "") for x in layer_names or ()] + kin_text)) - INDUSTRY_PLAIN
    return not any(a[:5] == b[:5] if min(len(a), len(b)) >= 5 else a == b for a in own for b in near)


def industry_path(x) -> list[str]:
    """An industry as a list of its levels (a list given, or "A > B" or one name)."""
    if isinstance(x, (list, tuple)):
        return [str(v).strip() for v in x if str(v or "").strip()]
    s = str(x or "").strip()
    return [p.strip() for p in s.split(">") if p.strip()] if s else []
