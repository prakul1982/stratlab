"""us211: who owns a US company and what its insiders do, from the SEC's own filings (no AI, no new source: the SEC client the app holds,
intel/sec.py, within its rate limit).

Three kinds of filing in the company's filing list:
- Schedule 13D and 13G (whoever comes to hold more than 5% files one, and an amendment when it changes): since December 2024 a structured
  document, read exactly; an older one's cover page (us_holders.read_cover). The latest a holder is kept, and left out once it says 5% or
  less;
- the proxy statement (DEF 14A), its table of the shares each director and officer holds: read only when one table says it plainly (a column
  headed as shares beneficially owned and the row of all of them as a group), else not at all;
- Form 4, an insider's transactions, structured: purchases and sales in the market (codes P and S) apart from everything else (shares
  granted, options exercised, shares withheld for tax, gifts), which are only counted; a form filed under a plan adopted beforehand (SEC
  Rule 10b5-1) says so. An amended form (4/A) is not read: it restates one already counted.

Kept as one piece a company (kind "company:us_owners", computed), read with the deck's click ("filings", reads.py) and looked at again after
EVERY_DAYS; a click reads at most NEW_FORMS forms and NEW_HOLDERS schedules it has not read, newest first, so a company with hundreds of
forms fills in over its clicks, and the page says how far back what was read goes. Forms are kept WINDOW_DAYS back, at most MAX_ROWS lines, each a day's
transactions of one person and kind added up. Nothing here raises to its caller but a source that cannot be reached at all."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from ... import us_holders
from ..contracts import NamedHolder, OfficerHolding, OtherTrades, UsOwners

KIND = "company:us_owners"
SCHEMA = "company-us-owners/1"
READER = 1
EVERY_DAYS = 7
WINDOW_DAYS = 365
HOLDER_DAYS = 3 * 366             # a passive holder files again only when its stake moves, so an old schedule still stands
NEW_FORMS = 40
NEW_HOLDERS = 16
MAX_ROWS = 300
MAX_BYTES = 160 * 1024
FORM_BYTES = 2 * 1024 * 1024
PROXY_BYTES = 14 * 1024 * 1024
ABOVE = 5.0
OTHER_KINDS = {"A": "grant", "M": "exercise", "X": "exercise", "O": "exercise", "C": "exercise", "F": "tax", "G": "gift"}
MARKET = {"P": "bought", "S": "sold"}
_ENTITY = re.compile(r"\b(?:inc|llc|l\.l\.c|ltd|corp|company|co|plc|trust|fund|funds|partners|partnership|capital|holdings?|group|foundation|"
                     r"endowment|management|advisors?|investments?|bank|lp|l\.p|n\.a|sa|ag|gmbh|ulc|estate)\b\.?", re.I)
_SUFFIX = {"jr": "Jr", "sr": "Sr", "ii": "II", "iii": "III", "iv": "IV", "v": "V"}


def raw(client, url: str, limit: int) -> str:
    """One document of the SEC's archive as it is (sec.SEC.document gives its text), within the client's rate limit; never cached."""
    import httpx

    from ...intel.net import SourceError
    if not url.startswith("https://www.sec.gov/Archives/"):
        raise SourceError(client.name, "That isn't a document in the SEC's archive.")
    if not client.limit.take(max_wait=10.0):
        raise SourceError(client.name, f"{client.name} is busy (our rate limit). Try again in a minute.", busy=True)
    try:
        with client.http.stream("GET", url) as r:
            client.check(r)
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > limit:
                    raise SourceError(client.name, "The filing is too large to read here.")
    except httpx.HTTPError as e:
        raise SourceError(client.name, f"Couldn't reach the SEC ({e.__class__.__name__}).", busy=True) from None
    return bytes(buf).decode("utf-8", "replace")


# ---------- reading the documents (pure) ----------
def _tree(text: str):
    """The document's root with its namespaces dropped, or None when it is no XML."""
    try:
        root = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text or "").strip())
    except ET.ParseError:
        return None
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _t(el, path: str) -> str:
    got = el.find(path) if el is not None else None
    return " ".join("".join(got.itertext()).split()) if got is not None else ""


def _num(t) -> float | None:
    try:
        return float(str(t).replace(",", ""))
    except ValueError:
        return None


def _day(t) -> str | None:
    s = str(t or "").strip()
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})$", s)
    s = f"{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else s[:10]
    try:
        return date.fromisoformat(s).isoformat()
    except ValueError:
        return None


def person(name: str) -> str:
    """A person as a reader writes them: the SEC's index has "COOK TIMOTHY D" and "Borders Ben" (the family name first)."""
    words = [w.strip(",") for w in str(name or "").replace(",", " ").split()]
    if len(words) < 2 or _ENTITY.search(name):
        return " ".join(words) if not str(name).isupper() else " ".join(w if len(w) <= 3 and w not in ("INC", "THE") else w.title() for w in words)
    words = [w for w in words if w.lower().rstrip(".") not in ("md", "phd", "dr", "esq")] or words
    tail = [w for w in words[1:] if w.lower().rstrip(".") in _SUFFIX]
    given = [w for w in words[1:] if w not in tail]
    if not given:
        return " ".join(words)

    def case(w: str) -> str:
        if not w.isupper() or len(w) <= 1:
            return w
        t = w[:1] + w[1:].lower()
        t = re.sub(r"^(Mc|O')([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
        return re.sub(r"-([a-z])", lambda m: "-" + m.group(1).upper(), t)
    return " ".join([*map(case, given), case(words[0]), *(_SUFFIX[w.lower().rstrip(".")] for w in tail)])


def read_schedule(text: str, cik: int) -> dict | None:
    """{"holder", "pct", "shares", "others", "day"} of a structured Schedule 13D or 13G about the company (`cik`); None when it is about
    another company or is no such document. With several reporting persons (a manager and its funds) the organisation with the largest
    stake speaks for them, the first named on equal stakes."""
    root = _tree(text)
    if root is None or root.find(".//issuerInfo") is None:
        return None
    if int(_t(root, ".//issuerInfo/issuerCik") or _t(root, ".//issuerInfo/issuerCIK") or 0) != int(cik):
        return None
    got = []
    for p in [*root.iter("coverPageHeaderReportingPersonDetails"), *root.iter("reportingPersonInfo")]:
        name = _t(p, "reportingPersonName")
        pct = _num(_t(p, "classPercent") or _t(p, "percentOfClass"))
        shares = _num(_t(p, "reportingPersonBeneficiallyOwnedAggregateNumberOfShares") or _t(p, "aggregateAmountOwned"))
        kinds = {" ".join("".join(k.itertext()).split()) for k in p.iter("typeOfReportingPerson")}
        if name and pct is not None and 0 <= pct <= 100:
            got.append({"holder": name[:us_holders.NAME_MAX], "pct": pct, "shares": shares, "org": "IN" not in kinds or bool(_ENTITY.search(name))})
    if not got:
        return None
    top = max(got, key=lambda x: (x["pct"], x["org"]))
    return {"holder": top["holder"], "pct": top["pct"], "shares": top["shares"], "others": len(got) - 1,
            "day": _day(_t(root, ".//eventDateRequiresFilingThisStatement") or _t(root, ".//dateOfEvent"))}


def named_org(text: str) -> dict:
    """{"holder"} of an older schedule's cover that lists several reporting persons: the first organisation among them speaks for them (an
    owner and the companies they hold through), else the first named; {} when none is read."""
    names = [_clean(us_holders._IRS.sub("", m.group("name"))) for m in us_holders._NAME.finditer(us_holders._flat(text))]
    names = [n for n in names if 2 < len(n) <= us_holders.NAME_MAX]
    if not names:
        return {}
    return {"holder": names[0] if _ENTITY.search(names[0]) else next((n for n in names[1:] if _ENTITY.search(n)), names[0])}


def _clean(name: str) -> str:
    """A cover's reporting person without the form's own words after it ("... I.R.S. Identification No. of the above person:")."""
    return re.sub(r"\s*(?:\(?\s*I\.?\s?R\.?\s?S\.?\s+Ident|S\.?S\.?\s+or\s+I|\d{2}-\d{7}).*$", "", name, flags=re.S | re.I).strip(" :-,(")


def read_form4(text: str, cik: int) -> list[dict] | None:
    """The transactions of one Form 4 in the company's own shares, each person's day added up by kind: [{"date", "who", "role", "title",
    "code", "shares", "value", "after", "planned"}]; None when it is no Form 4 about the company. Options and share units (the derivative
    table) are not shares and are not counted; a line with no price has no value."""
    root = _tree(text)
    if root is None or root.tag != "ownershipDocument" or int(_t(root, "issuer/issuerCik") or 0) != int(cik):
        return None
    owner = root.find("reportingOwner")
    rel = owner.find("reportingOwnerRelationship") if owner is not None else None
    yes = lambda k: _t(rel, k).lower() in ("1", "true")                       # noqa: E731
    role = "kmp" if yes("isOfficer") else "director" if yes("isDirector") else "holder" if yes("isTenPercentOwner") else "other"
    who = person(_t(owner, "reportingOwnerId/rptOwnerName"))
    planned = _t(root, "aff10b5One").lower() in ("1", "true")
    by: dict[tuple, dict] = {}
    for tr in root.iterfind("nonDerivativeTable/nonDerivativeTransaction"):
        code, day = _t(tr, "transactionCoding/transactionCode"), _day(_t(tr, "transactionDate/value"))
        n = _num(_t(tr, "transactionAmounts/transactionShares/value"))
        if not code or not day or not n or n <= 0:
            continue
        px = _num(_t(tr, "transactionAmounts/transactionPricePerShare/value"))
        row = by.setdefault((day, code), {"date": day, "who": who, "role": role, "title": _t(rel, "officerTitle")[:80], "code": code, "shares": 0.0,
                                          "value": 0.0, "after": None, "planned": planned and code in MARKET})
        row["shares"] += n
        row["value"] = None if row["value"] is None or (code in MARKET and not px) else row["value"] + n * (px or 0.0)
        row["after"] = _num(_t(tr, "postTransactionAmounts/sharesOwnedFollowingTransaction/value"))
    return [{**r, "shares": round(r["shares"], 2), "value": round(r["value"], 2) if r["value"] and r["code"] in MARKET else None} for r in by.values()]


_CELL = re.compile(r"<t([dh])\b([^>]*)>(.*?)(?=<t[dh]\b|</tr|</table|\Z)", re.S | re.I)
_ROW = re.compile(r"<tr\b[^>]*>(.*?)(?=<tr\b|</table|\Z)", re.S | re.I)
_NOTE = re.compile(r"<sup\b.*?</sup>|<a\b[^>]*href=\"#[^>]*>\s*\(?\w{1,2}\)?\s*</a>", re.S | re.I)
_GROUP = re.compile(r"\bas\s+a\s+group\b|\ball\s+(?:\d+\s+)?(?:current\s+)?(?:directors|executive\s+officers)\b[^<]{0,60}\b(?:officers|directors)\b", re.I)
_HEAD_NO = re.compile(r"option|exercis|acquir|within|unit|phantom|deferred|restrict|percent|%|distribut|issuable|address|vesting|warrant|plan", re.I)


def _grid(table: str) -> list[list[tuple[int, int, str]]]:
    """A table's rows as [(first column, one past its last, text)], its empty cells left out."""
    out = []
    for tr in _ROW.finditer(table):
        at, row = 0, []
        for c in _CELL.finditer(tr.group(1)):
            m = re.search(r"colspan\s*=\s*[\"']?(\d+)", c.group(2), re.I)
            span = max(1, min(60, int(m.group(1)))) if m else 1
            text = html.unescape(re.sub(r"<[^>]+>", " ", _NOTE.sub("", c.group(3)))).replace("\u200b", " ").replace("\xa0", " ")
            text = " ".join(text.split())
            if text and text not in ("$", "%"):
                row.append((at, at + span, text))
            at += span
        if row:
            out.append(row)
    return out


def _shares(text: str) -> float | None:
    m = re.match(r"^(\d{1,3}(?:,\d{3})+|\d+)(?:\s*\(?\d{0,2}\)?(?:,\d)*)?$", re.sub(r"\s*\(\w+(?:,\s*\w+)*\)$", "", text.strip()))
    return _num(m.group(1)) if m else None


def _score(head: str) -> int:
    """How plainly a column's heading says it holds the shares beneficially owned (0: it does not)."""
    h = re.sub(r"\(\w{1,2}\)|\(#\)|\s\d{1,2}$", " ", head.lower()).strip()
    owned = bool(re.search(r"benefic|own", h))
    if _HEAD_NO.search(h):
        return 0
    if "total" in h and owned and not re.search(r"interest", h):
        return 5
    if h == "total":                       # the sum of the columns before it ("(a) + (b) + (c)")
        return 5
    if owned and re.search(r"benefic", h):
        return 4
    return 2 if owned and "share" in h else 0


_LEGAL = re.compile(r"^.{2,60}?\b(?:Inc|Incorporated|Corporation|Corp|LLC|L\.L\.C|L\.P|LP|Ltd|Limited|PLC|plc|N\.A|Trust|Group|Company|Co)\b\.?", re.S)


def above_five(rows: list) -> list[dict]:
    """[{"holder", "pct", "shares"}] of a table of the holders above 5%: a row of a name (its address after it), the shares and the percent
    of the class, under headings that say so."""
    head = " ".join(t for r in rows[:4] for _a, _b, t in r).lower()
    if not re.search(r"benefic", head) or not re.search(r"percent|%", head):
        return []
    out = []
    for i, r in enumerate(rows):
        if len(r) < 3 or not re.match(r"[A-Z]", r[0][2]):
            continue
        shares = next((v for _a, _b, t in r[1:] if (v := _shares(t)) is not None and v >= 100_000), None)
        pct = next((float(m.group(1)) for _a, _b, t in r[2:] if (m := re.match(r"^(\d{1,2}(?:\.\d+)?)\s*%?$", t)) and ABOVE <= float(m.group(1)) <= 95), None)
        name = r[0][2]
        for up in reversed(rows[max(0, i - 3):i]):           # its name over its address, a line each: "BlackRock, Inc." / street / city
            if not re.search(r",\s*[A-Z][A-Za-z.]{1,3}\s+\d{5}", r[0][2]) or len(up) != 1 or re.search(r"%|\b(?:owners?|holders|than)\b", up[0][2], re.I):
                break
            name = up[0][2]
        m = _LEGAL.match(name)
        name = (m.group(0) if m else re.split(r"\s*\(?\d", name)[0]).strip(" ,(")
        if shares and pct and 2 < len(name) <= 60 and not _GROUP.search(name) and not re.search(r"\b(?:total|name)\b", name, re.I):
            out.append({"holder": name, "pct": pct, "shares": shares})
    return out


def read_proxy(text: str) -> dict | None:
    """{"officers": [{"name", "shares", "pct", "under_one"}], "group": {...}, "group_n", "above": [{"holder", "pct", "shares"}]} from the proxy
    statement's tables of beneficial ownership; None when no table says either plainly (see the module's note). Pure."""
    above: list[dict] = []
    for m in re.finditer(r"<table\b.*?</table", text, re.S | re.I):
        if len(m.group(0)) < 600_000 and re.search(r"benefic", m.group(0), re.I) and len(got := above_five(_grid(m.group(0)))) > len(above):
            above = got
    officers = _officers_table(text)
    return {**(officers or {}), "above": above[:12]} if officers or above else None


def _officers_table(text: str) -> dict | None:
    best = None
    for m in _GROUP.finditer(text):
        a, z = text.rfind("<table", 0, m.start()), text.find("</table", m.start())
        a = max(a, text.rfind("<TABLE", 0, m.start()))
        if a < 0 or z < 0 or text.rfind("</table", a, m.start()) > a or z - a > 600_000:
            continue
        got = _officers(_grid(text[a:z + 8]))
        if got and (best is None or got["score"] > best["score"]):
            best = got
        if best and best["score"] >= 5:
            break
    return {k: v for k, v in best.items() if k != "score"} if best else None


def _officers(rows: list) -> dict | None:
    gi = next((i for i, r in enumerate(rows) if _GROUP.search(r[0][2] if r else "")), None)
    if gi is None:
        return None
    first = next((i for i, r in enumerate(rows) if len(r) >= 2 and any(_shares(t) is not None for _a, _b, t in r[1:]) and not re.search(r"name|benefic", r[0][2], re.I)), None)
    if first is None or first == 0 or first >= gi:
        return None
    # each column's heading: the texts of the rows above whose cells stand over it
    values = [r for r in rows[first:gi + 2]]
    spans: dict[tuple[int, int], int] = {}
    for r in values:
        for a, b, t in r[1:]:
            if _shares(t) is not None or t in ("—", "-", "–", "0"):
                spans[(a, b)] = spans.get((a, b), 0) + 1
    scored = []
    for (a, b), n in spans.items():
        head = " ".join(t for r in rows[:first] for x, y, t in r if x < b and y > a and not (x == 0 and y >= 6 and len(r) == 1))
        s = _score(head)
        if s and n >= 3:
            scored.append((s, -a, (a, b)))
    if not scored:
        return None
    score, _, (a, b) = max(scored)

    def at(r):
        return next((v for x, y, t in r[1:] if x < b and y > a and (v := _shares(t)) is not None), None)

    def share(r):
        for x, _y, t in r[1:]:
            if x >= b - 1 or x < a:
                if t.strip().rstrip("()0123456789 ") == "*" or re.search(r"less than (?:1|one)", t, re.I):
                    return None, True
                p = re.match(r"^(\d{1,2}(?:\.\d+)?)\s*%?$", t)
                if p and ("." in t or "%" in t) and float(p.group(1)) <= 100:
                    return float(p.group(1)), False
        return None, False
    out = []
    for r in rows[first:gi]:
        v = at(r)
        name = re.sub(r"\s*\(?\d{1,2}\)?(?:,\s*\d{1,2})*$|\*+$", "", r[0][2]).strip(" ,")
        if v is None or v <= 0 or not re.search(r"[A-Za-z]{2}", name) or len(name) > 60 or name.endswith(":") or _ENTITY.search(name):
            continue
        pct, under = share(r)
        out.append({"name": name, "shares": v, "pct": pct, "under_one": under})
    g = rows[gi]
    total = at(g) or (at(rows[gi + 1]) if gi + 1 < len(rows) else None)          # its figure sometimes on the next line ("(20 persons)")
    if len(out) < 3 or not total or total < max(o["shares"] for o in out):
        return None
    said = " ".join(t for _a, _b, t in g) + " " + (" ".join(t for _a, _b, t in rows[gi + 1][:1]) if gi + 1 < len(rows) else "")
    n = re.search(r"\(?\b(\d{1,3})\s+(?:persons|people|individuals|members|current|directors)|\ball\s+(\d{1,3})\b", said, re.I)
    pct, under = share(g)
    return {"score": score, "officers": out[:40], "group": {"name": "group", "shares": total, "pct": pct, "under_one": under},
            "group_n": int(next(x for x in n.groups() if x)) if n else None}


# ---------- one company's read ----------
def _filed(subs: dict, forms, since: str) -> list[dict]:
    rec = ((subs or {}).get("filings") or {}).get("recent") or {}
    cik = int((subs or {}).get("cik") or 0)
    out = []
    for form, at, acc, doc in zip(*(rec.get(k) or [] for k in ("form", "filingDate", "accessionNumber", "primaryDocument"))):
        if form in forms and at and at >= since and acc and doc:
            out.append({"form": form, "at": at, "acc": acc, "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace('-', '')}/{doc}"})
    return sorted(out, key=lambda x: x["at"], reverse=True)


def _raw_url(url: str) -> str:
    """The structured document behind the one the SEC draws from it ("xslF345X05/form4.xml" -> "form4.xml")."""
    return re.sub(r"/xsl[^/]+/([^/]+)$", r"/\1", url)


def _core(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(?:the|inc|llc|corp|corporation|ltd|plc|group|co|company|and subsidiaries)\b\.?", " ", name.lower()))


def piece_from(old: dict | None, subs: dict, read, cover, now: datetime) -> dict:
    """The kept piece after one look at the company's filing list: `read(url, limit)` a document as it is, `cover(url)` an older schedule's
    text. A document that can't be read is tried again on the next look; one read once is not read again. Pure but for its readers."""
    old = old if isinstance(old, dict) and int(old.get("reader") or 0) >= READER else {}
    cik, today = int((subs or {}).get("cik") or 0), now.date()
    busy = False

    def ask(fn, *a):
        nonlocal busy
        if busy:
            return None
        try:
            return fn(*a)
        except Exception as e:
            busy = busy or bool(getattr(e, "busy", False))
            print("company us owners: not read:", type(e).__name__, str(e)[:100])
            return None
    # the schedules: the latest of each holder
    since = (today - timedelta(days=HOLDER_DAYS)).isoformat()
    holders = {k: v for k, v in (old.get("holders") or {}).items() if v.get("at", "") >= since}
    left = 0
    for f in _filed(subs, us_holders.FORMS, since):
        if f["acc"] in holders or us_holders.filed_by(f["acc"]) == cik:
            continue
        if left >= NEW_HOLDERS or busy:
            break
        left += 1
        body = ask(read, _raw_url(f["url"]), FORM_BYTES) if f["url"].endswith(".xml") else None
        got = read_schedule(body, cik) if body else None
        if body is None and not f["url"].endswith(".xml") and (text := ask(cover, f["url"])):
            got = {**us_holders.read_cover(text), **named_org(text)}
            if us_holders.about_itself({"url": f["url"], "holder": got.get("holder"), "company": (subs or {}).get("name")}):
                got = None
            body = text
        if body is None:
            continue
        kind, _amend = us_holders.FORMS[f["form"]]
        holders[f["acc"]] = {"at": f["at"], "kind": kind, "url": f["url"], **{k: (got or {}).get(k) for k in ("holder", "pct", "shares", "day")}}
    # the forms: the days' transactions, newest first
    since4 = (today - timedelta(days=WINDOW_DAYS)).isoformat()
    forms = {k: v for k, v in (old.get("forms") or {}).items() if v.get("at", "") >= since4}
    listed = _filed(subs, ("4",), since4)
    new = 0
    for f in listed:
        if f["acc"] in forms or not f["url"].endswith(".xml"):
            continue
        if new >= NEW_FORMS or busy:
            break
        new += 1
        body = ask(read, _raw_url(f["url"]), FORM_BYTES)
        if body is not None:
            forms[f["acc"]] = {"at": f["at"], "url": f["url"], "rows": read_form4(body, cik) or []}
    unread = [f["at"] for f in listed if f["url"].endswith(".xml") and f["acc"] not in forms]
    # the proxy statement: the newest, once
    proxy = old.get("proxy") if isinstance(old.get("proxy"), dict) else None
    newest = next(iter(_filed(subs, ("DEF 14A",), (today - timedelta(days=550)).isoformat())), None)
    if newest and (proxy or {}).get("acc") != newest["acc"] and (body := ask(read, newest["url"], PROXY_BYTES)) is not None:
        proxy = {"acc": newest["acc"], "at": newest["at"], "url": newest["url"], **(read_proxy(body) or {})}
    # bounded: the newest lines, the forms with none of them kept as read
    kept, n = {}, 0
    for acc, v in sorted(forms.items(), key=lambda kv: kv[1]["at"], reverse=True):
        rows = v["rows"] if n + len(v["rows"]) <= MAX_ROWS else []
        n += len(rows)
        kept[acc] = {**v, "rows": rows}
    return {"schema": SCHEMA, "reader": READER, "looked_at": now.isoformat(timespec="minutes"), "holders": holders, "forms": kept, "proxy": proxy,
            "covered_since": max([since4, *([(date.fromisoformat(max(unread)) + timedelta(days=1)).isoformat()] if unread else [])]),
            "listed": len(listed), "left": len(unread)}


def stored(symbol: str) -> dict | None:
    from ... import computed
    hit = computed.get(KIND, ["US", symbol], count=False)
    return hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None


def due(symbol: str, now: datetime | None = None, piece: dict | None = None) -> bool:
    """Whether the company's owners were never read, by an earlier reader, over EVERY_DAYS ago, or with forms left unread a day ago."""
    piece = stored(symbol) if piece is None else piece
    if not piece or int(piece.get("reader") or 0) < READER:
        return True
    try:
        age = (now or datetime.now(timezone.utc)) - datetime.fromisoformat(str(piece.get("looked_at")))
    except (TypeError, ValueError):
        return True
    return age >= timedelta(days=1 if piece.get("left") else EVERY_DAYS)


def refresh(symbol: str, client=None, now: datetime | None = None) -> dict:
    """One company's filings looked at now and kept: {"holders", "forms", "left", "kept"}."""
    import json

    from ... import computed, memguard
    from ...intel import sector_metrics
    client = client or (sector_metrics._feeds["sec"]() if sector_metrics._feeds["sec"] else None)
    if client is None:
        return {"kept": False}
    now = now or datetime.now(timezone.utc)
    subs = client.submissions(client.cik(symbol))
    with memguard.heavy("company us owners"):
        piece = piece_from(stored(symbol), subs, lambda url, limit: raw(client, url, limit), client.document, now)
    body = json.dumps(piece, separators=(",", ":"), ensure_ascii=False)
    if len(body.encode("utf-8")) > MAX_BYTES:                # the oldest forms' lines go first
        for acc in sorted(piece["forms"], key=lambda a: piece["forms"][a]["at"]):
            piece["forms"][acc]["rows"] = []
            if len(json.dumps(piece, separators=(",", ":"), ensure_ascii=False).encode("utf-8")) <= MAX_BYTES:
                break
    ok = computed.put(KIND, ["US", symbol], piece, label=f"US:{symbol}", region="US") is not None
    return {"holders": len(piece["holders"]), "forms": len(piece["forms"]), "left": piece["left"], "kept": ok}


# ---------- the model's parts (pure) ----------
SPLITS = (2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50)
SPLIT_NEAR = 0.12              # a stated share count this near a whole split of what its percentage makes of today's shares is on the old basis
STALE_DAYS = 457               # rel225: a stake filed over 15 months ago is marked an older filing


def as_of_today(rows: list[NamedHolder], shares_out: float | None, today: str | None) -> list[NamedHolder]:
    """rel225 (NVIDIA: BlackRock "7.3%, 180,593,555 shares" of January 2024, before the ten-for-one split of that June, beside Vanguard's "7.3%,
    1,777,408,252"): a stake's shares on today's share basis, and one filed over STALE_DAYS ago marked. The split is read off the filing's own two
    figures: its percentage of the shares in issue today against the shares it states, when they are a whole split apart (`shares_out`: the shares
    today's market value makes). Never a guess: any other gap leaves the filing's figure as it is."""
    from datetime import date
    out = []
    for h in rows:
        upd: dict = {}
        if h.shares and h.pct and shares_out:
            k = shares_out * h.pct / 100 / h.shares
            n = next((n for n in SPLITS if abs(k / n - 1) <= SPLIT_NEAR), None)
            m = next((n for n in SPLITS if abs(k * n - 1) <= SPLIT_NEAR), None)
            if n or m:
                upd = {"shares": float(round(h.shares * n if n else h.shares / m)), "split": f"{n} for one" if n else f"one for {m}"}
        try:
            old = bool(h.filed and today) and (date.fromisoformat(str(today)[:10]) - date.fromisoformat(str(h.filed)[:10])).days > STALE_DAYS
        except ValueError:
            old = False
        out.append(h.model_copy(update={**upd, "stale": old}) if upd or old else h)
    return out


def named(piece: dict) -> list[NamedHolder]:
    """The holders above 5%, each at its latest schedule, the largest first, with the change on its schedule before in points."""
    by: dict[str, list[dict]] = {}
    for v in sorted((piece.get("holders") or {}).values(), key=lambda v: v.get("at") or "", reverse=True):
        if v.get("holder") and v.get("pct") is not None:
            by.setdefault(_core(v["holder"]), []).append(v)
    # a holder the proxy statement names above 5% with no schedule read (its last one is older than HOLDER_DAYS): as the proxy has it
    px = piece.get("proxy") if isinstance(piece.get("proxy"), dict) else {}
    rows = list(px.get("above") or []) + [{"holder": o["name"], "pct": o["pct"], "shares": o["shares"], "own": True} for o in px.get("officers") or []
                                          if (o.get("pct") or 0) >= ABOVE]
    seen: set = set()
    out = []
    for r in rows:
        k = _core(r["holder"])
        if k and k not in by and k not in seen:
            seen.add(k)
            out.append(NamedHolder(holder=r["holder"], pct=r["pct"], kind="Director or officer" if r.get("own") else "Named in the proxy statement",
                                   shares=r.get("shares"), filed=px.get("at"), url=px.get("url") or ""))
    for vs in by.values():
        v, was = vs[0], vs[1] if len(vs) > 1 else None
        if v["pct"] < ABOVE:
            continue
        name = v["holder"] if not v["holder"].isupper() else person(v["holder"]) if _ENTITY.search(v["holder"]) else v["holder"].title()
        out.append(NamedHolder(holder=name, pct=v["pct"], change_pts=round(v["pct"] - was["pct"], 2) if was else None, quarter="",
                               kind="Active stake" if v["kind"] == "13D" else "Passive stake", shares=v.get("shares"), filed=v["at"],
                               url=v.get("url") or ""))
    return sorted(out, key=lambda h: (-(h.pct or 0.0), h.holder))[:10]


def owners(piece: dict) -> UsOwners | None:
    px = piece.get("proxy") if isinstance(piece.get("proxy"), dict) else {}
    counts: dict[str, list[float]] = {}
    for f in (piece.get("forms") or {}).values():
        for r in f.get("rows") or []:
            if r.get("code") not in MARKET:
                counts.setdefault(OTHER_KINDS.get(r.get("code"), "other"), []).append(float(r.get("shares") or 0))
    others = [OtherTrades(kind=k, n=len(counts[k]), shares=round(sum(counts[k]), 2)) for k in ("grant", "exercise", "tax", "gift", "other") if k in counts]
    officers = [OfficerHolding(**o) for o in sorted(px.get("officers") or [], key=lambda o: -(o.get("shares") or 0))]
    if not officers and not others:
        return None
    g = px.get("group")
    return UsOwners(officers=officers, group=OfficerHolding(**{**g, "name": "group"}) if g and officers else None, group_n=px.get("group_n") if officers else None,
                    proxy_date=px.get("at") if officers else None, proxy_url=(px.get("url") or "") if officers else "", others=others)


def trade_rows(piece: dict) -> list[dict]:
    """The purchases and sales in the market as figures/trades.py's rows (one a person, a day and a side)."""
    out = []
    for acc, f in (piece.get("forms") or {}).items():
        for i, r in enumerate(f.get("rows") or []):
            side = MARKET.get(r.get("code"))
            if side:
                out.append({"id": f"{acc}:{i}", "kind": "insider", "date": r["date"], "filed": f["at"], "who": r["who"], "relation": r["role"],
                            "side": side, "mode": "market", "qty": r["shares"], "price": round(r["value"] / r["shares"], 4) if r.get("value") else None,
                            "value": r.get("value"), "url": f.get("url") or "", "title": r.get("title") or "", "planned": bool(r.get("planned"))})
    return out
