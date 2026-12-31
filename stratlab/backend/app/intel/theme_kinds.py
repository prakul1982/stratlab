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
                            r"\bwhich we launched\b|"
                            r"\b(?:our|its) approved (?:drug|product|therapy|medicine)\b|\bmarketing authori[sz]ation(?: approval)?\b|\bcustomers are\b[^.;]{0,90}\bour products\b|"
                            r"\bcommerciali[sz]es,? and distributes\b|\b(?:manufactures?|manufacture of) (?:\w+ )?generic pharmaceuticals\b", re.I)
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


# ---------- every theme: a business it is no longer in, or another line of business its official industry's name also covers ----------
# rel236 (the customer review of 25 Dec, live Paper and Paperboard and Airlines and travel): what a company's own opening says it sells, when an
# official industry ("Packaging", "Tour, Travel Related Services", "Hotels & Resorts", "Paper & Paper Products") also holds it: (the business, the
# words that say it, the themes it is of by their name)
OTHER_LINES = (
    ("plastic films and flexible packaging",
     re.compile(r"\bflexible packaging\b|(?:\b\w+, )?\bflexible\b[^.;]{0,40}\bsolutions in packaging\b|\bpackaging films?\b|\bplastic (?:packaging|films?)\b|"
                r"\b(?:BOPP|BOPET|CPP|polyester|polypropylene|polyethylene) (?:packaging )?films?\b", re.I),
     re.compile(r"\bpackag|\bplastic|\bpolymer|\bfilms?\b|\bpolyester|\bfmcg|\bconsumer|\bchemical|\bpetro|\btextile", re.I)),
    ("bottled drinking water", re.compile(r"\b(?:packaged|bottled) (?:natural )?(?:drinking |mineral )?water\b", re.I),
     re.compile(r"\bwater|\bbeverage|\bdrinks?\b|\bfoods?\b|\bfmcg|\bconsumer|\bstaples", re.I)),
    ("running food outlets and catering for hospitals and offices", re.compile(r"\bfood outlets at (?:hospitals|offices|factories)\b|\b(?:institutional|industrial|corporate) catering\b", re.I),
     re.compile(r"\bfoods?\b|\brestaurant|\bcater|\bfmcg|\bconsumer|\bfacilit|\bhospitals?\b|\bhealth", re.I)),
    ("study-abroad and immigration advice", re.compile(r"\b(?:immigration|visa) (?:consult\w*|advi[sc]\w*|services)\b|\bstudy[- ]abroad\b|\b(?:overseas|foreign) education\b", re.I),
     re.compile(r"\beducat|\bimmigrat|\blearning|\bschool|\bconsult|\bstaffing", re.I)),
)
# The owner, December 2026 (hotels among the airlines, makers of lubricants among the car makers): an official industry that is a whole trade of its
# own, with themes of its own, whatever a map's wide reading of a theme's name takes in ("travel", "automotive"): (the trade, its official
# industry, the themes it is of by their name)
OWN_TRADES = (
    ("hotels", re.compile(r"^\s*(?:hotels?\b|resorts?\b)", re.I),
     re.compile(r"\bhotels?\b|\bhospitality\b|\bresorts?\b|\blodging\b|\btouris|\bleisure\b|\bcasinos?\b|\bgaming\b|\bgambl|\bentertain|\breal estate\b|\bREITs?\b|\bpropert|"
                r"\bconsum|\bdiscretionary\b|\bservices\b|\bmonopol", re.I)),
    ("lubricants", re.compile(r"^\s*lubricants?\b", re.I),
     re.compile(r"\blubric|\boils?\b|\bpetro|\benergy\b|\bchemical|\brefin|\bcommodit|\bmonopol", re.I)),
)


def own_trade(industry: str, theme: str) -> str:
    """The trade of its own (OWN_TRADES) a company's official industry is, when the theme's name says nothing of it; "" else."""
    return next((what for what, ind, home_ in OWN_TRADES if ind.search(str(industry or "")) and not home_.search(str(theme or ""))), "")


# A theme named for renewable power alone is not of a company whose own opening says it runs on coal or gas (Adani Power, "the largest private
# thermal power producer", under Renewable energy); one that names wind, sun or water first, or both together, is
RENEWABLE_THEME = re.compile(r"\brenewables?\b|\bsolar\b|\bwind (?:power|energy|farms?|turbines?)\b|\b(?:clean|green) (?:energy|power)\b", re.I)
_ALL_POWER = re.compile(r"\butilit|\belectric(?:ity)?\b|\bthermal\b|\bcoal\b|\bpower,|\bpower and\b|\band power\b", re.I)
_FOSSIL_SAYS = re.compile(r"\bthermal power\b|\bthermal (?:generation|plants?|energy)\b|\bcoal[- ](?:based|fired|fuell?ed)\b|\blignite[- ](?:based|fired)\b|\bgas[- ](?:based|fired) power\b", re.I)
_CLEAN_SAYS = re.compile(r"\brenewable\b|\bsolar\b|\bwind\b|\bhydro(?:power|electric\w*|gen)?\b|\bbiomass\b|\bgreen (?:energy|power)\b|\bclean energy\b", re.I)
FOSSIL_HEAD = 500


def fossil_power(words: str, theme: str) -> str:
    """The words of a company's own opening that say its power comes from coal or gas, in a theme named for renewable power, when they come before
    any word of wind, sun or water; "" else."""
    if not RENEWABLE_THEME.search(str(theme or "")) or _ALL_POWER.search(str(theme or "")):
        return ""
    head = words[:FOSSIL_HEAD]
    m = _FOSSIL_SAYS.search(head)
    end = (re.search(r"[.;](?:\s|$)", head[m.end():]) if m else None)
    return _said(m) if m and not _CLEAN_SAYS.search(head[:m.end() + end.start() if end else len(head)]) else ""


# what a company in a theme of banks may be filed under besides a bank's own code: money held, lent, insured or managed. Jack Henry, which sells
# software to banks ("Computer Integrated Systems Design"), was counted among the lenders of Regional banks
_MONEY_INDUSTRY = re.compile(r"\bbank|\bfinanc|\bcredit\b|\bloans?\b|\blend|\bsavings\b|\btrust|\binvest|\binsur|\bsecurit|\bbrok|\basset|\bmortgage|\bholding|\bblank check", re.I)


def no_bank(c: dict, words: str, theme: str) -> str:
    """Why a company is no bank in a theme named for banks alone: its official industry is one of no money business at all; "" else."""
    ind = str(c.get("industry") or "")
    if not ind or not bank_part(theme) or _MONEY_INDUSTRY.search(ind) or is_bank(c, words) is not False:
        return ""
    return f"its official industry is “{ind}”: it is no bank"


LINE_HEAD = 260               # characters of its own words read for its main business: a line named later is one of several
_PAST = re.compile(r"\b(?:was|were) (?:originally |previously |formerly |earlier |initially )?(?:engaged )?in (?:the )?(?:business (?:of|as) |activities of )?(?P<x>[^.;]{3,150})", re.I)
_PAST_VERB = re.compile(r"(?:^|[.:!?] )\W*(?:[\w&'’.-]+ ){1,5}used to (?P<x>(?:manufactur|mak|produc|operat|run|trad)\w* [^.;]{3,120})", re.I)
_CHANGED = re.compile(r"\b(?:however|now|currently|at present|presently|since then|surrender\w*|not operating|has started|changed to|new line of business)\b", re.I)
CHANGED_WITHIN = 260          # characters after the past business within which the opening says what changed
_WENT_TO = re.compile(r"\b(?:has |have )?(?:transitioned|moved|shifted|diversified away) from (?P<x>[^.;]{3,80}?) (?:to|into) "
                      r"(?P<y>financial services|lending|investment\w*|real estate|jewell?ery|trading)\b", re.I)


_SINCE = re.compile(r"^\W*(?:incorporated|established|founded|set up|started|having started)\b[^,.;]{0,50},\s*", re.I)
_DOES = re.compile(r"\b(?:of|in|manufactur\w+|produc\w+|provid\w+|offer\w*|suppl\w+|sell\w*|sales?|managing|operat\w+|is|are)\b", re.I)


def _one_of_a_list(head: str, at: int) -> bool:
    """Whether what a company's opening names at `at` comes after other goods in the same sentence ("railway tickets, catering services, and
    packaged drinking water"): one of several, never its main business."""
    before = re.split(r"[.;:]\s", head[:at])[-1]
    verbs = list(_DOES.finditer(before))
    return bool(re.search(r",|&|\band\b", before[verbs[-1].end():] if verbs else before))


def other_line(words: str, theme: str) -> tuple[str, str]:
    """(the business, its words) a company's own opening says is its main one when that is another line than the theme's (OTHER_LINES), "" else."""
    head = _SINCE.sub("", words)[:LINE_HEAD]
    hits = [(m.start(), kind, _said(m)) for kind, rx, home_ in OTHER_LINES if not home_.search(str(theme or "")) and (m := rx.search(head))
            and not _one_of_a_list(head, m.start())]
    return (min(hits)[1], min(hits)[2]) if hits else ("", "")


def left_business(words: str, theme: str, *of: str) -> str:
    """The words of a company's own opening that say it was in the theme's business and is no longer ("Company was in the Air Charter business.
    However, after an aircraft accident, company is not operating aircrafts"), "" else. `of`: its part's name and its official industry: the
    past business must share a word of work with one of them or the theme's name, and the words after it say what changed. A business it was in
    that is not the theme's (a hotel company once a rice mill), and what its products "are used to manufacture", say nothing."""
    from .theme_base import kind_stems
    head = words[:900]
    mine = set().union(*(kind_stems(x) for x in (theme, *of) if x))
    for rx in (_PAST, _PAST_VERB):
        for m in rx.finditer(head):
            x = _CHANGED.split(m.group("x"))[0]
            x = re.sub(r",? but .*$", "", x) if rx is _PAST else re.split(r",| and ", x)[0]       # (what it "used to make": the first thing named)
            if any(a.startswith(b) or b.startswith(a) for a in kind_stems(x) for b in mine) and _CHANGED.search(head[m.start("x") + len(x):m.start("x") + CHANGED_WITHIN]):       # what changed, said after it
                return " ".join((m.group(0)[:m.start("x") - m.start()] + x).split()).strip(" ,.:")
    m = _WENT_TO.search(head)
    return _said(m) if m and not kind_stems(m.group("y")) & mine else ""


# ---------- chips: another product under the same industry code ----------
# rel236 (the live Semiconductors theme: OSI Systems, a maker of security scanners, and Penguin Solutions, a builder of data centres, beside
# Intel among its chip makers): the US code "Semiconductors & Related Devices" also holds makers of lasers, displays, lenses, scanners and
# network gear. What the company's own opening says it sells, when that opening names no chip of its own.
_CHIP_SAYS = re.compile(r"\bsemiconductors?\b(?! (?:diodes?|industry|lasers?))|\bchips?\b|\bchipsets?\b|\bintegrated circuits?\b|\bICs?\b|\b(?:micro)?processors?\b|\bGPUs?\b|\bwafers?\b|"
                        r"\bFPGAs?\b|\bSoCs?\b|\btransistors?\b|\bLEDs?\b(?= (?:chips?|components?))|\bsilicon (?:photonics|carbide|products)\b|\bfoundr", re.I)
_NOT_CHIPS = (
    ("security, medical and other electronic systems", re.compile(r"\bspeciali[sz]ed electronic systems\b|\b(?:security|baggage|cargo) (?:screening|scann\w+|inspection)\b", re.I)),
    ("lasers", re.compile(r"\b(?:high[-‑ ]p(?:ower|erformance) |fiber |industrial )+lasers?\b", re.I)),
    ("displays", re.compile(r"\bliquid crystal displays?\b|\bmicrodisplays?\b|\bOLED\b", re.I)),
    ("lenses and optical components", re.compile(r"\boptical component manufacturing\b|\bmolded lens\w*\b|\binfrared optic\w*", re.I)),
    ("network gear", re.compile(r"\bfib(?:er|re)-optic networking products\b|\bnetworking equipment\b", re.I)),
    ("test and measurement instruments", re.compile(r"\bleader in test and measurement\b|\btest and measurement (?:instruments|equipment|solutions)\b", re.I)),
    ("data centre systems", re.compile(r"\b(?:design|build|deploy|manag)\w*[^.;]{0,60}\b(?:data cent(?:er|re)s?|AI (?:factor|infrastructure)\w*)\b", re.I)),
)
CHIP_HEAD = 700


def not_chips(words: str) -> tuple[str, str]:
    """(what it sells, the words) of a company filed among the chip makers whose own opening names another product and no chip; ("", "") else."""
    head = words[:CHIP_HEAD]
    if not head.strip() or _CHIP_SAYS.search(head):
        return "", ""
    hits = [(m.start(), kind, _said(m)) for kind, rx in _NOT_CHIPS if (m := rx.search(head))]
    return (min(hits)[1], min(hits)[2]) if hits else ("", "")


# ---------- biotech: not every drug maker, nor who supplies them ----------
BIOTECH_ONLY = re.compile(r"\bbio-?tech\w*", re.I)
_WIDER = re.compile(r"\bpharma\w*|\bdrugs?\b|\bhealth\w*|\blife sciences?\b|\bmedic\w*|\btools?\b|\bdiagnostic", re.I)
_SAYS_BIOTECH = re.compile(r"\bbio-?tech(?:nology)? (?:company|business|firm|leader)\b|\bbiotech\b(?= (?:that|focused|with))|\bsegments? \([^()]*\bbiotechnology\b", re.I)
_PHARMA_INDUSTRY = re.compile(r"^\s*pharmaceutical preparations\b", re.I)          # the US list files biologics apart ("Biological Products")
LARGE_DRUG_MAKER = 10_000.0   # $ million of a year's sales: with the drug makers' code and no word of biotechnology, a large pharmaceutical company
_CONSUMER_HEALTH = re.compile(r"\bself-care compan\w+|\bconsumer health(?:care)? (?:company|and personal care|brands|products)\b|\bOTC healthcare\b", re.I)
_TOOLS_INDUSTRY = re.compile(r"\binstruments?\b|\bmeasuring\b|\bdiagnostic substances\b(?!\))", re.I)
_TOOLS_PART = re.compile(r"\b(?:research|lab(?:oratory)?) tools\b|\bdiagnostics suppliers\b", re.I)
_TOOLS_SAYS = re.compile(r"\bserving science\b|\bsequencing\b|\binstruments?\b|\binstrumentation\b|\breagents?\b|\bassays?\b|\btest kits?\b|\bdiagnostics? (?:products?|tests?|testing|technolog\w+|company)\b|"
                         r"\bmolecular (?:tests?|diagnostics?)\b|\bclinical laborator\w+|\bIVD\b|\b(?:synthetic )?DNA (?:synthesis|products)\b", re.I)
# what it makes is said to be reagents or instruments "for the research ... markets", "for the discovery ... of novel therapies" (its customers' ones)
_TOOLS_FOR = re.compile(r"\b(?:produc|manufactur|sell|sold|suppl|provid|mak)\w*\b[^.;]{0,60}\b(?:reagents?|instruments?)\b[^.;]{0,40}\bfor (?:the )?(?:research|discovery|life scien\w+)\b", re.I)
_OWN_DRUG = re.compile(r"\b(?:product|drug) candidates?\b|\bclinical[- ]stage\b|\b(?:bio)?pharmaceutical company\b|\bradiopharmaceuticals?\b|\bbiologics company\b|\bour (?:therap\w+|medicines?|drugs?)\b|\bnovel (?:therap\w+|medicines?|drugs?)\b|\bgene therap\w+", re.I)


def not_biotech(c: dict, words: str, money=None, layer: str = "") -> str:
    """Why a company is no biotechnology company in a theme whose name is of biotech alone (one that also says pharma, drugs, health or life
    sciences holds them all): a large pharmaceutical company, a seller of consumer health goods, a maker of laboratory or diagnostic tools. ""
    when it is one or nothing says so."""
    ind = str(c.get("industry") or "")
    if _SAYS_BIOTECH.search(words):
        return ""
    if _PHARMA_INDUSTRY.search(ind):
        rev = ((money(c) if money else None) or (0, None))[0] or 0
        cap = c.get("cap")
        if rev >= LARGE_DRUG_MAKER and not (isinstance(cap, (int, float)) and cap < rev / 20):       # (sales no market value bears out are a misread filing)
            return f"a large pharmaceutical company, not a biotechnology one: its official industry is “{ind}”, its sales are above $10 billion a year, and its own words don't call it a biotechnology company"
        if (m := _CONSUMER_HEALTH.search(words)) and not _OWN_DRUG.search(words):
            return f"its own words say it sells consumer health goods (“{_said(m)}”), not biotechnology medicines"
    if m := _TOOLS_FOR.search(words[:LINE_HEAD]):
        return f"its own words say it sells what laboratories use (“{_said(m)}”), not medicines of its own"
    if (_TOOLS_INDUSTRY.search(ind) or _TOOLS_PART.search(layer)) and (m := _TOOLS_SAYS.search(words)) and not _OWN_DRUG.search(words):
        return f"its own words say it sells instruments, tests or laboratory supplies (“{_said(m)}”) and name no medicine of its own"
    return ""


def outside(c: dict, words: str | None, theme: str, money=None, layer: str = "") -> str:
    """Why a company is not of the theme at all, "" when it is or nothing says so. A drug theme's official industries ("Pharmaceutical
    Preparations", "Medicinal Chemicals & Botanical Products") also hold sellers of supplements and cannabis: the industry code and the company's
    own words must both be drugs. rel236: and in every theme, a company whose own opening says it left the business, or that its main one is
    another line (OTHER_LINES). `money(c)`: its latest year's (revenue, margin); `layer`: the part it is in."""
    ind = str(c.get("industry") or "")
    w = _words(c, words)
    if left := left_business(w, theme, HALF.sub("", str(layer or "")), ind):
        return f"its own words say it is no longer in this business (“{left}”)"
    line, said = other_line(w, theme)
    if line:
        return f"its own words say its main business is {line} (“{said}”)"
    if trade := own_trade(ind, theme):
        return f"its official industry is “{ind}”: {trade} are a trade of their own, not a part of this theme"
    if said := fossil_power(w, theme):
        return f"its own words say its main power is from coal or gas (“{said}”)"
    if why := no_bank(c, w, theme):
        return why
    if CHIP_THEME.search(str(theme or "")):
        m = RUNS_NETWORK.search(w) if _PHONE_INDUSTRY.search(ind) else None
        if m:
            return f"its official industry is “{ind}” and its own words say it runs a network (“{_said(m)}”), so it makes no chips"
        what, said = not_chips(w)
        return f"its own words say it sells {what} (“{said}”) and name no chip of its own" if what else ""
    if not DRUG_THEME.search(str(theme or "")):
        return ""
    if BIOTECH_ONLY.search(str(theme or "")) and not _WIDER.search(str(theme or "")) and (why := not_biotech(c, w, money, str(layer or ""))):
        return why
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


# A part for the trusts that lend on property holds no owner of land or buildings (the live US REITs theme's "Mortgage REITs" counted Weyerhaeuser's
# timberland, Alexandria's laboratories and Lamar's billboards, each sent there because it is where most of its official industry's companies are)
_MORTGAGE_PART = re.compile(r"\bmortgage (?:REITs?|(?:real estate )?(?:investment )?trusts?)\b", re.I)
_LENDS_SAYS = re.compile(r"\bmortgages?\b|\bloans?\b|\blend(?:s|er|ers|ing)\b|\bcredit\b|\bdebt\b|\bMBS\b|\bfinance company\b|\bfinancing\b|\bservicing\b", re.I)
_ANY_OWNER_PART = re.compile(r"\bniche\b|\bspeciali[sz]ed\b|\bspecialty\b|\bdiversified\b", re.I)
_OWNS_SAYS = re.compile(r"\bacres\b|\btimberlands?\b|\bfarms\b|\bcampus(?:es)?\b|\blife science\b|\badvertising\b|\bcorrection(?:s|al)\b|\bground leases?\b|"
                        r"\b(?:own|owns|owned|owning|owner)\b[^.;]{0,80}\b(?:propert(?:y|ies)|buildings?|real estate|land|assets|facilities)\b|\bproperty portfolio\b", re.I)


def _owner_home(lay: str, w: str, names: list[str]) -> tuple[str, str] | None:
    to = next((n for n in names if _ANY_OWNER_PART.search(n) and not _MORTGAGE_PART.search(n)), None)
    if to is None or not _MORTGAGE_PART.search(lay) or _LENDS_SAYS.search(w) or not (m := _OWNS_SAYS.search(w)):
        return None
    return to, f"its own words are of property it owns or runs (“{_said(m)}”) and name no loan, and “{lay}” is a part for lenders on property"


# The parts of a power theme by what turns the turbine, by the wires, and by the gas pipe (ov252: the Utilities deck had Adani Power, "the largest private
# thermal power producer in India", among "Renewable and hydro project developers", Waa Solar in "Thermal and hydro generation", Insolation Energy's solar
# panels among the generators, Triveni's gearboxes in "Power transmission and grid networks" and a seller of electric car chargers in "City gas
# distribution"): each was moved there by its official industry, which names the wire or the plant and not the fuel or the goods.
_POWER_PART = re.compile(r"\bgenerat(?:ion|ors?)\b|\bpower producers?\b|\bproject developers?\b|\brenewable developers?\b|\bpower transmission\b|\bgrid (?:networks?|operators?)\b|"
                         r"\b(?:power|electricity) distribution\b", re.I)
_MAKERS_PART = re.compile(r"\bmakers?\b|\bmanufactur\w+|\bequipment\b", re.I)
_CITY_GAS_PART = re.compile(r"\b(?:city |natural |piped )?gas (?:distribution|distributors?|networks?|suppl(?:y|iers?))\b", re.I)
_THERMAL_WORD = re.compile(r"\bthermal\b|\bcoal\b|\blignite\b|\bgas[- ](?:based|fired)\b|\bconventional\b", re.I)
_CLEAN_WORD = re.compile(r"\brenewables?\b|\bsolar\b|\bwind\b|\b(?:clean|green) (?:energy|power)\b", re.I)
_HYDRO_WORD = re.compile(r"\bhydro\w*", re.I)
_GOODS_SAYS = re.compile(r"\b(?:manufactur\w*|makes|making|builds?|building|delivers?|suppl(?:y|ies|ier))\b[^.;]{0,60}?\b(solar (?:PV )?(?:panels?|modules?|cells?)|wind turbines?|"
                         r"gear ?box(?:es)?|gears|transformers?|switchgears?|insulators?|cables?|conductors?|boilers?)\b", re.I)
_MAKES_POWER = re.compile(r"\bgenerat(?:es?|ing|ion)\b|\bpower producers?\b|\b(?:sale|sells?|selling) (?:of )?(?:bulk )?(?:power|electricity)\b", re.I)


def _power_home(lay: str, w: str, ind: str, names: list[str]) -> tuple[str | None, str] | None:
    head = w[:FOSSIL_HEAD]
    if not head.strip() or _MAKERS_PART.search(lay):
        return None
    if _CITY_GAS_PART.search(lay) and any(_POWER_PART.search(n) for n in names) and not re.search(r"\bgas\b|\bCNG\b|\bLNG\b", f"{w} {ind}", re.I):
        return None, f"“{lay}” is a part for sellers of gas, and neither its own words nor its official industry names gas"
    if not _POWER_PART.search(lay):
        return None
    if (m := _GOODS_SAYS.search(head)) and not _MAKES_POWER.search(head[:m.end()]):
        made = set(re.findall(r"[a-z]{4,}", re.sub(r"s\b", "", m.group(1).lower())))
        to = max((n for n in names if n != lay and _MAKERS_PART.search(n)), key=lambda n: (sum(x in n.lower() for x in made), "equipment" in n.lower()), default=None)
        return (to, f"its own words say it makes goods (“{_said(m)}”), and “{lay}” is a part for those that run plants or lines") if to else None
    coal, clean = _FOSSIL_SAYS.search(head), _CLEAN_SAYS.search(head)
    if coal and (clean is None or coal.start() < clean.start()) and _CLEAN_WORD.search(lay) and not _THERMAL_WORD.search(lay):
        to = next((n for n in names if n != lay and _THERMAL_WORD.search(n) and not _MAKERS_PART.search(n)), None)
        return (to, f"its own words say its main power is from coal or gas (“{_said(coal)}”)") if to else None
    clean = _CLEAN_WORD.search(head)
    if clean and _THERMAL_WORD.search(lay) and not _CLEAN_WORD.search(lay) and not _THERMAL_WORD.search(w) and not _HYDRO_WORD.search(w):
        to = next((n for n in names if n != lay and _CLEAN_WORD.search(n) and not _MAKERS_PART.search(n) and _POWER_PART.search(n)), None)
        return (to, f"its own words say its power is from the sun or the wind (“{_said(clean)}”)") if to else None
    return None


# A part a theme keeps for groups based abroad (ov252, the live Regional banks theme: KB Financial of Korea and Bank Bradesco of Brazil were sent out of
# "Foreign banking groups earning loan interest", no line of theirs saying "foreign", and led the US regional and property lenders by income)
_ABROAD_PART = re.compile(r"^(?:large |major |other )?(?:foreign|non-US|overseas)\b|\bbased (?:abroad|outside the US)\b", re.I)


def _abroad_home(lay: str, c: dict, names: list[str]) -> tuple[str, str] | None:
    to = next((n for n in names if _ABROAD_PART.search(n)), None)
    if to is None or not c.get("abroad") or _ABROAD_PART.search(lay):
        return None
    return to, f"it is based abroad, and “{to}” is the theme's part for those"


# ---------- those that build homes ----------
_HOMES_PART = re.compile(r"\bhome-? ?build\w*|\bhouse-? ?build\w*|\bhome construction\b", re.I)
_NOT_ITS = r"(?:(?!\b(?:to|for|serv\w+|suppl\w+|products?|materials?|software|loans?|lender)\b)[^.;])"          # within one clause, of its own work
_BUILDS_HOMES = re.compile(rf"\b(?:is|are|as) (?:an?|one of the|the|among the)\b{_NOT_ITS}{{0,80}}\b(?:home-? ?builders?|home-construction compan(?:y|ies))\b(?! (?:suppl|product|custom))|"
                           rf"\b(?:design|build|construct)\w*\b{_NOT_ITS}{{0,60}}\b(?:sale of|sells?|selling|market)\b{_NOT_ITS}{{0,120}}\bhomes?\b|"
                           r"\b(?:designs?|develops?|constructs?),? (?:and )?(?:constructs?|builds?)\b(?:(?!\b(?:products?|materials?|software|suppl\w+)\b)[^.;]){0,180}\bhomes?\b|"
                           r"\b(?:offers?|builds?) (?:an? )?(?:wide )?(?:variety|range|selection) of home styles\b", re.I)
HOMES_HEAD = 420               # characters of its own words read for what it builds
_LUXURY = re.compile(r"\bluxury\b|\bcustom homes?\b", re.I)


def _builder_home(lay: str, w: str, names: list[str]) -> tuple[str | None, str] | None:
    """ov r1 (the Homebuilders theme: PulteGroup, "the third-largest home-construction company in the United States", Toll Brothers and LGI Homes among the
    makers of building products, Hovnanian among the mortgage lenders): one whose own words say it builds and sells homes stands in a part of those."""
    if _HOMES_PART.search(lay) or not (parts := [n for n in names if _HOMES_PART.search(n)]) or not (m := _BUILDS_HOMES.search(w[:HOMES_HEAD])):
        return None
    dear = [n for n in parts if _LUXURY.search(n)]
    to = dear[0] if dear and _LUXURY.search(w[:HOMES_HEAD]) else next((n for n in parts if n not in dear), parts[0])
    return to, f"its own words say it builds homes (“{_said(m)}”), and “{lay}” is another line of work"


def home(layer: str, c: dict, words: str | None, theme: str, names: list[str], money=None) -> tuple[str | None, str] | None:
    """(the name of the part it belongs in, why) for a company in a part of the theme it can't be of; (None, why) when the theme has no part for
    it; None when it is where it belongs or nothing it says shows otherwise. `names`: the theme's parts; `money(c)`: its latest year's (revenue, margin)."""
    lay = HALF.sub("", str(layer or ""))
    w = _words(c, words)
    got = _abroad_home(lay, c, names) or _bank_home(lay, c, w, names)
    if got is None:
        got = _owner_home(lay, w, names)
    if got is None:
        got = _power_home(lay, w, str(c.get("industry") or ""), names)
    if got is None and CHIP_THEME.search(str(theme or "")):
        got = _chip_home(lay, c, w, names)
    if got is None and DRUG_THEME.search(str(theme or "")):
        got = _drug_home(lay, c, w, names, money)
    if got is None:
        got = _builder_home(lay, w, names)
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


# ---------- a part's name a reader understands ----------
# rel236 (the live Semiconductors theme: Intel in "Makers of their own products"): a part the map's split made is named by how its companies earn
# (theme_check.MODELS), which says nothing of what they make. That name stays the map's own key for the part; what is shown is the kind of goods
# its companies' official industry names, else the theme's: "Makers of other semiconductor products".
_HOW_NAMES = {
    "Makers of their own products": "Makers of other {x} products",
    "Product designers that outsource making": "Designers of {x} products made by others",
    "Parts, component and ingredient makers": "Suppliers of {x} parts and materials",
    "Designs licensed for royalties": "Licensing and royalty companies",
}
_KEEP_S = re.compile(r"(?:ss|ics|goods|gas|glass|series)$", re.I)


def _goods(theme: str, industries: list[str]) -> str:
    """The goods a part's companies make, in the words of the official industry most of them are filed under, one thing and in the singular
    ("semiconductor", "auto component", "aerospace and defence"); the theme's own name when no industry is stored; "" when they are of
    different industries (Software's holds chip, network and weapon makers: "Makers of other products")."""
    from collections import Counter

    from .theme_base import NO_ONE_BUSINESS, industry_label
    named = Counter(x for x in (industry_label(i) for i in industries if i) if x and not re.search(NO_ONE_BUSINESS, x, re.I) and not re.search(r"\bservices?\b", x, re.I))
    known = [i for i in industries if i]
    top = next((x for x, n in named.most_common(1) if n * 2 >= len(known)), "") if known else re.split(r"[(,:]", str(theme or ""))[0]
    ws = re.sub(r"\s*\([^()]*\)", "", top).strip().split()
    while len(ws) > 1 and re.fullmatch(r"(?:makers?|producers?|manufacturers?|products?|companies|equipments?|industry|sector)", ws[-1], re.I):
        ws.pop()
    if ws and ws[-1].lower().endswith("s") and not _KEEP_S.search(ws[-1]):
        ws[-1] = ws[-1][:-1]
    return " ".join(w if w.isupper() and len(w) > 1 else w.lower() for w in ws)


def plain_part(name: str, theme: str, industries: list[str] = ()) -> str:
    """A part's name as it is shown: one named only by how its companies earn says what they make; any other as it is."""
    base, half = HALF.sub("", str(name or "")), (HALF.search(str(name or "")) or [""])[0]
    base = base.removesuffix(", by revenue model")
    to = _HOW_NAMES.get(base)
    if to is None:
        return name
    x = _goods(theme, list(industries))
    if "{x}" in to and DRUG_THEME.search(x + " " + str(theme or "")) and base.startswith("Parts"):
        return "Suppliers of drug ingredients" + half
    return " ".join(to.format(x=x).split()) + half


def _renamed(x, names: list[tuple[str, str]]):
    if isinstance(x, str):
        for a, b in names:
            if a in x:
                x = x.replace(a, b)
        return x
    if isinstance(x, dict):
        return {k: _renamed(v, names) for k, v in x.items()}
    return [_renamed(v, names) for v in x] if isinstance(x, list) else x


def needs_words(theme: str) -> bool:
    """Whether a theme's companies can't be told apart without their own words (chips, drugs)."""
    return bool(CHIP_THEME.search(str(theme or "")) or DRUG_THEME.search(str(theme or "")))


# a part's words that say it is empty ("No companies are placed here.", the live Indian banks page's line for the eight small finance banks placed there
# after the line was written) or speak of one company ("This company makes cement ...", on a part of four) describe no part that holds companies
NOT_A_PART = re.compile(r"^(?:No|Not any|There (?:are|is) no)\s+(?:companies|company|members?)\b|^(?:This|The) (?:company|firm)\b|\bplaced here\b|"
                        r"\b(?:layer|part|stage|segment|category) is (?:empty|blank)\b", re.I)


def described(vc: list[dict]) -> list[dict]:
    """The parts of a map, none with a line that its own companies contradict (NOT_A_PART): such a sentence is left out, the others stand."""
    out = []
    for v in vc:
        line = str(v.get("description") or "") if isinstance(v, dict) else ""
        if line and NOT_A_PART.search(line) or line and any(NOT_A_PART.search(s) for s in re.split(r"(?<=[.!?])\s+", line)):
            n = len(v.get("companies") or [])
            keep = [s for s in re.split(r"(?<=[.!?])\s+", line) if not NOT_A_PART.search(s) or n == 1 and re.match(r"(?:This|The) (?:company|firm)\b", s, re.I)]
            v = {**v, "description": " ".join(keep) if n else line}
        out.append(v)
    return out


def plain_map(m: dict, industry_of=None) -> dict:
    """A stored map as a page shows it: each part under its plain name (plain_part), and that name wherever the map's own lines say the old one, with
    no line its own companies contradict (described)."""
    if isinstance(m.get("value_chain"), list):
        m = {**m, "value_chain": described(m["value_chain"])}
    return said_plainly(m, m, industry_of)


def said_plainly(x, m: dict, industry_of=None):
    """`x` (a theme's map, its figures, its list of companies) with the parts of the map `m` under their plain names wherever they are said."""
    names: dict[str, str] = {}
    taken = {str(v.get("layer") or "") for v in m.get("value_chain") or [] if isinstance(v, dict)}
    for v in m.get("value_chain") or []:
        if not isinstance(v, dict) or v.get("official"):
            continue
        old = str(v.get("layer") or "")
        new = plain_part(old, str(m.get("sector") or ""), [i for c in v.get("companies") or [] if isinstance(c, dict)
                                                          if (i := str(c.get("industry") or (industry_of(c.get("ticker")) if industry_of else "") or "").split(" > ")[-1])])
        if new != old and new not in taken:
            names[old] = new
            taken.add(new)
    return _renamed(x, sorted(names.items(), key=lambda t: -len(t[0]))) if names else x


# ---------- the two halves of one group: a size word holds for every company in the half ----------
HALF_LINE = re.compile(r" The (?:larger|smaller) half of one group by (?:market value|yearly revenue); .*$")


def halves_of(rows: list[tuple[str, float, float]]) -> tuple[set, set, int] | None:
    """rel236 (the live Paper and Paperboard theme: a company of ₹33 crore of sales in "Mills (larger)", one of ₹500 crore in "Mills (smaller)": the
    halves were cut by market value once, and companies added later all went to the larger one). The two halves of one group: (the larger half's
    symbols, the smaller's, the measure: 1 the latest year's revenue, 2 market value), of `rows` (symbol, revenue, market value). Every company of
    the larger half is larger by that measure than every one of the smaller, and one without it is never called larger. By market value only
    when fewer than half of them have a revenue stored; None when neither is known of half of them."""
    for by in (1, 2):
        known = sorted(((r[by], r[0]) for r in rows if isinstance(r[by], (int, float)) and r[by] > 0), key=lambda t: (-t[0], t[1]))
        if len(known) < 2 or len(known) * 2 < len(rows):
            continue
        n = len(known) // 2
        while n < len(known) and known[n][0] == known[n - 1][0]:          # (two of one size are never on two sides of the cut)
            n += 1
        big = {s for _r, s in known[:n]}
        return big, {r[0] for r in rows} - big, by
    return None


def recut_halves(vc: list[dict], money) -> None:
    """Each pair of halves of the map cut again (halves_of), in place, and its line says by what."""
    for a in vc:
        b = next((x for x in vc if a.get("scale") == "larger" and x.get("scale") == "smaller" and x.get("layer") == a.get("sibling")), None)
        if b is None:
            continue
        both = list(a.get("companies") or []) + list(b.get("companies") or [])
        cut = halves_of([(c.get("ticker"), (money(c) or (0, None))[0] or 0, c.get("cap") or 0) for c in both])
        if cut is None:
            continue
        a["companies"], b["companies"] = [c for c in both if c.get("ticker") in cut[0]], [c for c in both if c.get("ticker") not in cut[0]]
        for v in (a, b):
            if isinstance(v.get("model"), dict) and v["model"].get("line"):
                v["model"] = {**v["model"], "line": re.sub(r"(?<= half of one group by )(?:market value|yearly revenue)(?=; )", ("yearly revenue", "market value")[cut[2] - 1], str(v["model"]["line"]))}


# ---------- a part named for small banks holds no large one ----------
_SMALL_PART = re.compile(r"\bsmall(?:er)?\b(?! finance)|\bcommunity\b|\bmicro\b", re.I)
_LARGE_PART = re.compile(r"\blarge(?:st|r)?\b|\bbig\b|\bmega\b|\bmid[- ]?(?:sized?|cap|tier)\b|\bmoney[- ]cent(?:er|re)\b", re.I)
_NOT_BY_SIZE = re.compile(r"\bforeign\b|\bcustody\b|\bfunds?\b|\bsoftware\b", re.I)
SIZE_APART = 4.0               # times the next largest of a part for small companies
SIZE_LEAST = 5                 # companies with a market value the part must hold for its sizes to say anything


def misfit_sizes(parts: list[tuple[str, list[tuple[str, float]]]], says=None) -> list[tuple[str, str, str, str]]:
    """The large banks in a part named for small ones (the owner, December 2026: Ally Financial, $11 billion, among "Small community banks" whose
    next largest is $1.8 billion): [(symbol, its part, the part it belongs in, why)]. `parts`: (name, [(symbol, market value)]). It belongs in the
    bank or lender part its own words say the most of (`says(symbol, part)`: how many of the part's words they say), the one whose middle
    company is nearest its size where they say as much of two; never in one named for a size, whose companies its size alone can't place it among."""
    rows = []
    med = {n: statistics.median([c for _s, c in cs if c > 0]) for n, cs in parts if sum(1 for _s, c in cs if c > 0) >= 3}
    for name, cs in parts:
        base = HALF.sub("", name)
        if not _SMALL_PART.search(base) or _LARGE_PART.search(base) or not bank_part(base):
            continue
        known = sorted(((c, s) for s, c in cs if c > 0), reverse=True)
        homes = [n for n in med if n != name and (bank_part(n) or _OTHER_LENDERS.search(n)) and not _NOT_BY_SIZE.search(n) and not _SMALL_PART.search(n) and not _LARGE_PART.search(n)]
        while homes and len(known) > SIZE_LEAST and known[0][0] >= SIZE_APART * known[1][0]:
            own, s = known.pop(0)
            to = max(homes, key=lambda n: (says(s, n) if says else 0, -abs(math.log(own / med[n]))))
            rows.append((s, name, to, f"“{base}” is a part for small banks, and its market value is over {int(SIZE_APART)} times that of the next largest in it"))
    return rows


def words_say(text: str, part: str, theme: str) -> int:
    """How many words of a part's name a company's own words say, but the theme's own and the ones every bank says."""
    from . import theme_base as B
    return B.kind_score({"layer": part}, B._kind_read(B.own_text(text or "")), B.kind_stems(str(theme or "").lower()) | B.kind_stems("bank banks lender lenders lending"))[0]


def sized_right(vc: list[dict], say=None, theme: str = "") -> tuple[list[dict], list[dict]]:
    """misfit_sizes over a map: (its parts, a row for each company moved)."""
    named = {v["layer"]: v for v in vc if v.get("layer") and not v.get("official")}
    num = lambda c: float(c["cap"]) if isinstance(c.get("cap"), (int, float)) else 0.0      # noqa: E731
    rows: list[dict] = []
    for s, frm, to, why in misfit_sizes([(n, [(c.get("ticker"), num(c)) for c in v.get("companies") or []]) for n, v in named.items()],
                                        lambda s, n: words_say(say(s) if say else "", n, theme)):
        c = next(x for x in named[frm]["companies"] if x.get("ticker") == s)
        _move(c, frm, named[to], why, rows)
        named[frm]["companies"] = [x for x in named[frm]["companies"] if x is not c]
    return vc, rows


def by_words(theme: str) -> bool:
    """Whether the theme's rules read what its companies say, not only their official industry and name: every theme's do since rel236 (a business
    left, another main line)."""
    return bool(str(theme or "").strip())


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
            why = outside(read(c), w, theme, money, v.get("layer") or "")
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
    vc, sized = sized_right(vc, say, theme)
    same += sized
    if money:
        recut_halves(vc, money)
    held = {_name(v) for v in vc if v["companies"]}
    # (a part that gave every company of its own away is no part; one the map keeps empty for its own reasons stays as it was)
    left = {r["from"] for r in rows + same} | {MEMORY_PART}
    return [v for v in vc if v["companies"] or v.get("official") or _name(v) not in left - held], rows + same
