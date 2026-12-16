"""Small indicator helpers on daily candles: lists of dicts with open/high/low/close."""


def sma(values: list[float], n: int) -> float | None:
    return sum(values[-n:]) / n if len(values) >= n else None


def atr(candles: list[dict], n: int = 14) -> float | None:
    if len(candles) < n + 1:
        return None
    trs = []
    for prev, c in zip(candles[:-1], candles[1:]):
        trs.append(max(c["high"] - c["low"], abs(c["high"] - prev["close"]), abs(c["low"] - prev["close"])))
    return sum(trs[-n:]) / n


def trend(candles: list[dict]) -> str | None:
    """'up' when close > SMA20 > SMA50, 'down' when close < SMA20 < SMA50, else None (no trade)."""
    closes = [c["close"] for c in candles]
    s20, s50 = sma(closes, 20), sma(closes, 50)
    if s20 is None or s50 is None:
        return None
    last = closes[-1]
    if last > s20 > s50:
        return "up"
    if last < s20 < s50:
        return "down"
    return None
