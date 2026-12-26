"""What users see about where data comes from: plain labels, never the provider names.

StratLab's data partners are fine with being used but not named publicly, so every message and research
payload that leaves the API goes through here. Admin-only pages and logs keep the real names."""
import re

from . import news_links

# research "sources" rows and chart sources: provider name -> what the page shows
LABELS = {
    "Kite": "Live prices", "Yahoo Finance": "Market data", "Screener.in": "Fundamentals", "Finnhub": "Company data",
    "Google News": "News", "Wikipedia": "Company profile", "Research": "Research",
}
# outside links to provider sites are dropped; the encyclopedia link stays (its licence asks for the link), under a
# plain label
HIDDEN_LINKS = ("yahoo.", "screener.in", "finnhub.", "zerodha.", "kite.")

# Release 236 (a filing's headline "Google Cloud and Gemini" read "the reading service" on a public page): the page readers' names are ordinary
# words in companies' and publishers' own text, so they are replaced only where one of our messages says what the reader answered
_READER_SAYS = (r"(?=\s*(?::|\(|\d{3}\b|API\b|key\b|quota\b|(?:is|was|are) (?:busy|down|off|not|over|out)\b|(?:has|had) no\b|"
                r"(?:didn't|couldn't|can't|cannot|refused|returned|answered|failed|timed|gave|sent|stopped)\b))")
# a provider's word inside another name is that name's ("Gemini Edibles", "Yahoo Japan", "Zerodha Nifty LargeMidcap 250"): it stays
_IN_A_NAME = r"(?! (?!Connect\b|Finance\b|News\b|OCR\b|API\b|Kite\b|HTTP\b|JSON\b|Research\b)[A-Z][A-Za-z&]+)"

_WORDS = [
    (r"Kite Connect", "the live feed"), (r"Zerodha(?:'s)? Kite", "the live feed"), (rf"\bZerodha\b{_IN_A_NAME}", "the broker"),
    (rf"\bKite(?:'s)?\b{_IN_A_NAME}", "the live feed"), (r"Yahoo Finance", "the market data source"), (rf"\bYahoo\b{_IN_A_NAME}", "the market data source"),
    (r"Screener\.in", "the fundamentals source"), (rf"\bScreener\b{_IN_A_NAME}", "the fundamentals source"),
    (r"finnhub\.io", "the provider"), (r"\bFinnhub\b", "the company data source"),
    (r"Google News", "the news source"), (rf"\b(?:Mistral|Gemini)(?: OCR)?\b{_READER_SAYS}", "the reading service"), (r"SEC EDGAR", "The SEC"), (r"\bEDGAR\b", "the SEC's filing system"),
]
_RX = [(re.compile(p), r) for p, r in _WORDS]
_SERVER_KEY = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_(?:KEY|TOKEN|SECRET)(?:_ID)?\b")      # a server setting's name in a message
# news "publishers" that are really the data providers' own news pages
_PROVIDER_PUBLISHER = re.compile(r"\b(yahoo|finnhub|screener|zerodha|kite|google news)\b", re.I)


def for_the_owner(path: str) -> bool:
    """Whether an address answers the people who run the site and not a customer: Admin, and what the payment provider calls. Its messages name the
    server setting that is missing, which is theirs to fix."""
    return path.startswith("/admin/") or path in ("/admin", "/billing/webhook")


def public_text(s, owner: bool = False):
    """One of OUR messages with provider names replaced by plain words. Non-strings pass through. Never for text someone else wrote
    (a filing's subject, a headline, a company's or an industry's name): that is shown as written."""
    if not isinstance(s, str):
        return s
    if not owner and _SERVER_KEY.search(s):               # Release 236: how the server is set up is never a customer's to fix: said as what it means for them
        said = [x for x in re.split(r"(?<=[.!?])\s+", s) if not _SERVER_KEY.search(x)]
        s = " ".join(["This part isn't available right now."] + said)
    for rx, r in _RX:
        s = rx.sub(r, s)
    return s


def public_research(obj):
    """Research payloads: relabel sources, drop links to provider sites, reword source errors. Recursive."""
    if isinstance(obj, list):
        return [public_research(x) for x in obj]
    if not isinstance(obj, dict):
        return obj
    out = {}
    for k, v in obj.items():
        if k == "sources" and isinstance(v, list):
            out[k] = [{**s, "source": LABELS.get(s.get("source"), "Data"), "error": public_text(s.get("error"))}
                      if isinstance(s, dict) else s for s in v]
        elif k == "links" and isinstance(v, list):
            out[k] = [{**l, "label": LABELS.get(l.get("label"), l.get("label"))} if isinstance(l, dict) else l for l in v
                      if not (isinstance(l, dict) and any(h in str(l.get("url", "")) for h in HIDDEN_LINKS))]
        elif k == "url" and isinstance(v, str):
            out[k] = news_links.ours(v)          # a headline kept before the feed's links became ours (26 Dec)
        elif k == "logo" and isinstance(v, str) and any(h in v for h in HIDDEN_LINKS):
            out[k] = None                        # a picture on a provider's own site
        elif k == "source" and isinstance(v, str) and v in LABELS and "candles" in obj:
            out[k] = LABELS[v]       # a chart's source; a news item's "source" is the publisher and stays
        elif k == "source" and isinstance(v, str) and "headline" in obj and _PROVIDER_PUBLISHER.search(v):
            out[k] = None            # ...unless the "publisher" is a data provider's own news page ("Yahoo") (R5O-020)
        else:
            out[k] = public_research(v)
    return out
