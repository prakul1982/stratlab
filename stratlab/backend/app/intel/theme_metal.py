"""metal250 (the owner's live US Gold miners deck, 27 Dec 2026): a theme named for one mined metal ("Gold miners", "Lithium", "Copper mining companies") is
of the companies that mine that metal. Its map takes every mining industry there is ("Metal Mining", "Bituminous Coal", "Nonmetallic Minerals"), so an
official industry alone never says which metal a company digs up: the deck counted a steelmaker, two coal companies and a sand company as gold miners.

One table and two reads, for both markets and every such theme; a theme whose name says anything more ("Steel and mining", "Gold loans", "Coal power") is
none of these, and nothing changes for it."""
import math
import re

# one family: what a company of it calls its metal. Gold and silver come out of the same mines and are one official industry
FAMILIES = {
    "gold and silver": r"\bgold\b|\bsilver\b|\bprecious[- ]metals?\b|\bbullion\b",
    "platinum": r"\bplatinum\b|\bpalladium\b|\bpgms?\b",
    "copper": r"\bcopper\b",
    "lithium": r"\blithium\b|\bspodumene\b",
    "uranium": r"\buranium\b",
    "rare earths": r"\brare[- ]earths?\b|\bscandium\b",
    "nickel": r"\bnickel\b",
    "zinc": r"\bzinc\b",
    "cobalt": r"\bcobalt\b",
    "coal": r"\bcoals?\b|\blignite\b",
}
# what else a miner may lead with; never a theme of this table (their makers are more than miners)
OTHERS = r"\bsteel\w*|\biron[- ]ore\b|\baluminum\b|\baluminium\b|\bbauxite\b|\bsands?\b|\baggregates\b|\bpotash\b|\bphosphates?\b|\bgraphite\b|\bvanadium\b|\btungsten\b|\bantimony\b|\bmanganese\b|\bcrushed stone\b|\blime\b|\bsalt\b|\bsoda ash\b|\btitanium\b|\btin\b|\bniobium\b|\bboron\b|\bzircon\w*|\bdiamonds?\b"
_PLAIN = re.compile(r"\b(?:the|and|us|u\.s\.|india|indian|american|global|listed|small|large|senior|junior|mid[- ]tier|miners?|mining|producers?|production|"
                    r"explorers?|exploration|royalt(?:y|ies)|streaming|companies|stocks|sector|industry|metals?)\b|[^a-z]+", re.I)
MINES = re.compile(r"\bmin(?:e|es|ed|ing|ers?|erals?)\b|\bexplor\w*|\bmetals?\b|\bores?\b|\bdrill\w*|\broyalt\w*", re.I)
ELSEWHERE = re.compile(r"\bpatients?\b|\bclinical\b|\bhuman body\b|\bsoftware\b|\btherap\w*|\bdrugs?\b", re.I)
READ = 900          # the opening of a company's own words, where it says what it is


def family(theme: str) -> str:
    """The metal family a theme is named for, "" when it is named for none, for two, or for more than mining one."""
    t = str(theme or "").lower()
    if re.search(r"(?:\band|&|,|/)\s*(?:mining|metals?)\b", t):          # "Steel and mining", "Gold & metals": more than the one metal
        return ""
    got = [k for k, rx in FAMILIES.items() if re.search(rx, t)]
    if len(got) != 1:
        return ""
    return "" if _PLAIN.sub("", re.sub(FAMILIES[got[0]], " ", t)).strip() else got[0]


VERSION = 1         # these rules' version: a change makes the page and every deck of a theme named for a metal again (mark), and of no other theme


def mark(theme: str) -> list[str]:
    """What a metal theme's kept page, membership and files are keyed by besides the rest, so none made before these rules is ever served again."""
    return [f"metal{VERSION}"] if family(theme) else []


def _first(text: str, fam: str) -> tuple[str, int, int]:
    """(the first metal the text names, where, where the theme's own is first named or -1)."""
    best = ("", len(text) + 1)
    for k, rx in [*FAMILIES.items(), ("another material", OTHERS)]:
        m = re.search(rx, text, re.I)
        if m and m.start() < best[1]:
            best = (k if k != "another material" else m.group(0).lower(), m.start())
    own = re.search(FAMILIES[fam], text, re.I)
    return best[0], best[1], own.start() if own else -1


def stands(theme: str, name: str, industry: str, about: str | None) -> tuple[str, str]:
    """How a company stands to a theme named for one metal: ("", "") for a theme that is none, else ("own", "") for a company of that metal, ("part", why)
    for one that names it after another metal of its own (Freeport: copper, gold and molybdenum), ("other", why) for one whose words say it is something
    else, ("unknown", why) for one with nothing to read it by. Its name and its own words come before its official industry, which can be wrong (Warrior
    Met Coal and CONSOL are filed under silver ores)."""
    fam = family(theme)
    if not fam:
        return "", ""
    text = str(about or "")
    text = "" if text.startswith("From its own filings:") else text[:READ]
    by_name, _n, named = _first(str(name or ""), fam)
    first, _at, own = _first(text, fam)
    if named >= 0 or first == fam:
        return "own", ""
    if first or by_name:
        what = first or by_name
        if own >= 0:
            if re.search(FAMILIES[fam], industry or "", re.I) and not by_name:      # gold's own industry, its opening naming copper first
                return "own", ""
            return "part", f"its own words name {what} before {fam}: another miner, with {fam} besides"
        return "other", f"its {'own words name' if first else 'name says'} {what}, never {fam}"
    if re.search(FAMILIES[fam], industry or "", re.I):                    # "Gold And Silver Ores": the industry is that metal's own
        if ELSEWHERE.search(text) and not MINES.search(text):
            return "other", "its own words say another business, nothing of mining"
        return "own", ""
    if not text:
        return "unknown", "no words of its own say what it mines"
    return "other", f"its own words never name {fam}"


EXPLORING = re.compile(r"\bexplor\w*|\bdevelop(?:ment|ers?|ing)\b|\bjuniors?\b", re.I)
PRODUCING = re.compile(r"\bproduc(?:ers?|ing|tion)\b|\bsenior\b|\bmajors?\b|\bmid[- ]tier\b", re.I)
ROYAL = re.compile(r"\broyalt\w*|\bstream\w*", re.I)


def explores(layer: str) -> bool:
    """Whether a part is named for finding a deposit, not for working one ("Exploration and development miners")."""
    return bool(EXPLORING.search(layer or "")) and not PRODUCING.search(layer or "")


def producing_part(layer: str, revenue: float, grown: bool, parts: list[tuple[str, list[float]]]) -> str:
    """The producers' part a miner with a producing company's sales belongs in instead of an explorers' part, "" when it stays: of the theme's parts named
    for producers ([(name, its companies' revenues)]), the one whose middle company is nearest in size (Newmont, $22.7 billion, sat with the explorers)."""
    if not grown or not revenue or not explores(layer):
        return ""
    near = []
    for name, sales in parts:
        rev = sorted(x for x in sales if x and x > 0)
        if PRODUCING.search(name) and not explores(name) and not ROYAL.search(name) and rev:
            near.append((abs(math.log(rev[len(rev) // 2] / revenue)), name))
    return min(near)[1] if near else ""
