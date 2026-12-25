"""Everything a fund house's monthly portfolio file gives about a scheme (Release 241, the owner: "pull out everything from that ... the shares
etc., whatever they have"), beside the listed Indian shares mf_portfolio.py has always read: every other line of the sheet in its instrument
group (REITs and InvITs, unlisted and foreign shares, futures and options, bonds, government securities, money market paper, gold and silver,
fund units, cash), and what is printed under it (turnover, maturity, duration, yield, derivative exposure, each plan's NAV, dividends).

The rules are the same for every house (the SEBI format's own words and the ISIN's own structure, never a house's name or a line's number):
- A line's group is what its ISIN says it is: INE + issuer + 01 is a share, 07 and 08 a debenture or bond, 14 commercial paper, 16 a
  certificate of deposit (their first digit becomes a letter once an issuer has run through its numbers: A7, D6), 15 securitised debt, 23 an
  InvIT, 25 a REIT; INF a fund's units; IN0 the central government (its bills carry X, Y or Z), IN1 to IN4 a state; any other country's code a
  foreign security. A line with no ISIN (a future, TREPS, gold, net receivables) goes by its own words, then by the heading over it.
- The lines are held to the sheet's own totals. The whole must come to its grand total (with or without the futures and options, as a house
  counts them), or a block of lines to the total printed under it, by market value; and in each group market value over % must give the scheme's
  net assets (mf_portfolio.NA_TOLERANCE). A group that fails is named with why and shows no figure: never guessed, never scaled to fit.
- A yield is a fraction at some houses (0.0769) and a percentage at others (7.69): the sheet's middle yield says which. A maturity is the file's
  own column, else a full date in the line's name.
- A fact under the table is taken only when its value stands right beside its words; a sentence that defines the term is not a value.

The listed shares themselves stay mf_portfolio's: nothing here changes a figure of theirs."""
from __future__ import annotations

import re
import statistics
from datetime import date, timedelta

VERSION = 1                       # a stored month read by an older rule is read again
MAX_LINES = 1200                  # of one scheme, beside its listed shares (an S&P 500 index fund holds 500, an arbitrage fund 400 futures)
MAX_POSITIONS = 500
NA_MIN_PCT = 0.5
NA_TOLERANCE = 0.03
CASH_ROUNDING = 0.5               # % of the fund

GROUPS = [("equity", "Listed Indian shares"), ("unlisted", "Unlisted Indian shares"), ("other_equity", "Preference and partly paid shares, rights and warrants"),
          ("foreign", "Shares listed abroad"), ("trust", "REITs and InvITs"), ("units", "Mutual fund and ETF units"), ("bond", "Bonds and debentures"),
          ("govt", "Government securities"), ("money", "Money market and overnight lending"), ("metal", "Gold, silver and other commodities"),
          ("deriv", "Futures and options"), ("cash", "Cash and net receivables"), ("other", "Other lines in the file")]
LABEL = dict(GROUPS)

ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
_NIL = re.compile(r"^\s*(?:nil|n\.?a\.?|-+|–)?\s*$", re.I)
_ZERO_MARK = re.compile(r"^\s*[*$#^~@<]+\s*$")
_TOTAL = re.compile(r"^\W*(?:sub[\s-]*total|total|grand total|portfolio total)\b|\btotal\W*$", re.I)
_GRAND = re.compile(r"^\W*(?:grand total|(?:total )?net assets)\b", re.I)
_OPTION = re.compile(r"\boptions?\b|\bcall\b|\bput\b|\b(?:ce|pe)\b", re.I)
_FUND = re.compile(r"\b(?:etfs?|funds?|ucits|sicav|exchange traded)\b", re.I)
_DATE_NAMED = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](20\d{2})\b")
_DATE_RUN = re.compile(r"\b(\d{2})(\d{2})(20\d{2})\b")
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# what a heading, or a line with no ISIN, is about; the first that matches
_WORDS = [
    ("money", re.compile(r"\btreps?\b|\btrp_|repo\b|tri-?party", re.I)),
    ("deriv", re.compile(r"\bfutures?\b|\boptions?\b|\bderivatives?\b|\bswaps?\b|\bfut\b|\bcall\b|\bput\b|\birs\b|\bpay fixed\b|\breceive fixed\b", re.I)),
    ("money", re.compile(r"certificates? of deposit|commercial papers?|treasury bills?|\bt-? ?bills?\b|cash management bill|money market|bills? re-?discount", re.I)),
    ("trust", re.compile(r"\breits?\b|\binvits?\b|real estate investment|infrastructure investment", re.I)),
    ("cash", re.compile(r"\bcash\b|receivables?\b|payables?\b|current (?:assets?|liabilit)|\bmargin\b|(?:fixed|term|bank) deposits?\b", re.I)),
    ("units", re.compile(r"mutual fund|exchange traded fund|\betfs?\b|fund units|\baif\b|alternative investment", re.I)),
    ("metal", re.compile(r"commodit|\bgold\b|\bsilver\b|\bcopper\b|precious metal", re.I)),
    ("foreign", re.compile(r"\bforeign\b|\boverseas\b|\binternational\b", re.I)),
    ("govt", re.compile(r"government|\bsovereign\b|\bsdls?\b|state development|\bg-?secs?\b|\bstrips\b|\bgoi\b", re.I)),
    ("bond", re.compile(r"\bbonds?\b|debentures?|\bncds?\b|\bdebt\b|securiti[sz]ed|floating rate|pass through|zero coupon", re.I)),
    ("other_equity", re.compile(r"\bpreference\b|\bwarrants?\b|\brights\b|partly paid", re.I)),
    ("equity", re.compile(r"\bequity\b", re.I)),
]


def _float(s) -> float | None:
    from .mf_portfolio import _float as f
    return f(s)


def is_isin(s: str) -> bool:
    """A real ISIN: its shape, and its last digit by the standard's own sum (a house's code for a swap has the shape alone)."""
    if not ISIN.match(s or ""):
        return False
    digits = "".join(str(int(c, 36)) for c in s[:-1])
    total = sum(sum(divmod(int(d) * (2 if i % 2 == 0 else 1), 10)) for i, d in enumerate(reversed(digits)))
    return (10 - total % 10) % 10 == int(s[-1])


def _txt(v) -> str:
    return " ".join(str(v or "").replace("_x000D_", " ").split())


def words_group(text: str) -> str | None:
    return next((g for g, rx in _WORDS if rx.search(text or "")), None)


def group_of(isin: str, name: str, qty: float | None, heading: str | None, unlisted: bool = False, note: str = "") -> str:
    """A line's instrument group: by its ISIN's own structure, else by its words, else by the heading over it. `note` is its industry or
    rating cell ("Index Futures")."""
    if is_isin(isin):
        if isin.startswith("INF"):
            return "units"
        if isin.startswith("INE"):
            a, b = isin[7], isin[8]
            if a + b == "01":
                return "deriv" if (qty is not None and qty < 0) or heading == "deriv" else "unlisted" if unlisted else "equity"
            if a + b in ("23", "25"):
                return "trust"
            if a + b in ("02", "03", "04", "13", "20"):
                return "other_equity"
            if a + b in ("14", "16") or a.isalpha() and b in "46":
                return "money"
            if a + b in ("07", "08", "09", "10", "11", "12", "15") or a.isalpha() and b in "78":
                return "bond"
            return heading or "other"
        if isin.startswith("IN9"):
            return "other_equity"                      # partly paid shares carry an ISIN of their own
        if isin.startswith("IN"):
            bill = re.search(r"\bt-? ?bills?\b|treasury bill|cash management", name, re.I) or isin.startswith("IN00") and isin[8] in "XYZ"
            return "money" if bill else "govt"
        return "units" if _FUND.search(name) else "foreign"
    own = words_group(name)
    if heading == "deriv" or own == "deriv" or note and words_group(note) == "deriv":
        return "deriv"
    if qty is not None and qty < 0 and "metal" in (own, heading):
        return "deriv"                                 # gold sold is a future held against the gold kept
    if own in ("money", "cash", "metal") or own and not heading:
        return own
    return heading or own or "other"


def _columns(cells) -> dict[str, int]:
    """Where each figure is on a line of column names (the portfolio's own, or the short one a house prints over its derivatives)."""
    col: dict[str, int] = {}
    for j, c in enumerate(re.sub(r"\s+", " ", str(c or "").lower()) for c in cells):
        k = None
        if "isin" in c:
            k = "isin"
        elif "quantity" in c or c.strip() in ("qty", "qty."):
            k = "qty"
        elif "%" in c and re.search(r"net asset|\bnav\b|\baum\b", c):
            k = "pct"
        elif re.search(r"\bytc\b|yield to call", c):
            k = "ytc"
        elif re.search(r"\bytm\b|\byield\b", c):
            k = "yield"
        elif re.search(r"market|\bmkt\b|fair value|\bvalue\b|\bval\b", c) and "%" not in c:
            k = "value"
        elif "maturity" in c:
            k = "maturity"
        elif re.search(r"industry|rating|sector", c):
            k = "note"
        elif re.search(r"name|instrument|issuer|security", c):
            k = "name"
        if k and k not in col:
            col[k] = j
            if k == "value":
                col["unit"] = 100 if "crore" in c or " cr" in c else 1 if "lakh" in c or "lac" in c else 0
    return col


def _day(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _excel_day(v) -> str | None:
    x = _float(v)
    return (date(1899, 12, 30) + timedelta(days=int(x))).isoformat() if x is not None and 40000 < x < 80000 else None


def maturity_of(cell, name: str, as_of: str, group: str) -> str | None:
    """A debt line's maturity: its own column, else a full date in its name ("Canara Bank (18/12/2026)", "6.90% GOI 15042065"), never one
    already past. A name with only a year ("... Limited 2028") gives none."""
    if group not in ("bond", "govt", "money", "deriv"):
        return None
    d = _excel_day(cell)
    if not d and cell:
        m = _DATE_NAMED.search(str(cell))
        d = _day(int(m[3]), int(m[2]), int(m[1])) if m else None
    if not d and group != "deriv":
        for rx in (_DATE_NAMED, _DATE_RUN):
            m = None
            for m in rx.finditer(name):
                pass
            if m:
                d = _day(int(m[3]), int(m[2]), int(m[1]))
                break
    return d if d and d >= as_of else None


def _clean_name(s: str) -> str:
    s = re.sub(r"^[\s*#$^~@&]+(?:-\s+)?", "", _txt(s))
    return _unmarked(s)[:120]


def _unmarked(s: str) -> str:
    """Without the footnote marks a house hangs on the end of a name or a rating."""
    return re.sub(r"[\s*#$^~@Ω€¥]+$", "", s)


def read_book(rows: list[list[str]], hi: int, as_of: str) -> dict:
    """A sheet's lines and what is printed under them, before the % column's scale is known: {"lines": [{g, name, isin, note, qty, p, v, y,
    call, m, ok}], "unlisted": [isin], "total": [value, %], "whole": bool, "deriv_in": bool, "facts", "navs", "positions"}."""
    col = _columns(rows[hi])
    lines: list[dict] = []
    heading, unlisted = None, False
    cum, starts = 0.0, [(0.0, 0)]                      # the running value, and where each printed total could have begun
    grand = None
    after = seen_total = False
    end = len(rows)
    for i in range(hi + 1, len(rows)):
        r = rows[i]
        if not any(str(c).strip() for c in r):
            continue
        get = lambda k: r[col[k]] if k in col and col[k] < len(r) else ""     # noqa: E731
        low = " ".join(_txt(c).lower() for c in r)
        if "%" in low and "quantity" in low and re.search(r"name|instrument", low) and _float(get("pct")) is None:
            again = _columns(r)
            if {"qty", "pct", "name"} <= again.keys():
                col = {**again, "unit": again.get("unit") or col.get("unit") or 0}
                after = after and "started"
                if words_group(low.split("quantity")[0]) == "deriv" or "long" in low:
                    heading = "deriv"
                continue
        name = _txt(get("name"))
        if after is True:                              # under the grand total, only a table with column names of its own is read
            if re.search(r"\bnotes?\b\s*[:&]|^\(?1\s*[.)]", name, re.I) or i > end + 12:
                break
            if name and words_group(name) and len(name) < 60:
                heading = words_group(name)
            continue
        if after == "started" and re.search(r"\bunderlying\b", low):
            break
        raw_v, raw_p = get("value"), get("pct")
        value, pct = _float(raw_v), _float(raw_p)
        if pct is None and _ZERO_MARK.match(str(raw_p)) and str(raw_p).strip():
            pct = 0.0
        value = value * col["unit"] if value is not None and col.get("unit") else None
        if not name:
            continue
        if value is None and pct is None:
            if after == "started" and seen_total and not words_group(name):
                break
            g = words_group(name)
            if re.search(r"\blisted\b.*await|privately placed", name, re.I) and g is None or not g and re.search(r"\bunlisted\b|\blisted\b", name, re.I):
                unlisted = bool(re.search(r"\bunlisted\b", name, re.I)) and not re.search(r"\blisted\b", name, re.I)
            elif g and len(name) < 120:
                heading, unlisted = g, bool(re.search(r"\bunlisted\b", name, re.I)) and not re.search(r"\blisted\b", name, re.I)
            continue
        if _GRAND.search(name) and not after:
            grand, after, end = [value, pct], True, i
            continue
        if _TOTAL.search(name):
            seen_total = True
            if value is not None:
                back = next((k for k in range(len(starts) - 1, -1, -1) if abs(cum - starts[k][0] - value) <= max(1.0, abs(value) * 0.0005)), None)
                if back is not None:
                    for x in lines[starts[back][1]:]:
                        x["ok"] = True
            starts.append((cum, len(lines)))
            continue
        isin = str(get("isin")).strip().upper()
        qty = _float(get("qty"))
        note = _unmarked(_txt(get("note")))[:80]
        note = "" if _NIL.match(note) else note
        g = group_of(isin, name, qty, heading, unlisted, note)
        lines.append({"g": g, "name": _clean_name(name), "isin": isin if is_isin(isin) else "", "note": note, "qty": qty, "p": pct, "v": value,
                      "y": _float(get("yield")), "call": _float(get("ytc")), "m": maturity_of(get("maturity"), name, as_of, g), "ok": False, "after": bool(after)})
        cum += value or 0.0
        if len(lines) > MAX_LINES + 1200:
            return {"why": "too many lines"}
    out = {"lines": lines, "total": grand, "whole": False, "deriv_in": True}
    if not grand:
        return {**out, "why": "no grand total line"}
    inside = [x for x in lines if not x["after"]]
    if grand[0] is not None and any(x["v"] is not None for x in inside):
        every = sum(x["v"] or 0 for x in inside)
        # a house counts its futures and swaps in the 100% (against cash of the other sign), or only what its options cost, or neither
        paid = sum(x["v"] or 0 for x in inside if x["g"] != "deriv" or _OPTION.search(f"{x['name']} {x['note']}"))
        spot = sum(x["v"] or 0 for x in inside if x["g"] != "deriv")
        room = max(1.0, abs(grand[0]) * 0.001)
        out["whole"] = any(abs(s - grand[0]) <= room for s in (every, paid, spot))
        out["deriv_in"] = abs(every - grand[0]) <= room and len(inside) == len(lines)
    notes = rows[end:]
    out.update(facts=facts_of(notes), navs=navs_of(notes, as_of), positions=positions_of(notes))
    return out


def view(b: dict, prev: dict | None) -> dict:
    """A stored book as the page shows it: the groups in GROUPS' order with their share the month before, and every line beside the listed
    shares with its quantity and share then (matched by ISIN, else by name in the same group)."""
    was: dict[tuple, list] = {}
    for g, rows in ((prev or {}).get("lines") or {}).items():
        for x in rows:
            w = was.setdefault((g, x[1] or x[0]), [None, 0.0])
            w[0] = (w[0] or 0) + x[3] if x[3] is not None else w[0]
            w[1] += x[4]
    lines = []
    for g, _ in GROUPS:
        known = prev is not None and g not in prev["off"]
        many: dict[str, int] = {}
        for x in b["lines"].get(g) or []:
            many[x[1] or x[0]] = many.get(x[1] or x[0], 0) + 1
        for x in b["lines"].get(g) or []:
            w = was.get((g, x[1] or x[0])) if known else None
            alone = many[x[1] or x[0]] == 1             # the same paper on two lines: the month before can't be split between them
            lines.append({"group": g, "name": x[0], "isin": x[1], "note": x[2], "qty": x[3], "pct": x[4], "value_lakh": x[5], "ytm": x[6], "ytc": x[7],
                          "maturity": x[8], "prev_qty": w[0] if w and alone else None, "prev_pct": round(w[1], 4) if w and alone else None,
                          "is_new": bool(known and not w)})
    pg = (prev or {}).get("groups") or {}
    return {"title": b["title"], "as_of": b["as_of"], "url": b.get("url"), "whole": b["whole"], "deriv_in": b["deriv_in"], "na_lakh": b["na"],
            "groups": [{"key": g, "label": label, "pct": b["groups"][g][0], "value_lakh": b["groups"][g][1], "lines": b["groups"][g][2],
                        "prev_pct": pg[g][0] if g in pg else None} for g, label in GROUPS if g in b["groups"]],
            "off": [{"key": g, "label": label, "why": b["off"][g]} for g, label in GROUPS if g in b["off"]],
            "lines": lines, "unlisted": b["unlisted"], "facts": b["facts"], "navs": b["navs"], "positions": b["positions"]}


def finish(book: dict, scale: float) -> dict:
    """A read sheet as it is stored: %s as percentages, each group checked. {"v", "groups": {key: [%, value ₹ lakh, lines]}, "off": {key: why},
    "lines": {key: [[name, isin, industry or rating, quantity, %, value, yield %, yield to call %, maturity]]}, "whole", "deriv_in", "na",
    "facts", "navs", "positions"} (the listed shares' lines are not repeated; an unlisted one's ISIN is in "unlisted")."""
    lines = book["lines"]
    na = book["total"][0] if book.get("total") else None
    for x in lines:
        x["p"] = round(x["p"] * scale, 4) if x["p"] is not None else round(x["v"] / na * 100, 4) if na and x["v"] is not None else None
    ys = [abs(x["y"]) for x in lines if x["y"]]
    up = 100.0 if ys and statistics.median(ys) < 0.5 else 1.0
    pct_of = lambda y: round(y * up, 3) if y and 0 < y * up < 60 else None     # noqa: E731
    out = {"v": VERSION, "whole": book["whole"], "deriv_in": book["deriv_in"], "na": round(na, 2) if na else None, "groups": {}, "off": {}, "lines": {},
           "unlisted": sorted({x["isin"] for x in lines if x["g"] == "unlisted"}), "facts": [f for f in (_fact_text(f, scale) for f in book.get("facts") or []) if f],
           "navs": book.get("navs") or [], "positions": book.get("positions") or []}
    for g, _ in GROUPS:
        mine = [x for x in lines if x["g"] == g]
        if not mine:
            continue
        why = None
        if any(x["p"] is None for x in mine):
            why = "a line has no readable % to net assets"
        elif not book["whole"] and not all(x["ok"] for x in mine):
            why = "its lines don't add up to the total printed under them"
        else:
            implied = [x["v"] / x["p"] * 100 for x in mine if x["v"] and abs(x["p"]) >= NA_MIN_PCT]
            mid = na or (statistics.median(implied) if implied else None)
            # the net cash line takes up the rounding of all the others, so it is held to a small part of the fund, not of itself
            if mid and g == "cash":
                bad = any(abs(x["v"] / mid * 100 - x["p"]) > CASH_ROUNDING for x in mine if x["v"] is not None)
            else:
                bad = bool(mid) and any(abs(v / mid - 1) > NA_TOLERANCE for v in implied)
            if bad:
                why = "market values and % to net assets don't agree"
        if why:
            out["off"][g] = why
            continue
        vs = [x["v"] for x in mine if x["v"] is not None]
        out["groups"][g] = [round(sum(x["p"] for x in mine), 2), round(sum(vs), 2) if len(vs) == len(mine) else None, len(mine)]
        if g in ("equity", "unlisted"):
            continue
        mine.sort(key=lambda x: -abs(x["p"]))
        out["lines"][g] = [[x["name"], x["isin"], x["note"], x["qty"], x["p"], round(x["v"], 2) if x["v"] is not None else None, pct_of(x["y"]),
                            pct_of(x["call"]), x["m"]] for x in mine[:MAX_LINES]]
    return out


# ---------- what is printed under the portfolio ----------
_MONEY = re.compile(r"(\()?\s*(?:rs\.?|₹|`)\s*(\()?\s*(-?[\d,]+(?:\.\d+)?)\s*\)?\s*(lakhs?|lacs?|crores?|cr\b)?", re.I)
_LAKHS = re.compile(r"(\()?\s*(-?[\d,]+(?:\.\d+)?)\s*\)?\s*(lakhs?|lacs?|crores?|cr\b)", re.I)
_IS_NIL = re.compile(r"(?:[:\-–]|\bis\b|\bwas\b|\bto NAV\b)[\s\-–]*(?:rs\.?\s*)?nil\b|^\W*nil\W*$", re.I)


def _cells_after(r: list[str]) -> list[str]:
    """What stands beside a line's words: the filled cells after its first cell of words."""
    said = False
    out = []
    for c in r:
        t = _txt(c)
        if not said:
            said = bool(re.search(r"[A-Za-z]{3}", t))
            continue
        if t:
            out.append(t)
    return out


def _words_of(r: list[str]) -> str:
    return next((t for t in (_txt(c) for c in r) if re.search(r"[A-Za-z]{3}", t)), "")


def _amount(text: str, cells: list[str]) -> list | None:
    """["nil"] or ["lakh", ₹ lakh] when a line says an amount with its unit; a bracketed one is a net short. A bare number has no unit: not taken."""
    if _IS_NIL.search(text) or re.match(r"\s*(?:\(?\d+\)?\s*)?no\b", text, re.I) and re.search(r"declared", text, re.I) or cells and re.fullmatch(r"nil|-", cells[0], re.I):
        return ["nil"]
    in_lakh = bool(re.search(r"\blakhs?\b|\blacs?\b", text, re.I))
    if cells and in_lakh and _float(cells[0]) is not None:
        return ["lakh", _float(cells[0])]
    m = _MONEY.search(text)
    if m:
        v, unit, neg = _float(m[3]), (m[4] or "").lower(), m[1] or m[2]
    else:
        m = _LAKHS.search(text)
        if not m:
            return None
        v, unit, neg = _float(m[2]), m[3].lower(), m[1]
    if v is None:
        return None
    v = v if unit.startswith("la") else v * 100 if unit.startswith("cr") else v / 1e5
    return ["lakh", -v if neg else v]


_AMOUNTS = [("deriv_exposure", "Derivatives outstanding", re.compile(r"exposure (?:in|to) derivative", re.I)),
            ("foreign_total", "Invested in foreign securities", re.compile(r"investments? in foreign securit", re.I)),
            ("illiquid", "Illiquid shares", re.compile(r"\billiquid (?:equity )?shares", re.I)),
            ("below_grade", "Below investment grade or in default", re.compile(r"below investment grade|non performing assets|security in default", re.I)),
            ("idcw", "Income paid out (IDCW)", re.compile(r"(?:idcw|dividend|income distribution)\b.*\bdeclared", re.I)),
            ("bonus", "Bonus units declared", re.compile(r"\bbonus\b.*\bdeclared", re.I)),
            ("commission", "Commission paid in the month", re.compile(r"^\W*(?:\d+\W+)?total commission paid", re.I)),
            ("brokerage", "Brokerage paid in the month", re.compile(r"^\W*(?:\d+\W+)?total brokerage paid", re.I))]
_NUMBERS = [("maturity", "Average maturity", re.compile(r"average (?:portfolio )?maturity|residual maturity|average maturity", re.I), "time"),
            ("macaulay", "Macaulay duration", re.compile(r"macaulay duration", re.I), "time"),
            ("modified", "Modified duration", re.compile(r"modified duration", re.I), "time"),
            ("ytm", "Yield to maturity of the portfolio", re.compile(r"portfolio ytm|portfolio yield|\bytm of the portfolio", re.I), "yield"),
            ("sd", "Standard deviation", re.compile(r"^standard deviation$", re.I), "rate"),
            ("sd_bench", "Standard deviation, benchmark", re.compile(r"^standard deviation\s*\(\s*benchmark\s*\)$", re.I), "rate"),
            ("sharpe", "Sharpe ratio", re.compile(r"^sharpe ratio$", re.I), "n"), ("beta", "Beta", re.compile(r"^beta$", re.I), "n"),
            ("info", "Information ratio", re.compile(r"^information ratio$", re.I), "n"), ("treynor", "Treynor ratio", re.compile(r"^treynor ratio$", re.I), "n"),
            ("var", "Value at risk", re.compile(r"^var$|^value at risk$", re.I), "rate"),
            ("treps_rate", "Average TREPS rate", re.compile(r"^weighted average treps rate$", re.I), "rate"),
            ("tracking", "Tracking error", re.compile(r"^tracking error\b.{0,20}$", re.I), "rate"),
            ("tracking_diff", "Tracking difference", re.compile(r"^tracking difference\b.{0,20}$", re.I), "rate")]
_TURNOVER = re.compile(r"portfolio turn ?over ratio", re.I)


def facts_of(rows: list[list[str]]) -> list[list]:
    """[[id, label, kind, value, unit words]] of the scheme-level facts whose value stands beside their words, each once, the first."""
    out: list[list] = []
    seen: set[str] = set()

    def add(k, label, kind, value, unit=""):
        if k not in seen:
            seen.add(k)
            out.append([k, label, kind, value, unit])
    ter = 0
    for i, r in enumerate(rows):
        text = _words_of(r)
        if not text or len(text) > 700:
            continue
        cells = _cells_after(r)
        if _TURNOVER.search(text):
            under = [(_words_of(x), _cells_after(x)) for x in rows[i + 1:i + 3]]
            sides = [(w, _float(c[0])) for w, c in under if c and re.search(r"^\W*for (?:purchase|sale)", w, re.I) and _float(c[0]) is not None]
            if sides:
                for w, v in sides:
                    buy = bool(re.search("purchase", w, re.I))
                    add("turnover_buy" if buy else "turnover_sell", f"Portfolio turnover, {'purchases' if buy else 'sales'}", "n", v)
                continue
            m = re.search(r"turn ?over ratio\W*(\((?:in|ex)cluding[^)]*\))?\W*(?:is|was)?\W*(\d+(?:\.\d+)?)\s*(times|%)?", text, re.I)
            v = _float(m[2]) if m else _float(cells[0]) if cells and len(text) < 80 else None
            if v is not None:
                part = m[1].strip("()").lower() if m and m[1] else ""
                key = "turnover" + ("_ex" if part.startswith("ex") else "")
                add(key, "Portfolio turnover" + (f", {part}" if part else ""), "n", v, (m[3] or "").lower() if m else "")
            continue
        hit = next(((k, lb, kind) for k, lb, rx, kind in _NUMBERS if rx.search(re.sub(r"[@*^#~]+", "", text).strip())), None)
        if hit and len(text) < 90:
            k, lb, kind = hit
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*(years?|days?|months?|%)", text, re.I)
            c = re.match(r"\s*(-?\d+(?:\.\d+)?(?:E-?\d+)?)\s*(years?|days?|months?|%)?\s*$", cells[0], re.I) if cells else None
            m = c or m
            if m and not (kind == "time" and float(m[1]) == 0):       # a fund with no bonds prints 0 for how long they run
                unit = (m[2] or "").lower() or ("years" if re.search(r"\(\s*(?:in )?years?\s*\)", text, re.I) else "")
                add(k, lb + (" over 3 years" if k.startswith("tracking") and re.search(r"\b3 years?\b", text, re.I) else ""), kind, float(m[1]), unit)
            continue
        amt = next(((k, lb) for k, lb, rx in _AMOUNTS if rx.search(text)), None)
        if amt:
            got = _amount(text, cells)
            if got is None:                            # "- Value (In Rs. Lakh)" and "- in percentage terms" on the lines under it
                for x in rows[i + 1:i + 3]:
                    w, c = _words_of(x), _cells_after(x)
                    if re.search(r"^\W*value\b", w, re.I):
                        got = _amount(w, c)
            if got:
                add(amt[0], amt[1], *(["nil", None] if got[0] == "nil" or not got[1] else ["lakh", round(got[1], 2)]))
            continue
        if re.fullmatch(r"\W*total expense ratio\W*", text, re.I):
            ter = 4
            continue
        if ter:
            ter -= 1
            m = re.fullmatch(r"(direct|regular) plan\W*", text, re.I)
            if m and cells and _float(cells[0]) is not None:
                add(f"ter_{m[1].lower()}", f"Expense ratio, {m[1].lower()} plan", "rate", _float(cells[0]))
    return out


def _fact_text(f: list, scale: float) -> list | None:
    """[id, label, kind, value, unit] for the page: a rate as a % (a fraction where the workbook writes its %s as fractions), a time with the
    file's unit, an amount in ₹ lakh. An amount below nothing is a net short."""
    k, label, kind, v, unit = f
    if kind == "yield":
        v = v * 100 if abs(v) < 0.5 else v
        return [k, label, "pct", round(v, 3), ""] if 0 < v < 60 else None
    if kind == "rate":
        small = unit != "%" and scale == 100.0 or k.startswith("ter_") and unit != "%" and abs(v) < 0.05
        return [k, label, "pct", round(v * 100 if small else v, 3), ""]
    if kind == "nil":
        return [k, label, "nil", None, ""]
    if kind == "lakh":
        return [k, label, "lakh", v, ""]
    return [k, label, kind, round(v, 4), unit]


def _date_of(text: str) -> str | None:
    """A full date anywhere in a cell ("As on Nov 30, 2026", "October 30 2026", "30-NOV-26", an Excel day)."""
    t = _txt(text)
    d = _excel_day(t) if re.fullmatch(r"\d{5}(?:\.0+)?", t) else None
    if d:
        return d
    m = re.search(r"\b([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d{2})\b", t)
    if m and m[1].lower() in MONTHS:
        return _day(int(m[3]), MONTHS[m[1].lower()], int(m[2]))
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.]+([A-Za-z]{3})[a-z]*[\s\-/.,]+(\d{4}|\d{2})\b", t)
    if m and m[2].lower() in MONTHS:
        return _day(int(m[3]) + (2000 if len(m[3]) == 2 else 0), MONTHS[m[2].lower()], int(m[1]))
    m = _DATE_NAMED.search(t)
    return _day(int(m[3]), int(m[2]), int(m[1])) if m else None


_PLAN = re.compile(r"\b(?:direct|regular|retail|institutional|plan|option|growth|idcw|bonus)\b", re.I)
_NAV_LINE = re.compile(r"^\W*nav as on (.{6,20}?)\s*:\s*rs\.?\s*([\d,.]+\d)\s*\((.+)\)\W*$", re.I)


def navs_of(rows: list[list[str]], as_of: str) -> list[list]:
    """[[plan and option, NAV at the start of the month, NAV at its end, paid out a unit]] as the file prints them: a line each ("NAV AS ON
    30-NOV-26: RS.25.29 (REGULAR - GROWTH)"), a table under two dates, or two lists ("NAV at the beginning ...", "NAV at the end ...")."""
    got: dict[str, list] = {}
    cols: dict[int, int] = {}                      # column -> 1 (start) or 2 (end)
    side = 0
    paid = None
    gap = 0

    def put(name, at, v):
        name = re.sub(r"[\s*#$^~@Ω€¥]+$", "", _txt(name))[:90]
        if v is not None and 0 < v < 1e6 and (name in got or len(got) < 40):
            got.setdefault(name, [None, None, None])[at - 1] = v
    for i, r in enumerate(rows):
        text = _words_of(r)
        m = _NAV_LINE.match(text)
        if m:
            d = _date_of(m[1])
            if d:
                put(m[3], 2 if d[:7] == as_of[:7] and int(d[8:]) > 15 else 1, _float(m[2]))
            continue
        dated = {j: d for j, c in enumerate(r) if (d := _date_of(c)) and abs((date.fromisoformat(d) - date.fromisoformat(as_of)).days) < 45}
        near = " ".join(_words_of(x) for x in rows[max(0, i - 3):i + 1])
        if len(dated) == 2 and re.search(r"\bnav\b|net asset values?|plan ?/ ?option", near, re.I) and not got:
            late = max(dated, key=lambda j: dated[j])
            cols = {j: 2 if j == late else 1 for j in dated}
            paid = next((j for x in rows[max(0, i - 1):i + 1] for j, c in enumerate(x) if re.search(r"distribution|dividend|idcw", _txt(c), re.I) and j not in cols and j > min(cols)), None)
            side, gap = 0, 0
            continue
        if re.search(r"\bnav\b.*\b(?:beginning|end) of the month", text, re.I):
            side, cols, gap = (1 if re.search(r"beginning", text, re.I) else 2), {}, 0
            continue
        if not cols and not side:
            continue
        nums = [x for x in (_float(re.sub(r"[*]+$", "", _txt(c))) for c in r[1:]) if x is not None] if text else []
        if not text or not nums or not _PLAN.search(text) or len(text) > 110:
            gap += bool(text)
            if gap > (0 if side else 1):
                cols, side = {}, 0
            continue
        if side:
            put(text, side, nums[-1])
        else:
            for j, at in cols.items():
                put(text, at, _float(re.sub(r"[*]+$", "", _txt(r[j]))) if j < len(r) else None)
            v = _float(r[paid]) if paid is not None and paid < len(r) else None
            name = re.sub(r"[\s*#$^~@Ω€¥]+$", "", text)[:90]
            if v and name in got:
                got[name][2] = v
    return [[k, *v] for k, v in got.items() if v[0] or v[1]]


def positions_of(rows: list[list[str]]) -> list[list]:
    """The futures and options table every house prints under its portfolio: [[kind, underlying, series, side, price when opened, price now,
    margin ₹ lakh]], kind being "Hedging" or "Other than hedging" as the line over the table says."""
    out: list[list] = []
    kind, col = "", {}
    for r in rows:
        text = _words_of(r)
        low = [_txt(c).lower() for c in r]
        if "underlying" in low and any("purchased" in c for c in low):
            col = {}
            for j, c in enumerate(low):
                k = ("name" if c == "underlying" else "series" if c.startswith("series") else "side" if c.startswith("long") or c.replace(" ", "") == "call/put"
                     else "open" if "purchased" in c else "now" if c.startswith("current") else "margin" if c.startswith("margin") else "lots" if "number of contracts" in c else None)
                if k:
                    col[k] = j
            continue
        if re.search(r"\bhedging positions?\b|^\W*other than hedging", text, re.I) and len(text) < 220:
            kind, col = "Other than hedging" if re.search(r"other than", text, re.I) else "Hedging", {}
            continue
        if not col:
            continue
        get = lambda k: r[col[k]] if k in col and col[k] < len(r) else ""     # noqa: E731
        name, opened, now = _txt(get("name")), _float(get("open")), _float(get("now"))
        if not name or opened is None or now is None:
            col = {} if text else col
            continue
        side = _txt(get("side"))
        n = _float(side)
        side = side if n is None else "Long" if n > 0 else "Short"
        if len(out) < MAX_POSITIONS:
            out.append([kind, name[:90], _txt(get("series"))[:20], side[:12], round(opened, 2), round(now, 2), round(m, 2) if (m := _float(get("margin"))) is not None else None])
    return out
