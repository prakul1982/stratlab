"""Formula screens (feat108): a screen written as a formula, such as
`ROCE > 20 AND Sales growth 3Y > 15 AND Debt to equity < 0.5 AND Close > SMA(200)`, run over every company the screens know.

One field list covers both kinds of number StratLab already keeps:
- the stored fundamentals of each company page, as the fixed-filter screen reads them (screens.py's index: ROCE, ROE, margins, growth, debt,
  P/E, yield, market value, the quarter's growth, red-flag filings, Stage);
- the price indicators the rules engine works out (engine/indicators.py: RSI, simple and exponential averages, Supertrend, the 52-week
  high and low, volume against its average, price changes), worked out once a day by the breadth run, which already reads every stock's
  daily candles after the close (breadth.Runner), and stored as one small row per stock (SNAP_KEY).

The formula is read by a small parser of its own (parse): comparisons (>, >=, <, <=, =, !=) between a field, a number or an indicator
call like SMA(200), joined by AND and OR, with parentheses. Nothing is evaluated as code. An unknown field is said with the nearest names.

"Describe a screen" turns plain words into a formula through the AI strategy builder's routing (ai_writer.complete with its providers);
the person sees the formula and can change it before running it.

Saved formula screens live in one app_settings row per person (KEY). A saved screen can send a message after the close with the companies
that newly match it: worked out in the breadth run's after-step (the existing daily job), never a loop of its own, at most one message a
market a day per person, through the stock alerts' channels and per-user limits.

Facts only: a screen keeps the companies that meet the person's own conditions. Nothing is ranked as better or worse, and no name or note
says to buy or sell."""
import difflib
import json
import math
import re
import secrets
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from . import db
from .intel.screener import ROE_WORDS
from .engine.indicators import rsi as _rsi, supertrend as _supertrend

SNAP_KEY = "fscreen:ind:"            # fscreen:ind:<region> = {"as_of", "at", "keys": [...], "rows": {symbol: [values in `keys` order]}}
KEY = "fscreens:user:"               # fscreens:user:<uid> = {"items": [{id, name, region, formula, notify, matched, created_at, ...}], "sent": {region: day}}
REGIONS = ("IN", "US")
MAX_TEXT = 600                       # characters a formula may have
MAX_COMPARISONS = 20
MAX_DEPTH = 8
MAX_ROWS = 500                       # rows one answer carries (the count says how many matched in all)
MAX_NAME = 60
MAX_SAVED_ANY = 200                  # a hard ceiling for "unlimited" (Pro): one row of settings stays small
RESULT_CACHE = 64                    # answers kept, each for RESULT_FOR seconds or until the numbers change
RESULT_FOR = 600
SNAP_FOR = 600                       # the stored indicator rows are read from storage at most this often
MIN_BARS = 30                        # fewer daily candles than this and no indicator is worked out for the stock
ALERT_NAMES = 10                     # companies a daily message names per screen

SMA_P = (10, 20, 50, 100, 150, 200)
EMA_P = (9, 10, 20, 21, 50, 100, 200)
RSI_P = (7, 14, 21)
RET_P = {"1W": 5, "1M": 21, "3M": 63, "6M": 126, "1Y": 252}

# the indicator row's values, in their stored order
IND_KEYS = (["c", "st", "h52", "l52", "v", "va20", "chg1"] + [f"sma{p}" for p in SMA_P] + [f"ema{p}" for p in EMA_P]
            + [f"rsi{p}" for p in RSI_P] + [f"r{k}" for k in RET_P])


class FormulaError(ValueError):
    """A formula that can't be read or run; the message says why in plain words, for the box under the formula."""


class LimitReached(Exception):
    def __init__(self, limit: int):
        super().__init__(limit)
        self.limit = limit


# ---------- the fields ----------
# id -> (label, unit, help, other names). Fundamentals come from the screens' index row under the same id; indicators from the stored row.
FUNDAMENTALS = {
    "roce": ("ROCE", "%", "Return on capital employed: operating profit as a share of equity plus borrowings, last reported year.",
             ["return on capital employed", "return on capital"]),
    "roe": ("ROE", "%", f"Return on equity: {ROE_WORDS}", ["return on equity"]),
    "sales_cagr_3y": ("Sales growth 3Y", "%", "Revenue growth a year, compounded over the last three reported years.",
                      ["revenue growth 3y", "sales cagr 3y", "revenue cagr 3y", "sales growth 3 years", "revenue growth 3 years", "sales cagr",
                       "revenue cagr", "sales growth"]),
    "sales_cagr_5y": ("Sales growth 5Y", "%", "Revenue growth a year, compounded over the last five reported years.",
                      ["revenue growth 5y", "sales cagr 5y", "revenue cagr 5y", "sales growth 5 years", "revenue growth 5 years"]),
    "profit_cagr_3y": ("Profit growth 3Y", "%", "Net profit growth a year, compounded over the last three reported years.",
                       ["profit cagr 3y", "profit growth 3 years", "net profit growth 3y", "profit growth", "profit cagr"]),
    "profit_cagr_5y": ("Profit growth 5Y", "%", "Net profit growth a year, compounded over the last five reported years.",
                       ["profit cagr 5y", "profit growth 5 years", "net profit growth 5y"]),
    "promoters": ("Promoter holding", "%", "The promoters' share of the company in its latest shareholding pattern (India; 0 with no promoter).",
                  ["promoter", "promoters holding", "promoter stake", "promoter share"]),
    "net_margin": ("Net margin", "%", "Net profit as a share of revenue, last reported year.", ["net profit margin", "npm", "profit margin"]),
    "opm": ("EBITDA margin", "%", "Operating profit before interest, tax and depreciation as a share of revenue. Banks report none.",
            ["operating margin", "opm", "operating profit margin", "ebitda"]),
    "debt_equity": ("Debt to equity", "x", "Borrowings divided by shareholders' equity. Banks report none.",
                    ["d/e", "de", "debt equity", "debt/equity", "debt to equity ratio", "leverage"]),
    "pe": ("P/E", "x", "The last close over earnings per share for the last four reported quarters. A company with a loss has none.",
           ["pe", "price to earnings", "pe ratio", "p/e ratio"]),
    "pb": ("P/B", "x", "The last close over book value per share.", ["pb", "price to book", "p/b ratio", "pbv"]),
    "div_yield": ("Dividend yield", "%", "Regular dividends with an ex-date in the last 12 months as a share of the last close; special dividends are left out, and one from before a business was split off counts only at the part that stayed.", ["yield", "dividend"]),
    "market_cap": ("Market cap", "money", "The company's market value at the last close: ₹ crore in India, $ million in the US.",
                   ["market value", "mcap", "market capitalisation", "market capitalization", "m cap", "size"]),
    "q_sales": ("Quarter sales growth", "%", "Revenue of the latest reported quarter against the same quarter a year before.",
                ["sales growth yoy", "quarterly sales growth", "revenue growth quarter", "quarter revenue growth", "qoq sales"]),
    "q_profit": ("Quarter profit growth", "%", "Net profit of the latest reported quarter against the same quarter a year before.",
                 ["profit growth yoy", "quarterly profit growth", "quarter net profit growth"]),
    "red_flags": ("Red flags 3M", "", "Filings in the last three months that match the fixed red-flag rules (India; S&P 500 companies in the US).",
                  ["red flags", "red flag filings", "redflags"]),
    "stage": ("Stage", "", "Where the price sits against its 150-day average: 1 basing, 2 advancing, 3 topping, 4 declining.",
              ["weinstein stage", "market stage"]),
}
INDICATORS = {
    "close": ("Close", "price", "The last close (the company page's own close when no candles were read).",
              ["price", "last close", "ltp", "cmp", "current price", "last price", "close price"]),
    "supertrend": ("Supertrend", "price", "Supertrend over 10 days, 3 times the average daily range.", ["super trend", "st"]),
    "high52": ("52W high", "price", "The highest high of the last 252 sessions.", ["52 week high", "52wk high", "year high", "52w hi"]),
    "low52": ("52W low", "price", "The lowest low of the last 252 sessions.", ["52 week low", "52wk low", "year low", "52w lo"]),
    "from_high": ("52W high distance", "%", "How far the close is from the 52-week high: -10 is 10% below it, 0 at it.",
                  ["from 52 week high", "distance from 52 week high", "52 week high distance", "from high", "% from high",
                   "52w high distance %", "off high", "below 52 week high"]),
    "from_low": ("52W low distance", "%", "How far the close is above the 52-week low: 25 is 25% above it.",
                 ["from 52 week low", "distance from 52 week low", "52 week low distance", "from low", "above 52 week low"]),
    "volume": ("Volume", "", "Shares traded in the last session.", ["vol", "day volume"]),
    "vol_avg": ("Avg volume 20D", "", "The average daily volume of the 20 sessions before the last.",
                ["average volume", "avg volume", "volume average", "20 day average volume", "avg volume 20"]),
    "vol_ratio": ("Volume vs average", "x", "The last session's volume over the average of the 20 sessions before it: 2 is twice the usual.",
                  ["volume ratio", "relative volume", "rvol", "volume vs avg", "volume times average"]),
    "chg_1d": ("Change 1D", "%", "The last close against the close before.", ["day change", "1 day change", "change today", "daily change"]),
}
for _k, _n in RET_P.items():
    INDICATORS[f"chg_{_k.lower()}"] = (f"Change {_k}", "%", f"The last close against the close {_n} sessions before.",
                                        [f"{_k.lower()} change", f"price change {_k.lower()}", f"return {_k.lower()}", f"{_k.lower()} return"])
FUNCS = {"sma": ("SMA", SMA_P, "The simple average of the last n closes."), "ema": ("EMA", EMA_P, "The exponential average of the last n closes."),
         "rsi": ("RSI", RSI_P, "The relative strength index over n sessions, 0 to 100.")}
PLAIN_FUNC = {"rsi": ("rsi", 14)}    # "RSI" alone is RSI(14)


def _norm(text: str) -> str:
    """A name as a lookup key: lower case, letters and digits only ("Debt to equity" -> "debttoequity", "P/E" -> "pe")."""
    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def _names() -> dict[str, str]:
    out: dict[str, str] = {}
    for table in (FUNDAMENTALS, INDICATORS):
        for fid, (label, _u, _h, other) in table.items():
            for n in [label, fid, *other]:
                out.setdefault(_norm(n), fid)
    return out


NAMES = _names()


def label_of(fid: str) -> str:
    if fid.startswith(("sma", "ema", "rsi")) and fid[3:].isdigit():
        return f"{fid[:3].upper()}({fid[3:]})"
    return (FUNDAMENTALS.get(fid) or INDICATORS.get(fid) or (fid,))[0]


def unit_of(fid: str) -> str:
    if fid.startswith(("sma", "ema")):
        return "price"
    if fid.startswith("rsi"):
        return ""
    return (FUNDAMENTALS.get(fid) or INDICATORS.get(fid) or ("", ""))[1]


def field_list() -> list[dict]:
    """Every field and function the formula box offers, with its unit and help, for the page's field list and the AI's instructions."""
    out = [{"id": k, "label": v[0], "unit": v[1], "help": v[2], "kind": "fundamental"} for k, v in FUNDAMENTALS.items()]
    out += [{"id": k, "label": v[0], "unit": v[1], "help": v[2], "kind": "price"} for k, v in INDICATORS.items()]
    out += [{"id": k, "label": f"{v[0]}(n)", "unit": "", "help": f"{v[2]} n is one of {', '.join(str(p) for p in v[1])}.", "kind": "price",
             "periods": list(v[1])} for k, v in FUNCS.items()]
    return out


# ---------- the parser ----------
_TOKEN = re.compile(r"\s*(?:(?P<num>-?\d+(?:\.\d+)?%?)(?![A-Za-z0-9_.])|(?P<op>>=|<=|!=|==|=>|=<|=|>|<)|(?P<lp>\()|(?P<rp>\))"
                    r"|(?P<word>[A-Za-z0-9_/&.'%\-]+)|(?P<bad>\S))")
OPS = {">": "gt", ">=": "ge", "=>": "ge", "<": "lt", "<=": "le", "=<": "le", "=": "eq", "==": "eq", "!=": "ne"}
OP_TEXT = {"gt": ">", "ge": ">=", "lt": "<", "le": "<=", "eq": "=", "ne": "!="}


def _tokens(text: str) -> list[tuple[str, str]]:
    out = []
    for m in _TOKEN.finditer(text):
        kind = m.lastgroup
        val = m.group(kind)
        if kind == "bad":
            raise FormulaError(f"“{val}” can't be read in a formula. Use field names, numbers, comparisons (> >= < <= = !=), AND, OR and brackets.")
        if kind == "word" and val.upper() in ("AND", "OR"):
            kind, val = val.upper(), val.upper()
        out.append((kind, val))
    return out


def suggest(text: str, n: int = 3) -> list[str]:
    """The nearest field names to what was typed, as their labels."""
    key = _norm(text)
    keys = difflib.get_close_matches(key, list(NAMES), n=8, cutoff=0.55)
    keys += [k for k in NAMES if key and len(key) >= 3 and (k.startswith(key) or key in k)]
    labels: list[str] = []
    for k in keys:
        lab = label_of(NAMES[k])
        if lab not in labels:
            labels.append(lab)
    for f, (name, periods, _h) in FUNCS.items():
        if key.startswith(f) or difflib.get_close_matches(key, [f], cutoff=0.6):
            lab = f"{name}({periods[-1]})"
            if lab not in labels:
                labels.insert(0, lab)
    return labels[:n]


def _field(words: list[str]) -> dict:
    """An operand's words as a field: {"f": id}; FormulaError for an unknown one, with suggestions."""
    text = " ".join(words).strip()
    key = _norm(text)
    if key in NAMES:
        return {"f": NAMES[key]}
    if key in PLAIN_FUNC:
        f, p = PLAIN_FUNC[key]
        return {"f": f"{f}{p}"}
    if len(words) > 1 and re.fullmatch(r"-?\d+(?:\.\d+)?%?", words[-1]) and _norm(" ".join(words[:-1])) in NAMES:
        lab = label_of(NAMES[_norm(" ".join(words[:-1]))])
        raise FormulaError(f"A comparison sign is missing in “{text}”: write it as {lab} > {words[-1]} or {lab} < {words[-1]}.")
    near = suggest(text)
    hint = f" Did you mean {', '.join(near[:-1]) + ' or ' + near[-1] if len(near) > 1 else near[0]}?" if near else ""
    raise FormulaError(f"Unknown field “{text}”.{hint} The field list under the box shows every name.")


class _Parser:
    def __init__(self, toks: list[tuple[str, str]]):
        self.toks, self.i, self.cmps = toks, 0, 0

    def peek(self, k: int = 0):
        j = self.i + k
        return self.toks[j] if j < len(self.toks) else (None, None)

    def take(self):
        t = self.peek()
        self.i += 1
        return t

    def parse(self) -> dict:
        if not self.toks:
            raise FormulaError("Write a formula first, such as ROCE > 20 AND Close > SMA(200).")
        node = self.expr(0)
        if self.peek()[0] is not None:
            kind, val = self.peek()
            raise FormulaError(f"“{val}” is out of place. Join conditions with AND or OR." if kind != "rp" else "There is a “)” with no “(” before it.")
        return node

    def expr(self, depth: int) -> dict:
        if depth > MAX_DEPTH:
            raise FormulaError(f"Brackets go at most {MAX_DEPTH} deep.")
        args = [self.term(depth)]
        while self.peek()[0] == "OR":
            self.take()
            args.append(self.term(depth))
        return args[0] if len(args) == 1 else {"or": args}

    def term(self, depth: int) -> dict:
        args = [self.factor(depth)]
        while self.peek()[0] == "AND":
            self.take()
            args.append(self.factor(depth))
        return args[0] if len(args) == 1 else {"and": args}

    def factor(self, depth: int) -> dict:
        kind, _ = self.peek()
        if kind == "lp":
            self.take()
            node = self.expr(depth + 1)
            if self.take()[0] != "rp":
                raise FormulaError("A “(” is never closed: add the “)”.")
            return node
        left = self.operand()
        kind, val = self.peek()
        if kind != "op":
            got = f" before “{val}”" if val else " at the end"
            raise FormulaError(f"A comparison is missing{got}: write it as a field, a sign (> >= < <= = !=) and a number or another field.")
        self.take()
        right = self.operand()
        if "n" in left and "n" in right:
            raise FormulaError(f"“{left['n']:g} {val} {right['n']:g}” compares two numbers; put a field on one side.")
        self.cmps += 1
        if self.cmps > MAX_COMPARISONS:
            raise FormulaError(f"A formula holds up to {MAX_COMPARISONS} comparisons.")
        return {"cmp": OPS[val], "l": left, "r": right}

    def operand(self) -> dict:
        words: list[str] = []
        while True:
            kind, val = self.peek()
            if kind in (None, "op", "AND", "OR", "rp"):
                break
            if kind == "lp":
                fn = _norm(words[-1]) if words else ""
                if fn in FUNCS and len(words) == 1:
                    self.take()
                    k2, n = self.take()
                    if k2 != "num" or self.take()[0] != "rp":
                        raise FormulaError(f"Write {FUNCS[fn][0]} with its length in brackets, such as {FUNCS[fn][0]}({FUNCS[fn][1][-1]}).")
                    p = float(n.rstrip("%"))
                    if p not in FUNCS[fn][1]:
                        raise FormulaError(f"{FUNCS[fn][0]}({n}) isn't worked out; use one of {', '.join(str(x) for x in FUNCS[fn][1])}.")
                    nxt = self.peek()[0]
                    if nxt not in (None, "op", "AND", "OR", "rp"):
                        raise FormulaError(f"Something follows {FUNCS[fn][0]}({n}) that can't be read: add a comparison sign.")
                    return {"f": f"{fn}{int(p)}"}
                raise FormulaError("A “(” can only open a group of conditions, or follow SMA, EMA or RSI.")
            self.take()
            words.append(val)
        if not words:
            raise FormulaError("A comparison is missing a side: put a field or a number on each side of the sign.")
        if len(words) == 1 and re.fullmatch(r"-?\d+(?:\.\d+)?%?", words[0]):
            v = float(words[0].rstrip("%"))
            if not math.isfinite(v) or abs(v) > 1e12:
                raise FormulaError("That number is too large.")
            return {"n": v}
        return _field(words)


def parse(text: str) -> dict:
    """A formula as a tree: {"and"|"or": [...]} or {"cmp", "l", "r"}, each side {"f": field id} or {"n": number}. FormulaError otherwise."""
    text = " ".join(str(text or "").split())
    if len(text) > MAX_TEXT:
        raise FormulaError(f"A formula holds up to {MAX_TEXT} characters.")
    return _Parser(_tokens(text)).parse()


def _side(s: dict) -> str:
    return label_of(s["f"]) if "f" in s else f"{s['n']:g}"


def text_of(node: dict, parent: str | None = None) -> str:
    """The tree written back as a formula, every field by its label: the one form a formula is saved, cached and shown in. An OR inside an
    AND keeps its brackets (AND is read first)."""
    if "cmp" in node:
        return f"{_side(node['l'])} {OP_TEXT[node['cmp']]} {_side(node['r'])}"
    op = "and" if "and" in node else "or"
    inner = f" {op.upper()} ".join(text_of(a, op) for a in node[op])
    return f"({inner})" if parent == "and" and op == "or" else inner


def fields_of(node: dict) -> list[str]:
    """The fields a formula uses, in the order written."""
    out: list[str] = []
    if "cmp" in node:
        for s in (node["l"], node["r"]):
            if "f" in s and s["f"] not in out:
                out.append(s["f"])
        return out
    for a in node.get("and") or node.get("or") or []:
        out += [f for f in fields_of(a) if f not in out]
    return out


def check(text: str) -> dict:
    """{"formula": the canonical text, "fields": [...], "tree"} for a formula that reads; FormulaError otherwise."""
    tree = parse(text)
    return {"formula": text_of(tree), "fields": fields_of(tree), "tree": tree}


def _cmp(op: str, a, b) -> bool:
    if a is None or b is None:
        return False
    return {"gt": a > b, "ge": a >= b, "lt": a < b, "le": a <= b, "eq": abs(a - b) < 1e-9, "ne": abs(a - b) >= 1e-9}[op]


def evaluate(node: dict, vals: dict) -> bool:
    if "cmp" in node:
        def v(s):
            return s["n"] if "n" in s else vals.get(s["f"])
        return _cmp(node["cmp"], v(node["l"]), v(node["r"]))
    if "and" in node:
        return all(evaluate(a, vals) for a in node["and"])
    return any(evaluate(a, vals) for a in node["or"])


# ---------- the daily indicator rows (worked out in the breadth run) ----------
def _r(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if not math.isfinite(f) else float(f"{f:.6g}")


def indicator_row(bars: list[dict], through: str | None = None) -> list | None:
    """One stock's indicator values from its daily candles (up to `through`), in IND_KEYS order; None with too few candles."""
    rows = [b for b in bars or [] if isinstance(b, dict) and (through is None or str(b.get("t"))[:10] <= through)]
    if len(rows) < MIN_BARS:
        return None
    rows = rows[-330:]
    try:
        df = pd.DataFrame(rows)[["t", "o", "h", "l", "c", "v"]].astype({"o": float, "h": float, "l": float, "c": float, "v": float})
    except (KeyError, ValueError, TypeError):
        return None
    c, v = df["c"], df["v"]
    last = float(c.iloc[-1])
    if not (math.isfinite(last) and last > 0):
        return None
    n = len(df)
    year = df.iloc[-252:]

    def back(k):
        return _r((last / float(c.iloc[-1 - k]) - 1) * 100) if n > k and float(c.iloc[-1 - k]) > 0 else None
    try:
        st = _r(_supertrend(df, 10, 3.0).iloc[-1])
    except Exception:
        st = None
    va = float(v.iloc[-21:-1].mean()) if n >= 21 else float("nan")
    vals = {"c": _r(last), "st": st, "h52": _r(year["h"].max()), "l52": _r(year["l"].min()), "v": _r(v.iloc[-1]),
            "va20": _r(va), "chg1": back(1)}
    for p in SMA_P:
        vals[f"sma{p}"] = _r(c.iloc[-p:].mean()) if n >= p else None
    for p in EMA_P:
        vals[f"ema{p}"] = _r(c.ewm(span=p, adjust=False, min_periods=p).mean().iloc[-1]) if n >= p else None
    for p in RSI_P:
        vals[f"rsi{p}"] = _r(_rsi(c, p).iloc[-1])
    for k, d in RET_P.items():
        vals[f"r{k}"] = back(d)
    return [vals.get(k) for k in IND_KEYS]


def save_snapshot(region: str, rows: dict[str, list], as_of: str | None) -> None:
    """The run's indicator rows for one market, kept for the formula screens (one setting; a few hundred KB for every NSE stock)."""
    if not rows:
        return
    db.set_setting(SNAP_KEY + region, json.dumps({"as_of": as_of, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                                  "keys": list(IND_KEYS), "rows": rows}, separators=(",", ":")))
    with _lock:
        _snap.pop(region, None)
        _results.clear()


_lock = threading.Lock()
_snap: dict[str, tuple[float, dict]] = {}
_results: "OrderedDict[tuple, tuple[float, dict]]" = OrderedDict()


def forget():
    with _lock:
        _snap.clear()
        _results.clear()


def snapshot(region: str) -> dict:
    """{"as_of", "at", "rows": {symbol: {key: value}}} for a market, from memory (SNAP_FOR) or storage; empty rows before the first run."""
    now = time.time()
    with _lock:
        hit = _snap.get(region)
        if hit and now - hit[0] < SNAP_FOR:
            return hit[1]
    try:
        raw = db.json_value(db.get_setting(SNAP_KEY + region), {})
    except Exception:
        raw = {}
    keys = raw.get("keys") if isinstance(raw.get("keys"), list) else []
    rows = {}
    for sym, vals in (raw.get("rows") or {}).items():
        if isinstance(vals, list) and len(vals) == len(keys):
            rows[sym] = dict(zip(keys, vals))
    out = {"as_of": raw.get("as_of"), "at": raw.get("at"), "rows": rows}
    with _lock:
        _snap[region] = (time.time(), out)
    return out


def _values(fund: dict | None, ind: dict | None) -> dict:
    """Every field's value for one company: the index row's fundamentals and the stored indicator row's prices."""
    f, i = fund or {}, ind or {}
    out = {k: f.get(k) for k in FUNDAMENTALS}
    close = i.get("c") if i.get("c") is not None else f.get("price")
    h, lo = i.get("h52"), i.get("l52")
    out.update(close=close, supertrend=i.get("st"), high52=h, low52=lo, volume=i.get("v"), vol_avg=i.get("va20"), chg_1d=i.get("chg1"))
    out["from_high"] = _r((close / h - 1) * 100) if close and h else f.get("from_high")
    out["from_low"] = _r((close / lo - 1) * 100) if close and lo else None
    out["vol_ratio"] = _r(i["v"] / i["va20"]) if i.get("v") is not None and i.get("va20") else None
    for k in RET_P:
        out[f"chg_{k.lower()}"] = i.get(f"r{k}")
    for p in SMA_P:
        out[f"sma{p}"] = i.get(f"sma{p}")
    for p in EMA_P:
        out[f"ema{p}"] = i.get(f"ema{p}")
    for p in RSI_P:
        out[f"rsi{p}"] = i.get(f"rsi{p}")
    return out


# ---------- running a formula ----------
def _universe(region: str) -> tuple[list[tuple[str, str, dict | None, dict | None]], dict, dict]:
    """[(symbol, name, index row, indicator row)] for every company the screens' index or the indicator rows know, the index and the rows."""
    from . import screens, stock_pages
    index = screens.load_index(region)
    snap = snapshot(region)
    seen, out = set(), []
    for r in index.get("rows") or []:
        sym = r.get("symbol")
        if sym and sym not in seen:
            seen.add(sym)
            out.append((sym, r.get("name") or sym, r, snap["rows"].get(sym)))
    extra = [s for s in snap["rows"] if s not in seen]
    if extra:
        try:
            names = stock_pages.companies(region)
        except Exception:
            names = {}
        for sym in extra:
            out.append((sym, str((names.get(sym) or {}).get("name") or sym), None, snap["rows"][sym]))
    return out, index, snap


def _matches(region: str, tree: dict) -> list[dict]:
    rows, _index, _snap_ = _universe(region)
    out = []
    for sym, name, fund, ind in rows:
        vals = _values(fund, ind)
        if evaluate(tree, vals):
            out.append({"symbol": sym, "name": name, "vals": vals, "price_at": (fund or {}).get("price_at")})
    return out


def run(region: str, formula: str, sort: str | None = None, desc: bool | None = None, limit: int = MAX_ROWS) -> dict:
    """The companies that meet the formula, with the formula's own fields as columns (and market value and close), the largest market value
    first unless a column is picked. Answers are kept (RESULT_CACHE, RESULT_FOR) until the stored numbers change."""
    from . import screens
    region = str(region or "IN").upper()
    if region not in REGIONS:
        raise FormulaError("Pick India or the US.")
    got = check(formula)
    snap = snapshot(region)
    key = (region, got["formula"], screens.version(region), snap.get("at"))
    now = time.time()
    with _lock:
        hit = _results.get(key)
        if hit and now - hit[0] < RESULT_FOR:
            _results.move_to_end(key)
            matched = hit[1]
        else:
            matched = None
    if matched is None:
        matched = _matches(region, got["tree"])
        with _lock:
            _results[key] = (time.time(), matched)
            _results.move_to_end(key)
            while len(_results) > RESULT_CACHE:
                _results.popitem(last=False)
    cols = ["market_cap", "close"] + [f for f in got["fields"] if f not in ("market_cap", "close")]
    sort = sort if sort in cols or sort in ("name", "symbol") else "market_cap"
    desc = (sort == "market_cap") if desc is None else bool(desc)
    val = (lambda m: m[sort]) if sort in ("name", "symbol") else (lambda m: m["vals"].get(sort))
    have = [m for m in matched if val(m) is not None]
    rest = [m for m in matched if val(m) is None]
    keyf = (lambda m: str(m[sort]).lower()) if sort in ("name", "symbol") else (lambda m: m["vals"][sort])
    have.sort(key=lambda m: m["name"].lower())
    have.sort(key=keyf, reverse=desc)
    rest.sort(key=lambda m: m["name"].lower())
    rows = [{"symbol": m["symbol"], "name": m["name"], **{c: m["vals"].get(c) for c in cols}} for m in (have + rest)[:max(1, min(MAX_ROWS, int(limit or MAX_ROWS)))]]
    index = screens.load_index(region)
    return {"region": region, "formula": got["formula"], "fields": got["fields"], "columns": [{"id": c, "label": label_of(c), "unit": unit_of(c)} for c in cols],
            "total": len(matched), "rows": rows, "indexed": len(index.get("rows") or []), "priced": len(snap["rows"]),
            "as_of": screens.as_of(index), "prices_as_of": snap.get("as_of"), "sort": sort, "desc": desc,
            "uses_prices": any(f in INDICATORS or f[:3] in FUNCS for f in got["fields"])}


# ---------- ready-made scans ----------
SCANS_FILE = Path(__file__).with_name("data") / "formula_scans.json"


def ready_made() -> list[dict]:
    """The ready-made formula screens (data/formula_scans.json): [{"id", "name", "group", "formula"}], each named for what its rules say."""
    try:
        got = json.loads(SCANS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [x for x in got if isinstance(x, dict) and x.get("id") and x.get("formula")]


# ---------- saved formula screens ----------
_ID = re.compile(r"^[0-9a-f]{6,24}\Z")


def valid_id(sid: str) -> bool:
    return bool(_ID.match(sid or ""))


def _read(uid: str) -> dict:
    try:
        row = db.json_value(db.get_setting(KEY + uid), {})
    except Exception:
        row = {}
    row = row if isinstance(row, dict) else {}
    items = row.get("items")
    row["items"] = [s for s in items if isinstance(s, dict) and s.get("id")] if isinstance(items, list) else []
    row["sent"] = row.get("sent") if isinstance(row.get("sent"), dict) else {}
    return row


def _write(uid: str, row: dict) -> None:
    db.set_setting(KEY + uid, json.dumps(row, separators=(",", ":")))


def items(uid: str) -> list[dict]:
    return sorted(_read(uid)["items"], key=lambda s: s.get("created_at") or "")


def view(s: dict) -> dict:
    return {**{k: v for k, v in s.items() if k != "matched"}, "matched_count": len(s.get("matched") or [])}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _symbols(region: str, formula: str) -> list[str]:
    return sorted(m["symbol"] for m in _matches(region, check(formula)["tree"]))


def save(uid: str, name: str, region: str, formula: str, notify: bool, limit: int | None, sid: str | None = None) -> dict | None:
    """Keep a formula screen (or change one with `sid`; None when it's gone). The companies matching now are noted, so a daily message names
    only the ones that match later. LimitReached past the plan's count; FormulaError for a formula that doesn't read."""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:MAX_NAME]
    if not name:
        raise FormulaError("Give the screen a name.")
    region = str(region or "").upper()
    if region not in REGIONS:
        raise FormulaError("Pick India or the US.")
    text = check(formula)["formula"]
    cap = MAX_SAVED_ANY if limit is None else min(limit, MAX_SAVED_ANY)
    with _wlock:
        row = _read(uid)
        if sid:
            old = next((x for x in row["items"] if x["id"] == sid), None)
            if not old:
                return None
            changed = old.get("formula") != text or old.get("region") != region
            old.update(name=name, region=region, formula=text, notify=bool(notify), updated_at=_now())
            if changed:
                old["matched"] = _symbols(region, text)
            _write(uid, row)
            return old
        if len(row["items"]) >= cap:
            raise LimitReached(cap)
        if any(x.get("formula") == text and x.get("region") == region for x in row["items"]):
            raise FormulaError("This formula is already saved.")
        s = {"id": secrets.token_hex(6), "name": name, "region": region, "formula": text, "notify": bool(notify), "created_at": _now(),
             "matched": _symbols(region, text), "last_sent_at": None}
        row["items"].append(s)
        _write(uid, row)
        return s


def delete(uid: str, sid: str) -> bool:
    with _wlock:
        row = _read(uid)
        keep = [x for x in row["items"] if x["id"] != sid]
        if len(keep) == len(row["items"]):
            return False
        row["items"] = keep
        _write(uid, row)
    return True


_wlock = threading.Lock()


# ---------- the daily new-match messages (the breadth run's after-step) ----------
def alert_lines(screen: dict, new: list[dict], day: str | None) -> str:
    names = ", ".join(f"{m['name']} ({m['symbol']})" for m in new[:ALERT_NAMES])
    more = f" and {len(new) - ALERT_NAMES} more" if len(new) > ALERT_NAMES else ""
    when = f" after the {day_words(day)} close" if day else ""
    n = len(new)
    return f"Formula screen “{screen['name']}”: {n} compan{'y' if n == 1 else 'ies'} newly match{'es' if n == 1 else ''}{when}: {names}{more}"


def day_words(day: str | None) -> str:
    try:
        d = datetime.fromisoformat(str(day)[:10])
    except (TypeError, ValueError):
        return str(day or "")
    return f"{d.day} {d:%b}"


def daily(region: str, now: datetime, profile_fn, allowed_fn, limit_fn, send=None) -> int:
    """After a market's breadth run stored its indicator rows: for each person with a formula screen whose daily message is on, the companies
    that match it now and didn't at the last message, in one message (the stock alerts' channels and per-user limits). At most one message a
    market a day per person: a later run the same day (a re-run after the official closes) leaves them for the next day. `allowed_fn(profile)`
    says whether the plan has the messages (Basic and up); `limit_fn(profile)` how many screens it keeps (the oldest count). Returns messages
    sent. One person's trouble never stops the others'."""
    from . import stock_alerts
    snap = snapshot(region)
    day = str(snap.get("as_of") or "")[:10] or now.date().isoformat()
    done: dict[str, list[dict]] = {}        # the formula's matches, worked out once for everyone who saved it
    sent = 0
    for key, raw in db.all_settings_with_prefix(KEY):
        uid = key[len(KEY):]
        row = db.json_value(raw, {})
        mine = [s for s in (row.get("items") or []) if isinstance(s, dict) and s.get("notify") and s.get("region") == region]
        if not mine or (row.get("sent") or {}).get(region) == day:
            continue
        try:
            profile = profile_fn(uid)
            if not profile or not allowed_fn(profile):
                continue
            cap = limit_fn(profile)
            kept = items(uid)[:MAX_SAVED_ANY if cap is None else cap]
            texts, matched = [], {}
            for s in kept:
                if s.get("region") != region:
                    continue
                f = s.get("formula") or ""
                if f not in done:
                    try:
                        done[f] = _matches(region, check(f)["tree"])
                    except FormulaError:
                        done[f] = []
                now_m = done[f]
                before = set(s.get("matched") or [])
                matched[s["id"]] = sorted(m["symbol"] for m in now_m)
                new = [m for m in now_m if m["symbol"] not in before]
                if s.get("notify") and new:
                    texts.append(alert_lines(s, sorted(new, key=lambda m: -(m["vals"].get("market_cap") or 0)), day))
            message_out = False
            if texts:
                if not stock_alerts.may_send(stock_alerts._read(uid)["sent"], now):
                    stock_alerts.hold(uid, texts, now)
                    message_out = True
                elif stock_alerts.flush(uid, profile, texts, now, **({"send": send} if send else {})):
                    message_out = True
                    sent += 1
                if not message_out:
                    continue                    # nowhere to send it: the matches stay new for the next run
            with _wlock:
                fresh = _read(uid)
                for s in fresh["items"]:
                    if s["id"] in matched:
                        s["matched"] = matched[s["id"]]
                        if texts:
                            s["last_sent_at"] = now.isoformat(timespec="seconds")
                if texts:
                    fresh["sent"][region] = day
                _write(uid, fresh)
        except Exception as e:
            print("formula screen message failed:", uid, str(e)[:160])
    return sent


# ---------- "Describe a screen": plain words to a formula ----------
def describe_prompt() -> str:
    fields = "; ".join(f"{f['label']} ({f['unit'] or 'number'}): {f['help']}" for f in field_list())
    return ("You turn a description of a stock screen into one formula for StratLab's formula screener. Answer with JSON only: "
            '{"formula": "...", "notes": ["..."]}. The formula uses only these fields, written exactly as named here: ' + fields +
            ". Write comparisons as FIELD > NUMBER, FIELD < FIELD and so on (signs: > >= < <= = !=), join them with AND or OR, and use brackets "
            "for groups. Functions take their length in brackets: SMA(200), EMA(50), RSI(14). Percentages are plain numbers (ROCE > 20 means "
            "above 20%). Market cap is in rupees crore for India and dollars million for the US. Leave out anything the fields can't say and "
            "name it in notes. Never add a condition the description doesn't ask for. Notes describe what was left out, in plain words; "
            "never advice, never buy or sell.")


def already(text: str) -> dict | None:
    """Words that already read as a formula, as describe() answers them without the AI; None otherwise."""
    try:
        got = check(" ".join(str(text or "").split())[:MAX_TEXT])
    except FormulaError:
        return None
    return {"formula": got["formula"], "fields": got["fields"], "notes": [], "used_ai": False}


def describe(text: str, ask) -> dict:
    """{"formula", "notes", "fields", "error"?} for plain words: a description that already reads as a formula is returned as it is (no AI);
    otherwise `ask(system, text)` (the AI builder's routing) writes one, which is checked here. A formula that doesn't read comes back with
    the reason, for the person to correct in the box."""
    text = " ".join(str(text or "").split())[:MAX_TEXT]
    if len(text) < 3:
        raise FormulaError("Describe the screen in a few words first.")
    quick = already(text)
    if quick:
        return quick
    data = ask(describe_prompt(), text)
    formula = str((data or {}).get("formula") or "").strip()[:MAX_TEXT] if isinstance(data, dict) else ""
    notes = [str(n).strip()[:200] for n in ((data or {}).get("notes") or [] if isinstance(data, dict) else []) if str(n).strip()][:5]
    notes = [n for n in notes if not re.search(r"\b(buy|sell|recommend\w*)\b", n, re.I)]
    if not formula:
        return {"formula": "", "fields": [], "notes": notes, "used_ai": True, "error": "No formula could be made from that. Try naming the fields, such as ROCE above 20."}
    try:
        got = check(formula)
        return {"formula": got["formula"], "fields": got["fields"], "notes": notes, "used_ai": True}
    except FormulaError as e:
        return {"formula": formula, "fields": [], "notes": notes, "used_ai": True, "error": str(e)}


__all__ = ["parse", "check", "run", "evaluate", "indicator_row", "save_snapshot", "snapshot", "ready_made", "save", "delete", "items",
           "daily", "describe", "field_list", "FormulaError", "LimitReached"]
