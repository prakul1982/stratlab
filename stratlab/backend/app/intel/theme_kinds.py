"""What kind of company a part of a theme can hold, read from its official industry and its own words together (rel225).

The customer reviews of 24 Dec 2026 on the live pages: Bajaj Finance and Shriram Finance (lenders with no bank licence) in Indian banks' "Small
finance banks" and "Large private banks", Union Bank of India (a public sector bank) under "Private banks", a second tiny "Private banks" part
beside "Large private banks"; Micron and Sandisk, memory makers, two thirds of Semiconductors' "Analog and power integrated device makers";
Photronics (photomasks) and Penguin Solutions (memory modules, data centres) as its contract foundries; Cirrus Logic, "an American fabless
semiconductor supplier", among the makers with plants of their own; Natures Sunshine (supplements), Vireo Growth (cannabis) and Neogen (food
safety) counted in Biotech, and drug makers with an approved product on sale called clinical-stage.

One set of rules for the three places a company's part is decided or shown: the map's placement (theme_base.place_rest, its last step), the
deck engine (theme_engine/universe) and the public theme page, which shows the stored map (public_themes.payload). Nothing here asks the AI,
reads a source or keeps anything, and running it twice changes nothing more:

- `outside`: why a company is not of the theme at all (listed with the reason, counted in nothing);
- `home`: (the part it belongs in, why) for a company in a part it can't be of;
- `settle`: both over a whole map, with the two steps that are about parts and not companies: parts that say the same thing are one
  (`merged_parts`), and the memory chip makers of a semiconductor theme have a part of their own (`memory_part`).

A company with no words of its own and no official industry is never moved: missing words say nothing."""
from __future__ import annotations

import math
import re
import statistics

HALF = re.compile(r" \((?:larger|smaller)\)$")


def _name(v: dict) -> str:
    return HALF.sub("", str(v.get("layer") or ""))


_ASIDE = re.compile(r"\([^()]*\)")


def _words(c: dict, words) -> str:
    """A company's own words on one line, else the map's line for it: the titles of its filings (theme_base.own_text) are no words of its own."""
    from .theme_base import own_text
    return " ".join(own_text(words or c.get("what") or "").split())


def _said(m: re.Match) -> str:
    return " ".join(m.group(0).split())


# ---------- banks: a licence, and who owns it ----------
_NOT_BANKS = re.compile(r"\bnon[- ]?bank\w*|\binvestment bank\w*|\bmerchant bank\w*|\bbank(?:ing)? (?:software|technolog\w*|equipment|services? provider\w*)|"
                        r"\b(?:blood|power|data) banks?\b", re.I)
_OTHER_LENDERS = re.compile(r"\bNBFCs?\b|\bnon[- ]?bank\w*|\bfinance compan\w*|\bfinanciers?\b|\bhousing finance\b|\blend(?:ers?|ing)\b|\bfinancial services\b", re.I)
_BANKS = re.compile(r"\bbanks?\b", re.I)
_PUBLIC = re.compile(r"\bpublic[- ]sector\b|\bPSUs?\b|\bPSBs?\b|\bstate[- ](?:run|owned)\b|\bgovernment[- ](?:run|owned)\b|\bnationali[sz]ed\b", re.I)
_PRIVATE = re.compile(r"\bprivate\b", re.I)
_BANK_NAME = re.compile(r"\bbank\b|\bbanc(?:orp\w*|shares?)\b|\bbankshares\b|\bbankinter\b|\bsavings\b", re.I)
_BANK_INDUSTRY = re.compile(r"\bbanks?\b|\bsavings institution", re.I)
_BANK_SAYS = re.compile(r"\b(?:is|as|are) (?:an?|one of|the)\b[^.;]{0,90}\bbanks?\b(?! (?:account|branch|credit|loan|financ))|\bbank holding company\b|"
                        r"\bprovides? [^.;]{0,60}\bbanking (?:services|products|solutions|and)\b|\bbusiness of banking\b|\bscheduled (?:commercial )?bank\b", re.I)


def bank_part(name: str) -> bool:
    """Whether a part's name says its companies are banks ("Small finance banks", "Large private banks"), and nothing wider ("Banks and
    lending finance companies", "Non-bank lenders", "Core banking software")."""
    n = _NOT_BANKS.sub(" ", HALF.sub("", str(name or "")))
    return bool(_BANKS.search(n)) and not _OTHER_LENDERS.search(HALF.sub("", str(name or "")))


def is_bank(c: dict, words: str) -> bool | None:
    """Whether a company is a bank: its name or its official industry says so, else, with no industry read, its own words; None when nothing
    of it says either way."""
    name, ind = str(c.get("name") or ""), str(c.get("industry") or "")
    if _BANK_NAME.search(name):
        return True
    if ind:
        return bool(_BANK_INDUSTRY.search(_NOT_BANKS.sub(" ", ind))) or bool(re.search(r"\bbank holding company\b", words, re.I))
    return bool(_BANK_SAYS.search(_NOT_BANKS.sub(" ", words))) if words.strip() else None


def owned_by(c: dict) -> str:
    """"public" or "private" as the exchange's own classification says a bank is, else ""."""
    ind = str(c.get("industry") or "")
    if not re.search(r"\bbank", ind, re.I):
        return ""
    return "public" if _PUBLIC.search(ind) else "private" if _PRIVATE.search(ind) else ""


def _bank_home(layer: str, c: dict, words: str, names: list[str]) -> tuple[str | None, str] | None:
    if not bank_part(layer):
        return None
    ind = str(c.get("industry") or "")
    if is_bank(c, words) is False:
        why = f"“{layer}” is a part for banks, and it is not one: " + (f"its official industry is “{ind}”" if ind else "neither its name nor its own words say it is a bank")
        return next((n for n in names if n != layer and _OTHER_LENDERS.search(n)), None), why
    own, pub, priv = owned_by(c), bool(_PUBLIC.search(layer)), bool(_PRIVATE.search(layer))
    if own == "public" and priv and not pub or own == "private" and pub and not priv:
        rx = _PUBLIC if own == "public" else _PRIVATE
        homes = [n for n in names if n != layer and bank_part(n) and rx.search(n) and not (_PUBLIC.search(n) and _PRIVATE.search(n))]
        return (homes[0] if homes else None), f"its official industry is “{ind}”, and “{layer}” is a part for {'private' if own == 'public' else 'public sector'} banks"
    return None


# ---------- chips: what is made, and who makes it ----------
CHIP_THEME = re.compile(r"\bsemiconductors?\b|\b(?:computer |micro)?chips?\b", re.I)
MEMORY_PART = "Memory chip makers"
MEMORY_LINE = ("They make the chips and modules that store data: DRAM, NAND flash and other memory. Their prices move together with the supply of memory, "
               "so their sales and margins rise and fall far more than those of the theme's other chip makers.")
MEMORY_MIN = 3                 # memory makers a map must hold for the part to be made
_MEMORY_NAME = re.compile(r"\bmemory\b", re.I)
_MEMORY_SAYS = re.compile(r"\bsemiconductor memory\b|\bmemory (?:compan\w+|manufacturers?|makers?|chips?|products|subsystems|modules)\b|\bD-?RAM\b|\bNAND\b|\bNOR\b|"
                          r"\bflash memory\b|\bSSDs?\b|\bMRAM\b|\bSRAM\b|\brandom[- ]access memory\b|\bnon-volatile memor\w+\b", re.I)
MEMORY_HEAD = 520              # characters of its own words read for what it makes: a product named later is one of many
MEMORY_WORDS = 2               # different words of memory its opening must say (Microchip's "... data center, networking, and memory products" is one)
_FABLESS_SELF = re.compile(r"\b(?:is|are|as) (?:an?|the)\b[^.;]{0,60}\bfabless\b", re.I)
_OWN_PLANTS_PART = re.compile(r"\bintegrated device\b|\bIDMs?\b|\bown (?:fabs|plants)\b", re.I)
_FABLESS_PART = re.compile(r"\bfabless\b", re.I)
_FOUNDRY_PART = re.compile(r"\bfoundr(?:y|ies)\b", re.I)
_FOUNDRY_SAYS = re.compile(r"\bfoundr(?:y|ies)\b|\bcontract (?:chip|wafer|semiconductor) manufactur\w*|\b(?:made|make|manufactur\w+) [^.;]{0,60}\b(?:to|for) (?:our |its |their )?"
                           r"(?:customers|others)\b", re.I)
_MATERIAL_SAYS = re.compile(r"\bphotomasks?\b|\b(?:provider|supplier|manufacturer|maker)s? of (?:\w+ ){0,3}(?:materials|substrates|gases)\b[^.;]{0,40}\bsemiconductor|"
                            r"\bmaterials (?:for|to) the semiconductor\b", re.I)
_MATERIAL_PART = re.compile(r"\bmaterials?\b|\bcomponents?\b|\bingredients?\b", re.I)
_SYSTEMS_SAYS = re.compile(r"\b(?:design|build|deploy|manage)\w*[^.;]{0,60}\bdata cent(?:er|re)s?\b", re.I)
_OWN_PRODUCTS_PART = re.compile(r"\bown products\b", re.I)


# what goes beside memory is no memory (Silicon Motion, fabless, "a global leader in developing NAND flash controllers for SSDs")
_BESIDE_MEMORY = re.compile(r"\bcontrollers?\b|\bprocessor ICs\b", re.I)


def memory_words(words: str) -> list[str]:
    """The words of memory a company's own opening says, each once; none when it says it makes the controllers of others' memory."""
    head = words[:MEMORY_HEAD]
    if _BESIDE_MEMORY.search(head):
        return []
    return list(dict.fromkeys(_said(m) if re.search(r"[A-Z]{2}", m.group(0)) else _said(m).lower() for m in _MEMORY_SAYS.finditer(head)))


def makes_memory(words: str) -> list[str]:
    """The words that say a company's business is memory chips (MEMORY_WORDS or more of them in its opening), else []."""
    got = memory_words(words)
    return got if len(got) >= MEMORY_WORDS else []


def _first(rx: re.Pattern, names: list[str], layer: str) -> str | None:
    return next((n for n in names if n != layer and rx.search(n)), None)


def _chip_home(layer: str, c: dict, words: str, names: list[str]) -> tuple[str | None, str] | None:
    if not words.strip():
        return None
    mem = _first(_MEMORY_NAME, names, "")
    if mem and layer != mem and not re.search(r"\bequipment\b|\bsoftware\b|\bpackaging\b", layer, re.I) and (said := makes_memory(words)):
        return mem, f"its own words say it makes memory ({', '.join('“' + x + '”' for x in said[:3])})"
    if _OWN_PLANTS_PART.search(layer) and (m := _FABLESS_SELF.search(words)):
        to = _first(_FABLESS_PART, names, layer)
        if to:
            return to, f"its own words call it fabless (“{_said(m)}”), and “{layer}” is a part for makers with plants of their own"
    if (_OWN_PLANTS_PART.search(layer) or _FOUNDRY_PART.search(layer) or _FABLESS_PART.search(layer)) and (m := _MATERIAL_SAYS.search(words[:MEMORY_HEAD])):
        to = _first(_MATERIAL_PART, names, layer)
        if to:
            return to, f"its own words say it supplies what chip makers use (“{_said(m)}”), not chips"
    if _FOUNDRY_PART.search(layer) and not _FOUNDRY_SAYS.search(words) and (m := _SYSTEMS_SAYS.search(words)):
        to = _first(_OWN_PRODUCTS_PART, names, layer)
        if to:
            return to, f"its own words say what it builds (“{_said(m)}”) and name no chips made for others"
    return None


# ---------- drugs: what a drug maker's industry code also holds ----------
DRUG_THEME = re.compile(r"\bbio-?tech\w*|\bbiopharma\w*|\bpharma\w*|\bdrug ?makers?\b", re.I)
# its own business in drugs, biologics or the tools to find them: any one of these keeps it
_DRUG_SAYS = re.compile(r"\b(?:bio|specialty )?pharma(?:ceuticals?)?(?: \w+){0,3} (?:compan\w+|business\w*|industry|products?)\b|\b(?:drug|medicine|vaccine)s?\b(?! (?:stores?|detection|test))|"
                        r"\bproduct candidates?\b|\btherapeutics?\b|\btherap(?:y|ies)\b|\bbiologics?\b|\bbiosimilars?\b|\bAPIs?\b|\bactive (?:pharmaceutical )?ingredients?\b|"
                        r"\bformulations? (?:business|manufactur\w*)|\bclinical (?:trials?|stage|development)\b|\bclinical-stage\b|\bantibod(?:y|ies)\b|"
                        r"\bgene editing\b|\bbiopharma\b|\bpharmaceutical (?:formulations?|chemicals?)\b|\bayurved\w*|\bbiotech(?:nology)? compan\w+", re.I)
_OTHER_GOODS = (
    ("cannabis", re.compile(r"\b(?:cannabis|marijuana)\b|\bcannabinoid company\b|\bhemp(?:-derived| extracts?|-based)\b", re.I)),
    ("nutrition and supplements", re.compile(r"\b(?:dietary|nutritional|food|brain health|cognitive|nutraceutical) supplements?\b|\bnutritional (?:and personal care )?products\b|"
                                             r"\bnutraceuticals?\b|\bnutrigenomics\b", re.I)),
    ("food safety", re.compile(r"\bfood safety\b", re.I)),
    ("vapor products", re.compile(r"\bvapor products\b|\bvaping devices?\b|\be-liquids?\b", re.I)),
)
GOODS_HEAD = 700
APPROVED_REVENUE = 50.0        # $ million (or ₹ crore) of a year's revenue: with the words of an approval, a product on sale
SELLING_REVENUE = 200.0        # ...or this much at a profit, with words that it commercialises what it makes
_SELLING_SAYS = re.compile(r"\b(?:we|that|which|company) (?:\w+ ){0,4}commerciali[sz]es?\b|\bfocus(?:ed|es|ing)? (?:its \w+ )?on (?:the )?[^.;]{0,60}\bcommerciali[sz](?:ing|ation)\b", re.I)
_APPROVED_SAYS = re.compile(r"\bcommercial[- ]stage\b|\bcommercially[- ]stage\b|\b(?:our|two|three|four|five|six|several|\d+|portfolio of) (?:\w+ )?(?:approved|marketed|commercial(?:i[sz]ed)?) "
                            r"(?:and \w+ )?(?:products?|therap\w+|drugs?|medicines?)\b|\bapproved (?:drug|therap\w+|product|medicine)s?\b|\bgranted (?:full |accelerated |traditional )?approval\b|"
                            r"\breceived (?:\w+ )?approval\b|\bFDA(?: and [^.;]{0,40})?[- ]approved\b|\bapproved for sale\b|\bwas first approved\b|"
                            r"\bwhich we launched\b", re.I)
_TRIALS_SELF = re.compile(r"\b(?:is|are|as) (?:an?|the)\b[^.;]{0,30}\b(?:clinical|pre-?clinical|late)[- ]stage\b", re.I)
_DNA_TOOLS_SAYS = re.compile(r"\b(?:manufactures?|makes?|sells?|provid(?:es?|er of)|suppl(?:y|ies|ier of)) (?:synthetic DNA|DNA synthesis|DNA products|reagents|"
                             r"(?:lab(?:oratory)?|research|scientific) instruments)\b", re.I)


# whose drugs its tests look for ("drug detection test kits ... of about 300 abused and therapeutic drugs"), and what stands in brackets
_NO_DRUG_OF_ITS = re.compile(r"\bdrug (?:detection|test\w*)\b[^.;]*", re.I)


def names_drugs(words: str) -> bool:
    """Whether a company's own words name a drug, a biologic, a therapy or a trial as its business."""
    t = words
    for _ in range(3):
        t = _ASIDE.sub(" ", t)
    return bool(_DRUG_SAYS.search(_NO_DRUG_OF_ITS.sub(" ", t)))


def other_goods(words: str) -> tuple[str, str]:
    """(the kind of goods, the words) of a company whose own opening names goods that are no drug (cannabis, supplements, food safety tests,
    vapor products) and whose words never say a drug, a biologic, a therapy or a trial of its own; ("", "") else."""
    if not words.strip() or names_drugs(words):
        return "", ""
    hits = [(m.start(), kind, _said(m)) for kind, rx in _OTHER_GOODS if (m := rx.search(words[:GOODS_HEAD]))]
    return (min(hits)[1], min(hits)[2]) if hits else ("", "")


# who runs a telephone network makes no chips (Nippon Telegraph & Telephone, "the largest provider of fixed and mobile voice related services", listed
# in Semiconductors' equipment makers for the "telecommunications equipment" it also sells): its official industry and its own words both say so
RUNS_NETWORK = re.compile(r"\b(?:provider of|provides?|operat(?:es?|or of))\b[^.;]{0,80}\b(?:voice|telephone|mobile|wireless|broadband)\b[^.;]{0,20}\b(?:services|networks?)\b", re.I)
_PHONE_INDUSTRY = re.compile(r"\btele(?:phone|graph) communications?\b|\bradiotelephone\b|\btelecom(?:munications?)? services\b|\bcommunications services\b", re.I)


def outside(c: dict, words: str | None, theme: str) -> str:
    """Why a company is not of the theme at all, "" when it is or nothing says so. A drug theme's official industries ("Pharmaceutical
    Preparations", "Medicinal Chemicals & Botanical Products") also hold sellers of supplements and cannabis: the industry code and the company's
    own words must both be drugs."""
    if CHIP_THEME.search(str(theme or "")):
        ind = str(c.get("industry") or "")
        m = RUNS_NETWORK.search(_words(c, words)) if _PHONE_INDUSTRY.search(ind) else None
        return f"its official industry is “{ind}” and its own words say it runs a network (“{_said(m)}”), so it makes no chips" if m else ""
    if not DRUG_THEME.search(str(theme or "")):
        return ""
    w = _words(c, words)
    kind, said = other_goods(w) if w else ("", "")
    if not kind and not names_drugs(w) and (m := re.search(r"\b(?:cannabis|marijuana|CBD)\b", str(c.get("name") or ""), re.I)):
        return f"its own name says its business is cannabis (“{_said(m)}”), and nothing it says names a drug, a biologic or a research tool"
    return f"its own words say its business is {kind} (“{said}”) and name no drug, biologic or research tool" if kind else ""


def _stage_part(name: str) -> bool:
    return bool(re.search(r"\b(?:clinical|pre-?clinical|development|pipeline)[- ]stage\b", name, re.I)) and not _sells(name)


def _sells(name: str) -> bool:
    return bool(re.search(r"\bspecialt(?:y|ies)\b|\bcommercial\b|\brare\b|\bmarketed\b", name, re.I))


def _drug_home(layer: str, c: dict, words: str, names: list[str], money) -> tuple[str | None, str] | None:
    if not words.strip():
        return None
    if re.search(r"\bdrugs?\b|\bpharma\w*|\bbiotechs?\b", layer, re.I) and not re.search(r"\btools?\b|\bsuppl", layer, re.I) and (m := _DNA_TOOLS_SAYS.search(words)) \
            and not names_drugs(words.replace(m.group(0), " ").replace("biotechnology company", " ")):
        to = _first(re.compile(r"\b(?:research|lab(?:oratory)?) (?:tools|instruments|supplies)\b|\btools and diagnostics\b", re.I), names, layer)
        if to:
            return to, f"its own words say it supplies laboratories (“{_said(m)}”) and name no drug of its own"
    if _stage_part(layer) and not _TRIALS_SELF.search(words):
        rev, margin = (money(c) if money else None) or (0, None)
        m, why = _APPROVED_SAYS.search(words), ""
        if m and (rev or 0) >= APPROVED_REVENUE:
            why = f"its own words say it has an approved product (“{_said(m)}”) and it has sales"
        elif (rev or 0) >= SELLING_REVENUE and (margin or 0) > 0 and (m := _SELLING_SAYS.search(words)):
            why = f"its latest filed year has the sales of a product at a profit, and its own words say it sells one (“{_said(m)}”)"
        to = next((n for n in names if n != layer and _sells(n)), None) if why else None
        if to:
            return to, f"{why}; “{layer}” is named by a stage before that"
    return None


def home(layer: str, c: dict, words: str | None, theme: str, names: list[str], money=None) -> tuple[str | None, str] | None:
    """(the name of the part it belongs in, why) for a company in a part of the theme it can't be of; (None, why) when the theme has no part for
    it; None when it is where it belongs or nothing it says shows otherwise. `names`: the theme's parts; `money(c)`: its latest year's (revenue, margin)."""
    lay = HALF.sub("", str(layer or ""))
    w = _words(c, words)
    got = _bank_home(lay, c, w, names)
    if got is None and CHIP_THEME.search(str(theme or "")):
        got = _chip_home(lay, c, w, names)
    if got is None and DRUG_THEME.search(str(theme or "")):
        got = _drug_home(lay, c, w, names, money)
    return got


# ---------- parts that say the same thing ----------
_SIZES = {"large", "larger", "largest", "big", "major", "leading", "top", "mid", "midsize", "midsized", "sized", "size", "medium", "small", "smaller", "regional", "national",
          "local", "and", "or", "of", "the", "other"}
SAME_MAX = 3                   # a part with no size in its name beside sized ones holding this many companies or fewer is no part of its own


def _core_words(name: str) -> tuple[frozenset, bool]:
    ws = [w.lower() for w in re.findall(r"[A-Za-z]+", name)]
    return frozenset(w[:-1] if len(w) > 4 and w.endswith("s") else w for w in ws if w not in _SIZES), any(w in _SIZES - {"and", "or", "of", "the"} for w in ws)


def merged_parts(vc: list[dict]) -> tuple[list[dict], list[dict]]:
    """Parts that say the same thing made one. Two parts whose names differ in nothing but small words are one (the smaller joins the larger). A
    part of SAME_MAX companies or fewer whose name is that of the parts beside it without their size ("Private banks" beside "Large private banks"
    and "Regional and mid-sized private banks") gives each of its companies to the sized part whose middle company is nearest to it in market
    value. A "small finance bank" is a licence, never a size: "Small finance banks" beside "Banks" stays. (the parts, the moves)."""
    named = [v for v in vc if not v.get("official") and v.get("layer") and v.get("companies") and not v.get("scale") and not HALF.search(str(v["layer"]))]
    keyed = [(v, *_core_words(re.sub(r"\bsmall finance\b", "smallfinance", str(v["layer"]), flags=re.I))) for v in named]
    rows, gone = [], set()
    for v, key, sized in sorted(keyed, key=lambda t: len(t[0]["companies"])):
        if not key or sized:
            continue
        same = [w for w, k, s in keyed if w is not v and k == key and not s and id(w) not in gone and len(w["companies"]) >= len(v["companies"])]
        beside = [w for w, k, s in keyed if w is not v and k == key and s and id(w) not in gone]
        if not same and not (beside and len(v["companies"]) <= SAME_MAX):
            continue
        for c in list(v["companies"]):
            to = same[0] if same else min(beside, key=lambda w: _apart(c, w))
            if any(x.get("ticker") == c.get("ticker") for x in to["companies"]):
                continue
            _move(c, v["layer"], to, f"“{v['layer']}” and “{to['layer']}” name the same business: one part" + ("" if same else ", of companies nearer its size"), rows)
        v["companies"] = []
        gone.add(id(v))
    return [v for v in vc if id(v) not in gone], rows


def _apart(c: dict, v: dict) -> float:
    caps = [x["cap"] for x in v["companies"] if isinstance(x.get("cap"), (int, float)) and x["cap"] > 0]
    own = c.get("cap")
    return abs(math.log(own) - math.log(statistics.median(caps))) if caps and isinstance(own, (int, float)) and own > 0 else 99.0


def _move(c: dict, frm: str, to: dict, why: str, rows: list) -> None:
    keep = {k: x for k, x in c.items() if k not in ("held_published", "fit", "sold_by", "unfit", "unfit_why", "held", "listed", "out_why")}
    shown = "" if to.get("official") else _name(to)
    to["companies"] = list(to.get("companies") or []) + [{**keep, "moved": True, "refit": {"from": HALF.sub("", str(frm)), "to": shown, "why": why}}]
    rows.append({"ticker": c.get("ticker"), "name": c.get("name") or c.get("ticker"), "from": HALF.sub("", str(frm)), "to": _name(to), "why": why})


def memory_part(vc: list[dict], words_of, theme: str) -> list[dict]:
    """The map with a part for memory chip makers, empty for `settle` to fill, when the theme is of semiconductors, has none, and MEMORY_MIN or more
    of its companies' own words say they make memory."""
    if not CHIP_THEME.search(str(theme or "")) or any(_MEMORY_NAME.search(str(v.get("layer") or "")) and not v.get("official") for v in vc):
        return vc
    parts = [v for v in vc if not v.get("official") and v.get("layer")]
    n = sum(1 for v in parts for c in v.get("companies") or [] if makes_memory(_words(c, words_of(c.get("ticker")))))
    if n < MEMORY_MIN or len(parts) < 2:
        return vc
    at = next((i for i, v in enumerate(vc) if v.get("official")), len(vc))
    return vc[:at] + [{"layer": MEMORY_PART, "description": MEMORY_LINE, "by_place": True, "kind_apart": True, "companies": []}] + vc[at:]


def by_words(theme: str) -> bool:
    """Whether the theme's rules read what its companies say (chips, drugs), not only their official industry and name."""
    return bool(CHIP_THEME.search(str(theme or "")) or DRUG_THEME.search(str(theme or "")))


def settle(vc: list[dict], words_of, theme: str, other: str = "", money=None, industry_of=None) -> tuple[list[dict], list[dict]]:
    """The map's parts with every company where its kind allows it (the module's rules): (the parts, a row for each company moved). A company with no
    part for its kind, and one that is not of the theme, goes to the theme's "Other" group (named `other` when the map has none) marked "listed" with
    why ("out_why", "kind_out"): shown there by name, in no figure. `words_of(symbol)`: its own stored words;
    `industry_of(symbol)`: its official industry, for a company the map added without one. The given map is never changed."""
    vc = [{**v, "companies": [dict(c) for c in v.get("companies") or [] if isinstance(c, dict)]} for v in vc or [] if isinstance(v, dict)]
    say = lambda s: (words_of(s) if words_of else None)      # noqa: E731

    def read(c):
        ind = c.get("industry") or (industry_of(c.get("ticker")) if industry_of else None)
        return {**c, "industry": str(ind).split(" > ")[-1]} if ind else c
    vc = memory_part(vc, say, theme)
    rows: list[dict] = []
    rest = next((v for v in vc if v.get("official") and v.get("basis") == "rest"), None)
    made = False
    if rest is None:
        rest, made = {"layer": other or f"Other {str(theme or '').strip()} companies", "description": "", "official": True, "basis": "rest", "companies": []}, True
    for v in list(vc):
        keep = []
        names = [_name(w) for w in vc if not w.get("official") and w.get("layer")]
        for c in v["companies"]:
            w = say(c.get("ticker"))
            why = outside(read(c), w, theme)
            got = (None, why) if why else None if v.get("official") else home(v.get("layer"), read(c), w, theme, names, money)
            if got is None:
                keep.append(c)
                continue
            to = next((x for x in vc if got[0] and _name(x) == got[0] and not x.get("official")), None)
            if to is None:
                mark = {"listed": True, "out_why": got[1], "kind_out": got[1]}
                if v is rest:
                    keep.append({**c, **mark})
                    continue
                _move(c, v.get("layer"), rest, got[1], rows)
                rest["companies"][-1].update(mark)
            else:
                _move(c, v.get("layer"), to, got[1], rows)
        v["companies"] = keep
    if made and rest["companies"]:
        vc.append(rest)
    vc, same = merged_parts(vc)
    held = {_name(v) for v in vc if v["companies"]}
    # (a part that gave every company of its own away is no part; one the map keeps empty for its own reasons stays as it was)
    left = {r["from"] for r in rows + same} | {MEMORY_PART}
    return [v for v in vc if v["companies"] or v.get("official") or _name(v) not in left - held], rows + same
