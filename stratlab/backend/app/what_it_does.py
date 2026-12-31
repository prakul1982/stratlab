"""One plain line on what a company does, for the top of its page and of its public page (Release 225: a person new to shares met forty figures
before anything said what the company sells). It is always a sentence somebody wrote about the company, never one made here: its own stored
description's, else the encyclopedia entry its page already shows, credited to it. "" when neither says what it does, and never a source read
for it: only what is already kept.

Release 256 weighed every sentence held and took the best. ov r1 turned the rule round, after fifteen readings that each found another bad wording:
a sentence is printed only where it proves itself (one_sentence.why_not: one whole sentence, of this company, saying in the present what it makes,
sells or runs). Decks, guides, workbooks, comparisons and the web pages all read `own`; nothing is repaired, the next source is read, and a deck
with none says it from our own fields (`from_fields`)."""
import re
from functools import lru_cache

from .intel.net import TTLCache

_cache = TTLCache(max_items=600, max_bytes=512 * 1024)
KEEP = 6 * 3600
MOST = 190                  # characters: two lines on a phone
ENOUGH = 3                  # what a sentence must be worth to be a line

# what it makes, sells or runs, said with a verb of the work
_WORK = re.compile(r"\b(?:manufactur(?:es|ing|er|ers)|makes|making|maker|produces|production of|producer|sells|selling|seller|provid(?:es|ing|er|ers)|supplies|supplier|offers|offering|"
                   r"designs|designing|develops|operates (?!in\b|across\b|under\b|through\b)|operates in (?:the )?[\w &-]{2,40}? (?:segment|business|sector|industry)|runs|distribut(?:es|ing|or)|retailer|retailing|engaged in|(?:is|are|been) in the (?:\w+ )?business|"
                   r"business(?:es)? (?:include|encompass|compris)|products include|services include|specializ|specialis|facilitat|generat(?:es|ion of)|mining|explor(?:es|ation)|refin(?:es|ing)|"
                   r"transmission|is into|involved in|deals in|trades in|principal activit|owns and operates|leader in|platforms? for|active in)", re.I)
# what kind of company it is: "is an Indian multinational paint company", "is the second-largest private sector bank"
_KIND = re.compile(r"\b(?:is|are|was)\s+(?:primarily |mainly |also )?(?:an?|the|one of|among|amongst|india.s|in the)\b[^.;]{0,130}?\b(?:compan(?:y|ies)|bank|corporation|retailer|manufacturer|producer|provider|"
                   r"operator|conglomerate|platform|chain|utility|insurer|lender|developer|supplier|organi[sz]ation|business|maker|brewer|refiner|carrier|airline|broker|exchange|reit|statutory body|firm|undertaking)s?\b", re.I)
# a kind that names a trade, not only "a multinational conglomerate"
_BARE_KIND = re.compile(r"\bis\s+(?:an?|the|one of|among|amongst)\s+(?:[\w’'.-]+\s+){0,3}?(?:multinational|global|leading|largest|respected|lifestyle|indian|american)?\s*"
                        r"(?:conglomerate|corporation|company|companies|holding company|conglomerate holding company)\b(?!\s+(?:that|which|speciali|engaged|provid|manufactur|mak|sell|predominantly|known|offer|in\s+\w+\s+(?:business|sector)))", re.I)
_TRADE = re.compile(r"\b(?:automo|it services|consult|paint|bank|insur|oil|gas|energy|power|electric|steel|cement|pharma|drug|software|technology|telecom|retail|food|beverage|consumer goods|aerospace|defen[cs]e|media|payment|"
                    r"mining|coal|chemical|adhesive|port|logistics|airline|hotel|hospital|health|textile|jewel|fashion|real estate|railway|semiconductor|chip|financial|equipment|engineering|decor|tobacco|cigarette)", re.I)
# whose it is, when it began, where it sits, how large it ranks
_STANDING = re.compile(r"\b(?:flagship|(?:a )?part of (?:the )?\w+ group|stakes?|shareholding|ownership|equity|promoted by|founded|established in|incorporated|spun out|created through|became (?:a|the)|subsidiary of|largest subsidiary|joint[- ]venture|"
                       r"headquarters|ranked|fortune\s+\d+|forbes|market capitali[sz]ation|tax ?payer|merger|formerly|acquired|associat(?:ed|ion) with)\b", re.I)
# how its report is laid out, what it aims for, its sites, its people, a count on a date
_NOT_IT = re.compile(r"\b(?:mission(?!-critical)|strategy|vision|aims? to|goals?|we are organi[sz]ed|our segments|reportable segments?|each of our|operating margin|facilities (?:in|are)|employees|as of\b|as on\b|fiscal|"
                     r"other business(?:es)?\b|forward-looking|this report|annual report|registrant|see (?:note|item)|competit|benefits from|in terms of|shareholders|stockholders|securities act|"
                     r"(?<!world )depends? on|risk factors?|regulat(?:ed|ion)|our (?:success|culture|people|customers)|believe|patents?|seasonal)", re.I)
CAP = 4                     # a sentence that says its work and one that also names its trade: the first of them is the line
_SPLIT = re.compile(r"(?<=U\.S\.)\s+(?=(?:We|Our|The Company|It) )|(?<=\d{2}\.)\s+(?=[A-Z][a-z]+\s)|(?<=[a-z]{2}\.)\s+(?=i[A-Z][a-z])|(?:(?<=[a-z)\]][.!?])|(?<=[A-Z]{2}\.))\s+(?=[A-Z“\"(])|(?<=[a-z]{3}\.)(?=[A-Z][a-z]+\s)")
_ABBREV = re.compile(r"\b(?:Inc|Ltd|Corp|Co|Cos|No|St|Mr|Dr|Bros|vs|Pvt|Cr|approx|etc)\.$")


def sentences(text: str) -> list[str]:
    """The text's sentences, one that lost its space kept apart ("touch-points.The ICICI group") and "Inc." never an end."""
    out: list[str] = []
    for x in _SPLIT.split(" ".join(str(text or "").split())):
        if out and _ABBREV.search(out[-1]):
            out[-1] += " " + x
        else:
            out.append(x)
    return [x.strip() for x in out if x.strip()]


# a heading the profile runs into its text ("... in real estate business Business Overview: LAHL focuses on ..."): the paragraph before it ends there, the one after it starts
_HEAD = re.compile(r"\s*(?:\b(?:Current and [Ll]egacy|Business|Company|Product|Products|Services?|Key|Core|Main|Market|Industry|Revenue|Segment|Segments|Operating|Operational|Brand|Corporate)\s+(?:and\s+)?)"
                   r"(?:Overview|Profile|Segments?|Portfolio|Offerings?|Mix|Position|Leadership|Verticals?|Divisions?|Model|Details|Activit(?:y|ies)|Areas?|Business(?:es)?|Break-?up|Split|Offered|Services|Products)"
                   r"(?:\s+(?:Overview|Details|Offered|Mix))?(?:\s*[-–][^:.]{0,40})?\s*(?::-?\s*|(?=\s+(?:[a-e1-5]\)|[A-Z])))")


def pieces(text: str | None) -> list[str]:
    """The text's sentences as they stand in it; a heading ends the paragraph before it, and what it ends is a sentence with its stop lost."""
    from .intel import theme_base
    out: list[str] = []
    t = " ".join(re.sub(r"[\u200b-\u200d\u2060\ufeff]", "", str(text or "")).split())
    if t.startswith("From its own filings"):
        return []
    parts = _HEAD.split(t)
    for i, p in enumerate(parts):
        xs = sentences(p)
        if xs and i + 1 < len(parts) and not re.search(r"[.!?;:,]$", xs[-1]):
            xs[-1] += "."
        out += xs
    if out and len(t) < theme_base.CUT_NEAR and re.search(r"[a-z)]$", out[-1]):          # a short text kept whole that simply ends without its stop
        out[-1] += "."
    return [x for x in out if not theme_base._PRESS.search(x)]


# a sentence on one of its markets ("For data centers, we offer AI accelerators"): what follows it speaks of the next one, never of the whole company
_ONE_MARKET = re.compile(r"(?:For|In|Within|Across) (?!addition\b|terms\b|collaboration\b|partnership\b|association\b|line\b|order\b|more\b|over\b|many\b|general\b|total\b|particular\b|fiscal\b|all\b|the (?:year|quarter|past|last)\b|(?:January|February|March|April|May|June|July|August|September|October|November|December)\b)"
                         r"(?:the )?[A-Za-z][A-Za-z &-]{2,40}, (?:we|our|it|the [Cc]ompany)\b")


def read(text: str | None, name: str, sym: str = "", short: str = "") -> tuple[list[str], list[tuple[str, str]]]:
    """(the sentences of a text that prove themselves, by the company's name, in their order; the rest, each with why not)."""
    from . import one_sentence as O
    got, no = [], []
    for x in pieces(text):
        if _ONE_MARKET.match(x):
            break
        why = O.why_not(x, name, sym)
        if why:
            no.append((why, x))
        elif (y := O.said(x, name, sym, short)) not in got:
            got.append(y)
    return got, no


def first(lines: list[str], name: str = "") -> str:
    """The one line of those that prove themselves: the first; one that only adds to another ("also makes ...") is never it."""
    return next((x for x in lines if not re.match(r"(?:\S+ ){1,9}?(?:(?:is|are) )?also\b", x) and not x.rstrip(".").endswith(" as well")), "")


@lru_cache(maxsize=4096)
def proved(text: str | None, name: str, sym: str = "", short: str = "") -> tuple[str, ...]:
    """Every sentence of a text that may be printed as what the company does, its line (`first`) at the head; () where no line stands by itself.
    The one gate of every deck, guide, workbook, comparison and company page: what does not pass is not repaired, the next source is read."""
    got = read(text, name, sym, short)[0]
    one = first(got, name)
    return (one, *(x for x in got if x != one)) if one else ()


def own(text: str | None, region: str, name: str, sym: str = "", short: str = "") -> tuple[str, ...]:
    """`proved` of a company's stored description, without the sentences an encyclopedia wrote (theme_base.quotable): a page prints those only
    under that entry's address."""
    from .intel import theme_base
    return proved(theme_base.quotable(text, region), name, sym, short) if text and name else ()


def fits(x: str, name: str, sym: str = "") -> bool:
    """Whether a sentence cut to its whole clauses for a small place still proves itself."""
    from . import one_sentence as O
    return bool(x) and not O.why_not(x if x.endswith((".", "!")) else x + ".", name, sym)


# an industry list's words that name no trade by themselves
_LOOSE = re.compile(r"^(?:other|others|miscellaneous)\b|^(?:diversified|services|commercial services.*)$", re.I)
_NAMELESS = ("other", "others", "miscellaneous", "nec", "services", "commercial services")
_NO_PART = re.compile(r"\d|^(?:[Oo]thers?|[Uu]n-?allocated|[Ee]liminations?|[Ii]nter-?[Ss]egment|[Cc]orporate|[Aa]ll [Oo]ther)\b|\b[Oo]thers?$|^[A-Z&/ .-]{1,8}$")          # (bare letters say nothing to a reader)


# the sentence `from_fields` makes, for a check that reads the companies' own words
OURS = re.compile(r"^(?:By industry, .+ is classed under .+|Of the businesses .+ reports, the largest is .+)\.$")


def from_fields(short: str, industry: list[str] | None = None, parts: list[str] | None = None, region: str = "") -> str:
    """The plain sentence for a company none of whose words prove themselves, from our own fields: the industry it is classed under (the exchange's own name
    of it, or the SEC's in plain words), and the largest businesses it reports, `parts` largest first (their shares stand beside them on the page of its
    segments). With neither "": a deck doesn't say what we lack, and Admin lists the company (engine_watch.line_said)."""
    from . import stock_pages
    path = [" ".join(str(x).split()) for x in industry or [] if str(x or "").strip()]
    path = [stock_pages.plain_industry(x) if region == "US" else x for x in path if not re.search(r"\d", x)]
    leaf = next((x for x in reversed(path) if not _LOOSE.match(x)), next((x for x in reversed(path) if x.lower() not in _NAMELESS), ""))          # ("Diversified", where that is all its exchange says)
    biggest = []
    for p in list(parts or [])[:2]:
        p = " ".join(re.sub(r"\s*\([^)]*\)", "", str(p or "")).split())
        if not p or _NO_PART.search(p):
            break          # the largest has no plain name: nothing is said to be the largest in its place
        biggest.append(p)
    out = f"By industry, {short} is classed under {leaf.rstrip('.')}." if leaf else ""
    if biggest:
        out += (" The" if out else f"Of the businesses {short} reports, the") + (" largest business it reports is " if out else " largest is ") + biggest[0] + (f", then {biggest[1]}." if len(biggest) > 1 else ".")
    return out


def worth(x: str) -> int:
    """How well a sentence says what the company does: ENOUGH or more is a line, less is not."""
    if _NOT_IT.search(x):
        return 0
    n = 3 if _WORK.search(x) else 0
    if _KIND.search(x):
        n += 2 + bool(_TRADE.search(x)) - (2 if _BARE_KIND.search(x) and not _TRADE.search(x) else 0)
    n -= 2 * bool(_STANDING.search(x))
    return min(n, CAP)


def tidy(about: str | None, region: str, name: str = "", sym: str = "", short: str = "") -> str:
    """The line of the company's own description, without its last stop; "" where no sentence of it proves itself. The first that fits two lines
    on a phone, else the first."""
    got = own(about, region, name, sym, short)
    return next((x for x in got if len(x) <= MOST), got[0] if got else "").rstrip(".")


def said(region: str, symbol: str, about: str | None = None, entry: dict | None = None, name: str = "") -> dict | None:
    """{"text", "url"} of the company's line, or None: from `about` (words the page already holds) or its kept description, else from the
    encyclopedia `entry` the page shows (or the kept one of `name`), with its address in `url`."""
    k = (region, symbol)
    hit = _cache.get(k)
    if hit is not None and (hit or not entry):
        return hit or None
    got: dict = {}
    try:
        from . import follow_mail
        from .intel import theme_routes
        name = name or follow_mail.name_of(region, symbol)
        from .theme_engine.narrative.text import short_name
        short = short_name(name)
        text = tidy(about, region, name, symbol, short) or tidy(theme_routes.kept_about(region)(symbol), region, name, symbol, short)
        if text:
            got = {"text": text, "url": None}
        else:
            entry = entry or _kept_entry(name)
            text = next((x for x in proved((entry or {}).get("extract"), name, symbol, short)), "").rstrip(".")
            if text:
                got = {"text": text, "url": entry.get("url")}
    except Exception as e:
        print("what it does:", region, symbol, type(e).__name__, str(e)[:100])
        return None
    _cache.set(k, got, KEEP if got else 900)
    return got or None


def _kept_entry(name: str) -> dict | None:
    """The encyclopedia entry already read for the company's page; never a call to the site."""
    from .intel import routes
    return routes.hub.wiki.company(name, cached=True) if name and routes.hub is not None and getattr(routes.hub, "wiki", None) else None


def line(region: str, symbol: str, about: str | None = None) -> str:
    """The company's line from its own description alone."""
    got = said(region, symbol, about)
    return got["text"] if got and not got["url"] else ""
