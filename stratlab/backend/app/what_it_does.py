"""One plain line on what a company does, for the top of its page and of its public page (Release 225: a person new to shares met forty figures
before anything said what the company sells). Its own stored description's sentence, as the themes quote it (theme_base.quotable, one_line);
"" when there is no description, and never a source read for it: only what is already kept."""
import re

from .intel.net import TTLCache

_cache = TTLCache(max_items=600, max_bytes=512 * 1024)
KEEP = 6 * 3600
MOST = 190                  # characters: two lines on a phone
_LEAD = re.compile(r"^(?:the company|it|we|our company)\s+", re.I)


def tidy(about: str | None, region: str) -> str:
    """The line of a description. "" for one that is only a history, a list of figures or cut short."""
    from .intel import theme_base
    line = theme_base.one_line(theme_base.quotable(about, region)) if about else ""
    line = " ".join(line.split()).strip()
    if len(line) < 20 or line.startswith("From its own filings") or (line and theme_base.only_standing(line)):
        return ""
    if len(line) > MOST:
        cut = line[:MOST]
        line = cut[:cut.rfind(" ")].rstrip(" ,;:-–—(") + "…"
    return line[:1].upper() + line[1:]


def line(region: str, symbol: str, about: str | None = None) -> str:
    """The company's line, from `about` (words the page already holds) or its kept description."""
    k = (region, symbol)
    hit = _cache.get(k)
    if hit is not None:
        return hit
    try:
        got = tidy(about, region) if about else ""
        if not got:
            from .intel import theme_routes
            got = tidy(theme_routes.kept_about(region)(symbol), region)
    except Exception as e:
        print("what it does:", region, symbol, type(e).__name__, str(e)[:100])
        return ""
    _cache.set(k, got, KEEP if got else 900)
    return got
