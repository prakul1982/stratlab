"""Headlines from Google News RSS (India, and market-wide) and company facts from Wikipedia."""
import base64
import binascii
import re
import unicodedata
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote
from xml.etree import ElementTree

import httpx

from .net import Source, SourceError


class GoogleNews(Source):
    name = "Google News"

    def __init__(self, transport: httpx.BaseTransport | None = None):
        super().__init__("https://news.google.com", per_minute=30, burst=8, transport=transport)

    def search(self, query: str, region: str = "IN", limit: int = 10) -> list[dict]:
        gl, ceid = ("IN", "IN:en") if region == "IN" else ("US", "US:en")
        xml = self.fetch("/rss/search", {"q": query, "hl": f"en-{gl}", "gl": gl, "ceid": ceid}, ttl=1800, kind="text")
        if "<!DOCTYPE" in xml[:2000].upper() or "<!ENTITY" in xml.upper():
            # a news feed never needs a DTD; refusing one rules out entity-expansion tricks
            raise SourceError(self.name, "Google News sent an unexpected feed.")
        try:
            root = ElementTree.fromstring(xml)   # nosec B314: a feed with a DTD is refused above
        except ElementTree.ParseError:
            raise SourceError(self.name, "Google News sent an unreadable feed.") from None
        out = []
        for item in root.iter("item"):
            title = unescape((item.findtext("title") or "").strip())
            source = unescape((item.findtext("source") or "").strip())
            if source and title.endswith(" - " + source):
                title = title[: -(len(source) + 3)]
            ts = None
            pub = item.findtext("pubDate")
            if pub:
                try:
                    ts = parsedate_to_datetime(pub).isoformat()
                except (TypeError, ValueError):
                    ts = None
            if title:
                out.append({"headline": title, "url": (item.findtext("link") or "").strip(),
                            "source": source or "Google News", "at": ts})
            if len(out) >= limit:
                break
        return out


def publisher_url(url: str | None) -> str | None:
    """The publisher's own address for a Google News redirect (news.google.com/rss/articles/<token>) when the token carries
    it: older tokens are the address itself, base64-encoded, so it is read from data already in hand, with no request. Any
    other address is returned as it is; a token that doesn't carry one is returned as it is too (R30-006)."""
    m = re.match(r"https?://news\.google\.com/(?:rss/)?articles/([A-Za-z0-9_-]+)", url or "")
    if not m:
        return url
    tok = m.group(1)
    try:
        raw = base64.urlsafe_b64decode(tok + "=" * (-len(tok) % 4))
    except (ValueError, binascii.Error):
        return url
    hit = re.search(rb"https?://[\x21-\x7e]+", raw)
    return hit.group(0).decode("ascii") if hit else url


def aggregator_url(url) -> bool:
    """Whether an address is still a news aggregator's redirect (a blank page in a browser), not a story."""
    return bool(re.match(r"https?://news\.google\.com/", str(url or ""), re.I))


# ---------- headlines a page may carry (R7O-005) ----------
# a third party's own trades or picks, worded as advice to whoever reads them: "We're adding to our position in a
# hard-hit stock", "We're buying the dip in a stock…", "What … means for our AI chip stocks", "Which bank stock wins
# the race? Target price", "ICICI Bank prediction for tomorrow"
ADVICE_TITLE = re.compile(
    r"\b(we're|we are|we've|we have|i'm|i am|we)\s+(buying|selling|adding|trimming|starting|initiating|taking|booking|loading|"
    r"doubling|exiting|cutting|dumping|scooping)\b|\bour (position|portfolio|holdings?|stake|club)\b|\bour\b[^.]{0,30}\bstocks?\b"
    r"|\b(buy|sell|accumulate) (the dip|now|these|this|it)\b|\bstocks? to (buy|sell|avoid|accumulate|own)\b|\btop picks?\b"
    r"|\bshould you (buy|sell|hold)\b|\b(buy|sell|hold)\?|\bwhich\b[^?]{0,60}\bwins?\b|\btarget price\b|\bprice target\b"
    r"|\bprediction for (tomorrow|today|next)\b|\bprice prediction\b|\bmultibagger\b|\bbuy or sell\b|\bstock recommendations?\b"
    r"|\btrading (calls?|ideas?|picks?)\b|\bbrokerages? (recommend|suggest)\b"
    # R8O-010: a broker's call with its target ("Buy Tata Consultancy Services; target of Rs 2390: Prabhudas Lilladher"),
    # a question put to the reader ("Should you book profit or invest more?"), upside sold as a bet ("Up to 52% upside …
    # biggest bets for investors"), and a fund putting its own cash to work ("We're putting some of our large cash pile to
    # work in a beaten-down consumer name")
    r"|(^|[:;|]\s*)(buy|sell|accumulate|add|reduce)\b[^.]{0,100}\btarget\b|\btarget (of|at)\s*(rs\.?|₹|\$|inr|usd)"
    r"|\b(maintains?|reiterates?|retains?|upgrades?|downgrades?)\b[^.]{0,40}\b(to |a |an )?['\"]?(buy|sell|accumulate|outperform|underperform|overweight|underweight)\b"
    r"|\bshould you\b|\bbook (some )?profits?\b|\b\d+(\.\d+)?\s?% upside\b|\bupside (of|potential|ahead)\b|\bbiggest bets?\b|\bbets? for investors\b"
    r"|\b(we're|we are|we've|we have|i'm|i am)\s+(putting|deploying|parking|betting|investing)\b|\bputting\b[^.]{0,60}\b(cash|money|capital)\b[^.]{0,40}\bto work\b"
    r"|\b(stocks?|shares?) (that )?(could|can|may) (rally|surge|jump|double|zoom|soar|gain)\b"
    # R8B-012: a question put to the holders ("What should RIL investors do?"), a price move sold as a reason to own it
    # ("What Could Drive Reliance Industries Stock Higher by 15%"), a cheaper way in ("may be a cheaper way to buy Jio
    # Platforms"), brokers' targets in the plural ("Check Goldman Sachs, Morgan Stanley Target Prices") and "What
    # Investors Should Know"
    r"|\bwhat (should|must|can|do)\b[^?.]{0,60}\b(investors?|shareholders?|holders?|traders?|you)\b[^?.]{0,20}\bdo\b"
    r"|\bwhat (could|can|will|might|would|may) (drive|push|take|send|lift|power|fuel)\b[^.]{0,80}\b(higher|up|lower|down|rally|gains?)\b"
    r"|\bcheaper way (to|of) (buy|own|invest|get|play)\w*\b|\btarget prices\b|\bprice targets\b"
    r"|\bwhat (investors?|you|shareholders?|traders?) (should|need to|must|ought to) know\b"
    # R10O-006: an entry point sold as a reason to buy ("correction offers 'attractive entry point'"), a broker's target
    # kept or moved ("stock gains 1.13 percent as target stays high", "target raised to"), "bullish calls", and "Where
    # Could Titan Share Price Potentially Be in the Next 5 Years?"
    r"|\bentry (point|level|zone|price|range)s?\b|\btargets? (stays?|remains?|kept|maintained|unchanged|raised|cut|lowered|hiked|slashed|revised|trimmed|upgraded)\b"
    r"|\b(bullish|bearish|buy|sell|upbeat)\s+(calls?|view|stance|ratings?|outlook on)\b|\b(retain|retains|retained|maintain|maintains|keep|keeps)\s+(a\s+)?(bullish|bearish)\b"
    r"|\bwhere (could|can|will|might|would|may|should)\b[^?.]{0,80}\bbe\s+(in|by|at|after|over|within)\b"
    r"|\b(share|stock) price (potentially|could|may|might|likely to)\b"
    # R12-004: a level to buy at ("Jim Cramer sets a Starbucks buy level", "Nutanix Nears Buy Point"), a call on where a
    # price goes ("Prediction: … Will Triple by 2028", "Here's Where the Stock Could Be Headed Next", "1 Chip Stock Has Far
    # Greater Upside"), a judgement put to the reader ("… Bargain or Warning?", "Smart Move or Costly Gamble?", "Are You
    # Overpaying For…", "What Buying Into Hype Costs You"), someone's own holding ("My Position on Tesla…", "3 stocks we
    # just bought", "Has Already Made Investors Rich") and chart calls ("Price Breakout Below Support Level", "what charts
    # say?", "stocks to watch")
    r"|\bbuy[- ](level|point|zone|signal|range|alert)s?\b|\bprediction(?!s? markets?)s?\b|\bupside\b(?!\s+surprise)"
    r"|\b(could|can|may|might|will|would) be headed\b|\bbargain or\b|\bor (a )?bargain\b|\bsmart (move|buy|bet)\b"
    r"|\bcostly (gamble|mistake)\b|\bwhat (the )?charts? (say|suggest|show|indicate|signal)\b|\bstocks? to watch\b"
    r"|\bwill (triple|double|quadruple|soar|skyrocket|explode|10x)\b|\bmade (its )?(investors|shareholders|holders) rich\b"
    r"|\bmake (you|investors) rich\b|\bmy (position|stake|bet|take|view|stance) on\b|\boverpaying\b|\bunderpaying\b"
    r"|\bbreakouts?\b|\bbuying into (the )?hype\b|\bcosts? you\b|\b(we|i) (just )?(bought|sold|added|trimmed)\b"
    r"|\b(millionaire|retire rich|get rich)\b|\bno[- ]brainer\b|\b(screaming|table-pounding) buy\b"
    # R20-019: a verdict on the stock ("Jim Cramer says this healthcare stock is still a buy", "… is a sell", "a strong buy")
    # and a moment to act ("time to sell", "time to buy"); "sell-off" and "buy-and-hold" are stories, not verdicts
    r"|\bstill an? (strong |clear )?(buy|sell)\b|\b(is|are|remains?|looks?|rated|as) (still )?an? (strong |clear )?(buy|sell)\b(?![- ]?(off|back|side|and|out|in\b))"
    r"|\bstrong (buy|sell)\b|\btime to (buy|sell|exit|get in|get out|load up|take profits?|cash out)\b"
    # R47-007: a newsletter's own call ("We're downgrading this retail stock"), a reason to own it ("Another Reason to
    # Remain Bullish"), a sum invested sold as a bet ("$10,000 Invested in Apple Could Be Worth This Much by 2031") and
    # a panel's views on whether to own it ("… aid the bounce back? Experts' views")
    r"|\b(we're|we are|i'm|i am)\s+(downgrading|upgrading)\b|\breasons? to (remain |stay |be |get |turn )?(bullish|bearish|buy|sell|own|hold)\b"
    r"|\binvested in\b[^.]{0,60}\b(could|would|will|may|might) be worth\b|\bcould be worth this much\b|\bexperts?'? (views?|take)\b"
    # R48-001/008: the same kinds in other words: someone's own buy ("That's Why I'd Buy Nvidia Stock"), a sum invested
    # grown ("How Rs1,000 invested in Reliance in 1977 grew to over Rs 50 lakh"), a question on where a price goes next
    # ("Can the rally extend further?", "What lies ahead for Dalal Street?", "Traders see it going even higher"), experts
    # reading the next move ("Experts decode 5 triggers, key levels for next week") and listicles of reasons
    r"|\b(i'd|i would|i will|i'll|why i)\s+(buy|sell|own|hold|add|avoid|load up)\b|\binvested in\b[^.]{0,60}\b(grew|grows|turned|became|would have|is now)\b"
    r"|\bcan (the|this|its|it)\b[^?]{0,30}\b(rally|rebound|recovery|run|gains?|uptrend|surge|momentum)\b[^?]{0,30}\b(extend|continue|last|sustain|go on)\b"
    r"|\bwhat lies ahead\b|\bexperts? decode\b|\bkey levels\b|\btriggers? (for|to watch)\b|\btop \d+ reasons\b"
    r"|\b(traders?|analysts?|investors?) see (it|them|stocks?|shares?|the market|prices?) (going|heading|rising|falling)\b"
    r"|\bis [^?]{0,60}\bthe real risk\?"
    # R49-001: listicles of reasons in any count ("5 reasons why the stock market is rising today", "Three Reasons Why
    # Markets Are Rising", "Key Reasons Behind IT Rally") and a pick between stocks ("BYD or Tesla: Which Is a Better Stock?")
    r"|\b(\d+|two|three|four|five|six|seven|eight|nine|ten|key|main|big) reasons? (why|behind|for)\b"
    r"|\bwhich (is|one is|looks)( a| the)? (better|best|smarter|cheaper) (stock|buy|bet|investment|pick|share)\b"
    # a screen's list sold as picks ("TCS among 5 stocks showing RSI trending up")
    r"|\b\d+ stocks (showing|with|flashing|giving|signalling|signaling)\b", re.I)
# a website's own name for itself, not a story ("NSE - National Stock Exchange of India Ltd: Live Share/Stock Market
# News & Updates, Quotes- Nseindia.com")
SITE_TITLE = re.compile(r"\b(live share|stock market news & updates|quotes?\s*-\s*\w+\.(com|in))\b|\.(com|in|org|net)\s*$"
                        # a quote page's or live blog's own title (R50-010: "TCS Share Price Today & Chart", "Share Market
                        # Live, Share Market Today: Latest Share Market News … on The Economic Times")
                        r"|\bshare price today\b|\bprice today\s*(&|and)\s*chart\b|\bshare market live\b|\blatest share market news\b"
                        r"|^\s*(nse|bse)\s*-\s*(national|bombay) stock exchange\b|\bofficial (website|site)\b|\bhome\s*page\b", re.I)


def plain_headline(title: str | None) -> bool:
    """A headline a page may show: a story, not a site's name for itself, and not a third party's buying or selling
    worded as advice."""
    # typographic apostrophes as plain ones: "We’re adding to our position…" (R7T-009, CNBC's own curly quote) is the
    # same advice-worded title as "We're adding…"
    t = " ".join(str(title or "").replace("’", "'").replace("‘", "'").replace("ʼ", "'").split())
    return bool(t) and not ADVICE_TITLE.search(t) and not SITE_TITLE.search(t)


_SUFFIX = re.compile(r"\s+(Inc|Corp|Corporation|Co|Company|Ltd|Limited|PLC|Group|Holdings?|SA|AG|NV|SE)\.?$", re.I)
# mkt147 (Admin, 6 Dec: "American International Group" looked up as "American International", whose top hit is a film studio, so AIG had
# "no description found"): the legal form alone, with "Group" and "Holdings" kept, is looked up first
# sec151: and the forms of foreign issuers and partnerships ("Equinor ASA", "Enterprise Products Partners L.P.", "Novo Nordisk A/S")
_LEGAL = re.compile(r"[,.]?\s+(Inc|Incorporated|Corp|Corporation|Co|Company|Ltd|Limited|PLC|SA|S\.A|AG|NV|N\.V|SE|ASA|AS|A/S|AB|Oyj|SpA|S\.p\.A"
                    r"|LP|L\.P|LLC|L\.L\.C|Public)\.?$", re.I)


def legal_stripped(name: str) -> str:
    """desc153 (Vodafone Group Public Ltd Co, Admin 7 Dec): every legal ending taken off in turn ("Public Ltd Co" is three of them)."""
    out = name.strip()
    for _ in range(4):
        got = _LEGAL.sub("", out).strip(" ,")
        if not got or got == out:
            break
        out = got
    return out or name


def names_itself(name: str, article: dict | None) -> bool:
    """desc153 (Bank of Nova Scotia, whose article is "Scotiabank": no word of the title in the name, so no title check could find it): an
    article whose first sentence names the company in full ("The Bank of Nova Scotia, operating as Scotiabank, is a Canadian ... bank") and
    speaks of a company is its own."""
    if not article or not article.get("extract"):
        return False
    first = re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(unescape(str(article["extract"])).split()), maxsplit=1)[0]
    full = _whole(legal_stripped(name))
    if len(_words(full)) < 2:          # one word ("Fortis") names many things: a title check decides those
        return False
    # the name opens the sentence (an article of a subsidiary names its parent later: "Tata Steel Europe ... is a subsidiary of Tata Steel")
    legal = r"(?:\W+(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|sa|ag|nv|se|asa|ab|llc|lp|group|holdings?))*"
    pat = (r"^\W*(?:the\W+)?" + r"\W+".join(re.escape(w) for w in _words(full)) + legal
           + r"[.\s]*(?:[,(]|\b(?:is|was|operating|also|trading|commonly|formerly)\b)")
    return bool(re.match(pat, _flat(_whole(first)))) and company_text(f"{article.get('description') or ''} {article['extract']}")
# words a company's name carries that its article's title often leaves out ("Honeywell International" is the article "Honeywell")
_DESCRIPTORS = {"international", "global", "worldwide", "industries", "industrial", "technologies", "technology", "enterprises", "brands", "incorporated",
                "partners"}          # sec151: "Enterprise Products Partners" is the article "Enterprise Products"


class Wikipedia(Source):
    name = "Wikipedia"

    def __init__(self, transport: httpx.BaseTransport | None = None):
        super().__init__("https://en.wikipedia.org", per_minute=60, burst=10, transport=transport)

    def _summary(self, title: str, cached: bool = False) -> dict | None:
        path = f"/api/rest_v1/page/summary/{quote(title.replace(' ', '_'))}"
        try:
            d = self.peek(path, ttl=7 * 86400) if cached else self.fetch(path, ttl=7 * 86400)
        except SourceError:
            return None
        if not d or not d.get("extract") or d.get("type") == "disambiguation":
            return None
        url = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or \
            f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
        return {"title": d.get("title"), "description": d.get("description"), "extract": d["extract"], "url": url}

    def company(self, name: str, cached: bool = False) -> dict | None:
        """The company's own article, or None. A search's top hit (or a page under the name) that isn't about this
        company (another of the group's companies, a person, a place) is never shown as its description. `cached`: only
        what the company page already read (the deck's cover, DD-053), never a call to the site. Lane n2 (the outside review of the live R33
        decks: the company pages of Ichor Holdings and TOYO Co still showed the Greek myth's "Ichor" and the tyre maker's "Toyo Tires"): an
        article is the company's only when it passes the check the themes use (fits_company: no distinctive title word the name lacks, a text
        about a company), for every caller (the company page, the deck's cover, the deep dive, the themes); an answer kept from before is
        checked again as it is read, so a wrong one stored earlier is never shown again."""
        if not name:
            return None
        # mkt147: the name with only its legal form taken off ("American International Group") is looked up first, then the shorter one
        # without "Group" or "Holdings" too, as before
        legal = legal_stripped(name)
        clean = _SUFFIX.sub("", name.strip()) or name
        # sec151 (Fortis Inc.: "Fortis" is a page of many meanings, the company's article is "Fortis Inc."): the full name is tried last
        for term in dict.fromkeys((legal, clean, name.strip())):
            got = self._lookup(name, term, cached)
            if got:
                return got
        return None

    def _lookup(self, name: str, clean: str, cached: bool) -> dict | None:
        def own(r, title):
            return bool(r) and is_about(clean, r.get("title") or title) and fits_company(name, {**r, "title": r.get("title") or title})
        try:
            q = {"action": "query", "list": "search", "srsearch": f"{clean} company", "srlimit": 1, "format": "json"}
            s = self.peek("/w/api.php", q, ttl=7 * 86400) if cached else self.fetch("/w/api.php", q, ttl=7 * 86400)
            hit = ((s or {}).get("query") or {}).get("search") or []
            if hit:
                r = self._summary(hit[0]["title"], cached) if is_about(clean, hit[0].get("title") or "") or len(_words(clean)) >= 2 else None
                if own(r, hit[0]["title"]) or names_itself(name, r):       # desc153: or its first sentence names the company in full
                    return r
        except SourceError:
            pass
        r = self._summary(clean, cached)
        return r if own(r, clean) or names_itself(name, r) else None          # ("International Business Machines" leads to the article "IBM")


# words that name no company on their own: a match on these alone could be any company of a group or a country
_GENERIC = {"the", "of", "and", "&", "india", "indian", "limited", "ltd", "company", "co", "corporation", "corp", "inc",
            "group", "holdings", "holding", "plc", "sa", "ag", "nv", "se"}
# group names many listed companies share ("Tata Steel" and "Tata Consultancy Services")
_GROUPS = {"tata", "adani", "bajaj", "birla", "mahindra", "hindustan", "bharat", "state", "national", "jsw", "hdfc",
           "icici", "kotak", "godrej", "jindal", "aditya", "bank", "power", "steel", "oil", "coal"}


def _words(text: str) -> list[str]:
    """Its words, small letters, an accent taken off (ov r1: "Nestle India" of the lists is the article "Nestlé India", and was not found)."""
    return re.findall(r"[a-z0-9]+", _flat(text))


def _whole(text: str) -> str:
    """A name as one that has no apostrophe is written: "McDonald's" is the lists' "McDonalds"."""
    return re.sub(r"[\'\u2019]", "", unescape(text))


def _flat(text: str) -> str:
    t = unicodedata.normalize("NFKD", unescape(text))
    return "".join(c for c in t if not unicodedata.combining(c)).lower().replace("&", " and ")


def is_about(name: str, title: str) -> bool:
    """Whether an article or headline titled `title` names the company `name`: every distinctive word of the name in
    it ("Tata Consultancy Services" for "Tata Consultancy Services Limited"), not just a group's or country's name."""
    want = [w for w in _words(_SUFFIX.sub("", name.strip()) or name) if w not in _GENERIC]
    if not want:
        return False
    have = {*_words(title), *_words(_whole(title))}
    if all(w in have for w in want) or len(want) > 1 and "".join(want) == "".join(w for w in _words(title) if w not in _GENERIC):          # ("Exxon Mobil", "ExxonMobil")
        return True
    # mkt147: a title that leaves out only descriptor words ("Honeywell" for "Honeywell International"), keeping every other distinctive
    # word and never only a group's name ("Tata" for "Tata Steel" stays no)
    core = [w for w in want if w not in _DESCRIPTORS]
    return bool(core) and core != want and all(w in have for w in core) and not all(w in _GROUPS for w in core)


# words a text about a company has: what it is (a company, a maker, a bank) or does (provides, makes, sells)
_COMPANY_TEXT = re.compile(
    r"\b(?:compan(?:y|ies)|corporation|conglomerate|manufactur\w+|makers?|makes|suppl(?:y|ies|iers?)|provide[sr]?|providers|produc(?:es|ers?)|"
    r"develop(?:s|ers?)|design(?:s|ers?)|operat(?:es|ors?)|sells|offers|banks?|insurers?|firm|business|enterprise|subsidiary|retailers?|"
    r"distribut(?:es|ors?)|utility|airline|brand|trust|fund|exchange|foundry|lender|broker|start-?up|multinational|headquartered|founded|"
    r"incorporated|listed|holding|venture|engaged)\b", re.I)


def company_text(text) -> bool:
    """Whether a text speaks of a company at all (what it is or does), not of a myth, a place or a word."""
    return bool(_COMPANY_TEXT.search(str(text or "")))


def fits_company(name: str, article: dict | None) -> bool:
    """Whether an encyclopedia article found for the company `name` is its own, for a use that places the company by the article's words
    (themes; live: Ichor Holdings held the Greek myth's "Ichor", TOYO Co the tyre maker's "Toyo Tires"): its title has no distinctive word
    the company's name lacks, and its text speaks of a company."""
    if not article or not article.get("extract"):
        return False
    # ov r1: "A shell corporation is ..." is the page of a kind of thing, not of a company (Shell plc)
    if re.match(rf"\s*An?\s+{re.escape(re.sub(r'[(].*', '', str(article.get('title') or '')).strip() or '-')}\b", str(article["extract"]), re.I):
        return False
    # r571e (R57: "McDonalds" as the index writes it, the article "McDonald's": its "s" was a word the name lacked, so McDonald's was left
    # with "no description found in any source"): an apostrophe joins the words on both sides
    flat = lambda t: re.sub(r"[\'\u2019]", "", unescape(str(t or "")))      # noqa: E731
    have = set(_words(flat(name)))
    title = re.sub(r"\([^)]*\)", " ", flat(article.get("title")))
    joined = "".join(w for w in _words(flat(name)) if w not in _GENERIC)
    if any(w not in _GENERIC and w not in have and w != joined for w in _words(title)):
        return False
    return company_text(f"{article.get('description') or ''} {article['extract']}")


def mentions(name: str, symbol: str, headline: str) -> bool:
    """Whether a headline is about the company: its full name, its symbol as a word ("TCS shares..."), or the name's
    first word where that word is its own ("Infosys", "Reliance"), never a group's shared name alone ("Tata")."""
    if is_about(name, headline):
        return True
    words = _words(headline)
    sym = (symbol or "").lower()
    if len(sym) >= 3 and sym.isalpha() and sym in words and re.search(rf"\b{re.escape(symbol.upper())}\b", headline):
        return True
    own = [w for w in _words(_SUFFIX.sub("", name.strip()) or name) if w not in _GENERIC]
    return bool(own) and len(own[0]) >= 4 and own[0] not in _GROUPS and own[0] in words


def company_headline(name: str, symbol: str, headline: str | None) -> bool:
    """A headline a company's page may list: a plain story (plain_headline) that names the company in the headline
    itself, not only in its summary (R12-004: "Are You Overpaying For Microsoft Stock Versus Its Rivals?" on Apple's page,
    Apple being one of the rivals its summary named). One rule for every company's news, India's and the US's."""
    return bool(headline) and plain_headline(headline) and mentions(name, symbol, str(headline))
