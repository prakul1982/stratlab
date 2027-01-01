"""/research/theme-dive: the theme page's deep dive (THEME-1), and the checks the theme map goes through before it is served.

- `checked(region, theme, map)`: the map with only the companies whose own description shows their work, and its tailwinds and
  risks beside the dated headline that supports them (theme_check.py). Kept for a day with the map.
- GET /theme-dive: the tables and sections worked out from the stored company facts (theme_data.py), kept in memory for half an hour.
- GET /theme-dive/prices: returns, breadth and relative strength from the companies' daily closes (theme_prices.py), read at a
  gentle pace and kept until the market's next close.
- GET /theme-dive/news: the latest dated headlines and exchange filings for the theme's companies.

No job of its own: everything is read when a page asks, through the caches the app already keeps. Memory: see PRICE_CACHE,
EVIDENCE_CACHE and VERDICTS below."""
import json
import os
import re
import threading
import time
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from .. import computed, db, engine_door, memguard, plans, refigured
from ..admin import admin_profile
from ..ai_providers import AIError
from ..auth import current_profile
from ..guard import Window
from ..responses import err
from . import ai as A
from . import grounding, theme_base, theme_changes, theme_check, theme_data, theme_identity, theme_library, theme_metal, theme_prices
from . import sector_metrics, sector_ops
from .net import SourceError, TTLCache
from .news import aggregator_url, company_headline, company_text, fits_company, plain_headline, publisher_url

router = APIRouter(tags=["research"])
admin_router = APIRouter(tags=["admin"])      # ex49: the owner's theme switches, at /admin/... (main)

# one company's reduced closes: 160 weekly closes and a few numbers (about 6 KB). LIVE7A-002: room for a few large themes at once (300 held
# less than the four themes a reader opened, 503 companies, so each one's companies pushed the last one's out and were read again)
PRICE_CACHE = TTLCache(max_items=1200, max_bytes=7 * 1024 * 1024)
EVIDENCE_CACHE = TTLCache(max_items=600, max_bytes=1500 * 1024)           # one company's description, 700 characters
NEWS_CACHE = TTLCache(max_items=24, max_bytes=1024 * 1024)
EVIDENCE_DAYS = 30                                                        # a description is read again after this long
NO_DESCRIPTION_DAYS = 3                                                   # ...a company with none, after this long
VERDICTS: dict = {}                                                       # placement answers (a few hundred bytes each), cleared past VERDICT_KEEP
VERDICT_KEEP = 3000
DESCRIBE_READS = 6                                                        # descriptions read from the companies' own pages a request
# R35: annual reports read for a description a minute, across every theme. e57 (R57): 30, was 6 (DESCRIBE_READS): a US company's own words
# are read from its annual report first (evidence_reader), one report's front at a time (sec.SEC.business: at most BUSINESS_BYTES read, a
# few lines kept a month), well inside the SEC client's own limit; at 6 a minute a theme check read about 6, so Biotech's 650 smaller
# companies would have waited months
# e83 (LIVE19A-003: a fresh US theme not ready at ~200 s, its check waiting on the minute's annual-report reads): 60, still a fifth of the
# SEC client's own 300 requests a minute (one report's front and its filing list a read)
FILING_READS_PER_MINUTE = 60
PLACE_READS = 60                                                          # R28: descriptions read for a theme's companies to place, in its check, at most
PLACE_READS_MAX = 150                                                     # h56: ...for a large theme, as many as its companies without one over
DESCRIBE_CHECKS_TO_FINISH = 3                                             # ...this many checks (describe_reads), at most this many
PRICE_READS_PER_MINUTE = 20                                               # companies' candles read from the sources a minute, across every theme
# LIVE11A-004: a request read candles for up to 45 s and held one of two gates up to 30 s more, so Semiconductors' prices answered in 35 s
# with 53 of 58 companies still pending (a theme page 47-65 s to settle). A request now spends at most PRICE_BUDGET reading and the rest are
# read behind it by one worker at the same allowance; the page asks again and fills as they come.
PRICE_BUDGET = 2.0                                                        # seconds a request may spend reading candles
PRICE_BEHIND_MAX = 600                                                    # companies waiting for the worker, at most
PRICE_BEHIND = os.environ.get("READ_BEHIND", "1").strip().lower() not in ("0", "false", "no", "off")    # off in the test suite
_behind: dict = {}                                                        # "<region>:<symbol>" -> its loader, in the order queued
_behind_lock = threading.Lock()
_behind_running = [False]
price_reads = Window()
filing_reads = Window()
_price_gate = threading.BoundedSemaphore(2)
_ai_gate = threading.Lock()
HISTORY_KEEP = 120                                                        # a theme's kept points: about two years of weekly ones


def _routes():
    from . import routes
    return routes


# ---------- the placement and claims checks ----------
FILING_LINES = 8                                                          # lines of a company's own filings added to its description
FILING_CHARS = 480


def own_filings(region: str, sym: str) -> str:
    """"From its own filings: …": the words the app already keeps from the company's own filings, for a description that doesn't name a
    business line it has (THEMES item 6: Tata Motors' profile has no word of its electric cars; its monthly sales filings do). The quoted
    lines of its business updates as read (biz_updates, India), then the exchange's or the SEC's titles of its latest filings on its stored
    page. Nothing is read from a source here; "" when nothing is kept."""
    lines: list[str] = []
    if region == "IN":
        try:
            from .. import biz_updates
            for m in biz_updates.series(biz_updates.stored(sym))[:FILING_LINES]:
                q = ((m.get("latest") or {}).get("source") or {}).get("quote") or " ".join(x for x in (m.get("segment"), m.get("metric")) if x)
                lines.append(str(q))
        except Exception as e:
            print("theme: business updates not read:", sym, type(e).__name__, str(e)[:100])
    try:
        R = _routes()
        f = (R.public_facts(region, sym) if callable(R.public_facts) else None) or {}
        lines += [str(x.get("name") or x.get("title") or "") for x in (f.get("filings") or [])[:FILING_LINES] if isinstance(x, dict)]
    except Exception as e:
        print("theme: filings not read:", sym, type(e).__name__, str(e)[:100])
    seen, keep = set(), []
    for x in lines:
        x = " ".join(x.split()).rstrip(" .;")
        if len(x.split()) >= 3 and x.lower() not in seen:
            seen.add(x.lower())
            keep.append(x)
    return ("From its own filings: " + ". ".join(keep[:FILING_LINES]) + ".")[:FILING_CHARS] if keep else ""


# r68e (R68): the version of the reader that takes another company's opening sentences off a stored description (theme_base.own_part,
# names_other), kept beside every description read since; a stored record left with no description by an earlier version of it is read once
# more (thin_about), and a record whose description a read emptied keeps the words it had ("was_about") until a read gives words again
OWN_PART_V = 3                # e89: 3, a record a read emptied of an Indian company's own profile page under its earlier name is read once more
OWN_PART_SINCE = "2026-11-17"           # the first day R66's version of it ran live (the live R65 decks were made on 17 Nov, R66's on 18 Nov)
ABOUT_WORDS, ABOUT_V = 30, 5          # R34: a stored description under 30 words, kept before this format, is read again once (in the same bounded batches); lane n2: 4, one that doesn't say what the company does (says_work)
# lane n2 (the outside review of the live R33 decks: UMC's article, "a Taiwanese company based in Hsinchu ... founded as Taiwan's first
# semiconductor company", has 40 words and none of what it does, so its foundry business, said in its 20-F, never reached its model)
_DOES = re.compile(r"\b(?:provid\w*|produc(?:es|ers?|ing|ts?)|manufactur\w*|makes?|makers?|sells?|selling|suppl(?:y|ies|iers?)|designs?|develops?|"
                   r"operat(?:es|ors?)|offers?|distribut\w*|retail\w*|services?|foundr(?:y|ies)|licens\w*|leases?|lend\w*|insur\w*|earns?|revenues?|"
                   r"customers?|clients?|subscri\w*|platforms?|stores?|brands?)\b", re.I)


def says_work(about) -> bool:
    """Whether a description says what the company does (provides, makes, sells, operates; its customers, services, stores...), not only
    where it is and when it was founded (lane n2)."""
    return bool(_DOES.search(str(about or "")))


def sec_business_v() -> int:
    """r67e: the version of the annual report reader's opening (sec.BUSINESS_KEY), kept beside a description read with it."""
    from .sec import BUSINESS_KEY
    return BUSINESS_KEY[1]


def sec_structure_only(about) -> bool:
    from .sec import structure_only
    return structure_only(str(about or ""))


def sec_structure_opens(about) -> bool:
    from .sec import structure_opens
    return structure_opens(str(about or ""))


def sec_reit_tax(about) -> bool:
    from .sec import reit_tax_said
    return reit_tax_said(str(about or ""))


def reader_due(got: dict, region: str = "") -> bool:
    """e79: whether a US company's stored words were read by an earlier annual report reader whose opening today's passes over (its sentences
    of how it is held, a REIT's tax status: sec.BUSINESS_KEY), so a re-check reads them again before it places the company."""
    about = str((got or {}).get("about") or "")
    # e85 (LIVE21A-009): or opening on such a sentence (Franklin BSP's "... conducted through FBRT OP LLC ... (the "OP")")
    return bool(region == "US" and about and got.get("bv") != sec_business_v()
                and (sec_structure_only(about) or sec_reit_tax(about) or sec_structure_opens(about)))


# e85 (LIVE21A-002, the live R84 re-check: Software 467 -> 395 description-verified (Microsoft, Meta, Salesforce, ServiceNow), Semiconductors
# 90 -> 75 (Arm, Cadence, Synopsys, KLA), Payments 22 -> 14, Restaurants 37 -> 29: e84's rule judges a company on the words a page may quote,
# and these companies' stored words were read before e57 put the annual report first: an encyclopedia's article only (Cadence "is an American
# multinational technology and computational software company headquartered in San Jose ..."), or with the report's words cut off behind it.
# Their records were current (EVIDENCE_DAYS) and said work in the older test (has_own_line reads an encyclopedia's "The company develops ..."
# as a line), so nothing read them again: no quotable line, so "industry-supported (official industry only)". The rule stands; the words
# are read: a US record whose stored words hold no line a page may quote that says the company's work (quotable_work), kept before this
# reader (QUOTE_V), is read once more, its annual report first (evidence_reader), the largest of a theme first (describe_top, the re-check's
# describe_quoted, describe_missing), within the SEC reads a minute already set (FILING_READS_PER_MINUTE); a read still owed keeps the words
# it has, and one whose report gives no such line keeps them too, marked so it is not asked again until EVIDENCE_DAYS
# e89 (Semiconductors 77 description-verified live, about 90 expected: Intel, Skyworks, MACOM and Arm read once under QUOTE_V 1 by a reader
# that found no opening or read their cautionary note, marked so and never asked again; McDonald's the same in Restaurants): 2, every US
# record with no line a page may quote is read once more by the reader that finds them (sec.BUSINESS_KEY 6)
QUOTE_V = 2
QUOTE_READS = 120                 # companies of one theme read so at its re-check, largest first (two minutes of the SEC reads a minute)
QUOTE_BUDGET = 150.0              # ...within this many seconds (the re-check runs in the background: no page waits on it)


def quotable_work(about, name: str = "") -> bool:
    """e85: whether a US company's stored words hold a line a page may quote (theme_base.quotable) in its own words about its work
    (theme_base.has_own_line, the page's own test): the line a description-verified label rests on."""
    q = theme_base.quotable(str(about or ""), "US")
    return bool(q) and theme_base.has_own_line(q, name)


def quote_due(got: dict, region: str = "", name: str = "") -> bool:
    """e85 (LIVE21A-002): whether a US company's stored words are read once more for a line a page may quote: words kept (not only its
    filings' titles, not a read still owed) before QUOTE_V with no such line (quotable_work)."""
    about = str((got or {}).get("about") or "")
    if region != "US" or not about or about.startswith("From its own filings:") or got.get("owed") or got.get("qv") == QUOTE_V:
        return False
    # e89 (Newmont's stored words, its 10-K read as "Doré is an alloy ... Doré is sent to refiners ...", a line of its product, not of
    # itself: description-verified with no line of its own a deck quotes): words read from its annual report by an earlier reader
    # (sec.BUSINESS_KEY) are read once more by today's, which finds its opening
    return not quotable_work(about, name) or bool(got.get("filed") and got.get("bv") != sec_business_v())


def thin_about(got: dict, region: str = "", name: str = "") -> bool:
    """Whether a stored description is read once more: too thin to show the business and kept before the current format (GPT review of
    R31.5: Bharti Airtel's profile line names no mobile service; R35: a US company with no encyclopedia article had none at all, and its
    annual report says what it does), or the read of its annual report was put off (`owed`: FILING_READS_PER_MINUTE were taken), or (US,
    where the only line was an encyclopedia's) kept before R35 and not about a company at all (live: Ichor Holdings held the Greek myth)."""
    about = str(got.get("about") or "")
    if got.get("owed"):
        return True
    # r68e (the live R66 Building materials deck: Jindal Steel Limited's stored words emptied by R66's reader, which read its earlier name as
    # another company's): a record with no description, kept by R66's version of that reader (on or after the day it first ran, before
    # this version) and not one of a company with no page, is read once more; records kept before it were never emptied by it
    if not about and got.get("op") != OWN_PART_V and not got.get("no_page") and str(got.get("at") or "")[:10] >= OWN_PART_SINCE:
        return True
    # v55 (R55): none found for a listing line (a depositary receipt) looked up under its listed name, kept before its issuer was looked up
    # ("issuer"): read once more, under the issuer's name
    if not about and name and theme_base.listing_line(name) and "issuer" not in got:
        return True
    # r67e (the live R65 REITs deck: Vornado's stored words, its 10-K's three sentences of how it is held, "conducts its business through
    # ... the Operating Partnership", none of what it owns): a US company's stored words that only tell how it is held or financed, kept
    # before the annual report's reader passed over such sentences (sec.BUSINESS_KEY), are read once more
    # e85 (LIVE21A-009): or opening on one (Franklin BSP's "... conducted through FBRT OP LLC ... (the "OP")")
    if region == "US" and about and got.get("bv") != sec_business_v() and (sec_structure_only(about) or sec_structure_opens(about)):
        return True
    # e78 (the live R76 REITs deck: Essex Property Trust's stored words, its 10-K's REIT tax election and taxable REIT subsidiaries, none of
    # its apartment communities): a US company's stored words holding a sentence of a REIT's tax status, kept before the reader passed over
    # such sentences (sec.BUSINESS_KEY 4), are read once more
    if region == "US" and about and got.get("bv") != sec_business_v() and sec_reit_tax(about):
        return True
    # e85 (LIVE21A-002): a US company's stored words with no line a page may quote about its work, kept before QUOTE_V
    if quote_due(got, region, name):
        return True
    # gl52 (R52): 5, a US company's stored words with no sentence of its own about its work (an encyclopedia's opening only: Visa,
    # Mastercard, Fortinet) are read once more, so its annual report's opening is added (evidence_reader)
    return got.get("v") != ABOUT_V and (len(about.split()) < ABOUT_WORDS or (region == "US" and not (company_text(about) and says_work(about)
                                                                                                    and theme_base.has_own_line(about))))


def _business_read(sym: str) -> str:
    """The start of the business part of a US company's latest annual report (sec.SEC.business: the front of one report, kept a month)."""
    from .. import main
    feed = main.sec_feed
    return (feed.business(feed.submissions(feed.cik(sym))) or {}).get("text") or ""


def filed_business(region: str, sym: str, read=None, until: float | None = None) -> tuple[str, bool]:
    """(what the company's latest annual report says it does, whether that read is still owed), for a description the profile and the
    encyclopedia leave thin (R35). US: the opening of its 10-K's "Item 1. Business" through the SEC feed the company pages use, at most
    FILING_READS_PER_MINUTE across every theme (a read past that is owed and made in a later batch, never a burst); a company that files
    none has "". India: nothing more is kept in the company's own words than its profile and the lines of its filings (own_filings).
    e57: `until` (a time.monotonic() deadline, the background read's: describe_missing): with the minute's reads taken, it waits for the next
    minute while the deadline allows, rather than leaving the read owed; never past the deadline."""
    if region != "US":
        return "", False
    while not filing_reads.hit("about", FILING_READS_PER_MINUTE):
        wait = 60.5 - time.time() % 60
        if until is None or time.monotonic() + wait > until:
            return "", True
        time.sleep(wait)
    try:
        return theme_check.clean_description((read or _business_read)(sym)), False
    except SourceError as e:
        return "", bool(e.busy)                  # busy: read in a later batch; no annual report on file: not asked again until the description is
    except Exception as e:
        print("theme: annual report not read:", sym, type(e).__name__, str(e)[:100])
        return "", False


def plain_name(name: str) -> str:
    """A company name without its legal form, for an encyclopedia lookup ("Qnity Electronics, Inc." -> "Qnity Electronics"). v55 (R55, the
    live R54 Payments deck: "Adyen Nv-Unspon ADR" looked up as it is listed, so no article was ever found for it): a listing line's own words
    (a depositary receipt, sponsored or not, a share class) are taken off too, so the issuer is looked up (theme_base.issuer_name)."""
    out = re.sub(r"[,.]?\s+(?:inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp|n\.?v|s\.?a|ag|holdings?)\.?$", "",
                 str(name or "").strip(), flags=re.I)
    out = out.strip(" ,.") or str(name or "")
    return theme_base.issuer_name(out) if theme_base.listing_line(name) or theme_base.unit_line(name) else out


def _page_code(sym: str) -> str | None:
    """The code a company listed only on BSE has its profile page under (main.bse_code: its six-digit scrip code), or None."""
    try:
        from .. import main
        code = main.bse_code(sym)
    except Exception:
        return None
    return str(code) if code and str(code) != str(sym) else None


def india_profile(screener, sym: str, code_of=None) -> dict | None:
    """gl52 (R52, the rotating review of Release 51: "Screener.in has nothing for that" for CIAN Agro, Fortis Malar, Trade-Wings and 40 more
    small and BSE-only companies, retried on every check pass for good and never read from any other source): an Indian company's profile
    page, by its symbol, else by the BSE code it may be listed under (the company page reads its figures the same way); None when the source
    says it has no page for either: a final answer, so the encyclopedia and its own filings are read next and the "none" is kept
    (NO_DESCRIPTION_DAYS), never asked again each pass. A busy source still raises: that company is read in a later batch."""
    try:
        return screener.company(sym)
    except SourceError as e:
        if e.busy:
            raise
    # e57 (R57: the live R56 Real estate inputs' four REITs, "EMBASSY-RR" and others, looked for in every source under the listing's series
    # and none found): a symbol with the exchange's series after it (-RR a REIT, -IV an InvIT) is looked up under the symbol alone too
    plain = re.sub(r"-[A-Z]{2}$", "", str(sym or ""))
    if plain and plain != sym:
        try:
            return screener.company(plain)
        except SourceError as e:
            if e.busy:
                raise
    code = (code_of or _page_code)(sym)
    if code:
        try:
            return screener.company(code)
        except SourceError as e:
            if e.busy:
                raise
    return None


def keep_profile(region: str, sym: str, about, industry: str = "", now: datetime | None = None) -> bool:
    """e57 (R57, the owner's review of the live R56 decks: CapGoods 185 of 317 and FMCG 128 of 208 description-verified, the rest kept on
    their official industry): a company's own profile, as its stock page build has just read it from its profile page (the same page and
    parser the theme reader uses: india_profile), kept as its stored description (the theme:evidence store every theme reads) when no
    current one is kept, so no source is read again for it. The companies a theme check never reached (largest first, describe_reads a
    check, the profile source's per-minute limit) had their profile read every time their page was built, and it was thrown away.
    A profile under ABOUT_WORDS words is not kept here (the theme reader adds the encyclopedia to it). Whether it was kept."""
    about = theme_check.kept_description(about)
    if len(about.split()) < ABOUT_WORDS:
        return False
    key = f"theme:evidence:{region}:{sym}"
    now = now or datetime.now(timezone.utc)
    try:
        got = db.json_value(db.get_setting(key), {}) or {}
    except Exception:
        got = {}
    if got.get("about") and got.get("at") and not thin_about(got, region):
        try:
            if (now - datetime.fromisoformat(got["at"])).days < EVIDENCE_DAYS:
                return False                      # a current description stands (it may hold the encyclopedia's words beside the profile)
        except ValueError:
            pass
    hit = {"at": now.isoformat(timespec="seconds"), "about": about, "industry": industry or got.get("industry") or "", "v": ABOUT_V,
           "src": "profile"}
    try:
        db.set_setting(key, json.dumps(hit, ensure_ascii=False))
    except Exception as e:
        print("theme: profile not kept:", sym, str(e)[:100])
        return False
    EVIDENCE_CACHE.pop(key)
    return True


_NAMES: dict = {}                 # market -> (when read, {symbol: name}) from the stored index, for own_got


def _index_name(region: str, sym: str) -> str:
    t, got = _NAMES.get(region, (0.0, {}))
    if time.time() - t > 600:
        try:
            got = {x["symbol"]: str(x.get("name") or "") for x in _routes().index_rows(region) or [] if isinstance(x, dict) and x.get("symbol")}
        except Exception:
            got = {}
        _NAMES[region] = (time.time(), got)
    return got.get(sym) or ""


FORMER_CACHE = TTLCache(max_items=8000, max_bytes=2 * 1024 * 1024)
_with_years: dict = {"at": 0.0, "syms": set()}


def _has_years(sym: str) -> bool:
    """Whether the market's index has a yearly figure of a US company: its years are its own (a theme of hundreds then reads no page for it)."""
    if time.time() - _with_years["at"] > 600:
        try:
            got = {x["symbol"] for x in _routes().index_rows("US") or [] if isinstance(x, dict) and x.get("symbol") and any(x.get(k) is not None for k in ("sales", "net_margin", "roe"))}
        except Exception:
            got = set()
        _with_years.update(at=time.time(), syms=got)
    return sym in _with_years["syms"]


def of_former_business(region: str, sym: str) -> bool:
    """Release 265 (REalloys, a maker of rare-earth metals, "provides its subscribing members with a fully interactive audio and text based social media platform"): whether
    a US company's stored words are those of the business it was before it combined with another: its words are its last annual report's, and the combined company has
    filed none yet (sec.ANOTHERS_YEARS). None of them is said of it, on any page, until its own report is out."""
    if region != "US":
        return False
    hit = FORMER_CACHE.get(sym)
    if hit is None:
        hit = not _has_years(sym) and bool(getattr(_routes(), "anothers_years", lambda *_: "")(region, sym))
        FORMER_CACHE.set(sym, hit, 6 * 3600)
    return hit


def own_got(region: str, sym: str, got: dict, name: str = "") -> tuple[dict, bool]:
    """r66e (LIVE12A-001: TOYO Co., Ltd "Description-verified" on Toyo Tire's encyclopedia article, kept as its stored description since before
    the encyclopedia's title was checked): a stored description without the opening sentences that speak of another company
    (theme_base.own_part), and whether that took anything off. Every reader of the stored descriptions reads it this way."""
    about = str((got or {}).get("about") or "")
    if (about or (got or {}).get("was_about")) and of_former_business(region, sym):
        return {k: v for k, v in got.items() if k != "was_about"} | {"about": "", "other_cut": True, "other": opening_of(about)}, True
    nm = name or _index_name(region, sym)
    if (got or {}).get("wiki"):
        theme_base.note_encyclopedia(got["wiki"])          # e80: never quoted as its own words (theme_base.encyclopedia_sentence)
    if region == "US" and about:
        theme_base.note_us_voice(about)                    # e80: records read before the extract was kept apart
    if not about:
        # r68e: a record a read emptied keeps the words it had: read again by today's reader, they are its words when it finds them its own
        was = theme_base.own_part(str((got or {}).get("was_about") or ""), nm)
        return ({**got, "about": was, "restored": True}, False) if was else (got, False)
    # acc123: a description whose opening sentence is about another, fully named company (no word of this company's name, no change of name
    # said) is not its words, however it was read (a profile page too): read again like the rest of another company's words
    first = re.split(theme_base._NOT_END + r"(?<=[.;!?])\s+(?=[A-Z“\"(])", " ".join(about.split()), maxsplit=1)[0] if nm else ""
    if first and theme_base.names_stranger(first, nm):
        return {**got, "about": "", "other_cut": True, "other": opening_of(about), "stranger": theme_base.names_stranger(first, nm)}, True
    if region == "IN" and (got or {}).get("page"):
        return got, False                                  # e89: its own profile page under an earlier name (evidence_reader)
    own = theme_base.own_part(about, nm)
    if own == about:
        return got, False
    # r68e: what was taken off, said where its membership is not checked for it (theme_data.unchecked_why)
    return {**got, "about": own, "other_cut": True, **({} if own else {"other": opening_of(about)})}, True


def opening_of(about: str) -> str:
    """r68e: a description's opening as a reason quotes it (its first sentence, at most 90 characters on a whole word)."""
    first = re.split(r"(?<=[.;!?])\s+(?=[A-Z“\"(])", " ".join(str(about or "").split()), maxsplit=1)[0]
    return first if len(first) <= 90 else first[:90].rsplit(" ", 1)[0] + "…"


def evidence_reader(region: str, names: dict, budget: float | None = None, again=()):
    """A function symbol-list -> ({symbol: {about, industry}}, pending) that reads each company's own description once (the company
    page's profile), keeps it for EVIDENCE_DAYS, and reads no more than the request's budget allows (`budget` seconds, theme_check's
    EVIDENCE_BUDGET by default).
    e57 (R57, the owner's review of the live R56 decks: Biotech 159 of 820 and Software 200 of 588 description-verified): a US company's own
    words come first from its own latest annual report (the opening of a 10-K's Item 1 or a 20-F's Item 4, filed_business), the encyclopedia
    only beside a filing too thin or none; before, the encyclopedia was read first and the annual report only for a thin line, so a small
    company with no article waited for one of a few annual-report reads a minute."""
    R = _routes()
    pace = {"until": None}

    def read(sym):
        if of_former_business(region, sym):          # its last annual report is the former business's: nothing is read from it, nothing kept of it is used
            return {"about": x} if (x := own_filings(region, sym)) else None
        key = f"theme:evidence:{region}:{sym}"
        hit = EVIDENCE_CACHE.get(key)
        prior: dict = {}
        due_q = False
        if hit is None:
            try:
                got = db.json_value(db.get_setting(key), {})
            except Exception:
                got = {}
            prior = got
            got, cut = own_got(region, sym, got, names.get(sym) or "")
            due_q = quote_due(got, region, names.get(sym) or "")          # e85
            # r66e: a stored description that is wholly another company's is read again (the encyclopedia's title is checked now)
            if cut and not got.get("about"):
                got = {}
            # r571e: `again`, companies whose kept "none found" is read once more (describe_top: the theme's largest)
            if got.get("at") and not thin_about(got, region, names.get(sym) or "") and not (sym in again and not got.get("about")):
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(got["at"])).days
                if age < (EVIDENCE_DAYS if got.get("about") else NO_DESCRIPTION_DAYS):
                    hit = got
        if hit is None:
            about, industry, no_page, owed, filed_first, wiki = "", "", False, False, False, ""
            page_ = ""
            if region == "IN":
                p = india_profile(R.hub.screener, sym)
                no_page = p is None
                p = p or {}
                about, industry = p.get("about") or "", " > ".join(p.get("industry_path") or [])
                page_ = " ".join(about.split())
            elif region == "US":
                about, owed = filed_business(region, sym, until=pace["until"])          # e57: its own annual report first
                filed_first = True
                if due_q and owed:
                    # e85: its annual report still owed (the minute's reads taken): the words it has stand, unchanged and not kept in
                    # memory, until a later batch reads the report
                    return {**got, "about": " ".join(x for x in (got.get("about"), own_filings(region, sym)) if x)}
            # mkt147 (Admin, 6 Dec: big US names with "none found"): an annual report's opening of which nothing is the company's own words
            # (own_part leaves nothing: another company's or a third party's sentences only) has its encyclopedia summary read too; an
            # opening in the company's own words stands on its own (e57: the report first, the encyclopedia not needed)
            thin_filed = (region == "US" and filed_first and bool(about)
                          and not theme_base.own_part(about, names.get(sym) or _index_name(region, sym)))
            if len(about.split()) < ABOUT_WORDS or thin_filed:          # R34: none, or a line too thin to show the business: its encyclopedia summary too
                try:
                    w = R.hub.wiki.company(plain_name(names.get(sym) or sym)) or {}
                except Exception:
                    w = {}
                if not fits_company(names.get(sym) or sym, w):       # R35: another company's article, or one about no company (Toyo Tires, the myth's Ichor)
                    w = {}
                about = " ".join(x for x in (about, w.get("extract") or "") if x)
                wiki = " ".join(str(w.get("extract") or "").split())
            # R35: still thin: what its latest annual report says it does (US), a few a minute; lane n2: also when the words it has don't
            # say what it does (UMC's article: where it is and when it was founded), a 20-F's Item 4 as a 10-K's Item 1
            # gl52 (R52, the rotating review of Release 51: Visa, Mastercard, Fortinet, Trade Desk, NetEase and CoreWeave with "No description
            # in its own words yet"): a US company whose words have no sentence of its own about its work (an encyclopedia's opening only)
            # has its annual report's opening added too
            if not filed_first and (len(about.split()) < ABOUT_WORDS or (region == "US" and not (says_work(about) and theme_base.has_own_line(about, names.get(sym) or "")))):
                filed, owed = filed_business(region, sym)
                about = " ".join(x for x in (about, filed) if x)
            read_ = about
            nm_ = names.get(sym) or _index_name(region, sym)
            about = theme_base.own_part(about, nm_)          # r66e: never another company's words
            # e89 (Kalpataru Projects International, Gujarat Energy, Accelya: no description of their own, their profile pages opening on
            # their earlier names, read as another company's): an Indian company's own profile page, read by its symbol, under an earlier
            # name of the company is its own words; only an encyclopedia's words after it are read for another company's
            page_kept = False
            if region == "IN" and page_ and not about.startswith(page_[:80]) and theme_base.earlier_name(page_, nm_):
                rest_ = " ".join(read_.split())[len(page_):].strip()
                about = " ".join(x for x in (page_, theme_base.own_part(rest_, nm_) if rest_ else "") if x)
                page_kept = True
            # r68e (P0, the owner's review of the live R66 decks: "no loss of verified evidence"): a read that leaves no words of its own
            # never takes away the words the record had: they are kept ("was_about", with what the new read opened on) and read again
            # by each later reader (own_got)
            old_ = str((prior or {}).get("about") or (prior or {}).get("was_about") or "")
            keep_ = ({"was_about": old_[:3000], "was_at": (prior or {}).get("was_at") or (prior or {}).get("at")} if not about and old_ else {})
            hit = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "about": theme_check.kept_description(about), "industry": industry,
                   "op": OWN_PART_V, **keep_, **({"other": opening_of(read_)} if read_ and not about else {}),
                   **({"page": True} if page_kept else {}),          # e89: its own profile page under an earlier name, kept whole
                   # e80 (LIVE16A-002): the encyclopedia's extract run into the words, kept apart too: its sentences are never quoted
                   **({"wiki": wiki[:3000]} if wiki and about else {}),
                   "v": ABOUT_V, **({"owed": True} if owed else {}), **({"no_page": True} if no_page else {}),
                   **({"filed": True} if filed_first and not owed else {}),          # e57: its annual report read first (read_chip_making)
                   **({"bv": sec_business_v()} if region == "US" else {}),          # r67e: the annual report reader it was read with
                   # v55: the issuer a listing line was looked up under
                   **({"issuer": plain_name(names.get(sym) or "")} if theme_base.listing_line(names.get(sym) or "") else {}),
                   **({"qv": QUOTE_V} if region == "US" and not owed else {})}          # e85: read by the reader of quotable words
            # e85 (LIVE21A-002): a read for a line a page may quote whose report gives none keeps the words the record had (marked read, so
            # it is not asked again until EVIDENCE_DAYS): never fewer words than before
            if due_q and not owed and not quotable_work(hit["about"], names.get(sym) or "") and str(prior.get("about") or ""):
                hit = {**prior, "qv": QUOTE_V, "q_at": hit["at"]}
            try:
                db.set_setting(key, json.dumps(hit, ensure_ascii=False))
            except Exception as e:
                print("theme: description not kept:", sym, str(e)[:100])
        if not hit.get("owed"):                           # one whose annual report is still to be read is asked again in the next batch
            EVIDENCE_CACHE.set(key, hit, 6 * 3600)
        filed = own_filings(region, sym)
        if not hit.get("about") and not filed:
            return None
        return {**hit, "about": " ".join(x for x in (hit.get("about"), filed) if x)}

    def evidence_of(symbols):
        if budget is None:
            return theme_check.gather_evidence(symbols, read)
        pace["until"] = time.monotonic() + budget          # e57: a background read waits for the next minute's annual reports within it
        return theme_check.gather_evidence(symbols, read, budget=budget)
    return evidence_of


def _ask(system: str, text: str) -> dict:
    return A.ask(system, text, _routes()._ai)


def _headlines(region: str):
    R = _routes()

    def search(q):
        out = []
        for n in R.hub.news.search(q, region, limit=12):
            if plain_headline(n.get("headline")):
                url = publisher_url(n.get("url"))
                out.append({"headline": n["headline"], "at": n.get("at"), "source": n.get("source") or "", "url": "" if aggregator_url(url) else (url or "")})
        return out
    return search


def _map_names(m: dict) -> dict:
    return {c["ticker"]: c.get("name") or c["ticker"] for grp in (m.get("value_chain") or []) + (m.get("sub_themes") or []) for c in grp.get("companies") or []}


def _plain_claims(m: dict) -> dict:
    """Tailwinds and risks as {"text", "status": "general", "source": None} when they couldn't be checked."""
    m = dict(m)
    for k in ("tailwinds", "risks"):
        m[k] = [{"text": c["text"], "status": "general", "source": None} for c in m.get(k) or [] if isinstance(c, dict)]
    return m


PENDING_GIVE_UP = 90.0                                                    # seconds a map may wait on companies still being checked
_pending_since: dict = {}                                                 # (market, theme, map time) -> when it was first served unchecked


_sic = {"at": 0.0, "stored": None}


def _sic_stored() -> dict:
    if _sic["stored"] is None or time.time() - _sic["at"] > 3600:
        try:
            _sic["stored"] = db.json_value(db.get_setting(theme_base.SIC_KEY), {})
        except Exception:
            _sic["stored"] = {}
        _sic["at"] = time.time()
    return _sic["stored"]


def _sic_read(sym: str) -> list[str]:
    """A US company's SIC path from its SEC record (the submissions JSON its page reads), [] when it has none."""
    from .. import main
    from .net import NotFound
    from .sec import sic_path
    try:
        subs = main.sec_feed.submissions(main.sec_feed.cik(sym))
    except (NotFound, KeyError):
        return []
    return sic_path(str(subs.get("sic") or ""), subs.get("sicDescription"))


def fill_us_industries(read=None) -> int:
    """A few more US companies' SIC codes read and kept (theme_base.fill_sic); how many are still without one."""
    rows = _routes().index_rows("US")
    stored, n = theme_base.fill_sic(rows, _sic_stored(), read or _sic_read)
    if n:
        try:
            db.set_setting(theme_base.SIC_KEY, json.dumps(stored, separators=(",", ":")))
        except Exception as e:
            print("theme: SEC codes not kept:", str(e)[:100])
        _sic.update(stored=stored, at=time.time())
    return theme_base.unclassified(theme_base.with_sic(rows, stored))


def _rows(region: str) -> list[dict]:
    """The market's index rows, a US company's industry filled from its SEC record where the index has none."""
    rows = _routes().index_rows(region)
    return theme_base.with_sic(rows, _sic_stored()) if region == "US" else rows


def _industries(region: str, theme: str, m: dict | None = None) -> dict:
    """The theme's official industries (theme_base.industries_for), on the market's stored index; with the map, an industry of a pick made
    again is kept on the evidence of the previous live placement (held_industries)."""
    rows = _rows(region)
    held = (lambda dropped: held_industries(region, theme, m, dropped, rows)) if m is not None else None      # noqa: E731
    return theme_base.industries_for(region, theme, rows, _ask, db.get_setting, db.set_setting, held=held,
                                     previous=lambda: previous_members(region, theme, m or {}))


def previous_members(region: str, theme: str, m: dict) -> set[str]:
    """p0ac: the symbols of every member of the theme's previous live read (theme_changes' snapshot: the dive's companies and the rest),
    whatever map it was on, so a redrawn map's words-only base is judged against what the theme held (theme_base.words_guard)."""
    try:
        snap = (theme_changes.stored(region, m.get("_library") or theme) or {}).get("snap") or {}
        return {str(s_) for k in ("cos", "rest") if isinstance(snap.get(k), dict) for s_ in snap[k]}
    except Exception as e:
        print("theme: previous members not read:", type(e).__name__, str(e)[:100])
        return set()


def held_industries(region: str, theme: str, m: dict, dropped: list[str], rows: list[dict]) -> list[str]:
    """cl48 (R47): of the industries a pick made again leaves out, those most of whose companies were in an informative layer (any layer
    but the theme's "Other" group) in the theme's previous live placement of the same map (previous_layers)."""
    prev = previous_layers(region, theme, m)
    if not prev:
        return []
    other = theme_base.other_label(theme)              # the name place_rest gives the group
    ind = {r.get("symbol"): theme_base.key(r.get("industry")) for r in rows or [] if r.get("symbol")}
    out = []
    for i in dropped:
        mine = [s_ for s_ in prev if ind.get(s_) == theme_base.key(i)]
        if mine and 2 * sum(1 for s_ in mine if prev[s_] != other) > len(mine):
            out.append(i)
    return out


# ---------- the AI parts, worked out behind the page (LIVE3-001) ----------
# Live, every theme failed at 30 s with "Can't reach the StratLab server": GET /research/sector held the request open while the AI wrote the
# map (up to 60 s), then checked each company and the claims, and a connection on the way closed it at 30 s (Railway logged 499, "client has
# closed the request"). The official-industry base needs no AI, so a request now answers with it at once and the AI parts are written in a
# background thread, one per theme; the page asks again until they are in.
THEME_WAIT = 2.5            # seconds a request waits for an AI part that is quick (a cached answer); a slower one fills in after
FAIL_WAIT = 60.0            # a failed AI part is tried again by a request after this long, not on every poll
JOBS_MAX = 6                # AI parts being written at once, across every theme; past this a request serves what it has
# ops20 (live 12 Dec: three themes put in shadow recorded no build for hours while the nightly re-check kept AI parts running): a kind of
# background work with a pool of its own runs at most that many at once, apart from JOBS_MAX: it neither waits behind the people's AI parts
# nor takes one of their places
POOL_MAX = {"engine-shadow": 1, "theme-page": 2, "theme-file": 1, "theme-news": 1, "theme-check": 2, "theme-look": 2}      # us211: a theme's page made behind it; its deck's file drawn
_jobs: dict = {}            # (part, market, theme, ...) -> {"state": "running" | "done" | "failed", "message", "code", "at", "done": Event}
_jobs_lock = threading.Lock()


class Logged(Exception):
    """A background part that failed and has already said why, in its own line: marked failed, nothing printed again."""


def _pool(key) -> str | None:
    return key[0] if isinstance(key, tuple) and key and key[0] in POOL_MAX else None


def running(pool: str | None = None) -> int:
    """How many jobs of a pool (None: the AI parts JOBS_MAX bounds) are running now."""
    return sum(1 for k, x in list(_jobs.items()) if x["state"] == "running" and _pool(k) == pool)


def _job_run(j: dict, work) -> None:
    from fastapi import HTTPException
    try:
        work()
        j["state"] = "done"
    except Logged as e:
        j.update(state="failed", message=str(e)[:200], code="failed")
    except HTTPException as e:                    # the person's daily AI limit, every provider busy, an answer that failed
        d = e.detail if isinstance(e.detail, dict) else {"message": str(e.detail)}
        j.update(state="failed", message=str(d.get("message") or ""), code=str(d.get("code") or ""))
    except Exception as e:
        print("theme: AI part failed:", type(e).__name__, str(e)[:160])
        j.update(state="failed", message="The AI couldn't write this part just now.", code="ai_failed")
    finally:
        j["at"] = time.time()
        j["done"].set()


def later(key: tuple, work, wait: float | None = None) -> dict:
    """Run `work` once for `key` in a background thread (a second request for the same key joins the one running) and wait at most
    THEME_WAIT for it; returns the job ({"state", "message", "code"}). A finished job is started again when asked (the caller asks only
    when what it stores isn't there); a failed one only FAIL_WAIT after it failed."""
    now = time.time()
    with _jobs_lock:
        j = _jobs.get(key)
        again = j is None or j["state"] == "done" or (j["state"] == "failed" and now - j["at"] >= FAIL_WAIT)
        pool = _pool(key)
        if again and sum(1 for k, x in _jobs.items() if x["state"] == "running" and _pool(k) == pool) >= POOL_MAX.get(pool, JOBS_MAX):
            return j or {"state": "running", "message": "", "code": "busy", "at": now, "done": threading.Event()}
        if again:
            j = {"state": "running", "message": "", "code": "", "at": now, "done": threading.Event()}
            _jobs[key] = j
            threading.Thread(target=_job_run, args=(j, work), daemon=True, name="theme-ai").start()
        if len(_jobs) > VERDICT_KEEP:
            for k in [k for k, x in _jobs.items() if x["state"] != "running"]:
                del _jobs[k]
    j["done"].wait(THEME_WAIT if wait is None else wait)
    return j


def job_of(key: tuple) -> dict | None:
    return _jobs.get(key)


def ai_state(region: str, theme: str, m: dict) -> dict | None:
    """What the page says about the AI parts: {"state": "working"} while the map or its checks are being written, {"state": "failed",
    "message"} when the map couldn't be written (the base is shown without it), None when everything is in."""
    t = theme.lower()
    mj = job_of(("map", region, t))
    cj = job_of(("check",) + check_key(region, theme, m))
    if (mj and mj["state"] == "running") or (cj and cj["state"] == "running"):
        return {"state": "working", "message": ""}
    if not float(m.get("generated_at") or 0):
        if mj and mj["state"] == "failed":
            return {"state": "failed", "message": mj["message"], "code": mj.get("code") or ""}
        return {"state": "working", "message": ""}         # not started yet (JOBS_MAX were running): the page's next ask starts it
    return None


def check_key(region: str, theme: str, m: dict) -> tuple:
    """A checked map's cache key: the market, the theme, the AI map's time and the membership rules' version (theme_base.RULES), so a check
    kept from before a deploy that changed the rules is worked out again, never served with the old companies (R18)."""
    return (region, theme.lower(), int(float(m.get("generated_at") or 0)), theme_base.RULES)


def _base_args(region: str, theme: str, inds: dict) -> dict:
    """with_base's arguments for a theme: its named list, the companies kept out, the industries its name leaves out and the size it names."""
    return {"named": inds.get("named") or (), "exclude": inds.get("except") or (), "drop": inds.get("drop") or (),
            "sized": theme_base.in_band(region, theme_base.size_band(theme), _rows(region))}


def listed_as(name, symbol):
    """fix20: a base company's name as with_base lists it: the exchange list's, a short word that is its symbol kept as its letters."""
    return grounding.listed_name(name, symbol, symbol)


PLACE_CARRY = {89: 88, 88: 87, 87: 86, 86: 85, 85: 84, 84: 83, 83: 82, 82: 81, 81: 80, 30: 29, 31: 30, 32: 31, 33: 32, 34: 33, 35: 34, 36: 35, 37: 36, 38: 37, 39: 38, 40: 38, 41: 40, 42: 41, 43: 42, 44: 43, 45: 44, 46: 45, 47: 46, 48: 47, 49: 48, 50: 49, 51: 50, 52: 51, 53: 52, 54: 53, 55: 54, 56: 55, 57: 56, 58: 57, 59: 58, 60: 59, 61: 60, 62: 61, 63: 62, 64: 63, 65: 64, 66: 65, 67: 66, 68: 67, 69: 68, 70: 69, 71: 70, 72: 71, 73: 72, 74: 73, 75: 74, 76: 75, 77: 76, 78: 77, 79: 78, 80: 79}  # rules versions whose change only adds to a kept placement (e80, R75: the answers unchanged, encyclopedia sentences no line of own words; e78, R73: the answers unchanged, a concept's words read with the company's name aside and an earlier narrower name's move out no finding; e77, R72: the answers unchanged, a way of earning taking a company into a layer only where its words bear it out; r582, R58.2: the answers unchanged, layers of one company, the figures' window, names its companies' lines say; r58, R58: the answers unchanged, the taxonomy and scale rules; r572, R57.2: the answers unchanged, the figures' and removals' rules; r571, R57.1: the answers unchanged, the contract's fixes; p57, R56: the answers unchanged, the placement contract after every rule; t56, R55: the answers unchanged, the taxonomy guard after every rule; v55, R54: the answers unchanged, membership, stage and the fallback layer decided on the companies' own words; c54, R53: the answers unchanged, moves judged on what a layer sells; d53, R52: earlier exclusions held, the answers unchanged; R30: unknown models asked again; R31: models made exact by the evidence, layers merged; R32: chip designers made fabless, model-named layers merged; R39: the split places by fit, the answers unchanged; R40: past 39, whose placements were asked again from nothing where 38 had kept none of its own; R41: the split's rules, the answers unchanged and carried as they are, theme_base.place_rest `carried`): the one before carries, and the one before that when it kept none (placed)


EARLIER_MAX = 44                # (grown214, 24 Dec IST: 44, one more for the version R89 carries; place213, 23 Dec: 43, one more for the version R88 carries; p0ac, 12 Dec: 42, one more for the version R87 carries; depth184, 11 Dec: 41, one more for the version R86 carries; place182, rel158, 11 Dec: 40, one more for the version R85 carries; fix175: 39, one more for the version R84 carries; deck167: 38, one more for the version R83 carries; deck165: 37, one more for the version R82 carries; deck127: 36, one more for the version R81 carries; e89: 35, one more for the version R80 carries; e84: 34, one more for the version R79 carries; e83: 33, one more for the version R78 carries; e82: 32, one more for the version R77 carries; e81: 31, one more for the version R76 carries; e80: 30, one more for the version R75 carries; e79: 29, one more for the version R74 carries; e78: 28, one more for the version R73 carries; e77: 27, one more for the version R72 carries; r69e: 26, one more for the version R69 carries; r68e: 25, one more for the version R68 carries; r67e: 24, one more for the version R67 carries; r66e: 23, one more for the version R66 carries; r65e: 22, one more for the version R65 carries; r64e: 21, one more for the version R64 carries; r63e: 20, one more for the version R63 carries; r62: 19, one more for the version R62 carries; r60: 18, one more for the version R60 carries; r59: 17, one more for the version R59 carries; r582: 16, one more for the version R58.2 carries; r581: 15, one more for the version R58.1 carries; r58: 14, one more for the version R58 carries; r572: 13, one more for the version R57.2 carries; r571: 12, one more for the version R57 carries) rv51: how many carried versions back an earlier answer of the same map is looked for (p57, R56: 11, one more for the version R56 carries; t56, R55: 10, one more for the version R55 carries; v55, R54: 9, one more for the version R54 carries, so the live IT services answer kept under 44 is still reached from 53)


def kept_placement(region: str, theme: str, m: dict) -> tuple[dict, int | None]:
    """The placement answer kept for this map, and the rules version it was kept under (None: none kept). R30: the placement kept under
    the rules before, whose answers still hold. R40 (the live Release 38 Utilities map: the rules before had kept no placement of their own,
    theirs carried from the ones before them, so the placement was asked again from nothing and lost the layers its earlier answers had
    added): back through every carried version until one kept a placement."""
    key = ["place", region, theme.lower(), int(float(m.get("generated_at") or 0))]
    r, seen = theme_base.RULES, set()
    try:
        kept = (computed.get("theme:place", key + [r]) or {}).get("value") or {}
        while not kept and r in PLACE_CARRY and r not in seen:
            seen.add(r)
            r = PLACE_CARRY[r]
            kept = (computed.get("theme:place", key + [r]) or {}).get("value") or {}
        # rv51 (R51, the live Release 49 IT services placement: the answer kept under rules 48, asked for two new companies, had dropped the
        # two extra layers and the layer names of the one kept under 44): the nearest earlier answer of the same map, back through the
        # carried versions (at most EARLIER_MAX), gives the names and extra layers the kept one lacks (theme_base.with_earlier)
        # gl52 (R52, the rotating review of Release 51: the live IT services page still without its two extra layers, as the walk stopped
        # at the nearest earlier answer, rules 48's, the one that had lost them, and never reached rules 44's): every earlier answer of the
        # same map within EARLIER_MAX carried versions is read, the nearest as before (with_earlier), each older one only for the layer names
        # and extra layers still missing (fill_earlier)
        e, steps, joined = r, 0, False
        while kept and e in PLACE_CARRY and steps < EARLIER_MAX:
            e, steps = PLACE_CARRY[e], steps + 1
            prev = (computed.get("theme:place", key + [e]) or {}).get("value") or {}
            if prev:
                kept = theme_base.fill_earlier(kept, prev) if joined else theme_base.with_earlier(kept, prev)
                joined = True
    except Exception:
        return {}, None
    return kept, (r if kept else None)


def placed(region: str, theme: str, m: dict, out: dict, ask=None) -> dict:
    """The checked map with every company of the theme's industries in one of the map's own layers (theme_base.place_rest, R21): the AI's
    answer is asked once a map and kept in the shared store with it (app/computed.py), so it is never asked again for that map."""
    from .. import computed
    key = ["place", region, theme.lower(), int(float(m.get("generated_at") or 0)), theme_base.RULES]
    kept, version = kept_placement(region, theme, m)
    # deck119 (LIVE20A-011): the stored must-consider lists' companies (and, on this background run, those with a quarter of revenue in
    # the theme's segment) missing from the map are added as candidates, so this run reads and checks them like any other
    try:
        from . import must_consider
        wd = must_consider.recall_words(theme, out.get("sector") or "") if ask is not None else set()      # deck167: the theme's own words
        rows_ = (_routes().index_rows(region) or []) if ask is not None else []
        pool = must_consider.stored_pool(region, [r_.get("symbol") for r_ in rows_ if isinstance(r_, dict)]) if ask is not None else None
        # depth184: and the listed companies whose own stored description names the theme's product (must_consider.described_recall)
        dp = must_consider.described_pool(region, rows_) if ask is not None else None
        out = must_consider.with_must(region, theme, out, wd, pool, dp)
    except Exception as e:
        print("theme: must-consider not added:", type(e).__name__, str(e)[:100])
    names = {c["ticker"]: c.get("name") for v in out.get("value_chain") or [] for c in v.get("companies") or []}
    if ask is not None:                       # the background check, about to ask the AI: the companies it places carry their own words
        describe_unplaced(region, out, names, kept)
        reread_weak(region, out, names, kept)
        read_chip_making(region, out, kept)
    about = _about_reader(region, names, 0)                           # stored descriptions only: nothing is read from a page here
    # R41: an answer kept under earlier rules sticks (theme_base.place_rest `carried`: nothing it answered is asked again)
    ob = off_before(region, theme, m)                 # d53: the companies an earlier version dropped as another business
    mb = moved_before(region, theme, m)               # c54: the moves the stored change log records, judged on what the layer sells
    mo = moved_out(region, theme, m)                  # t56: the moves of the re-check that removed each layer the snapshot no longer has
    # v55: each company's stored revenue, read where the map has a layer named by a stage (theme_base.stage_moves) or by scale (r571,
    # theme_base.scale_moves), and r59 for a layer with a company left out of its figures (theme_base.listed_out): read on demand
    new, got = theme_base.place_rest(out, theme, lambda s_: about(s_), ask=ask, kept=kept, facts_of=_facts_reader(region),
                                     # r59: stored figures read for a layer with a company left out too (theme_base.listed_out)
                                     figures_of=_figures_reader(region),
                                     carried=version is not None and version != theme_base.RULES, previous=previous_layers(region, theme, m),
                                     **({"off_before": ob} if ob else {}), **({"moved_before": mb} if mb else {}),
                                     **({"moved_out": mo} if mo else {}), published=published_layers(region, theme, m),
                                     **({"recent": rc} if (rc := recent_moves(region, theme, m)) else {}))     # e85: moves of the last days not reversed
    # p57: the misfit and audit answers (and the retry mark) are kept too, so each is asked at most once a theme and rules version
    if ask is not None and got and got != kept and (got.get("names_for") or any(x.get("by") == "ai" for x in (got.get("assign") or {}).values())
                                                    or any(got.get(k) != kept.get(k) for k in ("fit", "audit", "reasked_rules") if got.get(k))):
        try:
            computed.put("theme:place", key, got, label=m.get("sector") or theme, region=region)
        except Exception as e:
            print("theme: placements not kept:", type(e).__name__, str(e)[:100])
    return new


def _has_description(region: str, sym: str) -> bool:
    """Whether a company's own description is kept (the shared store's theme:evidence entry), or was looked for lately and none found."""
    k = f"theme:evidence:{region}:{sym}"
    hit = EVIDENCE_CACHE.get(k)
    if hit is None:
        try:
            hit = db.json_value(db.get_setting(k), {}) or {}
        except Exception:
            hit = {}
    if not hit.get("at"):
        return False
    if hit.get("about"):
        return not quote_due(hit, region)          # e85: US words with no line a page may quote are read once more
    if hit.get("owed"):      # e57: its annual report's read was put off (the minute's reads taken): read at the next check, never 3 days on
        return False
    try:                     # none on its page: asked again after NO_DESCRIPTION_DAYS (evidence_reader)
        return (datetime.now(timezone.utc) - datetime.fromisoformat(hit["at"])).days < NO_DESCRIPTION_DAYS
    except Exception:
        return False


DROPPED_READS = 20           # r572 round 2: companies the check left out on one layer's answer read at most, a check
TOP_DESCRIBE = 30            # r571e: the theme's largest companies whose own words are read before its evidence check
TOP_BUDGET = 60.0            # ...within this many seconds (the check runs in the background: no page waits on it)
TOP_AGAIN_HOURS = 6          # ...and one of them kept as "none found" is read once more after this long


def describe_top(region: str, m: dict, rows: list[dict], industries, n: int = TOP_DESCRIBE, budget: float = TOP_BUDGET) -> list[str]:
    """r571e (R57, ten new themes built on R57: McDonald's "no description found in any source", GE Aerospace and RTX left out as
    insufficient evidence on a first build): before a theme's evidence check, its `n` largest companies by market value (the map's and the
    theme's official industries' companies, as the index lists them) with no description of their own kept, or kept as "none found" more
    than TOP_AGAIN_HOURS ago, are read synchronously, largest first, within `budget` seconds (evidence_reader: the annual report first in the
    US, the profile page in India; the annual-report reads wait for the next minute within the budget). At most `n` reads; no AI call. The
    symbols read."""
    idx = {r["symbol"]: r for r in rows or [] if r.get("symbol")}
    inds = {theme_base.key(i) for i in industries or []}
    names = {**{s_: r.get("name") or s_ for s_, r in idx.items() if theme_base.key(r.get("industry")) in inds}, **_map_names(m)}
    top = sorted(names, key=lambda s_: (-((idx.get(s_) or {}).get("market_cap") or 0), s_))[:n]
    now = datetime.now(timezone.utc)
    want, again = [], set()
    for s_ in top:
        got = _stored_evidence(region, s_)
        if got.get("about") and not got.get("owed"):
            if quote_due(got, region, names.get(s_) or ""):          # e85 (LIVE21A-002): its words hold no line a page may quote
                want.append(s_)
            continue
        if got.get("at") and not got.get("owed"):
            try:
                if (now - datetime.fromisoformat(got["at"])).total_seconds() < TOP_AGAIN_HOURS * 3600:
                    continue                    # looked for lately, none found
            except ValueError:
                pass
            again.add(s_)
        want.append(s_)
    if want:
        for s_ in want:
            EVIDENCE_CACHE.pop(f"theme:evidence:{region}:{s_}")
        evidence_reader(region, names, budget=budget, again=again)(want)
    return want


def describe_quoted(region: str, m: dict, n: int = QUOTE_READS, budget: float = QUOTE_BUDGET) -> list[str]:
    """e85 (LIVE21A-002): the map's US companies whose stored words hold no line a page may quote about their work (quote_due), largest by
    market value first, at most `n`, read once more (evidence_reader: the annual report first, waiting for the next minute's reads within
    `budget` seconds; one still owed keeps its words and waits for a later read). Called by the re-check before a theme's dive is worked
    out, so the dive judges each company on the words read now. No AI call. The symbols asked."""
    if region != "US":
        return []
    names = _map_names(m)
    cos = sorted({c["ticker"]: c for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}.values(),
                 key=lambda c: (-(c.get("cap") or 0), c["ticker"]))
    want = []
    for c in cos:
        if len(want) >= n:
            break
        if quote_due(_stored_evidence(region, c["ticker"]), region, names.get(c["ticker"]) or ""):
            want.append(c["ticker"])
    if want:
        for s_ in want:
            EVIDENCE_CACHE.pop(f"theme:evidence:{region}:{s_}")
        try:
            evidence_reader(region, names, budget=budget)(want)
        except Exception as e:                  # a source busy: read at a later check or view
            print("theme: words to quote not read:", type(e).__name__, str(e)[:100])
    return want


def describe_reads(missing: int) -> int:
    """h56 (R56, the owner's review of the live R55 decks: Biotech 219 of 820 checked, FMCG 111 of 209 on industry labels): how many
    companies' own descriptions the background check asks for at one check: PLACE_READS, or the companies still without one over
    DESCRIBE_CHECKS_TO_FINISH when that is more, at most PLACE_READS_MAX. Still bounded in time: one evidence_reader call (theme_check's
    EVIDENCE_BUDGET seconds, the sources' own rates: the Indian profile pages' per-minute limit, FILING_READS_PER_MINUTE annual reports);
    a read the time or a busy source leaves is owed to a later check. No AI call: a description is read from the company's own pages."""
    n = max(0, int(missing or 0))
    return min(PLACE_READS_MAX, max(PLACE_READS, -(-n // DESCRIBE_CHECKS_TO_FINISH)))


def describe_unplaced(region: str, out: dict, names: dict, kept: dict | None) -> list[str]:
    """R28 (the owner's review: IT services "How they earn is shown for only 6 of these 46 companies"): a description is kept only for the
    companies the AI added (their check reads it) and the largest DESCRIBE_MAX on the page, a few a view, so a small company the placement
    sends to the AI had no words of its own and no revenue model. Before the placement asks, the companies of the theme's industries it
    hasn't placed yet (largest first) with no kept description have their own page's description read once and kept in the shared store
    (evidence_reader): at most describe_reads a theme check, never for a placement already kept, no job of its own. The symbols read.
    h56 (R56, the owner's review of the live R55 FMCG deck: 98 description-verified, 111 kept on industry labels): after those, every other
    company of the map with no description looked for yet, largest first, in the same read: its own words, where a source has them, are
    what the membership check verifies it by (theme_data.evidence_state, membership_recheck) instead of its industry label."""
    kept = kept if isinstance(kept, dict) else {}
    done = set((kept.get("assign") or {}) if isinstance(kept.get("assign"), dict) else ())
    rest = [c for v in out.get("value_chain") or [] if v.get("official") and v.get("basis") in ("industry", "list") and not v.get("by_industry")
            for c in v.get("companies") or [] if c.get("ticker") and c["ticker"] not in done]
    if not any(not v.get("official") and v.get("layer") for v in out.get("value_chain") or []):
        rest = []                               # no layers of the map's own to place them in (theme_base.place_rest): none to place
    by_cap = lambda cs: sorted(cs, key=lambda c: (-(c.get("cap") or 0), c["ticker"]))     # noqa: E731
    first = {c["ticker"] for c in rest}
    others = by_cap({c["ticker"]: c for v in out.get("value_chain") or [] for c in v.get("companies") or []
                     if c.get("ticker") and c["ticker"] not in first}.values())
    # e54 (R54, the owner's review of the live R53 decks: Biotech's 564 and Software's 151 "not checked yet (no description of their own is
    # kept)" after several checks): the candidates were cut to the largest PLACE_MAX before the ones already described were passed over, so
    # once those had their words no company past them was ever read; the next ones without a description, largest first, are read
    missing = list(dict.fromkeys(c["ticker"] for c in by_cap(rest) + others if not _has_description(region, c["ticker"])))
    want = missing[:describe_reads(len(missing))]
    if want:
        try:
            evidence_reader(region, names)(want)
        except Exception as e:                  # a source busy: placed by the words it has, read on a later check
            print("theme: descriptions to place not read:", type(e).__name__, str(e)[:100])
    return want


# e57 (R57, the owner's review of the live R56 decks: Biotech 159 of 820 description-verified, Software 200 of 588): a theme's companies
# still without a description of their own were read only in its full check, at most once a day (the checked map is kept a day), within one
# EVIDENCE_BUDGET; a view of a theme whose check is in now also starts one more such read in the background (describe_more), no page
# waits on it, at most once in DESCRIBE_EVERY a theme, one at a time across every theme, DESCRIBE_BUDGET seconds, the sources' own rates.
DESCRIBE_EVERY = 3600
DESCRIBE_BUDGET = 90.0
_described_at: dict = {}                  # (market, theme) -> when its last such read started (bounded: cleared past VERDICT_KEEP)
_describe_gate = threading.Lock()


def describe_more(region: str, theme: str, m: dict, now: float | None = None) -> bool:
    """e57: on a view of a theme whose checked map is in, the next of its companies with no stored description are read in the background
    (describe_missing), at most once in DESCRIBE_EVERY a theme; THEME_DESCRIBE_MORE=0 turns it off (the tests' fake world). Whether one was
    started."""
    import os
    if os.environ.get("THEME_DESCRIBE_MORE", "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    now = time.time() if now is None else now
    k = (region, theme.lower())
    if now - _described_at.get(k, 0.0) < DESCRIBE_EVERY:
        return False
    if len(_described_at) > VERDICT_KEEP:
        _described_at.clear()
    _described_at[k] = now
    later(("describe-more",) + k, lambda: note_words(region, theme, describe_missing(region, m)), wait=0)
    return True


def describe_missing(region: str, m: dict, budget: float = DESCRIBE_BUDGET) -> list[str]:
    """e57: the map's companies with no description kept or looked for lately (_has_description), largest first, at most describe_reads of
    them, read from their own pages (evidence_reader: the profile page in India, the annual report first in the US, then the encyclopedia)
    within `budget` seconds and kept in the shared store; one such read at a time across every theme (another running: none). No AI call.
    The symbols asked."""
    if not _describe_gate.acquire(blocking=False):
        return []
    try:
        names = _map_names(m)
        cos = sorted({c["ticker"]: c for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}.values(),
                     key=lambda c: (-(c.get("cap") or 0), c["ticker"]))
        missing = [c["ticker"] for c in cos if not _has_description(region, c["ticker"])]
        # e57 (RC6): the theme's industry-peer candidates with no description read yet, so they can join on their own words
        missing += [t for t in theme_identity.peers_unread(m) if t not in missing and not _has_description(region, t)]
        names = {**{x["ticker"]: x.get("name") or x["ticker"] for x in (m.get("placements") or {}).get("peer_candidates") or []
                    if isinstance(x, dict) and x.get("ticker")}, **names}
        want = missing[:describe_reads(len(missing))]
        if want:
            try:
                evidence_reader(region, names, budget=budget)(want)
            except Exception as e:              # a source busy: read at a later view
                print("theme: descriptions not read:", type(e).__name__, str(e)[:100])
        return want
    finally:
        _describe_gate.release()


def _stored_evidence(region: str, sym: str) -> dict:
    try:
        got = db.json_value(db.get_setting(f"theme:evidence:{region}:{sym}"), {}) or {}
    except Exception:
        return {}
    return own_got(region, sym, got)[0]           # r66e: never another company's words


def reread_weak(region: str, out: dict, names: dict, kept: dict | None) -> list[str]:
    """Lane n2 (the outside review of the live R33 decks: TSMC and UMC left out of the foundry layer as "way of earning not shown", their
    descriptions stored before a 20-F's Item 4 was read): before the background check works the models out, the map's companies whose kept
    model is unknown or of low confidence and whose stored description is due a read again (thin_about) are read again once (evidence_reader:
    the annual report a few a minute, the rest owed to a later check), largest first, at most PLACE_READS a check. The symbols read."""
    kept = kept if isinstance(kept, dict) else {}
    models = kept.get("models") if isinstance(kept.get("models"), dict) else {}
    conf = kept.get("model_confidence") if isinstance(kept.get("model_confidence"), dict) else {}
    cos = sorted({c["ticker"]: c for v in out.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}.values(),
                 key=lambda c: (-(c.get("cap") or 0), c["ticker"]))
    want = []
    for c in cos:
        s_ = c["ticker"]
        if len(want) >= PLACE_READS:
            break
        got = _stored_evidence(region, s_)
        # e79 (LIVE15A-004/008, the live R77 REITs re-check: Essex Property Trust still in "Other" on its stored REIT tax sentences, e78's
        # BUSINESS_KEY 4 reader never run for it): words kept before the annual report reader of today are read again before the placement
        # whatever the company's kept model, so the rules of today place it on the words of today
        if reader_due(got, region):
            want.append(s_)
            continue
        if (models.get(s_) or "unknown") != "unknown" and conf.get(s_) != "low":
            continue
        # R37 (lane r2: 217 of the 255 companies of the 14 live maps with no model had no words read at all, the smaller ones a kept placement
        # never read): one never read is read too
        if not got.get("at") or thin_about(got, region):
            want.append(s_)
    if want:
        for s_ in want:
            EVIDENCE_CACHE.pop(f"theme:evidence:{region}:{s_}")
        try:
            evidence_reader(region, names)(want)
        except Exception as e:                  # a source busy: read on a later check
            print("theme: weak descriptions not read again:", type(e).__name__, str(e)[:100])
    return want


def chip_unsettled(about) -> bool:
    """R37: a chip company's stored words that say neither that it makes its chips in fabs of its own nor that others make them (fabless,
    foundries, outsourced): an encyclopedia line such as Texas Instruments' ("focus is on developing analog chips and embedded processors")
    reads as a designer's. Equipment, materials and design software makers are not asked."""
    t = str(about or "")
    return (bool(re.search(theme_check.SEMI_INDUSTRY, t, re.I)) and not re.search(f"{theme_check.FAB_OWN}|{theme_check.OUTSOURCED}|foundr", t, re.I)
            and not re.search(theme_check.NOT_DESIGNER, t, re.I) and not theme_check.chip_materials(t))


def read_chip_making(region: str, out: dict, kept: dict | None) -> list[str]:
    """R37 (lane r2, the live R35 Semiconductors deck: Texas Instruments "fabless", its encyclopedia words naming no fabs): before the
    background check works the models out, a US map company kept as a maker, a fabless designer or unknown whose stored words leave whether
    it owns fabs unsaid (chip_unsettled) has the opening of its latest annual report put first in its stored words (filed_business, the same
    few reads a minute; one still owed waits for a later check), once ("filed"), largest first. The symbols read."""
    if region != "US":
        return []
    kept = kept if isinstance(kept, dict) else {}
    models = kept.get("models") if isinstance(kept.get("models"), dict) else {}
    cos = sorted({c["ticker"]: c for v in out.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}.values(),
                 key=lambda c: (-(c.get("cap") or 0), c["ticker"]))
    done = []
    for c in cos:
        s_ = c["ticker"]
        if len(done) >= PLACE_READS:
            break
        got = _stored_evidence(region, s_)
        if (models.get(s_) or "unknown") not in ("fabless", "manufacturing", "unknown") or not got.get("about") or got.get("filed") \
                or not chip_unsettled(got["about"]):
            continue
        try:
            filed, owed = filed_business(region, s_)
        except Exception as e:                  # the SEC busy: read on a later check
            print("theme: annual report not read for a chip maker:", s_, type(e).__name__, str(e)[:100])
            break
        if owed:
            break
        key_ = f"theme:evidence:{region}:{s_}"
        new = {**got, "about": theme_check.kept_description(" ".join(x for x in (filed, got["about"]) if x)), "filed": True}
        try:
            db.set_setting(key_, json.dumps(new, ensure_ascii=False))
        except Exception as e:
            print("theme: chip maker's words not kept:", s_, str(e)[:100])
            break
        EVIDENCE_CACHE.pop(key_)
        done.append(s_)
    return done


def _facts_reader(region: str):
    """symbol -> {"industry", "segments", "filings", "business"}: what the app already keeps of how a company earns, beside its description (R26): the official
    industry path its page gave (kept with its description), the names of the segments its documents report (the company page's business read)
    and its filings' titles (own_filings); R27: the business read's summary, segment lines and customers (theme_check.business_text). Nothing is
    read from a source here."""
    def facts_of(sym):
        k = f"theme:evidence:{region}:{sym}"
        hit = EVIDENCE_CACHE.get(k)
        if hit is None:
            try:
                hit = db.json_value(db.get_setting(k), {}) or {}
            except Exception:
                hit = {}
        segs, business = [], ""
        try:
            from .. import deepdive
            # rel216: the stored reads under a bare symbol are Indian companies'; a US company of the same symbol (IEX: IDEX, and the Indian Energy
            # Exchange) took the Indian one's business. A US company's own read is under "US:" and the deck engine reads it (figures/readers.py);
            # here none, as before for every other US company: the rules that read these lines are written for Indian segment names
            b = (deepdive.stored(sym) or {}).get("business") or {} if region == "IN" else {}
            segs = [str(x.get("name")) for x in (b.get("segments") or []) if isinstance(x, dict) and x.get("name")]
            business = theme_check.business_text(b)          # R27: the business read's own lines (what it sells, to whom, how it earns)
        except Exception as e:
            print("theme: segments not read:", sym, type(e).__name__, str(e)[:100])
        # gl52 (R52): looked for in every source (its page, by symbol and BSE code, an encyclopedia, its annual report) and none found
        searched = bool((hit or {}).get("at") and not (hit or {}).get("about") and not (hit or {}).get("owed"))
        return {"industry": (hit or {}).get("industry") or "", "segments": segs, "filings": own_filings(region, sym), "business": business,
                **({"searched": True} if searched else {})}
    return facts_of


def _figures_reader(region: str):
    """v55 (R55): symbol -> {"revenue", "ebitda"} of a company's latest stored year (the theme's kept page facts, theme_library.FACTS, as the
    dive reads them; theme_data.company_row), {} when none is kept: what its stage is read from beside its words (theme_base.stage_moves).
    Nothing is read from a source here."""
    def figures_of(sym):
        try:
            hit = computed.get(theme_library.FACTS, [region, sym])
            r = theme_data.company_row(region, sym, (hit or {}).get("value")) if hit else None
        except Exception as e:
            print("theme: stored figures not read:", sym, type(e).__name__, str(e)[:100])
            r = None
        # r581: its net margin too, which the release gate checks for a bank or insurer (above 100%: a revenue line that is not the total)
        if r and r.get("revenue") is not None:
            return {"revenue": r.get("revenue"), "ebitda": r.get("ebitda"), "net": r.get("net")}
        # r65e (the live R64 Biotech deck: Erasca, Immunovant and Kodiak, pages read with a P/B and a return on equity and no revenue, as
        # a company before its first sale has none, sent to "Other" as "no figure stored"): a page whose figures hold no revenue but a
        # figure a median is taken of (theme_data.calc_record's rule) is a page read, "read"
        if r and any(r.get(k) is not None for k in theme_data.STAT_KEYS):
            return {"read": True}
        return {}
    return figures_of


def _no_ai(system: str, text: str) -> dict:
    raise AIError("Not asked while a page waits.")


def quick(region: str, theme: str, m: dict) -> dict:
    """The map before its checks are in, worked out with no AI call: every company of the theme's official industries (the curated table,
    the AI's pick kept from before, or the industries named like the theme), the AI's own placements shown as not yet confirmed, and the
    tailwinds and risks as general background until they are checked against dated headlines."""
    inds = theme_base.industries_for(region, theme, _rows(region), _no_ai, db.get_setting, db.set_setting,
                                     previous=lambda: previous_members(region, theme, m))          # p0ac
    m = theme_identity.resolve_identity(m, _rows(region))          # e57 (RC7)
    unconfirmed = lambda cos: [{**c, "verified": False} for c in cos or []]      # noqa: E731
    out = {**m, "value_chain": [{**v, "companies": unconfirmed(v.get("companies"))} for v in m.get("value_chain") or []],
           "sub_themes": [{**x, "companies": unconfirmed(x.get("companies"))} for x in m.get("sub_themes") or []]}
    out["placements"] = {"checked": False, "pending": len(_map_names(m)), "left_out": 0}
    out = theme_base.with_base(m, out, _rows(region), inds["industries"], listed_as, **_base_args(region, theme, inds))
    out = theme_identity.one_listing(out)                          # e57 (RC7)
    out = placed(region, theme, m, out, ask=None)                  # the answer kept with the map, else by the companies' words (no AI here)
    key = check_key(region, theme, m)
    claims = A.get("sector_claims", key) or _plain_claims(m)
    out["tailwinds"], out["risks"] = claims["tailwinds"], claims["risks"]
    out["placements"]["industries_by"] = inds["how"]
    return out


def previous_layers(region: str, theme: str, m: dict) -> dict:
    """R45 (lane tx2, the taxonomy regression guard): {symbol: its layer in the previous live read of this same map} (theme_changes'
    snapshot, kept when a checked read is stored), so a company leaves its previous layer only on evidence of the new one
    (theme_base.place_rest `previous`). {} for a theme read for the first time, or a snapshot of another map."""
    try:
        snap = (theme_changes.stored(region, m.get("_library") or theme) or {}).get("snap") or {}
        if not snap or int(float(snap.get("stamp") or 0)) != int(float(m.get("generated_at") or 0)):
            return {}
        layers = snap.get("layers") or []
        return {s_: layers[c[1]] for s_, c in (snap.get("cos") or {}).items()
                if isinstance(c, list) and len(c) > 1 and isinstance(c[1], int) and 0 <= c[1] < len(layers)}
    except Exception as e:
        print("theme: previous layers not read:", type(e).__name__, str(e)[:100])
        return {}


def previous_confirmed(region: str, theme: str, m: dict) -> dict:
    """t56 (R55 review): {symbol: "confirmed" (its own words were checked to show the theme's work, theme_changes' snapshot "why") or
    "member"} of the members of the previous live read of this same map, for theme_base.keep_confirmed. {} when none is stored.
    p0ac (the live Release 158 Air conditioners theme: its map lapsed and was written again, and nothing of the 7 members before was carried):
    when the snapshot is of another map (the map was written again), its members whose own words were checked to show the theme's work
    ("confirmed") still count, so the new map's check alone never removes them; a plain member of another map does not."""
    try:
        snap = (theme_changes.stored(region, m.get("_library") or theme) or {}).get("snap") or {}
        if not isinstance(snap.get("cos"), dict):
            return {}
        same = int(float(snap.get("stamp") or 0)) == int(float(m.get("generated_at") or 0))
        why = snap.get("why") if isinstance(snap.get("why"), dict) else {}
        got = {s_: "confirmed" if theme_base.CONFIRMED_SAID in str(why.get(s_) or "") else "member" for s_ in snap["cos"]}
        return got if same else {s_: x for s_, x in got.items() if x == "confirmed"}
    except Exception as e:
        print("theme: previous members not read:", type(e).__name__, str(e)[:100])
        return {}


def published_layers(region: str, theme: str, m: dict) -> dict:
    """p57 (R56 review, the placement contract): {symbol: its layer in the published version} of every member of the stored version of
    this same map (the dive's companies and every other member) and of each company a re-check under new placement rules removed on a
    check's answer alone (theme_changes.published_members), for theme_check.check_placements `held`, theme_base.keep_published and
    hold_published. {} for a theme read for the first time, or a snapshot of another map."""
    try:
        got = theme_changes.stored(region, m.get("_library") or theme) or {}
        snap = got.get("snap") or {}
        if not snap or int(float(snap.get("stamp") or 0)) != int(float(m.get("generated_at") or 0)):
            return {}
        return theme_changes.published_members(got)
    except Exception as e:
        print("theme: published members not read:", type(e).__name__, str(e)[:100])
        return {}


def held_groups(m: dict, published: dict, kept: dict | None) -> dict:
    """p57: {symbol: the map group of its published layer ("" when none of the map's)} of each published member the map names, for
    theme_check.check_placements `held` (a published member that passes the contract is not asked again)."""
    rename = theme_base.answer_renames(kept)
    groups = [v.get("layer") or "" for v in m.get("value_chain") or [] if not v.get("official")]
    named = {c.get("ticker") for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}
    return {s_: theme_base.published_group(lay, groups, rename) or "" for s_, lay in (published or {}).items() if s_ in named}


def off_before(region: str, theme: str, m: dict) -> dict:
    """d53 (R53): {symbol: [name, industry]} of the companies an earlier stored version of this theme dropped as another business
    (theme_changes.off_memory), whatever map it was of: a company's business doesn't change with the map. {} when none is stored."""
    try:
        return theme_changes.off_memory(theme_changes.stored(region, m.get("_library") or theme))
    except Exception as e:
        print("theme: earlier exclusions not read:", type(e).__name__, str(e)[:100])
        return {}


def moved_before(region: str, theme: str, m: dict) -> dict:
    """c54 (R53 review): {symbol: [from, to]} of the moves between layers the stored change log records (theme_changes.move_memory), the
    latest of each company's, so a company a re-check moved into a layer is judged on what that layer sells. {} when none is stored."""
    try:
        return theme_changes.move_memory(theme_changes.stored(region, m.get("_library") or theme))
    except Exception as e:
        print("theme: earlier moves not read:", type(e).__name__, str(e)[:100])
        return {}


def recent_moves(region: str, theme: str, m: dict) -> dict:
    """e85 (LIVE21A-009): {symbol: [from, to]} of the moves the stored log made in the last days under today's rules
    (theme_changes.recent_moves). {} when none is stored."""
    try:
        return theme_changes.recent_moves(theme_changes.stored(region, m.get("_library") or theme), theme_base.RULES)
    except Exception as e:
        print("theme: recent moves not read:", type(e).__name__, str(e)[:100])
        return {}


def moved_out(region: str, theme: str, m: dict) -> dict:
    """t56 (R55 review): {symbol: [from, to]} of the moves the one re-check that removed each layer the stored snapshot no longer has made
    out of it (theme_changes.lost_moves), so the taxonomy guard reads the version before exactly. {} when none is stored."""
    try:
        return theme_changes.lost_moves(theme_changes.stored(region, m.get("_library") or theme))
    except Exception as e:
        print("theme: moves out of lost layers not read:", type(e).__name__, str(e)[:100])
        return {}


def checked(region: str, theme: str, m: dict, wait: bool = False) -> dict:
    """The map as the page shows it, never waiting on the AI (LIVE3-001): the checked map when it is in; otherwise the checks are started
    in the background (`_check`) and the request gets the latest partly checked map, or the base with nothing checked yet (`quick`).
    `wait`: work the checks out here (an admin's blog draft)."""
    if m.get("_library"):                       # the theme library's stored read: checked already (theme_library.py)
        return with_caps(m, _rows(region))
    key = check_key(region, theme, m)
    hit = A.get("sector_checked3", key)
    if hit is None and wait:
        hit = _check(region, theme, m)
    if hit is None:
        later(("check",) + key, lambda: _check(region, theme, m))
        hit = A.get("sector_checked3", key) or A.get("sector_checking", key) or quick(region, theme, m)
    elif (hit.get("placements") or {}).get("checked"):
        hit = replaced_on_words(region, theme, m, key, hit)   # r572: words read since the check placed it: placed again, no AI
        describe_more(region, theme, hit)          # e57: its companies still without words of their own, read in the background
    return with_caps(hit, _rows(region))


# r572 (R57.2, Step 0 on the live R57.1 inputs: 70 companies in 13 themes placed on the words stored when the theme was checked, e.g. JMD
# Ventures "no description of its own" in the Media deck while its words were stored since by the background reads, describe_more): the
# checked map is kept a day, and words read after its check reached no placement until then. The map the placement read is kept (bounded,
# in memory: UNPLACED_KEEP themes), and a view of a theme whose companies had words read since its check places it again from it, with no AI
# (the kept answers only), at most once in REPLACE_EVERY a theme; the dive and the deck are keyed by it ("replaced")
UNPLACED_KEEP = 6
REPLACE_EVERY = 600
_unplaced: dict = {}                      # check key -> the map the placement read (with_base's output)
_words_since: dict = {}                   # (market, theme) -> how many of its companies had words stored since its last placement
_replaced_at: dict = {}


def keep_unplaced(key: tuple, out: dict) -> None:
    try:
        _unplaced.pop(key, None)
        _unplaced[key] = json.loads(json.dumps(out, default=str))
        while len(_unplaced) > UNPLACED_KEEP:
            _unplaced.pop(next(iter(_unplaced)))
        _words_since.pop((key[0], key[1]), None)
    except (TypeError, ValueError) as e:
        print("theme: map before placement not kept:", type(e).__name__, str(e)[:100])


def note_words(region: str, theme: str, asked) -> int:
    """r572: how many of the companies just asked for now have words of their own stored, added to the theme's count since its placement."""
    n = sum(1 for s_ in asked or [] if _stored_evidence(region, s_).get("about"))
    if n:
        k = (region, theme.lower())
        _words_since[k] = _words_since.get(k, 0) + n
        if len(_words_since) > VERDICT_KEEP:
            _words_since.clear()
    return n


def replaced_on_words(region: str, theme: str, m: dict, key: tuple, hit: dict, now: float | None = None) -> dict:
    """r572: the checked map placed again from the map its placement read when words were stored since for its companies (note_words),
    with no AI; the checked map as it is otherwise (nothing kept to place again, or placed again less than REPLACE_EVERY ago)."""
    k = (region, theme.lower())
    now = time.time() if now is None else now
    if not _words_since.get(k) or key not in _unplaced or now - _replaced_at.get(k, 0.0) < REPLACE_EVERY:
        return hit
    _replaced_at[k] = now
    if len(_replaced_at) > VERDICT_KEEP:
        _replaced_at.clear()
    try:
        out = placed(region, theme, m, json.loads(json.dumps(_unplaced[key])), ask=None)
    except Exception as e:
        print("theme: not placed again on new words:", type(e).__name__, str(e)[:100])
        return hit
    _words_since.pop(k, None)
    p = {**(hit.get("placements") or {}), **(out.get("placements") or {})}
    for x in ("industries_by", "unclassified", "checked", "timed_out"):
        if x in (hit.get("placements") or {}):
            p[x] = hit["placements"][x]
    p["replaced"] = int((hit.get("placements") or {}).get("replaced") or 0) + 1
    new = {**hit, **out, "placements": p, "tailwinds": hit.get("tailwinds"), "risks": hit.get("risks")}
    A.keep("sector_checked3", key, new, 24 * 3600)
    return new


# e82 (LIVE18A-003: the Semiconductors members table quoting Astera Labs “… headquartered in San Jose, California, is a fabless
# manufacturing company …” as "What it does, in its own words" while the dive below said "No description in its own words yet"; the fresh
# Quantum computing theme quoting Microsoft's encyclopedia sentence): one source of a company's own words for the members table, the dive, the
# public page and the deck: the words a page may quote (theme_base.quotable), read in the stored map's line too, served (a map stored before
# this keeps its line only while those words hold it, theme_data.carried_line's rule, for every company, its line written by the AI aside)
_WHATS: dict = {}


def own_whats(region: str, m: dict) -> dict:
    """e82: the map with each company's line ("what") kept only where the words a page may quote of its stored description hold it (or it has
    no stored description and the line itself is quotable); "" else. Read from storage only (one round trip a hundred), kept by the map's
    stamp for the next request."""
    vc = m.get("value_chain") or []
    lines = {c["ticker"]: str(c.get("what") or "") for v in vc for c in v.get("companies") or [] if c.get("ticker") and c.get("what")}
    if not lines:
        return m
    key = (region, str(m.get("sector") or ""), str(m.get("generated_at") or ""), str(m.get("checked_at") or ""), hash(tuple(sorted(lines.items()))))
    drop = _WHATS.get(key)
    if drop is None:
        about = kept_about(region)
        try:
            db.prefetch_settings([f"theme:evidence:{region}:{s_}" for s_ in lines if EVIDENCE_CACHE.get(f"theme:evidence:{region}:{s_}") is None])
        except Exception:
            pass
        drop = set()
        for s_, w in lines.items():
            try:
                raw = about(s_)
            except Exception:
                raw = None
            if theme_data.quoted_line(w, raw, region) != w:
                drop.add(s_)
        if len(_WHATS) > 64:
            _WHATS.clear()
        _WHATS[key] = drop
    if not drop:
        return m
    return {**m, "value_chain": [{**v, "companies": [{**c, "what": ""} if c.get("ticker") in drop else c for c in v.get("companies") or []]}
                                 for v in vc]}


def with_caps(m: dict, rows: list[dict]) -> dict:
    """The map's market values as the index has them now (LIVE3-003: a map kept for a day showed BDL at the 3 Nov close beside its own
    page's 4 Nov one): the index takes each page's newest close as the price job moves it (screens.note_price)."""
    caps = {r["symbol"]: r.get("market_cap") for r in rows or [] if r.get("symbol")}
    named = {r["symbol"]: r.get("name") for r in rows or [] if r.get("symbol") and r.get("name")}
    # LIVE6-007: a line that isn't the company's own words about its work (a filing's title, its name alone) is never served as them;
    # LIVE7A-025: the name with its apostrophe where the index's spelling keeps it
    named_c = lambda c: {**c, "name": theme_data.shown_name(c.get("name"), named.get(c.get("ticker")))} if c.get("name") else c      # noqa: E731
    own = lambda c: named_c({**c, "what": theme_base.shown_line(theme_base.own_words(c.get("what"), c.get("name") or ""), c.get("name") or "")}      # noqa: E731
                            if c.get("what") else c)          # (place182, RC6: shown_line)
    fix = lambda cos: [own({**c, "cap": caps[c["ticker"]]} if c.get("ticker") in caps else c) for c in cos or []]      # noqa: E731
    m = theme_check.claims_fit(m)                  # LIVE7A-013: a dated headline that isn't about the claim isn't shown beside it
    return {**m, "value_chain": [{**v, "companies": fix(v.get("companies"))} for v in m.get("value_chain") or []],
            "sub_themes": [{**x, "companies": fix(x.get("companies"))} for x in m.get("sub_themes") or []]}


def _check(region: str, theme: str, m: dict) -> dict:
    """The checks themselves: every company of the theme's official industries (theme_base.py), the AI's placements checked
    against the companies' own descriptions (a "no" moves a base company out of that layer, never out of the theme; an addition from
    another industry is left out), claims against dated headlines. A part that can't be checked right now (a source or the AI is busy) is
    left to the next run; after PENDING_GIVE_UP it is served as it stands, its companies not yet confirmed, and checked again two hours
    on, so the page never waits on one company for minutes (THEMES item 6: "1 company is still being checked" for over two minutes)."""
    key = check_key(region, theme, m)
    hit = A.get("sector_checked3", key)
    if hit is not None:
        return hit
    with _ai_gate:                                  # one check at a time: the sources and the AI are shared
        hit = A.get("sector_checked3", key)
        if hit is not None:
            return hit
        if len(VERDICTS) > VERDICT_KEEP:
            VERDICTS.clear()
        # e57 (RC7): a company the map names under a line the index doesn't list is the index's company, never a second member
        mi = theme_identity.resolve_identity(m, _rows(region))
        # p57: the placement contract: a published member that passes it is not asked again (held), and one the check still leaves out on
        # its answer alone goes back to its published group (keep_published), unless its own words contradict that group
        pub = published_layers(region, theme, m)
        kept_ans, _ = kept_placement(region, theme, m)
        missing = None
        if region == "US":
            try:
                missing = fill_us_industries()
            except Exception as e:
                print("theme: SEC codes not filled:", type(e).__name__, str(e)[:100])
        inds = _industries(region, theme, m)
        # r571e: the theme's largest companies have their own words read before the evidence check and the placement read them
        try:
            describe_top(region, mi, _rows(region), inds["industries"])
        except Exception as e:
            print("theme: largest companies' descriptions not read:", type(e).__name__, str(e)[:100])
        out = theme_check.check_placements(mi, evidence_reader(region, _map_names(mi)), _ask, theme, VERDICTS, held=held_groups(mi, pub, kept_ans))
        # r572 round 2: a company the check leaves out on one layer's answer has its own description read (stored, else its page) before the
        # placement decides whether that answer removes it (theme_base.layer_answer_removals): bounded, the one evidence read of the check
        try:
            gone_ = [x["ticker"] for x in (out.get("placements") or {}).get("dropped") or []
                     if isinstance(x, dict) and x.get("ticker") and x.get("said") in ("no", "unbacked") and not _has_description(region, x["ticker"])]
            if gone_:
                evidence_reader(region, {x["ticker"]: x.get("name") for x in (out.get("placements") or {}).get("dropped") or []
                                         if isinstance(x, dict) and x.get("ticker")})(gone_[:DROPPED_READS])
        except Exception as e:
            print("theme: left-out companies' descriptions not read:", type(e).__name__, str(e)[:100])
        # t56: a member of the previous version stays when this check's "yes" only lacked backing words (no evidence against it)
        out = theme_base.keep_confirmed(out, mi, previous_confirmed(region, theme, m))
        about_ = _about_reader(region, _map_names(mi), 0)
        out = theme_base.keep_published(out, pub, lambda s_: about_(s_), rename=theme_base.answer_renames(kept_ans))
        out = theme_base.with_base(mi, out, _rows(region), inds["industries"], listed_as, **_base_args(region, theme, inds))
        # e57 (RC6): a checked pick's industry peers above the theme's median market value considered, joining on their own stored words
        try:
            out = theme_identity.with_peers(out, _rows(region), kept_about(region), theme)
        except Exception as e:
            print("theme: industry peers not considered:", type(e).__name__, str(e)[:100])
        out = theme_identity.one_listing(out)          # e57 (RC7): one member per company, whatever lines the index lists it under
        keep_unplaced(key, out)                         # r572: what the placement read, so new words re-place it without the AI
        out = placed(region, theme, m, out, ask=_ask)
        claims = A.get("sector_claims", key)
        if claims is None:
            try:
                claims = theme_check.check_claims(m, _headlines(region), _ask)
                A.keep("sector_claims", key, {"tailwinds": claims["tailwinds"], "risks": claims["risks"]}, 24 * 3600)
            except AIError:
                claims = _plain_claims(m)
        out["tailwinds"], out["risks"] = claims["tailwinds"], claims["risks"]
        p = out["placements"]
        p["industries_by"] = inds["how"]
        if missing is not None:
            p["unclassified"] = missing              # US companies still without an industry on file (none of their SEC records read yet)
        done = p["checked"] and inds["how"] != "pending"
        if len(_pending_since) > VERDICT_KEEP:
            _pending_since.clear()
        if done:
            _pending_since.pop(key, None)
            # 3: the official-industry base (THEMES, 4 Nov); 2: placements re-checked after the 31 Oct fix
            A.keep("sector_checked3", key, out, 24 * 3600)
        elif time.time() - _pending_since.setdefault(key, time.time()) > PENDING_GIVE_UP:
            p["checked"], p["timed_out"] = True, p.get("pending") or 0
            _pending_since.pop(key, None)
            A.keep("sector_checked3", key, out, 2 * 3600, persist=False)     # checked again later, so not kept for everyone
        p["checked"] = p["checked"] and inds["how"] != "pending" or bool(p.get("timed_out"))
        if not p["checked"]:
            A.keep("sector_checking", key, out, 30 * 60)       # served while the next run goes on (LIVE3-001)
    with_descriptions(region, out, DESCRIBE_READS)             # a few more companies' own descriptions read for the next view
    return out


def _about_reader(region: str, names: dict, limit: int = DESCRIBE_READS):
    """symbol -> its stored description, or None: from memory or storage, and at most `limit` read from the company's own page per
    run (largest first), so a theme of hundreds fills in over a few views without a burst of reads."""
    reads = {"n": 0, "missed": 0}
    lock = threading.Lock()
    notes: dict = {}          # r68e: the opening of a stored description read as another company's, by symbol (unchecked_why)

    def about_of(sym):
        k = f"theme:evidence:{region}:{sym}"
        hit = EVIDENCE_CACHE.get(k)
        stale = None
        if hit is None:
            try:
                got = db.json_value(db.get_setting(k), {})
            except Exception:
                got = {}
            got, _ = own_got(region, sym, got, names.get(sym) or "")          # r66e: never another company's words
            if got.get("other") and not got.get("about"):
                notes[sym] = str(got["other"])
            if got.get("at") and not thin_about(got, region, names.get(sym) or ""):
                hit = got
                EVIDENCE_CACHE.set(k, hit, 6 * 3600)
            elif got.get("at") and company_text(got.get("about")):
                # d53 (R53, the owner's review of the live R52 Consumer retail deck: Suburban Propane, CDW, FirstCash and EZCORP, dropped as
                # another business since R40, back in the theme, and Chewy moved to "Other"): gl52's ABOUT_V 5 marked every US description
                # with no sentence of its own for a second read, and until that read was made (FILING_READS_PER_MINUTE across every theme)
                # the placement read none at all, so a company's own words, by which it was out of the theme or in its layer, were gone.
                # The stored words stand until the new read replaces them
                stale = got["about"]
        if hit is None:
            with lock:
                if reads["n"] >= limit:
                    reads["missed"] += 1
                    return stale
                reads["n"] += 1
            try:
                return (evidence_reader(region, names)([sym])[0].get(sym) or {}).get("about") or stale
            except Exception:
                return stale
        return hit.get("about") or own_filings(region, sym) or None         # no description: the lines of its own filings
    about_of.reads = reads
    about_of.other_of = lambda sym: notes.get(sym, "")
    return about_of


def kept_about(region: str):
    """symbol -> the company's whole stored description or None, for a dive (theme_data.sub_members): from memory or storage only, each
    looked up once a dive; the lines of its filings that stand in for a missing description are not its description."""
    return stored_words(_about_reader(region, {}, 0))


def stored_words(read):
    """harness184: symbol -> the company's whole stored description or None, from `read` (symbol -> what is stored for it, as _about_reader
    gives it: its description, or the lines of its own filings standing in for a missing one), each looked up once. The one reading of a
    stored description: production's (kept_about) and the golden harness's (tools/golden.GoldenSource, on a capture's stored descriptions),
    so an offline build reads a company's words exactly as the live one does."""
    seen: dict = {}
    raw: dict = {}

    def about(sym):
        if sym not in seen:
            got = read(sym) or ""
            raw[sym] = got
            seen[sym] = None if not got or got.startswith("From its own filings:") else got
        return seen[sym]

    def filed_only(sym) -> bool:
        """r58: whether all the company has stored is its own filings' titles (a filer of its own reports, no description of its own)."""
        about(sym)
        return str(raw.get(sym) or "").startswith("From its own filings:")
    about.filed_only = filed_only
    # r68e: the opening of its stored description read as another company's, when that is why it has none ("" else)
    other_of = getattr(read, "other_of", None)
    about.other_of = lambda sym: (about(sym), "" if seen.get(sym) or not callable(other_of) else other_of(sym))[1]
    return about


def with_descriptions(region: str, m: dict, reads: int = 0) -> dict:
    """The map with each official-industry company's own one-line description where it is known (theme_base.described). A request reads
    none itself (`reads` 0: a company page can be slow, LIVE3-001): the ones not stored yet are read in the background, DESCRIBE_READS a
    run, for the next view."""
    if m.get("_library"):                       # described already when it was kept
        return m
    want = set(theme_base.to_describe(m))
    read = _about_reader(region, {c["ticker"]: c.get("name") for v in m.get("value_chain") or [] for c in v.get("companies") or []}, reads)
    out = theme_base.described(m, lambda s: read(s) if s in want else None, region)
    if not reads and read.reads["missed"]:
        later(("describe", region, hash(tuple(sorted(want)))), lambda: with_descriptions(region, m, DESCRIBE_READS), wait=0)
    return out


# ---------- the dive ----------
def facts_piece(region: str, sym: str, fresh: bool = False) -> tuple[dict | None, float | None]:
    """(a company's stored page facts as themes use them, when they were kept): kept once for every theme in the shared store (kind
    "theme:facts"), so two themes with the same company read the same figures, and a Refresh of one theme (`fresh`: taken again from the
    company's stored page) gives the other its new figures too (dive_of: a theme's figures are worked out again when a company piece it
    used was refreshed). A company with no stored page: (None, None)."""
    R = _routes()
    if not fresh:
        hit = computed.get(theme_library.FACTS, [region, sym])
        if hit is not None and isinstance(hit.get("value"), dict):
            hit = {**hit, "value": refigured.withheld(hit["value"])}          # Release 261: never a figure today's rules read otherwise, till its page is built again
            # ex49 (R48, the outside review of the live R48 Chemicals deck: 4 net margins above EBITDA left out "pending lines" while the
            # company pages were being rebuilt to keep them, FACTS_VERSION 10): a piece kept from a page built before the current version is
            # taken again once its stored page has been rebuilt, so a theme reads the year's profit before tax, tax and other income as
            # soon as the page keeps them, with no Refresh
            # r581 (the live R58 Regional banks deck: Fifth Third $80 m, a 3,152.5% net margin, from a piece kept before R58's sector
            # schema, never taken again since FACTS_VERSION stayed 10): a bank's or insurer's piece whose net profit is above its revenue is
            # taken again from its stored page once that page no longer is (rebuilt: stock_pages.financial_mismatch); until then the dive
            # withholds that revenue (theme_data.company_row)
            from ..stock_pages import financial_mismatch
            if financial_mismatch(hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not financial_mismatch(page) and (page.get("v") or 1) >= (hit["value"].get("v") or 1):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
                return hit["value"], hit.get("at")
            # r60b (R60): a US financial filer's piece kept before its page kept its revenue's lines (stock_pages.basis_missing) is taken
            # again once the stored page keeps them, so the deck says its revenue basis; until then the deck says it is not stored
            from ..stock_pages import basis_missing, book_rule_behind, figure_rule_behind, figure_rule_due, revenue_part_due
            # e78: likewise a US piece whose revenue is below its net profit, kept from a page built before the principal revenue line was read
            # (Camden Property Trust's $13 m): taken again once its stored page is built with it
            if revenue_part_due(hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not revenue_part_due(page):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
            # Release 236: likewise a piece kept from before today's rules for EBITDA and capex, once its page is built under them
            # ov252 (BOX: 9.9% of EBITDA in a theme, its operating profit alone, beside a page that had been built again): a company of any size, as its
            # page is built again at its next opening whatever its size
            if figure_rule_behind(hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not figure_rule_behind(page):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
                if figure_rule_due(hit["value"]):
                    return hit["value"], hit.get("at")
            # round 38: likewise a US piece whose P/B is on the year's book value, once its page is built on the newest quarter's
            if book_rule_behind(hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not book_rule_behind(page):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
            # e79 (LIVE15A-017/008: Camden's $13 m kept in the theme's piece after its page was rebuilt to $1,574 m): a piece whose newest
            # year's revenue the company's page, as the screens' index has it now, gives otherwise for the same year is taken again
            if restated_since(region, sym, hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not restated_since(region, sym, page):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
                return hit["value"], hit.get("at")
            if basis_missing(hit["value"]) and callable(R.public_facts):
                page = R.public_facts(region, sym)
                if page and not basis_missing(page) and (page.get("v") or 1) >= (hit["value"].get("v") or 1):
                    kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
                    return page, (kept or {}).get("at")
                return hit["value"], hit.get("at")
            if (hit["value"].get("v") or 1) >= _facts_version() or not callable(R.public_facts):
                return hit["value"], hit.get("at")
            page = R.public_facts(region, sym)
            if not page or (page.get("v") or 1) <= (hit["value"].get("v") or 1):
                return hit["value"], hit.get("at")
            kept = computed.put(theme_library.FACTS, [region, sym], page, label=sym, region=region)
            return page, (kept or {}).get("at")
    f = R.public_facts(region, sym) if callable(R.public_facts) else None
    if not f:
        return None, None
    kept = computed.put(theme_library.FACTS, [region, sym], f, label=sym, region=region)
    return f, (kept or {}).get("at")


RESTATED_SHARE = 0.02            # e79: a newest year's revenue apart from its page's by more than this share (theme_changes.REVENUE_SHARE)


_SALES: dict = memguard.goes_with("screens index", {})          # mem100: region -> (the index rows it was made from, screens.version, the map)


def _index_sales(region: str) -> dict:
    """e79: {symbol: (revenue, year, unit)} of every company page as the screens' index has it now (each page's newest full year).
    mem100: made once for the index as it is (the same rows, unchanged since: screens.version), not once for each company a dive reads
    (facts_piece asked for every member: a 13,000-row map made 300 times for a 300-company theme). Read it, never change it."""
    from .. import screens
    rows = _routes().index_rows(region) or []
    mark = (screens.version(region), len(rows))
    hit = _SALES.get(region)
    if hit is not None and hit[0] is rows and hit[1] == mark:
        return hit[2]
    got = {x["symbol"]: (x.get("sales"), str(x.get("sales_year") or ""), x.get("sales_unit")) for x in rows
           if isinstance(x, dict) and x.get("symbol") and isinstance(x.get("sales"), (int, float)) and x["sales"] > 0}
    if screens.version(region) == mark[0]:             # mem253: never the rows of an index replaced meanwhile
        _SALES[region] = (rows, mark, got)
    return got


_MARGINS: dict = memguard.goes_with("screens index", {})        # Release 236: region -> (the index rows it was made from, screens.version, the map), as _SALES
MARGIN_MOVED = 1.0         # a page's EBITDA margin of the same year apart from the dive's row by more than this many points


def _index_margins(region: str) -> dict:
    """Release 236: {symbol: (EBITDA margin, year)} of every company page as the screens' index has it now."""
    from .. import screens
    rows = _routes().index_rows(region) or []
    mark = (screens.version(region), len(rows))
    hit = _MARGINS.get(region)
    if hit is not None and hit[0] is rows and hit[1] == mark:
        return hit[2]
    got = {x["symbol"]: (x["opm"], str(x.get("sales_year") or "")) for x in rows if isinstance(x, dict) and x.get("symbol") and isinstance(x.get("opm"), (int, float))}
    if screens.version(region) == mark[0]:
        _MARGINS[region] = (rows, mark, got)
    return got


def _apart(a, b) -> bool:
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > 0 and b > 0 and abs(a - b) > RESTATED_SHARE * max(a, b)


def restated_since(region: str, sym: str, f: dict | None, index: dict | None = None) -> bool:
    """e79: whether a stored page piece's newest full year gives a revenue the company's page, as the screens' index has it now, gives
    otherwise for the same year in the same unit (the page rebuilt since: a restated revenue, Camden's principal line)."""
    if not isinstance(f, dict):
        return False
    i = (index if index is not None else _index_sales(region)).get(sym)
    years = [y for y in f.get("years") or [] if isinstance(y, dict) and str(y.get("year") or "").strip().upper() != "TTM"]
    if not i:
        return False
    # data100 (the deck audits: SpiceJet and Tata Elxsi rows of dashes, "no figures", while their pages show five years): a piece kept from a
    # page built before it had a year of revenue (R56: the stale consolidated page picked), or whose newest year is older than the page's
    # newest now, is behind its page, rebuilt since: taken again
    sold = [y for y in years if theme_data.num(y.get("sales")) is not None]
    if not sold or newer_year(i[1], sold[-1].get("year")):
        return True
    y = years[-1]
    return str(y.get("year") or "")[:20] == i[1] and (f.get("unit") or None) == i[2] and _apart(theme_data.num(y.get("sales")), i[0])


_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def newer_year(a, b) -> bool:
    """data100: whether year label `a` ("Mar 2026") ends after year label `b` ("Mar 2025"); False when either can't be read."""
    def at(label):
        m = re.match(r"^\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{4})\b", str(label or ""))
        return (int(m.group(2)), _MONTHS.get(m.group(1).lower(), 0)) if m and m.group(1).lower() in _MONTHS else None
    x, y = at(a), at(b)
    return bool(x and y and x > y)


def recent_year(label, today=None) -> bool:
    """data100: whether a year label ends within the 15 months a row's figures are shown for (stock_pages.figures_stale's window)."""
    from datetime import date as _d
    t = today or _d.today()
    m = t.month - 15
    y = t.year + (m - 1) // 12
    m = (m - 1) % 12 + 1
    return newer_year(label, f"{('jan feb mar apr may jun jul aug sep oct nov dec'.split())[m - 1].title()} {y}")


def pages_restated(region: str, dive: dict) -> list[str]:
    """e79 (LIVE15A-017/006: the REITs dive kept with Camden's $13 m, "Figures restated ... 13 -> 1,574" in its own log): the companies of a
    kept dive whose row's revenue the company's page, as the screens' index has it now, gives otherwise for the same year in the same unit;
    the dive is worked out again for them (dive_of), its pieces taken again from the rebuilt pages (facts_piece, restated_since)."""
    idx, margins = _index_sales(region), _index_margins(region)
    out = []
    for b in (dive or {}).get("layers") or []:
        for c in b.get("companies") or []:
            i = idx.get(c.get("symbol")) if isinstance(c, dict) else None
            if i and not c.get("fx") and c.get("unit") == i[2] and str(c.get("year") or "")[:20] == i[1] and _apart(c.get("revenue"), i[0]):
                out.append(c["symbol"])
            # data100: a row with no revenue, or an older newest year, whose page has a newer year of revenue now (restated_since)
            elif i and not c.get("delisted") and (c.get("revenue") is None and not c.get("year") and recent_year(i[1])
                                                  or newer_year(i[1], c.get("year"))):
                out.append(c["symbol"])
            # Release 236: the same year's EBITDA margin worked out again on its page (a US filer's whole depreciation and amortisation)
            elif (g := margins.get(c.get("symbol"))) and g[1] == str(c.get("year") or "")[:20] and isinstance(c.get("ebitda"), (int, float)) \
                    and abs(c["ebitda"] - g[0]) > MARGIN_MOVED:
                out.append(c["symbol"])
    return sorted(set(out))


def _facts_version() -> int:
    from ..stock_pages import FACTS_VERSION
    return FACTS_VERSION


def pages_rebuilt(region: str, dive: dict) -> list[str]:
    """ex49 (R48): the companies of a kept dive whose checked figure was reconciled on a stored page built before the year's lines were
    kept (its record's bridge "unkept": profit before tax, tax rate) and whose stored page now keeps them (rebuilt at the current
    FACTS_VERSION): the dive is worked out again for them (dive_of), so the reconciliation uses the lines. Only those few pages are read."""
    R = _routes()
    if not callable(R.public_facts):
        return []
    syms = sorted({x.get("symbol") for x in ((dive or {}).get("checks") or {}).get("states") or []
                   if {"pbt", "tax_pct"} & set(((x.get("bridge") or {}).get("unkept")) or []) and x.get("symbol")})
    out = []
    for s_ in syms:
        try:
            f = R.public_facts(region, s_) or {}
        except Exception:
            continue
        # rebuilt, and its years keep the lines (never a page whose rebuild still lacks them: the dive would be worked out on every read)
        if (f.get("v") or 1) >= _facts_version() and any(isinstance(y, dict) and ("pbt" in y or "tax_pct" in y) for y in f.get("years") or []):
            out.append(s_)
    return out


def pieces_moved(region: str, pieces: dict) -> bool:
    """Whether a company piece a stored dive used ({symbol: when kept}) has been kept again since (another theme's Refresh)."""
    if not pieces:
        return False
    ix = computed.index(theme_library.FACTS)["entries"]
    return any(float((ix.get(computed.hkey([region, s])) or {}).get("at") or 0) > float(at or 0) for s, at in pieces.items())


def prime(region: str, symbols) -> None:
    """us211 (the live US software build: each company's page facts, words, document read, sector figures, filed lines and corporate actions
    read one round trip each, a US company's missing ones two): the stored reads a dive and an engine build make of these companies, read
    some hundreds in one call for the rest of the request or the job's `db.reading` block (outside one, nothing). Never raises."""
    from .. import corp_actions, deepdive, report_card, shareholders
    from ..company_engine.figures import results_xbrl
    from . import kpi_collect
    try:
        syms = sorted({str(s) for s in symbols if s})
        keys = [f"theme:evidence:{region}:{s}" for s in syms if EVIDENCE_CACHE.get(f"theme:evidence:{region}:{s}") is None]
        keys += [deepdive._key(s) for s in syms] + [f"{corp_actions.HIST}{region}:{s.upper()}" for s in syms]
        keys += computed.rows_of(theme_library.FACTS, [[region, s] for s in syms])
        keys += computed.rows_of(sector_metrics.KIND, [sector_metrics.key(region, s) for s in syms])
        keys += computed.rows_of(results_xbrl.KIND, [[region, s] for s in syms])
        if region == "US":
            keys += [deepdive._key(f"US:{s}") for s in syms]
        else:
            keys += [shareholders.KEY + s for s in syms] + [report_card._key(s) for s in syms] + kpi_collect.keys_of(syms)
        db.prefetch_settings(keys)
    except Exception as e:                      # only a head start: each is then read as it is asked for
        print("theme: companies not read together:", region, type(e).__name__, str(e)[:120])


def sources(region: str, theme: str, fresh: bool = False):
    """The stored readers a dive uses, each on the market it is for. Companies' facts come from the shared pieces (facts_piece), taken
    again from their stored pages when `fresh` (a Refresh); the pieces used are on the result's `pieces`."""
    from .. import corp_actions, deals, redflags, report_card, results, shareholders
    R = _routes()
    today = datetime.now(R.IST).date() if region == "IN" else datetime.now(timezone.utc).date()
    hist_key = f"theme:hist:{region}:{theme_data.slug(theme)}"

    def history(_, point):
        try:
            pts = db.json_value(db.get_setting(hist_key), [])
        except Exception:
            pts = []
        pts = [p for p in pts if isinstance(p, dict) and p.get("d")]
        if point.get("pe") is not None and (not pts or (date.fromisoformat(point["d"]) - date.fromisoformat(pts[-1]["d"])).days >= 6):
            pts = (pts + [point])[-HISTORY_KEEP:]
            try:
                db.set_setting(hist_key, json.dumps(pts, separators=(",", ":")))
            except Exception as e:
                print("theme: history not kept:", str(e)[:100])
        return pts

    peer_key = f"theme:peers:{region}:{theme_data.slug(theme)}"

    def peer_history(_, point):
        """R35: the theme's peer median P/E of each run that differs from the one before (its close, the median, how many peers), the last
        theme_data.PEER_RUNS of them, this run last: what theme_data.peer_moved sets this run against."""
        try:
            pts = db.json_value(db.get_setting(peer_key), [])
        except Exception:
            pts = []
        pts = [p for p in pts if isinstance(p, dict) and p.get("d") and p.get("peers")]
        if not pts or (pts[-1].get("d"), pts[-1].get("peers")) != (point.get("d"), point.get("peers")):
            pts = (pts + [point])[-theme_data.PEER_RUNS:]
            try:
                db.set_setting(peer_key, json.dumps(pts, separators=(",", ":")))
            except Exception as e:
                print("theme: peer medians not kept:", str(e)[:100])
        return pts

    cohort_key = f"theme:cohort:{region}:{theme_data.slug(theme)}"

    def cohort_history(_, point):
        """q1: the theme's layer cohorts (who was in each layer's calculations) of each run whose cohorts differ from the one before, the last
        theme_data.COHORT_RUNS of them, this run last: what theme_data.cohort_drops sets this run against."""
        try:
            pts = db.json_value(db.get_setting(cohort_key), [])
        except Exception:
            pts = []
        pts = [p for p in pts if isinstance(p, dict) and p.get("d") and isinstance(p.get("layers"), dict)]
        if not pts or pts[-1].get("layers") != point.get("layers"):
            pts = (pts + [point])[-theme_data.COHORT_RUNS:]
            try:
                db.set_setting(cohort_key, json.dumps(pts, separators=(",", ":")))
            except Exception as e:
                print("theme: layer cohorts not kept:", str(e)[:100])
        return pts

    def card(sym, row):
        stored = report_card.stored(sym) if region == "IN" else None
        if not stored or not row:
            return None
        nums = {"years": [report_card.kept_year(y, False) for y in row["years"]],
                "quarters": [], "fye": 3, "bank": row.get("bank"), "unit": row.get("unit") or "₹ crore"}
        return report_card.view(stored, nums, today)

    def segments(sym):                    # the business segments the company's documents report, when they were read (is_diversified)
        from .. import deepdive
        return ((((deepdive.stored(sym) or {}).get("business") or {}).get("segments")) or None) if region == "IN" else None     # rel216: never another market's

    def red(symbols, frm, to):
        return redflags.listing(region, frm=frm.isoformat(), to=to.isoformat(), symbols=symbols, size=200, today=today)["items"]
    pieces: dict = {}
    closes: dict = {}

    def facts(sym):
        f, at = facts_piece(region, sym, fresh)
        if at:
            pieces[sym] = at
        if not closes:                  # LIVE7A-003: each company at the newest close the index has for it (the price job's)
            closes.update({r["symbol"]: r for r in R.index_rows(region) or [] if isinstance(r, dict) and r.get("symbol")} or {"": {}})
        # e77: a company put under a new holding company named as its reporting registrant, as its stock page is, though the piece was
        # kept before its page kept the registrant (theme_data.member_name)
        from ..stock_pages import with_reporting_name
        return theme_data.at_close(with_reporting_name(region, sym, f), closes.get(sym), region, sym)
    src = theme_data.Sources(
        today, facts=facts, index_rows=lambda: R.index_rows(region),
        shareholding=(lambda s: shareholders.company(s)) if region == "IN" else (lambda s: None),
        insider_buys=(lambda: deals.buys().get("buys") or {}) if region == "IN" else (lambda: {}),
        results=lambda a, b, s: results.between(region, a, b, s), actions=lambda a, b, s: corp_actions.between(region, a, b, s),
        red_flags=red, card=card, history=history, segments=segments, peer_history=peer_history, cohort_history=cohort_history,
        corp_history=lambda s: corp_actions.history(region, s, None, fetch=False),
        metrics=sector_metrics.reader(region, fresh),           # R23: filed sector figures, read once and kept for everyone
        about=kept_about(region),                               # R35: the stored descriptions only (nothing is read from a page)
        passages=sector_ops.passages_reader(region, today=today),   # m53: sector operating measures from the stored filings index only
        listed=listed_reader(region, today))                    # fix98: the market's current list of companies (members no longer listed)
    src.pieces = pieces
    src.prime = lambda syms: prime(region, syms)          # us211: the companies' stored reads made together (db.reading)
    return src


def listed_reader(region: str, today):
    """fix98: the market's current list of companies for a dive (theme_listed.reader): the SEC's tickers the SEC feed keeps a day (US), the
    company pages' day's list with the BSE-only companies' trading symbols (India). Nothing is read here but what the app keeps."""
    from . import theme_listed

    def sec_tickers():                   # the copy the SEC feed keeps (read by the daily list of companies and the filings): never read here
        from .. import main
        return main.sec_feed.cache.get("tickers")

    def kept():
        return db.json_value(db.get_setting(f"stocks:list:{region}"), {})

    def bse():
        return db.json_value(db.get_setting("audit:bse-only"), {})
    return theme_listed.reader(region, today, sec_tickers=sec_tickers, kept=kept, bse=bse)


# Release 236: what a company's row holds for the decks, the workbook and the checks alone, which no page reads: a quarter of US Biotech's 3.3 MB
# answer, prepared and sent on every view (the page waited 4.6 s for it on a phone)
WEB_UNREAD = frozenset({"years", "sector_src", "verify", "capital_missing", "sector_as_of", "sector_end", "rev_line", "held"})


def _row_for_page(c: dict) -> dict:
    """A company's row without what no page reads, its name as the company writes it (ov r1: a theme stored before the rule kept "Asml", "Kla" and "Axt")."""
    from .. import stock_pages
    return {**{k: v for k, v in c.items() if k not in WEB_UNREAD}, **({"name": stock_pages.as_written(c["name"])} if isinstance(c.get("name"), str) else {})}


def for_page(dive: dict) -> dict:
    """The dive as the page gets it: every company's row without WEB_UNREAD (frontend unit/r236.test.mjs holds the page to that). The kept dive
    itself is not changed. No part that holds companies says that none are placed there (theme_kinds.described, the map's own rule: a kept dive still
    carried the line the map had left out, 30 Dec 2026)."""
    from .theme_kinds import described
    dive = {k: v for k, v in dive.items() if k != "engine_not_ready"}         # ov252: why no build passes is Admin's (codes, an error's type), never a reader's
    layers = dive.get("layers")
    if not isinstance(layers, list):
        return dive
    return {**dive, "layers": described([{**x, "companies": [_row_for_page(c) if isinstance(c, dict) else c for c in x["companies"]]}
                               if isinstance(x, dict) and isinstance(x.get("companies"), list) else x for x in layers])}


@router.get("/theme-dive")
def theme_dive(q: str, region: str = "IN", refresh: bool = False, profile=Depends(current_profile), kept: bool = False):
    """S4 (Release 225): `kept`: only for a theme that is mapped already, asked beside the page's first read (/sector) and not after it; one that
    isn't mapped yet answers "preparing" at once, so nothing is mapped or counted twice, and the page asks again when its map is in.

    The theme's figures. R19: kept for everyone in the shared store (dive_of) and served until a Refresh; a Refresh just after the
    theme's own Refresh (its new map) is part of that one and isn't counted again."""
    R = _routes()
    if kept and not refresh and theme_library.stored(R.region_of(region), q) is None and theme_library.older(R.region_of(region), q) is None:
        return preparing("This theme's map comes first.")
    r, theme, m, _ = R.theme_map(profile, region, q)
    m = with_descriptions(r, checked(r, theme, m))
    by = None
    state = "done"
    if refresh:
        entry = (computed.index(theme_library.DIVE).get("entries") or {}).get(computed.hkey(dive_key(r, theme, m)))
        state = "go" if entry is None else computed.refresh_gate(profile, "theme:dive", entry.get("at"))
        if state == "go":
            state, by = "done", computed.plan_word(profile)
        else:
            refresh = False
    said = refresh or state != "done"
    ready_key = _ready_key(r, theme, m, profile) if BEHIND_ON and not said else ()
    if (ready := _ready_answer(ready_key, lambda: _answer_of(r, theme, m, profile, ready_key), late=bool(m.get("_older")))) is not None:
        return ready
    try:
        return _answer_of(r, theme, m, profile, ready_key, refresh=refresh, by=by, state=state if said else None)
    except Preparing as e:                     # us211: its first page is being made: said at once, the page asks again
        return preparing(str(e))


def _answer_of(r: str, theme: str, m: dict, profile: dict | None, ready_key: tuple, refresh: bool = False, by: str | None = None, state: str | None = None):
    """The theme page's whole answer, worked out, and kept as it is sent for the next reader (`ready_key`)."""
    from .theme_kinds import said_plainly
    kept_dive = page_dive(r, theme, m, profile, refresh=refresh, by=by)
    dive = said_plainly(for_page(kept_dive), m)     # rel236: no part named only by how its companies earn, in what changed too
    out = _routes().ok({**dive, "refresh_state": state} if state is not None else dive)
    if ready_key and state is None and not kept_dive.get("checking"):
        _keep_ready(ready_key, kept_dive, out)
    return out


# Release 236 (the live US Biotech page: 2 to 2.8 s before the first byte, nearly all of it unpacking, checking and writing out the same 3 MB
# again for every reader): the answer itself is kept, compressed, for the themes read last, for as long as the page it was made from is the
# one stored. Release 266 (1 Jan 2027: 7 to 10 s on a busy server, and never kept for a page waiting to be made again, nor for one not read
# in a quarter of an hour): such a page is answered from it too, said to be "updating" when it is, and looked at again behind the reader.
_READY: OrderedDict = OrderedDict()
_READY_LOCK = threading.Lock()
READY_KEEP = 24                # themes, about 0.4 MB each at most
LOOK_AGAIN = 60.0              # seconds between two looks behind the readers of a page that is waiting to be made again


def _ready_key(r: str, theme: str, m: dict, profile: dict | None) -> tuple:
    from ..theme_engine import plan_gate, serve, served
    tid = serve.theme_id(theme, m)
    at = served.stamp(r, tid)
    return (r, tid, plan_gate.allowed(profile), serve.served_mode(r, tid), served.code(), computed.hkey(dive_key(r, theme, m)), at) if at else ()


def _ready_answer(key: tuple, again, now: float | None = None, late: bool = False):
    """The answer kept under `key`, or None. `again()` works it out anew: behind the reader, when the page is known to be behind (`late`, its
    figures or a newer close), or was not looked at for LOOK_EVERY seconds."""
    from fastapi import Response

    from ..theme_engine import served
    hit = _READY.get(key[:3]) if key else None
    now = time.time() if now is None else now
    if hit is None or hit["key"] != key:
        return None
    late = late or key[:2] in served._due or priced_mark(key[0], hit["syms"])[0] > hit["as_of"]
    with _READY_LOCK:
        if key[:3] in _READY:
            _READY.move_to_end(key[:3])
    body = zlib.decompress(hit["z"])
    if now - hit["at"] > LOOK_AGAIN and (late or hit["updating"] or now - _looked.get(key[:2], 0.0) > served.LOOK_EVERY):
        hit["at"] = now

        def look():
            try:
                again()
            except Preparing:                 # it may not be shown any more: the next reader is told the new one is being made
                with _READY_LOCK:
                    _READY.pop(key[:3], None)
        later(("theme-look",) + key[:3], look, wait=0)
    if late and not hit["updating"] and body[:1] == b"{":
        body = b'{"updating":true,' + body[1:]
    return Response(content=body, media_type="application/json")


def _keep_ready(key: tuple, dive: dict, out) -> None:
    body, as_of = getattr(out, "body", None), str(dive.get("as_of") or "")[:10]
    if not body or not as_of:
        return
    hit = {"key": key, "as_of": as_of, "z": zlib.compress(body, 6), "updating": bool(dive.get("updating")), "at": time.time(),
           "syms": [c.get("symbol") for b in dive.get("layers") or [] for c in b.get("companies") or [] if isinstance(c, dict)]}
    with _READY_LOCK:
        _READY[key[:3]] = hit
        _READY.move_to_end(key[:3])
        while len(_READY) > READY_KEEP:
            _READY.popitem(last=False)


@router.get("/theme-dive/placement-inputs")
def placement_inputs(q: str, region: str = "IN", profile=Depends(current_profile)):
    """R39 (the owner, after Releases 37-38: fixes proven on replays of the live maps did not hold on the live site, whose placement reads
    stored descriptions and a kept answer the replays did not have): for the owner only, what the placement of a theme's checked map reads,
    as stored, so a rule change can be replayed on exactly that. The checked map (its layers and companies, each with its model and whether
    the split moved it), the kept answer and the rules version it was kept under, and each company's stored description as the placement
    reads it. Read-only: nothing is asked of the AI and nothing is read from a page."""
    from .. import admin
    if not admin.is_admin(profile):
        err(403, "forbidden", "This is for the site's owner.")
    R = _routes()
    r, theme, m, _ = R.theme_map(profile, region, q)
    hit = checked(r, theme, m)
    names = {c["ticker"]: c.get("name") for v in hit.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}
    # r572 (the live R57.1 inputs carried no words for the companies the map's check left out, which the placement reads to decide whether
    # a layer's "no" removes them: theme_base.layer_answer_removals): those companies' stored words and facts too
    for x in ((hit.get("placements") or {}).get("dropped") or []) + ((hit.get("placements") or {}).get("layer_no") or []):
        if isinstance(x, dict) and x.get("ticker"):
            names.setdefault(x["ticker"], x.get("name"))
    about = _about_reader(r, names, 0)                    # stored descriptions only, as placed() reads them
    kept, version = kept_placement(r, theme, m)
    # R45 (lane tx2): also the previous live layers the placement reads (theme_base.place_rest `previous`) and each company's stored facts
    # (its official industry path, segments, filings' titles and business read: the live Release 45 Utilities placement could not be
    # replayed exactly without them), so a replay feeds exactly what the placement read
    facts, figures = _facts_reader(r), _figures_reader(r)
    return R.ok({"region": r, "theme": theme, "rules": theme_base.RULES, "generated_at": m.get("generated_at"), "kept_version": version,
                 "kept": kept, "placements": hit.get("placements"), "value_chain": hit.get("value_chain") or [],
                 "evidence": {s_: about(s_) for s_ in sorted(names)}, "previous": previous_layers(r, theme, m),
                 "off_before": off_before(r, theme, m),        # d53: the companies an earlier version dropped as another business
                 "moved_before": moved_before(r, theme, m),    # c54: the moves the stored change log records
                 "moved_out": moved_out(r, theme, m),          # t56: the moves of the re-check that removed each layer the snapshot lost
                 "published": published_layers(r, theme, m),   # p57: every published member's layer (the placement contract)
                 "facts": {s_: facts(s_) for s_ in sorted(names)},
                 # v55: each company's latest stored revenue and EBITDA margin, as the placement reads its stage (theme_base.stage_moves)
                 "figures": {s_: f for s_, f in ((s_, figures(s_)) for s_ in sorted(names)) if f}})


def dive_key(r: str, theme: str, m: dict) -> list:
    """A dive's key in the shared store: the market, the stored theme's name (or the search's normalised one), the map's time, how many
    companies are placed and described, and the rules' version."""
    # e82 (LIVE18A-010: Semiconductors, REITs and Software dives "the new read is being worked out" 97-102 minutes after the merge, the
    # re-check done, with 25-51 companies at an earlier close): the count of described companies is of the whole map, never of the figures'
    # window, which follows each close's market values, so the key the re-check kept a dive under is the key the page reads after a price
    # moves a company across the window's edge
    said = sum(1 for v in m.get("value_chain") or [] if v.get("official") for c in v.get("companies") or [] if c.get("what"))
    return [r, m.get("_library") or theme_library.normalise(theme, r), int(float(m.get("generated_at") or 0)),
            (m.get("placements") or {}).get("placed"), said, theme_base.RULES, f"sm{sector_metrics.VERSION}", f"td{theme_data.DIVE_TEXT}"] \
        + ([f"rp{(m.get('placements') or {})['replaced']}"] if (m.get("placements") or {}).get("replaced") else []) \
        + theme_metal.mark(m.get("sector") or theme)     # r572; metal250


def requeue(r: str, dive: dict) -> None:
    """R29: a kept dive still waiting for filed figures queues them again (the worker drops a read that fails, e.g. the exchange busy, and a
    kept dive is only worked out again once one of them is stored, so a dropped read left the dive short until a Refresh: the live R27 Banks
    deck's 7 of 19). The queue skips one already queued or stored; nothing is queued with no source set up."""
    fams = dive.get("metrics_families") or {}
    for s_ in dive.get("metrics_pending") or []:
        if fams.get(s_) and (p_ := sector_metrics.stored(r, s_)) is not None and not sector_metrics.current_piece(p_):
            sector_metrics.queue(r, s_, fams[s_], again=True)          # r69e: one waiting for a re-read of its stored piece
        elif fams.get(s_):
            sector_metrics.queue(r, s_, fams[s_])


def figures_waiting(dive: dict) -> int:
    """How many companies' filed sector figures a dive is still waiting for (R29: part of a kept deck's key, so a deck made while they are
    being read is made again once they are in, never kept for the day with a smaller sample)."""
    return len(dive.get("metrics_pending") or [])


REPRICE_EVERY = 10 * 60          # seconds between two rebuilds of a kept dive for companies moved to the same newer close


def priced_mark(region: str, symbols) -> list:
    """[the newest close the index has for any of the companies, how many of them are still at an earlier one] (LIVE7A-003)."""
    R = _routes()
    idx = {x["symbol"]: str(x.get("price_at") or "")[:10] for x in R.index_rows(region) or [] if isinstance(x, dict) and x.get("symbol")}
    days = [idx[s_] for s_ in symbols if idx.get(s_)]
    top = max(days, default="")
    return [top, sum(1 for d in days if d < top)]


def prices_moved(region: str, kept: dict) -> bool:
    """Whether a kept dive's prices are behind the index's (LIVE7A-003: a dive is kept "however old" until a Refresh, so the live Automotive
    page said "prices to 6 Nov" on 12 Nov): a newer close for any of its companies, or (at most every REPRICE_EVERY) more of them at it."""
    value = kept.get("value") or {}
    mark = priced_mark(region, list((value.get("pieces") or {}).keys()))
    was = value.get("priced")
    if not isinstance(was, list) or len(was) != 2:
        return bool(mark[0]) and mark[0] > str((value.get("dive") or {}).get("as_of") or "")[:10]
    if mark[0] != was[0]:
        return mark[0] > was[0]
    return mark[1] < was[1] and time.time() - _at_seconds(kept.get("at")) > REPRICE_EVERY


def _at_seconds(at) -> float:
    try:
        return datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        try:
            return float(at)
        except (TypeError, ValueError):
            return 0.0


def membership_check(theme: str, m: dict, fm: dict, dive: dict, before: dict | None, about, today, region: str = "") -> dict:
    """e54 (R54, the owner's review of the live R53 decks: Biotech "564 still not checked", Software 488, after several checks: the companies
    whose membership was checked were always the figures' window, every one the AI named and then the largest by market value, so the
    check never moved on): the companies outside that window checked so far, earlier stored reads' (the snapshot's "ev") and this read's
    next theme_data.membership_step, each with its evidence state; with how many are checked of the theme's companies after each stored
    read ("history", the snapshot's "ev_hist" and this read's point). {"outside": {symbol: state}, "checked", "total", "history", "step",
    "rechecked"}.
    h56 (R56, the owner's review of the live R55 decks): every point of the history is the evidence tally's (theme_data.checked_tally, the
    one the deck says the members by state from: Payments' "19 of 20 (95%)" sat beside "100% → 100%", the old point counting the window's
    companies not checked), with its description-verified count; a point kept before, without the tally's counts, is left out. The step
    grows with the companies not checked yet (theme_data.membership_step), and a company kept on a label is checked again once its own
    description is stored (theme_data.membership_recheck)."""
    before = before if isinstance(before, dict) else {}
    every = {c["ticker"] for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}
    window = dive.get("evidence") or {}
    kept = {s_: theme_changes.EV_STATE.get(x, x) for s_, x in (before.get("ev") or {}).items()
            if s_ in every and s_ not in window and theme_changes.EV_STATE.get(x, x) in theme_data.EVIDENCE_STATES}
    total = (m.get("placements") or {}).get("total") or (dive.get("coverage") or {}).get("placed") or len(every)
    counts = theme_data.evidence_counts(window)
    step = theme_data.membership_step(theme_data.checked_tally(counts, kept, total)["total"])
    new, again, kept0 = {}, {}, dict(kept)
    try:
        words = theme_data.theme_words(fm, theme_data.theme_name(theme, fm))      # r68e: the map's own name, whatever search reached it
        wt = theme_data.work_test(fm, theme_data.theme_name(theme, fm))           # e83 (LIVE19A-003): AI-picked industries' work test
        kept0 = dict(kept)
        if before.get("ev_rule") != theme_data.EVIDENCE_RULE:
            # e84 (LIVE20A-001/019): states kept under an earlier evidence rule are all judged again under this one (stored words only)
            kept = theme_data.kept_rejudged(m, kept, words, about, wt, region)
        else:
            kept = theme_data.kept_work_checked(m, kept, about, wt, region)
        again = theme_data.membership_recheck(m, kept, words, about, step, wt, region)
        new = theme_data.membership_round(m, set(window) | set(kept), words, about, step, wt, region)
    except Exception as e:
        print("theme: membership check not moved on:", type(e).__name__, str(e)[:100])
    outside = {**kept, **again, **new}
    t = theme_data.checked_tally(counts, outside, total)
    hist = theme_data.tally_points(before.get("ev_hist"))
    point = theme_data.tally_point(today.isoformat(), t)
    if not hist or hist[-1][1:] != point[1:]:
        hist = (hist + [point])[-theme_changes.KEEP:]
    return {"outside": dict(sorted(outside.items())), "checked": t["checked"], "total": t["total"], "history": hist, "step": len(new),
            "rechecked": sum(1 for s_, x in {**kept, **again}.items() if s_ in kept0 and x != kept0[s_]), "rule": theme_data.EVIDENCE_RULE}


EVIDENCE_DOWN_MAX = 150           # e85: companies whose fall from description-verified is said with its reason, at most, a read


def evidence_down(before: dict | None, dive: dict, about, region: str, names: dict) -> list[dict]:
    """e85: [{symbol, name, to, why}] of the companies the stored version (theme_changes' snapshot "ev", the window's states too since e85)
    held description-verified and this read holds in another state, by symbol, with why: no words stored now, no line of its stored words a
    page may quote (its annual report is read for one: quote_due), or its words read now not saying the theme's work."""
    was = {s_: theme_changes.EV_STATE.get(x, x) for s_, x in {**((before or {}).get("ev_win") or {}), **((before or {}).get("ev") or {})}.items()}
    now = {**((dive.get("membership_check") or {}).get("outside") or {}), **(dive.get("evidence") or {})}
    out = []
    for s_ in sorted(s_ for s_, x in was.items() if x == "description_verified" and s_ in now and now[s_] != "description_verified"):
        if len(out) >= EVIDENCE_DOWN_MAX:
            break
        try:
            words = about(s_) or ""
        except Exception:
            words = ""
        q = theme_base.quotable(words, region) if words else ""
        if not words:
            why = "no words of its own are stored now"
        elif not (q and theme_base.has_own_line(q, names.get(s_) or "")):
            why = ("no line of its stored words is one a page may quote as its own (an encyclopedia's sentence, or cut short); "
                   "its annual report is read for one")
        else:
            why = "its own words, as read now, don't say the theme's work"
        out.append({"symbol": s_, "name": names.get(s_) or s_, "to": now[s_], "why": why})
    return out


# LIVE10A-008: a kept dive behind a newer close or a rebuilt page was worked out again inside the page's request (Semiconductors 44 s,
# Automotive 65 s, Private banks 67 s: the first visit after each close paid for the whole theme); the page now gets the kept dive at once,
# marked "updating", and one worker reads the new one behind it, one theme at a time in the memory guard's turn
_BEHIND = ThreadPoolExecutor(max_workers=1, thread_name_prefix="theme-dive-behind")
_behind_keys: set = set()
_behind_lock = threading.Lock()
BEHIND_MAX = 8                    # themes waiting for the worker at once; past it the page works the dive out itself, as before
# the test suite turns it off (a worker thread outliving its test would write into the next one's world); tests that want it set it
BEHIND_ON = os.environ.get("READ_BEHIND", "1").strip().lower() not in ("0", "false", "no", "off")


def _rebuild_behind(r: str, theme: str, m: dict, key: list) -> bool:
    """LIVE10A-008: the dive worked out again on the worker (once per key at a time); False when the queue is full."""
    k = json.dumps(key, default=str)
    with _behind_lock:
        if k in _behind_keys:
            return True
        if len(_behind_keys) >= BEHIND_MAX:
            return False
        _behind_keys.add(k)

    def run():
        try:
            from .. import memguard
            with memguard.heavy("theme dive"):
                dive_of(r, theme, m, rebuild=True)
        except Exception as e:
            print("theme dive: not read again behind the page:", theme, type(e).__name__, str(e)[:120])
        finally:
            with _behind_lock:
                _behind_keys.discard(k)
    _BEHIND.submit(run)
    return True


def pending_stored(r: str, dive: dict) -> list[str]:
    """The companies whose filed sector figures a dive was waiting for and that are stored since (sector_metrics.any_stored, one by one)."""
    waiting = dive.get("metrics_pending") or []
    # us211: the kind's index read once for all of them, not once a company
    ix = sector_metrics.index_entries() if waiting else {}
    return [s_ for s_ in waiting if sector_metrics.any_stored(r, [s_], ix)]


def stale_marks(r: str, dive: dict) -> dict:
    """e80: the companies of a dive just worked out that a kept dive's staleness checks mark ({"stored", "rebuilt", "restated"}): kept with
    it, so a check that the rebuild could not clear (a page whose revenue stays apart from the piece's, Camden's) does not mark the dive
    stale again on every read, and the page never says "being worked out" for ever."""
    out = {}
    for k, fn in (("stored", pending_stored), ("rebuilt", pages_rebuilt), ("restated", pages_restated)):
        try:
            out[k] = sorted(fn(r, dive))
        except Exception as e:
            print("theme dive: marks not kept:", k, type(e).__name__, str(e)[:100])
            out[k] = []
    return out


# e80 (LIVE16A-003): a dive the store refused to keep (computed.put None) is served from this process until a kept one replaces it, never
# the last dive that had been kept (the 13 Nov Semiconductors dive under "being worked out", 19 Nov)
UNKEPT_MAX = 2                  # e81 (item 6): at most two dives the store refused held here (each up to several MB)
_UNKEPT: dict = {}


def keep_unkept(key: list, value: dict) -> None:
    k = json.dumps(key, default=str)
    _UNKEPT.pop(k, None)
    _UNKEPT[k] = {"value": value, "at": time.time()}
    while len(_UNKEPT) > UNKEPT_MAX:
        _UNKEPT.pop(next(iter(_UNKEPT)))


def unkept_dive(key: list) -> dict | None:
    return _UNKEPT.get(json.dumps(key, default=str))


_DUPS: dict = {}            # e80: (market, theme) -> (when read, {symbols the newest kept dive lists once under another symbol})
DUPS_EVERY = 600.0


def dive_duplicates(r: str, name: str, label: str = "") -> set:
    """e80 (LIVE16A-007): the symbols the theme's newest kept dive found to be another listing of a company it keeps (theme_data.same_company),
    read at most every DUPS_EVERY seconds (a theme's read is served many times; the dive is large)."""
    k = (r, name)
    hit = _DUPS.get(k)
    if hit and time.time() - hit[0] < DUPS_EVERY:
        return hit[1]
    # e81 (item 6, the R79 re-check's 1.92 GB peak): the symbols kept in the store's index beside the newest dive ("dups"), never the whole
    # dive (up to 4 MB) read for them; a dive kept before they were is read as before
    got = None
    try:
        best = None
        for e in (computed.index(theme_library.DIVE).get("entries") or {}).values():
            if isinstance(e, dict) and e.get("region") == r and (e.get("meta") or {}).get("q") == name:
                if best is None or float(e.get("at") or 0) > float(best.get("at") or 0):
                    best = e
        if best is not None and isinstance((best.get("meta") or {}).get("dups"), list):
            got = {str(x) for x in best["meta"]["dups"]}
    except Exception:
        got = None
    if got is None:
        try:
            dive = (latest_dive(r, name, label) or {}).get("dive") or {}
        except Exception:
            dive = {}
        got = {str(x.get("symbol")) for x in dive.get("duplicates") or [] if isinstance(x, dict) and x.get("symbol")}
        dive = None
    _DUPS[k] = (time.time(), got)
    if len(_DUPS) > 200:
        _DUPS.clear()
    return got


def latest_dive(r: str, name: str, label: str = "") -> dict | None:
    """r66e (LIVE12A-002: Private banks ready in 57 s, its dive worked out inside the page's request after a dive text bump, as there was no
    dive kept under today's versions to serve meanwhile): the newest dive kept for this theme under any versions ({"dive", "at"}), found by
    the theme's library name kept with it, or (a dive kept before the name was) by its label in the same market; None when none is kept."""
    best = None
    for hk, e in (computed.index(theme_library.DIVE).get("entries") or {}).items():
        if e.get("region") != r:
            continue
        q = (e.get("meta") or {}).get("q")
        if not (q == name if q else (label and str(e.get("label") or "").lower() == label.lower())):
            continue
        if best is None or float(e.get("at") or 0) > best[0]:
            best = (float(e.get("at") or 0), hk)
    if best is None:
        return None
    got = computed.get_hk(theme_library.DIVE, best[1]) or {}
    dive = (got.get("value") or {}).get("dive")
    return {"dive": dive, "at": got.get("at")} if isinstance(dive, dict) and not refigured.old_dive(r, dive) else None


def dive_of(r: str, theme: str, m: dict, refresh: bool = False, by: str | None = None, behind: bool = False, rebuild: bool = False) -> dict:
    """The dive for a checked map with its descriptions (the page's tables and sections): kept once for everyone in the shared store
    (kind "theme:dive") and served from there, however old, until a Refresh (owner, 7 Nov); worked out again from the stored company
    pieces (no AI) when one of them was refreshed by another theme (pieces_moved). `behind` (the page's own request, LIVE10A-008): a kept
    dive that is behind is served at once ("updating") and worked out again on the worker; `rebuild`: that worker's read."""
    fm, figures = theme_base.for_figures(m)
    key = dive_key(r, theme, m)
    if not refresh and not rebuild:
        kept = computed.get(theme_library.DIVE, key) or unkept_dive(key)
        if kept is not None and refigured.old_dive(r, (kept.get("value") or {}).get("dive")):
            kept = None                        # Release 261: of figures today's rules read otherwise: worked out again now, never served meanwhile
        if kept is not None and isinstance((kept.get("value") or {}).get("dive"), dict):
            # e80 (LIVE16A-003: dives "being worked out" for hours after the re-check): a company the dive was worked out for again and
            # still has the same mark (its page's revenue apart from the piece's, its rebuilt page's lines, its stored sector figure) is not
            # a reason to work it out once more: only a company marked since it was kept (`seen`, stale_marks)
            seen = kept["value"].get("seen") if isinstance(kept["value"].get("seen"), dict) else {}
            new_marks = lambda k, got: bool(set(got) - set(seen.get(k) or []))      # noqa: E731
            dv = kept["value"]["dive"]
            stale = pieces_moved(r, kept["value"].get("pieces") or {}) \
                or new_marks("stored", pending_stored(r, dv)) or prices_moved(r, kept) \
                or new_marks("rebuilt", pages_rebuilt(r, dv)) \
                or new_marks("restated", pages_restated(r, dv))         # e79: a page rebuilt since with another revenue for the year
            if not stale:
                requeue(r, kept["value"]["dive"])
                return kept["value"]["dive"]
            if behind and BEHIND_ON and _rebuild_behind(r, theme, m, key):
                return {**kept["value"]["dive"], "updating": True}
        elif kept is None and behind:
            # r66e: no dive kept under today's versions (a rules or dive text bump, or a read stored under older rules): the newest kept one
            # is served at once, marked "updating", and the new one worked out behind the page (the re-check job for an older read)
            name = m.get("_library") or theme_library.normalise(theme, r)
            old = latest_dive(r, name, m.get("sector") or "")
            if old is not None:
                if m.get("_older"):
                    from . import theme_recheck
                    theme_recheck.ask(r, name)
                    return {**old["dive"], "updating": True}
                if BEHIND_ON and _rebuild_behind(r, theme, m, key):
                    return {**old["dive"], "updating": True}
    src = sources(r, theme, fresh=True) if refresh else sources(r, theme)
    # us211: the companies' stored reads made together, each once, and the index of their figures written once
    with db.reading(), computed.together(theme_library.FACTS):
        prime(r, [c.get("ticker") for v in fm.get("value_chain") or [] for c in v.get("companies") or []])
        hit = theme_data.build(r, theme, fm, src)
    hit["placements"], hit["figures"] = m.get("placements"), figures
    if r == "US":
        hit[refigured.RULE_KEY] = refigured.rule()      # (its companies' pieces come without the lines today's rules read otherwise: facts_piece)
    # e80 (LIVE16A-011: IT services "No listed company is shown for the layer IT services ..." above a members table listing 5 in it, e79's
    # wording never shown): a layer's companies counted on the whole map, not on the figures' window the dive is built from (for_figures),
    # where a layer of members none of which is among the largest held none
    placed_in: dict = {}
    for v in m.get("value_chain") or []:
        placed_in.setdefault(str(v.get("layer") or ""), set()).update(c.get("ticker") for c in v.get("companies") or [] if c.get("ticker"))
    for b in hit.get("layers") or []:
        if isinstance(b, dict) and b.get("layer") is not None and not b.get("companies"):
            n = len(placed_in.get(str(b["layer"]), ()))
            if n > int(b.get("placed") or 0):
                b["placed"] = n
    hit["coverage"] = map_coverage(m)          # R44: of every company the map places, not only those the figures were read for
    hit["data_gaps"] = dive_gaps(r, m, src)     # e57 (RC7): members above the median market value with no words of their own or no figures
    before = theme_changes.stored(r, m.get("_library") or theme).get("snap")
    # e54 (R54): the membership check moves on through the companies not checked yet, membership_step a stored read (membership_check)
    hit["membership_check"] = membership_check(theme, m, fm, hit, before, getattr(src, "about", lambda s_: None),
                                               getattr(src, "today", None) or datetime.now(timezone.utc).date(), r)
    # e85 (the owner's review of the R84 decks, P0: Software, Restaurants, Building materials, Beverages lost description-verified with no
    # reason given): each company description-verified in the stored version and not now, with why, kept with the dive (the deck says it,
    # the change log keeps it: theme_changes.snapshot "ev_down")
    try:
        hit["evidence_down"] = evidence_down(before, hit, getattr(src, "about", lambda s_: None), r, _map_names(m))
    except Exception as e:
        print("theme dive: evidence falls not said:", type(e).__name__, str(e)[:100])
    # cl48 (R47): the coverage control, against the previous live read of the theme (theme_changes' snapshot, stored before this one)
    # r65e: every member of the map with its layer, so a fall says why for the members past the figures' window too
    now_all = {c["ticker"]: {"layer": v.get("layer") or "", "refit": c.get("refit"), "unread": c.get("unread")}
               for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}
    # r69e (LIVE13A-002: Semiconductors "101 of 103: 93 · 8 · 2" in the app, "103 of 103: 94 · 9 · 0" in the deck, "101 companies ... 91 · 8 · 2"
    # on the public page): the members' tally by evidence state worked out once, with the read it is of, and kept with the dive, so the app,
    # the deck and the public page say the same counts of the same read
    hit["tally"] = theme_data.checked_tally(hit.get("membership_evidence"), (hit.get("membership_check") or {}).get("outside"), len(now_all))
    # e79 (LIVE15A-021: every public tally "as checked on 18 Nov 2026" after the 19 Nov re-checks, the dive's price day): the day the read was
    # made, the day the app's head says the theme was checked
    # (e82, LIVE18A-010: "checked 19 Nov" in the app's head beside "as checked on 20 Nov" here, a UTC date after New York's midnight-less
    # evening: the market's own date, as the head and the map's day say it)
    hit["tally_at"] = market_day(r).isoformat()
    ctl = theme_changes.coverage_control(hit["coverage"], before, hit, now_all)   # d53: layers lost too
    pc = theme_changes.population_change(before, hit)      # r68e: each company that joined or left the core members, with why
    if pc:
        hit["population_change"] = pc
    if ctl:
        hit["coverage"] = {**hit["coverage"], "control": ctl}
    late = {x["symbol"]: x["filed_unread"] for x in ((hit.get("sections") or {}).get("quarter") or {}).get("earlier") or [] if x.get("filed_unread")}
    if late:                      # results filed since the stored page was built: the screens' sweep builds those pages first (R18)
        try:
            from .. import stock_pages
            stock_pages.mark_due(r, late)
        except Exception as e:
            print("theme: pages behind a filing not marked:", type(e).__name__, str(e)[:100])
    # r66e: a dive worked out from a read stored under older rules is never kept (its key is today's: it would stand for the read the re-check
    # makes) nor logged as a change
    if (m.get("placements") or {}).get("checked") and not m.get("_older"):
        pieces = getattr(src, "pieces", None) or {}
        value = {"dive": hit, "pieces": pieces, "priced": priced_mark(r, list(pieces)), "seen": stale_marks(r, hit)}
        _DUPS[(r, m.get("_library") or theme_library.normalise(theme, r))] = (time.time(), {str(x.get("symbol")) for x in hit.get("duplicates") or []
                                                                                           if isinstance(x, dict) and x.get("symbol")})
        # e81 (LIVE17A-005): the theme's one count, as its public page works it out (public_themes.counts), and the symbols listed twice,
        # kept in the store's index beside the dive: a /themes card and the members table read them without reading the dive itself
        try:
            from .. import public_themes
            pub = public_themes.counts(public_themes.settled(r, theme, m), hit)        # rel225: of the map as the page shows it
            # e83 (LIVE19A-001): with the dive's own count of its companies not checked yet, listed or not (the public gate's measure)
            pub["unchecked"] = int((hit.get("tally") or {}).get("membership_unverified") or 0)
            # e85 (LIVE21A-001): and its companies on evidence of the theme's work, of the tally's total (the gate's other measure)
            pub.update(public_themes.evidenced(hit))
        except Exception as e:
            print("theme dive: count not kept:", type(e).__name__, str(e)[:100])
            pub = None
        dups = sorted({str(x.get("symbol")) for x in hit.get("duplicates") or [] if isinstance(x, dict) and x.get("symbol")})
        if computed.put(theme_library.DIVE, key, value, label=m.get("sector") or theme,
                        region=r, by=by, meta={"q": m.get("_library") or theme_library.normalise(theme, r), "rules": theme_base.RULES,
                                               **({refigured.RULE_KEY: refigured.rule()} if r == "US" else {}),
                                               "dups": dups, **({"pub": pub} if pub else {}),
                                               **({"flagged": [{k: x.get(k) for k in ("symbol", "name", "layer", "why")} for x in (hit.get("off_layer") or [])[:20]]}
                                                  if hit.get("off_layer") else {}),
                                               # deck119 (LIVE20A-011): the must-consider companies the map lacks, for Admin → Decks and library
                                               **({"missing": [{k: x.get(k) for k in ("symbol", "name", "source", "why")} for x in (hit.get("must_missing") or [])[:20]]}
                                                  if hit.get("must_missing") else {})}) is None:
            keep_unkept(key, value)          # e80: not kept (the store refused it): served from here, never the older dive, until it is
        else:
            _UNKEPT.pop(json.dumps(key, default=str), None)
        # p57: every member of the checked map with its layer, so a company leaving the figures is never said to leave the theme
        everyone: dict = {}
        for v in m.get("value_chain") or []:
            for c in v.get("companies") or []:
                if c.get("ticker"):
                    rf = c.get("refit") if isinstance(c.get("refit"), dict) else {}
                    everyone.setdefault(c["ticker"], [c.get("name") or c["ticker"], v.get("layer") or "",
                                                      theme_changes.member_why(c, v.get("layer") or ""),       # r62: its reason
                                                      rf.get("why") or c.get("sold_by") or ""])     # r67e: why it is in this layer
        theme_changes.record(r, m.get("_library") or theme, hit, _map_names(fm), m.get("generated_at"), theme_base.RULES, refresh,
                             everyone=everyone)   # f4: "What changed"
        theme_changes.flag(r, m.get("_library") or theme, hit.get("coverage"))          # cl48: the admins' alert (coverage_checks)
        flag_gaps(r, m.get("_library") or theme, hit.get("data_gaps"))                  # e57: the admins' alert (data_gap_checks)
        auto_post(r, theme, {**hit, "map_at": m.get("generated_at")})          # r64e (LIVE11A-020): the map's day, for the post
    return hit


# ---------- a blog post for a theme people read (R15) ----------
AUTO_POSTS_A_DAY = 3                 # bounded work: at most this many new theme posts a day, whatever people read
AUTO_KEY = "blog:auto_theme"
_auto_lock = threading.Lock()
_auto_busy: set = set()


def auto_post(r: str, theme: str, dive: dict, wait: bool = False) -> None:
    """A theme read with all its placements checked and no blog post yet gets one, from the dive just built (no second read): the owner, 7
    Nov: "if someone searches a theme we don't have a blog about, make a blog out of it automatically". Stored hidden, as every theme post
    is (blog_research.theme_post), for the owner to publish from Admin; one per theme (its address), at most AUTO_POSTS_A_DAY new ones a day;
    no email. Runs beside the request (`wait` for tests); a failure only prints."""
    import os
    if not wait and os.environ.get("THEME_AUTO_POST", "1").strip().lower() in ("0", "false", "no", "off"):
        return
    from .. import blog_research
    try:
        post = blog_research.theme_post(dive, theme, r, notable_only=False)
    except Exception as e:
        print("theme auto post: not made:", type(e).__name__, str(e)[:100])
        return
    if not post:
        return
    slug = post["slug"]
    with _auto_lock:
        if slug in _auto_busy:
            return
        _auto_busy.add(slug)

    def go():
        from .. import blog
        try:
            if blog.get(slug) or blog_research.advice_words(post):
                return
            day = datetime.now(timezone.utc).date().isoformat()
            with _auto_lock:
                st = db.json_value(db.get_setting(AUTO_KEY), {}) or {}
                n = int(st.get("n") or 0) if st.get("day") == day else 0
                if n >= AUTO_POSTS_A_DAY:
                    return
                db.set_setting(AUTO_KEY, json.dumps({"day": day, "n": n + 1}))
            print("theme auto post:", slug, blog.upsert_research(post))
        except Exception as e:
            print("theme auto post: not stored:", slug, type(e).__name__, str(e)[:100])
        finally:
            with _auto_lock:
                _auto_busy.discard(slug)
    if wait:
        go()
    else:
        threading.Thread(target=go, name="theme-auto-post", daemon=True).start()


# ---------- the theme's deck (EXPORT) ----------
def by_of(c: dict) -> str:
    """How a company is in the theme, in the words the page's "In the theme by" column uses."""
    if c.get("base"):
        return "Named in the theme's list" if c.get("basis") == "list" else "Official industry"
    return "Added, confirmed by its own words" if c.get("verified") else "Added, not yet confirmed"


def members_of(m: dict, dive: dict) -> list[dict]:
    """Every company in the theme as the page lists it (each layer's companies, then those named in a sub-theme only), each with its market
    value, and the revenue and margins the dive worked out for it where it has them."""
    figs: dict = {}
    for b in dive.get("layers") or []:
        for c in b.get("companies") or []:
            figs.setdefault(c["symbol"], c)
    for sub in dive.get("subs") or []:
        for c in sub.get("companies") or []:
            figs.setdefault(c["symbol"], c)
    m = theme_base.with_sub_only(m, m.get("sector") or "")          # d1: every company in a layer or in "Other", never in neither
    in_layer = {c["ticker"] for v in m.get("value_chain") or [] for c in v.get("companies") or []}
    groups = [(v.get("layer") or "", v.get("companies") or []) for v in m.get("value_chain") or []]
    only = {}
    for sub in m.get("sub_themes") or []:
        for c in sub.get("companies") or []:
            if c["ticker"] not in in_layer:
                only.setdefault(c["ticker"], c)
    if only:
        groups.append(("Named in a sub-theme only", list(only.values())))
    out = []
    official = {v.get("layer") or "": bool(v.get("official")) and v.get("basis") != "list" for v in m.get("value_chain") or []}
    rest = {v.get("layer") or "" for v in m.get("value_chain") or [] if v.get("official") and v.get("basis") == "rest"}      # R40: "Other"
    for layer, cos in groups:
        for c in cos:
            f = figs.get(c["ticker"]) or {}
            out.append({"symbol": c["ticker"], "name": c.get("name") or f.get("name") or c["ticker"], "layer": layer, "official": official.get(layer, False),
                        **({"rest": True} if layer in rest else {}), **({"unread": True} if c.get("unread") else {}),
                        "industry": c.get("industry") or None, "what": theme_base.shown_line(theme_base.own_words(f.get("what") if f.get("what") else c.get("what"), c.get("name") or f.get("name") or ""), c.get("name") or f.get("name") or "") or None,
                        # LIVE6-006: the dive's market value, on its one price date
                        "cap": f.get("cap") if f.get("cap") is not None else c.get("cap"), "revenue": f.get("revenue"), "ebitda": f.get("ebitda"),
                        "net": f.get("net"), "roce": f.get("roce"), "year": f.get("year"), "by": by_of(c),
                        # r62 (LIVE10A-018): a margin beyond ±100% of revenue is not meaningful as a margin (theme_data.beyond_margin): named,
                        # so every surface prints it n.m. as the deck does
                        **({"nm": [k for k in ("ebitda", "net") if theme_data.beyond_margin(f.get(k))]}
                           if any(theme_data.beyond_margin(f.get(k)) for k in ("ebitda", "net")) else {}),
                        # r62: a company the placement kept or placed on its own words alone, outside the exchange's list and the AI's additions
                        **({"source": "words"} if c.get("base") and c.get("basis") == "words" else {})})
    return out


def coverage_checks() -> list:
    """cl48 (R47, the outside review's P1 taxonomy coverage control): one Admin check a theme flagged on its coverage (theme_changes.flag):
    its problem the coverage control in words; listed under Needs your attention by the autofix sweep, never mailed (mail=False: the
    owner sees it in Admin and on the deck's coverage page)."""
    from .. import autofix
    out = []
    for k, x in sorted(theme_changes.flags().items()):
        if not isinstance(x, dict):
            continue
        out.append(autofix.Check(id=f"theme-coverage:{k}", name=f"Theme coverage: {x.get('name') or k} ({x.get('region') or ''})",
                                 problem=x.get("problem") or None, action="Open the theme's deck: its coverage page says how many "
                                 "companies are in informative layers and which are in \"Other\".", to="/admin", mail=False))
    return out


GAPS_KEY = "theme:data_gaps"            # e57: {market:theme: {"name", "region", "gaps": [...], "at"}}, one per theme, FLAGS_KEEP at most


def dive_gaps(r: str, m: dict, src) -> list[dict]:
    """e57 (RC7, the audit of the live R56 decks: Alphabet, M&M, eBay and CyberArk with no stored description; SpiceJet, Jyothy, Kovai and
    RailTel with no figures): the theme's members above its median market value with no description of their own stored or no stored
    figures (theme_identity.data_gaps). Stored reads only."""
    about = getattr(src, "about", None) or (lambda s_: None)
    members = list({c["ticker"]: c for v in m.get("value_chain") or [] for c in v.get("companies") or [] if c.get("ticker")}.values())

    def figures(s_):
        try:
            hit = computed.get(theme_library.FACTS, [r, s_])
            return bool(hit and (hit.get("value") or {}).get("years"))
        except Exception:
            return True                     # unreadable: not said to be missing
    try:
        return theme_identity.data_gaps(members, lambda s_: bool(about(s_)), figures)
    except Exception as e:
        print("theme: data gaps not worked out:", type(e).__name__, str(e)[:100])
        return []


# Release 242: a gap whose every reason is one of these was read again and the sources themselves have nothing: there is nothing for anybody
# to do, so it closes by itself, and is looked for again after SETTLED_DAYS
NO_WORDS = "description: read again, none found on its own pages or filings"
NO_FIGURES = "figures: its company page was built, and its sources have no annual figures for it"
SETTLED_DAYS = 60


def _settled(x: dict, now: datetime | None = None) -> dict:
    """{ticker: {"lacks": [...], "at"}} of an entry's gaps closed as nothing to be had, within SETTLED_DAYS."""
    now, out = now or datetime.now(timezone.utc), {}
    for t, v in (x.get("settled") if isinstance(x.get("settled"), dict) else {}).items():
        try:
            if (now - datetime.fromisoformat(str(v["at"]))).days < SETTLED_DAYS:
                out[t] = v
        except (KeyError, TypeError, ValueError):
            continue
    return out


def flag_gaps(region: str, name: str, gaps) -> None:
    """e57: keep a theme's data gaps for the admins' alert (data_gap_checks), cleared once it has none. A gap already closed as nothing to be
    had (_settled) isn't raised again. Never raises."""
    k = theme_changes.key_of(region, name)
    given = [g for g in gaps or [] if isinstance(g, dict)][:20]

    def put(cur):
        got = db.json_value(cur, {})
        got = got if isinstance(got, dict) else {}
        done = _settled(got.get(k) or {})
        gaps = [g for g in given if not set(g.get("lacks") or ["?"]) <= set((done.get(g.get("ticker")) or {}).get("lacks") or [])]
        if not gaps and k not in got:
            return None
        got[k] = {"name": name, "region": region, "gaps": gaps, **({"settled": done} if done else {}), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        if len(got) > theme_changes.FLAGS_KEEP:
            for old in sorted(got, key=lambda x: str(got[x].get("at") or ""))[:len(got) - theme_changes.FLAGS_KEEP]:
                del got[old]
        return json.dumps(got, ensure_ascii=False, separators=(",", ":"))
    try:
        db.update_setting(GAPS_KEY, put)
    except Exception as e:
        print("theme: data gaps not kept:", type(e).__name__, str(e)[:100])


def gap_line(x: dict) -> str | None:
    """"3 members above the median market value lack data: Alphabet (description), SpiceJet (figures) and 1 more", or None."""
    gaps = [g for g in x.get("gaps") or [] if isinstance(g, dict)]
    if not gaps:
        return None
    named = ", ".join(f"{g.get('name') or g.get('ticker')} ({g.get('why') or ' and '.join(g.get('lacks') or [])})" for g in gaps[:3])
    more = f" and {len(gaps) - 3} more" if len(gaps) > 3 else ""
    return f"{len(gaps)} member{'s' if len(gaps) != 1 else ''} above the theme's median market value lack{'s' if len(gaps) == 1 else ''} data: {named}{more}."


GAP_FIX_READS = 6              # r58: members of a theme's data gaps read again at most, a try (largest first)
GAP_FIX_BUDGET = 60.0          # ...within this many seconds of description reads


GAP_FIX_AGAIN = 12.0           # seconds before a company page whose turn was taken is asked for again


def _build_in_turn(build, region: str, symbol: str, end: float, sleep=time.sleep):
    """A company's page built when its turn comes: asked again while the answer is Busy (the minute's builds, or the source's own ration, taken
    by the pages people and crawlers open) and the job's time lasts. ov257: three companies' figures stood as "the ration was taken" for days,
    each day's one try refused in seconds while the job had a minute to wait."""
    while True:
        try:
            return build(region, symbol)
        except Exception as e:
            if type(e).__name__ != "Busy" or time.monotonic() + GAP_FIX_AGAIN >= end:
                raise
        sleep(GAP_FIX_AGAIN)


def fix_gaps(k: str, budget: float = GAP_FIX_BUDGET, reads: int = GAP_FIX_READS) -> dict:
    """r58 (R58, the owner: Admin's "escalated" list was mostly "N members above the theme's median market value lack data", escalated with no
    attempt, "tries 0"): one bounded try at a theme's data gaps (flag_gaps): each member lacking its description is read again from its own
    pages (evidence_reader, asked again whatever was looked for lately), each lacking figures has its company page built (routes.build_page,
    within the pages' per-minute ration), at most `reads` members within `budget` seconds. The gaps left are kept with why each still failed
    ("why"), so only what a real attempt could not fill escalates, with its reason. {"tried", "filled", "left"}."""
    try:
        got = db.json_value(db.get_setting(GAPS_KEY), {})
    except Exception:
        got = {}
    x = (got if isinstance(got, dict) else {}).get(k)
    if not isinstance(x, dict):
        return {"tried": 0, "filled": 0, "left": 0}
    region = str(x.get("region") or "")
    gaps = [g for g in x.get("gaps") or [] if isinstance(g, dict) and g.get("ticker")]
    R = _routes()
    tried, left, filled, closed = 0, [], 0, {}
    end = time.monotonic() + budget
    for g in gaps:
        if tried >= reads or time.monotonic() > end:
            left.append(g)
            continue
        tried += 1
        s_, why = g["ticker"], []
        if "description" in (g.get("lacks") or []):
            try:
                evidence_reader(region, {s_: g.get("name") or s_}, budget=max(5.0, end - time.monotonic()), again=(s_,))([s_])
            except Exception as e:
                why.append(f"description: its pages could not be read ({type(e).__name__})")
            else:
                if not _stored_evidence(region, s_).get("about"):
                    why.append(NO_WORDS)
        if "figures" in (g.get("lacks") or []):
            build = getattr(R, "build_page", None)
            try:
                page = _build_in_turn(build, region, s_, end) if callable(build) else None
            except Exception as e:
                page, err = None, type(e).__name__
                why.append("figures: its company page could not be built now (" + ("the pages' per-minute ration was taken" if err == "Busy"
                                                                                     else err) + ")")
            else:
                if page and page.get("years"):
                    try:
                        computed.put(theme_library.FACTS, [region, s_], page, label=s_, region=region)
                    except Exception:
                        pass
                elif callable(build):
                    why.append(NO_FIGURES)
                else:
                    why.append("figures: no page builder is set up here")
        if why and all(w in (NO_WORDS, NO_FIGURES) for w in why):
            closed[s_] = {"lacks": list(g.get("lacks") or []), "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        elif why:
            left.append({**g, "why": "; ".join(why)})
        else:
            filled += 1

    def put(cur):
        now_ = db.json_value(cur, {})
        now_ = now_ if isinstance(now_, dict) else {}
        if k not in now_:
            return None
        done = {**_settled(now_[k]), **closed}
        if left or done:
            now_[k] = {**now_[k], "gaps": left, "settled": done, "tried_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        else:
            del now_[k]
        return json.dumps(now_, ensure_ascii=False, separators=(",", ":"))
    try:
        db.update_setting(GAPS_KEY, put)
    except Exception as e:
        print("theme: data gaps not updated:", type(e).__name__, str(e)[:100])
    return {"tried": tried, "filled": filled, "left": len(left), **({"nothing_to_find": len(closed)} if closed else {})}


def data_gap_checks() -> list:
    """e57 (RC7): one Admin check a theme with data gaps (flag_gaps): listed under Needs your attention by the autofix sweep, never mailed;
    the background reads fill descriptions (describe_more) and the page builds figures, so it clears by itself as they land."""
    from .. import autofix
    try:
        got = db.json_value(db.get_setting(GAPS_KEY), {})
    except Exception:
        got = {}
    out = []
    for k, x in sorted((got if isinstance(got, dict) else {}).items()):
        if isinstance(x, dict):
            out.append(autofix.Check(id=f"theme-gaps:{k}", name=f"Theme data gaps: {x.get('name') or k} ({x.get('region') or ''})",
                                     problem=gap_line(x), fix=lambda k=k: fix_gaps(k),
                                     fix_text="read their descriptions again and built their company pages",
                                     action="Open the theme: each company listed was read again and its page built; it says why it still "
                                     "lacks data.", to="/admin", mail=False))
    return out


def map_coverage(m: dict) -> dict | None:
    """R44: "In informative layers: N of M (P%)" of the whole map, every company in a layer or in "Other" (theme_data.layer_coverage), as
    the dive and the deck both say it."""
    return theme_data.layer_coverage(theme_base.with_sub_only(m, m.get("sector") or ""))


def engine_dive(r: str, theme: str, m: dict, dive: dict, profile: dict | None = None) -> dict:
    """r1b: the theme engine's one hook (app/theme_engine/serve.py): the dive the engine serves (rm199: every theme; "not_ready" when no
    version passes). r2c: the viewer's profile, so the engine's figures from business updates and document reads are shown only on a plan
    with business updates (plan_gate, v1's biz_updates._allowed)."""
    from ..theme_engine import serve
    return serve.dive_for(r, theme, m, dive, profile=profile)


def engine_key(r: str, theme: str, m: dict, dive: dict) -> tuple:
    """rel-r1: what the engine adds to a deck's or guide's key (serve.deck_key_part): the mode and the model the dive was made from."""
    from ..theme_engine import serve
    return serve.deck_key_part(r, theme, m, dive)


def engine_drawn(r: str, theme: str, m: dict, dive: dict) -> tuple:
    """polish171: what a deck's or guide's key adds when the engine draws the file itself (theme_engine/files.key_part: an engine version
    served): its renderer and the versions its documents are made by; nothing otherwise (rm199: the deck and the guide are then "not
    ready")."""
    try:
        from ..theme_engine import files
        return files.key_part(r, theme, m, dive)
    except Exception as e:
        print("theme engine: drawn-file check failed:", type(e).__name__, str(e)[:120])
        return ()


def engine_gate(dive: dict) -> dict:
    """polish171: the gate kept with an engine-drawn deck (the shape v1's publication gate keeps, read by Admin -> Decks and library and the sample
    deck's choice): the engine's grade of the version served, and whether it has known issues."""
    ki = dive.get("known_issues") or {}
    items = [{"id": "engine", "label": f"Drawn by the theme engine from the version graded {dive.get('engine_grade') or '-'}", "ok": True},
             {"id": "known_issues", "label": "No known issues" if not ki else f"{ki.get('count') or 0} known issues, listed on the last page",
              "ok": not ki}]
    return {"passed": sum(1 for x in items if x["ok"]), "of": len(items), "items": items, "engine": True}


class Preparing(Exception):
    """us211: what was asked for is being made behind the request: the route answers 202 with these words (`preparing`)."""


def preparing(message: str):
    """The answer while a part is being made: 202 {"preparing", "retry_after", "message"}, as a company's deck answers."""
    from fastapi.responses import JSONResponse
    return JSONResponse({"preparing": True, "retry_after": PAGE_RETRY, "message": message}, status_code=202)


PAGE_WAIT = 6.0              # seconds a request waits for a page or a file that has none kept before answering "preparing"
PAGE_RETRY = 8
_looked: dict = {}           # (market, theme id) -> when its kept page was last looked at behind a view (bounded)


def look_again(r: str, name: str) -> None:
    """R214: a stored theme just made again by the re-check (theme_recheck.step): the next view looks at its kept page at once, never up to
    LOOK_EVERY later (US Semiconductors, made again at 23:27, was still served as made at 23:13 half an hour on)."""
    _looked.pop((r, theme_data.slug(name)), None)


def _make_page(r: str, theme: str, m: dict, refresh: bool = False, by: str | None = None, first: bool = False) -> None:
    """_made_page, a failure of it said and listed for Admin (engine_watch: its reason was only ever "AI part failed")."""
    from fastapi import HTTPException

    from .. import engine_watch
    from ..theme_engine import serve
    tid = serve.theme_id(theme, m)
    try:
        _made_page(r, theme, m, refresh, by, first)
    except (Logged, HTTPException):
        raise
    except Exception as e:
        engine_watch.crashed("theme", r, tid, m.get("_library") or theme, e, part="figures")
        raise Logged(f"its page could not be made: {type(e).__name__}") from e
    engine_watch.passed("theme", r, tid, part="figures")


def _made_page(r: str, theme: str, m: dict, refresh: bool, by: str | None, first: bool) -> None:
    """us211: a theme's dive worked out where it is due, the engine's build from it, and what each plan is served from it kept
    (theme_engine/served), in the memory guard's turn (`first`: someone is waiting). Nothing is built when the kept page is of the same dive."""
    from .. import memguard
    from ..theme_engine import serve, served
    tid = serve.theme_id(theme, m)
    began = time.monotonic()
    with memguard.heavy(f"theme page {r} {tid}", force_release=True, first=first):
        began_work = time.monotonic()
        with db.reading():
            # a read stored under older rules: the last dive kept, its re-check asked for (dive_of `behind`), never one worked out from it
            dive = {k: v for k, v in dive_of(r, theme, m, refresh=refresh, by=by, behind=bool(m.get("_older"))).items() if k != "updating"}
        worked = time.monotonic()
        mode = serve.served_mode(r, tid)
        of = served.fingerprint(dive, mode)
        if served.current(r, tid, served.get(r, tid, True), of):
            return
        served.put(r, tid, serve.dives_for(r, theme, m, dive), of, computed.hkey(dive_key(r, theme, m)), mode)
    print(f"theme page: {r} {tid}: made in {time.monotonic() - began:.0f}s (turn {began_work - began:.0f}s, figures {worked - began_work:.0f}s, "
          f"engine {time.monotonic() - worked:.0f}s)")


def _refused(r: str, tid: str, entry: dict) -> bool:
    """Whether a kept page is known not to pass today's checks (served.fit has looked)."""
    from ..theme_engine import served
    variant = "gated" if (entry.get("dive") or {}).get("engine_plan") == "gated" else "all"
    return served._unfit.get((r, tid, variant)) == (entry.get("built"), engine_door.check_key())


def _unchecked(entry: dict) -> bool:
    """Whether a kept page was made under earlier checks and today's have not looked at it yet."""
    return bool((entry.get("dive") or {}).get("docspec_web")) and entry.get("check") != engine_door.check_key()


def _check_kept(r: str, theme: str, m: dict, entry: dict, ok: bool) -> None:
    """Today's checks on a page kept under earlier ones, away from the request: passed, it says so and is served as it is; not passed, it is
    never shown again and is made again now."""
    from ..theme_engine import serve, served
    tid = serve.theme_id(theme, m)
    if not served.fit(r, tid, entry, ok):
        served.mark_due(r, tid)              # else its build finds the kept page made of the same figures and leaves it (served.current)
        later(("theme-page", r, tid), lambda: _make_page(r, theme, m, first=True), wait=0)


# speed260: a release that changes the checks leaves every kept page to be looked at once by the new ones; the first person to open each theme
# waited for that. They are looked at one at a time when nothing heavy is running, once a set of checks, and the thread ends.
KEPT_CHECKED = "engine:served:checked"       # the checks every kept page was last looked at with
CHECK_AFTER, CHECK_PAUSE = 240.0, 5.0        # seconds after the start; between two themes


def _of_old_figures(r: str, name: str) -> bool:
    """Whether every dive kept for a US theme was made before today's reading of the filings (its index row's rule), so its pages are not shown; False
    when none is kept: it is made when it is opened."""
    rows = [e.get("meta") or {} for e in (computed.index(theme_library.DIVE).get("entries") or {}).values()
            if e.get("region") == r and (e.get("meta") or {}).get("q") == name]
    return bool(rows) and all((x.get(refigured.RULE_KEY) or 0) < refigured.rule() for x in rows)


def check_kept_pages(pause: float | None = None, turn: float = 1800.0) -> int:
    """Look at every stored theme's kept pages with today's checks; how many were looked at. Nothing is read when it was done already."""
    from .. import leader
    from ..theme_engine import serve, served
    now, n = f"{engine_door.check_key()}.{refigured.rule()}", 0
    if db.get_setting(KEPT_CHECKED) == now:
        return 0
    for e in list(computed.index(theme_library.KIND)["entries"].values()):
        meta, r = e.get("meta") or {}, e.get("region")
        name = meta.get("q")
        if not name or meta.get("rules") != theme_base.RULES:
            continue
        old_figures = r == "US" and _of_old_figures(r, name)
        if not leader.leading():
            return n                         # another process has the jobs now: it looks at them itself
        with memguard.heavy_idle(f"kept page check {r} {name}", turn) as got:
            if not got:
                return n                     # busy all this time: the views look at them, and the next start tries again
            m = {"_library": name}
            tid = serve.theme_id(name, m)
            if old_figures:                   # Release 261: a theme of companies whose figures are read otherwise now: made again, its page and the public one say it
                n += 1
                hit = theme_library.stored(r, name)
                try:
                    if hit is not None:
                        _make_page(r, name, {**hit["payload"], "_library": hit["name"]})
                except Exception as e:
                    print("theme pages: not made again yet:", r, name, type(e).__name__, str(e)[:120])
            for ok in () if old_figures else (True, False):
                entry = served.get(r, tid, ok)
                if entry is None or not _unchecked(entry) or _refused(r, tid, entry):
                    continue
                n += 1
                if not served.fit(r, tid, entry, ok):
                    served.mark_due(r, tid)
                    hit = theme_library.stored(r, name)
                    if hit is not None:
                        _make_page(r, name, {**hit["payload"], "_library": hit["name"]})
                    break
        time.sleep(CHECK_PAUSE if pause is None else pause)
    db.set_setting(KEPT_CHECKED, now)
    if n:
        print(f"theme pages: {n} kept pages looked at with this release's checks")
    return n


def start_checking_kept() -> None:
    def run():
        time.sleep(CHECK_AFTER)
        try:
            check_kept_pages()
        except Exception as e:
            print("theme pages: the kept pages were not all looked at:", type(e).__name__, str(e)[:120])
    threading.Thread(target=run, daemon=True, name="kept-pages").start()


def page_dive(r: str, theme: str, m: dict, profile: dict | None, refresh: bool = False, by: str | None = None, wait: float | None = None,
              asked: bool = False) -> dict:
    """us211: the dive a theme's page and decks are served from, never built inside the request: the kept one (theme_engine/served) at once,
    looked at again behind the page (marked "updating" when it is known to be behind the theme's map, the newest close or the engine's
    versions, or a Refresh is being made); with none kept, its first one is made behind the request, waited for at most PAGE_WAIT, then
    Preparing. With READ_BEHIND off (the test suite) it is worked out in the call, as before. ov252: a page behind only the engine's versions (a
    release) is built again in its turn (served.release_turn), or at once when a file of it is asked for (`asked`).
    speed260 (live, 31 Dec 2026: 12 s for US semiconductors on the first open after a restart): a page kept under earlier checks was given
    today's inside the request (served.fit: a second or more of work, ten and more while a new process is busy). It passed the checks of its
    day, so it is shown marked "checking" while today's look at it behind the request; one known not to pass is not shown."""
    if not BEHIND_ON:
        return engine_dive(r, theme, m, dive_of(r, theme, m, refresh, by=by, behind=not refresh), profile)
    from ..theme_engine import plan_gate, serve, served
    tid, ok = serve.theme_id(theme, m), plan_gate.allowed(profile)
    mode = serve.served_mode(r, tid)
    entry, checking = served.get(r, tid, ok), False
    if entry is not None and _unchecked(entry) and not asked and not refresh and not _refused(r, tid, entry):
        kept, checking = entry, True
        later(("theme-check", r, tid, (kept["dive"].get("engine_plan") or "all")), lambda: _check_kept(r, theme, m, kept, ok), wait=0)
    elif entry is not None and not served.fit(r, tid, entry, ok):
        served.mark_due(r, tid)
        entry = None                           # ov252 (one door): kept under earlier checks and today's don't pass it: made again, "preparing" meanwhile
    if entry is not None and entry.get("mode") != mode:
        entry = None                           # the owner's rollback (or its lifting) is never answered with the version it took away
    key = ("theme-page", r, tid)
    stamp = computed.hkey(dive_key(r, theme, m))
    if entry is not None and not refresh:
        shown = {**entry["dive"], "checking": True} if checking else entry["dive"]
        late = bool(m.get("_older")) or entry.get("map") != stamp or _newer_close(r, entry["dive"])
        now = time.time()
        if not late and not asked and (r, tid) not in served._due and entry.get("code") != served.code():
            if now - _looked.get((r, tid), 0.0) <= served.LOOK_EVERY:
                return shown
            if not served.release_turn(now):            # looked at again when the next turn is due, answered from memory until then
                _looked[(r, tid)] = now - served.LOOK_EVERY + served.RELEASE_GAP
                return shown
        late = late or served.behind(entry, stamp)
        if late or (r, tid) in served._due or now - _looked.get((r, tid), 0.0) > served.LOOK_EVERY:
            j = later(key, lambda: _make_page(r, theme, m), wait=0)
            if j.get("code") != "busy":
                if len(_looked) > 500:
                    _looked.clear()
                _looked[(r, tid)] = now
        return {**shown, "updating": True} if late else shown
    j = later(key, lambda: _make_page(r, theme, m, refresh, by, first=True), wait=PAGE_WAIT if wait is None else wait)
    made = served.get(r, tid, ok)
    entry = made if made is not None and not _refused(r, tid, made) else entry       # one that failed today's checks is not what the build left
    if entry is not None:
        return {**entry["dive"], "updating": True} if j["state"] == "running" else entry["dive"]
    if j["state"] == "failed":                 # its figures could not be worked out: the last ones kept, said not ready, else tried again
        old = latest_dive(r, m.get("_library") or theme_library.normalise(theme, r), m.get("sector") or "")
        if old is not None:
            return serve.not_ready(old["dive"], r, tid, theme, m, mode, "its page could not be made (the log says why)")
    raise Preparing(f"Preparing {m.get('sector') or theme}: reading its companies' figures.")


def kept_or_preparing(r: str, theme: str, m: dict) -> dict:
    """us211: the theme's own dive for its list of companies (wb211: its workbook reads the deck's version, workbook_file): the kept one, however old (worked out again behind the
    page), else its first one is made with its page (page_dive's job) and the file asked for again."""
    if BEHIND_ON and not computed.has(theme_library.DIVE, dive_key(r, theme, m)) and unkept_dive(dive_key(r, theme, m)) is None \
            and latest_dive(r, m.get("_library") or theme_library.normalise(theme, r), m.get("sector") or "") is None:
        j = later(("theme-page", r, theme_data.slug(m.get("_library") or theme)), lambda: _make_page(r, theme, m, first=True), wait=PAGE_WAIT)
        if j["state"] == "running":
            raise Preparing(f"Preparing {m.get('sector') or theme}: reading its companies' figures.")
    return dive_of(r, theme, m, behind=True)


def _newer_close(r: str, dive: dict) -> bool:
    """Whether the index has a newer close than the page's prices for a company it shows (from the index in memory, nothing read)."""
    try:
        syms = [c.get("symbol") for b in dive.get("layers") or [] for c in b.get("companies") or [] if isinstance(c, dict)]
        return priced_mark(r, syms)[0] > str(dive.get("as_of") or "")[:10] > ""
    except Exception:
        return False


def _file_behind(key: tuple, draw, wait: float | None, theme: str, kind: str = "deck") -> bytes:
    """us211: a file drawn behind the request (some seconds for a theme of hundreds of companies): waited for at most `wait` seconds, then
    Preparing; the page asks again and finds it kept (DECK_CACHE). `wait` None, or READ_BEHIND off: drawn in the call."""
    if wait is None or not BEHIND_ON:
        return draw()
    box: dict = {}

    def work():
        try:
            box["body"] = draw()
        except DeckNotReady as e:
            box["not_ready"] = e
            raise Logged(str(e)) from e
        except Exception as e:
            box["error"] = e
            raise
    j = later(("theme-file",) + key, work, wait=wait)
    body = box.get("body") or DECK_CACHE.get(key)
    if body is not None:
        return body
    if "error" in box:                          # it could not be drawn: the route's own error, as when it was drawn in the call
        raise box["error"]
    if "not_ready" in box or (j["state"] == "failed" and time.time() - float(j.get("at") or 0) < FAIL_WAIT):
        raise box.get("not_ready") or DeckNotReady(theme, kind)
    if kind == "workbook":                      # wb211
        raise Preparing(f"Preparing the {theme} workbook: writing its sheets.")
    raise Preparing(f"Preparing the {theme} {'industry guide' if kind == 'guide' else 'deck'}: drawing its pages.")


class DeckNotReady(Exception):
    """rm199: the theme has no engine version that passes (the dive says "not_ready"), or the engine could not draw its file: the deck and
    the guide answer 503 "deck_not_ready" with these words, never v1's file."""

    def __init__(self, theme: str, kind: str = "deck"):
        what = {"guide": "industry guide", "workbook": "workbook"}.get(kind, "deck")
        super().__init__(f"The {theme} {what} isn't ready: the newest build of this theme did not pass our checks and no earlier build has. "
                         "We have been told and are looking at it. No download was used up.")


def drawn_file(kind: str, key: tuple, label: str, r: str, theme: str, m: dict, dive: dict, profile: dict, format: str, marked: bool,
               keep: bool, primer: dict | None = None) -> bytes:
    """polish171: an engine-drawn deck or guide (theme_engine/files.file_for) under `key`: the one kept (DECK_CACHE; with `keep`, the
    shared store too, as v1's analysis deck), else drawn on demand and kept so. rm199: when the engine cannot draw it, DeckNotReady (never
    v1's file)."""
    import base64
    from .. import computed
    from ..theme_engine import files
    body = None
    if keep:
        got = computed.get("deck:theme", list(key))
        if got and isinstance(got.get("value"), str):
            try:                               # ov252 (one door): a kept copy is taken only when today's checks passed that very file
                body = engine_door.admit(base64.b64decode(got["value"]), (got.get("meta") or {}).get("door"))
            except ValueError:
                body = None
            if body is not None:               # Release 257: passed today's checks, so the list of kept decks says so too (sample_deck.passes_today)
                hk = computed.hkey(computed._keyed("deck:theme", list(key)))
                if ((computed.index("deck:theme")["entries"].get(hk) or {}).get("meta") or {}).get("checks") != engine_door.check_key():
                    computed.touch("deck:theme", hk, checks=engine_door.check_key(), drawn=(got.get("meta") or {}).get("drawn"))
    if body is None:
        body = files.file_for(kind, format, r, theme, m, dive, profile, marked=marked, primer=primer)
        if body is None:
            raise DeckNotReady(theme, kind)
        if keep:
            computed.put("deck:theme", list(key), base64.b64encode(body).decode(), label=label, region=r,
                         meta={"gate": engine_gate(dive), "prices": str(dive.get("as_of") or "")[:10], "drawn": ".".join(files.drawn_by()),
                               "door": engine_door.slip_of(body), "checks": engine_door.check_key(), refigured.RULE_KEY: dive.get(refigured.RULE_KEY)})
    DECK_CACHE.set(key, body, DECK_TTL, size=len(body))
    return body


def apart_symbols(dive: dict | None) -> set:
    """e89: the companies a dive keeps out of every figure (theme_data's floor and a business demerged since its year: its "too_small"),
    which no price count, return median or other figure of the theme counts either."""
    return {str(x.get("symbol")) for x in (dive or {}).get("too_small") or [] if isinstance(x, dict) and x.get("symbol")}


def kept_apart(r: str, theme: str, m: dict) -> set:
    """e89: apart_symbols of the theme's kept dive, read only (never worked out here); none when no dive is kept."""
    try:
        got = computed.get(theme_library.DIVE, dive_key(r, theme, m), count=False)
        return apart_symbols(((got or {}).get("value") or {}).get("dive"))
    except Exception:
        return set()


DECK_CACHE = TTLCache(max_items=24, max_bytes=8 * 1024 * 1024)            # a theme's PDF or PowerPoint, about 200 KB
DECK_TTL = 6 * 3600
REGION_WORD = {"IN": "India", "US": "US"}


def market_day(r: str) -> date:
    """r60b (LIVE9A-005): today in the theme's own market (New York for a US theme, India otherwise), as its deck dates itself."""
    from ..deckkit import market as _deck
    return datetime.now(timezone.utc).astimezone(_deck.market_tz(r)).date()


MEDIA = {"pdf": "application/pdf", "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def deck_file_name(theme: str, r: str, fmt: str, day: date) -> str:
    """The file's name as the page saves it (lib/deckName.ts): "StratLab - India Defence theme (India) - 7 Nov 2026.pdf", plain ASCII.
    r60b (LIVE9A-005): `day` is the theme's market's (market_day), the day its deck says."""
    import re
    import unicodedata
    clean = unicodedata.normalize("NFKD", f"{theme} theme ({REGION_WORD.get(r, r)})").encode("ascii", "ignore").decode()
    clean = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", clean)).strip()[:120] or "StratLab deck"
    return f"StratLab - {clean} - {day.day} {day.strftime('%b %Y')}.{fmt}"


DECK_MAP_WAIT = 8.0          # seconds a deck request waits for the AI map and its checks before answering "preparing" (R21)
DECK_RETRY = 10              # seconds the page waits before asking again


def map_for_deck(R, profile, region: str, q: str, wait: float = DECK_MAP_WAIT, pending: list | None = None):
    """(market, theme, the checked map with its descriptions) for a deck. The page fills in as the AI parts arrive, but a file is made once:
    a deck made while the AI map was still being written had no map at all (R20: every live R19 deck, made after a deploy emptied the kept
    maps: "Private banks" with no value chain, "Cybersecurity" with the SEC's industries as layers). So it waits, at most `wait` seconds,
    for a map and a check that are running; R21: when they are still running after that (a first map takes longer than any wait), `pending`
    gets True and the route answers "preparing" instead of making a file without the map. A map or check that failed isn't waited for."""
    t0 = time.time()
    r, theme, m, _ = R.theme_map(profile, region, q)     # R19: the theme library's stored read when there is one (kept across deploys)
    if m.get("_older") and pending is not None:
        # r66e: a read stored under older rules is being checked again (theme_recheck, this theme first): no file is made from it, the page
        # asks again
        pending.append(True)
        return r, theme, m
    # R26: a kept map due to be written again under a newer prompt (ai.map_due) is waited for as a missing one is: the live R25 decks of four
    # themes were made on the old map while the new one was being written, and the next pull differed. sector_map has started the rewrite.
    due = lambda m_: not m_.get("_library") and A.map_due(m_)          # noqa: E731
    if not float(m.get("generated_at") or 0) or due(m):
        j = job_of(("map", r, theme.lower()))
        if j and j["state"] == "running":
            j["done"].wait(max(0.0, wait - (time.time() - t0)))
            r, theme, m, _ = R.sector_map(profile, region, q, False)
    if pending is not None and due(m):
        pending.append(True)                           # R26: never a file on a map that is being replaced, whatever its rewrite's state;
        return r, theme, m                             # nor a check of it worked out for nothing
    c = checked(r, theme, m)
    if not (c.get("placements") or {}).get("checked"):
        j = job_of(("check",) + check_key(r, theme, m))
        if j and j["state"] == "running":
            j["done"].wait(max(0.0, wait - (time.time() - t0)))
            c = checked(r, theme, m)
    if pending is not None:
        mj = job_of(("map", r, theme.lower()))
        cj = job_of(("check",) + check_key(r, theme, m))
        pending.append((not float(m.get("generated_at") or 0) and bool(mj) and mj["state"] == "running")
                       or (not (c.get("placements") or {}).get("checked") and bool(cj) and cj["state"] == "running"))
    return r, theme, with_descriptions(r, c)


def deck_key(r: str, theme: str, format: str, today, stamp: int, biz: bool, seen, waiting, prices: str = "") -> tuple:
    """The key a theme's deck file is kept under (DECK_CACHE and the shared store): the read of the theme, the day, the format, and every
    version its slides rest on. R40 (another lane's finding): the dive's own sentences (theme_data.DIVE_TEXT) and the sector figures' rules
    (sector_metrics.VERSION) too, so a deploy changing only those never serves that day's older file from memory. e84 (LIVE20B-003: the
    sample Consumer durables deck "Prices as of 19 Nov 2026", made at 18:30 IST before the evening run brought the 20 Nov closes, kept for
    the rest of the day): the close its prices are at (the dive's as_of), so a deck made before a newer close is made again after it."""
    from ..deckkit.versions import THEME_DECK_VERSION
    return (r, theme.lower(), format, today.isoformat(), stamp, biz, seen, theme_base.RULES, THEME_DECK_VERSION,
            f"td{theme_data.DIVE_TEXT}", f"sm{sector_metrics.VERSION}") + ((f"px{prices}",) if prices else ()) \
        + (waiting,)          # what the dive still waits for: last, as before


@router.get("/theme-dive/deck")
def theme_dive_deck(q: str, region: str = "IN", format: str = "pptx", profile=Depends(current_profile)):
    """The theme deep dive as slides, PowerPoint or PDF (EXPORT): the cover, the value chain, every company with its figures, the
    tailwinds and risks with their sources, and which placements are confirmed. Counted against the plan's monthly decks as a
    company's deck is (Free 1, Basic 5, Pro unlimited); a theme's PDF and PowerPoint are one deck, once a month. A file made today for the
    same read of the theme is kept (DECK_CACHE) and sent again at once: the owner, 6 Nov: "it's taking a whole lot of time to make the pdf"."""
    from .. import biz_updates, main
    if format not in ("pptx", "pdf"):
        err(400, "bad_format", "Pick PowerPoint or PDF.")
    # price102 (GTM P2): Free makes one theme deck a month as a PDF, marked; PowerPoint is Basic's (plans.DECK_RULES), refused before the map
    if why := plans.deck_refusal(profile, "theme", format):
        main.upgrade(why, "deck_limit")
    R = _routes()
    pending: list = []
    r, theme, m = map_for_deck(R, profile, region, q, pending=pending)
    mark = main.check_deep(profile, "deck", "", r, mark=f"deck:theme:{r}:{theme_data.slug(theme)}")
    if pending and pending[0]:
        # R21: the AI map or its checks are still being written: no file without them, and nothing counted; the page asks again
        from fastapi.responses import JSONResponse
        return JSONResponse({"preparing": True, "retry_after": DECK_RETRY,
                             "message": "Preparing the deck: the theme is being checked again under the current rules." if m.get("_older")
                             else "Preparing the deck: the AI map is being written."}, status_code=202)
    biz = r == "IN" and bool(biz_updates._allowed(profile))       # a part of the deck that depends on the plan
    marked = plans.deck_rules(profile)["mark"]                   # price102: Free's deck, every page marked "Made with StratLab"
    try:
        body = deck_file(R, r, theme, m, profile, format, biz, marked=marked, wait=PAGE_WAIT)
    except Preparing as e:                     # us211: nothing counted; the page asks again
        return preparing(str(e))
    except DeckNotReady as e:                  # rm199: no version passes: said plainly, nothing counted
        err(503, "deck_not_ready", str(e))
    out = engine_door.answer(body, MEDIA[format], deck_file_name(theme, r, format, market_day(r)))
    if mark:                                   # counted once the file is made: a deck that failed to build uses nothing
        db.add_usage(profile["id"], "deck")
        db.add_usage(profile["id"], mark)
    from .. import refunds
    refunds.downloaded(profile, refunds.PLAN_FILE)
    return out


def deck_file(R, r: str, theme: str, m: dict, profile: dict, format: str, biz: bool, marked: bool = False, wait: float | None = None) -> bytes:
    """A theme deck's file for the checked map: the one kept today for the same read (DECK_CACHE, the shared store), else made, kept with
    its publication gate and the close its prices are at (theme_dive_deck; e85: the sample deck's refresh too, refresh_sample).
    price102: `marked` (Free's deck) puts "Made with StratLab · stratlab.studio" and the theme's public link on every page; it is kept in
    memory only, under its own key, so it is never the sample deck nor the file a paid plan gets. rm199: the engine's own file only (the
    version the dive serves); with no version that passes, DeckNotReady. us211: `wait` (a person's request): the page's kept version and a
    file drawn behind it, waited for so long, then Preparing; None (a job) makes both in the call."""
    today = datetime.now(R.IST).date()
    stamp = int(float(m.get("generated_at") or 0))
    replaced_n = (m.get("placements") or {}).get("replaced")         # r572: a map placed again on new words is a new read of the theme
    seen = (NEWS_CACHE.get((r, theme.lower(), int(float(theme_base.for_figures(m)[0].get("generated_at") or 0)))) is not None,
            bool((IPO_CACHE.get((r, theme.lower(), stamp)) or {}).get("checked")))     # a part read since is in a new file
    # R29 (P0, the live R27 Banks deck: 7 of 19 banks' filed figures): the dive first, so the key says how many companies' filed figures it
    # still waits for; a deck made while they are read is kept under that count and made again from the fuller dive once they are in
    dive = page_dive(r, theme, m, profile, asked=True) if wait is not None else engine_dive(r, theme, m, dive_of(r, theme, m), profile)
    waiting = figures_waiting(dive)
    # polish171: an engine version's deck is the engine's own laid-out document, the one its gates graded (theme_engine/files.py), under a
    # key of its own; rm199: with no engine version served, none (never v1's, nor one kept from before)
    drawn = engine_drawn(r, theme, m, dive)
    if not drawn:
        raise DeckNotReady(theme, "deck")
    key = deck_key(r, theme, format, today, f"{stamp}.{replaced_n}" if replaced_n else stamp, biz, seen, waiting,
                   str(dive.get("as_of") or "")[:10]) + engine_key(r, theme, m, dive) + drawn
    if marked:
        key = key + ("made-with",)
    body = DECK_CACHE.get(key)
    if body is None:
        # R20: kept in the shared store too (a restart or a deploy doesn't redraw it), with its gate for Admin -> Decks and library and the sample
        # deck; R29: not while it still waits for filed figures; price102: a Free plan's marked file in memory only
        return _file_behind(key, lambda: drawn_file("analysis", key, f"{theme} ({format.upper()}, {today.isoformat()})", r, theme, m, dive, profile,
                                                    format, marked, keep=not marked and not waiting), wait, theme)
    return body


# guide164 (the owner, 10-11 Dec: "make 2 separate decks, one of the analysis and one of how the industry works"): the theme's industry guide
# (theme_engine/docs/guide.py), PDF or PowerPoint, beside the analysis deck. The same plan rules and the same month's mark as the theme's deck, so a theme's
# guide and its analysis deck in one month are one deck, never counted twice.
def guide_file_name(theme: str, r: str, fmt: str, day: date) -> str:
    """The guide's file name, as the page saves it: "StratLab - NBFCs industry guide (India) - 11 Dec 2026.pdf"."""
    return deck_file_name(theme, r, fmt, day).replace(" theme (", " industry guide (", 1)


@router.get("/theme-dive/guide")
def theme_dive_guide(q: str, region: str = "IN", format: str = "pdf", profile=Depends(current_profile)):
    """The theme's "How the industry works" guide as slides (the theme engine's docs/guide.py): counted as the theme's deck of the month (the
    analysis deck's own mark), a file made today for the same read of the theme kept in DECK_CACHE and sent again at once."""
    from .. import main
    if format not in ("pptx", "pdf"):
        err(400, "bad_format", "Pick PowerPoint or PDF.")
    if why := plans.deck_refusal(profile, "theme", format):
        main.upgrade(why, "deck_limit")
    R = _routes()
    pending: list = []
    r, theme, m = map_for_deck(R, profile, region, q, pending=pending)
    mark = main.check_deep(profile, "deck", "", r, mark=f"deck:theme:{r}:{theme_data.slug(theme)}")
    if pending and pending[0]:
        from fastapi.responses import JSONResponse
        return JSONResponse({"preparing": True, "retry_after": DECK_RETRY,
                             "message": "Preparing the guide: the theme is being checked again under the current rules." if m.get("_older")
                             else "Preparing the guide: the AI map is being written."}, status_code=202)
    # guide168: the guide is built around the theme's industry primer (deckkit/primer.py), written once a map in the background; while it is
    # being written the page asks again, as it does for the map; a primer that failed is not waited for (the guide's fallbacks stand in)
    primer, writing = primer_for(r, theme, m)
    if writing:
        from fastapi.responses import JSONResponse
        return JSONResponse({"preparing": True, "retry_after": DECK_RETRY,
                             "message": "Preparing the guide: the industry primer is being written."}, status_code=202)
    try:
        body = guide_file(R, r, theme, m, profile, format, marked=plans.deck_rules(profile)["mark"], primer=primer, wait=PAGE_WAIT)
    except Preparing as e:                     # us211: nothing counted; the page asks again
        return preparing(str(e))
    except DeckNotReady as e:                  # rm199: no version passes: said plainly, nothing counted
        err(503, "deck_not_ready", str(e))
    out = engine_door.answer(body, MEDIA[format], guide_file_name(theme, r, format, market_day(r)))
    if mark:                                   # counted once the file is made, under the analysis deck's mark (one deck a theme a month)
        db.add_usage(profile["id"], "deck")
        db.add_usage(profile["id"], mark)
    from .. import refunds
    refunds.downloaded(profile, refunds.PLAN_FILE)
    return out


PRIMER_WAIT = 8.0            # guide168: seconds a guide request waits for the industry primer being written before answering "preparing"


def primer_for(r: str, theme: str, m: dict, wait: float | None = None) -> tuple[dict | None, bool]:
    """guide168: (the theme map's industry primer, whether it is being written). The kept primer when there is one (the shared store, one
    a map: guide_primer.stored); else it is asked for once, in the theme AI parts' background thread (later: a second request joins the one
    running, a failed one is asked again only FAIL_WAIT after), and waited for at most PRIMER_WAIT. ({} or None, False) when it gave nothing
    usable or failed: the guide is made without it."""
    from ..deckkit import primer as guide_primer
    got = guide_primer.stored(r, theme, m)
    if got is not None:
        return got, False
    if not float(m.get("generated_at") or 0):
        return None, False
    key = ("primer",) + tuple(guide_primer.primer_key(r, theme, m))
    j = later(key, lambda: guide_primer.write(r, theme, m, _ask), wait=PRIMER_WAIT if wait is None else wait)
    got = guide_primer.stored(r, theme, m)
    if got is not None:
        return got, False
    return None, j["state"] == "running"


def guide_file(R, r: str, theme: str, m: dict, profile: dict, format: str, marked: bool = False, primer: dict | None = None,
               wait: float | None = None) -> bytes:
    """The guide's file for the checked map: the one kept today for the same read (DECK_CACHE, under the analysis deck's key and the primer
    it is built on), else drawn by the engine (docs/guide.py) with the industry primer (guide168). rm199: the engine's own guide only; with
    no version that passes, DeckNotReady."""
    from ..deckkit import primer as guide_primer
    today = datetime.now(R.IST).date()
    stamp = int(float(m.get("generated_at") or 0))
    replaced_n = (m.get("placements") or {}).get("replaced")
    seen = (NEWS_CACHE.get((r, theme.lower(), int(float(theme_base.for_figures(m)[0].get("generated_at") or 0)))) is not None,
            bool((IPO_CACHE.get((r, theme.lower(), stamp)) or {}).get("checked")))
    dive = page_dive(r, theme, m, profile, asked=True) if wait is not None else engine_dive(r, theme, m, dive_of(r, theme, m), profile)
    drawn = engine_drawn(r, theme, m, dive)          # polish171: the engine draws the guide (an engine version served)
    if not drawn:
        raise DeckNotReady(theme, "guide")     # rm199: the guide comes only from the engine (docs/guide.py)
    key = deck_key(r, theme, format, today, f"{stamp}.{replaced_n}" if replaced_n else stamp, False, seen, figures_waiting(dive),
                   str(dive.get("as_of") or "")[:10]) + ("guide", f"pr{guide_primer.PRIMER_VERSION}",
                                                         guide_primer.digest(primer)) + (("made-with",) if marked else ()) \
        + engine_key(r, theme, m, dive) + drawn
    body = DECK_CACHE.get(key)
    if body is None:
        # polish171: the engine's own guide, the one graded (theme_engine/files.py), on its own key
        return _file_behind(key, lambda: drawn_file("guide", key, "", r, theme, m, dive, profile, format, marked, keep=False, primer=primer),
                            wait, theme, "guide")
    return body


# e85 (LIVE21A-018: the /plans sample deck "Prices as of 19 Nov 2026" at 18:44 UTC, made 13:00 UTC, 5 h after the 20 Nov India closes
# landed): the sample is a deck someone made (sample_deck.pick prefers the newest close among those kept), and nothing made one at the new
# close until a user did. The offered sample's theme gets its PDF made again once its dive is at a newer close than the deck's prices
# (theme_recheck's job, when its queue is empty: at most every IDLE seconds, one deck, in the memory guard's turn), once a close
_SAMPLE_TRIED: dict = {}          # (market, theme, close) -> when it was made or tried (bounded)


def refresh_sample(profile: dict) -> str | None:
    """e85: the offered sample deck made again at its theme's newer close (a PDF, no plan-only part); the close it was made at, or None when
    nothing was due (no sample, its dive still at the deck's close, being worked out, or tried at this close already).
    Release 232 (25 Dec, a holiday: Release 230 took the symbols out of every deck, and the sample kept them until Monday's close): one drawn
    by an earlier release's pages is due at the same close too."""
    from .. import engine_watch, sample_deck
    from ..theme_engine import files
    row = sample_deck.chosen()
    # rm199: with no engine-drawn sample kept yet (a v1 file is never offered), the sample theme's deck is made
    region, name = (row.get("region"), sample_deck._name(row.get("label") or "")) if row else (sample_deck.SAMPLE_THEME[0], sample_deck.SAMPLE_NAME)
    R = _routes()
    pending: list = []
    r, theme, m = map_for_deck(R, profile, region, name, wait=0, pending=pending)
    if (pending and pending[0]) or not (m.get("placements") or {}).get("checked"):
        return None
    dive = dive_of(r, theme, m)
    close = str(dive.get("as_of") or "")[:10]
    if dive.get("updating") or not close:
        return None
    meta = (row or {}).get("meta") or {}
    prices, drawn = str(meta.get("prices") or "")[:10], ".".join(files.drawn_by())
    if row and (close < prices or (close == prices and meta.get("drawn") == drawn)):
        return None
    k = (r, theme.lower(), close)
    if k in _SAMPLE_TRIED:
        return None
    if len(_SAMPLE_TRIED) > 64:
        _SAMPLE_TRIED.clear()
    _SAMPLE_TRIED[k] = time.time()
    computed.last_unkept.pop("deck:theme", None)
    try:
        deck_file(R, r, theme, m, profile, "pdf", False)
    except DeckNotReady as e:                  # rm199: no engine version passes: no sample made at this close
        engine_watch.missing("theme", r, sample_deck.SAMPLE_NAME, theme, str(e)[:200], part=sample_deck.PART)
        return None
    if computed.last_unkept.get("deck:theme"):       # Release 229: "made again" was said every night of a deck past the store's limit, and none was offered
        engine_watch.missing("theme", r, sample_deck.SAMPLE_NAME, theme, f"made and not kept, too big: {computed.last_unkept['deck:theme']}", part=sample_deck.PART)
        return None
    engine_watch.passed("theme", r, sample_deck.SAMPLE_NAME, part=sample_deck.PART)
    return close


@router.get("/theme-dive/workbook")
def theme_dive_workbook(q: str, region: str = "IN", profile=Depends(current_profile)):
    """f4: the theme as an Excel workbook. Basic and up (plans.py "theme_workbook"); counted as the theme's deck of the month, so a theme's
    PDF, PowerPoint and workbook are one deck (Basic 5 a month, Pro unlimited). wb211: made from the model the deck and the page are served
    from (theme_engine/docs/workbook.py), and answered as the deck is: 202 while its first page is being made, 503 with no version that
    passes; nothing counted for either."""
    from .. import main
    main.need(profile, "theme_workbook", "A theme's workbook (Excel)")
    R = _routes()
    pending: list = []
    r, theme, m = map_for_deck(R, profile, region, q, pending=pending)
    mark = main.check_deep(profile, "deck", "", r, mark=f"deck:theme:{r}:{theme_data.slug(theme)}")
    if pending and pending[0]:
        from fastapi.responses import JSONResponse
        return JSONResponse({"preparing": True, "retry_after": DECK_RETRY,
                             "message": "Preparing the workbook: the AI map is being written."}, status_code=202)
    try:
        body = workbook_file(r, theme, m, profile, wait=PAGE_WAIT)
    except Preparing as e:                     # us211: nothing counted; the page asks again
        return preparing(str(e))
    except DeckNotReady as e:                  # rm199: no version passes: said plainly, nothing counted
        err(503, "deck_not_ready", str(e))
    out = engine_door.answer(body, MEDIA["xlsx"], deck_file_name(theme, r, "xlsx", market_day(r)))
    if mark:
        db.add_usage(profile["id"], "deck")
        db.add_usage(profile["id"], mark)
    from .. import refunds
    refunds.downloaded(profile, refunds.PLAN_FILE)
    return out


def workbook_file(r: str, theme: str, m: dict, profile: dict, wait: float | None = None) -> bytes:
    """wb211: the theme's workbook for the version the deck serves (page_dive): the one made today from the same model (DECK_CACHE, in
    memory only: it is made in a second or two), else made behind the request (_file_behind). With no version that passes, DeckNotReady."""
    from ..theme_engine import files
    from ..theme_engine.docs import workbook
    dive = page_dive(r, theme, m, profile, wait=wait, asked=True)
    if not files.renders(r, theme, m, dive):
        raise DeckNotReady(theme, "workbook")
    today = market_day(r)
    key = ("workbook", r, theme.lower(), today.isoformat(), f"wb{workbook.VERSION}") + engine_key(r, theme, m, dive)
    body = DECK_CACHE.get(key)
    if body is not None:
        return body

    def make() -> bytes:
        got = files.workbook_for(r, theme, m, dive, profile, today)
        if got is None:
            raise DeckNotReady(theme, "workbook")
        DECK_CACHE.set(key, got, DECK_TTL, size=len(got))
        return got
    return _file_behind(key, make, wait, theme, "workbook")


def served_model(dive: dict, profile: dict | None):
    """The engine's model behind the served dive, as this reader is shown it; None with no engine version or when it can't be read."""
    if not (dive or {}).get("engine_key"):
        return None
    try:
        from ..theme_engine import files
        from ..theme_engine.store import Store
        return files.model_of(dive, profile, Store())
    except Exception as e:
        print("theme: the companies' list has no model:", type(e).__name__, str(e)[:120])
        return None


def engine_rows(model) -> dict[str, dict]:
    """R212: {symbol: its figures as the theme's deck, page and workbook print them} for every company the served model counts. A figure the medians
    leave out keeps the word the deck prints for it ("n.m.", "n.a."); one not stored is blank."""
    from ..theme_engine.docs import refs
    out: dict[str, dict] = {}
    for x in model.layers:
        for sym in x.members:
            row = {"layer": x.def_.name, "year": None}
            for key, k in (("revenue", "revenue"), ("cap", "cap"), ("ebitda", "ebitda"), ("net", "net"), ("roce", "roce")):
                fv = refs.company_figure(model, sym, k)
                word = "" if fv is None else refs.display(model, f"co:{sym}:{k}")
                row[key] = float(fv.value) if fv is not None and fv.usable() else (word if word.startswith("n.") else None)
                if key == "revenue" and fv is not None:
                    row["year"] = fv.period.label or None
            out[sym] = row
    return out


def companies_csv(m: dict, dive: dict, r: str, model=None) -> bytes:
    """Every company in the theme as a CSV, the rows of the page's company list (members_of): raw figures, each with its unit in the
    column's name, and a cell that starts like a formula written as text. R212 (the owner's Automotive downloads of 24 Dec disagreed): with the
    engine's `model`, a company it counts has the deck's own part and figures, and the last column says which companies those are."""
    import csv
    import io
    unit = dive.get("unit") or ("₹ crore" if r == "IN" else "$ million")
    cap = "₹ crore" if r == "IN" else "$ million"
    head = ["Company", "Symbol", "Layer", "Industry", f"Market value ({cap})", f"Revenue ({unit})", "EBITDA margin (%)", "Net margin (%)",
            "ROCE (%)", "Year of the figures", "In the theme by", "What it does, in its own words", "Counted in the theme's figures"]
    counted = engine_rows(model) if model is not None else {}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(head)
    said: list = []

    def line(x: dict, yes) -> None:
        nm = x.get("nm") or []                # r62 (LIVE10A-018): n.m. as on the deck, never "−32423.1"
        row = [x["name"], x["symbol"], x["layer"], x.get("industry"), x.get("cap"), x.get("revenue"),
               "n.m." if "ebitda" in nm else x.get("ebitda"), "n.m." if "net" in nm else x.get("net"),
               x.get("roce"), x.get("year"), x.get("by"), x.get("what"), yes]
        said.append(row)
        w.writerow(["" if v is None else (f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" else v) for v in row])
    done = set()
    from .theme_kinds import said_plainly
    for x in said_plainly(members_of(m, dive), m):
        own = counted.get(x["symbol"])
        done.add(x["symbol"])
        line({**x, "nm": [], **own} if own else x, None if model is None else "Yes" if own else "No")
    for sym, own in counted.items():          # counted by the deck, not on the older list
        if sym not in done:
            line({"name": model.companies[sym].company.name or sym, "symbol": sym, **own}, "Yes")
    if model is not None and (n := sum(x[-1] == "Yes" for x in said)) != len(counted):          # ov252: the deck's own count, a row each
        raise engine_door.Refused([engine_door._f("Z7", "list", f"{n} companies said to be counted, the deck counts {len(counted)}")])
    return engine_door.table(("\ufeff" + buf.getvalue()).encode("utf-8"), said, "list")


@router.get("/theme-dive/companies.csv")
def theme_dive_companies_csv(q: str, region: str = "IN", profile=Depends(current_profile)):
    """Every company in the theme as a CSV (the page's company list with the dive's figures). A download, so Basic and up with the theme's
    workbook (plans.py "theme_workbook"); Free sees the same companies on the page. Not counted as a deck."""
    from .. import main
    main.need(profile, "theme_workbook", "Downloading a theme's companies as a CSV")
    R = _routes()
    pending: list = []
    r, theme, m = map_for_deck(R, profile, region, q, pending=pending)
    if pending and pending[0]:
        from fastapi.responses import JSONResponse
        return JSONResponse({"preparing": True, "retry_after": DECK_RETRY,
                             "message": "Preparing the list: the AI map is being written."}, status_code=202)
    try:
        rows = kept_or_preparing(r, theme, m)
        body = companies_csv(m, rows, r, served_model(page_dive(r, theme, m, profile, wait=PAGE_WAIT, asked=True), profile))
    except Preparing as e:
        return preparing(str(e))
    except engine_door.Refused as e:
        engine_door.tell("theme", r, theme_data.slug(theme), theme, e.findings, "companies list")
        err(503, "list_not_ready", "The list is being checked: it did not pass our last check. We have been told.")
    today = datetime.now(R.IST).date()
    name = f"stratlab-theme-{theme_data.slug(theme)}-{r.lower()}-companies-{today.isoformat()}.csv"      # as every table CSV is named (lib/csv.ts csvName)
    return engine_door.answer(body, "text/csv; charset=utf-8", name, {"Cache-Control": "private, no-store"})

# ---------- business updates ----------
def business_reader():
    """symbol -> the company's headline operating figure from the business updates already read and stored (biz_updates), or None."""
    from .. import biz_updates

    def read(sym):
        reads = biz_updates.stored(sym)
        if not reads:
            return None
        return biz_updates.row_of(biz_updates.series(reads))
    return read


@router.get("/theme-dive/business")
def theme_dive_business(q: str, region: str = "IN", profile=Depends(current_profile)):
    """The theme's operating figures from business updates, by layer and sub-theme. Basic and up, as the Business updates page is."""
    from .. import biz_updates
    R = _routes()
    if region.upper() != "IN":
        return R.ok({"allowed": True, "layers": [], "subs": [], "companies": 0, "of": 0})
    if not biz_updates._allowed(profile):
        return R.ok({"allowed": False, "layers": [], "subs": [], "companies": 0, "of": 0})
    r, theme, m, _ = R.theme_map(profile, region, q)
    return R.ok(business_of(r, checked(r, theme, m)))


def business_of(r: str, m: dict) -> dict:
    """The theme's business-update figures by layer and sub-theme (the page's section and the deck's slides)."""
    m = theme_base.for_figures(m)[0]
    names = _map_names(m)
    blocks = [{"layer": v.get("layer") or "", "companies": [{"symbol": c["ticker"]} for c in v.get("companies") or []]} for v in m.get("value_chain") or []]
    subs = [{"name": v.get("name") or "", "companies": [{"symbol": c["ticker"]} for c in v.get("companies") or []]} for v in m.get("sub_themes") or []]
    return {"allowed": True, **one_unit_section(theme_data.business_section(blocks, subs, names, business_reader()))}


def one_unit_section(sec: dict) -> dict:
    """r66e (LIVE12A-006: the app's Private banks page still "₹33,275 billion", "₹1,702 billion" beside "₹ crore" figures; r63e's one-unit rule
    held only for the deck's table): the page's operating figures in one money unit for the whole section, as the deck prints them
    (deck.one_money_unit: rupees in crore, another currency in the scale most of its rows file)."""
    from ..deckkit import figures as deckfig
    groups = [("layers", i, g) for i, g in enumerate(sec.get("layers") or [])] + [("subs", i, g) for i, g in enumerate(sec.get("subs") or [])]
    flat = []
    for kind, i, g in groups:
        flat.append({"group": (kind, i)})
        flat += list(g.get("rows") or [])
    out, at = {}, None
    for r in deckfig.one_money_unit(flat):
        if isinstance(r, dict) and "group" in r:
            at = r["group"]
            out[at] = []
        else:
            out[at].append(r)
    return {**sec, "layers": [{**g, "rows": out.get(("layers", i), [])} for _, i, g in groups if _ == "layers"],
            "subs": [{**g, "rows": out.get(("subs", i), [])} for _, i, g in groups if _ == "subs"]}


# ---------- new listings ----------
IPO_CACHE = TTLCache(max_items=24, max_bytes=512 * 1024)
IPO_DAYS = 365                  # issues that listed this recently, and every issue still to come or open


def ipo_items(region: str, today: date) -> list[dict]:
    """The IPO tracker's issues that are open, coming, awaiting listing or listed in the last year, as {id, name, text, row}."""
    from .. import ipo
    out = []
    for row in ipo.load(region)["rows"]:
        pub = ipo.public(row)
        if pub.get("stage") in (None, "withdrawn", "social", "filed") or row.get("social"):
            continue
        if pub["stage"] == "listed":
            listed = str(pub.get("listing") or "")[:10]
            if not listed or listed < (today - timedelta(days=IPO_DAYS)).isoformat():
                continue
        text = " ".join(x for x in (pub.get("name"), pub.get("industry"), str(pub.get("issue_text") or "")[:500]) if x)
        out.append({"id": pub["id"], "name": pub.get("name") or "", "text": text, "pub": pub})
    return out


LISTINGS_WAIT = 8.0          # seconds the page's request waits for the listings' match before answering "pending"


def match_theme_listings(r: str, theme: str, m: dict, key: tuple, skey: list) -> None:
    """The theme's new listings matched and kept (IPO_CACHE, and the shared store for everyone); nothing kept when the tracker or the AI
    can't answer, so a later ask tries again."""
    today = datetime.now(timezone.utc).date()
    try:
        items = ipo_items(r, today)
    except Exception as e:
        print("theme listings: tracker not read:", type(e).__name__, str(e)[:100])
        return
    try:
        with _ai_gate:
            hits = theme_check.match_listings(items, m, _ask, theme, VERDICTS)
    except AIError:
        return
    by = {i["id"]: i["pub"] for i in items}
    rows = []
    for h in hits:
        p = by.get(h["id"])
        if not p:
            continue
        rows.append({"id": h["id"], "name": p.get("name"), "symbol": p.get("symbol"), "stage": p.get("stage"), "industry": p.get("industry"),
                     "open": p.get("open"), "close": p.get("close"), "listing": p.get("listing"), "groups": h["groups"], "what": h["what"]})
    hit = {"items": rows, "checked": True}
    IPO_CACHE.set(key, hit, 6 * 3600)
    computed.put("theme:listings", skey, hit, label=m.get("sector") or theme, region=r)


@router.get("/theme-dive/listings")
def theme_dive_listings(q: str, region: str = "IN", profile=Depends(current_profile)):
    """New issues in the IPO tracker that belong in the theme, each kept only with words from its own offer that show the work."""
    R = _routes()
    r, theme, m, _ = R.theme_map(profile, region, q)
    m = checked(r, theme, m)
    m = {**m, "value_chain": [v for v in m.get("value_chain") or [] if not v.get("official")]}     # an official industry's layer has no work to match an offer on
    key = (r, theme.lower(), int(float(m.get("generated_at") or 0)))
    skey = [r, m.get("_library") or theme_library.normalise(theme, r), key[2]]
    kept = computed.get("theme:listings", skey)       # R19: kept for everyone with the theme's read
    hit = kept["value"] if kept is not None else IPO_CACHE.get(key)
    if kept is not None:
        IPO_CACHE.set(key, hit, 6 * 3600)              # (the deck reads the page's listings here)
    if hit is None:
        # LIVE7A-007: the matching is the AI's work and waits its turn behind other themes' (_ai_gate), so the page's request no longer
        # waits for it (an India theme's request outlasted the hosting's time limit, whose error reply the browser can't read): it runs
        # beside the request, which waits LISTINGS_WAIT at most and otherwise answers "pending" for the page to ask again
        j = later(("listings",) + key, lambda: match_theme_listings(r, theme, m, key, skey), wait=LISTINGS_WAIT)
        hit = IPO_CACHE.get(key)
        if hit is None:
            return R.ok({"items": [], "checked": False, **({"pending": True} if j.get("state") == "running" else {})})
    return R.ok(hit)


# ---------- prices ----------
def bars_loader(region: str):
    """symbol -> daily candles of three years and a bit, from the same source the company pages read; raises when the sources are busy. Settled
    closes only (ov r43: the running candle of a session still open stood as a close, so a theme said "prices of 28 Oct" at eleven that morning
    beside its figures at the 27 Oct close, and its returns ran to a price that wasn't one)."""
    from .. import main, stock_pages, universes
    reg = main.markets

    def load(sym):
        ids, _ = universes.resolve(reg, region, [{"symbol": sym}])
        if not ids:
            return []
        prov, inst = reg.resolve(ids[0])
        if not prov or not inst:
            return []
        return stock_pages.closed_bars(prov.history(inst, "1d", 1200), region)
    return load


def bench_loader(region: str):
    from .. import main, rotation, stock_pages
    reg = main.markets

    def load():
        bid, sym = rotation.benchmark_id(reg, region)
        prov, inst = reg.resolve(bid)
        return sym, stock_pages.closed_bars(prov.history(inst, "1d", 1200), region)
    return load


def _price_ttl(region: str) -> int:
    try:
        from .. import main
        return main._chart_ttl(region)
    except Exception:
        return 900


def daily_rows(region: str) -> tuple[dict, str | None, dict]:
    """(each company's stored daily row, their day, each group's index row) from the heatmap's store, the rows the daily breadth run keeps
    after each close (LIVE7A-002: a theme's companies whose candles aren't read yet are shown from these at once). Empty when not stored."""
    try:
        from .. import heatmap
        got = heatmap.load(region)
        return got.get("stocks") or {}, got.get("day"), got.get("index") or {}
    except Exception as e:
        print("theme prices: daily rows not read:", type(e).__name__, str(e)[:100])
        return {}, None, {}


BENCH_GROUP = {"IN": "nifty500", "US": "sp500"}       # the breadth group whose stored index closes stand in for the benchmark's own read


def stored_bench(region: str) -> tuple[str | None, list]:
    """(the benchmark's name, its daily closes as [{"t", "c"}]) from the closes the daily breadth run stores with its group (the index's
    close of each day), for when the benchmark's own candles can't be read (LIVE7A-002: the India pages' index column was "–" on every row)."""
    try:
        from .. import breadth
        g = BENCH_GROUP.get(region)
        rows = breadth.load_hist(g) if g else {}
        bars = [{"t": d, "c": r[-1]} for d, r in sorted(rows.items()) if isinstance(r, list) and r and isinstance(r[-1], (int, float)) and r[-1] > 0]
        return (breadth.GROUPS[g]["index"] if len(bars) >= 2 else None), bars
    except Exception as e:
        print("theme prices: stored index closes not read:", type(e).__name__, str(e)[:100])
        return None, []


def bench_bars(region: str, bench, now: bool = True) -> tuple[str | None, list]:
    """(the benchmark's name, its daily closes [{"t", "c"}]): kept beside the companies' (it was read again on every request), its own
    candles first, else the index closes the breadth run stores. `now` False (S9): the stored closes at once when there are any, and its own
    candles read behind the request."""
    key = f"{region}:^bench"
    hit = PRICE_CACHE.get(key)
    if hit:
        return hit.get("name"), hit.get("bars") or []
    if not now:
        name, bars = stored_bench(region)
        if len(bars) >= 2:
            price_behind(region, ["^bench"], lambda _: bench_bars(region, bench))
            return name, bars
    name, bars = None, []
    try:
        name, raw = bench()
        bars = [{"t": str(b.get("t"))[:10], "c": b.get("c")} for b in raw or [] if isinstance(b, dict) and b.get("t") is not None]
    except Exception as e:
        print("theme prices: index not read:", type(e).__name__, str(e)[:100])
    if len(theme_prices._pairs(bars)) < 2:
        name, bars = stored_bench(region)
    if len(bars) >= 2:
        PRICE_CACHE.set(key, {"name": name, "bars": bars}, _price_ttl(region))
    return name, bars


def price_behind(region: str, syms: list[str], load) -> int:
    """Queue companies whose candles a request had no time for; one worker reads them at PRICE_READS_PER_MINUTE (bounded queue). The
    number queued now."""
    if not PRICE_BEHIND or not syms:
        return 0
    with _behind_lock:
        for sym in syms:
            k = f"{region}:{sym}"
            if k not in _behind and len(_behind) < PRICE_BEHIND_MAX and PRICE_CACHE.get(k) is None:
                _behind[k] = load
        n, start = len(_behind), not _behind_running[0] and bool(_behind)
        if start:
            _behind_running[0] = True
    if start:
        threading.Thread(target=_price_worker, daemon=True, name="theme-prices-behind").start()
    return n


def _price_worker():
    try:
        while True:
            with _behind_lock:
                if not _behind:
                    _behind_running[0] = False
                    return
                k = next(iter(_behind))
                load = _behind.pop(k)
            if PRICE_CACHE.get(k) is not None:
                continue
            while not price_reads.hit("all", PRICE_READS_PER_MINUTE):
                time.sleep(3)
            region, sym = k.split(":", 1)
            if sym == "^bench":                  # the index's own candles: bench_bars keeps them itself, and tries again on a later request
                load(sym)
                continue
            try:
                PRICE_CACHE.set(k, theme_prices.reduce_bars(load(sym)) or {}, _price_ttl(region))
            except Exception as e:
                print("theme prices behind: candles not read:", sym, type(e).__name__, str(e)[:100])
    except Exception as e:                       # the next request starts it again
        print("theme prices behind:", str(e)[:120])
        with _behind_lock:
            _behind_running[0] = False


def stored_first(region: str, syms: list[str], stocks: dict) -> bool:
    """S9: whether the day's stored rows show enough to answer without reading a candle now: the reader behind is on, and at least half of the
    companies whose candles aren't kept have a row (with none missing, there is nothing to read)."""
    todo = [s for s in syms if PRICE_CACHE.get(f"{region}:{s}") is None]
    return PRICE_BEHIND and 2 * sum(1 for s in todo if stocks.get(s)) >= len(todo)


def gather_prices(region: str, members: list[tuple[str, str]], load, bench, budget: float = PRICE_BUDGET, daily=None, now: bool = True) -> dict:
    """The price section for the members, reading each company's candles that isn't already reduced and kept; a company whose read has
    to wait (the minute's allowance is used, or the time is up) is counted as pending and read on a later request, shown meanwhile from its
    stored daily row (`daily`: daily_rows(region)) when it has one (LIVE7A-002). `now` False: nothing is read here, all of it behind (S9)."""
    started = time.monotonic()
    reduced: dict = {}
    todo = []
    for sym, _ in members:
        hit = PRICE_CACHE.get(f"{region}:{sym}")
        if hit is not None:
            reduced[sym] = hit or None
        else:
            todo.append(sym)

    def one(sym):
        if time.monotonic() - started > budget or not price_reads.hit("all", PRICE_READS_PER_MINUTE):
            return sym, "late"
        try:
            return sym, theme_prices.reduce_bars(load(sym))
        except Exception as e:
            print("theme prices: candles not read:", sym, type(e).__name__, str(e)[:100])
            return sym, "late"
    if todo and now:
        with ThreadPoolExecutor(max_workers=min(4, len(todo))) as pool:
            for sym, red in pool.map(one, todo):
                if red == "late":
                    continue
                PRICE_CACHE.set(f"{region}:{sym}", red or {}, _price_ttl(region))
                reduced[sym] = red
    pending = sum(1 for s, _ in members if s not in reduced)
    if pending and budget > 0:
        price_behind(region, [s for s, _ in members if s not in reduced], load)
    stocks, day, _ = daily if daily is not None else ({}, None, {})
    for s, _ in members:
        if s not in reduced:
            got = theme_prices.from_daily_row(stocks.get(s), day)
            if got:
                reduced[s] = got
    bname, bbars = bench_bars(region, bench, now)
    # the index to the companies' last close, so both columns run to the same day ("Over, to ...")
    last = max((str(x["date"]) for x in reduced.values() if x), default=None)
    bred = theme_prices.reduce_bars([b for b in bbars if not last or str(b.get("t"))[:10] <= last])
    return theme_prices.compute(members, reduced, bred, bname or "", pending)


def price_order(m: dict, placed: dict, counted: str = "") -> list[tuple[str, str]]:
    """Whose prices are read, in the order they are read in: the companies the page counts in the theme's totals (`counted`, the symbols the page holds;
    only ones of this theme's own map are taken), then the rest, each largest first. r250 (the live US Gold miners, 27 Dec): read from A to Z, 20 a
    minute, the page's headline stood on the 3 companies read by "CLF", and 10 of the 23 it counts were outside the 100 largest and never read."""
    names, cap = _map_names(m), {}
    for grp in (m.get("value_chain") or []) + (m.get("sub_themes") or []):
        for c in grp.get("companies") or []:
            cap[c["ticker"]] = max(cap.get(c["ticker"], 0), c.get("cap") or 0)
    first = [s for s in dict.fromkeys(counted.upper().split(",")[:theme_base.FIGURES_MAX]) if s in names]
    size = lambda s: (-cap.get(s, 0), s)      # noqa: E731
    head = sorted(first, key=size)
    return [(s, placed.get(s) or names.get(s) or s) for s in head + sorted((s for s in placed if s not in set(first)), key=size)]


@router.get("/theme-dive/prices")
def theme_dive_prices(q: str, region: str = "IN", counted: str = "", profile=Depends(current_profile)):
    R = _routes()
    r, theme, m, _ = R.theme_map(profile, region, q)
    m_ = checked(r, theme, m)
    apart = kept_apart(r, theme, with_descriptions(r, m_))     # e89: no price count of a company kept out of every figure (floor, demerged)
    m = theme_base.for_figures(m_)[0]
    names = _map_names(m)
    placed = {c["ticker"]: names.get(c["ticker"]) for grp in (m.get("value_chain") or []) + (m.get("sub_themes") or []) for c in grp.get("companies") or []
              if c["ticker"] not in apart}
    members = price_order(m_, placed, counted)
    if not members:
        return R.ok({"companies": [], "pending": 0, "line": None, "returns": None, "median": {}, "benchmark": ""})
    # S9 (Release 225; Biotech's prices answered in 5.5 s, the request reading candles for its time limit): once the day's stored rows have most
    # of the companies still to be read, it answers from those at once and the candles are read behind it (the page asks again as they come)
    daily = daily_rows(r)
    if stored_first(r, [s for s, _ in members], daily[0]):
        return R.ok(gather_prices(r, members, bars_loader(r), bench_loader(r), daily=daily, now=False))
    if not _price_gate.acquire(timeout=PRICE_BUDGET + 3):
        err(503, "busy", "Prices are busy right now. Try again in a minute.")
    try:
        out = gather_prices(r, members, bars_loader(r), bench_loader(r), daily=daily)
    finally:
        _price_gate.release()
    return R.ok(out)


# ---------- news ----------
NEWS_COMPANIES = 6            # the largest companies whose news is searched
NEWS_ITEMS = 20


def theme_news(region: str, theme: str, members: list[dict], search, today: date) -> list[dict]:
    """The latest dated items for a theme: exchange filings kept on each company's page (a company's own announcements), and headlines found
    for the theme and its largest companies. `members`: [{symbol, name, cap, filings}]. Newest first; a headline appears once."""
    items = []
    for c in members:
        for f in c.get("filings") or []:
            items.append({"at": f.get("at"), "headline": f.get("name") or f.get("title"), "company": c["name"], "symbol": c["symbol"],
                          "source": "Exchange filing" if region == "IN" else "SEC filing", "url": f.get("url") or "", "kind": "filing"})
    queries = [(theme, None)] + [(f"{c['name']} share price" if region == "IN" else f"{c['name']} stock", c) for c in sorted(members, key=lambda c: -(c.get("cap") or 0))[:NEWS_COMPANIES]]

    def one(item):
        q, c = item
        try:
            rows = search(q)
        except Exception as e:
            print("theme news: not read:", q, type(e).__name__, str(e)[:100])
            return []
        out = []
        for n in rows:
            if c and not company_headline(c["name"], c["symbol"], n["headline"]):
                continue
            out.append({"at": n.get("at"), "headline": n["headline"], "company": c["name"] if c else None, "symbol": c["symbol"] if c else None,
                        "source": n.get("source") or "", "url": n.get("url") or "", "kind": "news"})
        return out
    with ThreadPoolExecutor(max_workers=3) as pool:
        for rows in pool.map(one, queries):
            items += rows
    seen, out = set(), []
    items = [i for i in items if theme_data.headline_kept(i, region)]          # no quote pages, picks or other markets' news (R16)
    for i in sorted((i for i in items if i.get("at") and i.get("headline")), key=lambda i: str(i["at"]), reverse=True):
        k = " ".join(str(i["headline"]).lower().split())[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append({**i, "at": str(i["at"])[:10]})
    return out[:NEWS_ITEMS]


@router.get("/theme-dive/news")
def theme_dive_news(q: str, region: str = "IN", profile=Depends(current_profile)):
    R = _routes()
    r, theme, m, _ = R.theme_map(profile, region, q)
    m = theme_base.for_figures(checked(r, theme, m))[0]
    key = [r, m.get("_library") or theme_library.normalise(theme, r), int(float(m.get("generated_at") or 0))]
    kept = computed.get("theme:news", key)            # R19: kept for everyone with the theme's read; a Refresh of the theme is a new key
    hit = kept["value"] if kept is not None else None
    if hit is not None:
        # a list kept before today's rules is served by them too (LIVE6-018: quote pages and a row with no source were kept)
        hit = {**hit, "items": [i for i in hit.get("items") or [] if theme_data.headline_kept(i, r)]}
        NEWS_CACHE.set((r, theme.lower(), key[2]), hit, 20 * 60)     # (the deck reads the page's latest headlines here)
        if news_old(hit):
            # rel236 (the US Biotech theme's newest headline was 19 Nov on 25 Dec): a list of an earlier day is no news, so its first reader waits a
            # little for today's (read once for everyone); one that is hours old is served and read again behind the page
            was = hit
            later(("theme-news", r, key[1]), lambda: _news_read(r, theme, m, key, was), wait=NEWS_WAIT if news_old(hit, over=NEWS_STALE) else 0)
            now_ = computed.get("theme:news", key, count=False)
            if now_ is not None and str(now_["value"].get("as_of") or "") > str(hit.get("as_of") or ""):
                hit = now_["value"]
            elif news_old(hit, over=NEWS_STALE):
                hit = {**hit, "updating": True}     # still being read: the page shows this list and asks once more
    if hit is None:
        hit = _news_read(r, theme, m, key)
    return R.ok(hit)


NEWS_OLD = 8 * 3600.0         # a theme's kept headlines are read again, behind the page that asked, once they are this old
NEWS_STALE = 24 * 3600.0      # ...and before it is answered once they are this old
NEWS_WAIT = 2.0               # seconds at most a reader waits for that read; the list there was is served after it, marked "updating"


def news_old(hit: dict, now: float | None = None, over: float = NEWS_OLD) -> bool:
    try:
        return (time.time() if now is None else now) - datetime.fromisoformat(str(hit.get("as_of"))).timestamp() > over
    except ValueError:
        return True


def _news_read(r: str, theme: str, m: dict, key: list, was: dict | None = None) -> dict:
    """The theme's headlines and filings read now and kept. Release 228 (24 Dec 2026: the US Semiconductors page's news ended on 12 Nov): they were
    kept under the map's own time, so read once in a map's life; a read that finds nothing (the source down) leaves the list there was, asked
    again after NEWS_OLD."""
    R = _routes()
    names = _map_names(m)
    members = []
    for sym, name in sorted(names.items()):
        f = (R.public_facts(r, sym) if callable(R.public_facts) else None) or {}
        members.append({"symbol": sym, "name": name, "cap": f.get("market_cap"), "filings": (f.get("filings") or [])[:6]})
    today = datetime.now(timezone.utc).date()
    hit = {"items": theme_news(r, theme, members, _headlines(r), today), "as_of": datetime.now(timezone.utc).isoformat(timespec="minutes")}
    if was and was.get("items") and not hit["items"]:
        hit = {**was, "as_of": hit["as_of"]}
    NEWS_CACHE.set((r, theme.lower(), key[2]), hit, 20 * 60)
    computed.put("theme:news", key, hit, label=m.get("sector") or theme, region=r)
    return hit


# ---------- the theme library's index, for the search box (R19) ----------
@router.get("/theme-library/suggest")
def theme_library_suggest(q: str = "", region: str = "IN", profile=Depends(current_profile)):
    """Themes already read and kept for everyone that match what's typed ("Already read: Automotive · India, read 7 Nov"): the one the
    search would be served from first, then names that start with or contain it; with nothing typed, the most searched."""
    R = _routes()
    return R.ok({"items": theme_library.suggest(R.region_of(region), q[:80])})


@router.get("/theme-library/years")
def theme_library_years(region: str = "IN", profile=Depends(current_profile)):
    """What the middle company of each stored theme did over the past year, and the companies its own page counts, by the theme's key as theme_library_suggest
    gives it: asked for on its own, so the themes themselves never wait for it."""
    from .. import public_themes as pub
    R = _routes()
    r = R.region_of(region)
    (years, day), counted = pub.middle_years(r), pub._dive_pubs()
    out = {}
    for x in theme_library.suggest(r, ""):
        got = years.get(pub.path(r, pub.slug(pub.short_label(pub.public_words(x["name"] or "", 80) or x["q"] or "")) or pub.slug(x["q"] or "")))
        n = (counted.get((r, x["q"])) or {}).get("listed")
        out[x["q"]] = {"year": got[0] if got else None, "of": got[1] if got else 0, "listed": n if isinstance(n, int) else None}
    return R.ok({"items": out, "day": day})


# ---------- ex49 (R49, owner ask): an owner-only switch that has the AI pick a theme's industries again ----------
REPICK_LOG = "theme:industries:repicked"       # the audit lines of every pick cleared: when, by whom, the market, the theme and the pick it held
REPICK_KEEP = 50                               # audit lines kept, the newest last


class RepickBody(BaseModel):
    region: str
    theme: str


def repick_industries(region: str, theme: str, by: str = "") -> dict:
    """ex49 (R49, the owner: production had no switch to have the AI pick a theme's official industries again; the advice was "delete the
    stored setting"): clears the theme's stored industry pick (setting theme:industries:<REGION>:<slug>, theme_base.industries_for), so the
    AI picks again on the next read, and drops the theme's checked maps kept under that pick (the shared store's "ai:sector_checked3"
    entries of the theme, and this server's memory of them), so the next read checks the theme again on the new pick. One audit line
    (REPICK_LOG and the server's log) says when, by whom, which theme and the pick it held. Nothing is asked of the AI here."""
    r = str(region or "").strip().upper()
    slug = theme_base._slug(theme)
    if r not in ("IN", "US") or not slug:
        err(400, "bad_theme", "Give the market (IN or US) and the theme's name.")
    skey = f"theme:industries:{r}:{slug}"
    try:
        raw = db.get_setting(skey)
    except Exception:
        raw = None
    was = db.json_value(raw, {}) if raw else None          # a stored value, damaged or not, is cleared
    if raw:
        db.delete_setting(skey)
    dropped = 0
    ix = computed.index("ai:sector_checked3")["entries"]
    for hk, e in list(ix.items()):
        parts = str((e or {}).get("label") or "").split(" · ")
        if (e or {}).get("region") != r or theme_base._slug(parts[0]) != slug:
            continue
        if computed.remove("ai:sector_checked3", hk):
            dropped += 1
        try:                  # this server's memory of it (key: market, theme, the map's time, the rules: check_key)
            A._cache.pop(A._key("sector_checked3", r, parts[0], int(parts[1]), int(parts[2])))
        except (IndexError, ValueError):
            pass
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "by": str(by or ""), "region": r, "theme": slug,
            "cleared": was is not None, "industries": list((was or {}).get("industries") or []), "picked_at": (was or {}).get("at"),
            "checked_maps_dropped": dropped}
    try:
        log = db.json_value(db.get_setting(REPICK_LOG), []) or []
        db.set_setting(REPICK_LOG, json.dumps(([x for x in log if isinstance(x, dict)] + [line])[-REPICK_KEEP:], ensure_ascii=False))
    except Exception as e:
        print("theme: industry repick not logged:", type(e).__name__, str(e)[:100])
    print("admin: theme industry pick cleared:", json.dumps(line, ensure_ascii=False))
    return line


@admin_router.post("/admin/themes/industries/repick")
def admin_repick_industries(body: RepickBody, profile=Depends(admin_profile)):
    """ex49 (R49): the owner's switch (repick_industries): the theme's stored industry pick cleared, the AI picks again on the next read."""
    line = repick_industries(body.region, body.theme, profile.get("email") or profile.get("id") or "")
    msg = (f"The stored industry pick of {line['theme']} ({line['region']}) is cleared: the AI picks its industries again on the next read."
           if line["cleared"] else f"No industry pick is stored for {line['theme']} ({line['region']}); the next read picks one.")
    return {"ok": True, "message": msg, **line}


def _coverage_source() -> None:
    from .. import autofix
    if not any(getattr(f, "__name__", "") == "coverage_checks" for f in autofix._sources):        # once, however often this is imported
        autofix.source(coverage_checks)          # cl48: the theme coverage control, in the self-healing sweep's Needs your attention
    if not any(getattr(f, "__name__", "") == "data_gap_checks" for f in autofix._sources):
        autofix.source(data_gap_checks)          # e57: members above the median with no description or figures


_coverage_source()
