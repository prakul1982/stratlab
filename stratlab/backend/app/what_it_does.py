"""One plain line on what a company does, for the top of its page and of its public page (Release 225: a person new to shares met forty figures
before anything said what the company sells). It is always a sentence somebody wrote about the company, never one made here: its own stored
description's, else the encyclopedia entry its page already shows, credited to it. "" when neither says what it does, and never a source read
for it: only what is already kept.

Release 256 (seen on the live site, 31 Dec: 11 of 48 large companies had no line, and Boeing's was "We are organized based on the products and
services we offer"): every sentence held is weighed by what it says (`worth`), and the best one is the line. A sentence on its owners, history,
offices, plans or how its reports are laid out is never one."""
import re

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
# the tail a line does without: where it is based, when it began
_BASED = re.compile(r",?\s+(?:(?:incorporated|founded)(?: on| in)?[^,;]{0,40}?(?:,| and)\s+)*(?:and\s+)?(?:currently\s+)?(?:headquartered|based)\s+in\b[^;]*?"
                    r"(?=,?\s+(?:that|which|known for|speciali[sz]ing|engaged|providing|and\s+(?:is|operates|provides|makes))\b|$)", re.I)
_BEGAN = re.compile(r",?\s+(?:founded\s+(?:in|on|by)|which is ranked|ranked)\b.*$", re.I)
# how the filing will call it: 'Walmart Inc. ("Walmart," the "Company" or "we")', and a heading the profile runs into its sentence
_CALLED = re.compile(r"\s*\((?=[^)]*[\"“”])(?:[^)]*\b(?:company|we|us|our|registrant|firm)\b[^)]*)\)", re.I)
_LABEL = re.compile(r"^(?:business |key |operating |product )?(?:segments?|overview|profile|products?|presence)\b[^.]{0,60}:\s+(?=[A-Z])", re.I)
CAP = 4                     # a sentence that says its work and one that also names its trade: the first of them is the line
_SPLIT = re.compile(r"(?:(?<=[a-z)\]][.!?])|(?<=[A-Z]{2}\.))\s+(?=[A-Z“\"(])|(?<=[a-z]{3}\.)(?=[A-Z][a-z]+\s)")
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


def worth(x: str) -> int:
    """How well a sentence says what the company does: ENOUGH or more is a line, less is not."""
    if _NOT_IT.search(x):
        return 0
    n = 3 if _WORK.search(x) else 0
    if _KIND.search(x):
        n += 2 + bool(_TRADE.search(x)) - (2 if _BARE_KIND.search(x) and not _TRADE.search(x) else 0)
    n -= 2 * bool(_STANDING.search(x))
    return min(n, CAP)


def _short(x: str) -> str:
    x = _BEGAN.sub("", _BASED.sub("", _CALLED.sub("", _LABEL.sub("", x)))).strip(" ,;:-–—.")
    if len(x) > MOST:
        cut = x[:MOST]
        x = cut[:cut.rfind(" ")].rstrip(" ,;:-–—(") + "…"
    return x[:1].upper() + x[1:]


def best(text: str | None) -> tuple[int, str]:
    """(what it is worth, the line) of the best sentence in a text about the company; (0, "") for none. The first of equals."""
    from .intel import theme_base
    if not text or str(text).startswith("From its own filings"):
        return 0, ""
    t = theme_base.without_history(theme_base._HEADING.sub(". ", theme_base._MARKUP.sub(" ", theme_base._GLUED.sub(r"\1 \2 \3", str(text)))))
    top, line = 0, ""
    for x in sentences(t):
        x = theme_base._HISTORY.sub("", x).strip(" ,;:-–—.")
        if len(x) < 20 or theme_base._PRESS.search(x):
            continue
        said = _short(x)                     # weighed as it is shown: a tail left off neither helps nor hurts it
        n = worth(said)
        if n > top:
            top, line = n, said
    return (top, line) if top >= ENOUGH else (0, "")


def tidy(about: str | None, region: str) -> str:
    """The line of the company's own description. "" for one that is only a history, a list of figures or cut short."""
    from .intel import theme_base
    return best(theme_base.quotable(about, region))[1] if about else ""


def said(region: str, symbol: str, about: str | None = None, entry: dict | None = None, name: str = "") -> dict | None:
    """{"text", "url"} of the company's line, or None: from `about` (words the page already holds) or its kept description, else from the
    encyclopedia `entry` the page shows (or the kept one of `name`), with its address in `url`."""
    k = (region, symbol)
    hit = _cache.get(k)
    if hit is not None and (hit or not entry):
        return hit or None
    got: dict = {}
    try:
        text = tidy(about, region) if about else ""
        if not text:
            from .intel import theme_routes
            text = tidy(theme_routes.kept_about(region)(symbol), region)
        if text:
            got = {"text": text, "url": None}
        else:
            entry = entry or _kept_entry(name)
            text = best((entry or {}).get("extract"))[1]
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
