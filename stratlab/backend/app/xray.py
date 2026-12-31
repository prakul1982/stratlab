"""Portfolio X-ray (the tab on My Holdings): facts about the user's own portfolio, stocks and mutual funds together.
Never a score and never advice.

1. Your XIRR beside the XIRR the same dated cash flows would have earned in an index (everyone). The user's cash flows are
   the buys and sells of their stored tradebooks, the dividends they stored, and their mutual funds' statement flows. The
   index twin buys the index with each rupee the user put in on that day, sells it with each rupee they took out, and is
   worth its latest close at the end. NIFTY 50 TRI and NIFTY 500 TRI are not stored, so the price indices stand in and are
   labelled so (a price index leaves out the dividends a TRI reinvests). US holdings are compared with the S&P 500 in dollars.
2. Concentration: the shares of the top 5 and top 10 holdings, with the stocks inside equity funds where a fund's monthly
   portfolio disclosure is stored (feat207mf: mf_portfolio.py reads a few fund houses; a fund of another house is one line, and the page says so).
3. The sector mix, the size mix of Indian stocks (NIFTY 50, Midcap 150 and Smallcap 250, from the last stored index lists)
   and the funds by their SEBI category from the AMFI list.
4. Overlap of each pair of equity funds, where both have a stored disclosure.
5. The worst fall of what is held today's value over the last 3 years, with its dates.

Plan levels (lane xray120): Free has the XIRR and the concentration of what is held directly (top 5 and 10, largest stock,
sector and size mix, funds as single lines); Basic adds the look-through (a fund's stocks added to yours, per fund said when its
holdings aren't stored); Pro adds the fund-pair overlap and the drawdown history (the worst falls, each with its dates).

Pure functions first (tested with hand-worked numbers), then `build`, which reads the user's stored data."""
from __future__ import annotations

import bisect
from datetime import date, timedelta

from . import money_mf as mf

TOP = (5, 10)
FALL_YEARS = 3
MIN_DAYS = 30                    # a rate over a shorter span swings too widely (money_mf.xirr gives none)
MAX_CHARTS = 40                  # the largest holdings whose price history is read for the worst fall
MATCH = 0.01                     # a tradebook covers a holding when its net quantity is within 1% of the quantity held

INDICES = {
    "IN": [("nifty50", "NIFTY 50", "^NSEI"), ("nifty500", "NIFTY 500", "^CRSLDX")],
    "US": [("sp500", "S&P 500", "^GSPC")],
}
# everything a return can be held against (the owner, 29 Dec 2026), by group: (key, name, chart symbol, group). Their daily closes, read once on 30 Dec 2026, go back
# to 1997 (SENSEX), 2005 (500, Smallcap 250), 2007 (50, Next 50, Bank, IT), 2009 (gold), 2011 (Auto, Pharma, FMCG, Metal) and 2019 (Midcap 150). The answer never
# leans on that: `starts` is read from the closes that came, and a first buy before it gets no figure, only that day.
CHOICES = {
    "IN": [("nifty50", "NIFTY 50", "^NSEI", "The whole market"), ("sensex", "SENSEX", "^BSESN", "The whole market"),
           ("next50", "NIFTY Next 50", "^NSMIDCP", "The whole market"), ("nifty500", "NIFTY 500", "^CRSLDX", "The whole market"),
           ("midcap150", "NIFTY Midcap 150", "NIFTYMIDCAP150", "By size"), ("smallcap250", "NIFTY Smallcap 250", "NIFTYSMLCAP250", "By size"),
           ("bank", "NIFTY Bank", "^NSEBANK", "By sector"), ("it", "NIFTY IT", "^CNXIT", "By sector"), ("auto", "NIFTY Auto", "^CNXAUTO", "By sector"),
           ("pharma", "NIFTY Pharma", "^CNXPHARMA", "By sector"), ("fmcg", "NIFTY FMCG", "^CNXFMCG", "By sector"), ("metal", "NIFTY Metal", "^CNXMETAL", "By sector"),
           ("gold", "Gold", "GOLDBEES", "Outside shares"), ("fd", "Fixed deposit", "", "Outside shares")],
    "US": [("sp500", "S&P 500", "^GSPC", "US"), ("nasdaq", "Nasdaq", "^IXIC", "US"), ("dow", "Dow Jones", "^DJI", "US")],
}
FD_RATE, FD_MOST = 7.0, 20.0     # a deposit's yearly rate until the reader types their own, and the most one can type
LATE_START = 10                  # days: a first buy this close before an index's first close trades at that close (a long holiday); earlier is not compared
INDEX_LABEL = ("Price index: the total-return index isn't stored, so the price index stands in. A price index "
               "leaves out the dividends a total-return index reinvests, so it reads lower than that one would.")
US_LABEL = "Price index: dividends are not reinvested."
GOLD_LABEL = "Gold by the price of a gold ETF in rupees, so the fund's yearly cost is already taken out."
METHOD = ("Each purchase is the same rupees put into the index that day; each sale or dividend is the same rupees taken out of it. "
          "Both end at today's value, and both rates are worked out the same way (XIRR) from the same dates.")

# how the page's figures are made, a paragraph each: the page's last part and the PDF report say the same words
HOW = [METHOD,
       "The line follows what you held on each day at that day's closing price, and ends at the value My Holdings shows now. A stock whose uploaded trades add up to what you hold follows "
       "those trades; any other stands from the day you saved it, at its cost. A fund follows its statement, at its daily NAVs where they are kept and otherwise at the NAV of its last "
       "transaction. The index line buys and sells the index with the same money on the same days, dividends you stored included.",
       "An index whose stored closes begin after your first buy is not compared: the page says from which day it could be. A fixed deposit is the same money earning the yearly rate you set, "
       "its interest added once a year, before tax. Gold is the price of a gold ETF in rupees.",
       "With an account picked, only what you still hold there is counted, since a sold stock belongs to no account any more. A part of the time starts from what was held on its first day "
       "and ends at what was held on its last.",
       "\"How far under its best\" sets aside money you put in or took out, so a sale is never drawn as a fall.",
       "Facts from your own stored holdings, trades and funds. Nothing here is investment advice, and only you can see it."]


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def r(v, dp=2):
    return None if v is None else round(v, dp)


# ---------- 1. XIRR against the index ----------
def picks(asked: str | None, market: str, fd: float | None = None) -> list[tuple[str, str, str]]:
    """The (key, name, symbol) a reader picked, in the list's own order; the usual ones when nothing (or nothing known) is asked. A fixed deposit carries its rate in its name."""
    want = {k.strip() for k in (asked or "").split(",") if k.strip()}
    got = [(k, n, s) for k, n, s, _g in CHOICES[market] if k in want]
    if not got:
        # one list holds both markets' choices: nothing picked for this market leaves its own first one
        got = INDICES[market] if not want else INDICES[market][:1]
    rate = FD_RATE if fd is None else fd
    return [(k, f"{n}, {rate:g}%" if k == "fd" else n, s) for k, n, s in got]


def steady(series: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """An index's closes without a stray one: up to three days at under a third or over three times the close on BOTH sides of them (a split's own days, printed in the
    new unit before the rest). An index never moves so far and back."""
    out, i = [], 0
    while i < len(series):
        if out:
            was = out[-1][1]
            far = lambda c: not was / 3 < c < was * 3  # noqa: E731
            j = i
            while j < len(series) and j - i < 3 and far(series[j][1]):
                j += 1
            if j > i and j < len(series) and not far(series[j][1]):
                i = j
                continue
        out.append(series[i])
        i += 1
    return out


def deposit(rate: float, first: str, end: str) -> list[tuple[str, float]]:
    """A deposit at `rate` percent a year as (day, worth of 100 put in on the first day) points, a point a day: its XIRR on any flows is the rate itself."""
    a, n = _d(first), (_d(end) - _d(first)).days
    return [((a + timedelta(days=i)).isoformat(), 100 * (1 + rate / 100) ** (i / 365)) for i in range(n + 1)]


def closes_of(names: list[tuple[str, str, str]], read, first: str, end: str, fd: float | None = None) -> dict[str, list[tuple[str, float]]]:
    """{key: closes} of what was picked; `read(symbol)` reads a chart's. The closes are the same for everyone and kept by the price source (bounded there)."""
    return {k: deposit(FD_RATE if fd is None else fd, first, end) if k == "fd" else steady(read(sym)) for k, _n, sym in names}


def begins(series: list[tuple[str, float]], first: str) -> str | None:
    """The day an index's closes begin, when that is too late to stand for money put in on `first`; None when it reaches back."""
    start = min((d for d, c in series if c and c > 0), default=None)
    return start if start and (_d(start) - _d(first)).days > LATE_START else None


def label_of(key: str, usual: str) -> str:
    return GOLD_LABEL if key == "gold" else "A deposit at the rate in its name, interest added once a year, before tax." if key == "fd" else usual


def close_on(days: list[str], closes: list[float], day: str) -> float | None:
    """The close on `day`, or the first one after it (a flow on a holiday trades at the next open); the last close when
    the day is past the series; None when there is no series."""
    if not days:
        return None
    i = bisect.bisect_left(days, day)
    return closes[min(i, len(days) - 1)]


def index_twin(flows: list[tuple[str, float]], series: list[tuple[str, float]], end: str) -> dict | None:
    """What the same dated flows (money in negative, money out positive) would have earned in an index with these
    (day, close) points: its XIRR, or None when it can't be worked out. The twin's value at the end is its units times the
    last close on or before `end`."""
    pts = sorted((d, c) for d, c in series if c and c > 0 and d <= end)
    if not pts or not flows or begins(pts, min(d for d, _ in flows)):
        return None            # no closes on the day the first money went in: no figure, never a guess from a later close
    days, closes = [d for d, _ in pts], [c for _, c in pts]
    units = 0.0
    for d, a in sorted(flows):
        c = close_on(days, closes, d)
        if c:
            units += -a / c
    terminal = units * closes[-1]
    if terminal <= 0:
        return None            # the sales took out more than the index twin held: no rate means anything
    x = mf.xirr([(d, a) for d, a in flows] + [(end, terminal)])
    return {"xirr": x, "end_value": r(terminal)}


def xirr_block(flows: list[tuple[str, float]], terminals: list[tuple[str, float]], series: dict[str, list[tuple[str, float]]],
               names: list[tuple[str, str, str]], label: str) -> dict | None:
    """The user's XIRR and each index twin's, for one currency's flows. None when there are no flows."""
    flows = [(d, a) for d, a in flows if a]
    if not flows:
        return None
    end = max([d for d, _ in terminals] + [d for d, _ in flows])
    first = min(d for d, _ in flows)
    mine = mf.xirr(flows + [(d, v) for d, v in terminals if v])
    span = (_d(end) - _d(first)).days
    idx = []
    for key, name, sym in names:
        t = index_twin(flows, series.get(key) or [], end)
        x = t["xirr"] if t else None
        late = begins(series.get(key) or [], first)
        idx.append({"key": key, "name": name, "symbol": sym, "xirr": x, "label": label_of(key, label),
                    "gap_pp": r((mine - x) * 100, 1) if mine is not None and x is not None else None,
                    "available": bool(series.get(key)), **({"starts": late} if late else {})})
    return {"xirr": mine, "from": first, "to": end, "days": span, "flows": len(flows), "index": idx,
            "short": mine is None and span < MIN_DAYS}


# ---------- 2. concentration and look-through ----------
def look_through(stocks: list[dict], funds: list[dict], disclosures: dict[str, dict]) -> tuple[list[dict], dict]:
    """The holdings as lines of stocks, funds' stocks added to the same company's line. `stocks`: [{key, name, value}];
    `funds`: [{key, name, isin, value, equity}]; `disclosures`: {isin: {"as_of", "holdings": [{key, name, pct}]}}.
    A fund without a disclosure stays one line (`fund`). The part of a disclosed fund that is not a listed stock is its
    own `rest` line, so the shares still add up. Returns (lines, {"funds_looked_through", "funds_single"})."""
    lines: dict[str, dict] = {}

    def add(key, name, value, via=None, kind="stock"):
        ln = lines.setdefault(key, {"key": key, "name": name, "value": 0.0, "direct": 0.0, "via": [], "kind": kind})
        ln["value"] += value
        if via:
            ln["via"].append({"fund": via, "value": r(value)})
        else:
            ln["direct"] += value
    for s in stocks:
        add(s["key"], s["name"], s["value"])
    looked = single = 0
    for f in funds:
        d = disclosures.get(f.get("isin") or "") if f.get("equity") else None
        rows = [h for h in (d or {}).get("holdings") or [] if h.get("pct") and h["pct"] > 0]
        if not rows:
            single += 1
            add("fund:" + f["key"], f["name"], f["value"], kind="fund")
            continue
        looked += 1
        total_pct = min(100.0, sum(h["pct"] for h in rows))
        for h in rows:
            add(h["key"], h.get("name") or h["key"], f["value"] * h["pct"] / 100, via=f["name"])
        if total_pct < 99.95:
            add("rest:" + f["key"], f["name"] + ": cash, debt and the rest", f["value"] * (100 - total_pct) / 100, kind="rest")
    out = sorted(lines.values(), key=lambda x: (-x["value"], x["name"]))
    return out, {"funds_looked_through": looked, "funds_single": single}


def concentration(lines: list[dict]) -> dict:
    """Shares of the total of the largest 5 and 10 lines that are stocks or whole funds (a fund's cash and debt part
    is part of the total, not a holding)."""
    total = sum(x["value"] for x in lines)
    ranked = sorted((x for x in lines if x["kind"] != "rest"), key=lambda x: (-x["value"], x["name"]))
    out = {"total": r(total)}
    for n in TOP:
        top = ranked[:n]
        out[f"top{n}"] = {"n": len(top), "pct": r(sum(x["value"] for x in top) / total * 100, 1) if total else None,
                          "value": r(sum(x["value"] for x in top))}
    out["holdings"] = [{**x, "value": r(x["value"]), "direct": r(x["direct"]), "pct": r(x["value"] / total * 100, 2) if total else None,
                        "rank": i + 1} for i, x in enumerate(ranked[:max(TOP)])]
    return out


# ---------- 4. fund overlap ----------
def overlap(a: list[dict], b: list[dict]) -> float:
    """Two funds' overlap in percent: for each stock in both, the smaller of its two weights, added up."""
    wa = {h["key"]: h["pct"] for h in a if h.get("pct")}
    return sum(min(w, wa[k]) for k, w in ((h["key"], h["pct"]) for h in b if h.get("pct")) if k in wa)


def overlaps(funds: list[dict], disclosures: dict[str, dict]) -> list[dict]:
    """Every pair of the user's equity funds: the overlap %, or None with the reason when either has no stored disclosure."""
    eq = [f for f in funds if f.get("equity")]
    out = []
    for i in range(len(eq)):
        for j in range(i + 1, len(eq)):
            a, b = eq[i], eq[j]
            da, db_ = (disclosures.get(a.get("isin") or "") or {}), (disclosures.get(b.get("isin") or "") or {})
            ha, hb = da.get("holdings") or [], db_.get("holdings") or []
            row = {"a": a["name"], "b": b["name"], "overlap_pct": None, "as_of": None}
            if ha and hb:
                row["overlap_pct"] = r(overlap(ha, hb), 1)
                row["as_of"] = min(x for x in (da.get("as_of"), db_.get("as_of")) if x) if da.get("as_of") and db_.get("as_of") else None
            out.append(row)
    return sorted(out, key=lambda x: (x["overlap_pct"] is None, -(x["overlap_pct"] or 0), x["a"], x["b"]))


# ---------- 3. the mix ----------
def size_of(symbol: str, lists: dict[str, set[str]]) -> str:
    """"Large" for a NIFTY 50 stock, "Mid" for a Midcap 150 one, "Small" for a Smallcap 250 one; "Not in these indices"."""
    s = symbol.upper()
    for name in ("Large", "Mid", "Small"):
        if s in lists.get(name, ()):
            return name
    return "Not in these indices"


def with_names(mix: list[dict], named: list[tuple[str, str, float]]) -> list[dict]:
    """Each line of a mix with what is in it, largest first: [(line, holding, value)]."""
    by: dict[str, list] = {}
    for line, name, v in named:
        by.setdefault(line, []).append((v or 0, name))
    return [{**m, "holdings": [n for _, n in sorted(by.get(m["name"], []), key=lambda x: (-x[0], x[1]))]} for m in mix]


def shares(pairs: list[tuple[str, float]]) -> list[dict]:
    """[(name, value)] as rows with value and share, largest first (a share is of the rows' own total)."""
    tot: dict[str, float] = {}
    for k, v in pairs:
        tot[k] = tot.get(k, 0.0) + v
    all_ = sum(tot.values())
    return [{"name": k, "value": r(v), "pct": r(v / all_ * 100, 1) if all_ else None}
            for k, v in sorted(tot.items(), key=lambda kv: (-kv[1], kv[0]))]


# ---------- 5. the worst fall ----------
def deepest_fall(parts: list[tuple[float, list[tuple[str, float]]]], since: str, rate: float | None = None) -> dict | None:
    """The deepest peak-to-trough fall of a portfolio's value: `parts` are (quantity held, [(day, close)]) per holding, valued
    at today's quantities over the days from `since` on that every holding has a close (the days before the youngest
    holding's first close are left out). None when there are fewer than 2 such days. A day with no close takes the last one."""
    parts = [(q, sorted(p)) for q, p in parts if q and p]
    if not parts:
        return None
    first = max(max(p[0][0] for _, p in parts), since)
    days = sorted({d for _, p in parts for d, _ in p if d >= first})
    if len(days) < 2:
        return None
    idx = [([d for d, _ in p], [c for _, c in p]) for _, p in parts]
    values = []
    for d in days:
        v = 0.0
        for (q, _), (ds, cs) in zip(parts, idx):
            i = bisect.bisect_right(ds, d) - 1
            v += q * cs[max(i, 0)]
        values.append(v)
    peak_i, best = 0, (0.0, 0, 0)
    for i, v in enumerate(values):
        if v > values[peak_i]:
            peak_i = i
        dd = (v - values[peak_i]) / values[peak_i] if values[peak_i] else 0.0
        if dd < best[0]:
            best = (dd, peak_i, i)
    dd, pi, ti = best
    rec = next((days[k] for k in range(ti, len(days)) if values[k] >= values[pi]), None)
    return {"episodes": drawdown_episodes(days, values), "fall_pct": r(dd * 100, 1), "peak": days[pi], "trough": days[ti], "peak_value": r(values[pi]), "trough_value": r(values[ti]),
            "recovered": rec, "from": days[0], "to": days[-1], "days": len(days)}


EPISODES = 5                     # the Pro drawdown history: this many of the worst falls
EPISODE_MIN = 5.0                # a fall of under this many percent isn't an episode


def drawdown_episodes(days: list[str], values: list[float], top: int = EPISODES, min_pct: float = EPISODE_MIN) -> list[dict]:
    """Each peak-to-recovery fall of a value series, the deepest `top` of at least `min_pct` percent: the peak, the low, the
    day it was back above the peak (None while it isn't) and how deep it went."""
    out, peak_i, low_i = [], 0, 0

    def close(end_i, rec):
        pv, lv = values[peak_i], values[low_i]
        if pv and lv < pv and (pv - lv) / pv * 100 >= min_pct:
            out.append({"fall_pct": r((lv - pv) / pv * 100, 1), "peak": days[peak_i], "trough": days[low_i], "recovered": rec,
                        "peak_value": r(pv), "trough_value": r(lv)})
    for i, v in enumerate(values):
        if v >= values[peak_i]:
            if low_i > peak_i:
                close(i, days[i])
            peak_i = low_i = i
        elif v < values[low_i] or low_i == peak_i:
            low_i = i
    if low_i > peak_i:
        close(len(values) - 1, None)
    return sorted(out, key=lambda e: e["fall_pct"])[:top]


# ---------- the user's cash flows ----------
def stock_flows(trades: list[dict], held: dict[str, dict], dividends: list[dict], currency: str = "INR") -> dict:
    """Dated cash flows of Indian stocks: money in is negative. `held`: {SYMBOL: {qty, avg, since}} of what is held now.
    A held symbol whose trades add up to the quantity held (within 1%) uses its trades; one without trades, or whose trades
    don't add up to what is held, uses its cost (quantity x average price) on the day it was saved (`saved`); a symbol sold
    out whose trades add up to nothing uses its trades; a symbol sold more than bought in the files is left out (`skipped`), and so is one held
    with no price paid saved (`no_cost`: added by hand without its average price, its files were blamed for not adding up)."""
    by: dict[str, list[dict]] = {}
    for t in trades:
        s = str(t.get("symbol") or t.get("sym") or "").upper()
        if s:
            by.setdefault(s, []).append(t)
    flows, used, saved, skipped, no_cost, start, moves = [], [], [], [], [], {}, []
    for s in sorted(set(by) | set(held)):
        ts, h = by.get(s, []), held.get(s)
        net = sum(t["qty"] if t["side"] == "B" else -t["qty"] for t in ts)
        if h and ts and abs(net - h["qty"]) <= MATCH * max(h["qty"], 1e-9):
            use = "trades"
        elif h and h.get("avg") and h.get("since"):
            use = "saved"
        elif not h and ts and abs(net) <= 1e-6:
            use = "trades"
        else:
            if h and not ts and not h.get("avg"):
                no_cost.append(s)
            elif ts or h:
                skipped.append(s)
            continue
        if use == "trades":
            for t in ts:
                ch = t.get("charges") or 0
                flows.append((t["d"], -(t["qty"] * t["price"] + ch) if t["side"] == "B" else t["qty"] * t["price"] - ch))
                moves.append((t["d"], "Bought" if t["side"] == "B" else "Sold", s, flows[-1][1]))
            used.append(s)
            start[s] = min(t["d"] for t in ts)
        else:
            flows.append((h["since"], -h["qty"] * h["avg"]))
            moves.append((h["since"], "Saved, at cost", s, flows[-1][1]))
            saved.append(s)
            start[s] = h["since"]
    for dv in dividends:
        s = str(dv.get("sym") or "").upper()
        if dv.get("cur") == currency and s in start and dv["d"] >= start[s]:
            flows.append((dv["d"], dv["amount"]))
            moves.append((dv["d"], "Dividend", s, dv["amount"]))
    return {"flows": flows, "trades": used, "saved": saved, "skipped": skipped, "no_cost": no_cost, "moves": moves}


def fund_flows(rows: list[dict], flows_of: dict[str, list[tuple[str, float]]]) -> dict:
    """Mutual-fund flows from the statement: every scheme whose cost is known and that has a NAV (as the fund page's own
    XIRR does it), with its value at the NAV's date as a closing value. Returns {"flows", "terminals", "count", "left_out"}."""
    flows, terminals, n, out, moves = [], [], 0, [], []
    for row in rows:
        k = row["key"]
        if row.get("cost_unknown") or row.get("value") is None:
            if (row.get("units") or 0) > mf.EPS:
                out.append(row["name"])
            continue
        flows += [(d, a) for d, a in flows_of.get(k, [])]
        moves += [(d, "Put in" if a < 0 else "Taken out", row["name"], a) for d, a in flows_of.get(k, []) if a]
        if row["value"]:
            terminals.append((min(row.get("nav_date") or row["_today"], row["_today"]), row["value"]))
            n += 1
    return {"flows": flows, "terminals": terminals, "count": n, "left_out": out, "moves": moves}


def dated(moves: list[tuple[str, str, str, float]], terminals: list[tuple[str, float]], currency: str) -> list[dict]:
    """The cash flows a yearly return is worked from, one line a day, kind and name (a day's fills of one stock together), newest first, today's worth on top."""
    by: dict[tuple, float] = {}
    for d, what, name, a in moves:
        by[(d[:10], what, name)] = by.get((d[:10], what, name), 0.0) + a
    worth = sum(v for _, v in terminals)
    top = [{"day": max(d for d, _ in terminals), "what": "Worth", "name": "what you hold", "amount": r(worth), "currency": currency}] if worth else []
    return top + [{"day": d, "what": w, "name": n, "amount": r(a), "currency": currency} for (d, w, n), a in sorted(by.items(), key=lambda x: (x[0][0], x[0][2]), reverse=True)]


def combine(*parts: dict) -> dict:
    return {"flows": [f for p in parts for f in p.get("flows", [])], "terminals": [t for p in parts for t in p.get("terminals", [])]}


def today() -> str:
    return mf.today_ist()


def window_start(day: str, years: int = FALL_YEARS) -> str:
    d = _d(day)
    try:
        return d.replace(year=d.year - years).isoformat()
    except ValueError:
        return (d - timedelta(days=365 * years)).isoformat()


def series_of(candles: list[dict]) -> list[tuple[str, float]]:
    """A chart's candles as (day, close) points."""
    out = []
    for b in candles or []:
        try:
            out.append((str(b["t"])[:10], float(b["c"])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def range_for(first_day: str, now: str) -> str:
    """The shortest chart range that reaches back past the first cash flow (and the 3 years the worst fall looks at)."""
    days = (_d(now) - _d(first_day)).days + 10
    return "3y" if days <= 1100 else "5y" if days <= 1830 else "max"


def build(level, view: dict, items: list[dict], mf_data: dict, trades: list[dict], dividends: list[dict], chart, lists: dict[str, set[str]],
          disclosures: dict[str, dict] | None = None, now: str | None = None, pool_map=None, vs: str | None = None, fd: float | None = None) -> dict:
    """The whole tab. `view`: the holdings page's own view (rows with value in their currency, `usd_inr`); `items`: the stored holdings (their `since` days); `mf_data`: the user's
    stored fund statement (money_mf.load); `trades` and `dividends`: the stored tradebooks' rows and dividends; `chart(region, symbol,
    range)`: candles; `lists`: {"Large": {...}, "Mid": {...}, "Small": {...}} index members; `level`: "free", "basic" or "pro" (what the plan
    holds: XIRR and direct concentration; plus look-through; plus overlap and the drawdown history). Everything is facts about stored data; what is missing is said.
    `vs`: the indices to hold the return against, comma between them (CHOICES; the usual ones when empty); `fd`: a deposit's yearly rate."""
    level = "pro" if level is True else "free" if level is False else level
    now = now or today()
    disclosures = disclosures or {}
    rows = view.get("rows") or []
    rate = view.get("usd_inr")
    held_in = {r_["symbol"].upper(): {"qty": r_["qty"], "avg": r_["avg"], "since": None} for r_ in rows if r_["market"] == "IN"}
    since = {str(i["symbol"]).upper(): i.get("since") for i in items}
    for s, h in held_in.items():
        h["since"] = since.get(s)
    held_us = {r_["symbol"].upper(): {"qty": r_["qty"], "avg": r_["avg"], "since": since.get(r_["symbol"].upper())}
               for r_ in rows if r_["market"] == "US"}
    # funds
    funds, mf_rows, flows_of = [], [], {}
    if mf_data.get("txns"):
        w = mf.worked(mf_data)
        h = mf.holdings(mf_data, w, now)
        flows_of = {k: list(w["c"]["flows"].get(k, [])) for k in w["c"]["flows"]}
        for s_ in h["schemes"]:
            s_["_today"] = now
        mf_rows = h["schemes"]
        for s_ in mf_rows:
            if (s_["units"] or 0) > mf.EPS and s_["value"]:
                funds.append({"key": s_["key"], "name": s_["name"], "isin": s_["isin"], "value": s_["value"], "equity": s_["kind"] == "equity",
                              "category": s_["category"], "broad": s_["broad"], "sub": s_["sub"]})
    # 1. XIRR against the index
    cache: dict[tuple[str, str], list[tuple[str, float]]] = {}

    def get(region, sym, rg):
        k = (region, sym + rg)
        if k not in cache:
            try:
                cache[k] = series_of((chart(region, sym, rg) or {}).get("candles") or [])
            except Exception:
                cache[k] = []
        return cache[k]
    india = stock_flows(trades, held_in, dividends)
    fund = fund_flows(mf_rows, flows_of)
    counted = set(india["trades"]) | set(india["saved"])
    in_terms = [(now, sum(r_["value"] for r_ in rows if r_["market"] == "IN" and r_["value"] and r_["symbol"].upper() in counted))]
    in_terms = [(d, v) for d, v in in_terms if v]
    in_all = combine(india, fund)
    in_all["terminals"] += in_terms
    x_in = None
    if in_all["flows"]:
        rg = range_for(min(d for d, _ in in_all["flows"]), now)
        names, first = picks(vs, "IN", fd), min(d for d, _ in in_all["flows"])[:10]
        if pool_map:       # several indices are read together
            list(pool_map(lambda n_: get("IN", n_[2], rg) if n_[2] else None, names))
        series = closes_of(names, lambda sym: get("IN", sym, rg), first, now, fd)
        x_in = xirr_block(in_all["flows"], in_all["terminals"], series, names, INDEX_LABEL)
        x_in["moves"] = dated(india["moves"] + fund["moves"], in_all["terminals"], "INR")
        if in_terms and fund["count"]:       # shares and funds apart, each beside the first index picked
            x_in["apart"] = [{"key": k, "name": n, **{f: b[f] for f in ("xirr", "short", "flows", "from")}, "index": b["index"][0]} for k, n, part, ends in
                             (("shares", "Indian shares", india, in_terms), ("funds", "Mutual funds", fund, fund["terminals"]))
                             if (b := xirr_block(part["flows"], ends, series, names[:1], INDEX_LABEL))]
        x_in["covers"] = {"stocks_trades": len(india["trades"]), "stocks_saved": len(india["saved"]), "stocks_left_out": india["skipped"], "stocks_no_cost": india["no_cost"],
                          "funds": fund["count"], "funds_left_out": fund["left_out"],
                          "dividends": sum(1 for d in dividends if d.get("cur") == "INR" and str(d.get("sym", "")).upper() in counted)}
    us = {"flows": [(h["since"], -h["qty"] * h["avg"]) for h in held_us.values() if h.get("avg") and h.get("since")]}
    us_terms = [(now, sum(r_["value"] for r_ in rows if r_["market"] == "US" and r_["value"] and held_us.get(r_["symbol"].upper(), {}).get("avg")
                          and held_us[r_["symbol"].upper()].get("since")))]
    x_us = None
    if us["flows"] and us_terms[0][1]:
        names, first = picks(vs, "US"), min(d for d, _ in us["flows"])[:10]
        rg = range_for(first, now)
        if pool_map:
            list(pool_map(lambda n_: get("US", n_[2], rg), names))
        x_us = xirr_block(us["flows"], us_terms, closes_of(names, lambda sym: get("US", sym, rg), first, now), names, US_LABEL)
        x_us["moves"] = dated([(h["since"], "Saved, at cost", s_, -h["qty"] * h["avg"]) for s_, h in held_us.items() if h.get("avg") and h.get("since")], us_terms, "USD")
        x_us["note"] = ("US holdings keep no purchase dates, so each is counted as bought on the day you saved it, at your average price, "
                        "in dollars.")
    out = {"as_of": now, "level": level, "full": level != "free", "method": METHOD, "how": HOW, "usd_inr": rate,
           "xirr": {"india": x_in, "us": x_us, "empty": x_in is None and x_us is None},
           "choices": [{"key": k, "name": n, "group": g, "market": m} for m, rows_ in CHOICES.items() for k, n, _s, g in rows_]}
    # 2 and 3: the lines (Free: what is held directly, funds as single lines; Basic and up: funds looked through)
    cur = lambda r_: 1.0 if r_["market"] == "IN" else rate      # noqa: E731
    stocks = [{"key": r_["symbol"].upper(), "name": r_["name"] or r_["symbol"], "value": (r_["value"] if r_["value"] is not None else r_["invested"] or 0) * cur(r_)}
              for r_ in rows if cur(r_) is not None and (r_["value"] or r_["invested"])]
    left_us = [r_["symbol"] for r_ in rows if r_["market"] == "US" and rate is None]
    through = level != "free"
    lines, counts = look_through(stocks, funds, disclosures if through else {})
    conc = concentration(lines)
    conc.update(counts)
    conc["look_through"] = through
    conc["largest"] = next(({"name": h["name"], "pct": h["pct"], "value": h["value"]} for h in conc["holdings"] if h["kind"] == "stock"), None)
    conc["funds"] = [{"name": f["name"], "value": r(f["value"]), "equity": f["equity"],
                      "stored": bool(through and f["equity"] and (disclosures.get(f.get("isin") or "") or {}).get("holdings")),
                      "as_of": (disclosures.get(f.get("isin") or "") or {}).get("as_of") if through else None} for f in funds]
    # feat207mf: StratLab now reads a few fund houses' monthly portfolios (mf_portfolio.py); a fund of another house stays one line
    single = ("Funds are shown as single lines: StratLab doesn't store a fund's monthly portfolio disclosure yet, so the stocks inside "
              "them aren't added to yours." if not disclosures else
              "Funds shown as single lines are from fund houses whose monthly portfolios StratLab doesn't read yet (it reads "
              + ", ".join(sorted({d.get("house") for d in disclosures.values() if d.get("house")})) + "), so the stocks inside them aren't added to yours.")
    conc["note"] = ((single if funds and counts["funds_single"] else None) if through else
                    ("Funds are single lines here; adding the stocks inside your funds to yours is on the Basic plan." if funds else None))
    conc["us_left_out"] = left_us
    out["concentration"] = conc
    # mix
    sector = shares([(r_["sector"], (r_["value"] if r_["value"] is not None else r_["invested"] or 0) * cur(r_)) for r_ in rows
                     if cur(r_) is not None and (r_["value"] or r_["invested"])])
    sector = with_names(sector, [(r_["sector"], r_["name"] or r_["symbol"], (r_["value"] if r_["value"] is not None else r_["invested"] or 0) * cur(r_)) for r_ in rows
                                 if cur(r_) is not None and (r_["value"] or r_["invested"])])
    in_stocks = [r_ for r_ in rows if r_["market"] == "IN" and r_["kind"] == "stock" and (r_["value"] or r_["invested"])]
    have_lists = any(lists.get(k) for k in ("Large", "Mid", "Small"))
    size = shares([(size_of(r_["symbol"], lists), r_["value"] if r_["value"] is not None else r_["invested"] or 0) for r_ in in_stocks]) if have_lists else []
    size = with_names(size, [(size_of(r_["symbol"], lists), r_["name"] or r_["symbol"], r_["value"] if r_["value"] is not None else r_["invested"] or 0) for r_ in in_stocks])
    kind = lambda f: f"{f['broad']}: {f['sub']}" if f["sub"] and f["sub"] != f["broad"] else f["broad"]  # noqa: E731
    fund_mix = with_names(shares([(kind(f), f["value"]) for f in funds]), [(kind(f), f["name"], f["value"]) for f in funds])
    out["mix"] = {"sector": sector, "size": size, "size_known": have_lists, "size_basis": "Large: NIFTY 50. Mid: NIFTY Midcap 150. Small: NIFTY Smallcap 250 "
                  "(the last index lists StratLab stored; SEBI's own list of the top 100, next 150 and the rest by market value is not stored). "
                  "Indian stocks only.", "funds": fund_mix,
                  "funds_basis": "Each fund's SEBI category from the AMFI scheme list."}
    if level != "pro":
        return out
    out["overlap"] = {"pairs": overlaps(funds, disclosures), "funds": len([f for f in funds if f["equity"]]),
                      "note": "Overlap needs each fund's monthly portfolio disclosure, which StratLab doesn't store yet." if not disclosures else
                      "Overlap is worked out where both funds' monthly portfolios are stored; StratLab reads a few fund houses so far."}
    # 5. the worst fall
    start = window_start(now)
    parts, skipped, used = [], [], 0
    big = sorted((r_ for r_ in rows if cur(r_) is not None and r_["value"]), key=lambda r_: -(r_["value"] * cur(r_)))
    if pool_map:           # the histories are read together (each is cached for half an hour by the price source)
        list(pool_map(lambda r_: get(r_["market"], r_["symbol"], "3y"), big[:MAX_CHARTS]))
    for r_ in big[:MAX_CHARTS]:
        s_ = get(r_["market"], r_["symbol"], "3y")
        if s_:
            parts.append((r_["qty"] * cur(r_), s_))
            used += 1
        else:
            skipped.append(r_["symbol"])
    skipped += [r_["symbol"] for r_ in big[MAX_CHARTS:]]
    out["fall"] = {"result": deepest_fall(parts, start), "stocks": used, "left_out": skipped, "funds_left_out": [f["name"] for f in funds],
                   "since": start,
                   "note": "Today's quantities of the stocks you hold, at each day's closing price (US stocks in rupees at today's rate). "
                           "It is not your actual past value: trades you made inside the period aren't in it. Mutual funds are left out."}
    return out


# ---------- cdeck4a (research pick 3): themes, checks of the filings and "what changed" across the holdings ----------
# Facts about the user's own holdings, never a call on any of them:
# - exposure by theme: each stock's themes from the theme library (public_themes.themes_of: the theme pages that list it in a part), and
#   the share of the money in the stocks held directly that sits in each theme (a stock in two themes counts in both, so the shares can add
#   to more than 100%; the page says so), the stocks in no theme counted apart;
# - every open check of the filings that stands out on a holding's own company deck (its stored flag set, company_engine/flagsets.py;
#   never a filing read here), for COMPANY_FLAGS_AUDIENCE only (admin until the owner widens it after a lawyer's read);
# - every holding's latest "what changed since its last deck" card (company_engine/changes.latest_card, builder B's), its checks part
#   emptied for other readers by that function.
# `weekly_summary` puts these in the words a weekly email would carry; nothing here sends or schedules anything (the owner approves mail).
HOLDINGS_READ = 40               # the largest holdings whose flag set and card are read (by value)
THEMES_SHOWN = 12
CARD_LINES = 6
NO_THEME = "In no theme"
THEMES_NOTE = ("A stock counted in two themes is in both, so the shares can add to more than 100%. Themes are the theme pages that list "
               "the company in one of their parts.")
FLAGS_NOTE = ("From each company's own deck as last built: a check that stands out is a fact to look into, with its two plain readings "
              "on the company's deck. A holding whose deck is not built yet has none here.")


def company_page(region: str, sym: str) -> str:
    return f"/research/{'US' if str(region).upper() == 'US' else 'IN'}/{sym}"


def _num(v, unit: str = "") -> str:
    from .theme_engine.docs import fmt
    u = str(unit or "")
    if v is None:
        return fmt.DASH
    if u == "%":
        return fmt.pct(v)
    if "crore" in u or "million" in u or "$" in u:
        return fmt.amount(v, u)
    if u in ("₹", "$"):
        return f"{u}{v:,.2f}"
    return f"{v:,.2f}".rstrip("0").rstrip(".") + (f" {u}" if u else "")


def _chg(v, kind: str) -> str:
    from .theme_engine.docs import fmt
    return fmt.pts(v) if kind == "pts" else fmt.chg(v)


def card_lines(card: dict | None, most: int = CARD_LINES) -> list[str]:
    """A "what changed" card (changes.py's shape, company-changes/1) as plain lines, one fact a line, at most `most`."""
    from .theme_engine.docs import fmt
    c = card or {}
    out: list[str] = []
    res = c.get("results") or {}
    for row in res.get("rows") or []:
        parts = []
        if row.get("qoq") is not None and res.get("prev_quarter"):
            parts.append(f"{_chg(row['qoq'], row.get('change_kind') or 'pct')} on {res['prev_quarter']}")
        if row.get("yoy") is not None and res.get("year_ago_quarter"):
            parts.append(f"{_chg(row['yoy'], row.get('change_kind') or 'pct')} on {res['year_ago_quarter']}")
        out.append(f"{row.get('name') or row.get('line')}: {_num(row.get('now'), row.get('unit') or '')} in {res.get('quarter') or ''}"
                   + (f" ({'; '.join(parts)})" if parts else ""))
    for p in c.get("promises") or []:
        out.append(f"Promise {'met' if p.get('result') == 'met' else 'missed'}: {p.get('what') or ''}")
    hold = c.get("holding") or {}
    for row in hold.get("rows") or []:
        out.append(f"{str(row.get('category') or '').upper() if row.get('category') in ('fii', 'dii') else str(row.get('category') or '').capitalize()} "
                   f"holding: {fmt.pct(row.get('from'))} in {hold.get('since_quarter') or ''} to {fmt.pct(row.get('to'))} in {hold.get('quarter') or ''}")
    p = c.get("pledge") or {}
    if p:
        out.append(f"Promoter shares pledged: {fmt.pct(p.get('from'))} in {p.get('since_quarter') or ''} to {fmt.pct(p.get('to'))} in "
                   f"{p.get('quarter') or ''}")
    for r_ in c.get("ratings") or []:
        what = " ".join(x for x in (r_.get("agency"), str(r_.get("action") or "").replace("_", " "), r_.get("rating")) if x)
        out.append(f"Rating: {what} on {fmt.day(r_.get('date'))}")
    for b in c.get("business") or []:
        out.append(f"{b.get('name')}: {_num(b.get('value'), b.get('unit') or '')} in {b.get('period') or ''}")
    fl = c.get("flags") or {}
    for f in fl.get("new") or []:
        out.append(f"Checks of the filings: {f.get('name') or f.get('id')} stands out now")
    for f in fl.get("cleared") or []:
        out.append(f"Checks of the filings: {f.get('name') or f.get('id')} no longer stands out")
    return out[:most]


def _held(rows: list[dict], rate) -> list[dict]:
    """The stocks held directly, each with its value in rupees (US at today's rate; left out with no rate), largest first."""
    out = []
    for r_ in rows:
        if r_.get("kind") not in (None, "stock"):
            continue
        cur = 1.0 if r_.get("market") == "IN" else rate
        v = r_.get("value") if r_.get("value") is not None else r_.get("invested")
        if cur is None or not v:
            continue
        out.append({"symbol": str(r_["symbol"]).upper(), "market": r_.get("market") or "IN", "name": r_.get("name") or r_["symbol"],
                    "value": float(v) * cur})
    return sorted(out, key=lambda h: (-h["value"], h["symbol"]))


def theme_exposure(held: list[dict], themes_of) -> dict:
    """The share of the money in the stocks held directly that sits in each theme (themes_of(region) -> {symbol: [(url, theme, part)]})."""
    total = sum(h["value"] for h in held)
    if not total:
        return {"themes": [], "none": None, "total": 0, "note": THEMES_NOTE}
    by: dict[str, dict] = {}
    alone: list[dict] = []
    maps: dict[str, dict] = {}
    for h in held:
        mk = h["market"]
        if mk not in maps:
            try:
                maps[mk] = themes_of(mk) or {}
            except Exception as e:
                print("xray: themes not read:", mk, type(e).__name__, str(e)[:100])
                maps[mk] = {}
        got = maps[mk].get(h["symbol"]) or []
        if not got:
            alone.append(h)
            continue
        for url, theme, part in {(u, t, p) for u, t, p in got}:
            t = by.setdefault(f"{mk}:{theme}", {"theme": theme, "url": url, "market": mk, "value": 0.0, "holdings": []})
            if h["symbol"] not in {x["symbol"] for x in t["holdings"]}:
                t["value"] += h["value"]
                t["holdings"].append({"symbol": h["symbol"], "name": h["name"], "part": part, "url": company_page(mk, h["symbol"])})
    themes = sorted(by.values(), key=lambda t: (-t["value"], t["theme"]))
    for t in themes:
        t["pct"] = r(t["value"] / total * 100, 1)
        t["value"] = r(t["value"])
    none_v = sum(h["value"] for h in alone)
    return {"themes": themes[:THEMES_SHOWN], "more": max(0, len(themes) - THEMES_SHOWN), "total": r(total),
            "none": {"label": NO_THEME, "pct": r(none_v / total * 100, 1), "value": r(none_v), "count": len(alone)} if alone else None,
            "note": THEMES_NOTE}


def holdings_flags(held: list[dict], flagset_of, audience: str = "", env: dict | None = None) -> dict | None:
    """Every check that stands out on a holding's own company deck (flagset_of(region, symbol) -> flag set | None); None for a reader
    outside COMPANY_FLAGS_AUDIENCE."""
    from .company_engine.docs.sections import flags as flags_page
    if not flags_page.allowed(audience, env):
        return None
    rows, built = [], 0
    for h in held[:HOLDINGS_READ]:
        try:
            fs = flagset_of(h["market"], h["symbol"])
        except Exception as e:
            print("xray: flag set not read:", h["symbol"], type(e).__name__, str(e)[:100])
            fs = None
        if not fs:
            continue
        built += 1
        out = [{"id": f["id"], "name": f.get("name") or f["id"], "period": f.get("period") or ""} for f in fs.get("flags") or [] if f.get("stands_out")]
        rows.append({"symbol": h["symbol"], "name": h["name"], "url": company_page(h["market"], h["symbol"]), "built_at": fs.get("built_at") or "",
                     "checks_run": fs.get("checks_run") or 0, "stand_out": out,
                     "positives": [{"id": p["id"], "name": p.get("name") or p["id"]} for p in fs.get("positives") or []]})
    rows.sort(key=lambda x: (-len(x["stand_out"]), x["name"]))
    return {"holdings": rows, "decks": built, "read": min(len(held), HOLDINGS_READ), "count": len(held),
            "carry": sum(1 for x in rows if x["stand_out"]), "note": FLAGS_NOTE}


def _note_row(h: dict, n: dict | None) -> dict | None:
    """A holding's latest results-day note (changes.latest_note's shape: {"date", "state", "filing", "card", "lines"}) as a row."""
    if not isinstance(n, dict) or n.get("state", "ok") != "ok":
        return None
    lines = [str(x) for x in n.get("lines") or [] if x][:CARD_LINES] or card_lines(n.get("card"))
    if not lines:
        return None
    f = n.get("filing") if isinstance(n.get("filing"), dict) else (n.get("card") or {}).get("filing")
    return {"symbol": h["symbol"], "name": h["name"], "url": company_page(h["market"], h["symbol"]), "date": n.get("date") or "",
            "since": ((n.get("card") or {}).get("since") or ""), "kind": "results_day", "lines": lines, "filing": f if isinstance(f, dict) else None}


def holdings_changes(held: list[dict], card_of, audience: str = "", note_of=None) -> dict:
    """Each holding's latest "what changed since its last deck" card (card_of(region, symbol, audience) -> card | None), newest first;
    with `note_of` (changes.latest_note), a results-day note newer than the card takes its place (it is the latest news)."""
    rows = []
    for h in held[:HOLDINGS_READ]:
        note = None
        if note_of is not None:
            try:
                note = _note_row(h, note_of(h["market"], h["symbol"], audience))
            except Exception as e:
                print("xray: note not read:", h["symbol"], type(e).__name__, str(e)[:100])
        try:
            c = card_of(h["market"], h["symbol"], audience)
        except Exception as e:
            print("xray: card not read:", h["symbol"], type(e).__name__, str(e)[:100])
            c = None
        lines = card_lines(c) if c else []
        if note is not None and (not lines or str(note["date"]) >= str((c or {}).get("date") or "")):
            rows.append(note)
            continue
        if not lines:
            continue
        rows.append({"symbol": h["symbol"], "name": h["name"], "url": company_page(h["market"], h["symbol"]), "date": c.get("date") or "",
                     "since": c.get("since") or "", "kind": c.get("kind") or "deck", "lines": lines,
                     "filing": c.get("filing") if isinstance(c.get("filing"), dict) else None})
    rows.sort(key=lambda x: (x["date"], x["name"]), reverse=True)
    return {"cards": rows, "read": min(len(held), HOLDINGS_READ)}


def flags_and_themes(view: dict, themes_of, flagset_of, card_of, audience: str = "", env: dict | None = None, note_of=None) -> dict:
    """The X-ray's themes, checks and cards (see the note above): `view` is the holdings page's own view (rows, usd_inr); `note_of`
    (changes.latest_note) adds the results-day notes."""
    held = _held(view.get("rows") or [], view.get("usd_inr"))
    return {"themes": theme_exposure(held, themes_of), "flags": holdings_flags(held, flagset_of, audience, env),
            "changes": holdings_changes(held, card_of, audience, note_of)}


def weekly_summary(part: dict, now: str | None = None) -> dict:
    """The words a weekly email of the X-ray would carry ({"subject", "lines", "text"}), facts only: where the money sits by theme, the
    holdings carrying a check that stands out (when the reader may see them), and what changed. Built only: nothing is sent or scheduled
    here, and no mail goes out until the owner approves it."""
    from .theme_engine.docs import fmt
    now = now or today()
    lines: list[str] = []
    th = (part or {}).get("themes") or {}
    if th.get("themes"):
        top = th["themes"][:3]
        lines.append("Where your stocks sit: " + "; ".join(f"{fmt.pct(t['pct'])} in {t['theme']}" for t in top)
                     + (f"; {fmt.pct(th['none']['pct'])} in no theme" if th.get("none") else "") + ".")
    fl = (part or {}).get("flags")
    if fl and fl.get("decks"):
        lines.append(f"{fl['carry']} of the {fl['decks']} holdings with a company deck built carry a check of the filings that stands out.")
        for x in [x for x in fl["holdings"] if x["stand_out"]][:5]:
            lines.append(f"{x['name']}: " + "; ".join(f["name"] for f in x["stand_out"]) + ".")
    ch = ((part or {}).get("changes") or {}).get("cards") or []
    if ch:
        lines.append(f"What changed since the last deck, for {len(ch)} of your holdings:")
        for c in ch[:5]:
            lines.append(f"{c['name']} (deck of {fmt.day(c['date'])}): " + "; ".join(c["lines"][:3]) + ".")
    if not lines:
        lines.append("Nothing new to report on your holdings this week.")
    lines.append("Facts from the companies' filings and StratLab's stored figures. Not investment advice.")
    subject = f"Your holdings this week ({fmt.day(now)})"
    return {"subject": subject, "lines": lines, "text": "\n".join([subject, ""] + lines)}
