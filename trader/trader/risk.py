"""Account-level limits: an equity floor (stop everything), a daily loss limit and a cap on open risk."""
import re
from datetime import datetime, timedelta, timezone

from . import config

IST = timezone(timedelta(hours=5, minutes=30))


SEGMENTS = ("equity", "commodity")
BLOCKED = ("span", "exposure", "option_premium")   # margin held by positions and premium paid for bought options:
#                                                      still the account's money (options at cost)


def _f(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


def breakdown(m: dict) -> dict:
    """The amounts behind equity() per segment (no identifiers), for the log."""
    out = {}
    for seg in SEGMENTS:
        d = m.get(seg) or {}
        a, u = d.get("available") or {}, d.get("utilised") or {}
        out[seg] = {"net": _f(d.get("net")), **{k: _f(a.get(k)) for k in ("opening_balance", "live_balance", "cash",
                    "intraday_payin", "collateral")}, **{k: _f(u.get(k)) for k in ("debits", "span", "exposure",
                    "option_premium", "m2m_realised", "m2m_unrealised", "payout")},
                    **{f"used_{k}": _f(v) for k, v in u.items() if _f(v)}}      # every block, also undocumented ones
    return out


def unnamed_block(m: dict) -> float:
    """What is left in Zerodha's debits after the blocks equity() adds back: should be about 0 with futures only."""
    return sum(-_extra((m.get(seg) or {}).get("utilised") or {}) for seg in SEGMENTS) + sum(_f(((m.get(seg) or {}).get("utilised") or {}).get(k)) * sign for seg in SEGMENTS
               for k, sign in (("debits", 1), ("span", -1), ("exposure", -1)))


def _extra(u: dict) -> float:
    """The additional margin on some futures (commodities above all). Zerodha shows the same amount under both names and
    counts it once in its debits (30 Dec 2026: 85,227 + 6,526.20 + 3,733.76 = 95,486.96)."""
    return max(0.0, _f(u.get("additional")), _f(u.get("delivery")))


def options_at_cost(positions: list[dict]) -> float:
    """What the open options cost: premium paid for bought ones, less premium received for sold ones."""
    return sum(_f(p.get("average_price")) * _f(p.get("quantity")) * (_f(p.get("multiplier")) or 1.0) for p in positions
               if p.get("exchange") in ("NFO", "BFO", "MCX", "CDS", "BCD")
               and str(p.get("tradingsymbol") or "")[-2:] in ("CE", "PE"))


def equity_of(m: dict, positions: list[dict] | None = None) -> float:
    """Account value from kite.margins(): each segment's net (cash after what is used) plus the margin blocked by
    open positions, which is still the account's money. Zerodha's net alone drops by that margin while a spread is on.
    With positions, open options count at their cost. Zerodha's own option_premium can't be used for that: it is the
    day's premium paid less premium received, so a profit booked on one option hides the cost of the next (23 Dec 2026:
    138k read for 211k), and it says nothing of options held overnight."""
    total = 0.0
    for seg in SEGMENTS:
        d = m.get(seg) or {}
        u = d.get("utilised") or {}
        # premium shows negative on a day options are sold (money received, already in net): only premium paid counts
        total += _f(d.get("net")) + sum(max(0.0, _f(u.get(k))) for k in BLOCKED
                                        if positions is None or k != "option_premium") + _extra(u)
    return total + (options_at_cost(positions) if positions is not None else 0.0)


def equity(kite) -> float:
    return equity_of(kite.margins(), _net_positions(kite))


def _net_positions(kite) -> list[dict] | None:
    try:
        return (kite.positions() or {}).get("net") or []
    except Exception:
        return None


def day_pnl(kite, store=None) -> float:
    """Today's P&L of the trader's own positions only: the owner trades this account by hand too, and those trades
    must not use up (or add to) the trader's daily loss limit. Own = a symbol the trader has had a fill in (store
    'my_symbols'). Without a store, every position counts."""
    mine = set(store.get("my_symbols") or []) if store is not None else None
    return sum(float(p.get("m2m") or 0) for p in (kite.positions().get("day") or [])
               if mine is None or p.get("tradingsymbol") in mine)


def log_once(store, now: datetime, kind: str, name: str, **detail) -> None:
    """For a check that runs all day: the same outcome (kind and reason, whatever its numbers) is logged once a day."""
    said = store.get("said") or {}
    day = now.date().isoformat()
    if said.get("day") != day:
        said = {"day": day, "keys": []}
    k = re.sub(r"[\d.]+", "#", f"{name}|{kind}|{detail.get('reason')}|{detail.get('width')}")
    if k in said["keys"]:
        return
    said["keys"].append(k)
    store.put("said", said)
    store.log(kind, name, **detail)


def can_open(kite, store, strategy: str, new_risk: float, open_risk: float, cap: float | None = None) -> bool:
    """Whether a new trade with new_risk rupees at stake may open now. Logs the reason when it may not."""
    if store.get("halted"):
        log_once(store, datetime.now(IST), "blocked", strategy, reason="halted: equity floor was hit; a person must clear trader.state 'halted'")
        return False
    g = float(store.get("size_mult") or 1.0)
    cap = config.MAX_RISK_PER_TRADE * g if cap is None else cap
    if new_risk > cap:
        log_once(store, datetime.now(IST), "blocked", strategy, reason=f"risk {new_risk:.0f} over per-trade limit {cap:.0f}")
        return False
    if open_risk + new_risk > config.MAX_OPEN_RISK * g:
        log_once(store, datetime.now(IST), "blocked", strategy, reason=f"open risk {open_risk + new_risk:.0f} over {config.MAX_OPEN_RISK * g:.0f}")
        return False
    pnl = day_pnl(kite, store)
    if pnl <= -config.MAX_DAILY_LOSS * g:
        log_once(store, datetime.now(IST), "blocked", strategy, reason=f"day loss {pnl:.0f} hit the daily limit")
        return False
    eq = equity(kite)
    if config.LIVE and eq < config.EQUITY_FLOOR:
        peak = float(store.get("equity_peak") or 0)
        if peak and eq < 0.5 * peak:
            # half the account gone is not what this book's trade sizes can lose: a withdrawal or a misread. Block
            # the trade, but do not halt for good
            log_once(store, datetime.now(IST), "blocked", strategy, reason=f"account reads {eq:.0f} vs peak {peak:.0f}: suspect, not halting")
        else:
            store.put("halted", True)
            store.log("halted", strategy, equity=eq, floor=config.EQUITY_FLOOR)
        return False
    if config.LIVE and eq - open_risk - new_risk < config.EQUITY_FLOOR:
        log_once(store, datetime.now(IST), "blocked", strategy, reason=f"account {eq:.0f} less all stops ({open_risk + new_risk:.0f}) "
                                              f"would be under the floor {config.EQUITY_FLOOR:.0f}")
        return False
    return True


def margin_ok(kite, store, strategy: str, legs: list[dict]) -> bool:
    """Live only: Zerodha's own margin for the order(s) (a basket, so a spread's hedge counts) must be free and at most
    MAX_MARGIN_FRAC of the account. legs: dicts with exchange, tradingsymbol, transaction_type, quantity, price,
    product. If the margin API fails, the order is allowed: Zerodha rejects it anyway when funds are short."""
    if not config.LIVE:
        return True
    try:
        orders = [dict(l, variety="regular", order_type="LIMIT") for l in legs]
        res = kite.basket_order_margins(orders, consider_positions=True, mode="compact")
        need = float((res.get("final") or res.get("initial") or {}).get("total") or 0)
        m = kite.margins()
        free = sum(float(((m.get(seg) or {}).get("available") or {}).get("live_balance") or 0)
                   for seg in ("equity", "commodity"))
    except Exception as e:
        store.log("margin_check_failed", strategy, error=str(e)[:200])
        return True
    eq = equity(kite)
    if need > free - config.MARGIN_BUFFER * max(eq, 0) or (eq > 0 and need > config.MAX_MARGIN_FRAC * eq):
        log_once(store, datetime.now(IST), "blocked", strategy, reason=f"margin {need:.0f} vs free {free:.0f}, account {eq:.0f}")
        return False
    return True


def update_drawdown(kite, store) -> None:
    """Track the account's peak; halve every budget while it is more than DRAWDOWN_HALVE below the peak."""
    m = kite.margins()
    eq = equity_of(m, _net_positions(kite))
    if eq <= 0:
        return
    free = sum(float((m.get(seg) or {}).get("net") or 0) for seg in ("equity", "commodity"))
    today = datetime.now(IST).date().isoformat()
    if config.LIVE and free < 0.03 * eq and store.get("margin_low_day") != today:
        store.put("margin_low_day", today)
        store.log("ALERT_margin_low", None, free=round(free), account=round(eq))
    old_peak = float(store.get("equity_peak") or 0)
    suspect = bool(old_peak and eq < 0.5 * old_peak)
    day = datetime.now(IST).date().isoformat()
    extra = unnamed_block(m)
    moved = abs(extra - float(store.get("unnamed_block") or 0)) > 500
    if moved:
        store.put("unnamed_block", extra)
    if moved or suspect or store.get("margins_day") != day:     # the amounts behind the number, once a day and when odd
        store.put("margins_day", day)
        store.log("margins", None, value=eq, suspect=suspect, segments=breakdown(m))
    if suspect:
        # half the account gone is not what this book's trade sizes can lose: a withdrawal or a misread of the funds.
        # Leave the peak and the sizing alone
        return
    ok = float(store.get("equity_ok") or 0)
    if ok and eq > ok * 1.05:
        # a rise of over 5% must last: 24 Dec 2026, 23:30 read 121k for a 108.5k account, with no trade and no deposit.
        # A fall counts at once
        n = int(store.get("equity_jump_n") or 0) + 1
        if n == 1:
            store.log("equity_jump", None, before=ok, now=eq, segments=breakdown(m))
        store.put("equity_jump_n", n)
        if n < 3:
            return
    store.put("equity_jump_n", 0)
    store.put("equity_ok", eq)
    peak = max(float(store.get("equity_peak") or 0), eq)
    store.put("equity_peak", peak)
    mult = 0.5 if eq < peak * (1 - config.DRAWDOWN_HALVE) else 1.0
    g = round(min(config.MAX_GROW, max(1.0, eq / config.BASE_EQUITY)) * 20) / 20     # steps of 0.05
    if g != float(store.get("size_mult") or 1.0):
        store.put("size_mult", g)
        store.log("profit_sizing", None, equity=eq, mult=g)
    if mult != float(store.get("dd_mult") or 1.0):
        store.put("dd_mult", mult)
        store.log("drawdown_sizing", None, equity=eq, peak=peak, mult=mult)


def account_snapshot(kite, store) -> None:
    """Read-only: the whole account's positions today (the owner's own trades too), logged when they change, so
    the daily reports can say what the account did and not only the bot's part."""
    pos = (kite.positions() or {}).get("net") or []
    rows = [{"symbol": p["tradingsymbol"], "qty": p["quantity"], "avg": round(p.get("average_price") or 0, 2),
             "ltp": p.get("last_price"), "pnl": round(p.get("pnl") or 0), "realised": round(p.get("realised") or 0)}
            for p in pos if p.get("quantity") or p.get("pnl")]
    mine = set(store.get("my_symbols") or [])
    owner = [r for r in rows if r["symbol"] not in mine]
    try:
        m = kite.margins()
        used = [(m.get(seg) or {}).get("utilised") or {} for seg in SEGMENTS]
        # Zerodha takes today's losses out of net at once and credits today's profits only at night
        in_net = sum(_f(u.get("m2m_unrealised")) + _f(u.get("m2m_realised")) for u in used)
        today = sum(_f(p.get("m2m")) for p in pos if str(p["tradingsymbol"])[-2:] not in ("CE", "PE"))
        settled = equity_of(m, pos) - in_net
        store.put("account_now", {"at": datetime.now(IST).strftime("%Y-%m-%d %H:%M"), "value": round(settled + today),
                                  "settled": round(settled), "today": round(today), "in_net": round(in_net),
                                  "free": round(sum(_f((m.get(seg) or {}).get("net")) for seg in SEGMENTS)), "positions": rows})
    except Exception as e:
        store.log("account_failed", None, error=str(e))
    key = str([(r["symbol"], r["qty"]) for r in rows])
    if store.get("account_key") == key and store.get("account_day") == datetime.now(IST).date().isoformat():
        return
    store.put("account_key", key)
    store.put("account_day", datetime.now(IST).date().isoformat())
    store.log("account", None, positions=rows, owner_pnl=sum(r["pnl"] for r in owner),
              bot_pnl=sum(r["pnl"] for r in rows if r["symbol"] in mine))


def outside_orders(kite, store) -> None:
    """Read-only: log each finished order of today that the bot didn't place, and who did: the account's own login, or
    Zerodha (its square-offs carry another 'placed_by'). Kite lists only today's orders, so it can't be asked later."""
    today = datetime.now(IST).date().isoformat()
    seen = store.get("outside_orders") or {}
    ids = seen.get("ids", []) if seen.get("day") == today else []
    new = [o for o in kite.orders() or [] if o.get("tag") != "stratlabtrd" and o.get("status") == "COMPLETE"
           and str(o.get("order_id")) not in ids]
    for o in new:
        by = o.get("placed_by")
        store.log("outside_order", None, symbol=o.get("tradingsymbol"), side=o.get("transaction_type"),
                  qty=o.get("filled_quantity"), avg=o.get("average_price"), at=str(o.get("order_timestamp")),
                  by="account login" if by and by == o.get("account_id") else by, tag=o.get("tag"),
                  note=o.get("status_message"))
    if new:
        store.put("outside_orders", {"day": today, "ids": ids + [str(o.get("order_id")) for o in new]})
