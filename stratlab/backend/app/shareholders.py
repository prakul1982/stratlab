"""Named large shareholders across companies: the "1% lists" in each quarter's shareholding pattern.

Every listed company files its shareholding pattern with the exchange within three weeks of each quarter's end, as an
XBRL document. Besides the category totals it names the promoter group's members and every public shareholder that
holds more than 1% of the company (mutual funds, insurers, foreign portfolio investors, companies, individuals). This
module reads those names into {holder, company, quarter, shares, %}:

- one company's named holders, with the change since the quarter before (the company page's "Named holders");
- a search over every company read, by holder name, with quarter-on-quarter changes and "new" and "dropped below 1%"
  lines (Invest's "Named holders" page);
- following a holder (a name and the spellings the user ticked): a message when a new quarter's filing changes them.

The exchange's market-wide list of shareholding filings (one call for any date range) says which filings are new; the
job reads each new XBRL once and keeps the last four quarters per company in app_settings (shp:co:<SYMBOL>).

Facts only: names and numbers as filed, listed alphabetically or by stake size within one company. Nobody is ranked,
called a "superstar" or "smart money", and holdings are only those above 1% at the quarter's end."""
import contextlib
import contextvars
import functools
import json
import re
import threading
import time
from collections.abc import Mapping
from datetime import date, datetime, timedelta, timezone
from xml.etree import ElementTree

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from . import db, job_status, kept_texts, leader, memguard
from .auth import current_profile
from .deals import letters_in_capitals, whole_words
from .intel import nse_archive
from .intel.net import SourceError, TTLCache
from .plans import FEATURE_PLAN, PLANS, allows, plan_of
from .responses import err, ok

KEY = "shp:co:"                 # shp:co:<SYMBOL> = {"name", "isin", "q": {"2026-06-30": {"rec", "filed", "url", "rows": [[name, kind, group, shares, pct]]}}}
STATE_KEY = "shp:state"         # {"listed_to": ISO day read up to, "backfilled": bool, "queue": [[symbol, quarter, rec, url, filed, name]]}
FOLLOW_KEY = "holderfollow:"    # holderfollow:<uid> = {"uid", "items": [{"id", "label", "names": [keys], "created_at"}]}
KEEP_QUARTERS = 4
MIN_PCT = 1.0                   # the filing names public holders above 1%; promoter-group members below it are left out
LIST_PATH = "/api/corporate-share-holdings-master"
REFERER = "https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern"
XBRL_HOSTS = (*nse_archive.HOSTS, "www.nseindia.com")      # the archive on each of its hosts (fix98)
MAX_XBRL = 8 * 1024 * 1024
LIST_DAYS = 10                  # the daily read looks this far back (late and revised filings)
BACKFILL_DAYS = 200             # the first read: about two filing seasons, so each company has two quarters
BATCH = 100                     # XBRL documents read per job tick
PAUSE = 1.0                     # seconds between documents: a steady pace for the exchange's archive
MAX_QUEUE = 8000
MAX_FOLLOWS = 20
MAX_NAMES = 200                 # spellings of one holder read or followed (RC1-002: LIC alone has 42)
MAX_RESULTS = 40                # name groups a search answers with
PARSER = 3                      # how filings are read: stored quarters read by an older parser are read again (DF-016);
                                # 3: the promoter group's total holding too (business groups, groups.py)
# cdeck3a (company plan 3.7, phase 3): the promoter group's pledged and encumbered shares are read from each filing too (`pledge_of`,
# kept as the quarter's "pl" with its own version "pv"). PARSER stays 3 (tests/test_f5_groups.py pins it, and a bump would read every
# stored company's two quarters again market-wide): the market's quarters carry pledges from the next filing read on, and the companies
# whose deck is opened (DECK_KEY) have their stored quarters without "pv" read again, and their 8 latest quarters filled, by
# `deck_backfill` in the company decks' idle turn (company_engine/figures/upkeep.py)
PLEDGE_PARSER = 1
DECK_KEY = "shp:deck"           # {symbol: ISO day its deck or deep dive was last opened}: these companies keep DECK_QUARTERS quarters
DECK_QUARTERS = 8
DECK_DAYS = 180                 # a company not opened for this long goes back to KEEP_QUARTERS (its extra quarters cut at its next filing)
DECK_MAX = 2000
DECK_READS = 4                  # filings one company's backfill reads in one turn
POPULAR = 8                     # the holders named in the most companies, offered before anything is typed (DF-019)
LIST_AT = "21:00"               # India time: the day's filings are listed after this
SYMBOL = re.compile(r"^[A-Z0-9][A-Z0-9&\-_.]{0,19}$")
NOTE = ("From each company's quarterly shareholding pattern filed with the exchange. The filing names every public "
        "shareholder above 1% and the promoter group's members; only holdings above 1% at the quarter's end are shown. "
        "Names are as filed: one holder can appear under more than one spelling. Facts, not advice.")

_cache = TTLCache(max_items=200, max_bytes=64 * 1024 * 1024)
_lock = threading.Lock()
_feed = {"fn": None}


def setup(feed_fn):
    """Where the exchange is read from: main.py's exchange client, or a test's fake."""
    _feed["fn"] = feed_fn


def forget():
    """Drop the copies in memory (between tests)."""
    _cache.clear()


def _nse(feed=None):
    feed = feed if feed is not None else (_feed["fn"]() if _feed["fn"] else None)
    if feed is None:
        raise SourceError("the exchange", "The exchange client isn't set up.")
    return getattr(feed, "nse", feed)


# ---------- names ----------
HONORIFICS = {"MR", "MRS", "MS", "DR", "SHRI", "SMT", "SH", "KUM", "KUMARI", "SMT.", "M S", "MESSRS"}
ABBREV = {"LTD": "LIMITED", "PVT": "PRIVATE", "CORP": "CORPORATION", "CORPN": "CORPORATION", "CO": "COMPANY", "INTL": "INTERNATIONAL",
          "AND": "AND"}


def norm(name: str) -> str:
    """A holder's name as a matching key: upper case, punctuation and titles dropped, common abbreviations spelled out.
    "Mr. Ashish R. Kacholia" → "ASHISH R KACHOLIA"; "HDFC Trustee Co. Ltd" → "HDFC TRUSTEE COMPANY LIMITED"."""
    s = str(name or "").upper().replace("&", " AND ")
    s = re.sub(r"\bM/S\.?", " ", s)
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    toks = [ABBREV.get(t, t) for t in s.split() if t not in HONORIFICS]
    return " ".join(toks)[:160]


def holder_key(name: str) -> str:
    """The key that matches a holder across quarters: norm() with a trailing description cut off, so a holder filed as
    "Reliance Services and Holdings Limited a company controlled by Petroleum Trust" one quarter and
    "Reliance Services and Holdings Limited" the next is one holder (R31-011)."""
    cut = re.split(r"\s+(?:A|AN|THE)\s+(?:COMPANY|TRUST|FUND|BODY|SUBSIDIARY|ENTITY|FIRM|PARTNERSHIP)\b|\s+(?:CONTROLLED|HELD|OWNED|MANAGED|PROMOTED|SPONSORED)\s+BY\b|\s+\(\s*(?:A|AN)\s",
                   str(name or "").upper(), maxsplit=1)[0]
    return norm(cut) or norm(name)


# one holder filed under a short form of its name ("LICI ULIP-GROWTH FUND", "LIC I New Pension Plus Growth Fund" for the
# Life Insurance Corporation of India), as Ambuja, HUL, PNB and Coforge filed LIC in the quarter to 30 Sep 2026 (DF-016)
ALIASES = ((re.compile(r"^LIC ?I\b"), "LIFE INSURANCE CORPORATION OF INDIA"),)
# what follows a holder's own name: the scheme or account it holds through ("- ULIF00420091...", "- P & GS Fund", "A/C
# HDFC Flexi Cap Fund", "with Sub Accounts", "through various schemes", "(including other LIC funds ...)")
SCHEME_TAIL = re.compile(r"\s+(?:A C\b|ULIF|P AND GS\b|ASM NON PAR\b|NON PAR\b|LIC\b|WITH (?:ITS )?SUB ACCOUNTS?\b|ALONG WITH\b|"
                         r"AND (?:ITS )?(?:VARIOUS|SUB)\b|THROUGH (?:ITS )?VARIOUS\b|UNDER (?:ITS )?VARIOUS\b|\(?VARIOUS SCHEMES?\b|INCLUDING\b).*$")


@functools.lru_cache(maxsize=65536)
def entity(key: str) -> str:
    """The holder behind a name key, whatever scheme or account it is filed through: "LICI ULIP GROWTH FUND", "LIFE
    INSURANCE CORPORATION OF INDIA P AND GS FUND" and "LIFE INSURANCE CORPN OF INDIA" are all LIC; "HDFC TRUSTEE COMPANY
    LIMITED A C HDFC FLEXI CAP FUND" is HDFC Trustee Company. Used to tell a holder renamed in a filing from one that has
    gone (DF-016) and to put one holder's spellings together in the search (DF-017)."""
    k = str(key or "")
    for rx, to in ALIASES:
        if rx.match(k):
            return to
    m = re.match(r"^(\w+ \w+)\b.*? AND \1\b", k)          # "LIFE INSURANCE CORPORATION ... AND LIFE INSURANCE CORPORATE ... FUND"
    if m:
        k = k[:k.index(" AND ")]
    k = SCHEME_TAIL.sub("", k)
    return re.sub(r"\s+LIMITED$", "", k).strip() or str(key or "")


def tidy_name(name: str) -> str:
    """The name as filed, with the line breaks and doubled spaces of the XBRL text taken out."""
    return " ".join(str(name or "").split())[:160]


def alike(a: str, b: str) -> bool:
    """Two keys that probably name the same holder: the same first and last word, at least two words each
    ("ASHISH KACHOLIA" and "ASHISH RAMESHCHANDRA KACHOLIA"). Shown to the user, who can untick a spelling."""
    x, y = a.split(), b.split()
    return a == b or (len(x) >= 2 and len(y) >= 2 and x[0] == y[0] and x[-1] == y[-1])


def matches(query: str, key: str) -> bool:
    """Every word of the query starts a word of the name ("kach" finds KACHOLIA; "ashish kach" too)."""
    q = norm(query).split()
    words = key.split()
    return bool(q) and all(any(w.startswith(t) for w in words) for t in q)


# ---------- the XBRL document ----------
# the "Details of shares held by ..." axes: the kind of holder each names (promoter-group rows say so themselves)
KINDS = {
    "MutualFundsOrUTI": "Mutual fund", "InsuranceCompanies": "Insurance company",
    "ProvidentFundsOrPensionFunds": "Provident or pension fund", "AlternativeInvestmentFunds": "Alternative investment fund",
    "InstitutionsForeignPortfolioInvestorOne": "Foreign portfolio investor", "InstitutionsForeignPortfolioInvestorTwo": "Foreign portfolio investor",
    "ForeignDirectInvestment": "Foreign direct investor", "Banks": "Bank", "IndianFinancialInstitutionsOrBanks": "Bank or financial institution",
    "OtherInstitutionsDomestic": "Other institution", "OtherInstitutionsForeign": "Other institution", "ForeignInstitutions": "Foreign institution",
    "ResidentIndividualShareholdersHoldingNominalShareCapitalInExcessOfRsTwoLakh": "Individual",
    "ResidentIndividualShareholdersHoldingNominalShareCapitalUpToRsTwoLakh": "Individual",
    "NonResidentIndians": "Non-resident Indian", "NonResidentIndividualsOrForeignIndividuals": "Foreign individual",
    "BodiesCorporate": "Company", "ForeignCompanies": "Foreign company", "DirectorsAndDirectorsRelatives": "Director or relative",
    "RelativesOfPromotersOtherThanPromoterGroup": "Promoter's relative", "IndividualsOrHUF": "Individual or HUF",
    "OthersIndianShareholders": "Company", "OtherForeignShareholders": "Foreign company", "OtherNonInstitutions": "Other",
    "CentralGovernmentOrStateGovernments": "Government", "EmployeeBenefitsTrusts": "Employee trust",
    "ShareholdingByCompaniesOrBodiesCorporateWhereCentralOrStateGovernmentIsPromoter": "Government company",
    "SovereignWealthFundsDomestic": "Sovereign wealth fund", "SovereignWealthFundsForeign": "Sovereign wealth fund",
    "ForeignGovernment": "Foreign government",
}
# not investors: shares the law parks with a fund or a suspense account, and the depository behind ADRs or GDRs
SKIP = {"InvestorEducationAndProtectionFund", "SharesWhichRemainUnclaimedForPublicShareholders", "CustodianOrDRHolder",
        "SignificantBeneficialOwners"}
SUBKIND = {"Bodies Corporate": "Company", "Overseas Corporate Bodies": "Foreign company", "HUF": "HUF", "LLP": "LLP",
           "Trusts": "Trust", "Trust": "Trust", "Partnership Firms": "Firm", "Firm": "Firm", "Societies": "Society",
           "Clearing Members": None, "Unclaimed or Suspense or Escrow Account": None, "Employees": "Employee",
           "Independent Director or his relatives": "Director or relative", "Director or Director's Relatives": "Director or relative",
           "Person Acting in Concert": "Person acting in concert", "ESOP or ESOS or ESPS": "Employee trust"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _axis_of(dimension: str) -> str:
    """"in-bse-shp:DetailsOfSharesHeldByMutualFundsOrUTIAxis" → "MutualFundsOrUTI"."""
    a = re.sub(r"Axis$", "", dimension.split(":")[-1])
    return re.sub(r"^(?:DetailsOfSharesHeldBy|DetailsSharesHeldBy|DetailsOf)", "", a)


def _number(v) -> float | None:
    try:
        x = float(str(v).replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) < 1e15 else None


# names a "Category" row carries when it is a category's total, not a holder
CATEGORY_NAME = re.compile(r"^(?:FOREIGN |OTHER |RESIDENT |NON RESIDENT )?(?:INSTITUTIONAL INVESTORS?|INSTITUTION INVESTORS?|INSTITUTIONS?|"
                           r"BANKS?|BODIES CORPORATES?|BODY CORP\w*|CUSTODIANS?|ESCROW ACCOUNTS?|OTHERS?|DIRECTORS?|HUF|CLEARING MEMBERS?|"
                           r"TRUSTS?|FDI\b.*|NRI\b.*|FII|FPI|BENEFICIAL HOLDINGS?\b.*)$")


def named_one(name: str, f: dict, g: dict) -> bool:
    """A row the company marked "Category" that is really one named holder: one shareholder, a name that isn't a
    category's (DF-016: Hero MotoCorp filed LIC's 6.04% this way, and its holding read as gone)."""
    n = _number(g.get("NumberOfShareholders") or f.get("NumberOfShareholders"))
    return n == 1 and not CATEGORY_NAME.match(norm(name))


class BadFiling(ValueError):
    """The document isn't a shareholding pattern we can read."""


def parse_xbrl(data: bytes | str) -> dict:
    """A shareholding-pattern XBRL as {"symbol", "name", "isin", "quarter": "2026-06-30", "holders": [...]}: each named
    holder above 1% with its kind, "promoter" or "public", shares and percent (a percent of all shares, two places).
    A holder named twice in one filing (two accounts) is counted once, with both added up."""
    raw = data.encode() if isinstance(data, str) else bytes(data)
    head = raw[:4000].upper()
    if b"<!DOCTYPE" in head or b"<!ENTITY" in raw.upper():
        raise BadFiling("an XBRL document never needs a DTD")       # rules out entity-expansion tricks
    try:
        root = ElementTree.fromstring(raw)   # nosec B314: a document with a DTD is refused above
    except ElementTree.ParseError:
        raise BadFiling("not XML") from None
    axis: dict[str, str] = {}
    facts: dict[str, dict[str, str]] = {}
    total_ctx: list[str] = []             # the promoter and promoter group's own total (its category line)
    for el in root:
        tag = _local(el.tag)
        if tag == "context":
            cid = el.get("id") or ""
            for m in el.iter():
                dim = m.get("dimension")
                if dim:
                    axis[cid] = _axis_of(dim)
                    if (m.text or "").strip().endswith("ShareholdingOfPromoterAndPromoterGroupMember"):
                        total_ctx.append(cid)
                    break
        elif el.get("contextRef"):
            facts.setdefault(el.get("contextRef"), {})[tag] = " ".join((el.text or "").split())
    meta = {}
    for f in facts.values():
        for k in ("Symbol", "NameOfTheCompany", "ISIN", "DateOfReport", "ScripCode"):
            if f.get(k) and k not in meta:
                meta[k] = f[k]
    pcts = [_number(f.get("ShareholdingAsAPercentageOfTotalNumberOfShares")) for f in facts.values()]
    scale = 1.0 if max([p for p in pcts if p is not None] or [0]) > 1.5 else 100.0    # filed as a fraction (0.0391) or a percent
    held: dict[tuple[str, str], dict] = {}
    for cid, f in facts.items():
        name = tidy_name(f.get("NameOfTheShareholder"))
        if not name:
            continue
        inst = cid[2:] if cid.startswith("D_") else cid
        g = facts.get(inst, {})
        ax = axis.get(cid) or axis.get(inst) or ""
        if ax in SKIP:
            continue
        if (f.get("WhetherACategoryOrMoreThan1PercentageOfShareholding") or "").lower().startswith("category") and not named_one(name, f, g):
            continue
        promoter = "TypeOfPromoterShareholding" in f or "TypeOfPromoterShareholding" in g
        sub = f.get("CategoryOfOtherIndianShareholders") or f.get("CategoryOfOtherForeignShareholders") or f.get("CategoryOfOtherNonInstitutions") or ""
        kind = KINDS.get(ax) or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", ax).capitalize() or "Other"
        if sub in SUBKIND:
            if SUBKIND[sub] is None:
                continue                      # a category's total (clearing members, a suspense account), not a holder
            kind = SUBKIND[sub]
            if ax == "OtherForeignShareholders" and kind == "Company":
                kind = "Foreign company"
        shares = _number(g.get("NumberOfShares") or f.get("NumberOfShares") or g.get("NumberOfFullyPaidUpEquityShares"))
        pct = _number(g.get("ShareholdingAsAPercentageOfTotalNumberOfShares") or f.get("ShareholdingAsAPercentageOfTotalNumberOfShares"))
        if pct is None or shares is None or shares < 0:
            continue
        key = (norm(name), "promoter" if promoter else "public")
        if not key[0]:
            continue
        h = held.setdefault(key, {"name": name, "kind": kind, "group": key[1], "shares": 0, "pct": 0.0})
        h["shares"] += int(shares)
        h["pct"] += pct * scale
    holders = [{**h, "pct": round(h["pct"], 2)} for h in held.values() if h["pct"] >= MIN_PCT - 1e-9]
    holders.sort(key=lambda h: (-h["pct"], h["name"]))
    pledge = pledge_of(facts, total_ctx)
    quarter = (meta.get("DateOfReport") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", quarter):
        raise BadFiling("no quarter date")
    total = next((p for p in (_number(facts.get(c, {}).get("ShareholdingAsAPercentageOfTotalNumberOfShares")) for c in total_ctx) if p is not None), None)
    return {"symbol": (meta.get("Symbol") or "").upper(), "name": tidy_name(meta.get("NameOfTheCompany")),
            "isin": meta.get("ISIN") or "", "quarter": quarter, "holders": holders,
            "promoter_pct": round(total * scale, 2) if total is not None and 0 <= total * scale <= 100 else None, "pledge": pledge}


# cdeck3a: the promoter group's pledged and encumbered shares. The shareholding pattern's table of the promoter group states, for each
# row and for the group's total, the shares "pledged or otherwise encumbered" (since 2019 also split into pledges, non-disposal
# undertakings and other encumbrances). The element names differ between the taxonomy's versions, so they are matched by their words;
# a filing with none of them is "not read" (pledge None), never a zero
_PLEDGED = re.compile(r"^NumberOf\w*?Pledged(?!OrOtherwise)\w*$")
_ENCUMBERED = re.compile(r"^(?:Total)?NumberOf\w*?(?:PledgedOrOtherwiseEncumbered|Encumbered)\w*$")
_PART = re.compile(r"NonDisposal|OtherEncumb|Other(?:wise)?EncumberedOther|Released|Invoked|Created|Percentage", re.I)


def _first(f: dict, rx, avoid=None) -> float | None:
    names = sorted((k for k in f if rx.match(k) and not (avoid and avoid.search(k))), key=lambda k: ("OrOtherwise" not in k, "Total" not in k, k))
    for k in names:
        x = _number(f.get(k))
        if x is not None and x >= 0:
            return x
    return None


def pledge_of(facts: dict[str, dict[str, str]], total_ctx: list[str]) -> dict | None:
    """{"shares", "pledged", "encumbered"} of the promoter group in one filing: its shares, those pledged (None when the filing states
    pledges only together with other encumbrances) and those pledged or otherwise encumbered (None when stated only as pledges), read from
    the group's total line, else added up over its members' lines. None when the filing states no pledge figure at all; zero when it
    carries the figures and the promoter group's lines state none."""
    if not any(_PLEDGED.match(k) or _ENCUMBERED.match(k) for f in facts.values() for k in f):
        return None

    def read(ctxs):
        shares = pledged = enc = None
        for c in ctxs:
            f = facts.get(c) or {}
            s = _number(f.get("NumberOfShares") or f.get("NumberOfFullyPaidUpEquityShares"))
            shares = s if shares is None and s is not None and s >= 0 else shares
            pledged = _first(f, _PLEDGED, _PART) if pledged is None else pledged
            enc = _first(f, _ENCUMBERED, _PART) if enc is None else enc
        return shares, pledged, enc
    shares, pledged, enc = read(total_ctx)
    if shares is None or (pledged is None and enc is None):
        members = sorted({(c[2:] if c.startswith("D_") else c) for c, f in facts.items() if "TypeOfPromoterShareholding" in f})
        vals = [read([c, "D_" + c]) for c in members]
        if vals:
            shares = shares if shares is not None else sum(v[0] or 0.0 for v in vals)
            if pledged is None and any(v[1] is not None for v in vals):
                pledged = sum(v[1] or 0.0 for v in vals)
            if enc is None and any(v[2] is not None for v in vals):
                enc = sum(v[2] or 0.0 for v in vals)
    if pledged is None and enc is None and shares:
        pledged = enc = 0.0
    return {"shares": shares, "pledged": pledged, "encumbered": enc}


# ---------- the exchange's lists ----------
def _day(v) -> str | None:
    """"30-JUN-2026" or "17-JUL-2026 10:17:48" → "2026-06-30"."""
    try:
        return datetime.strptime(str(v or "").strip()[:11].title(), "%d-%b-%Y").date().isoformat()
    except ValueError:
        return None


def _stamp(v) -> str:
    """"17-JUL-2026 10:17:48" → "2026-07-17T10:17" (India time); "" when unreadable."""
    try:
        return datetime.strptime(str(v or "").strip().title(), "%d-%b-%Y %H:%M:%S").isoformat(timespec="minutes")
    except ValueError:
        return ""


def list_rows(data) -> list[dict]:
    """The exchange's shareholding-filing list as [{symbol, name, quarter, filed, rec, url}], one per filing with an
    XBRL document on the exchange's archive."""
    rows = data.get("data") if isinstance(data, dict) else data
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        sym = str(r.get("symbol") or "").strip().upper()
        url = str(r.get("xbrl") or "").strip()
        q = _day(r.get("date"))
        if not SYMBOL.match(sym) or not q or not _xbrl_ok(url):
            continue
        out.append({"symbol": sym, "name": tidy_name(r.get("name")) or sym, "quarter": q,
                    "filed": _stamp(r.get("broadcastDate") or r.get("systemDate")) or q, "rec": str(r.get("recordId") or url)[:40], "url": url})
    return out


def _xbrl_ok(url: str) -> bool:
    m = re.match(r"^https://([^/]+)/", url or "")
    return bool(m) and m.group(1) in XBRL_HOSTS and url.lower().endswith(".xml")


def latest_per_quarter(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """Each (company, quarter)'s newest filing: a revised filing replaces the first."""
    out: dict[tuple[str, str], dict] = {}
    for r in rows:
        k = (r["symbol"], r["quarter"])
        if k not in out or r["filed"] > out[k]["filed"]:
            out[k] = r
    return out


def read_list(nse, frm: date, to: date, symbol: str | None = None) -> list[dict]:
    """The exchange's shareholding filings broadcast between two days (or one company's every filing)."""
    params = {"index": "equities"}
    if symbol:
        params["symbol"] = symbol
    else:
        params.update(from_date=frm.strftime("%d-%m-%Y"), to_date=to.strftime("%d-%m-%Y"))
    data = nse._get(LIST_PATH, params, referer=REFERER, circuit="shp")
    if not isinstance(data, (list, dict)):
        raise SourceError("the exchange", "The exchange's shareholding list wasn't in the expected shape.")
    return list_rows(data)


def fetch_xbrl(nse, url: str) -> bytes:
    """One filing's XBRL document from the exchange's archive."""
    import httpx
    if not _xbrl_ok(url):
        raise SourceError("the exchange", "That isn't a filing on the exchange's archive.")
    try:
        r = nse_archive.get(nse.http, url, headers={"Accept": "application/xml,text/xml,*/*"})   # each archive host in turn (fix98)
    except httpx.HTTPError as e:
        raise SourceError("the exchange", f"Couldn't reach the exchange's archive ({e.__class__.__name__}).", busy=True) from None
    if r.status_code in (401, 403, 429) or r.status_code >= 500:
        raise SourceError("the exchange", f"The exchange's archive is busy ({r.status_code}). Try again later.", busy=True)
    if r.status_code >= 400:
        raise SourceError("the exchange", f"The filing isn't on the exchange's archive ({r.status_code}).")
    if len(r.content) > MAX_XBRL:
        raise SourceError("the exchange", "The filing is too large to read here.")
    return r.content


# ---------- what's stored ----------
def company(symbol: str) -> dict:
    """One company's stored quarters: {"name", "isin", "q": {quarter: {...}}} (empty "q" when none is stored)."""
    hit = _cache.get(("co", symbol))
    if hit is not None:
        return hit
    got = db.json_value(db.get_setting(KEY + symbol), {})
    out = {"name": got.get("name") or symbol, "isin": got.get("isin") or "", "q": got.get("q") if isinstance(got.get("q"), dict) else {}}
    _cache.set(("co", symbol), out, 600)
    return out


def promoter_share(symbol: str) -> float | None:
    """The promoter group's percent of all shares in the company's newest stored filing: the filing's own category total, else (a quarter
    read before the total was kept) its promoter-group members above 1% added up. None when no filing is stored. The rest is the free float
    an index weighs a company by (Mood's points, LIVE19A-006)."""
    qs = company(symbol).get("q") or {}
    if not qs:
        return None
    newest = qs[max(qs)] or {}
    p = newest.get("ppct")
    if isinstance(p, (int, float)) and 0 <= p <= 100:
        return float(p)
    rows = [r for r in _rows(newest) if r["group"] == "promoter"]
    return round(min(sum(r["pct"] for r in rows), 100.0), 2)


def store(symbol: str, row: dict, parsed: dict) -> tuple[dict | None, dict]:
    """Keep one filing's named holders under its quarter (the newest KEEP_QUARTERS quarters stay). Returns the quarter
    before it (None when none is stored) and the new one, for the followed-holder messages."""
    with _lock:
        co = db.json_value(db.get_setting(KEY + symbol), {})
        qs = co.get("q") if isinstance(co.get("q"), dict) else {}
        old = qs.get(row["quarter"])
        if old and old.get("filed", "") > row["filed"] and int(old.get("parser") or 1) >= PARSER:
            return None, old                                  # a newer (revised) filing is already stored
        pl = parsed.get("pledge") if isinstance(parsed.get("pledge"), dict) else None
        qs[row["quarter"]] = {"rec": row["rec"], "filed": row["filed"], "url": row["url"], "parser": PARSER,
                              "rows": [[h["name"], h["kind"], h["group"], h["shares"], h["pct"]] for h in parsed["holders"]],
                              **({"ppct": parsed["promoter_pct"]} if parsed.get("promoter_pct") is not None else {}),
                              "pv": PLEDGE_PARSER, **({"pl": [pl.get("shares"), pl.get("pledged"), pl.get("encumbered")]} if pl else {})}
        keep = sorted(qs)[-(DECK_QUARTERS if symbol in deck_symbols() else KEEP_QUARTERS):]
        co = {"name": parsed.get("name") or row.get("name") or co.get("name") or symbol, "isin": parsed.get("isin") or co.get("isin") or "",
              "q": {k: qs[k] for k in keep}}
        db.set_setting(KEY + symbol, json.dumps(co, separators=(",", ":"), ensure_ascii=False))
        _stored(symbol, co)
    before = [k for k in keep if k < row["quarter"]]
    return (co["q"][before[-1]] if before else None), co["q"].get(row["quarter"], {})


def deck_symbols() -> set[str]:
    """The companies whose deck or deep dive was opened within DECK_DAYS: they keep DECK_QUARTERS quarters (cdeck3a)."""
    hit = _cache.get("deck")
    if hit is not None:
        return hit
    got = db.json_value(db.get_setting(DECK_KEY), {})
    cut = (date.today() - timedelta(days=DECK_DAYS)).isoformat()
    out = {k for k, v in (got.items() if isinstance(got, dict) else ()) if isinstance(v, str) and v >= cut}
    _cache.set("deck", out, 600)
    return out


def mark_deck(symbol: str, today: date | None = None) -> bool:
    """Mark a company as opened (its deck, or its deep dive, which a deck is built from): its stored quarters are kept to DECK_QUARTERS.
    No read; bounded (DECK_MAX, oldest dropped); written at most once a day a company. Never raises."""
    try:
        sym = str(symbol or "").strip().upper()
        if not SYMBOL.match(sym):
            return False
        day = (today or date.today()).isoformat()
        with _lock:
            got = db.json_value(db.get_setting(DECK_KEY), {})
            got = got if isinstance(got, dict) else {}
            if got.get(sym) == day:
                return False
            got[sym] = day
            cut = (date.fromisoformat(day) - timedelta(days=DECK_DAYS)).isoformat()
            got = dict(sorted(((k, v) for k, v in got.items() if isinstance(v, str) and v >= cut), key=lambda kv: kv[1])[-DECK_MAX:])
            db.set_setting(DECK_KEY, json.dumps(got, separators=(",", ":")))
            _cache.set("deck", None, 0)
        return True
    except Exception as e:
        print("named holders: deck not marked:", symbol, type(e).__name__, str(e)[:100])
        return False


def deck_wants(symbol: str, listed: list[dict]) -> list[dict]:
    """The filings (read_list's rows, one company's) a company whose deck is opened wants read: its DECK_QUARTERS latest quarter ends,
    each one not stored, or stored without the pledge parse (no "pv"), or stored from an older filing; newest first (pure but for the
    store read)."""
    have = company(symbol).get("q") or {}
    best = sorted((r for r in latest_per_quarter(listed).values() if quarter_end(r["quarter"])), key=lambda r: r["quarter"])[-DECK_QUARTERS:]
    out = []
    for r in reversed(best):
        h = have.get(r["quarter"]) or {}
        if not h or int(h.get("pv") or 0) < PLEDGE_PARSER or h.get("filed", "") < r["filed"]:
            out.append(r)
    return out


def deck_backfill(symbol: str, nse=None, limit: int = DECK_READS, sleep=time.sleep) -> dict:
    """cdeck3a: one opened company's shareholding filings for its deck: the exchange's list of its filings (one call), then up to `limit`
    of the ones `deck_wants` (each read in the memory guard's turn, PAUSE apart). {"listed", "read", "left"}; raises SourceError when
    the exchange turns the list away (the idle turn tries again later)."""
    nse = _nse(nse)
    sym = str(symbol or "").strip().upper()
    listed = read_list(nse, date.today(), date.today(), sym)
    want = deck_wants(sym, listed)
    read = 0
    for r in want[:max(0, limit)]:
        try:
            with memguard.heavy("holders"):
                parsed = parse_xbrl(fetch_xbrl(nse, r["url"]))
        except SourceError as e:
            if e.busy:
                break
            parsed = None
        except BadFiling:
            parsed = None
        if parsed is not None and (not parsed["symbol"] or parsed["symbol"] == sym):
            store(sym, r, parsed)
            read += 1
        sleep(PAUSE)
    return {"listed": len(listed), "read": read, "left": max(0, len(want) - read)}


def _rows(qrow: dict | None) -> list[dict]:
    from .deals import own_capitals          # one rule for a holder's and a deal party's short names
    out = []
    names = [str(r[0]) for r in (qrow or {}).get("rows") or [] if r]
    for r in (qrow or {}).get("rows") or []:
        try:
            name, kind, group, shares, pct = r
            out.append({"name": own_capitals(whole_words(str(name), names)), "key": norm(name), "mkey": holder_key(name), "kind": str(kind), "group": str(group), "shares": int(shares), "pct": float(pct)})
        except (TypeError, ValueError):
            continue
    return out


def _change(now: dict | None, before: dict | None, had_before: bool) -> str | None:
    if now and before:
        d = round(now["pct"] - before["pct"], 2)
        return "up" if d > 0 or (d == 0 and now["shares"] > before["shares"]) else "down" if d < 0 or now["shares"] < before["shares"] else "same"
    if now:
        return "new" if had_before else None
    return "dropped" if before else None


def _line(r: dict, b: dict | None, had_before: bool) -> dict:
    return {**{k: r[k] for k in ("name", "kind", "group", "shares", "pct")}, "name": letters_in_capitals(r["name"]), "prev_pct": b["pct"] if b else None,
            "prev_shares": b["shares"] if b else None, "change": _change(r, b, had_before),
            "pct_change": round(r["pct"] - b["pct"], 2) if b else None}


def pair(now_rows: list[dict], before_rows: list[dict], keys: set[str], had_before: bool) -> tuple[list[dict], list[dict], bool]:
    """A holder's rows in one company's latest quarter and the one before, by the spellings chosen. When only one of the
    quarters has them, the other quarter's rows of the same holder under another name count (renamed: True): LIC filed as
    "LICI ULIP-GROWTH FUND" at Ambuja is LIC still there at 7.28%, not "below 1% or out" (DF-016)."""
    now = [r for r in now_rows if r["key"] in keys]
    before = [r for r in before_rows if r["key"] in keys]
    if before and not now:
        ents = {entity(r["key"]) for r in before}
        alt = [r for r in now_rows if entity(r["key"]) in ents]
        if alt:
            return alt, before, True
    if now and not before and had_before:
        ents = {entity(r["key"]) for r in now}
        alt = [r for r in before_rows if entity(r["key"]) in ents]
        if alt:
            return now, alt, True
    return now, before, False


def company_view(symbol: str) -> dict | None:
    """The company page's list: each named holder in the latest quarter by stake size (promoter group, then public),
    with the change since the quarter before, and the holders that dropped below 1% (or out of the list)."""
    co = company(symbol)
    qs = sorted(co["q"])
    if not qs:
        return None
    latest, prev = co["q"][qs[-1]], (co["q"][qs[-2]] if len(qs) > 1 else None)
    now_rows, before_rows = _rows(latest), _rows(prev)
    before = {(r["mkey"], r["group"]): r for r in before_rows}
    holders = []
    unmatched = []
    for r in now_rows:
        b = before.pop((r["mkey"], r["group"]), None)
        if b is None:
            unmatched.append(r)
            continue
        holders.append(_line(r, b, prev is not None))
    for r in unmatched:
        # filed under another name for the same holder ("LICI ULIP-GROWTH FUND" for LIC): the same line, not new and gone (DF-016)
        k = next((k for k, b in before.items() if k[1] == r["group"] and entity(b["key"]) == entity(r["key"])), None)
        b = before.pop(k) if k else None
        holders.append({**_line(r, b, prev is not None), **({"was_named": letters_in_capitals(b["name"])} if b else {})})
    holders.sort(key=lambda h: (h["group"] != "promoter", -h["pct"], h["name"]))
    dropped = sorted(({"name": letters_in_capitals(b["name"]), "kind": b["kind"], "group": b["group"], "prev_pct": b["pct"], "prev_shares": b["shares"]}
                      for b in before.values()), key=lambda h: (-h["prev_pct"], h["name"]))
    return {"symbol": symbol, "name": co["name"], "quarter": qs[-1], "prev_quarter": qs[-2] if prev else None,
            "filed": latest.get("filed"), "url": latest.get("url"), "holders": holders, "dropped": dropped, "note": NOTE}


def ensure_company(symbol: str, nse=None) -> None:
    """Read a company's two latest quarters now when they aren't stored (its page opened before the job got to it).
    At most once every few hours per company."""
    if _cache.get(("tried", symbol)):
        return
    _cache.set(("tried", symbol), True, 6 * 3600)
    nse = _nse(nse)
    rows = sorted(latest_per_quarter(read_list(nse, date.today(), date.today(), symbol)).values(), key=lambda r: r["quarter"])[-2:]
    have = company(symbol)["q"]
    for r in rows:
        if have.get(r["quarter"], {}).get("filed", "") >= r["filed"]:
            continue
        parsed = parse_xbrl(fetch_xbrl(nse, r["url"]))
        store(symbol, r, parsed)


# ---------- the search ----------
_pinned: contextvars.ContextVar = contextvars.ContextVar("holders_index", default=None)


@contextlib.contextmanager
def pinned(index: dict):
    """Within the block, _index() (so holdings() and the rest) reads `index` in this thread: seo172, the investor list reads the index
    once for all its people (it is larger than _cache keeps, so each _index() read every stored company again, about 19 s live)."""
    token = _pinned.set(index)
    try:
        yield index
    finally:
        _pinned.reset(token)


class _Kept(Mapping):
    """The index held as each company's own packed text (app/kept_texts.py), read out of it a company at a time: some 3 MB of what is 23 MB as
    lists, more than _cache keeps, so every page that asked for it read every stored company from the database (ov257: some 25 MB each two
    minutes, day and night)."""

    def __init__(self):
        self._t = kept_texts.Texts()
        self.until = time.time() + INDEX_TTL

    def put(self, symbol: str, entry: dict | None) -> None:
        if entry is None:
            self._t.drop(symbol)
        else:
            self._t[symbol] = json.dumps(entry, separators=(",", ":"), ensure_ascii=False)

    def __getitem__(self, symbol):
        return json.loads(self._t[symbol])

    def __contains__(self, symbol) -> bool:
        return symbol in self._t

    def __iter__(self):
        return iter(list(self._t))

    def __len__(self) -> int:
        return len(self._t)

    def items(self):
        return ((k, json.loads(v)) for k, v in self._t.pairs())

    def values(self):
        return (v for _, v in self.items())

    def held(self) -> int:
        return self._t.held()


_writes = [0]              # filings stored since the start: an index read while one was is kept a minute, not for hours


def _stored(symbol: str, co: dict) -> None:
    """A company's quarters were just stored (call with _lock held): its row of the kept index is replaced, and what was worked out from the
    index is worked out again when asked for."""
    _writes[0] += 1
    for k in (("co", symbol), "keys", "popular"):
        _cache.pop(k)
    kept = _cache.get("index")
    if isinstance(kept, _Kept) and kept.until > time.time():
        kept.put(symbol, _entry(symbol, co))
        _cache.set("index", kept, kept.until - time.time())
    else:
        _cache.pop("index")


def _index() -> Mapping[str, dict]:
    """Every stored company's two latest quarters, for the search: {symbol: {"name", "quarters": [prev, latest]}}."""
    got = _pinned.get()
    if got is not None:
        return got
    hit = _cache.get("index")
    if hit is not None:
        return hit
    out, writes = _Kept(), _writes[0]
    try:
        for k, raw in db.all_settings_with_prefix(KEY):
            e = _entry(k[len(KEY):], db.json_value(raw, {}))
            if e:
                out.put(k[len(KEY):], e)
    except Exception:
        return {}
    _cache.set("index", out, INDEX_TTL if writes == _writes[0] else 60)
    return out


def _entry(symbol: str, co: dict) -> dict | None:
    """One stored company as the index keeps it: its name and two latest quarters (None when no quarter is stored)."""
    qs = co.get("q") if isinstance(co.get("q"), dict) else {}
    if not qs:
        return None
    return {"name": co.get("name") or symbol, "q": {q: qs[q] for q in sorted(qs)[-2:]}}


def index_of(symbols) -> dict[str, dict]:
    """seo182: the index (as _index() gives it) of the named companies only, read one company at a time (a person's page names a few dozen;
    the whole index is 20.8 MB live, larger than _cache keeps, so reading it for one page took about 19 s). The index already held (pinned
    or kept) answers when there is one."""
    held = _pinned.get()
    if held is None:
        held = _cache.get("index")
    if held is not None:
        return {s: held[s] for s in symbols if s in held}
    syms = sorted(set(symbols))
    db.prefetch_settings([KEY + s for s in syms])          # one round trip within a request
    out = {}
    for s in syms:                                          # a failed read raises: the caller reads the whole index instead
        e = _entry(s, db.json_value(db.get_setting(KEY + s), {}))
        if e:
            out[s] = e
    return out


def quarter_end(day: str) -> bool:
    """Whether a pattern's date is a quarter's last day (31 Mar, 30 Jun, 30 Sep, 31 Dec), as a quarterly filing's is."""
    return str(day)[5:10] in ("03-31", "06-30", "09-30", "12-31")


COVERAGE_KEY = "holders:coverage"
POPULAR_KEY = "holders:popular"
# perf116: the search index is rebuilt from every stored company (19 s live) whenever it expires, and the next visitor waited for it.
# It only changes when a filing is stored (store() empties the cache then), so it is kept for hours, not 10 minutes (still bounded by _cache)
INDEX_TTL = 6 * 3600
_building = threading.Lock()


def _build_behind() -> None:
    """Build the search index in a background thread (one at a time), so the next search finds it ready."""
    if not _building.acquire(blocking=False):
        return

    def work():
        try:
            coverage(wait=True)
            popular(wait=True)
        finally:
            _building.release()
    threading.Thread(target=work, daemon=True, name="holders-index").start()


def coverage(wait: bool = False) -> dict:
    """How much the search covers: companies read and the latest quarter among them. Opening the page with nothing
    searched read every company's stored holders to count them (13.7 s, R5O-025): without the index in memory the
    count kept from the last build answers, and the index is built behind it."""
    queued = len(db.json_value(db.get_setting(STATE_KEY), {}).get("queue") or [])
    if not wait and _cache.get("index") is None:
        kept = db.json_value(db.get_setting(COVERAGE_KEY), {})
        if kept.get("companies") is not None:
            _build_behind()
            return {"companies": kept["companies"], "latest_quarter": kept.get("latest_quarter"), "queued": queued}
    idx = _index()
    # quarter ends only: a pattern filed for an allotment or a listing is dated that day ("quarter to 5 Oct 2026")
    latest = [max(q for q in c["q"] if quarter_end(q)) for c in idx.values() if any(quarter_end(q) for q in c["q"])]
    out = {"companies": len(idx), "latest_quarter": max(latest) if latest else None}
    try:
        if db.json_value(db.get_setting(COVERAGE_KEY), {}) != out and idx:
            db.set_setting(COVERAGE_KEY, json.dumps(out))
    except Exception as e:                      # only a head start for the next cold start
        print("holders coverage:", str(e)[:120])
    return {**out, "queued": queued}


def _all_keys() -> dict[str, dict]:
    """Every name key in the index: {key: {"key", "name" (the spelling filed most often), "companies": {symbols}, "group"}}."""
    hit = _cache.get("keys")
    if hit is not None:
        return hit
    keys: dict[str, dict] = {}
    spelt: dict[str, dict[str, int]] = {}
    for sym, co in _index().items():
        # the latest quarter and the one before, as holdings() reads a company: a count on the landing and the result's rows
        # are the same companies (RC2B-026: LIC "named in 299 companies" beside a result of 288, the 11 being quarters back)
        for q in sorted(co["q"])[-2:]:
            for r in _rows(co["q"][q]):
                k = keys.setdefault(r["key"], {"key": r["key"], "name": r["name"], "companies": set(), "group": r["group"]})
                k["companies"].add(sym)
                spelt.setdefault(r["key"], {})[r["name"]] = spelt.get(r["key"], {}).get(r["name"], 0) + 1
    for key, k in keys.items():                        # the spelling filed most often names the key ("Corpn" once is not it)
        k["name"] = min(spelt[key].items(), key=lambda kv: (-kv[1], kv[0]))[0]
    if keys:                                           # a failed read is no list of nobody: read again the next time
        _cache.set("keys", keys, INDEX_TTL)
    return keys


def _groups(keys: dict[str, dict]) -> list[dict]:
    """Name keys put together as holders: spellings of one holder (the same entity, or the same first and last word)."""
    groups: list[dict] = []
    by_entity: dict[str, dict] = {}
    for k in sorted(keys.values(), key=lambda x: x["key"]):
        g = by_entity.get(entity(k["key"])) or next((g for g in groups if any(alike(k["key"], n["key"]) for n in g["names"])), None)
        if g is None:
            groups.append({"names": []})
            g = groups[-1]
        by_entity.setdefault(entity(k["key"]), g)
        g["names"].append({"key": k["key"], "name": k["name"], "companies": len(k["companies"])})
    for g in groups:
        g["names"].sort(key=lambda n: (-n["companies"], n["key"]))
        g["label"] = g["names"][0]["name"]
        g["companies"] = len({s for n in g["names"] for s in keys[n["key"]]["companies"]})
    return groups


def search(query: str) -> list[dict]:
    """Holders whose name matches the query: {"label", "companies", "names": [{"key", "name", "companies"}]}. All of one
    holder's spellings are one group (its schemes and short forms too: LIC's 14 spellings and its LICI funds), and the
    user can untick any of them. The best fit comes first: a name that starts with what was typed, then the holders named
    in the most companies (DF-017: "Life Insurance" listed Aditya Birla and Axis Max, alphabetically, before LIC)."""
    every = _all_keys()
    hit = {k for k in every if matches(query, k)}
    ents = {entity(k) for k in hit}
    keys = {k: v for k, v in every.items() if k in hit or entity(k) in ents}
    groups = _groups(keys)
    q = norm(query)
    groups.sort(key=lambda g: (not any(n["key"].startswith(q) for n in g["names"]), -g["companies"], g["label"].upper()))
    return groups[:MAX_RESULTS]


def popular(limit: int = POPULAR, wait: bool = True) -> list[dict]:
    """The public holders named in the most companies, for the page before anything is typed: {"label", "companies"}.
    perf116: with `wait` off and nothing in memory, the list kept from the last build answers at once and the index is built
    behind it (the cold build read every company, 19 s on the page's first answer)."""
    hit = _cache.get("popular")
    if hit is not None:
        return hit
    if not wait:
        kept = db.json_value(db.get_setting(POPULAR_KEY), [])
        if kept:
            _build_behind()
            return kept[:limit]
    keys = {k: v for k, v in _all_keys().items() if v.get("group") != "promoter"}
    out = [{"label": g["label"], "companies": g["companies"]} for g in _groups(keys)]
    out.sort(key=lambda g: (-g["companies"], g["label"].upper()))
    out = out[:limit]
    if out:
        _cache.set("popular", out, INDEX_TTL)
    try:
        if out and db.json_value(db.get_setting(POPULAR_KEY), []) != out:
            db.set_setting(POPULAR_KEY, json.dumps(out))
    except Exception as e:                      # only a head start for the next cold start
        print("holders popular:", str(e)[:120])
    return out


def _naming(want: set[str]) -> dict[str, dict]:
    """The index of the companies whose two latest quarters name one of `want`, from the name keys the search keeps (Release 244: the whole
    index is larger than _cache keeps, so opening one holder read every stored company again, about 3 s live). The whole index when it is
    held, or when the few companies can't be read."""
    if _pinned.get() is None and _cache.get("index") is None:
        if _cache.get("keys") is None:                 # the names are worked out from the whole index: that one read answers this too
            whole = _index()
            with pinned(whole):
                _all_keys()
            return whole
        try:
            every = _all_keys()
            return index_of(set().union(*(every[k]["companies"] for k in want if k in every)))
        except Exception as e:
            print("holders: read whole:", type(e).__name__, str(e)[:100])
    return _index()


def holdings(keys: list[str]) -> dict:
    """Every company where one of the holder's spellings appears, alphabetical by company: the latest quarter's shares
    and percent, the quarter before, and what changed ("new", "up", "down", "same", or "dropped" below 1%)."""
    want = {norm(k) for k in keys if norm(k)}
    rows = []
    for sym, co in _naming(want).items():
        qs = sorted(co["q"])
        latest, prev = co["q"][qs[-1]], (co["q"][qs[-2]] if len(qs) > 1 else None)
        now, before, renamed = pair(_rows(latest), _rows(prev), want, prev is not None)
        if not now and not before:
            continue
        def total(rs):
            if not rs:
                return None
            return {"shares": sum(r["shares"] for r in rs), "pct": round(sum(r["pct"] for r in rs), 2), "names": sorted({r["name"] for r in rs}),
                    "kind": rs[0]["kind"], "group": rs[0]["group"]}
        n, b = total(now), total(before)
        rows.append({"symbol": sym, "company": co["name"], "quarter": qs[-1], "prev_quarter": qs[-2] if prev else None,
                     "filed": latest.get("filed"), "url": latest.get("url"),
                     "names": (n or b)["names"], "kind": (n or b)["kind"], "group": (n or b)["group"],
                     "shares": n["shares"] if n else None, "pct": n["pct"] if n else None,
                     "prev_shares": b["shares"] if b else None, "prev_pct": b["pct"] if b else None,
                     "change": _change(n, b, prev is not None), "pct_change": round(n["pct"] - b["pct"], 2) if n and b else None,
                     # filed under another name than the quarter before: the same holder, named as each filing names it
                     **({"renamed": True, "prev_names": b["names"]} if renamed and n and b else {})})
    rows.sort(key=lambda r: r["company"].upper())
    held = [r for r in rows if r["pct"] is not None]
    return {"rows": rows, "count": len(held), "dropped": sum(1 for r in rows if r["change"] == "dropped"),
            "new": sum(1 for r in rows if r["change"] == "new"), "renamed": sum(1 for r in rows if r.get("renamed")), "keys": sorted(want)}


# ---------- following a holder ----------
def follows(uid: str) -> list[dict]:
    got = db.json_value(db.get_setting(FOLLOW_KEY + uid), {})
    return [i for i in got.get("items") or [] if isinstance(i, dict) and i.get("id") and i.get("names")]


def _save_follows(uid: str, items: list[dict]):
    db.set_setting(FOLLOW_KEY + uid, json.dumps({"uid": uid, "items": items}, separators=(",", ":"), ensure_ascii=False))


def follow(uid: str, label: str, names: list[str], every: bool = False) -> dict:
    """Follow a holder by the spellings ticked. `every` (feat108, "Follow this holder" from a public investor page): a message on each new
    filing that lists them, an unchanged stake too, not only on a change."""
    keys = sorted({norm(n[:200]) for n in names if norm(n[:200])})[:MAX_NAMES]
    if not keys:
        raise ValueError("Pick at least one name to follow.")
    items = follows(uid)
    same = next((i for i in items if i.get("names") == keys), None)
    if same:
        same["label"] = tidy_name(label)[:80] or same["label"]
        if every:
            same["every"] = True
    else:
        if len(items) >= MAX_FOLLOWS:
            raise ValueError(f"You can follow up to {MAX_FOLLOWS} holders. Unfollow one first.")
        import secrets
        same = {"id": secrets.token_hex(5), "label": tidy_name(label)[:80] or keys[0].title(), "names": keys,
                "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **({"every": True} if every else {})}
        items.append(same)
    _save_follows(uid, items)
    return same


def unfollow(uid: str, fid: str) -> bool:
    items = follows(uid)
    left = [i for i in items if i.get("id") != fid]
    if len(left) == len(items):
        return False
    _save_follows(uid, left)
    return True


def change_line(label: str, company_name: str, symbol: str, before: dict | None, now: dict | None, quarter: str, every: bool = False) -> str | None:
    """One followed holder's change in one company, in words: "new in Safari Industries (SAFARI) at 1.84%". `every`: an unchanged stake is
    a line too ("unchanged in ... at 1.84%"), for a holder followed for every new filing (feat108)."""
    q = _quarter_words(quarter)
    if now and not before:
        return f"{label}: new in {company_name} ({symbol}) at {now['pct']:.2f}% ({q})"
    if before and not now:
        return f"{label}: no longer listed above 1% in {company_name} ({symbol}), was {before['pct']:.2f}% ({q})"
    if now and before and (now["shares"] != before["shares"] or abs(now["pct"] - before["pct"]) >= 0.01):
        way = "up" if now["shares"] > before["shares"] or now["pct"] > before["pct"] else "down"
        return f"{label}: {way} in {company_name} ({symbol}) from {before['pct']:.2f}% to {now['pct']:.2f}% ({q})"
    if every and now:
        return f"{label}: unchanged in {company_name} ({symbol}) at {now['pct']:.2f}% ({q})"
    return None


def _quarter_words(q: str) -> str:
    try:
        return "quarter to " + date.fromisoformat(q).strftime("%-d %b %Y")
    except ValueError:
        return q


def follow_changes(symbol: str, company_name: str, before_q: dict | None, now_q: dict, quarter: str) -> dict[str, list[str]]:
    """{uid: [lines]} for the users following a holder whose entry in this company changed between two quarters."""
    if before_q is None:
        return {}
    b_rows, n_rows = _rows(before_q), _rows(now_q)
    out: dict[str, list[str]] = {}
    for k, raw in db.all_settings_with_prefix(FOLLOW_KEY):
        row = db.json_value(raw, {})
        uid = row.get("uid") or k[len(FOLLOW_KEY):]
        for f in row.get("items") or []:
            keys = set(f.get("names") or [])
            now, before, _ = pair(n_rows, b_rows, keys, True)       # a holder renamed in the filing hasn't gone (DF-016)
            def total(hit):
                return {"shares": sum(r["shares"] for r in hit), "pct": round(sum(r["pct"] for r in hit), 2)} if hit else None
            line = change_line(f.get("label") or "A holder you follow", company_name, symbol, total(before), total(now), quarter,
                               every=bool(f.get("every")))
            if line:
                out.setdefault(uid, []).append(line)
    return out


def message(lines: list[str]) -> str:
    more = f"; and {len(lines) - 6} more" if len(lines) > 6 else ""
    return ("Holders you follow, from new shareholding filings: " + "; ".join(lines[:6]) + more +
            ". Holdings above 1% at the quarter's end, as filed. Not advice.")


# ---------- the job ----------
def _state() -> dict:
    return db.json_value(db.get_setting(STATE_KEY), {})


def _save_state(st: dict):
    st["queue"] = (st.get("queue") or [])[:MAX_QUEUE]
    db.set_setting(STATE_KEY, json.dumps(st, separators=(",", ":")))


def enqueue(rows: list[dict], st: dict, per_company: int | None = None) -> int:
    """Add the filings not stored yet (each company's newest `per_company` quarters when given), newest first."""
    best = latest_per_quarter(rows)
    if per_company:
        by: dict[str, list] = {}
        for (sym, q), r in best.items():
            by.setdefault(sym, []).append(r)
        best = {(r["symbol"], r["quarter"]): r for rs in by.values() for r in sorted(rs, key=lambda r: r["quarter"])[-per_company:]}
    queued = {(x[0], x[1]): x for x in st.get("queue") or []}
    added = 0
    for (sym, q), r in best.items():
        have = company(sym)["q"].get(q)
        if have and have.get("filed", "") >= r["filed"]:
            continue
        old = queued.get((sym, q))
        if old and old[4] >= r["filed"]:
            continue
        queued[(sym, q)] = [sym, q, r["rec"], r["url"], r["filed"], r["name"]]
        added += 1
    st["queue"] = sorted(queued.values(), key=lambda x: (x[1], x[4]), reverse=True)
    return added


def requeue_old(st: dict) -> int:
    """Queue again each stored company's two latest quarters that an older parser read (the ones the search and the
    company page use), from the filing each was read from. Returns how many were queued."""
    queued = {(x[0], x[1]): x for x in st.get("queue") or []}
    added = 0
    for k, raw in db.all_settings_with_prefix(KEY):
        sym = k[len(KEY):]
        co = db.json_value(raw, {})
        qs = co.get("q") if isinstance(co.get("q"), dict) else {}
        for q in sorted(qs)[-2:]:
            row = qs[q] or {}
            if int(row.get("parser") or 1) >= PARSER or not _xbrl_ok(row.get("url") or "") or (sym, q) in queued:
                continue
            queued[(sym, q)] = [sym, q, row.get("rec") or row["url"], row["url"], row.get("filed") or q, co.get("name") or sym]
            added += 1
    st["queue"] = sorted(queued.values(), key=lambda x: (x[1], x[4]), reverse=True)
    return added


class Job:
    """Every five minutes: once a day (evening) read the exchange's list of shareholding filings for the last few days;
    the first time, about two filing seasons back. Then read up to BATCH queued XBRL documents, store each company's
    named holders, and tell followers of a holder whose entry changed (not during the first fill)."""

    def __init__(self, feed_fn, notify, can_alert, sleep=time.sleep):
        self.feed_fn, self.notify, self.can_alert, self.sleep = feed_fn, notify, can_alert, sleep
        self.status = {"last_run": None, "read": 0, "queued": 0, "sent": 0, "last_error": None, "listed": None}
        self.last_list = None

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="named-holders").start()

    def _loop(self):
        while True:
            if leader.leading():      # another container leads: it runs this pass
                job_status.one_pass("named-holders", lambda: self.tick(datetime.now(timezone.utc)), self.status, "holders")
            time.sleep(300)

    def list_due(self, now: datetime) -> date | None:
        from zoneinfo import ZoneInfo
        local = now.astimezone(ZoneInfo("Asia/Kolkata"))
        st = _state()
        if not st.get("backfilled"):
            return local.date()
        if local.strftime("%H:%M") < LIST_AT or st.get("listed_to") == local.date().isoformat() or self.last_list == local.date():
            return None
        return local.date()

    def refresh_list(self, today: date) -> int:
        nse = _nse(self.feed_fn())
        st = _state()
        added = 0
        if not st.get("backfilled"):
            to = today
            rows: list[dict] = []
            while to > today - timedelta(days=BACKFILL_DAYS):
                frm = max(to - timedelta(days=30), today - timedelta(days=BACKFILL_DAYS))
                rows += read_list(nse, frm, to)
                to = frm - timedelta(days=1)
                self.sleep(PAUSE)
            added = enqueue(rows, st, per_company=2)
            st["backfilled"] = True
            st["filling"] = True                 # the first fill: no messages until its queue is read
            st["parser"] = PARSER
        else:
            added = enqueue(read_list(nse, today - timedelta(days=LIST_DAYS), today), st)
            if st.get("parser") != PARSER:
                added += requeue_old(st)           # read again under today's parser, quietly (DF-016)
                st["parser"], st["filling"] = PARSER, True
        st["listed_to"] = today.isoformat()
        _save_state(st)
        self.last_list = today
        self.status.update(listed=today.isoformat(), queued=len(st["queue"]))
        return added

    def read_queue(self, limit: int = BATCH) -> int:
        st = _state()
        queue = st.get("queue") or []
        if not queue:
            if st.get("filling"):
                st["filling"] = False
                _save_state(st)
            return 0
        nse = _nse(self.feed_fn())
        quiet = bool(st.get("filling"))
        done, sent, msgs = 0, 0, {}
        for item in list(queue[:limit]):
            sym, q, rec, url, filed, name = item
            try:
                with memguard.heavy("holders"):          # one filing read and parsed in its turn (MEM-001)
                    parsed = parse_xbrl(fetch_xbrl(nse, url))
            except SourceError as e:
                if e.busy:
                    self.status["last_error"] = str(e)[:200]
                    break                        # the archive is turning us away: the rest wait for the next tick
                parsed = None
            except BadFiling:
                parsed = None
            queue.remove(item)
            done += 1
            if parsed is not None and (not parsed["symbol"] or parsed["symbol"] == sym):
                before, now = store(sym, {"symbol": sym, "quarter": q, "rec": rec, "url": url, "filed": filed, "name": name}, parsed)
                if not quiet:
                    for uid, lines in follow_changes(sym, parsed.get("name") or name, before, now, q).items():
                        msgs.setdefault(uid, []).extend(lines)
            self.sleep(PAUSE)
        st["queue"] = queue
        _save_state(st)
        for uid, lines in msgs.items():
            try:
                p = db.cached_profile(uid)
            except Exception:
                continue
            if self.can_alert(p):
                self.notify(p, "StratLab: holders you follow", message(lines), "/invest/holders")
                sent += 1
        self.status.update(read=self.status["read"] + done, queued=len(queue), sent=self.status["sent"] + sent)
        return done

    def tick(self, now: datetime) -> int:
        day = self.list_due(now)
        if day:
            self.refresh_list(day)
        n = self.read_queue()
        self.status.update(last_run=now.isoformat(timespec="minutes"), last_error=None if n or not day else self.status["last_error"])
        return n


# ---------- the routes ----------
router = APIRouter(tags=["invest"])


def _allowed(profile: dict) -> bool:
    return allows(plan_of(profile), "holders")


def _need(profile: dict, what: str):
    if not _allowed(profile):
        err(402, "upgrade_required", f"{what} is on the {PLANS[FEATURE_PLAN['holders']]['name']} plan.")


@router.get("/research/holders/{symbol}")
def named_holders(symbol: str, profile=Depends(current_profile)):
    """One Indian company's named holders above 1% in its latest shareholding pattern, with the change since the
    quarter before. For everyone: searching a holder across companies and following one is the paid part."""
    sym = str(symbol or "").strip().upper()
    if not SYMBOL.match(sym):
        err(400, "bad_symbol", "That doesn't look like a ticker.")
    problem = None
    try:
        ensure_company(sym)
    except (SourceError, BadFiling) as e:
        problem = str(e)
    got = company_view(sym)
    if got is None:
        if problem:
            err(503, "holders_unavailable", f"The shareholding filing couldn't be read just now ({problem}). Try again later.")
        # nothing filed (or not listed on NSE) is an answer, not a fault: an empty 200 the page leaves out quietly
        return ok({"symbol": sym, "available": False, "holders": [], "dropped": [], "search": _allowed(profile),
                   "message": f"No shareholding filing found for {sym} on the exchange."})
    return ok({**got, "available": True, "search": _allowed(profile)})


@router.get("/invest/holders")
def holder_search(q: str = "", profile=Depends(current_profile)):
    """Search named holders across every company read, by name, the best fit first. Basic and up."""
    _need(profile, "Searching named holders across companies")
    q = q.strip()[:80]
    if q and len(norm(q).replace(" ", "")) < 3:
        err(400, "short_query", "Type at least three letters of the holder's name.")
    return ok({"q": q, "groups": search(q) if q else [], "coverage": coverage(), "follows": follows(profile["id"]), "note": NOTE,
               # the holders named in the most companies, one tap each (DF-019); web246: beside a search too
               "popular": popular(wait=False)})


class HoldingsReq(BaseModel):
    # the app sends every spelling of a holder it merged (LIC: 42, TATA AIA 16): a long list is never a 422, the server
    # reads the distinct ones up to MAX_NAMES (RC1-002)
    names: list[str] = Field(min_length=1, max_length=2000)


def with_market(rows: list[dict]) -> list[dict]:
    """web246: beside each of a holder's companies, what the app keeps of it: its sector, market value, last close, the share's move over a year
    and what the holder's shares are worth at that close. A company the app has no price for keeps its filed figures, the rest None."""
    from . import results
    ctx = results.Context("IN")
    out = []
    for r in rows:
        f = ctx.facts(r["symbol"])
        last = f["last"]
        out.append({**r, "sector": f["sector"], "cap": f["cap"], "last": last, "last_at": f["last_at"], "last_live": bool(f.get("last_live")), "chg_1y": (ctx.snaps.get(r["symbol"]) or {}).get("chg_1y"),
                    "value": round(r["shares"] * last) if last and r["shares"] else None})
    return out


@router.post("/invest/holders/holdings")
def holder_holdings(req: HoldingsReq, profile=Depends(current_profile)):
    """Every company where the chosen spellings of a holder appear, alphabetical, with the quarter-on-quarter change."""
    _need(profile, "Searching named holders across companies")
    names = sorted({norm(n[:200]) for n in req.names if isinstance(n, str) and norm(n[:200])})[:MAX_NAMES]
    if not names:
        err(400, "no_names", "Pick at least one name.")
    got = holdings(names)
    return ok({**got, "rows": with_market(got["rows"]), "coverage": coverage(), "note": NOTE})


class FollowReq(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    names: list[str] = Field(min_length=1, max_length=2000)
    every: bool = False             # feat108: a message on each new filing that lists the holder, not only on a change


@router.put("/invest/holders/follow")
def holder_follow(req: FollowReq, profile=Depends(current_profile)):
    """Follow a holder (the spellings ticked): a message when a new quarter's filing changes their list."""
    _need(profile, "Following a holder")
    try:
        item = follow(profile["id"], req.label, req.names, every=req.every)
    except ValueError as e:
        err(400, "bad_follow", str(e))
    return ok({"item": item, "follows": follows(profile["id"])})


@router.delete("/invest/holders/follow/{fid}")
def holder_unfollow(fid: str, profile=Depends(current_profile)):
    if not re.fullmatch(r"[0-9a-f]{6,20}", fid or ""):
        err(404, "not_found", "That holder isn't followed.")
    if not unfollow(profile["id"], fid):
        err(404, "not_found", "That holder isn't followed.")
    return ok({"follows": follows(profile["id"])})
