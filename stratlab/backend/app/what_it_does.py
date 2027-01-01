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
                   r"transmission|(?:purchases|buys|acquires) (?:the )?(?:rights|royalt|interests in royalt)|is into|involved in|deals in|trades in|principal activit|owns and operates|leader in|platforms? for|active in)", re.I)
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
        if out and (_ABBREV.search(out[-1]) or re.fullmatch(r"[A-Z]\w+!", out[-1])):          # ("Yum! Brands, Inc. is ...")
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
_ONE_MARKET = re.compile(r"(?:For|In|Within|Across) (?!addition\b|terms\b|collaboration\b|partnership\b|association\b|line\b|order\b|more\b|over\b|many\b|general\b|total\b|particular\b|fiscal\b|all\b|the (?:year|quarter|past|last)\b|(?:each|all|both|any) of\b|(?:January|February|March|April|May|June|July|August|September|October|November|December)\b)"
                         r"(?:the )?[A-Za-z][A-Za-z &-]{2,40}, (?:we|our|it|the [Cc]ompany)\b")


def read(text: str | None, name: str, sym: str = "", short: str = "") -> tuple[list[str], list[tuple[str, str]]]:
    """(the sentences of a text that prove themselves, by the company's name, in their order; the rest, each with why not)."""
    from . import one_sentence as O
    got, no, quotes = [], [], []
    for x in pieces(text):
        if _ONE_MARKET.match(x):
            break
        why = O.why_not(x, name, sym)
        if why:
            no.append((why, x))
        elif (y := O.said(x, name, sym, short)) not in (*got, *quotes):
            (quotes if O.QUOTED.match(y) else got).append(y)
    return got + quotes, no          # a filing's "We ..." as a quote only after what can be said of the company by name


def first(lines: list[str], name: str = "") -> str:
    """The one line of those that prove themselves: the first; one that only adds to another ("also makes ...") is never it, and one that names no
    more than its trade gives way to one that names what it makes."""
    can = [x for x in lines if not re.match(r"(?:\S+ ){1,9}?(?:(?:is|are) )?also\b", x) and not x.rstrip(".").endswith(" as well")]
    if can and _SEATED.search(can[0]):          # ("nCino is a global financial technology company headquartered in Wilmington"; next: "It offers its cloud-based banking software ...")
        return next((x for x in can[1:] if _WORKS.search(x)), can[0])
    if can and (_TRADE_ONLY.search(can[0]) or _HOLDS.search(can[0])):
        return next((x for x in can[1:] if (_GIVES if _HOLDS.search(can[0]) else _MADE).search(x)), can[0])
    return can[0] if can else ""


# a line that names only its trade ("X is in the business of specialty chemicals."), where a later one says what it makes
_TRADE_ONLY = re.compile(r"\bis (?:engaged )?in (?:the )?(?:business of |field of )?(?:[\w&-]+ ){0,3}[\w&-]+(?: business| industry)?\.$")
# a bank's opening ("X is a bank holding company headquartered in Floyd, Virginia."), where a later one says what it offers
_HOLDS = re.compile(r"\bis an? (?:registered )?(?:\w+ )?(?:bank|financial|savings)(?: and [\w ]{3,20})? holding company(?:,? (?:headquartered|based) in\b[^.]*)?\.$")
_GIVES = re.compile(r"^(?:\S+ ){1,7}?(?:primarily |mainly )?(?:offers|provides)\b")
_SEATED = re.compile(r"\bis an? (?:[\w-]+ ){1,5}(?:company|corporation),? (?:headquartered|based) in\b[^.]*\.$")
_WORKS = re.compile(r"^(?:\S+ ){1,7}?(?:primarily |mainly |principally )?(?:offers|provides|makes|manufactures|sells|designs|develops|operates|produces|markets)\b")
_MADE = re.compile(r"^(?:\S+ ){1,7}?(?:primarily |mainly |principally )?(?:manufactures|makes|produces|sells)\b(?=.*\s[A-Z])")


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
OURS = re.compile(r"^(?:By industry, .+ is classed under .+|Its largest business by revenue is .+)\.$")
# an official class whose name says nothing to a reader ("Computer programming, data processing, etc.", "Miscellaneous amusement and recreation", "Catalog and
# mail-order houses"): no line is better
_SAYS_NOTHING = re.compile(r"\betc\b|\bmisc|elsewhere classified|\bn\.?e\.?c\b\.?|\bhouses\b|^(?:retail stores|business services|finance services|(?:non-?)?durable goods|(?:all )?other\b.*|.*\b(?:others|unclassified|blank checks?)\b.*)$", re.I)


def from_fields(short: str, industry: list[str] | None = None, parts: list[str] | None = None, region: str = "") -> str:
    """The plain sentence for a company none of whose words prove themselves, from our own fields: the largest businesses it reports, `parts` largest
    first by revenue (their shares stand beside them on the page of its segments); only without them the industry it is classed under (the exchange's own
    name of it, or the SEC's in plain words, where that name says something). With neither "": a deck doesn't say what we lack, and Admin lists the
    company (engine_watch.line_said)."""
    from . import stock_pages
    biggest = []
    for p in list(parts or [])[:2]:
        p = " ".join(re.sub(r"\s*\([^)]*\)", "", str(p or "")).split())
        if not p or _NO_PART.search(p):
            break          # the largest has no plain name: nothing is said to be the largest in its place
        biggest.append(p)
    if biggest:
        return f"Its largest business by revenue is {biggest[0]}" + (f", then {biggest[1]}." if len(biggest) > 1 else ".")
    path = [" ".join(str(x).split()) for x in industry or [] if str(x or "").strip()]
    path = [stock_pages.plain_industry(x) if region == "US" else x for x in path if not re.search(r"\d", x)]
    leaf = next((x for x in reversed(path) if not _LOOSE.match(x)), next((x for x in reversed(path) if x.lower() not in _NAMELESS), ""))          # ("Diversified", where that is all its exchange says)
    return f"By industry, {short} is classed under {leaf.rstrip('.')}." if leaf and not (region == "US" and _SAYS_NOTHING.search(leaf)) else ""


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
    return _unstopped(_shortest(got))


def _unstopped(x: str) -> str:
    """A line without its last stop, a quote's too: its page puts one after it."""
    return x[:-2] + "”" if x.endswith(".”") else x.rstrip(".")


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
        if theme_routes.of_former_business(region, symbol):          # Release 265: no source here has its new work yet
            _cache.set(k, got, 900)
            return None
        name = name or follow_mail.name_of(region, symbol)
        from .theme_engine.narrative.text import short_name
        short = short_name(name)
        text = tidy(about, region, name, symbol, short) or tidy(theme_routes.kept_about(region)(symbol), region, name, symbol, short)
        if text:
            got = {"text": text, "url": None}
        else:
            from . import company_entries
            for e in (entry, company_entries.kept(region, symbol), _kept_entry(name)):          # the one its page shows, else the kept one
                if got := of_entry(e, name, symbol, short) or {}:
                    got["text"] = _unstopped(got["text"])
                    break
    except Exception as e:
        print("what it does:", region, symbol, type(e).__name__, str(e)[:100])
        return None
    _cache.set(k, got, KEEP if got else 900)
    return got or None


_FORMS = {"inc": "us", "incorporated": "us", "corp": "us", "corporation": "us", "llc": "us", "plc": "ltd", "ltd": "ltd", "limited": "ltd", "nv": "nv", "sa": "sa", "ag": "ag", "se": "se", "spa": "spa",
          "asa": "asa", "ab": "ab"}          # a legal ending, and whose law it is ("Company" alone says nothing)


def _form(name: str) -> str:
    last = re.sub(r"(?<=\b\w)\.", "", str(name or "").lower()).replace(",", " ").split()[-1:]
    return _FORMS.get(last[0].strip(".")) or "" if last else ""


def another_company(entry: dict, name: str) -> bool:
    """ov r1 (the 500 largest read as one list: Domino's Pizza Inc was "a United Kingdom-based master franchise", Pfizer Ltd of Mumbai "an American multinational", Siemens Ltd
    its German parent): an entry that opens on a company of another legal ending, or that never says India where the name does, is of the parent or a namesake."""
    x = str(entry.get("extract") or "")
    m = re.match(r"(.{2,90}?)(?:,? (?:is|was|are)\b|, (?!Inc|Ltd|Limited|LLC)|,? \()", x)
    ours, theirs = _form(re.sub(r"\bpublic (?:ltd|limited) co(?:mpany)?\b\.?", "plc", str(name or ""), flags=re.I)), _form(m.group(1)) if m else ""
    if ours and theirs and ours != theirs and not (m and m.group(1).lower().endswith("corporation") and "corporation" in str(name).lower()):
        return True
    return bool(re.search(r"\bindia\b", str(name or ""), re.I)) and not re.search(r"\bIndian?\b", f"{entry.get('title') or ''} {entry.get('description') or ''} {x}")


def of_entry(entry: dict | None, name: str, sym: str = "", short: str = "") -> dict | None:
    """{"text", "url"}: the first sentence of a company's encyclopedia entry that proves itself, with the address it is credited to; else None."""
    e = entry if isinstance(entry, dict) and entry.get("url") and not another_company(entry, name) else {}
    full = _entry_text(e, name)
    text = _lead(full, name, sym, short) or _shortest(proved(full, name, sym, short)) or _without(full, name, sym, short) or _lead(full, name, sym, short, tech=True)
    if _INVESTOR.search(text):          # (what its owners' kind of firm is, not what it does: the sentence that says that, or none)
        text = next((x for x in proved(full.partition(". ")[2], name, sym, short) if not _INVESTOR.search(x)), "")
    return {"text": text, "url": e["url"]} if text else None


# ov r43 (Royalty Pharma's "is a private equity investor firm" as what a listed buyer of drug royalties does; the entry goes on "It purchases the rights to
# royalties on future drug sales"): an opening that names a kind of investor and nothing it invests in
_INVESTOR = re.compile(r"\bis an? (?:[\w-]+ ){0,3}(?:private equity|venture capital|investor|investment)(?: investor| investment)? (?:firm|company|group)\.$")

# what an encyclopedia's opening adds to what the company is: its seat, its owner, its founders, its rank. Where the opening doesn't stand whole it stands without them
_ADDS = [re.compile(x) for x in (
    r";.*$",
    r",? (?:which is |that is |and is |and )?(?:headquartered|based|located) (?:in|at|outside)\b.*?(?=, (?:that|which|with (?!(?:[\w.]+ ){0,6}(?:headquarters|offices)))|$)",
    r",? (?:with|and) (?:(?:its|their|corporate|operational|global|[A-Z]\.[A-Z]\.) )*(?:headquarters|principal office)\b.*$",
    r",? (?:and |which |that )?(?:is |are )?(?:an? |the )?(?:part|subsidiary|division|member|unit|arm|constituent) of\b.*$",
    r",? (?:and |which is |that is )?(?:owned|promoted|controlled) by\b.*$", r",? (?:and )?under the (?:ownership|administrative|\w+ Group)\b.*$",
    r",? (?:which was |that was |and )?(?:co-?)?founded\b.*$", r",? (?:and|that is|which is|and is|and one of) (?:is )?(?:one of|among|India['’]s|the|a component)\b.*$")]


_FIG = r"(?:\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozens?|hundreds?|thousands?|millions?|billions?)\b)"
# what is left out of an entry's first sentences when none of them stands as it is: asides that say nothing of the work, or hold a figure a page would have to check. What
# is left still has to prove itself, and it says less than the sentence did, never more (a bank that is the largest in Chile is a bank in Chile)
_LESS: list[tuple[re.Pattern, object]] = [(re.compile(a), b) for a, b in (
    (r",? (?:(?:which|that) (?:is|was) |and )?(?:headquartered|based|domiciled|incorporated|organi[sz]ed) (?:in|at) [^;]*?(?=,? (?:that|which) (?!is\b|was\b)\w+s\b|, with (?!(?:[\w.]+ ){0,6}(?:headquarters|offices?)\b)|$)", ""),
    (r",? (?:and |(?:which|that) is )?(?:dual[- ])?listed (?:on|in)\b.*$", ""), (r",? (?:and |(?:which|that) is )?regulated by\b.*$", ""),
    (r",? (?:(?:that|which) was |and (?:was )?)?(?:created|established|formed|incorporated|set up|spun off) (?:in|on|by|as|from|when|after|through|[A-Z\d]).*$", ""), (r",? Fortune (?:Global )?500(?= )", ""),
    (r"\b(?:central )?public sector (?:undertaking|enterprise)(?: \(\w+\))?", "government-owned company"), (r"\bis an? [^,;]* which is (?=the largest )", "is "),
    (r",? and as well as\b.*$", ""), (r", with an? (?:\w+ ){0,3}office\b.*$", ""), (rf",? (?:and |as well as )?(?:with|serving) [^;]*{_FIG}[^;]*$", ""),
    (rf",? (?:and |or )?(?:in|for|to|across|through|throughout|with|over) (?:(?! (?:in|for|to|across|through|throughout|with|over) )[^;])*{_FIG}[^;]*$", ""),
    (rf",? (?:that|which) [^;]*{_FIG}[^;]*$", ""), (r",? (?:including|such as)\b.*$", ""),
    (r"(?<!one of )(?<!among )\b(?:the|(?:the )?(?:world|India|country)['’]s) (?:(?:second|third|fourth|fifth)[- ])?(?:largest|biggest|leading|oldest)(?: and (?:primary|oldest|largest|leading))? (?=(\w+))",
     lambda m: ("an " if re.match(r"(?!(?:uni|us|ut|ur(?!b)|eu|one\b|once\b)|U\.?S\b)[aeiou]|hour|heir|honest", m.group(1), re.I) else "a ")))]


# and always without what a rank was measured by, what share it has of its trade and who owns it
_NEVER = re.compile(r",? (?:(?:by|based on|in terms of) (?:net |total |market )*(?:sales|revenue|loans|deposits|assets|volume|production|daily|capitali[sz]ation)\b|responsible for\b"
                    r"|(?:and |(?:which|that) is )?(?:partially|partly|majority|wholly)[- ](?:operated|owned)\b).*$| in the country$")


def _cut(what: re.Pattern, x: str, by="", count: int = 0) -> str:
    """`x` without what `what` matches. A comma that closed the aside goes with it before "that" ("is an American company based in Lynchburg, Virginia, that supplies
    nuclear components" is "is an American company that supplies")."""
    return re.sub("\0, (?=that\\b)", " ", what.sub(lambda m: (by(m) if callable(by) else by) + "\0", x, count=count)).replace("\0", "")


def _entry_text(e: dict, name: str) -> str:
    """An entry's text as the gate reads it: an aside between dashes or before a stray space is one between commas, and a company the entry's title names by the
    letters it goes by (GE Aerospace, "General Electric Company is an American aircraft engine supplier") is called so."""
    from . import one_sentence as O
    t = re.sub(r" [–—-] ([^–—]{3,60}) [–—-] (?=is\b)", r", \1, ", re.sub(r"\s+,", ",", str(e.get("extract") or "")))
    title = re.sub(r"\s*\(.*\)$", "", str(e.get("title") or ""))
    m = O._RUN_OF_CAPS.match(t)
    if m and O.words_of(title) == O.words_of(name) and not O.is_name(m.group(0), name) and "".join(w[0] for w in O.words_of(m.group(0))).upper() == title.split()[0] != "":
        t = title + t[m.end():]
    return t


def _without(text: str, name: str, sym: str, short: str) -> str:
    """The first of an entry's opening sentences that proves itself without one of the asides in `_LESS`, else without all of them; "" for none."""
    for x in pieces(text)[:3]:
        x = _NEVER.sub("", x.rstrip("."))
        steps, y = [x], x
        for cut, by in _LESS:
            steps.append(_cut(cut, x, by, 1))
            y = _cut(cut, y, by, 1)
            steps.append(y)
        for s in dict.fromkeys(steps):
            if got := proved(s.rstrip(".") + ".", name, sym, short):
                return got[0]
    return ""


def short_of_seat(text: str, name: str, sym: str = "") -> str:
    """An encyclopedia's line for a small card: without its seat, where what is left proves itself; else as it is."""
    for cut in _ADDS[1:3]:
        t = _cut(cut, text.rstrip(".")) + "."
        if t != text and fits(t, name, sym):
            return t
    return text


def _lead(text: str | None, name: str, sym: str, short: str, tech: bool = False) -> str:
    """An encyclopedia's opening sentence: whole where it proves itself, else without what it adds (`_ADDS`), where what is left does; "" else. "A multinational
    technology company" is all it says of Oracle, HCL and Alphabet: thin, true, and better than nothing for them (`tech`: read as a trade)."""
    x = next(iter(pieces(text)), "")
    if tech:
        x = re.sub(r"\bmultinational technology (?=(?:company|corporation|conglomerate)\b)", "multinational software technology ", x)
    for cut in (None, *_ADDS):
        if cut is not None:
            y = _cut(cut, x.rstrip(".")) + "."
            if y == x:
                continue
            x = y
        if got := proved(x, name, sym, short):
            return got[0].replace(" software technology ", " technology ") if tech else got[0]
    return ""


def _shortest(got) -> str:
    """The first line, or the first after it that fits two lines on a phone and stands without it."""
    return next((x for i, x in enumerate(got) if len(x) <= MOST and (not i or first([x]))), got[0] if got else "")


class Words(dict):
    """The companies' stored descriptions a theme's documents are made from, {symbol: text}, and beside them `entries`, {symbol: {"text", "url"}}: the
    encyclopedia's sentence of those whose own words give no line, printed only with its address."""
    entries: dict = {}


def with_entries(about: dict, region: str, names: dict[str, str]) -> Words:
    """`about` with the kept entries' lines of the companies in `names` ({symbol: name}) that have none of their own. Never raises."""
    out = Words(about)
    try:
        from . import company_entries
        need = [s for s, n in names.items() if not own(about.get(s), region, n, s)]
        got = {s: of_entry(e, names[s], s, _short(names[s])) for s, e in (company_entries.kept_many(region, need) if need else {}).items()}
        out.entries = {s: e for s, e in got.items() if e}
    except Exception as e:
        print("what it does: entries not read:", region, type(e).__name__, str(e)[:100])
    return out


def credit_words(names: list[str]) -> str:
    """Whose lines on a page are the encyclopedia's, and its licence: one sentence under the picture that prints them."""
    who = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""
    return "" if not who else f"The line on {who} is from Wikipedia, CC BY-SA." if len(names) == 1 else f"The lines on {who} are from Wikipedia, CC BY-SA."


def _short(name: str) -> str:
    from .theme_engine.narrative.text import short_name
    return short_name(name)


def _kept_entry(name: str) -> dict | None:
    """The encyclopedia entry already read for the company's page; never a call to the site."""
    from .intel import routes
    return routes.hub.wiki.company(name, cached=True) if name and routes.hub is not None and getattr(routes.hub, "wiki", None) else None


def line(region: str, symbol: str, about: str | None = None) -> str:
    """The company's line from its own description alone."""
    got = said(region, symbol, about)
    return got["text"] if got and not got["url"] else ""
