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


def ema(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    k, e = 2 / (n + 1), sum(values[:n]) / n
    for v in values[n:]:
        e = v * k + e * (1 - k)
    return e


def ema_trend(candles: list[dict], fast: int = 20, slow: int = 50) -> str | None:
    """Intraday version of trend(): 'up' when close > EMA20 > EMA50, 'down' when mirrored."""
    closes = [c["close"] for c in candles]
    f, s = ema(closes, fast), ema(closes, slow)
    if f is None or s is None:
        return None
    if closes[-1] > f > s:
        return "up"
    if closes[-1] < f < s:
        return "down"
    return None


def breakout(candles: list[dict], n: int = 8) -> str | None:
    """'up' when the last close is above the highs of the n candles before it, 'down' below their lows."""
    if len(candles) < n + 1:
        return None
    prior, last = candles[-n - 1:-1], candles[-1]["close"]
    if last > max(c["high"] for c in prior):
        return "up"
    if last < min(c["low"] for c in prior):
        return "down"
    return None
