"""Account-level limits: an equity floor (stop everything), a daily loss limit and a cap on open risk."""
from . import config


def equity(kite) -> float:
    m = kite.margins()
    return sum(float((m.get(seg) or {}).get("net") or 0) for seg in ("equity", "commodity"))


def day_pnl(kite) -> float:
    return sum(float(p.get("m2m") or 0) for p in (kite.positions().get("day") or []))


def can_open(kite, store, strategy: str, new_risk: float, open_risk: float) -> bool:
    """Whether a new trade with new_risk rupees at stake may open now. Logs the reason when it may not."""
    if store.get("halted"):
        store.log("blocked", strategy, reason="halted: equity floor was hit; a person must clear trader.state 'halted'")
        return False
    if new_risk > config.MAX_RISK_PER_TRADE:
        store.log("blocked", strategy, reason=f"risk {new_risk:.0f} over per-trade limit {config.MAX_RISK_PER_TRADE:.0f}")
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
