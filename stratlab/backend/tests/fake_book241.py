"""Release 241: a whole monthly portfolio in the SEBI format, for the tests and the browser tests' fake world. The listed Indian shares are
the trimmed real copy's own lines (tests/fixtures/mf207), never edited; every other line under them is made up, sized so that the whole comes
to the sheet's grand total as a real file's does."""
import re

from app import mf_portfolio as P
from app import xlsx_write
from tests import fake_mf207

# (heading, name, ISIN, industry or rating, quantity, % of the fund, yield) of the made-up lines
FOREIGN = [("Alphabet Inc A", "US02079K3059", "Computer Software ##", 1889757, 0.0319, None), ("Microsoft Corp", "US5949181045", "Computer Software ##", 421375, 0.0117, None)]
TRUSTS = [("Embassy Office Parks REIT", "INE041025011", "Realty", 83312247, 0.0217, None), ("Cube Highways Trust - InvIT", "INE0NR623014", "Transport Infrastructure", 3289473, 0.0098, None)]
BONDS = [("7.35% Exim Bank (27/07/2028)", "INE514E08GE8", "CRISIL AAA", 1000, 0.0412, 0.0823), ("8.95% Persistent Systems Limited 2028", "INE262H08018", "CRISIL AA+", 500, 0.021, 0.0891)]
GOVT = [("6.90% GOI 15042065", "IN0020250018", "Sovereign", 5500000, 0.0302, 0.0785), ("7.70% SGS Andhra Pradesh (06/12/2029)", "IN1020230620", "Sovereign", 1000000, 0.0115, 0.0762)]
MONEY = [("TREPS / Reverse Repo Investments", "", "", None, 0.0588, 0.0561), ("Canara Bank (18/12/2026)", "INE476A16F78", "CRISIL A1+", 2000, 0.0126, 0.0686),
         ("REC Limited (20/01/2027)", "INE020B14755", "CRISIL A1+", 2000, 0.0106, 0.0771), ("364 Days Tbill (MD 15/01/2027)", "IN002025Z419", "Sovereign", 20500000, 0.0113, 0.0562)]
METAL = [("GOLD PHYSICAL", "", "Precious Metals", 5110, 0.0144, None)]
UNITS = [("Parag Parikh Liquid Fund - Direct Plan - Growth", "INF879O01068", "", 3611460.964, 0.0036, None)]


def sheet(rows: list[list[str]], october: bool = False) -> list[list]:
    """The trimmed sheet's rows with everything else a real file has added, adding up to its own grand total."""
    head = next(i for i, r in enumerate(rows) if "ISIN" in r)
    end = next(i for i, r in enumerate(rows) if len(r) > 1 and r[1] == "GRAND TOTAL")
    na = float(rows[end][5])
    shares = [r for r in rows[head + 1:end] if len(r) > 2 and r[2].startswith("INE")]
    num = lambda s: float(s) if re.fullmatch(r"-?[\d.]+", str(s)) else s     # noqa: E731
    out: list[list] = [list(r) for r in rows[:head + 3]] + [[num(c) for c in r] for r in shares]
    total = lambda v: ["", "Sub Total", "", "", "", v, round(v / na, 6)]     # noqa: E731
    out += [total(sum(float(r[5]) for r in shares)), ["", "(c) Unlisted", "", "", "", "NIL", "NIL"]]
    left = na - sum(float(r[5]) for r in shares)

    def block(heading: str, lines: list[tuple]):
        nonlocal left
        out.append(["", heading])
        for name, isin, note, qty, pct, y in lines:
            if october and name.startswith("REC Limited"):
                continue                                              # bought in November
            qty = qty and (qty / 2 if october and name.startswith("6.90% GOI") else qty)
            v = round(na * pct, 2)
            left -= v
            out.append(["X01", name, isin, note, qty or "", v, pct, y or ""])
        out.append(total(sum(r[5] for r in out[-len(lines):] if isinstance(r[5] if len(r) > 5 else None, float) and r[0] == "X01")))
    block("Equity & Equity related Foreign Investments", FOREIGN)
    block("Real Estate Investment Trusts and InvITs", TRUSTS)
    block("Bonds & Debentures", BONDS)
    block("Government Securities", GOVT)
    block("Money Market Instruments", MONEY)
    block("Commodities", METAL)
    block("Mutual Fund Units", UNITS)
    out.append(["", "Net Receivables / (Payables)", "", "", "", round(left, 2), round(left / na, 6)])
    out.append(["", "GRAND TOTAL", "", "", "", na, 1])
    out += [[], ["", "Derivatives"], ["", "Name of the Instrument", "", "Long / (Short)", "Quantity", "Market value (Rs. in Lakhs)", "% to Net Assets"],
            ["", "Maruti Suzuki India Limited DEC26 Future", "", "Short", -120000, round(-na * 0.0061, 2), -0.0061],
            [], ["", "Notes:"], ["", "Total value and percentage of illiquid equity shares", "Nil"],
            ["", "Portfolio Turnover Ratio (Excluding Equity Arbitrage): 19.94"],
            ["", "Average Maturity: 2.4 years"], ["", "Macaulay Duration (years)", 1.92], ["", "Annualised Portfolio YTM", 0.0731],
            ["", "Outstanding exposure in derivative instruments: Rs. (98,552.87) Lakhs"],
            ["", "Total Dividend (Net) declared during the month: NIL"],
            ["", "Plan / Option", "NAV per unit", "NAV per unit"],
            ["", "", "October 1, 2026" if october else "October 31, 2026", "October 31, 2026" if october else "November 30, 2026"],
            ["", "Direct Plan - Growth", 89.2332, 97.7858], ["", "Regular Plan - Growth", 81.227, 88.9662],
            [], ["", "A. Hedging Positions through Futures"],
            ["", "Underlying", "Long / Short", "Futures Price when purchased", "Current price of the contract", "Margin maintained in Rs. Lakhs"],
            ["", "Maruti Suzuki India Limited", "Short", 16250.5, 15980.0, 4120.5]]
    return out


def ppfas(day: str) -> bytes:
    raw = (fake_mf207.FIX / f"ppfas_{day}.xlsx").read_bytes()
    return xlsx_write.workbook([(n, sheet(rows, day.startswith("2026-10")), [8, 60, 16]) for n, rows in P.workbook_sheets(raw)])


def fetch(url: str, payload=None) -> bytes:
    """fake_mf207's answers, with PPFAS's files whole."""
    m = re.search(r"amc\.ppfas\.com/downloads/.*(october|november)", url, re.I)
    if m:
        return ppfas("2026-10-31" if m.group(1).lower() == "october" else "2026-11-30")
    return fake_mf207.fetch(url, payload)


def nav_history(code: str, start: str, end: str) -> dict:
    """The industry body's NAV history service (money_mf_behaviour.fetch_json): made-up daily NAVs of the Flexi Cap fund's direct growth
    plan, ending at the NAV the trimmed daily file gives it; every other scheme as fake_mf_history answers it."""
    from datetime import date, timedelta
    from tests import fake_mf_history as H
    if code != "122639":
        return H.fetch(code, start, end)
    last, d, out = date(2026, 12, 22), max(date(2013, 5, 28), date.fromisoformat(start)), []
    while d <= min(last, date.fromisoformat(end)):
        if d.weekday() < 5:
            n = (last - d).days
            out.append((d.isoformat(), round(96.2368 * 0.99955 ** n * (1 + 0.03 * (n % 260) / 260), 4)))
        d += timedelta(days=1)
    return H.answer(out, "Parag Parikh Flexi Cap Fund - Direct Plan - Growth")
