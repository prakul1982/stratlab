"""Company deep dive (India): growth, margins and capex from the reported numbers, and the business model and capex
plans read from the company's own investor presentations and earnings-call transcripts.

The numbers are arithmetic on reported figures. The document reads quote the company; nothing here is an opinion on
whether to buy. Reads are stored in the database and shared, so a company costs one AI read a week."""
import json
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import data_rules, db, half_years, year_ends
from .data_rules import EARLY_DAYS, capex_misread
from .ai_providers import AIError, complete, extract_json, salvage_items
from .docs import pdf_links, quote_found, ranked_windows, windows
from .intel.filings import file_words as _file_words, is_call, ist_now
from .intel.grounding import ADVICE, _SENT
from .intel.net import num
from .intel.screener import OWNERS_ROW, roe_by_year

KEEP = 7 * 86400              # a document read is reused for a week
DOC_DAYS = 730                # filings searched for documents: two years


# ---------- numbers ----------
def _millions_of(unit: str | None) -> str | None:
    """The currency sign of an amount in millions: "$" for "$ million", "CAD " for a company reporting in Canadian
    dollars ("CAD million"); None for ₹ crore."""
    if unit and unit.startswith("$"):
        return "$"
    if unit and unit.endswith(" million"):
        return unit.split()[0] + " "
    return None


def money(v: float, unit: str | None = None, digits: int = 0) -> str:
    """An amount in the company's reporting unit, in the size people say it: Indian pages are in ₹ crore ("₹1,234 cr",
    from a lakh crore up "₹9.10 lakh cr"); US filings are in $ million ("$950 m", from a billion up "$215.9 bn"), or in
    the millions of the currency a foreign filer reports in ("CAD 950 m")."""
    sign = "-" if v < 0 else ""
    sym = _millions_of(unit)
    if sym:
        # r66e (LIVE12A-009: a theme's total "Their market value $12,265 bn"): from a trillion up in trillions ("$12.3 tn"), as from a billion
        # up in billions
        if round(abs(v) / 1000, 1) >= 1000:
            return f"{sign}{sym}{abs(v) / 1e6:,.{1 if abs(v) >= 1e7 else 2}f} tn"
        if round(abs(v), digits) >= 1000:     # to within 1%: one decimal from $10 billion, two below (and $999.6 m is $1.00 bn, not $1,000 m)
            return f"{sign}{sym}{abs(v) / 1000:,.{1 if abs(v) >= 10000 else 2}f} bn"
        return f"{sign}{sym}{abs(v):,.{digits}f} m"
    if round(abs(v), digits) >= 100000:       # ₹99,999.7 cr is ₹1.00 lakh cr, not ₹100,000 cr
        return f"{sign}₹{abs(v) / 100000:,.2f} lakh cr"
    return f"{sign}₹{abs(v):,.{digits}f} cr"


_CRORES = re.compile(r"(?:₹|Rs\.?|INR)\s?(\d[\d,]*(?:\.\d+)?)\s*(?:crore|cr)\b", re.I)
_MILLIONS = re.compile(r"(\$|US\$|USD\s?)\s?(\d[\d,]*(?:\.\d+)?)\s*(?:million|mn|mm|m)\b", re.I)


def in_billions(text: str | None) -> str | None:
    """"$215,938 million" → "$215.9 billion", "Rs 9,10,000 crore" → "₹9.10 lakh crore": large amounts read in the
    unit companies use for them. The amount itself never changes."""
    if not text:
        return text

    def lakh(m):
        v = float(m.group(1).replace(",", ""))
        return f"₹{v / 100000:,.2f} lakh crore" if v >= 100000 else m.group(0)
    text = _CRORES.sub(lakh, text)

    def big(m):
        v = float(m.group(2).replace(",", ""))
        if v < 1000:
            return m.group(0)
        return f"${v / 1000:,.{1 if v >= 10000 else 2}f} billion"
    return _MILLIONS.sub(big, text)


def _series(table: dict | None, *prefixes: str) -> list:
    if not table:
        return []
    for label, vals in table["rows"].items():
        if any(label.lower().startswith(p.lower()) for p in prefixes):
            return list(vals)
    return []


def _years(table: dict | None) -> list[str]:
    return list((table or {}).get("cols") or [])


def _cagr(vals: list, years: int) -> float | None:
    """The yearly growth over `years` years between the latest year's figure and the one `years` columns before it. The
    columns count as they stand: a blank year is a gap, not a column that isn't there (R10V-001: with Deutsche Bank's
    two newest profits blank, the filtered list ran from 2021 to 2023 over three "years" and said 135.8% a year)."""
    if len(vals) <= years:
        return None
    new, old = vals[-1], vals[-1 - years]
    if new is None or old is None or old <= 0 or new <= 0:
        return None
    return ((new / old) ** (1 / years) - 1) * 100


def _by_year(cols: list, vals: list) -> list:
    """R217: a line's figures with a blank for every calendar year its table skips, so a rate over three years is over three years (ABB India's group
    accounts hold Dec 2011, Dec 2012, Dec 2024 and Dec 2025: "3 years" ran from 2011 and said 21% a year). Release 263: counted in whole years back from the
    newest, and a year that ends at no whole number of them has no place (Oshkosh's Sep 2021, 51 months before Dec 2025, counted as four years)."""
    if not cols or any(year_ends.month(c) is None for c in cols):
        return [vals[i] if i < len(vals) else None for i in range(len(cols))]
    at = {year_ends.whole_years(c, cols[-1]): vals[i] if i < len(vals) else None for i, c in enumerate(cols)}
    return [at.get(k) for k in range(max(k for k in at if k is not None), -1, -1)]


TINY_BASE = 20                 # the latest figure this many times the first or more, at 100% a year or faster: a tiny base


TINY_MARGIN = 0.03             # ...and, for a profit, a base under this share of that year's sales


def tiny_base(vals: list, years: int, sales: list | None = None) -> int | None:
    """The index of the starting figure when a growth rate over `years` years starts from a base so small the rate says
    more about the base than the business (TONBO's profit: ₹1 cr on ₹97 cr of sales in FY23, to ₹50 cr: "+268.4% a year"),
    else None (DD-018). With `sales` (a profit's), the base must also be a sliver of that year's sales: NVIDIA's FY23
    profit of $4.4 billion on $27 billion is a low year, not a tiny base."""
    if len(vals) <= years:
        return None
    i = len(vals) - 1 - years
    new, old = vals[-1], vals[i]
    if new is None or old is None or old <= 0 or new <= 0:
        return None
    if sales is not None and not (i < len(sales) and sales[i] and old / sales[i] < TINY_MARGIN):
        return None
    return i if new / old >= TINY_BASE and ((new / old) ** (1 / years) - 1) * 100 >= 100 else None


def _year_key(col: str) -> str:
    """A year column without its short-period tag: the results table writes a company's first, part-year report as
    "Mar 2024 3m" where its balance sheet and cash flow say "Mar 2024"."""
    return re.sub(r"\s+\d+m$", "", str(col).strip())


def part_year(col) -> bool:
    """Whether a results column is a company's first, part-year report ("Mar 2023 3m"): not a year to grow from."""
    return bool(re.search(r"\s\d+m$", str(col).strip()))


def _month(col) -> tuple[int, int] | None:
    """(year, month) of a table column ("Jun 2026"), None for one that isn't a month."""
    try:
        d = datetime.strptime(_year_key(col), "%b %Y")
    except ValueError:
        return None
    return d.year, d.month


def _align(cols_a: list[str], vals_a: list, cols_b: list[str]) -> list:
    """Values of series A at the columns of table B (None where A has no such year)."""
    m = {_year_key(c): v for c, v in zip(cols_a, vals_a)}
    return [m.get(_year_key(c)) for c in cols_b]


def numbers(p: dict) -> dict:
    """Growth, margins, capex and free cash flow from the reported annual and quarterly tables."""
    pl, bal, cf, q = p.get("pl"), p.get("balance"), p.get("cashflow"), p.get("quarters")
    # banks and lenders report "Financing Profit / Margin"; capex, free cash flow and operating margin don't apply
    bank = bool(p.get("bank")) or any(k.lower().startswith("financing") for k in ((pl or {}).get("rows") or {}))
    ycols = [c for c in _years(pl) if c.upper() != "TTM"]
    n = len(ycols)
    sales = _series(pl, "Sales", "Revenue")[:n]
    profit = _series(pl, "Net Profit")[:n]
    opm = _series(pl, "OPM", "Financing Margin")[:n]
    dep = _series(pl, "Depreciation")[:n]
    other = _series(pl, "Other Income")[:n]      # R30: income outside operations, for a theme's check of a net profit lifted by it
    # R46: the statement's other lines between EBITDA and net profit, as the source files them (operating profit, interest, profit before
    # tax and its tax rate), so a theme reconciles a net margin above the EBITDA margin line by line (theme_data.bridge)
    op_amt, interest = _series(pl, "Operating Profit")[:n], _series(pl, "Interest")[:n]
    filed_op = _series(pl, "Operating Income")[:n]
    pbt, tax_pct = _series(pl, "Profit before tax")[:n], _series(pl, "Tax %", "Tax")[:n]
    bcols = _years(bal)
    fa = _align(bcols, _series(bal, "Fixed Assets", "Net Block"), ycols)
    cwip = _align(bcols, _series(bal, "CWIP", "Capital Work"), ycols)
    debt = _align(bcols, _series(bal, "Borrowings"), ycols)
    equity_capital, reserves = _align(bcols, _series(bal, "Equity Capital"), ycols), _align(bcols, _series(bal, "Reserves"), ycols)
    # the shareholders' money at each year's end (equity capital and reserves), for the return on equity a target is checked against
    worth = [e + r if e is not None and r is not None else None for e, r in zip(equity_capital, reserves)] if equity_capital and reserves else [None] * n
    if not any(w is not None for w in worth):            # val154: a US balance sheet files one "Equity" line (sec.SEC: the parent's equity)
        worth = _align(bcols, _series(bal, "Equity"), ycols) or [None] * n
    ccols = _years(cf)
    cfo = _align(ccols, _series(cf, "Cash from Operating"), ycols)
    cfi = _align(ccols, _series(cf, "Cash from Investing"), ycols)
    reported = _align(ccols, _series(cf, "Capex"), ycols)     # US filings report it; Indian pages don't
    # Release 236: capex is the purchase of fixed assets the company files, never the growth in its balance sheet: that also counts companies bought,
    # goodwill and leases (TCS's Mar 2026: ₹14,969 cr against ₹4,146 cr filed), and no source we hold splits them out. No line, no capex.
    # The breakdown of an Indian company's investing cash flow lists only the lines it has: from the first year that shows fixed
    # assets bought, a year with the breakdown but no such line bought none (MS1-003: Balkrishna Paper, Tecil Chemicals); a year the
    # breakdown doesn't cover at all (screener.with_capex names them) is not known
    first_bought = next((i for i, v in enumerate(reported) if v is not None), None) if p.get("region") != "US" else None
    named = lambda c: " ".join(str(c).split()[:2])          # "Mar 2024 15m" is the breakdown's Mar 2024      # noqa: E731
    uncovered = {named(c) for c in (cf or {}).get("capex_uncovered") or []}
    if first_bought is not None:
        reported = [0.0 if v is None and i > first_bought and cfi and cfi[i] is not None and named(ycols[i]) not in uncovered else v
                    for i, v in enumerate(reported)]
    misread = capex_misread(reported, dep, cfi)

    roes, owners = roe_by_year(p), _series(pl, OWNERS_ROW)[:n]
    years = []
    for i, y in enumerate(ycols):
        capex = abs(reported[i]) if not bank and i < len(reported) and reported[i] is not None else None
        # (acc113, LIVE20-023) a year's filed line far out of the company's own other years is no capex figure (capex_misread); the year shows none
        # and says so (capex_cut), and no free cash flow is made from it
        cut = capex is not None and misread[i]
        if cut:
            capex = None
        s = sales[i] if i < len(sales) else None
        c = cfo[i] if cfo else None
        pr = profit[i] if i < len(profit) else None
        # rel225: the one return on equity (screener.roe_by_year: the shareholders' profit over the average of the year's and the year before's equity)
        roe = roes.get(str(y).strip())
        years.append({"year": y, "roe": round(roe, 1) if roe is not None else None, **({"owners": owners[i]} if i < len(owners) and owners[i] is not None else {}), "worth": worth[i] if i < len(worth) else None, "sales": s, "profit": profit[i] if i < len(profit) else None, "opm": opm[i] if i < len(opm) else None,
                      "capex": round(capex, 1) if capex is not None else None,
                      "capex_pct_sales": round(capex / s * 100, 1) if capex is not None and s else None, "capex_cut": cut,
                      "capex_na": capex is None and not cut,            # no purchase line filed, or none read, for the year
                      "cfo": c, "cfi": cfi[i] if cfi else None,
                      "fcf": round(c - capex, 1) if c is not None and capex is not None else None,
                      "debt": debt[i] if debt else None, "other_income": other[i] if i < len(other) else None,
                      **{k: vals[i] if i < len(vals) else None for k, vals in (("op", op_amt), ("interest", interest), ("dep", dep),
                                                                             ("pbt", pbt), ("tax_pct", tax_pct))}})
        # Release 236: operating profit after depreciation, the measure an "operating margin" is: filed as its own row in US statements, and in India
        # the operating profit (EBITDA) less the year's depreciation, both filed. A promised operating margin is set against this and nothing else
        years[-1]["op_income"] = _op_income(filed_op, op_amt, dep, i, bank)
    qcols = _years(q)
    qs, qp, qo = _series(q, "Sales", "Revenue"), _series(q, "Net Profit"), _series(q, "OPM", "Financing Margin")
    q_filed, q_op, q_dep = _series(q, "Operating Income"), _series(q, "Operating Profit"), _series(q, "Depreciation")
    quarters = []
    # a quarter against the same quarter a year before, found by its period, never by position: a missing quarter in
    # between would set Jun 2026 against Mar 2025 (R10C-003). Columns that aren't months are taken four back.
    at = {_month(c): i for i, c in enumerate(qcols)}
    dated = bool(qcols) and None not in at
    for i, c in enumerate(qcols):
        m = _month(c)
        j = (at.get((m[0] - 1, m[1])) if dated else i - 4 if i >= 4 else None)
        yoy = data_rules.sales_change(qs[i], qs[j]) if j is not None and i < len(qs) and j < len(qs) else None
        quarters.append({"quarter": c, "sales": qs[i] if i < len(qs) else None, "profit": qp[i] if i < len(qp) else None,
                         "opm": qo[i] if i < len(qo) else None, "sales_yoy": round(yoy, 1) if yoy is not None else None,
                         "op": q_op[i] if i < len(q_op) else None, "op_income": _op_income(q_filed, q_op, q_dep, i, bank)})
    recent_capex = [y["capex"] for y in years[-3:] if y["capex"] is not None]
    eps = _series(pl, "EPS")[:n]
    # growth compounds over full years only: a part-year first report is a gap, as a blank year is (R10C-004: "Mar 2023
    # 3m" sales of 25 against 150 gave 81.7% a year)
    full = lambda vals: _by_year(ycols, [None if part_year(c) else v for c, v in zip(ycols, vals)])     # noqa: E731
    scols = [c or "" for c in _by_year(ycols, ycols)]           # the year of each of those places ("" a skipped one)
    spread_sales = _by_year(ycols, sales[:len(ycols)])
    # what the figures are in (a foreign filer's own currency) and what isn't shown for this kind of company (US)
    notes = [p[k] for k in ("basis_note", "currency_note", "scale_note", "sales_note", "restated_note", "share_note", "margin_note", "ebitda_note") if p.get(k)]
    note = profit_note(p)
    if note:
        notes.append(note)
    return {
        "years": years[-10:], "quarters": quarters[-12:], **({"quarter_months": 6} if half_years.per(q) == 6 else {}),
        "growth": {"sales_cagr_3y": _cagr(full(sales), 3), "sales_cagr_5y": _cagr(full(sales), 5), "sales_cagr_10y": _cagr(full(sales), 10),
                   "profit_cagr_3y": _cagr(full(profit), 3), "profit_cagr_5y": _cagr(full(profit), 5), "profit_cagr_10y": _cagr(full(profit), 10),
                   "eps_cagr_3y": _cagr(full(eps), 3), "eps_cagr_5y": _cagr(full(eps), 5)},
        # a rate from a tiny base is not a meaningful growth rate: {key: {"from", "year"}} for the pages to say n/m (DD-018)
        "growth_nm": {f"{k}_cagr_{y}y": {"from": vals[i], "year": scols[i]}
                      for k, vals, scale in (("sales", full(sales), None), ("profit", full(profit), spread_sales), ("eps", full(eps), None))
                      for y in ((3, 5) if k == "eps" else (3, 5, 10)) if (i := tiny_base(vals, y, scale)) is not None and (k != "eps" or tiny_base(full(profit), y, spread_sales) is not None)},
        "capex_3y_total": round(sum(recent_capex), 1) if recent_capex else None, "capex_years": len(recent_capex),     # of the last 3
        "names": [str(p[k]) for k in ("symbol", "name") if p.get(k)],          # R212: the company's own name in a target is no part of it
        "unit": p.get("unit") or "₹ crore", "fye": _fye(p), "capex_reported": any(v is not None for v in reported),
        **({"capex_note": why} if (why := capex_note(p, years, bank)) else {}), "bank": bank, "basis": p.get("basis"), "notes": notes,
        "no_revenue": list(p.get("no_revenue") or []),
        # years whose sales or profit isn't in the structured data under any standard label (US), and years whose operating
        # margin is left out because it came out above 100% or on nil sales (MS1-009, MS1-011)
        "sales_untagged": list(p.get("sales_untagged") or []), "profit_untagged": list(p.get("profit_untagged") or []),
        "margin_left_out": list(p.get("margin_left_out") or []),
    }


def _op_income(filed: list, op: list, dep: list, i: int, bank: bool) -> float | None:
    """Operating profit after depreciation in a period: the filed line where there is one, else EBITDA less depreciation; None for a lender or a gap."""
    at = lambda xs: xs[i] if i < len(xs) else None          # noqa: E731
    if bank:
        return None
    if any(v is not None for v in filed):
        return at(filed)
    return round(at(op) - at(dep), 2) if at(op) is not None and at(dep) is not None else None


CAPEX_WHY = {"unread": "the breakdown of its investing cash flow couldn't be read just now",
             "none": "the filed figures we hold give no purchase of fixed assets",
             "misread": "the purchase of fixed assets we hold is far out of line with its other years, so it isn't the whole of it"}
NOT_WORKED_OUT = "The rise in its fixed assets isn't used instead, as it also counts companies bought, goodwill and leases."


def capex_note(p: dict, years: list[dict], bank: bool = False) -> str | None:
    """Release 236: why the latest years (of three) show no capex and no free cash flow; None when each has its capex, or none applies (a lender)."""
    gone = [y for y in years[-3:] if y.get("capex") is None]
    if bank or not gone:
        return None
    unread = p.get("region") != "US" and p.get("capex_unread")
    whys: dict[str, list[str]] = {}
    for y in gone:
        whys.setdefault("misread" if y.get("capex_cut") else "unread" if unread else "none", []).append(str(y["year"]))
    return "Capex and free cash flow aren't shown for " + "; ".join(f"{', '.join(ys)}: {CAPEX_WHY[k]}" for k, ys in whys.items()) + ". " + NOT_WORKED_OUT


def _fye(p: dict) -> int:
    """The month the company's financial year ends: March in India; a US company's from its SEC filings ("0927")."""
    raw = str(p.get("fiscal_year_end") or "")
    if not (raw[:2].isdigit() and 1 <= int(raw[:2]) <= 12):
        return 3
    month = int(raw[:2])          # R211: "1101", the Sunday nearest the end of October, is an October year (data_rules.fiscal_month_end)
    return (month - 2) % 12 + 1 if raw[2:].isdigit() and 1 <= int(raw[2:]) <= EARLY_DAYS else month


def profit_note(p: dict) -> str | None:
    """When the reported net profit and the earnings behind the P/E are far apart, say why: the group's net profit
    includes the share belonging to minority shareholders of its subsidiaries, and one-off gains or losses."""
    r = p.get("ratios") or {}
    mcap, pe = num(r.get("Market Cap")), num(r.get("Stock P/E"))
    pl = p.get("pl") or {}
    cols = pl.get("cols") or []
    if not (mcap and pe and pe > 0 and cols and str(cols[-1]).upper() == "TTM"):
        return None
    ttm = next((v[-1] for k, v in (pl.get("rows") or {}).items() if k.lower().startswith("net profit") and len(v) == len(cols)), None)
    if not ttm or ttm <= 0:
        return None
    # a US-listed company reporting in another currency: its profit in dollars at today's rate, as the P/E has it
    foreign = p.get("region") == "US" and p.get("currency") not in (None, "USD")   # an INR-reporting ADR too
    fx = (p.get("fx") or {}).get("rate") if foreign else 1.0
    if not fx:
        return None
    owners = mcap / pe
    ratio = ttm * fx / owners
    u = p.get("unit")
    behind = money(owners, "$ million" if foreign else u)
    if ratio > 1.1:
        return (f"Net profit over the last 12 months ({money(ttm, u)}) is about {ratio:.1f}× the earnings the P/E is based on "
                f"({behind}): it includes the share owned by minority shareholders of subsidiaries, or one-off gains. "
                "Earnings per share growth shows what belongs to this company's shareholders.")
    if ratio < 0.9:
        return (f"Net profit over the last 12 months ({money(ttm, u)}) is well below the earnings the P/E is based on "
                f"({behind}), usually because of one-off losses. Earnings per share growth is the cleaner guide.")
    return None


# ---------- which documents to read ----------
# what companies call the quarterly deck: TCS and HCL file a "fact sheet", Bharti a "quarterly report", Eternal a
# "shareholders' letter", others an "investor release" or "earnings update"
PRESENTATION = re.compile(r"investors?'?s? presentation|earnings presentation|results presentation|analysts?'? presentation|"
                          r"shareholders?'? letter|"
                          r"fact ?sheet|quarterly report|investors?'? (?:release|update|deck)|earnings (?:release|update)|"
                          r"performance (?:update|review) presentation|corporate presentation|"
                          r"(?:earnings|conference|con\.?) ?call presentation|analysts?(?:/institutional investors?)? meet presentation|"
                          r"presentation (?:made )?(?:to|for) (?:the )?(?:analysts?|investors?|institutional)", re.I)
# "Transcript", and the misspellings companies file it under ("Transcipt", "Trancript")
TRANSCRIPT = re.compile(r"\btran?scr?i?pts?\b", re.I)
# NSE's subject for analyst meets and calls: a deck filed under it is a presentation even when it's only called one
MEET = re.compile(r"analysts?/institutional investor meet|con\.? ?call|earnings call|conference call", re.I)
MEET_CATEGORIES = ("concall", "investor_meet")     # filing classes: earnings calls, and meetings with analysts or investors
CALL_GRACE_DAYS = 7      # an earnings call this recent may not have its transcript filed yet
CALL_STALE_DAYS = 45     # ...and one this old that still has none was never given one (the rule is five working days) (MS1-008)
NOTICE_DUE_DAYS = 35     # a notice of a call to come: up to four weeks ahead of it, then the five working days (SECMEM 6)

# a deck or transcript for shareholders' resolutions (an AGM, a postal ballot) isn't the business presentation or a call
NOT_DECK = re.compile(r"postal ballot|general meeting|\b[ae]gm\b|shareholders?'*s? approval", re.I)


def _agm(text: str) -> bool:
    """A filing about the shareholders' meeting (an AGM, a postal ballot), not a call or meeting with analysts."""
    return bool(NOT_DECK.search(text) and not MEET.search(text))


CALL_NOTICE = re.compile(r"\bschedule\b|\bintimation\b", re.I)
CALL_HELD = re.compile(r"recording|transcript|outcome", re.I)


def _call_notice(i: dict) -> bool:
    """A filing that announces a call still to come, not one about a call held (its recording, transcript or outcome)."""
    hay = f"{i.get('subject') or ''} {i.get('text') or ''} {_file_words(i.get('url') or '')}"
    return bool(CALL_NOTICE.search(hay)) and not CALL_HELD.search(hay)


def documents(items: list[dict], per_kind: int | None = None) -> list[dict]:
    """Investor presentations and earnings-call transcripts among a company's filings, newest first, with a PDF link;
    `per_kind`: at most that many of each kind, so a run of decks can't crowd out the transcripts."""
    out, seen = [], {}
    for i in items:
        if not i.get("url"):
            continue
        hay = f"{i.get('subject', '')} {i.get('text', '')} {_file_words(i['url'])}".lower()
        agm = _agm(hay)
        if TRANSCRIPT.search(hay) and not agm:
            kind = "transcript"
        elif TRANSCRIPT.search(hay):
            continue
        elif PRESENTATION.search(hay) or (not agm and (
                i.get("category") == "presentation" or ((i.get("category") in MEET_CATEGORIES or MEET.search(hay)) and "presentation" in hay))):
            kind = "presentation"
        elif "annual report" in hay:
            kind = "annual_report"
        else:
            continue
        seen[kind] = seen.get(kind, 0) + 1
        if per_kind is None or seen[kind] <= per_kind:
            out.append({"kind": kind, "at": i["at"], "title": i.get("subject") or kind, "url": i["url"]})
    return out


SAME_MEETING_DAYS = 30   # filings about shareholders' meetings this close together (notice, outcome, transcript) are one meeting


def shareholder_meetings(items: list[dict]) -> int:
    """How many shareholders' meetings (AGMs, extraordinary meetings, postal ballots) a company's filings are about.
    One meeting files a notice, an outcome and often a transcript or deck, so filings within a month of each other
    count as one meeting."""
    days = sorted(i["at"][:10] for i in items
                  if i.get("category") == "agm" or _agm(f"{i.get('subject') or ''} {i.get('text') or ''}"))
    n, last = 0, None
    for d in days:
        cur = datetime.strptime(d, "%Y-%m-%d")
        if last is None or (cur - last).days > SAME_MEETING_DAYS:
            n += 1
        last = cur
    return n


def meetings(items: list[dict], since: str) -> dict:
    """What a company told the exchange about its meetings since a time ("2024-10-05T00:00"): {"meets": every
    analyst or investor meeting and call, "calls": the earnings or conference calls among them (their notice,
    recording or transcript), "shareholder": its shareholders' meetings (AGMs, postal ballots), counted apart: they
    are neither calls nor meetings with analysts}, and {"filed": how many filings of any kind}, which is never none
    for a listed company that is trading: one that files nothing at all wasn't read."""
    recent = [i for i in items if i["at"] >= since]
    # the transcript of a shareholders' meeting (Infosys files its AGM's) is neither a meeting with investors nor a call
    # a transcript counts whatever it was classed as ("Transcript of the discussion on the financial results" reads as
    # results first)
    meets = [i for i in recent if (i.get("category") in MEET_CATEGORIES or TRANSCRIPT.search(f"{i.get('subject') or ''} {i.get('text') or ''}"))
             and i.get("category") != "agm" and not _agm(f"{i.get('subject') or ''} {i.get('text') or ''}")]
    calls = [i for i in meets if is_call(i.get("subject"), i.get("text"), i.get("url"))]
    # a call is told about a few days ahead and its transcript is due five working days after: one from the last week
    # has no transcript to find yet
    fresh = (ist_now() - timedelta(days=CALL_GRACE_DAYS)).strftime("%Y-%m-%dT%H:%M")
    stale = (ist_now() - timedelta(days=CALL_STALE_DAYS)).strftime("%Y-%m-%dT%H:%M")
    # a notice of a call to come is filed days or weeks before it (the audit, 1 Nov: ANTELOPUS's notice of 22 Oct for a call
    # on 26 Oct, NSE's of 8 Oct for one on 3 Nov), so its transcript is due only once the call has been held: a recording or
    # outcome filed past the grace days, or a notice older than a call can be ahead of it
    ahead = (ist_now() - timedelta(days=NOTICE_DUE_DAYS)).strftime("%Y-%m-%dT%H:%M")
    due = sum(i["at"] < (ahead if _call_notice(i) else fresh) for i in calls)
    return {"meets": len(meets), "calls": len(calls), "calls_due": due,
            "calls_old": sum(i["at"] < stale for i in calls),
            "shareholder": shareholder_meetings(recent), "filed": len(recent)}


# ---------- the document reads ----------
RULES = """Rules:
- Use ONLY the company's own words in the EXCERPTS. If something isn't there, leave it out; never guess figures.
- Facts and the company's statements only: no opinion on the stock, no advice, no "buy" or "sell".
- Plain English a retail investor understands. No markdown.
- Every "quote" is copied word for word from the excerpts, never paraphrased. Items whose quote isn't in the document are
  thrown away, so leave an item out rather than invent its quote.
- On call transcripts, use only what the company's management said, never an analyst's question or the moderator.
- Reply with ONLY one JSON object in exactly the shape asked for."""

BUSINESS = """You explain how an Indian listed company makes money, from its own investor presentation and filings.
Return {"summary": "2-3 sentences: what it sells, to whom, and how it earns",
 "segments": [{"name": "...", "share_pct": number or null, "revenue": number or null, "what": "one line"}],
 "revenue_basis": "gross | net | null",
 "customers": "who buys, in one line", "drivers": ["what moves revenue", ...],
 "strengths": ["advantages the company itself points to", ...], "risks": ["risks the company names", ...],
 "measures": [{"name": "the operating measure", "value": "as stated, with its unit", "period": "e.g. Q1 FY27", "change": "vs a year
  earlier if stated, else null", "quote": "short exact quote", "source": "S1"}]}
At most 6 segments and 5 items per list. A segment's "revenue" is its revenue as the excerpt states it, in one unit for every segment
(a number, no unit text); "share_pct" is its share of the company's revenue when the excerpt gives it. "revenue_basis" is "gross" when the
revenue the excerpts state is before duties, taxes or the cost of sales a company collects for others (gross revenue, revenue including
excise or GST, gross written premium), "net" when it is after them, null when the excerpts don't say. For "measures", look for the INDUSTRY MEASURES listed with the company (the numbers
this industry is judged on, such as revenue per occupied bed for a hospital); include only those the excerpts state, up to 8.
""" + RULES

PLANS = """You pull out capacity, capex and growth plans an Indian listed company's management stated, from its investor
presentation and earnings-call transcripts.
Return {"capex": [{"what": "the project or expansion", "amount": "money with its unit, e.g. Rs 1,200 crore, or null",
  "size": "capacity with its unit, e.g. 400 beds or 2 MTPA, or null",
  "timeline": "as stated or null", "status": "planned | under way | done | unclear", "quote": "short exact quote", "source": "S1"}],
 "outlook": [{"statement": "what management expects for the future, in one line", "quote": "short exact quote", "source": "S2"}]}
- In tables, read the column headers: put rupees in "amount" (always with "Rs" and "crore" or "lakh") and beds, rooms,
  tonnes or MW in "size". If a number's unit isn't clear from the header, leave it out rather than guess.
- "outlook" is only about the FUTURE (expects, targets, will, plans). Results already reported ("revenue grew 21%") are
  not outlook.
Up to 8 capex items and 6 outlook items. "source" is the label of the excerpt it came from.
""" + RULES

BUSINESS_WORDS = [r"business overview", r"segment", r"revenue mix", r"products?", r"customers?", r"market share",
                  r"we are", r"company overview", r"about us", r"leading"]
PLAN_WORDS = [r"capex", r"capital expenditure", r"capacity", r"expansion", r"greenfield", r"brownfield", r"new plant",
              r"commission", r"guidance", r"outlook", r"we expect", r"target", r"margin", r"growth of", r"crore"]


def _clip(x, n: int, length: int = 300, plain: bool = False) -> list:
    """Up to n non-empty items; with `plain`, an item worded as advice or a forecast is left out."""
    return [str(i)[:length] for i in (x or []) if str(i).strip() and not (plain and ADVICE.search(str(i)))][:n] if isinstance(x, list) else []


def _num(v):
    try:
        f = float(v)
        return f if 0 <= f <= 100 else None
    except (TypeError, ValueError):
        return None


def _real(item: dict, texts: dict | None) -> bool:
    """With the documents' text at hand, keep an item only if its quote is really in the document it cites."""
    if texts is None:
        return True
    label = str(item.get("source") or "").strip().upper()
    return quote_found(str(item.get("quote") or ""), texts.get(label, ""))


def clean_measures(d: dict, labels: dict, texts: dict | None = None) -> list[dict]:
    out = []
    for m in (d.get("measures") or [])[:8]:
        if isinstance(m, dict) and str(m.get("name") or "").strip() and str(m.get("value") or "").strip() and _real(m, texts):
            out.append({"name": str(m["name"])[:80], "value": in_billions(str(m["value"])[:60]), "period": (str(m["period"])[:30] if m.get("period") else None),
                        "change": (str(m["change"])[:60] if m.get("change") else None), "quote": str(m.get("quote") or "")[:240],
                        "source": labels.get(str(m.get("source") or "").strip().upper())})
    return out


_SALES_GROWTH = re.compile(r"\b(?:revenue|sales|turnover)\b", re.I)
_PART_OF = re.compile(r"\b(?:segment|division|business|vertical|constant[- ]currency|organic|like[- ]to[- ]like|underlying|volume|export|domestic|international|India|"
                      r"core|same[- ]store|cloud|subscription|per)\b", re.I)
_PCT_YEAR = re.compile(r"(?P<sign>[-\u2212+]?)(?P<n>\d+(?:\.\d+)?)\s?%\s*(?:YoY|y-o-y|year[- ]on[- ]year|over (?:the )?(?:last|previous|prior) year)", re.I)
_FQ = re.compile(r"\bQ([1-4])\s*FY\s*'?(\d{2})(?:\d{2})?\b", re.I)
GROWTH_APART = 5.0             # percentage points between a growth rate the company quotes and the filed one before it is said


def against_filed(measures: list, nums: dict) -> list:
    """rel225 (ITC's page: "Consolidated Revenue up 19% YoY" from its press release beside a filed quarter up 3.9%, neither explaining the other): a
    measure that quotes the whole company's revenue growth on the year for a quarter whose filed sales changed by GROWTH_APART points more or less says
    so ("filed_note"): the two are on different bases (excise or taxes in or out, a part sold or bought). A segment's, an organic or a constant-currency
    rate names its own basis and is left alone."""
    fye = int((nums or {}).get("fye") or 3)
    at = {_month(q.get("quarter")): q for q in ((nums or {}).get("quarters") or [] if half_years.per(nums) == 3 else []) if isinstance(q, dict) and _month(q.get("quarter"))}
    out = []
    for m in measures or []:
        hit = _FQ.search(str((m or {}).get("period") or "")) if isinstance(m, dict) else None
        name = str((m or {}).get("name") or "") if isinstance(m, dict) else ""
        said = _PCT_YEAR.search(str(m.get("change") or "") + " " + str(m.get("value") or "")) if hit and _SALES_GROWTH.search(name) and not _PART_OF.search(name) else None
        if said:
            q, fy = int(hit.group(1)), 2000 + int(hit.group(2))
            month = (fye + 3 * q - 1) % 12 + 1
            filed = (at.get((fy if month <= fye else fy - 1, month)) or {}).get("sales_yoy")
            words = f"{m.get('change') or ''} {m.get('value') or ''}"
            quoted = float(said.group("n")) * (-1 if said.group("sign") in ("-", "\u2212") or re.search(r"\b(?:down|fell|decline[ds]?|lower)\b", words, re.I) else 1)
            if isinstance(filed, (int, float)) and abs(filed - quoted) > GROWTH_APART:
                m = {**m, "filed_note": f"The filed quarter's sales changed by {filed:+.1f}% on the year: the company's own figure is on another basis"}
        out.append(m)
    return out


def _plain(text, length: int) -> str:
    """The AI's words with any sentence worded as advice or a forecast left out (a filing's own text can't make the read say
    "buy" or "upside"); cut at `length`."""
    return " ".join(x for x in _SENT.split(" ".join(str(text or "").split())) if not ADVICE.search(x))[:length]


REVENUE_BASIS = {"gross": "Revenue in this read is gross: before duties, taxes or amounts collected for others. The reported tables' revenue may be net of them, so the two are not the same figure.",
                 "net": "Revenue in this read is net of duties, taxes and amounts collected for others."}


def _amount(v):
    try:
        f = float(str(v).replace(",", ""))
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def fill_shares(segs: list[dict], amounts: list) -> list[dict]:
    """Each segment's share of revenue (ai117, 022): the share the read gives, else its revenue over the total of the segments listed when
    every segment states one revenue amount (the share is then of the listed segments, said in "share_of"). With no share either way it stays
    empty, and a table with no share in any row has no share column."""
    if segs and all(s.get("share_pct") is None for s in segs) and len(segs) >= 2 and all(a is not None for a in amounts):
        total = sum(amounts)
        if total > 0:
            return [{**s, "share_pct": round(a / total * 100, 1), "share_of": "listed segments"} for s, a in zip(segs, amounts)]
    return segs


def share_head(business: dict | None, lender: bool) -> str | None:
    """rel225 (HDFC Bank's loan mix, "share is of AUM mix" in its own small print, under the heading "Share of revenue"): the heading of a split's
    share column by what its shares are of, the deck's own reading of it (company_engine/figures/segments.share_of); None without a share."""
    segs = [s for s in (business or {}).get("segments") or [] if isinstance(s, dict)]
    if not any(s.get("share_pct") is not None for s in segs):
        return None
    if any(s.get("share_of") for s in segs):
        return "Share of listed segments"
    from .company_engine.docs.sections.segments import SHARE_WORDS
    from .company_engine.figures.segments import share_of
    return f"Share of {SHARE_WORDS[share_of(segs, 'banks' if lender else '')][0]}"


def clean_business(d: dict) -> dict:
    segs, amounts = [], []
    for s in (d.get("segments") or [])[:6]:
        if isinstance(s, dict) and str(s.get("name") or "").strip():
            segs.append({"name": str(s["name"])[:80], "share_pct": _num(s.get("share_pct")), "what": _plain(s.get("what"), 200)})
            amounts.append(_amount(s.get("revenue")))
    segs = fill_shares(segs, amounts)
    basis = str(d.get("revenue_basis") or "").strip().lower()
    basis = basis if basis in ("gross", "net") else None
    return {"revenue_basis": basis, "revenue_basis_note": REVENUE_BASIS.get(basis), "summary": _plain(d.get("summary"), 700), "segments": segs, "customers": _plain(d.get("customers"), 300),
            "drivers": _clip(d.get("drivers"), 5, plain=True), "strengths": _clip(d.get("strengths"), 5, plain=True),
            "risks": _clip(d.get("risks"), 5)}     # a risk is said as one ("could pressure margins"): kept as the filing words it


def _with_unit(v) -> str | None:
    """An amount or size only if it says what it is ("Rs 945 crore", "400 beds"); a bare "945" or "%70" is dropped."""
    t = str(v or "").strip()[:80]
    return in_billions(t) if re.search(r"[A-Za-z₹]{2,}|₹", t) and re.search(r"\d", t) else None


PAST = re.compile(r"\b(?:grew|rose|increased|declined|fell|was|were|reported|recorded|stood at|achieved)\b", re.I)
FUTURE = re.compile(r"\b(?:will|expect|expects|expected to|target|targets|plan|plans|aim|aims|guid|going forward|outlook|"
                    r"next|anticipate|should|would|intend|by fy|by 20)", re.I)


_MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august", "september",
                                       "october", "november", "december"), 1)}
_MONTH_RX = re.compile(r"\b(?:in|during|by|until|before|end of|through)\s+(" + "|".join(_MONTHS) + r")(?:\s*,?\s+(20\d\d))?\b", re.I)
_FY_RX = re.compile(r"\b(FY|fiscal(?: year)?)\s*'?(20\d\d|\d\d)(?:\s*[-–/]\s*(\d\d))?\b", re.I)
_YEAR_RX = re.compile(r"\b(?:by|in|during|until|through|for|before)\s+(?:the end of\s+|calendar\s+|year\s+)?(20\d\d)\b", re.I)


def _month_end(y: int, m: int) -> date:
    return date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)


def period_passed(text: str, said_on: date | None, today: date) -> bool:
    """True when every period a statement names has clearly ended before today: "in October" said in October 2023, "FY24"
    after March 2024, "by 2025" in 2026. A period that can't be placed (a month with no year and no date said on) is not
    passed: the statement is kept, with its date."""
    ends: list[date | None] = []
    for m in _MONTH_RX.finditer(text):
        month = _MONTHS[m.group(1).lower()]
        year = int(m.group(2)) if m.group(2) else (said_on.year + (month < said_on.month) if said_on else None)
        ends.append(_month_end(year, month) if year else None)
    for m in _FY_RX.finditer(text):
        y = m.group(2)
        if m.group(3):                                   # FY 2023-24: ends 31 March 2024
            y = 2000 + int(m.group(3))
        else:
            y = int(y) if len(y) == 4 else 2000 + int(y)
        # an Indian "FY" ends 31 March of its year; any other fiscal year ends by 31 December of it
        ends.append(date(y, 3, 31) if m.group(1).upper() == "FY" else date(y, 12, 31))
    for m in _YEAR_RX.finditer(text):
        ends.append(date(int(m.group(1)), 12, 31))
    return bool(ends) and all(e is not None and e < today for e in ends)


OLD_SAYING_DAYS = 548          # about a year and a half


def _said_on(label) -> date | None:
    try:
        return date.fromisoformat(str((label or {}).get("at") or "")[:10])
    except ValueError:
        return None


def _too_old(label, day: date) -> bool:
    said = _said_on(label)
    return bool(said) and (day - said).days > OLD_SAYING_DAYS


def clean_plans(d: dict, labels: dict, texts: dict | None = None, today: date | None = None) -> dict:
    def src(v):
        return labels.get(str(v or "").strip().upper())
    capex = []
    day = today or ist_now().date()
    # a plan or outlook said more than a year and a half ago is not told as current: "5G rollout … under way" from a
    # 28 Oct 2023 call, read in Oct 2026, is a past statement (R53-004), and an "unclear" one from then is history,
    # not a plan (R54-014). Both go.
    def old(label):
        return _too_old(label, day)
    for c in (d.get("capex") or [])[:8]:
        if isinstance(c, dict) and str(c.get("what") or "").strip() and _real(c, texts) and not old(src(c.get("source"))):
            status = str(c.get("status") or "unclear").lower()
            capex.append({"what": str(c["what"])[:200], "amount": _with_unit(c.get("amount")), "size": _with_unit(c.get("size")),
                          "timeline": (str(c["timeline"])[:80] if c.get("timeline") else None),
                          "status": status if status in ("planned", "under way", "done", "unclear") else "unclear",
                          "quote": str(c.get("quote") or "")[:300], "source": src(c.get("source"))})
    outlook = []
    for o in (d.get("outlook") or [])[:6]:
        said = f"{o.get('statement') or ''} {o.get('quote') or ''}" if isinstance(o, dict) else ""
        if PAST.search(said) and not FUTURE.search(said):
            continue                       # a result already reported, not an outlook
        if isinstance(o, dict) and period_passed(said, _said_on(src(o.get("source"))), today or ist_now().date()):
            continue                       # its stated period has ended: not an outlook any more (R29C-005)
        if isinstance(o, dict) and old(src(o.get("source"))):
            continue                       # said so long ago it is no longer an outlook (R53-004)
        if isinstance(o, dict) and str(o.get("statement") or "").strip() and _real(o, texts):
            outlook.append({"statement": str(o["statement"])[:240], "quote": str(o.get("quote") or "")[:300], "source": src(o.get("source"))})
    return {"capex": capex, "outlook": outlook}


MIN_CHARS = 2500              # less than this is a cover letter or an intimation, not the document itself
MAX_TRIES = 8                 # documents downloaded at most per read, looking for real ones


def readable(docs_api, candidates: list[dict], need: int, problems: list[str], hosts: tuple[str, ...] = ()) -> list[tuple[dict, str]]:
    """The first `need` candidates whose PDF holds real text. Exchange filings often attach only a one-page letter
    under a "presentation" or "transcript" subject, saying the document is on the company's website. A PDF link in
    the letter is followed (on whatever site the company's own filing names, still only public addresses); a link to
    an investor web page is opened and its matching PDF tried. A letter with no link (or a dead one) sends us to the
    company's own investor pages, for a PDF of that kind naming the same quarter. Other letters are skipped."""
    out, short, notes, seen, site = [], 0, [], set(), {}
    for d in candidates[:max(MAX_TRIES, need * 2)]:
        if len(out) >= need:
            break
        try:
            text = docs_api.text(d["url"])
        except Exception as e:
            problems.append(unread(d["title"], e))
            continue
        if len(text) >= MIN_CHARS:
            out.append((d, text))
            continue
        got, tried = _follow(docs_api, d, text, hosts, seen, notes)
        if not got and hosts:                # no link, or the link failed: look on the company's investor pages
            got = _from_site(docs_api, d, hosts, seen, site)
        if got:
            out.append(got)
        else:
            short += 1
            if not tried:
                what = ("a scanned page with no readable text" if not text.strip()
                        else f"a {len(text):,}-character letter with no link to the document")
                where = ", and no matching document was found on the company's investor pages" if hosts else ""
                notes.append(f"{d['at'][:10]}: {what}{where}")
    if short and len(out) < need:
        problems.append(f"{short} filing{'s' if short > 1 else ''} held only a short letter, not the document itself")
        problems += notes[:4]
    return out


def _follow(docs_api, d: dict, letter: str, hosts: tuple[str, ...], seen: set, notes: list[str]):
    """The document a short letter points to: its PDF links first, then PDFs on the web pages it links to."""
    from .docs import host_of, page_pdfs, web_links

    def named(url):                  # the company's own filing names this site, so it may be read
        h = host_of(url)
        return hosts + ((h,) if h else ())

    def attempt(link, via_page=None):
        seen.add(link)
        try:
            full = docs_api.text(link, extra_hosts=named(via_page or link) + named(link))
        except Exception as e:
            # the reason, not the address: that goes to the log (R96)
            print(f"deep dive: {d['at'][:10]}: {link[:200]}: {str(e)[:200]}")
            notes.append(f"{d['at'][:10]}: the letter links to a document on the company's website, which couldn't be read ({_plain_err(e)})")
            return None
        if len(full) >= MIN_CHARS:
            return ({**d, "url": link, "via": d["url"]}, full)
        return None

    from .docs import KIND_WORDS
    words = KIND_WORDS.get(d.get("kind") or "")
    pdfs = [u for u in pdf_links(letter) if u not in seen]
    if words:                        # a letter may link the annual report too: the transcript or deck first
        pdfs.sort(key=lambda u: 0 if words.search(u) else 1)
    pdfs = pdfs[:3]
    for link in pdfs:
        got = attempt(link)
        if got:
            return got, True
    pages = [u for u in web_links(letter) if u not in seen][:2]
    for page in pages:
        seen.add(page)
        if not hasattr(docs_api, "page"):
            continue
        try:
            html = docs_api.page(page, extra_hosts=named(page))
        except Exception as e:
            print(f"deep dive: {d['at'][:10]}: {page[:200]}: {str(e)[:200]}")
            notes.append(f"{d['at'][:10]}: the letter points to a page on the company's website, which couldn't be opened ({_plain_err(e)})")
            continue
        found = [u for u in page_pdfs(html, page, d.get("kind")) if u not in seen][:2]
        if not found:
            print(f"deep dive: {d['at'][:10]}: no matching PDF on {page[:200]}")
            notes.append(f"{d['at'][:10]}: the company's web page it points to doesn't list the document")
        for link in found:
            got = attempt(link, via_page=page)
            if got:
                return got, True
    return None, bool(pdfs or pages)


def unread(title: str, e, what: str = "couldn't be opened") -> str:
    """A document that couldn't be read, in words a reader can use; the raw error goes to the server log (R96: a customer
    saw "the letter links to https://…, which couldn't be read (The document is too large to read here.)")."""
    print(f"deep dive: {str(title)[:60]}: {str(e)[:200]}")
    return f"{str(title)[:60]}: {what}"


_URL = re.compile(r"https?://\S+")


def _plain_err(e) -> str:
    """An error's own words without web addresses ("The document is too large to read here.")."""
    return _URL.sub("the source", str(e)).strip()[:90].rstrip(".")


def customer_problems(lines) -> list[str]:
    """The skipped-document lines a reader sees: no web addresses (those are for the log). Also tidies lines stored
    before R96 ("the letter links to https://…pdf, which couldn't be read")."""
    return [_URL.sub("the company's website", str(x)) for x in lines or []]


QUARTER_ENDS = ((3, 31), (6, 30), (9, 30), (12, 31))
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
               "november", "december")
SITE_PAGES = 6                # web pages opened per read, looking for the company's investor pages
SECTION_WORDS = re.compile(r"investor|financial|result|earning|quarter|analyst|presentation|transcript|con-?call|"
                           r"disclosure|shareholder", re.I)


def period_tokens(at: str) -> list[str]:
    """Words a file name or link label uses for the quarter a filing on `at` reports (Indian financial year), squeezed
    to letters and digits: a filing in Nov 2025 → q2fy26, q2fy2026, sep2025, november2025, 202511…"""
    from datetime import date, timedelta
    filed = date.fromisoformat(at[:10])
    ref = filed - timedelta(days=20)                  # calls come 2 to 8 weeks after the quarter; the filing soon after
    end = max(date(y, m, d) for y in (ref.year - 1, ref.year) for m, d in QUARTER_ENDS if date(y, m, d) <= ref)
    q = {6: 1, 9: 2, 12: 3, 3: 4}[end.month]
    fy = end.year + (1 if end.month >= 4 else 0)
    yy, yyyy = f"{fy % 100:02d}", str(fy)
    out = [f"q{q}fy{yy}", f"q{q}fy{yyyy}", f"fy{yy}q{q}", f"fy{yyyy}q{q}", f"{q}qfy{yy}"]
    for d in (end, filed):
        out += [f"{MONTHS[d.month - 1]}{d.year}", f"{MONTH_NAMES[d.month - 1]}{d.year}", f"{d.year}{d.month:02d}",
                f"{MONTHS[d.month - 1]}{d.year % 100:02d}"]
    return list(dict.fromkeys(out))


def _squeeze(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _from_site(docs_api, d: dict, hosts: tuple[str, ...], seen: set, site: dict):
    """The document on the company's own investor pages: a PDF of the filing's kind that names the same quarter.
    `site` carries what this read has already fetched, so several letters share the page budget."""
    from .docs import HREF, KIND_WORDS, host_of
    if not hasattr(docs_api, "page") or not d.get("at"):
        return None
    tokens = period_tokens(d["at"])
    words = KIND_WORDS.get(d.get("kind") or "")

    def ours(url):
        h = host_of(url) or ""
        return url.startswith("https://") and any(h == x or h.endswith("." + x) for x in hosts)

    def fetch(url):
        if url in site:
            return site[url]
        if site.setdefault("_opened", 0) >= SITE_PAGES:
            return None
        site["_opened"] += 1
        try:
            html = docs_api.page(url, extra_hosts=hosts)
        except Exception:
            html = None
        site[url] = html
        return html

    def links(html, base):
        import httpx
        for href, label in HREF.findall(html or ""):
            try:
                url = str(httpx.URL(base).join(href.strip())).split("#")[0]
            except Exception:
                continue
            yield url, f"{url} {re.sub(r'<[^>]+>', ' ', label)}"

    def matching(html, base):
        found = []
        for url, text in links(html, base):
            if not url.lower().endswith(".pdf") or not ours(url) or url in seen:
                continue
            flat = _squeeze(text)
            if any(t in flat for t in tokens) and (not words or words.search(text)):
                found.append(url)
        return list(dict.fromkeys(found))

    if "_investor" not in site:                       # the investor pages: from the home page's links, else the usual paths
        pages = []
        for host in hosts:
            for root in (f"https://www.{host}/", f"https://{host}/"):
                html = fetch(root)
                if html is None:
                    continue
                pages += [u for u, t in links(html, root) if ours(u) and re.search(r"investor", t, re.I)
                          and not u.lower().endswith(".pdf")]
                if not pages:
                    pages += [root + "investors", root + "investor-relations"]
                break
        site["_investor"] = list(dict.fromkeys(pages))[:3]
    for page in site["_investor"]:
        html = fetch(page)
        if html is None:
            continue
        found = matching(html, page)
        if not found:                                 # one level down: the results, presentations or transcripts page
            subs = [u for u, t in links(html, page) if ours(u) and u != page and not u.lower().endswith(".pdf")
                    and (words.search(t) if words else SECTION_WORDS.search(t))][:2]
            for sub in subs:
                found += matching(fetch(sub) or "", sub)
        for link in found[:2]:
            seen.add(link)
            try:
                text = docs_api.text(link, extra_hosts=hosts)
            except Exception:
                continue
            if len(text) >= MIN_CHARS:
                return ({**d, "url": link, "via": d["url"], "found_on": page}, text)
    return None


def _spread(docs: list[dict], n: int) -> list[dict]:
    """The newest document first, then the rest spread back over the period (a read over five years sees each part)."""
    docs = sorted(docs, key=lambda d: d["at"], reverse=True)
    if len(docs) <= n * 2:
        return docs
    picked = [docs[round(i * (len(docs) - 1) / (n - 1))] for i in range(n)] if n > 1 else docs[:1]
    return picked + [d for d in docs if d not in picked]          # the others stand by in case one can't be read


def _excerpts(pairs: list[tuple[dict, str]], words: list[str], per_doc: int, start: int = 1) -> tuple[str, dict, dict]:
    """Labelled excerpts S1, S2… for the AI, the label → document map, and label → full text (to check quotes).
    Transcripts are long and repetitive, so their richest passages are picked; presentations are read in order."""
    parts, labels, texts = [], {}, {}
    for n, (d, text) in enumerate(pairs, start):
        label = f"S{n}"
        labels[label] = {"title": d["title"], "at": d["at"], "url": d["url"], "kind": d["kind"]}
        texts[label] = text
        cut = (ranked_windows(text, words, limit=per_doc) if d["kind"] in ("transcript", "annual_report")   # long: the richest parts
               else windows(text, words, limit=per_doc))
        parts.append(f"[{label}] {d['kind']} filed {d['at'][:10]}: {d['title']}\n{cut}")
    return "\n\n".join(parts), labels, texts


def _parse(raw: str, keys: tuple[str, ...]) -> dict:
    """The reply's JSON, or the complete items of each list if the reply was cut off."""
    try:
        return extract_json(raw)
    except AIError:
        got = {k: salvage_items(raw, k) for k in keys}
        if not any(got.values()):
            raise
        return got


def read(symbol: str, name: str, about: str, docs_list: list[dict], docs_api, ai, kpis: dict | None = None,
         hosts: tuple[str, ...] = (), years: int = 2) -> dict:
    """Both document reads for one company. `ai` is (gemini, anthropic) for the provider chain; `hosts` the company's
    own website, where filings often point for the full document."""
    out = {"business": None, "plans": None, "problems": [], "read": []}
    pres = readable(docs_api, [d for d in docs_list if d["kind"] == "presentation"], 1, out["problems"], hosts)
    calls = {1: 1, 2: 2, 3: 3}.get(years, 4)          # more years back: more calls read for the plans and outlook
    trans = readable(docs_api, _spread([d for d in docs_list if d["kind"] == "transcript"], calls), calls, out["problems"], hosts)
    kpis = kpis or {}
    want = kpis.get("measures") or []
    head = (f"COMPANY: {name} ({symbol}, NSE)\nPROFILE: {about[:1200]}\n"
            f"INDUSTRY MEASURES ({kpis.get('label') or 'this company'}): {'; '.join(want)}\n\nEXCERPTS:\n")
    words = BUSINESS_WORDS + [re.escape(w.split(" (")[0]) for w in want if not w.startswith("The operating")]
    text, labels, texts = _excerpts(pres, words, 14000)
    if want and trans:     # calls often state the operating measures the deck leaves out
        mtext, mlabels, mtexts = _excerpts(trans, [re.escape(w.split(" (")[0]) for w in want if not w.startswith("The operating")] or [r"\d"],
                                           6000, start=len(labels) + 1)
        text, labels, texts = (text + "\n\n" + mtext).strip(), {**labels, **mlabels}, {**texts, **mtexts}
    if text or about:
        raw = complete(BUSINESS, head + (text or "(no presentation available)"), gemini=ai[0], anthropic=ai[1], max_tokens=2000, kind="long")
        parsed = _parse(raw, ("segments", "measures"))
        out["business"] = clean_business(parsed)
        out["business"]["measures"] = clean_measures(parsed, labels, texts)
        out["business"]["industry"] = kpis.get("label")
        out["business"]["sources"] = list(labels.values())
    text, labels, texts = _excerpts(pres + trans, PLAN_WORDS, 11000 if calls <= 2 else 8000)
    if text:
        raw = complete(PLANS, head + text, gemini=ai[0], anthropic=ai[1], max_tokens=2500, kind="long")
        out["plans"] = clean_plans(_parse(raw, ("capex", "outlook")), labels, texts)
        out["plans"]["sources"] = list(labels.values())
    out["read"] = [{"kind": d["kind"], "at": d["at"], "title": d["title"]} for d, _ in pres + trans]
    return out


# ---------- stored reads ----------
def _key(symbol: str) -> str:
    return f"deep:v3:{symbol}"        # v3: rupee sign fixed, unit-checked amounts, company-site documents


def stored(symbol: str) -> dict | None:
    return stored_from(db.get_setting(_key(symbol)))


def stored_from(raw: str | None) -> dict | None:
    """The stored read from its text (`stored`; many companies' texts read in one call: db.get_settings)."""
    try:
        v = json.loads(raw or "null")
    except (ValueError, TypeError):
        return None
    return tidy(v) if isinstance(v, dict) and v.get("at") else None


def tidy(reads: dict) -> dict:
    """Stored reads as they'd be cleaned today: a read saved before a formatting fix (e.g. "$215,938 million") still
    shows the amount in the unit people use ("$215.9 billion"), and one saved before the advice filter loses its advice
    wording as a new read would (summary, segments, customers, drivers, strengths; risks keep the filing's own words).
    The amounts themselves never change."""
    b, p = reads.get("business"), reads.get("plans")
    if isinstance(b, dict):
        for k, n in (("summary", 700), ("customers", 300)):
            if isinstance(b.get(k), str):
                b[k] = _plain(b[k], n)
        if isinstance(b.get("segments"), list):
            b["segments"] = [{**s, "what": _plain(s.get("what"), 200)} if isinstance(s, dict) and isinstance(s.get("what"), str) else s
                             for s in b["segments"]]
        for k in ("drivers", "strengths"):
            if isinstance(b.get(k), list):
                b[k] = _clip(b[k], 5, plain=True)
    if isinstance(b, dict) and isinstance(b.get("measures"), list):
        b["measures"] = [{**m, "value": in_billions(m.get("value"))} if isinstance(m, dict) else m for m in b["measures"]]
    if isinstance(p, dict) and isinstance(p.get("capex"), list):
        p["capex"] = [{**c, "amount": in_billions(c.get("amount")), "size": in_billions(c.get("size"))}
                      if isinstance(c, dict) else c for c in p["capex"]]
    if isinstance(p, dict):
        # a read saved before the age rule, or one that has aged since, is told as a new read would be (R53-004)
        day = ist_now().date()
        if isinstance(p.get("capex"), list):
            p["capex"] = [c for c in p["capex"] if not (isinstance(c, dict) and _too_old(c.get("source"), day))]
        if isinstance(p.get("outlook"), list):
            p["outlook"] = [o for o in p["outlook"] if not (isinstance(o, dict) and _too_old(o.get("source"), day))]
    return reads


def store(symbol: str, reads: dict) -> dict:
    v = {**reads, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "ts": time.time()}
    db.set_setting(_key(symbol), json.dumps(v, ensure_ascii=False))
    return v


def fresh(v: dict | None) -> bool:
    return bool(v) and time.time() - float(v.get("ts") or 0) < KEEP


RESULTS_KINDS = ("presentation", "transcript", "earnings_release")
# a read is flagged stale the day newer results are filed (so inside the 3 days the review asks for) and is written again on the next request
# for it: never an always-on loop


def newer_results(v: dict | None, docs: list[dict] | None) -> str | None:
    """The day of the newest results document (a results presentation, call transcript or earnings release) filed after a read was
    written, or None (ai117, 022: RELIANCE read on 8 Oct from the July deck, its Q2 results out on 30 Oct)."""
    if not v:
        return None
    wrote = str(v.get("at") or "")[:10]
    days = [str(d.get("at") or "")[:10] for d in docs or [] if d.get("kind") in RESULTS_KINDS]
    later = [x for x in days if x and wrote and x > wrote]
    return max(later) if later else None


def current(v: dict | None, docs: list[dict] | None) -> bool:
    """A read still to be served as it is: kept under a week and no newer results document filed since it was written."""
    return fresh(v) and newer_results(v, docs) is None


# ---------- US companies: the 10-K and earnings releases filed with the SEC ----------
BUSINESS_US = BUSINESS.replace("an Indian listed company", "a US listed company").replace(
    "from its own investor presentation and filings", "from its annual report (10-K) filed with the SEC").replace("Q1 FY27", "Q2 2026")
PLANS_US = PLANS.replace("an Indian listed company's management stated, from its investor\npresentation and earnings-call transcripts",
                         "a US listed company's management stated, from its annual report (10-K) and\nearnings releases").replace(
    "e.g. Rs 1,200 crore", "e.g. $1.2 billion").replace(
    'put rupees in "amount" (always with "Rs" and "crore" or "lakh")', 'put dollars in "amount" (always with "$" and "million" or "billion")')
PLAN_WORDS_US = [r"capital expenditures?", r"capex", r"capital investments?", r"expansion", r"new (?:facilit|plant|store)",
                 r"capacity", r"guidance", r"outlook", r"we expect", r"expects?", r"anticipate", r"fiscal (?:year )?20\d\d",
                 r"liquidity and capital resources", r"growth"]


def read_us(symbol: str, name: str, about: str, docs_list: list[dict], sec_api, ai, kpis: dict | None = None,
            years: int = 2) -> dict:
    """Both reads for a US company: the business, risks and measures from the latest 10-K; plans and outlook from the
    10-K's discussion and the latest earnings releases (US call transcripts aren't filed with the SEC)."""
    out = {"business": None, "plans": None, "problems": [], "read": []}
    pairs: list[tuple[dict, str]] = []
    annual = next((d for d in docs_list if d["kind"] == "annual_report"), None)
    for d, fn in ([(annual, lambda x: (x["url"], sec_api.annual(x)))] if annual else []) + \
                 [(d, sec_api.release_doc) for d in _spread([x for x in docs_list if x["kind"] == "earnings_release"],
                                                            {1: 1, 2: 2, 3: 3}.get(years, 4))[:{1: 1, 2: 2, 3: 3}.get(years, 4)]]:
        try:
            url, text = fn(d)
            d = {**d, "url": url}                    # the release itself, not the 8-K's cover page
        except Exception as e:
            out["problems"].append(unread(d["title"], e))
            continue
        if len(text) >= MIN_CHARS:
            pairs.append((d, text))
    if not annual:
        out["problems"].append("No annual report (10-K) filed in the last two years")
    kpis = kpis or {}
    want = kpis.get("measures") or []
    head = (f"COMPANY: {name} ({symbol}, US)\nPROFILE: {about[:1200]}\n"
            f"INDUSTRY MEASURES ({kpis.get('label') or 'this company'}): {'; '.join(want)}\n\nEXCERPTS:\n")
    first = [p for p in pairs if p[0]["kind"] == "annual_report"]
    words = BUSINESS_WORDS + [r"we (?:design|make|sell|provide|offer|operate)", r"risk"] + \
        [re.escape(w.split(" (")[0]) for w in want if not w.startswith("The operating")]
    text, labels, texts = _excerpts(first, words, 16000)
    if text or about:
        raw = complete(BUSINESS_US, head + (text or "(no annual report available)"), gemini=ai[0], anthropic=ai[1], max_tokens=2000, kind="long")
        parsed = _parse(raw, ("segments", "measures"))
        out["business"] = clean_business(parsed)
        out["business"]["measures"] = clean_measures(parsed, labels, texts)
        out["business"]["industry"] = kpis.get("label")
        out["business"]["sources"] = list(labels.values())
    text, labels, texts = _excerpts(pairs, PLAN_WORDS_US, 12000)
    if text:
        raw = complete(PLANS_US, head + text, gemini=ai[0], anthropic=ai[1], max_tokens=2500, kind="long")
        out["plans"] = clean_plans(_parse(raw, ("capex", "outlook")), labels, texts)
        out["plans"]["sources"] = list(labels.values())
    out["read"] = [{"kind": d["kind"], "at": d["at"], "title": d["title"]} for d, _ in pairs]
    return out
