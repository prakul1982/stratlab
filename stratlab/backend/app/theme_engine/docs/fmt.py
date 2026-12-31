"""F: the one formatter every surface prints with (plan 3.3: deck _cr, cap_inr, _pc, _pcw, _chg, _times, _pts, _day, _month, money and the
page's themeFormat.ts move here). The same value prints the same string on the page, in the analysis deck and in the guide (C2).

Rules (the owner's, plan release 2 builder B):
- 1 decimal for % and x; a half rounds up (as the browser's toFixed and v1's f1), never Python's half-to-even of the float;
- an EBITDA margin filed in whole points prints whole ("13%", never "13.0%"); a median of whole points keeps its half ("16.5%");
- rupee amounts in crore: "₹4,512 cr" below 1 lakh crore, "₹2.34 lakh cr" from it (no Indian digit grouping is ever printed: below a
  lakh the two groupings agree); dollar amounts in million: "$450 m", "$12.3 bn", "$1.23 tn";
- dates "11 Dec 2026", periods "Sep 2026";
- a figure that is not a plain value prints its state, never a number: n.m. (not meaningful), n.a. (not applicable), n.c. (not comparable),
  "–" (not stored), "few" (a median of fewer than three companies: polish171);
  a figure our checks flag prints as any other, with no symbol (Release 230): why is said in words (figures/marks);
- one minus sign, the real one ("−"); a value that rounds to zero has no sign.
Nothing here reads a model: docs/refs.py resolves an id to (value, kind) and calls `show`."""
from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

MINUS = "−"
DASH = "–"
TOO_FEW = "few"               # polish171: a median of fewer than three companies (docs/refs.MEDIAN_MIN_N), never printed as a number
STATE_TEXT = {"not_meaningful": "n.m.", "n.a.": "n.a.", "not_comparable": "n.c.", "unavailable": DASH, "too_few": TOO_FEW}
LAKH = 1e5                                   # crore in a lakh crore

# what a metric is, for printing: pct (12.3%), chg (+12.3%), x (2.4x), amt (₹ / $), count (12), pts (+1.2 pts)
KIND = {"revenue": "amt", "cap": "amt", "profit": "amt", "other_income": "amt",
        "ebitda": "pct", "net": "pct", "net_all": "pct", "roce": "pct", "roe": "pct", "roa": "pct", "div_yield": "pct", "gnpa": "pct",
        "nnpa": "pct", "nii_assets": "pct", "capex_pct_sales": "pct", "cet1": "pct", "credit_cost": "pct",
        "sales_1y": "chg", "sales_3y": "chg", "sales_5y": "chg", "profit_1y": "chg", "profit_3y": "chg", "profit_5y": "chg",
        "nii_growth": "chg", "deposit_growth": "chg", "advances_growth": "chg", "revenue_1y": "chg", "revenue_3y": "chg",
        "profit_1y_growth": "chg", "quarter_sales_yoy": "chg",
        "pe": "x", "pb": "x", "ev_ebitda": "x", "debt_equity": "x", "debt_ebitda": "x", "cfo_to_profit": "x", "interest_cover": "x"}
LABEL = {"revenue": "Revenue", "cap": "Market value", "profit": "Net profit", "ebitda": "EBITDA margin", "net": "Net margin",
         "net_all": "Net margin (one-offs in)", "roce": "ROCE", "roe": "ROE", "roa": "ROA", "pe": "P/E", "pb": "P/B", "ev_ebitda": "EV/EBITDA",
         "div_yield": "Dividend yield", "debt_equity": "Debt / equity", "debt_ebitda": "Debt / EBITDA", "cfo_to_profit": "Cash from operations / profit",
         "interest_cover": "Interest cover", "sales_1y": "Revenue growth, one year", "sales_3y": "Revenue growth, three years, a year",
         "sales_5y": "Revenue growth, five years, a year", "profit_1y": "Profit growth, one year", "profit_3y": "Profit growth, three years, a year",
         "profit_5y": "Profit growth, five years, a year", "gnpa": "Gross NPA", "nnpa": "Net NPA", "nii_assets": "NII / assets",
         "nii_growth": "NII growth", "deposit_growth": "Deposit growth", "capex_pct_sales": "Capex / revenue", "members": "Companies",
         "revenue_1y": "Revenue growth together, one year", "revenue_3y": "Revenue growth together, three years, a year",
         "quarter_sales": "Quarterly revenue", "cet1": "CET1 ratio", "credit_cost": "Credit cost", "roa_": "Return on assets",
         "debt_equity_above_1": "Debt above equity", "interest_cover_under_2": "Interest cover under two", "pe_losses": "Loss-making",
         "ev_missing": "No EV/EBITDA", "cap_top3": "Three largest, share of market value"}


# the lens KPIs' units (lens/library.UNIT_KIND, the same table): a change, an amount, a whole number ("whole": no decimal) or one decimal
LENS_UNIT_KIND = {"% chg": "chg", "₹ crore": "amt", "$ million": "amt", "days": "whole", "₹ a day": "whole", "₹ a tonne": "whole",
                  "₹ a month": "whole", "₹": "whole", "units": "whole", "count": "whole", "beds": "whole", "rooms": "whole", "MW": "whole",
                  "GWh": "whole", "million": "num", "billion": "num", "million tonnes": "num", "MTPA": "num", "GB a month": "num",
                  "million sq ft": "num", "₹ lakh": "num", "₹ lakh a year": "num", "₹ a seat km": "num", "₹ a km": "num", "₹ a kWh": "num", "₹ a kg": "num",
                  "₹ a sq ft": "whole", "years": "num", "$ a barrel": "num", "mmscmd": "num",
                  "cents": "num2", "$ a gallon": "num2", "$ a share": "num2", "$ an account": "num2", "$": "whole", "$ a day": "whole", "$ a boe": "num2", "$ a pound": "num2", "$ a contract": "num2",
                  "$ a parcel": "num2", "$ a hundredweight": "num2", "$ a night": "whole", "$ a year": "whole", "$ a square foot": "whole", "$ a ton": "whole",
                  "$ an ounce": "whole", "thousand": "num", "thousand tons": "whole", "thousand boe a day": "whole", "thousand barrels a day": "whole",
                  "billion cubic feet a day": "num"}


def label(metric: str) -> str:
    return LABEL.get(metric, metric.replace("_", " ").capitalize())


def kind_of(metric: str, method: str = "", unit: str = "") -> str:
    """How an aggregate or figure of `metric` prints: a count is a count, a share a %, a growth a change."""
    if method == "count":
        return "count"
    if method in ("share",) or metric.endswith("_top3"):
        return "pct"
    if method == "growth":
        return "chg"
    k = KIND.get(metric)
    if k:
        return k
    if unit == "%":
        return "pct"
    if unit == "x":
        return "x"
    if unit in LENS_UNIT_KIND:              # a lens KPI's unit (lens/library.UNIT_KIND): "% chg", "days", "₹ a tonne", "million", ...
        return LENS_UNIT_KIND[unit]
    if unit and unit.startswith("$"):       # int199: a US company's form of a rupee unit ("$ a sq ft") prints as the lens file's form does
        from ..lens.library import rupee_unit
        if rupee_unit(unit) in LENS_UNIT_KIND:
            return LENS_UNIT_KIND[rupee_unit(unit)]
    if unit and ("₹" in unit or "$" in unit or "crore" in unit or "million" in unit):
        return "amt"
    return "num"


def _half_up(v: float, dp: int) -> Decimal:
    return Decimal(repr(float(v))).quantize(Decimal(1).scaleb(-dp), ROUND_HALF_UP)


def _signed(text: str, neg: bool, plus: bool) -> str:
    zero = float(re.sub(r"[^\d.]", "", text) or 0) == 0
    return (MINUS if neg and not zero else "+" if plus and not zero else "") + text


def _group(d: Decimal, dp: int) -> str:
    """Western grouping of thousands (the only grouping printed)."""
    return f"{d:,.{dp}f}"


def pct(v, dp: int = 1, signed: bool = False, whole: bool = False) -> str:
    """12.3%, −4.0% (signed: +12.3%); `whole`: an integral value prints with no decimal (13%)."""
    if v is None:
        return DASH
    d = _half_up(abs(v), dp)
    text = _group(d, dp)
    if whole and d == d.to_integral_value():
        text = _group(d, 0)
    return _signed(text, v < 0, signed) + "%"


def chg(v) -> str:
    return pct(v, signed=True)


def times(v, dp: int = 1) -> str:
    """A multiple to one decimal. rel225 (ITC's debt to equity of 0.03 printed "0.0x"): one below a tenth to two, and one too small for that says so
    ("<0.01x"), never a nil it isn't."""
    if v is None:
        return DASH
    if dp in (1, 2) and 0 < abs(v) < 0.1:          # (two decimals asked for: the comparison's debt ratios, "<0.01x" and not "0.00x", ov r43)
        small = _half_up(abs(v), 2)
        if small == 0:
            return ("\u2212" if v < 0 else "") + "<0.01x"
        if dp == 1 and float(small) < 0.1:                 # one that rounds up to a tenth is a tenth: "0.1x", as those beside it, not "0.10x"
            dp = 2
    return _signed(_group(_half_up(abs(v), dp), dp), v < 0, False) + "x"


def pts(v) -> str:
    """A change in points: +1.2 pts; one that rounds to zero is "0.0 pts"."""
    if v is None:
        return DASH
    return _signed(_group(_half_up(abs(v), 1), 1), v < 0, v > 0) + " pts"


def count(v) -> str:
    if v is None:
        return DASH
    return _group(_half_up(abs(v), 0), 0) if v >= 0 else MINUS + _group(_half_up(abs(v), 0), 0)


def count_in(v) -> str:
    """rel225 (ITC's shareholders read 3,648,989 in the deck and 36,48,989 in the table under it): a count of an Indian company's, a lakh or more, in the
    Indian grouping its readers count in. (An amount in crore is still never grouped so.)"""
    n = str(int(_half_up(abs(v), 0)))
    head, tail = n[:-3], n[-3:]
    while len(head) > 2:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return (MINUS if v < 0 else "") + (f"{head},{tail}" if head else tail)


NIL = "nil"               # ov252: an amount filed as nothing is said so, never "₹0.0 cr" (HDFC Life's interest paid, ITC's borrowings)


def _small(a, v, sign: str, unit: str) -> str:
    """ov r1 (InflaRx: "sales of <EUR 0.1 m"; K G Denim: a net profit of "−<₹0.1 cr"): an amount that rounds to 0.0 to two decimals, as a small multiple
    is; one too small for that in words, for it stands in sentences as often as in tables (a loss keeps the sign's form)."""
    if two := _half_up(a, 2):
        return f"{sign}{_group(two, 2)}{unit}"
    return f"{'<' if v < 0 else 'under '}{sign}0.01{unit}"


def inr_cr(v) -> str:
    """An amount in ₹ crore: "₹4,512 cr", "₹9.5 cr" (under 10), "₹2.34 lakh cr" from 1 lakh crore."""
    if v is None:
        return DASH
    a = abs(v)
    if not a:
        return NIL
    if _half_up(a, 0) >= Decimal(LAKH):
        text = f"₹{_group(_half_up(a / LAKH, 2), 2)} lakh cr"
    elif 0 < a and _half_up(a, 1) == 0:        # (a filed amount that is not nil is never printed as nil)
        text = _small(a, v, "₹", " cr")
    elif a < 10:
        text = f"₹{_group(_half_up(a, 1), 1)} cr"
    else:
        text = f"₹{_group(_half_up(a, 0), 0)} cr"
    return _signed(text, v < 0, False)


def usd_m(v) -> str:
    """An amount in $ million: "$450 m", "$12.3 bn", "$1.23 tn"; under 10 million "$0.4 m", as crore is, never "$0 m" for one that is not nil (the owner,
    December 2026: the Gold miners deck's explorers)."""
    if v is None:
        return DASH
    a = abs(v)
    if not a:
        return NIL
    if _half_up(a, 0) >= 1_000_000:
        text = f"${_group(_half_up(a / 1e6, 2), 2)} tn"
    elif _half_up(a, 0) >= 1000:
        text = f"${_group(_half_up(a / 1000, 1), 1)} bn"
    elif 0 < a and _half_up(a, 1) == 0:
        text = _small(a, v, "$", " m")
    elif 0 < a and _half_up(a, 1) < 10:
        text = f"${_group(_half_up(a, 1), 1)} m"
    else:
        text = f"${_group(_half_up(a, 0), 0)} m"
    return _signed(text, v < 0, False)


_OTHER_MONEY = re.compile(r"^(?!USD\b|INR\b)([A-Z]{3}) million$")


def other_money(unit) -> str:
    """The currency of a filer that reports in neither dollars nor rupees ("CNY million" -> "CNY"); "" for the two."""
    m = _OTHER_MONEY.match(str(unit or ""))
    return m[1] if m else ""


def amount(v, unit: str = "") -> str:
    u = str(unit or "")
    if cur := other_money(u):                # ov252: NetEase files in yuan, and its deck printed "$112.6 bn" for CNY 112.6 bn
        return usd_m(v).replace("$", cur + " ")
    if "$" in u or "USD" in u or "million" in u:
        return usd_m(v)
    return inr_cr(v)


def day(iso) -> str:
    """"2026-12-11" -> "11 Dec 2026"; "–" when it is no date."""
    try:
        d = date.fromisoformat(str(iso)[:10])
    except (TypeError, ValueError):
        return DASH
    return f"{d.day} {d.strftime('%b %Y')}"


def month(iso) -> str:
    """"2026-09-30" -> "Sep 2026"."""
    m = re.match(r"^(\d{4})-(\d{2})", str(iso or ""))
    if not m or not 1 <= int(m.group(2)) <= 12:
        return DASH
    return f"{date(2000, int(m.group(2)), 1).strftime('%b')} {m.group(1)}"


def show(value, kind: str, state: str = "ok", unit: str = "", whole: bool = False) -> str:
    """The display string of one value of `kind` (pct | chg | size (a fall's size, after the word that says it fell: "8.0%") | x | amt | count | whole | pts | price | num | date | month | text) in `state`,"""
    if state in STATE_TEXT:
        return STATE_TEXT[state]
    if kind == "text":
        return str(value or "")
    if value is None:
        return DASH
    if kind == "date":
        return day(value)
    if kind == "month":
        return month(value)
    v = float(value)
    text = {"pct": lambda: pct(v, whole=whole), "chg": lambda: chg(v), "size": lambda: pct(abs(v)), "x": lambda: times(v), "amt": lambda: amount(v, unit),
            "count": lambda: count(v), "whole": lambda: count(v), "pts": lambda: pts(v), "num2": lambda: _signed(_group(_half_up(abs(v), 2), 2), v < 0, False),
            # (deck241) a price said as a round number, "₹100": `whole`
            "price": lambda: _signed(f"{unit or ''}{_group(_half_up(abs(v), 0 if whole else 2), 0 if whole else 2)}", v < 0, False)}.get(kind, lambda: _signed(_group(_half_up(abs(v), 1), 1), v < 0, False))()
    return text
