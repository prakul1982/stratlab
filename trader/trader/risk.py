"""Account-level limits: an equity floor (stop everything), a daily loss limit and a cap on open risk."""
from . import config


def equity(kite) -> float:
    m = kite.margins()
    return sum(float((m.get(seg) or {}).get("net") or 0) for seg in ("equity", "commodity"))


def day_pnl(kite) -> float:
    return sum(float(p.get("m2m") or 0) for p in (kite.positions().get("day") or []))


def can_open(kite, store, strategy: str, new_risk: float, open_risk: float, cap: float | None = None) -> bool:
    """Whether a new trade with new_risk rupees at stake may open now. Logs the reason when it may not."""
    if store.get("halted"):
        store.log("blocked", strategy, reason="halted: equity floor was hit; a person must clear trader.state 'halted'")
        return False
    cap = config.MAX_RISK_PER_TRADE if cap is None else cap
    if new_risk > cap:
        store.log("blocked", strategy, reason=f"risk {new_risk:.0f} over per-trade limit {cap:.0f}")
        return False
    if open_risk + new_risk > config.MAX_OPEN_RISK:
        store.log("blocked", strategy, reason=f"open risk {open_risk + new_risk:.0f} over {config.MAX_OPEN_RISK:.0f}")
        return False
    pnl = day_pnl(kite)
    if pnl <= -config.MAX_DAILY_LOSS:
        store.log("blocked", strategy, reason=f"day loss {pnl:.0f} hit the daily limit")
        return False
    eq = equity(kite)
    if config.LIVE and eq < config.EQUITY_FLOOR:
        store.put("halted", True)
        store.log("halted", strategy, equity=eq, floor=config.EQUITY_FLOOR)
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
    if need > free or (eq > 0 and need > config.MAX_MARGIN_FRAC * eq):
        store.log("blocked", strategy, reason=f"margin {need:.0f} vs free {free:.0f}, account {eq:.0f}")
        return False
    return True


def update_drawdown(kite, store) -> None:
    """Track the account's peak; halve every budget while it is more than DRAWDOWN_HALVE below the peak."""
    eq = equity(kite)
    if eq <= 0:
        return
    peak = max(float(store.get("equity_peak") or 0), eq)
    store.put("equity_peak", peak)
    mult = 0.5 if eq < peak * (1 - config.DRAWDOWN_HALVE) else 1.0
    if mult != float(store.get("dd_mult") or 1.0):
        store.put("dd_mult", mult)
        store.log("drawdown_sizing", None, equity=eq, peak=peak, mult=mult)
