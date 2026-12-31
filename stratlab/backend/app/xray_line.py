"""The X-ray's picture (Release 246): what a person's shares and funds were worth on each day since the first buy, beside the same money in an index, and
how far they stood under their own best.

It draws what the XIRR card already states, from the same parts (xray.stock_flows, fund_flows, xirr_block): each stock follows the days its uploaded trades
bought and sold it, or stands from the day it was saved at its cost; each fund follows its statement. A day's price is the daily close (a fund's kept NAV
history, else the NAV of its last transaction). The index line buys and sells the index with the same money on the same days. With no choice made the
two rates are the XIRR card's own, to the last digit; an account, a period, the funds or the dividends left out give the same sum for that part alone.

"Under its best" leaves aside money put in or taken out: it is the growth of what was held, from day to day. It is the Pro plan's, as the drawdown history is.
Facts about the past, never advice."""
from __future__ import annotations

import bisect

from . import money_mf as mf, money_mf_behaviour as behaviour, xray as X

POINTS = 520                     # days in the answer: a longer time is thinned (its first, last, best and lowest day kept)
CHARTS = 40                      # stocks whose price chart is read (xray.MAX_CHARTS)


def _steps(moves: list[tuple[str, float]]) -> tuple[list[str], list[float]]:
    """(days, quantity held after each) from dated changes of quantity."""
    days, held, q = [], [], 0.0
    for d, u in sorted(moves):
        q += u
        if days and days[-1] == d:
            held[-1] = q
        else:
            days.append(d)
            held.append(q)
    return days, held


def _at(days: list[str], values: list[float], d: str, before: float = 0.0) -> float:
    i = bisect.bisect_right(days, d) - 1
    return values[i] if i >= 0 else before


def stock_parts(rows: list[dict], held: dict, trades: list[dict], got: dict, chart_of) -> tuple[list[dict], list[str]]:
    """One part a stock: its quantity steps, its (day, price) points and today's value. The symbols with no past prices are named: they stand at the price
    they were traded or saved at."""
    now_value = {r["symbol"].upper(): r["value"] for r in rows if r["value"]}
    by: dict[str, list[dict]] = {}
    for t in trades:
        by.setdefault(str(t.get("symbol") or t.get("sym") or "").upper(), []).append(t)
    parts, flat = [], []
    for s in got["trades"] + got["saved"]:
        if s in got["trades"]:
            ts = by[s]
            moves = [(t["d"], t["qty"] if t["side"] == "B" else -t["qty"]) for t in ts]
            paid = [(t["d"], t["price"]) for t in ts]
        else:
            h = held[s]
            moves, paid = [(h["since"], h["qty"])], [(h["since"], h["avg"])]
        parts.append({"id": s, "steps": _steps(moves), "paid": sorted(paid), "now": now_value.get(s), "size": max(abs(q * p) for (_, q), (_, p) in zip(moves, paid))})
    parts.sort(key=lambda p: -(p["now"] or p["size"]))
    for i, p in enumerate(parts):
        pts = [x for x in (chart_of(p["id"]) if i < CHARTS else []) if x[1] > 0]
        first = p["steps"][0][0]
        if not pts or pts[-1][0] < first:
            flat.append(p["id"])
            pts = p["paid"]
        elif pts[0][0] > first:                        # held before its first stored close: at what was paid until then
            pts = [x for x in p["paid"] if x[0] < pts[0][0]] + pts
        p["points"] = ([d for d, _ in pts], [c for _, c in pts])
    return parts, sorted(flat)


def fund_parts(data: dict, schemes: list[dict]) -> list[dict]:
    """One part a scheme whose cost is known, from its statement: units after each transaction, and its NAV (the kept daily history, else each
    transaction's own)."""
    by: dict[str, list[dict]] = {}
    for t in data.get("txns") or []:
        by.setdefault(t["k"], []).append(t)
    out = []
    for s in schemes:
        if s.get("cost_unknown") or s.get("value") is None:
            continue
        moves, paid = [], []
        for t in by.get(s["key"], []):
            u, a = abs(t.get("u") or 0.0), mf._amount(t)
            if u <= mf.EPS:
                continue
            moves.append((t["d"], u if t["t"] in mf.IN_TYPES else -u))
            if a and not t["t"].startswith(("gift", "merger", "segregation", "opening")):
                paid.append((t["d"], abs(a) / u))
        if not moves:
            continue
        kept = behaviour.stored(s["amfi"]) if s.get("amfi") else None
        pts = sorted([(d, n) for d, n in (kept or {}).get("p") or []] or paid or [(moves[0][0], s["nav"] or 0.0)])
        first = min(d for d, _ in moves)
        if pts[0][0] > first:
            pts = [(first, pts[0][1])] + pts
        out.append({"id": s["key"], "steps": _steps(moves), "points": ([d for d, _ in pts], [c for _, c in pts]), "now": s["value"] or None})
    return out


def _worth(parts: list[dict], d: str) -> float:
    return sum(max(0.0, _at(*p["steps"], d)) * _at(*p["points"], d, p["points"][1][0]) for p in parts)


def _twin(flows: list[tuple[str, float]], series: list[tuple[str, float]], days: list[str]) -> list[float] | None:
    """What the same money would be worth in the index on each day (xray.index_twin's units, day by day)."""
    pts = sorted((d, c) for d, c in series if c and c > 0 and d <= days[-1])
    if not pts or X.begins(pts, min((d for d, _ in flows), default=days[0])):
        return None            # its closes begin after the first money went in: no line, never a guessed one
    ds, cs = [d for d, _ in pts], [c for _, c in pts]
    units = _steps([(d, -a / X.close_on(ds, cs, d)) for d, a in flows])
    return [X.r(_at(*units, d) * _at(ds, cs, d, cs[0])) for d in days]


def under_best(growth: list[float]) -> list[float]:
    """How far, in percent, what was held stands under its best so far, from each day's growth on the day before."""
    grown, best, out = 1.0, 1.0, []
    for g in growth:
        grown *= max(0.0, g)
        best = max(best, grown)
        out.append(X.r((grown / best - 1) * 100, 2) if best else 0.0)
    return out


def growths(parts: list[dict], days: list[str], values: list[float], income: list[tuple[str, float]], now: str) -> list[float]:
    """Each day's growth of what was held on the day before (its quantities at the day's price, dividends paid that day added), so money put in or taken
    out changes nothing. 1.0 on the first day."""
    paid = _steps(income)
    out = [1.0]
    for i in range(1, len(days)):
        was, d = days[i - 1], days[i]
        v = 0.0
        for p in parts:
            q = max(0.0, _at(*p["steps"], was))
            if q:
                held = _at(*p["steps"], d)
                price = p["now"] / held if d == now and p["now"] and held > 0 else _at(*p["points"], d, p["points"][1][0])
                v += q * price
        before = values[i - 1]
        out.append((v + _at(*paid, d) - _at(*paid, was)) / before if before > 0 else 1.0)
    return out


def _thin(n: int, keep: set[int], most: int = POINTS) -> list[int]:
    if n <= most:
        return list(range(n))
    step = n / most
    return sorted({int(i * step) for i in range(most)} | {0, n - 1} | keep)


def against(level: str, view: dict, items: list[dict], mf_data: dict, trades: list[dict], dividends: list[dict], chart, *, market: str = "IN", acct: str | None = None,
            funds: bool = True, divs: bool = True, start: str = "", end: str = "", now: str | None = None, pool_map=None,
            vs: str | None = None, fd: float | None = None) -> dict:
    """The answer of GET /holdings/xray/line. `acct`: the account a holding is kept from (its `via`; "" for files and typed in), None for all; `start` and
    `end`: a part of the time, valued at both ends; `vs` and `fd` as in xray.build. A stock sold out belongs to no account, so it is only in the line of all of them."""
    now = now or X.today()
    market = "US" if market == "US" else "IN"
    since = {(str(i.get("market") or "IN"), str(i["symbol"]).upper()): i.get("since") for i in items}
    rows = [r for r in view.get("rows") or [] if r["market"] == market and (acct is None or (r.get("via") or "") == acct)]
    held = {r["symbol"].upper(): {"qty": r["qty"], "avg": r["avg"], "since": since.get((market, r["symbol"].upper()))} for r in rows}
    if market == "US" or acct is not None:
        trades = [t for t in trades if market == "IN" and str(t.get("symbol") or t.get("sym") or "").upper() in held]
    got = X.stock_flows(trades, held, dividends if divs and market == "IN" else [])
    income = got["flows"][len(X.stock_flows(trades, held, [])["flows"]):]          # the dividends counted, which it adds last
    fund_rows, fund = [], {"flows": [], "terminals": [], "count": 0, "left_out": []}
    if market == "IN" and funds and mf_data.get("txns") and acct in (None, "cas"):
        w = mf.worked(mf_data)
        fund_rows = mf.holdings(mf_data, w, now)["schemes"]
        for s in fund_rows:
            s["_today"] = now
        income += [(t["d"], mf._amount(t) or 0.0) for t in mf_data["txns"] if t["t"] == "div_payout" and t["k"] in {s["key"] for s in fund_rows if not s.get("cost_unknown") and s["value"] is not None}]
        fund = X.fund_flows(fund_rows, {k: list(v) for k, v in w["c"]["flows"].items()})
    counted = set(got["trades"]) | set(got["saved"])
    worth_now = sum(r["value"] for r in rows if r["value"] and r["symbol"].upper() in counted)
    flows = [(d[:10], a) for d, a in got["flows"] + fund["flows"] if a]
    out = {"market": market, "level": level, "as_of": now, "days": [], "value": [], "put_in": [], "index": [], "under": None, "deepest": None, "block": None, "first": None, "last": None,
           "flat": [], "covers": {"stocks_trades": len(got["trades"]), "stocks_saved": len(got["saved"]), "stocks_left_out": got["skipped"] + got["no_cost"], "funds": fund["count"], "funds_left_out": fund["left_out"]}}
    if not flows:
        return out
    first = min(d for d, _ in flows)
    span = X.range_for(first, now)

    def read(region, sym):
        try:
            return X.series_of((chart(region, sym, span) or {}).get("candles") or [])
        except Exception:
            return []
    names, label = X.picks(vs, market, fd), X.US_LABEL if market == "US" else X.INDEX_LABEL
    if pool_map:           # the charts are read together (each is kept by the price source), then taken one by one
        list(pool_map(lambda s: read(market, s), (got["trades"] + got["saved"])[:CHARTS] + [sym for _k, _n, sym in names if sym]))
    parts, flat = stock_parts(rows, held, trades, got, lambda s: read(market, s))
    parts += fund_parts(mf_data, fund_rows)
    series = X.closes_of(names, lambda sym: read(market, sym), first[:10], now, fd)
    traded = {k: s for k, s in series.items() if k != "fd"} or {"nifty50": read(market, X.INDICES[market][0][2])}      # a deposit has no trading days of its own
    # every day the index or a flow has, the last being today at the page's own value
    days = sorted({d for s in traded.values() for d, _ in s if first <= d < now} | {d for d, _ in flows if d < now} | {now})
    total_now = worth_now + sum(v for _, v in fund["terminals"])
    a, b = max(first, start or first), min(now, end or now)
    days = [d for d in days if a <= d <= b]
    out.update(first=first, last=now, flat=flat)
    if len(days) < 2:
        out["block"] = X.xirr_block(flows, fund["terminals"] + ([(now, worth_now)] if worth_now else []), series, names, label) if a == first and b == now else None
        return out
    values = [total_now if d == now else _worth(parts, d) for d in days]
    if a > first:                                      # a later start: what was held that day is the first money in
        flows = [(days[0], -values[0])] + [(d, x) for d, x in flows if d > days[0]]
    flows = [(d, x) for d, x in flows if d <= days[-1]]
    ends = fund["terminals"] + ([(now, worth_now)] if worth_now else []) if b == now else [(days[-1], values[-1])]
    out["block"] = X.xirr_block(flows, ends, series, names, label)
    put, twins = _steps([(d, -x) for d, x in flows]), {k: _twin(flows, s, days) for k, s in series.items()}
    under = under_best(growths(parts, days, values, income, now))
    low = min(range(len(days)), key=lambda i: under[i])
    top = max((i for i in range(low + 1) if under[i] == 0), default=0)
    at = _thin(len(days), {low, top})
    out.update(days=[days[i] for i in at], value=[X.r(values[i]) for i in at], put_in=[X.r(_at(*put, days[i])) for i in at],
               index=[{"key": k, "name": n, "values": [twins[k][i] for i in at]} for k, n, _ in names if twins[k] and twins[k][-1] and twins[k][-1] > 0])
    if level == "pro":
        out.update(under=[under[i] for i in at], deepest={"pct": X.r(under[low], 1), "best": days[top], "low": days[low]})
    return out
