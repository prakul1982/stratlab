"""Indian company fundamentals from Screener.in's public company pages.

Screener has no API, so this reads the page the way Hindsight did, but from the
server (no public CORS proxies). If Screener changes its layout, the parser
degrades to whatever it can still find instead of failing the whole page."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import re
import time

import httpx

from .. import data_rules, figure_scale, half_years, html_tree, old_quarters, year_ends
from . import last_pages
from .net import BROWSER_UA, JOB_WAIT, Packed, Source, SourceError, TTLCache, num, in_job, rate_wait, with_rate_wait


_CITE = re.compile(r"\s*\[\d{1,3}\]")
# where a profile's own words end and its pasted breakdowns begin: "[1] Revenue Breakup Q3FY26 [1] BFSI : 31.9% …"
_BREAKDOWN = re.compile(r"\s*(?:\[\d{1,3}\]\s*)?\b(?:Revenue|Business|Segment(?:al)?|Geograph\w*|Product|Order book|Key)\s+"
                        r"(?:Breakup|Break-up|Mix|Split|Share|Wise|Highlights?)\b.*$", re.I | re.S)


# a section heading pasted into the running text ("... retail Architecture Reliance Industries Limited holds ..."): the
# heading word sits between a sentence that never ended and the capitalised start of the next (R31-015), or right after a
# sentence that did ("... in the conglomerate. Architecture Reliance Industries Limited holds ...", R47-006)
_HEADING = re.compile(r"(?<=[a-z0-9\)\.])(?<![Tt]he)(?<![Oo]ur)\s+(?:Architecture|Overview|Background|Operations|Strategy|Segments|Highlights)\s+(?=[A-Z][a-z])")


# hosts that are never a company's own website: the profile's links to its credit ratings, an encyclopaedia, the exchanges and the
# news (LIVE5-011: RELIANCE's "website" was a rating agency's PDF, TCS's a 2019-20 annual report, INFY's CRISIL, TITAN's CARE)
NOT_OWN_SITE = ("screener.in", "bseindia.com", "nseindia.com", "wikipedia.org", "wikimedia.org", "crisil.com", "icra.in", "icraindia.com",
                "careratings.com", "careedge.in", "indiaratings.co.in", "brickworkratings.com", "acuite.in", "infomerics.com",
                "moodys.com", "spglobal.com", "fitchratings.com", "moneycontrol.com", "economictimes.indiatimes.com", "livemint.com",
                "business-standard.com", "google.com", "linkedin.com", "twitter.com", "x.com", "facebook.com", "youtube.com",
                "instagram.com", "sebi.gov.in", "mca.gov.in")
_FILE = re.compile(r"\.(?:pdf|xlsx?|docx?|zip|pptx?|jpe?g|png)$", re.I)


def own_site(href: str) -> str | None:
    """A company's own website from a profile link, as its home page ("https://www.ril.com/"): None for a document (a PDF report), a
    third party's site (a rating agency, an encyclopaedia, an exchange, the news) or anything that isn't a web address."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(str(href or "").strip())
    except ValueError:
        return None
    host = (u.hostname or "").lower().rstrip(".")
    if u.scheme not in ("http", "https") or "." not in host or _FILE.search(u.path or ""):
        return None
    if any(host == b or host.endswith("." + b) for b in NOT_OWN_SITE):
        return None
    return f"{u.scheme}://{host}/"


def clean_profile(text: str | None) -> str | None:
    """A company profile as people read it: no "[1]" footnote marks and no breakdown lists pasted after the
    description (R5O-027). Nothing left: None."""
    if not text:
        return text
    t = _BREAKDOWN.sub("", str(text))
    t = _CITE.sub("", t)
    t = _HEADING.sub(". ", t)
    t = re.sub(r"\.\s*\.\s", ". ", t)          # a heading after a full stop leaves one, not two
    t = re.sub(r"\s+", " ", t).strip(" :;,-")
    return t or None


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).replace(" ", " ").strip() if el else ""


def _label(el) -> str:
    return re.sub(r"\s*\+\s*$", "", _text(el)).strip()


def _table(section) -> dict | None:
    """{"cols": [...], "rows": {label: [numbers]}} from a section's first data table."""
    if section is None:
        return None
    table = section.find("table", class_="data-table") or section.find("table")
    if table is None:
        return None
    head = table.find("thead")
    cols = [_text(th) for th in (head.find_all("th") if head else [])][1:]
    rows = {}
    body = table.find("tbody") or table
    for tr in body.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 2:
            continue
        label = _label(tds[0])
        if label:
            rows[label] = [num(_text(td)) for td in tds[1:]]
    return {"cols": cols, "rows": rows} if rows else None


def _row(table: dict | None, *prefixes: str) -> list:
    if not table:
        return []
    for label, vals in table["rows"].items():
        if any(label.lower().startswith(p.lower()) for p in prefixes):
            return vals
    return []


def parse(html: str) -> dict:
    with html_tree.tree(html) as soup:
        return _parsed(html, soup)


def _parsed(html: str, soup) -> dict:
    out: dict = {"name": _text(soup.find("h1")), "ratios": {}, "growth": {}, "pros": [], "cons": []}
    cid = re.search(r'data-company-id="(\d+)"', html)
    if cid:
        out["company_id"] = cid.group(1)       # for the balance-sheet breakdown (cash), fetched separately

    ratios = soup.find(id="top-ratios")
    for li in ratios.find_all("li") if ratios else []:
        n, v = li.find(class_="name"), li.find(class_="value")
        if n and v:
            out["ratios"][_text(n)] = _text(v)

    prof = soup.find(class_="company-profile")
    if prof:
        paras = [_text(p) for p in prof.find_all("p")]
        paras = [p for p in paras if len(p) > 30]
        if paras:
            about = clean_profile(" ".join(paras[:2]))
            if about:
                out["about"] = about[:1200]
        for a in prof.find_all("a", href=True):
            site = own_site(a["href"])
            if site:
                out.setdefault("website", site)

    for sec_id, key in (("quarters", "quarters"), ("profit-loss", "pl"), ("balance-sheet", "balance"),
                        ("cash-flow", "cashflow"), ("ratios", "ratios_table"), ("shareholding", "shareholding")):
        t = _table(soup.find(id=sec_id))
        if t:
            out[key] = t

    for tb in soup.find_all("table", class_="ranges-table"):
        th = tb.find("th")
        title = _text(th)
        rows = {}
        for tr in tb.find_all("tr"):
            tds = tr.find_all("td")
            if len(tds) >= 2:
                rows[_text(tds[0]).rstrip(":").strip()] = _text(tds[1])
        key = ("sales" if "Sales" in title else "profit" if "Profit" in title
               else "price" if "Price" in title else "roe" if "Equity" in title else None)
        if key:
            out["growth"][key] = rows

    peers = soup.find(id="peers")       # the exchange-style classification: sector › industry › basic industry
    path = [_text(a) for a in (peers.find_all("a", href=True) if peers else []) if a["href"].startswith("/market/")]
    if path:
        out["industry_path"] = path[:4]

    for cls in ("pros", "cons"):
        box = soup.find(class_=cls)
        if box:
            out[cls] = [_text(li) for li in box.find_all("li") if _text(li)][:6]
    return out


def _find(rows: dict, *prefixes: str) -> str | None:
    return next((k for k in rows if str(k).lower().startswith(prefixes)), None)


LENDER_TOLERANCE = 0.08       # a financing profit this share of revenue away from the profit before tax is not that profit


def fix_lender_margins(p: dict) -> dict:
    """A bank's "Financing Profit" and "Financing Margin %" the way a lender's own accounts add up (R10O-011: ICICI Bank's
    margin read -12% to -29% a quarter beside a net margin near 30%). The source's financing profit is revenue less the
    expenses AND less the interest line, and for a bank its expenses already hold the interest, so the interest is taken
    out twice. Each column is checked against the profit before tax (a lender's financing profit is what the profit before
    tax is made of): the reported figure when it fits; else the figure with the interest added back, when that fits; else
    none, and a margin that can't be checked is not shown. Without a profit before tax a negative margin beside a profit
    can only be the double count, so it is corrected or left out the same way. Whatever fits, a negative financing margin
    beside a positive net profit is left out (R12-002). Changes `p` and returns it."""
    for name in ("quarters", "pl"):
        t = p.get(name) or {}
        rows = t.get("rows") or {}
        fm, fp = _find(rows, "financing margin"), _find(rows, "financing profit")
        sales = _find(rows, "sales", "revenue")
        if not fm or not sales:
            continue
        interest, pbt, other, net = _find(rows, "interest"), _find(rows, "profit before tax"), _find(rows, "other income"), _find(rows, "net profit")
        n = len(rows[fm])
        new_fm, new_fp = [], []
        for i in range(n):
            def at(key, i=i):
                v = rows[key][i] if key and i < len(rows[key]) else None
                return v if isinstance(v, (int, float)) else None
            s, m, f = at(sales), at(fm), at(fp)
            if f is None and s and m is not None:
                f = s * m / 100
            if s is None or s <= 0 or m is None:
                new_fm.append(m)
                new_fp.append(at(fp))
                continue
            i_ = at(interest)
            candidates = [f] + ([f + i_] if i_ is not None and f is not None else [])
            profit, p_ = at(net), at(pbt)
            good = None
            if p_ is not None:
                targets = [p_] + ([p_ - at(other)] if at(other) is not None else [])
                good = next((c for c in candidates if c is not None and any(abs(c - t_) <= LENDER_TOLERANCE * s for t_ in targets)), None)
            elif f is not None and (f >= 0 or profit is None or profit <= 0):
                good = f
            else:
                good = next((c for c in candidates[1:] if c is not None and c >= 0), None)
            if good is not None and good < 0 and profit is not None and profit > 0:
                # a financing loss beside a net profit is the consolidated accounts' split, not a margin: the group's
                # insurers and brokers book their costs in the expenses and their income in other income, so revenue less
                # interest less expenses is negative and equals the profit before tax less other income, which the check
                # above accepts (R12-002: ICICI Bank -18% to -29% a quarter, HDFC Bank, SBI and Kotak too, beside net
                # margins near 30%). No figure is a lender's financing margin there: left out, not shown wrong
                good = None
                if name == "pl" and i < len(t.get("cols") or []):
                    p.setdefault("financing_left_out", []).append(str(t["cols"][i]).strip())      # rel225: the page says why (company_tables.financing_note)
            new_fp.append(round(good) if good is not None else None)
            new_fm.append(round(good / s * 100) if good is not None else None)
        rows[fm] = new_fm
        if fp:
            rows[fp] = new_fp
    return p


def pe_basis(p: dict) -> str | None:
    """What _pe divides the price by: "ttm" (the trailing twelve months' EPS), "year" (the latest year's) or None (the
    source's own P/E), so the page can say which period its P/E is on (DD-015)."""
    pl = p.get("pl") or {}
    eps = next((v for k, v in (pl.get("rows") or {}).items() if str(k).upper().startswith("EPS")), None)
    if p.get("region") == "US" or not eps:
        return None
    pairs = [(str(c).strip().upper(), num(v)) for c, v in zip(pl.get("cols") or [], eps)]
    if any(c == "TTM" and v is not None for c, v in pairs):
        return "ttm"
    return "year" if any(c != "TTM" and v is not None for c, v in pairs) else None


def _pe(p: dict, price: float | None) -> float | None:
    """P/E as the page's own numbers give it: the price over the trailing twelve months' earnings per share (the EPS
    row's TTM column: profit that belongs to the shareholders), else over the latest year's; none for a loss. The
    source's own "Stock P/E" doesn't always reconcile with the consolidated figures beside it (TCS, October 2026: 14.0
    against 2,075 / 137.64 = 15.1), so it is only the fallback when the page has no EPS row. US filings' ratios are
    worked out from the filings (sec.ratios) and stand as they are."""
    r = p.get("ratios") or {}
    pl = p.get("pl") or {}
    eps = next((v for k, v in (pl.get("rows") or {}).items() if str(k).upper().startswith("EPS")), None)
    if p.get("region") == "US" or not eps or not price:
        return num(r.get("Stock P/E"))
    cols = [str(c).strip().upper() for c in pl.get("cols") or []]
    pairs = [(c, num(v)) for c, v in zip(cols, eps)]
    ttm = next((v for c, v in pairs if c == "TTM"), None)
    years = [v for c, v in pairs if c != "TTM" and v is not None]
    latest = ttm if ttm is not None else (years[-1] if years else None)
    if latest is None:
        return num(r.get("Stock P/E"))
    if latest <= 0:
        return None
    pe = round(price / latest, 1)
    if pe < MIN_PE:          # earnings per share above the price: an EPS row in other units than the price, not a P/E
        own = num(r.get("Stock P/E"))
        return own if own is not None and own >= MIN_PE else None
    return pe


def pe_eps(p: dict, pe: float | None, price: float | None) -> float | None:
    """rel225 (ITC's P/E 19.6 on its overview and 19.7 in its full analysis, both 296.50 over 15.08): the earnings per share the page's P/E stands on,
    so a new price divides by them again instead of scaling a figure already rounded to a decimal. None when the P/E is the source's own."""
    pl = p.get("pl") or {}
    eps = next((v for k, v in (pl.get("rows") or {}).items() if str(k).upper().startswith("EPS")), None)
    if pe is None or not price or not eps or p.get("region") == "US":
        return None
    pairs = [(str(c).strip().upper(), num(v)) for c, v in zip(pl.get("cols") or [], eps)]
    ttm = next((v for c, v in pairs if c == "TTM"), None)
    years = [v for c, v in pairs if c != "TTM" and v is not None]
    latest = ttm if ttm is not None else (years[-1] if years else None)
    return latest if latest and latest > 0 and abs(price / latest - pe) <= 0.051 else None


PE_AGREE = 0.25               # a P/E and market value ÷ last-12-months profit this far apart (as a share of the P/E) are different bases
PE_ROUNDING = 0.5             # ...but half a turn apart is rounding


def ttm_profit(p: dict) -> float | None:
    """The trailing-twelve-months net profit of the annual table (its TTM column), when it has one."""
    pl = p.get("pl") or {}
    cols = pl.get("cols") or []
    if not cols or str(cols[-1]).strip().upper() != "TTM":
        return None
    for name, vals in (pl.get("rows") or {}).items():
        if str(name).lower().startswith("net profit") and vals and len(vals) == len(cols):
            return num(vals[-1]) if not isinstance(vals[-1], (int, float)) else vals[-1]
    return None


def pe_agrees(shown: float, implied: float, ttm: float) -> bool:
    """Whether a P/E and the one worked out from market value ÷ last-12-months profit are one figure: within PE_AGREE, or half a
    turn, with the slack a profit given to the whole crore (or the paisa below 10) allows. The quality audit judges a page by
    this same rule (LIVE2-025)."""
    slack = PE_AGREE + (0.005 if abs(ttm) < 10 else 0.5) / abs(ttm)
    return abs(implied - shown) <= PE_ROUNDING or abs(implied - shown) / abs(shown) <= slack


def on_todays_shares(p: dict, pe: float | None, price: float | None, cap_cr: float | None) -> float | None:
    """The P/E on the shares in issue now, where shares issued since (or within) the period its earnings are of make the price over the earnings per share
    too low; None where nothing says so. ov r1 (round 34; Millworks Technologies, listed in the year: ₹800.10 over the year's ₹29.06 a share is 27.5, on
    1.27 crore shares, beside a market value of ₹1,440 crore on 1.8 crore shares and a profit of ₹37 crore, which are 38.9 times apart). Only where the share
    capital itself tells it: the count behind the earnings per share is one of the year's own (between the capital's at its two ends), and the count now is
    above it: the newest balance sheet's, or up to twice the last one's where the issue is newer than that (a listing sells a quarter or so).
    A minority's share of a loss, which gives the same gap with no new share, is left as it is."""
    pl, bal, face = p.get("pl") or {}, p.get("balance") or {}, num((p.get("ratios") or {}).get("Face Value"))
    if p.get("region") == "US" or not pe or pe <= 0 or not price or not cap_cr or not face:
        return None
    cols = [str(c).strip() for c in pl.get("cols") or []]
    held = [(c, n, e) for c, n, e in zip(cols, _row(pl, "Net Profit"), _row(pl, "EPS")) if n and e and n > 0 and e > 0]
    if not held or held[-1][0] != cols[-1]:
        return None
    col, profit, eps = held[-1]
    capital = [(str(c).strip(), v) for c, v in zip(bal.get("cols") or [], _row(bal, "Equity Capital")) if v]
    year = col if col.upper() != "TTM" else next(iter(reversed(cols[:-1])), None)
    at = next((i for i, (c, _v) in enumerate(capital) if c == year), None)
    if at is None:
        return None
    ends, newest = [v / face for _c, v in capital[max(at - 1, 0):at + 1]], capital[-1][1] / face
    behind, now, slack = profit / eps, cap_cr / price, EPS_AGREE + (0.005 if profit < 10 else 0.5) / profit
    if not min(ends) * (1 - slack) <= behind <= max(ends) * (1 + slack) or now <= min(ends) * (1 + SHARES_DRIFT) or behind >= now:
        return None
    if abs(now / newest - 1) > TRUST_GAP and not newest < now <= 2 * newest or pe_agrees(pe, cap_cr / profit, profit):
        return None
    return round(cap_cr / profit, 1)


def checked_pe(p: dict, price: float | None, cap_cr: float | None) -> tuple[float | None, str | None]:
    """(P/E, why it is n/a). The price over the trailing earnings per share (_pe), set against the market value over the
    last 12 months' profit (LIVE2-025): where the two bases disagree beyond PE_AGREE the figure is not published unless something
    reconciles it. The source's own P/E settles it when it agrees with the market value (BLUECLOUDS: the EPS row counts fewer shares than
    are in issue now, 28.5 against 40.6) or when it agrees with ours (minority holders' share of the profit, which the page's
    note says); with neither, no P/E is shown, with the reason, until the numbers agree."""
    pe = _pe(p, price)
    ttm = ttm_profit(p)
    if more := on_todays_shares(p, pe, price, cap_cr):
        return more, None
    if p.get("region") == "US" or pe is None or pe <= 0 or not cap_cr or not ttm or ttm <= 0:
        return pe, None
    implied = cap_cr / ttm
    if pe_agrees(pe, implied, ttm):
        return pe, None
    own = num((p.get("ratios") or {}).get("Stock P/E"))
    # a source P/E under one can't settle it, even when it agrees with market value ÷ the net profit row: that row is then
    # more than the whole market value, the minority holders' share in it (audit, 1 Nov: SADBHIN showed 0.96 against 2.8 on
    # the earnings per share its own shareholders have)
    if own is not None and own >= MIN_PE:
        if pe_agrees(own, implied, ttm):
            return own, None
        if pe_agrees(pe, own, ttm):
            return pe, None
    return None, (f"Price over earnings per share gives {pe:,.1f}, market value over the last 12 months' net profit gives {implied:,.1f}, "
                  "and no third figure settles which is right")


def gain_driven_why(p: dict, book: float | None) -> str | None:
    """acc126 (LIVE22 A N-19: Vodafone Idea, P/E 3.4 beside a net loss of ₹5,975 crore and a book value of -₹4.09): a P/E that rests on the last
    four quarters' earnings when one of them had a one-off other-income lift (the page's footnote) and the newest quarter is a net loss, or the
    book value is negative, is not a P/E: the earnings it divides by were a gain. The reason is returned; None when the P/E stands."""
    if p.get("region") == "US":
        return None
    qp = [v for v in _row(p.get("quarters"), "Net Profit") if isinstance(v, (int, float))]
    losing = (bool(qp) and qp[-1] < 0) or (book is not None and book <= 0)
    if not losing:
        return None
    from .company import base_effects, pe_one_off_note
    lift = pe_one_off_note(base_effects(p), p)
    if not lift:
        return None
    return (f"The last 12 months' profit rests on a one-off: {lift}, and " + (f"the newest {half_years.word(half_years.per(p))} is a net loss" if qp and qp[-1] < 0 else "the book value is negative")
            + ", so a price over those earnings isn't a P/E (n/m, gain-driven)")


GAIN_SHARE = 0.5               # acc131: other income above this share of the year's profit before tax makes the year's profit a gain


def gain_driven_profit(p: dict, latest: int | None) -> str | None:
    """acc131 (LIVE23A-004: Vodafone Idea, a 77.0% net margin and a +6.0% profit CAGR on FY26 profit of Rs 34.6k crore that rests on Rs 57,595
    crore of other income, while the last four quarters lost money): a net margin and a profit growth rate on a year whose profit is mostly other
    income (over half the profit before tax), or when the latest four reported quarters together are a loss, are not measures of the business.
    The reason is returned (the page shows "n/m (gain-driven)" with it); None when they stand. Indian pages only: a US filer's other income
    isn't stored the same way, and never a lender's."""
    if p.get("region") == "US" or latest is None:
        return None
    pl = p.get("pl")
    # Release 225 (HDFC Bank's net margin and profit growth read "n/m (gain-driven)"): a bank's, lender's or insurer's other income is its fees and
    # treasury income, part of its business, as the P/E's own rule already holds (stock_pages.pe_problem, deck177)
    from .company import is_lender
    if is_lender(p):
        return None
    oi, pbt = _row(pl, "Other Income"), _row(pl, "Profit before tax")
    o, b = (oi[latest] if latest < len(oi) else None), (pbt[latest] if latest < len(pbt) else None)
    if isinstance(o, (int, float)) and isinstance(b, (int, float)) and o > 0 and b > 0 and o > GAIN_SHARE * b:
        return "other income is over half the year's profit before tax"
    n = half_years.per(p)
    q4 = [v for v in _row(p.get("quarters"), "Net Profit") if isinstance(v, (int, float))][-(12 // n):]
    if len(q4) == 12 // n and sum(q4) < 0:
        return f"the {half_years.last_year(n)} together are a loss"
    return None


# rel225 (HDFC Bank's ROE read 14.3% and 13.6% on one page): one return on equity for every page, year and market. It is the profit that belongs
# to the company's own shareholders over the average of their equity at the year's end and the year before's (the year's own in the first year).
# The source's consolidated "Net Profit" holds the part of the subsidiaries' other owners, while its equity doesn't, so the two can't be divided.
OWNERS_ROW = "Profit to shareholders"
OWNERS_SLACK = 0.02           # a share count known less closely than this (a tiny profit or earnings per share, each rounded) gives no owners' profit


def owners_profit_row(con: dict | None, std: dict | None) -> list | None:
    """The shareholders' part of a consolidated page's net profit at each of its results columns: its earnings per share times the shares those
    were worked out on, which the standalone page tells (its own net profit over its own earnings per share: a company alone has no minority owners;
    both pages restate their EPS for the same bonuses and splits). None in a column where either page lacks a figure or the count is too rough;
    None altogether when no column's differs from the group's own profit by more than the figures' rounding. HDFC Bank, Mar 2026: 49.39 a share x 1,539 crore shares = 76,011 crore of the group's 79,219."""
    a, b = (con or {}).get("pl"), (std or {}).get("pl")
    if not a or not b:
        return None
    at = {str(c).strip(): i for i, c in enumerate(b.get("cols") or [])}
    eps, s_eps, s_np, net = _row(a, "EPS"), _row(b, "EPS"), _row(b, "Net Profit"), _row(a, "Net Profit")
    if a is b or not eps or not s_eps:
        return None
    crore = lambda v: (0.005 if abs(v) < 10 else 0.5) / abs(v)         # noqa: E731  (how far a stated profit can be from the real one: its rounding)
    out, apart = [], False
    for i, c in enumerate(a.get("cols") or []):
        j = at.get(str(c).strip())
        e = eps[i] if i < len(eps) else None
        se, sn = (s_eps[j] if j is not None and j < len(s_eps) else None), (s_np[j] if j is not None and j < len(s_np) else None)
        slack = 0.005 / abs(se) + crore(sn) if isinstance(e, (int, float)) and se and sn and sn / se > 0 else None
        if slack is None or slack > OWNERS_SLACK:
            out.append(None)
            continue
        own, whole = e * sn / se, net[i] if i < len(net) else None
        if whole and e and abs(own / whole - 1) <= slack + 0.005 / abs(e) + crore(whole):
            own = whole                 # no further apart than the roundings: the group has no other owners to speak of
        apart = apart or (whole is not None and own != whole)
        out.append(round(own, 1))
    return out if apart else None


def with_owners_profit(con: dict, std: dict | None) -> dict:
    """The consolidated page with its shareholders' profit as a row of its results table (OWNERS_ROW), when it can be worked out."""
    row = owners_profit_row(con, std)
    if row is None or _row(con.get("pl"), OWNERS_ROW):
        return con
    return {**con, "pl": {**con["pl"], "rows": {**(con["pl"].get("rows") or {}), OWNERS_ROW: row}}}


def minority_part(p: dict | None) -> float | None:
    """The share of the newest results column's net profit that belongs to the subsidiaries' other owners (0.04 = 4%), when it is 1% or more
    either way; None below that, or when it isn't known."""
    pl = (p or {}).get("pl")
    net, own = _row(pl, "Net Profit"), _row(pl, OWNERS_ROW)
    pairs = [(n, o) for n, o in zip(net, own) if n and o is not None]
    part = 1 - pairs[-1][1] / pairs[-1][0] if pairs else 0
    return part if abs(part) >= 0.01 else None


# what the one return on equity is, in a reader's words: every page that explains the figure says this (Release 236)
ROE_WORDS = ("The shareholders' part of the last financial year's net profit, as a share of their equity (the average of the year's start and end). "
             "It is the same figure on every page of the app.")


def return_on_equity(profit: float | None, worth: float | None, worth_before: float | None) -> float | None:
    """The one return on equity (%): `profit` (the shareholders') over the average of the two year-ends' equity, or the year's own when the year
    before's isn't held. None on nil or negative equity at either end."""
    base = [w for w in (worth, worth_before) if w is not None]
    if profit is None or worth is None or any(w <= 0 for w in base):
        return None
    return profit / (sum(base) / len(base)) * 100


def roe_by_year(p: dict | None) -> dict[str, float | None]:
    """{results year ("Mar 2026"): return on equity in %} of a page's own tables (return_on_equity), full years only; {} without the tables."""
    pl, bal = (p or {}).get("pl") or {}, (p or {}).get("balance") or {}
    cols = [str(c).strip() for c in pl.get("cols") or []]
    net, own = _row(pl, "Net Profit"), _row(pl, OWNERS_ROW)
    bcols = [str(c).strip() for c in bal.get("cols") or []]
    cap, res = _row(bal, "Equity Capital"), _row(bal, "Reserves")
    if cap and res:
        worth = {c: (cap[i] + res[i] if i < len(cap) and i < len(res) and cap[i] is not None and res[i] is not None else None) for i, c in enumerate(bcols)}
    else:                                       # a US filer's one line, the parent's equity
        eq = _row(bal, "Equity")
        worth = {c: (eq[i] if i < len(eq) else None) for i, c in enumerate(bcols)}
    out = {}
    for i, c in enumerate(cols):
        m = re.fullmatch(r"([A-Za-z]{3})[a-z]*\s+(\d{4})(\s+\d+m)?", c)
        if not m:
            continue
        key = f"{m.group(1)} {m.group(2)}"
        profit = next((v[i] for v in (own, net) if i < len(v) and v[i] is not None), None)
        ago = worth.get(f"{m.group(1)} {int(m.group(2)) - 1}")
        out[c] = None if m.group(3) else return_on_equity(profit, worth.get(key), ago)
    return out


MIN_PE = 1.0                   # a P/E under one means the EPS row and the price aren't in the same units (Coromandel Agro: 0.1)


def drop_impossible_margins(p: dict) -> dict:
    """An operating (or financing) margin above 100% is not a margin: costs written back (negative expenses) or a
    revenue row that isn't comparable (JIOFIN, Mar 2023). One on nil or negative revenue isn't one either. Left out of
    the annual and quarterly tables, so no page shows it. Changes `p` and returns it."""
    for name in ("quarters", "pl"):
        rows = (p.get(name) or {}).get("rows") or {}
        cols = (p.get(name) or {}).get("cols") or []
        sales = _find(rows, "sales", "revenue")
        for key in [k for k in rows if str(k).lower().startswith(("opm", "financing margin"))]:
            gone = [i for i, m in enumerate(rows[key]) if isinstance(m, (int, float)) and (m > 100 or (sales and i < len(rows[sales]) and isinstance(rows[sales][i], (int, float)) and rows[sales][i] <= 0))]
            rows[key] = [None if i in gone else m for i, m in enumerate(rows[key])]
            if name == "pl" and gone:
                # said on the page and recorded by the audit as a fact, not left as a silent blank (MS1-009)
                years = [str(cols[i]) for i in gone if i < len(cols) and str(cols[i]).upper() != "TTM"]
                if years:
                    p["margin_left_out"] = years
                    p.setdefault("margin_note", f"Operating margin isn't shown for {', '.join(years[-4:])}: operating profit came out above "
                                                "sales, or sales were nil or negative, so it isn't a margin.")
    return p


def real_margins(p: dict) -> dict:
    """rel225 (ABB's margin 15.0% in one table and 15.5% in the one above it, 2,045 of 13,203): the source gives an operating margin in whole percents,
    cut down; where the table holds the operating profit and the sales it is of, it is worked out from them to one decimal, so every page prints one
    figure. A row already in decimals, a column missing either figure, and a margin the two don't bear out (over a point apart) stay as given.
    Changes `p` and returns it."""
    for name in ("quarters", "pl"):
        rows = (p.get(name) or {}).get("rows") or {}
        key, sales, op = _find(rows, "opm"), _find(rows, "sales", "revenue"), _find(rows, "operating profit")
        if not key or not sales or not op or any(isinstance(v, float) and not v.is_integer() for v in rows[key]):
            continue
        at = lambda k, i: rows[k][i] if i < len(rows[k]) and isinstance(rows[k][i], (int, float)) else None          # noqa: E731
        out = []
        for i, m in enumerate(rows[key]):
            s, o = at(sales, i), at(op, i)
            w = round(o / s * 100, 1) if isinstance(m, (int, float)) and s and s > 0 and o is not None else None
            out.append(w if w is not None and abs(w - m) <= 1.05 else m)
        rows[key] = out
    return p


SHARES_DRIFT = 0.015           # the source's market value and its share capital disagree by more than this: use the capital
# ...unless the balance sheet's count is this much lower: then it is the shares outstanding net of those the company's
# employee trusts hold (treasury shares, which Ind AS takes out of share capital), not a count the source missed
TRUST_GAP = 0.05


def balance_ends_before(p: dict | None, day: str | None) -> bool:
    """Whether the latest balance sheet column ("Mar 2026") ends before the month of `day`: its share capital then predates a
    listing on that day, and the shares issued in the IPO aren't in it (DD-011)."""
    cols = ((p or {}).get("balance") or {}).get("cols") or []
    try:
        d = datetime.strptime(str(cols[-1]).strip(), "%b %Y").date()
    except (IndexError, ValueError):
        return False
    return bool(day) and d.isoformat()[:7] < str(day)[:7]


EPS_AGREE = 0.05              # a share count and net profit ÷ earnings per share this close are the same count


def eps_shares(p: dict) -> tuple[float, float] | None:
    """(the shares, in crore, the latest earnings per share were worked out on: net profit ÷ EPS in the annual table's last
    column that has both; how far off that count can be from the profit's rounding, as a share of it). None without them."""
    pl = p.get("pl") or {}
    eps, profit = _row(pl, "EPS"), _row(pl, "Net Profit")
    pairs = [(n, e) for n, e in zip(profit, eps) if n and e and n / e > 0]
    if not pairs:
        return None
    n, e = pairs[-1]
    return n / e, EPS_AGREE + (0.005 if abs(n) < 10 else 0.5) / abs(n)


# the version of the share-count rules a market value is worked out under, kept on each stored Indian page (stock_pages.cap_rule_due): 2 is
# LIVE14B-006's share capital standing when the newest quarter's EPS count agrees with it (TCS ₹8.61 lakh cr, not the source's ₹8.49)
CAP_RULE = 2
QUARTER_AGREE = 0.01          # the latest quarter's net profit ÷ its EPS and the share capital's count this close are one count (LIVE14B-006)


def quarter_shares(p: dict) -> float | None:
    """The shares, in crore, the newest quarter's earnings per share were worked out on: that quarter's net profit ÷ its EPS (a quarter
    with both). The count of the shares in issue during the latest quarter, after any buyback or issue in the year. None without them."""
    q = p.get("quarters") or {}
    eps, profit = _row(q, "EPS"), _row(q, "Net Profit")
    pairs = [(n, e) for n, e in zip(profit, eps) if n and e and n / e > 0 and abs(n) >= 10]
    return pairs[-1][0] / pairs[-1][1] if pairs else None


def market_cap(cap_cr: float | None, price: float | None, equity_cr: float | None, face: float | None, issued_since: bool = False,
               eps_count: tuple[float, float] | None = None, alt_count: tuple[float, float] | None = None,
               q_count: float | None = None) -> float | None:
    """Market value in crore: price times the shares in issue. The source's own figure is price times its share count at
    the moment it was read, which can lag (TCS, 8 Oct 2026: the screener said 370.3 crore shares, the company page
    361.7, from two reads). The share capital over the face value counts the shares from the balance sheet; when the
    two differ by more than SHARES_DRIFT, that count is used, so every page multiplies the price by the same number of
    shares. A balance-sheet count more than TRUST_GAP below the source's is net of the shares the company's own trusts
    hold, which are still in issue, so the source's count stands (R8V-005: M&M's 559 crore of ₹5 shares, 111.8 crore,
    against 124 crore in issue, cut its value from ₹3.42 to ₹3.08 lakh crore at the same close)."""
    if not price or price <= 0:
        return cap_cr
    shares = (equity_cr / face) if equity_cr and face and face > 0 else None
    if not shares or shares <= 0:
        return cap_cr
    if not cap_cr:
        return round(price * shares, 2)
    if issued_since:
        # LIVE2-025: the balance sheet predates the listing, so its share capital lacks the shares the issue added (JPL: 3%
        # short, so ₹12.67 lakh crore beside ₹13.05; TONBO ₹6,707 crore beside ₹6,986): the source's count is the shares in issue now
        return cap_cr
    source = cap_cr / price
    for cnt in (eps_count, alt_count):
        if cnt and abs(source / cnt[0] - 1) <= cnt[1] and abs(shares / cnt[0] - 1) > cnt[1]:
            # the source's count is the one its earnings per share were worked out on, and the share capital's isn't: that capital
            # holds more than the equity shares in issue (audit, 1 Nov: BSE:531572's 4.26 cr of capital is 42.6 lakh ₹10 shares, its
            # profit ÷ EPS 26.9 lakh, as the source counts; the value came out 31.1 cr against 19.6 and the P/E check failed). The
            # standalone accounts' count (`alt_count`) settles it for a consolidated page, whose profit includes the minority's share
            # while its EPS is the parent's (lane dat57: JSW Steel's ₹305 cr of capital at ₹1 against 244.5 cr shares in issue,
            # standalone profit ₹6,522 cr ÷ EPS 26.67 = 244.5 cr; its value showed ₹4.11 lakh cr against ₹3.30 lakh cr)
            return cap_cr
    if q_count and abs(shares / q_count - 1) <= QUARTER_AGREE and abs(source / q_count - 1) > QUARTER_AGREE:
        # LIVE14B-006: the share capital's count is the one the newest quarter's EPS was worked out on, and the source's isn't: the source's
        # count lags or leads by less than SHARES_DRIFT, which let it stand (TCS, 18 Nov: 356.7 crore shares in the source's ₹8.49 lakh cr,
        # 362 in the capital and 13,934 ÷ 38.37 = 363 in the Sep 2026 quarter; 2,379.50 × 361.8 = ₹8.61 lakh cr)
        return round(price * shares, 2)
    if abs(source / shares - 1) > SHARES_DRIFT and shares >= source * (1 - TRUST_GAP):
        return round(price * shares, 2)
    return cap_cr


def summary(p: dict, listed_on: str | None = None) -> dict:
    """The handful of numbers the research page and the AI need. `listed_on`: the day a share listed within the year, when it
    did: a balance sheet from before it doesn't count the shares the issue added (market_cap)."""
    r = p.get("ratios", {})
    pl, bal = p.get("pl"), p.get("balance")
    sales = [v for v in _row(pl, "Sales", "Revenue") if v is not None]
    profit = [v for v in _row(pl, "Net Profit") if v is not None]
    opm_all = _row(pl, "OPM", "Financing Margin")
    equity = [v for v in _row(bal, "Equity Capital") if v is not None]
    price = num(r.get("Current Price"))
    book = num(r.get("Book Value"))
    hl = r.get("High / Low", "")
    hi_lo = [num(x) for x in hl.split("/")] if "/" in hl else [None, None]
    # "Latest YoY" is the latest reported year against the year before: full years only, never the trailing twelve
    # months (which overlap the last year by nine months) against the last year
    # (nor a first, part-year report: "Mar 2025 3m" against a full year isn't a year's growth, R10C-004)
    years = [str(c).strip().upper() != "TTM" and not re.search(r"\s\d+m$", str(c).strip()) for c in (pl or {}).get("cols") or []]
    sales_all, profit_all = _row(pl, "Sales", "Revenue"), _row(pl, "Net Profit")
    n_cols = max(len(years), len(sales_all), len(profit_all))
    year_at = [i for i in range(n_cols) if (years[i] if i < len(years) else True)]      # the full years' columns, in order
    cell = lambda vals, i: vals[i] if i is not None and 0 <= i < len(vals) else None     # noqa: E731
    latest, before = (year_at[-1] if year_at else None), (year_at[-2] if len(year_at) > 1 else None)
    if before is not None and not year_ends.apart(cell((pl or {}).get("cols") or [], before), cell((pl or {}).get("cols") or [], latest)):
        before = None                       # Release 264: the full year before is two years back, or one of another length lies between (a moved year end)
    s_now, s_prev, p_now, p_prev = cell(sales_all, latest), cell(sales_all, before), cell(profit_all, latest), cell(profit_all, before)
    # the last reported year's, as its definition says and as the year table beside it shows (TCS FY26: 49,454 of
    # 2,67,021 = 18.5%; the trailing twelve months' 18.1% sat next to the FY26 figures). Both from that year's own column:
    # a blank profit there is a blank margin, never the profit of an earlier year over this year's revenue (R10V-001:
    # Deutsche Bank's 20.1% was 2023's profit over 2025's revenue)
    net_margin = (p_now / s_now * 100) if p_now is not None and s_now and s_now > 0 else None
    gain_why = gain_driven_profit(p, latest)
    if gain_why:
        net_margin = None
    face = num(r.get("Face Value"))
    # debt to equity: the balance sheet's latest column for both, never the debt of one year over the equity of another
    last = lambda label: (lambda row: row[-1] if row and row[-1] is not None else None)(_row(bal, label))      # noqa: E731
    borrow_now, reserves_now, capital_now, whole_now = last("Borrowings"), last("Reserves"), last("Equity Capital"), last("Equity")
    if _row(bal, "Reserves"):             # Indian pages: reserves and share capital together (none for the newest year: no net worth)
        net_worth = (reserves_now + (capital_now or 0)) if reserves_now is not None else None
    else:
        net_worth = whole_now             # US filings: one shareholders' equity row
    # the newest figures against a year earlier: the latest reported quarter against the same quarter a year before, by
    # its period, when quarterly results exist; else the latest full year against the one before (R38-002: TCS showed
    # FY26's +4.6% as "Latest YoY" beside a Sep 2026 quarter at +11.2%)
    grow = lambda now, prev: ((now / prev - 1) * 100) if now is not None and prev is not None and prev > 0 else None    # noqa: E731
    qt = p.get("quarters") or {}
    qcols = [str(c).strip() for c in qt.get("cols") or []]
    qs, qp = _row(qt, "Sales", "Revenue"), _row(qt, "Net Profit")
    m_now = re.fullmatch(r"([A-Za-z]{3})\s+(\d{4})", qcols[-1]) if qcols else None
    ago = f"{m_now.group(1)} {int(m_now.group(2)) - 1}" if m_now else None
    j, i = (qcols.index(ago) if ago in qcols else None), len(qcols) - 1
    q_sales = data_rules.sales_change(cell(qs, i), cell(qs, j)) if j is not None else None
    q_profit = grow(cell(qp, i), cell(qp, j)) if j is not None else None
    cols = (pl or {}).get("cols") or []
    year_name = lambda k: str(cols[k]).strip() if k is not None and k < len(cols) else None       # noqa: E731
    if q_sales is not None or q_profit is not None:
        latest_yoy = {"sales": q_sales, "profit": q_profit, "basis": "half" if half_years.per(p) == 6 else "quarter", "of": f"{qcols[-1]} vs {ago}",
                      # deck162: the two quarters' revenue, so a change from a near-zero base is said with its base, never ranked as a move
                      "sales_now": cell(qs, i), "sales_base": cell(qs, j) if j is not None else None}
    else:
        y_now, y_prev = year_name(latest), year_name(before)
        latest_yoy = {"sales": data_rules.sales_change(s_now, s_prev), "profit": grow(p_now, p_prev), "basis": "year",
                      "of": f"Year to {y_now} vs year to {y_prev}" if y_now and y_prev else None}
    cap = market_cap(num(r.get("Market Cap")), price, equity[-1] if equity else None, face, balance_ends_before(p, listed_on),
                     eps_shares(p), tuple(p["std_eps_count"]) if p.get("std_eps_count") else None, quarter_shares(p))
    pe, pe_why = checked_pe(p, price, cap)
    if pe is not None and (g := gain_driven_why(p, book)):
        pe, pe_why = None, g
    src_cap = num(r.get("Market Cap"))
    if pe is not None and pe_basis(p) is None and src_cap and cap and price and equity and face and abs(cap / src_cap - 1) > SHARES_DRIFT:
        # no earnings per share filed to say which count of shares is right, and the share capital's differs from the source's: the
        # source's P/E is on its count, the market value here on the capital's, so the two can't stand side by side (SECMEM 6, every
        # such company: BSE:524548's 23.4 beside 35.4 cr, which is 29.7 times its profit)
        pe, pe_why = None, (f"The shares in issue aren't settled: the share capital gives {equity[-1] / face * 100:,.1f} lakh, the exchange's "
                            f"value counts {src_cap / price * 100:,.1f} lakh, and no earnings per share are filed to tell which is right")
    roe = roe_by_year(p).get(year_name(latest) or "")
    return {
        "latest_yoy": latest_yoy,
        # the periods the ratios are of, so each says it (DD-015: P/E on the last 12 months beside margins of the last year)
        "fy": year_name(latest), "pe_basis": pe_basis(p),
        "book_as_of": (str(bal["cols"][-1]).strip() or None) if (bal or {}).get("cols") else None,
        "market_cap_cr": cap, "price": price,
        "high52": hi_lo[0], "low52": hi_lo[1] if len(hi_lo) > 1 else None,
        "pe": pe, "pe_eps": pe_eps(p, pe, price), "pe_why": pe_why, "book_value": book, "pb": (price / book) if price and book and book > 0 else None,
        "div_yield": num(r.get("Dividend Yield")), "roce": num(r.get("ROCE")), "roe": round(roe, 1) if roe is not None else None if net_worth is not None and net_worth <= 0 else num(r.get("ROE")),
        "face_value": num(r.get("Face Value")),
        "net_margin": net_margin, "gain_why": gain_why, "opm": cell(opm_all, latest),
        "sales_yoy": data_rules.sales_change(s_now, s_prev),
        # a change from a loss isn't a growth rate: none then
        "profit_yoy": ((p_now / p_prev - 1) * 100) if p_now is not None and p_prev is not None and p_prev > 0 and not gain_why else None,
        "debt_cr": borrow_now,
        # the balance sheet column the debt is from (a half-year column can be newer than the last annual one)
        "debt_as_of": (str(bal["cols"][-1]).strip() or None) if borrow_now is not None and (bal or {}).get("cols") else None,
        # no ratio on a negative net worth (-2.0 would read as the least leveraged)
        "debt_equity": (borrow_now / net_worth) if borrow_now is not None and net_worth and net_worth > 0 else None,
        "net_worth_negative": net_worth is not None and net_worth < 0 or (book is not None and book < 0),
        "sales_cr": sales[-1] if sales else None, "profit_cr": profit[-1] if profit else None,
    }


def _last_year(p: dict | None):
    """The latest full year a page's results table gives ("Mar 2026" -> (2026, 3)), None without one."""
    for c in reversed((p or {}).get("pl", {}).get("cols") or []):
        try:
            d = datetime.strptime(str(c).strip(), "%b %Y")
        except ValueError:
            continue
        return (d.year, d.month)
    return None


GROUP_ALONE = 0.95        # the company alone making this share of its group's sales (and near its profit) speaks for the group


def _gapped_group(con: dict | None, std: dict | None) -> str:
    """R217: why the standalone accounts tell the company's story where the consolidated ones do not: "" when they should not. The group's yearly
    table skips years (ABB India's holds Dec 2011, Dec 2012, Dec 2024 and Dec 2025: its Excel model, cash flows and ten-year growth were blank or
    wrong) while the company alone has a whole run of them, to the same year end, and makes nearly all the group's sales and profit."""
    def years(p):
        return [int(m.group(0)) for c in ((p or {}).get("pl") or {}).get("cols") or [] if str(c).upper() != "TTM"
                and (m := re.search(r"(?:19|20)\d{2}", str(c)))]

    def last(p, *names):
        pl = p["pl"]
        i = max((k for k, c in enumerate(pl["cols"]) if str(c).upper() != "TTM"), default=None)
        for n in names:
            row = next((v for lab, v in (pl.get("rows") or {}).items() if str(lab).strip().lower().startswith(n)), None)
            if row and i is not None and i < len(row) and isinstance(row[i], (int, float)):
                return float(row[i])
        return None
    a, b = years(con), years(std)
    gaps = [y for x, y in zip(a, a[1:]) if y - x > 1]
    if not a or not b or not gaps or a[-1] != b[-1] or len(b) < len(a) + 3 or any(y - x > 1 for x, y in zip(b[-5:], b[-4:])):
        return ""
    cs, ss = last(con, "sales", "revenue"), last(std, "sales", "revenue")
    cp, sp = last(con, "net profit"), last(std, "net profit")
    if not cs or not ss or not GROUP_ALONE <= ss / cs <= 1.02 or cp is None or sp is None or abs(sp - cp) > 0.1 * abs(cp):
        return ""
    held = [str(c) for c in con["pl"]["cols"] if str(c).upper() != "TTM"]
    return f"Standalone results: the group's accounts skip years (only {', '.join(held[-4:])}), and the company alone makes {ss / cs * 100:.0f}% of the group's sales."


def _pick(pages: dict) -> dict:
    """Consolidated numbers where filed, else standalone. A page counts only with a year in its results table, and consolidated
    accounts that stop before the standalone ones' latest year (the subsidiaries sold or merged) give way to the standalone
    ones, with a note saying so (lane dat57: Kovai Medical Center's consolidated table stops at Mar 2018, Jyothy Labs' at Mar
    2025 and RailTel's at Mar 2023, each with a standalone Mar 2026; Indraprastha Medical's consolidated page has no table at
    all; the stale or empty consolidated page was picked, and the R56 decks listed all four as having no figures)."""
    con, std = pages.get("consolidated"), pages.get("standalone")
    con_end, std_end = _last_year(con), _last_year(std)
    if con_end and std_end and std_end > con_end:
        stop = next(str(c) for c in reversed(con["pl"]["cols"]) if str(c).upper() != "TTM")
        return {**std, "basis": "standalone", "basis_note": f"Standalone results: the consolidated accounts stop at {stop}."}
    if (why := _gapped_group(con, std)):
        return {**std, "basis": "standalone", "basis_note": why}
    if con and con_end:
        if std_end and eps_shares(std):
            # the standalone accounts' share count (their profit has no minority's share in it), to check the share capital by
            con = {**con, "std_eps_count": list(eps_shares(std))}
        con = with_owners_profit(con, std)
        # the company's own figures are the group's, however few years its consolidated accounts cover: a short consolidated history
        # once put the standalone part in its place (lane dat57: Insolation Energy showed ₹98 cr of revenue against ₹2,146 cr
        # consolidated, Leela Palaces ₹437 cr against ₹1,527 cr), while every figure is defined "consolidated where filed"
        return {**con, "basis": "consolidated"}
    if std and std_end:
        return {**std, "basis": "standalone"}
    return {**(con or std), "basis": "consolidated" if con else "standalone"}


def has_capex(p: dict) -> bool:
    """Whether a company's read holds the purchases of fixed assets it files."""
    return any(str(k).lower().startswith("capex") for k in ((p.get("cashflow") or {}).get("rows") or {}))


def told(p: dict) -> dict:
    """A company's tables, just read or kept from an earlier read, under the rules every page shows them by, with what the page says of them (Release 264, 265)."""
    p = data_rules.one_basis(year_ends.with_short_years(p))
    said, apart = " ".join(x for x in (data_rules.below_nil_note(p), data_rules.excise_note(p)) if x), p.pop("basis_gone", "") or data_rules.quarters_apart_note(p)
    ruled = lambda x: data_rules.drop_growth_below_nil(drop_impossible_margins(real_margins(fix_lender_margins(x))))          # noqa: E731
    whole = p.pop("whole", None)
    if whole:          # (the periods on another basis, for the statements' own tables: under the same rules, in tables of their own)
        kept = ruled({**p, **{k: {**t, "rows": {n: list(v) for n, v in t["rows"].items()}} for k, t in whole.items()}})
        whole = {k: kept[k] for k in whole}
    return {**ruled(p), **({"whole": whole} if whole else {}), **({"sales_note": said} if said else {}),
            **({"restated_note": apart} if apart else {})}


_pair = ThreadPoolExecutor(max_workers=8, thread_name_prefix="screener-pages")


class Screener(Source):
    name = "Screener.in"
    STALE_FOR = 0          # a page it sent can be judged a block page after the fact (_page drops it): no fallback copy

    def __init__(self, transport: httpx.BaseTransport | None = None):
        super().__init__("https://www.screener.in", per_minute=20, burst=6, transport=transport,
                         headers={"User-Agent": BROWSER_UA, "Accept": "text/html,application/xhtml+xml"})
        # the last company read that came whole, per symbol: what someone's page shows while the source is busy (rel1, CX1
        # problem 3: a Pro user's TCS deep dive answered "the fundamentals source is busy"). Read time stays the read's own
        # (`fetched_at`), so the page's "Reported numbers as of" is honest; bounded, and never handed to a background job
        self.kept = TTLCache(max_items=150, max_bytes=12 * 1024 * 1024)
        self._behind: set[str] = set()           # the companies being read again behind a page (Release 266)
        self._turned: dict[str, float] = {}      # those the source turned away behind one, and when

    def _page(self, path: str) -> dict | None:
        html = self.fetch(path, ttl=6 * 3600, kind="text")
        if "top-ratios" not in html:
            if "<h1" not in html:          # not a company page at all: a block or check page, not "no such company"
                self.cache.set((path, (), "text"), None, 0)
                self._failed(True)
                raise SourceError(self.name, f"{self.name} sent a page that isn't a company page (it may be blocking us).", busy=True)
            return None
        # parsing is most of a company page's time: kept while the same cached page is served, and a fresh copy
        # handed out each time so no caller can change another's numbers
        # (mem257: kept packed, a new copy each time it is read; the same cached page is the one stored at the same moment, with the same text)
        page = (self.cache.stored_at((path, (), "text")), hash(html))
        seen = self.cache.get(("parsed", path))
        if seen and seen[0] == page:
            p = seen[1]
        else:
            p = parse(html)
            p["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="minutes")    # for the pages' "as of" line
            self.cache.set(("parsed", path), Packed.value((page, p)), 6 * 3600)
        if not p["ratios"]:
            return None
        return {**told(p), "url": f"https://www.screener.in{path}"}

    def _schedule(self, p: dict, parent: str, section: str, line: str) -> dict | None:
        """One line of the site's breakdown of a statement line ({column: value}), as its page shows when the line is
        opened: cash inside Other Assets, fixed assets bought inside Cash from Investing Activity. None when it can't
        be read (busy: asked again next time); never counts as an outage."""
        key = ("schedule", p["company_id"], p.get("basis"), parent, line)
        got = self.cache.get(key)
        if got is None:
            if not self.limit.take(max_wait=rate_wait()):
                return None
            got = {}
            try:
                r = self.http.get(f"/api/company/{p['company_id']}/schedules/",
                                  params={"parent": parent, "section": section,
                                          "consolidated": "true" if p.get("basis") == "consolidated" else ""})
                data = r.json() if r.status_code == 200 else {}
                row = next((v for k, v in (data.items() if isinstance(data, dict) else ())
                            if isinstance(v, dict) and re.match(line, k, re.I)), None)
                got = {str(k).strip(): num(str(v)) for k, v in (row or {}).items()}
                if got:                                    # the years any line of the breakdown gives a figure for
                    got["covers"] = sorted({str(c).strip() for v in data.values() if isinstance(v, dict) for c, x in v.items() if num(str(x)) is not None})
            except (httpx.HTTPError, ValueError):
                got = {}
            self.cache.set(key, got, 6 * 3600 if got else 1800)
        return got

    def _with_line(self, p: dict, table: str, name: str, parent: str, section: str, line: str) -> dict:
        """`p` with the breakdown line added to one of its tables as `name`, when the table doesn't have it yet."""
        t = p.get(table) or {}
        cols, rows = t.get("cols") or [], t.get("rows") or {}
        if not p.get("company_id") or not cols or any(k.lower().startswith(name.lower().split()[0]) for k in rows):
            return p
        got = self._schedule(p, parent, section, line) or {}
        vals = [got.get(str(c).strip()) for c in cols]
        if not any(v is not None for v in vals):
            return p
        gone = [str(c).strip() for c in cols if str(c).strip() not in (got.get("covers") or [])]
        return {**p, table: {**t, "rows": {**rows, name: vals}, **({"capex_uncovered": gone} if name == "Capex" and gone else {})}}

    def _kept_line(self, p: dict, table: str, name: str, parent: str, section: str, line: str, absent_for: int = 6 * 3600) -> dict:
        """_with_line, read once for each read of the company's fundamentals (THEME-1): the answer, or its absence, is kept against the page's own
        read time (`fetched_at`) for as long as the page is kept, so a second page build, or any other caller, from the same read of the fundamentals
        asks the site nothing, and a busy or empty answer isn't asked again until the fundamentals themselves are read again (`absent_for`)."""
        key = ("line-read", table, name, p.get("company_id"), p.get("basis"), p.get("fetched_at"))
        dated = bool(p.get("company_id") and p.get("fetched_at"))
        hit = self.cache.get(key) if dated else None
        if hit is not None:
            t = p.get(table) or {}
            return {**p, table: {**t, **hit["with"], "rows": {**(t.get("rows") or {}), name: hit["row"]}}} if hit.get("row") else p
        out = self._with_line(p, table, name, parent, section, line)
        if dated:
            t = out.get(table) or {}
            got = {"row": t["rows"][name], "with": {k: t[k] for k in ("capex_uncovered",) if k in t}} if out is not p else {"row": None}
            self.cache.set(key, got, 6 * 3600 if got["row"] else absent_for)
        return out

    def with_cash(self, p: dict) -> dict:
        """`p` with a "Cash Equivalents" row in its balance sheet, from the site's breakdown of Other Assets (the
        page itself folds cash into that line). Unchanged when the breakdown can't be read."""
        return self._kept_line(p, "balance", "Cash Equivalents", "Other Assets", "balance-sheet", r"cash")

    def with_capex(self, p: dict) -> dict:
        """`p` with a "Capex" row in its cash flow statement: the fixed assets it bought each year, from the site's
        breakdown of Cash from Investing Activity (the page shows only the total). Unchanged when it can't be read. The years the breakdown gives no
        line for at all are named in the table's `capex_uncovered` (Data Patterns' stops at Mar 2018): nothing is known of them, a nil least of all."""
        return self._kept_line(p, "cashflow", "Capex", "Cash from Investing Activity", "cash-flow", r"fixed assets purchased", absent_for=900)

    def with_lines(self, p: dict) -> dict:
        """Release 236: the one way an Indian company's page is completed before its figures are worked out (deepdive.numbers): its cash and the
        fixed assets it bought, each from the site's breakdown. `capex_unread`: no purchase line came (the source busy, or it gives none)."""
        lender = bool(p.get("bank")) or any(str(k).lower().startswith("financing") for k in ((p.get("pl") or {}).get("rows") or {}))
        for add in (self.with_cash,) if lender else (self.with_cash, self.with_capex):
            try:
                p = add(p)
            except Exception as e:
                print("screener:", add.__name__, type(e).__name__, str(e)[:100])
        return p if lender or has_capex(p) else {**p, "capex_unread": True}

    def _both(self, base: str) -> list[tuple]:
        """[(kind, the page or the SourceError it raised)] for the consolidated and the standalone page, read at once."""
        wait = rate_wait()
        def one(path):
            try:
                return self._page(path)
            except SourceError as e:
                return e
        paths = (("consolidated", base + "consolidated/"), ("standalone", base))
        futures = [(kind, _pair.submit(with_rate_wait(wait, lambda p=path: one(p)))) for kind, path in paths]
        return [(kind, f.result()) for kind, f in futures]

    RENAMED = {"TATAMOTORS": "TMPV"}   # known symbol changes only: a fuzzy site search can land on another company

    KEEP_FOR = 3 * 86400

    def company(self, symbol: str) -> dict:
        """The company's figures. Busy under a person's request: the last read of the company that came whole, marked
        `kept_busy`, when there is one; a background job is told the source is busy and asks again later."""
        sym = re.sub(r"[^A-Z0-9&\-]", "", symbol.upper())
        asked = not in_job()
        if asked and sym and not self._at_hand(sym):           # Release 266: the last read at once, the source read again behind it
            old = self.kept.get(sym) or last_pages.get(sym)
            if old is not None:
                down = time.time() < max(self._down_until, self._turned.get(sym, 0.0) + 120)          # the site turned us away a moment ago: said so, as before
                self._read_behind(sym)
                return {**old, "kept_busy": True} if down else old
        return self._read(symbol, sym, asked)

    def _at_hand(self, sym: str) -> bool:
        """Whether the company's page is in the cache (then it costs nothing to read), or the site is known to have none."""
        at = f"/company/{sym}/"
        return any(self.cache.get(("parsed", p)) is not None and self.cache.get((p, (), "text")) is not None for p in (at, at + "consolidated/")) \
            or self.cache.get(("missing", sym)) is not None

    def _read_behind(self, sym: str) -> None:
        import threading
        if sym in self._behind:
            return
        self._behind.add(sym)

        def run():
            try:
                with_rate_wait(JOB_WAIT, lambda: self._read(sym, sym, True))()
            except Exception as e:                       # the last read stays; the next opening asks again
                if getattr(e, "busy", False):
                    if len(self._turned) > 500:
                        self._turned.clear()
                    self._turned[sym] = time.time()
                print("company page not read again:", sym, type(e).__name__, str(e)[:100])
            finally:
                self._behind.discard(sym)
        threading.Thread(target=run, daemon=True, name="company-page-behind").start()

    def _read(self, symbol: str, sym: str, keep: bool) -> dict:
        """The read itself; `keep`: a whole one is put in the shared store too (a person's, never a job's that walks every company)."""
        try:
            got = self._company(symbol)
        except SourceError as e:
            old = self.kept.get(sym) if e.busy and not in_job() else None
            if old is None:
                raise
            return {**old, "kept_busy": True}
        old = self.kept.get(sym)
        if (got.get("pl") or {}).get("cols") and (old is None or old.get("fetched_at") != got.get("fetched_at")):
            self.kept.set(sym, Packed.value(got), self.KEEP_FOR)
            if keep:
                last_pages.put(sym, got)
        return got

    def _company(self, symbol: str) -> dict:
        sym = re.sub(r"[^A-Z0-9&\-]", "", symbol.upper())
        if not sym:
            raise SourceError(self.name, "That isn't a company symbol.")
        missing = self.cache.get(("missing", sym))
        if missing:                              # asked recently and the site has no such company
            raise SourceError(self.name, missing)
        last, reloaded = None, False
        base = f"/company/{sym}/"
        for attempt in (0, 1):
            pages = {}
            # consolidated first; companies without subsidiaries only have standalone numbers. Both read at once (R29A-001:
            # one after the other, a company page waited for two reads and two parses in a row)
            con_busy = None
            for kind, got in self._both(base):
                if isinstance(got, SourceError):
                    last = got
                    if kind == "consolidated" and getattr(got, "busy", False):
                        con_busy = got
                    continue
                if got:
                    pages[kind] = got
            if con_busy and set(pages) == {"standalone"}:
                # the consolidated page didn't come (busy, blocked, rate limited) while the standalone one did: the standalone
                # numbers are never passed off as the company's own, they are a part of a group that files consolidated results
                # (lane dat57: the R56 Airlines deck showed The Indian Hotels Company's standalone ₹5,380 cr and Automotive Tata
                # Motors Passenger Vehicles' standalone ₹57,859 cr, a 151% net margin, against consolidated ₹9,689 cr and
                # ₹3.36 lakh cr). Busy: asked again later, the stored page kept meanwhile
                raise con_busy
            if pages:
                got = old_quarters.tables(figure_scale.tables_checked(_pick(pages)))
                if (got.get("pl") or {}).get("cols") or reloaded or self.cache.get(("reloaded", sym)):
                    return got
                # a company page that came without its results tables (a partial page under load) isn't kept for hours:
                # asked once more, fresh. A company with no results yet gets the same answer twice.
                reloaded = True
                self.cache.set(("reloaded", sym), True, 3600)      # a company without results yet: not asked twice each time
                for kind, path in (("consolidated", base + "consolidated/"), ("standalone", base)):
                    self.cache.set((path, (), "text"), None, 0)
                    self.cache.set(("parsed", path), None, 0)
                pages = {}
                for kind, path in (("consolidated", base + "consolidated/"), ("standalone", base)):
                    try:
                        p = self._page(path)
                    except SourceError as e:
                        if kind == "consolidated" and e.busy:
                            raise
                        continue
                    if p:
                        pages[kind] = p
                return _pick(pages) if pages else got
            new = self.RENAMED.get(sym) if attempt == 0 else None
            if not new:
                break
            base = f"/company/{new}/"
        err = last or SourceError(self.name, f"Screener.in has no page for {sym}.")
        if not getattr(err, "busy", False):
            self.cache.set(("missing", sym), str(err), 6 * 3600)
        raise err
