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
    before = str(text or "")[s:a]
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
