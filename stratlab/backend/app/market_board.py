"""The markets on My space (owner, 29 Dec 2026: "we can add more commodities", "should we give editing options here"): up to 24 tiles in one
read, each with its last month of daily closes. An index is the company pages' own chart (its newest candle ends on the live level), a pair or a
coin its market's candles, and an Indian commodity the front-month contract on the commodity exchange, brought to its live price.

A commodity has two prices. In rupees it is the Indian contract's, a gram, kilo or barrel at a time; while that feed is out, or for a good that
doesn't trade there, the world price times the dollar of the same day, marked `world` so the page says so. In dollars it is the world price; a
metal with no world contract here is the Indian price divided by the dollar, marked `india`.

Read once for everyone and kept KEEP seconds; what isn't back within READ_WITHIN seconds is left out and asked again next time."""
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from .intel.net import TTLCache

MAX_TILES = 24
KEEP = 45.0
READ_WITHIN = 8.0
DAYS = 40                    # calendar days read: a month of closes and the one before it, over any run of holidays
POINTS = 26
DOLLAR = "FX:USDINR=X"
OZ, LB = 31.1035, 0.45359237

# key: (Indian contract, world contract, its unit, that unit's price into the rupee unit's, the rupee unit)
GOODS: dict[str, tuple[str | None, str | None, str, float, str]] = {
    "GOLD": ("GOLD", "GC=F", "an ounce", 10 / OZ, "10 g"), "SILVER": ("SILVER", "SI=F", "an ounce", 1000 / OZ, "a kg"),
    "CRUDE": ("CRUDEOIL", "CL=F", "a barrel", 1.0, "a barrel"), "NATGAS": ("NATURALGAS", "NG=F", "an mmBtu", 1.0, "an mmBtu"),
    "COPPER": ("COPPER", "HG=F", "a pound", 1 / LB, "a kg"), "ALUMINIUM": ("ALUMINIUM", None, "a kg", 1.0, "a kg"),
    "ZINC": ("ZINC", None, "a kg", 1.0, "a kg"), "LEAD": ("LEAD", None, "a kg", 1.0, "a kg"),
    "PLATINUM": (None, "PL=F", "an ounce", 10 / OZ, "10 g"), "BRENT": (None, "BZ=F", "a barrel", 1.0, "a barrel"),
    "WHEAT": (None, "ZW=F", "a bushel", 1.0, "a bushel"), "CORN": (None, "ZC=F", "a bushel", 1.0, "a bushel"), "SOYBEAN": (None, "ZS=F", "a bushel", 1.0, "a bushel"),
    "SUGAR": (None, "SB=F", "a pound", 1 / LB, "a kg"), "COFFEE": (None, "KC=F", "a pound", 1 / LB, "a kg"), "COTTON": (None, "CT=F", "a pound", 1 / LB, "a kg"),
}

_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="market-board")
_kept = TTLCache(max_items=200, max_bytes=2 * 1024 * 1024)


def _m():
    from . import main
    return main


def _day(t: str) -> str:
    return str(t)[:10]


def _closes(id_: str) -> list[dict]:
    """[{"t", "c"}] of one instrument, oldest first."""
    market, _, sym = id_.partition(":")
    m = _m()
    if market in ("IN", "US"):
        bars = m.research_hub.chart(market, sym, "3m", "1d").get("candles") or []
    else:
        prov, inst = m.markets.resolve(id_)
        if prov is None or inst is None or not prov.ready():
            return []
        bars = prov.history(inst, "1d", DAYS) or []
        if market == "MCX":
            bars = _live(prov, inst, bars)
    return [{"t": b["t"], "c": float(b["c"])} for b in bars if b.get("c") is not None][-POINTS:]


def _live(prov, inst: dict, bars: list[dict], now: datetime | None = None) -> list[dict]:
    """The contract's daily candles with today's on its last price, while its day is on or done (the daily series is made after the close)."""
    from .data.calendar import is_trading_day
    here = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("Asia/Kolkata"))
    if not bars or not is_trading_day("MCX", here.date()) or here.strftime("%H:%M") < "09:00":
        return bars
    try:
        price = prov.ltp(inst)
    except Exception:
        price = None
    if not price:
        return bars
    today = here.date().isoformat()
    kept = bars[:-1] if _day(bars[-1]["t"]) == today else bars
    return [*kept, {"t": f"{today}T00:00:00+05:30", "c": price}]


def _times(closes: list[dict], dollar: list[dict], by: float, up: bool) -> list[dict]:
    """Closes in the other currency, each at the dollar of its own day (the last one known by then)."""
    rates = sorted((_day(d["t"]), d["c"]) for d in dollar)
    if not rates:
        return []
    out = []
    for c in closes:
        rate = next((r for d, r in reversed(rates) if d <= _day(c["t"])), rates[0][1])
        out.append({"t": c["t"], "c": c["c"] * by * rate if up else c["c"] / rate})
    return out


def _world(sym: str | None, by: float) -> list[dict]:
    """A world contract's closes in rupees, for the rupee unit."""
    try:
        return _times(_closes(f"CMDTY:{sym}"), _closes(DOLLAR), by, True) if sym else []
    except Exception:
        return []


def _good(key: str, money: str) -> dict | None:
    india, world, each, by, unit = GOODS[key]
    try:
        at_home = _closes(f"MCX:{india}") if india and (money == "INR" or not world) else []
    except Exception:
        at_home = []
    if money == "INR":
        if at_home:
            # gold's gap to the world price is mostly import duty, which the page explains: the world's own price goes with it (DG-060)
            abroad = _world(world, by) if key == "GOLD" else []
            return {"candles": at_home, "unit": unit, "currency": "INR", **({"world_price": abroad[-1]["c"]} if abroad else {})}
        got = _world(world, by)
        return {"candles": got, "unit": unit, "currency": "INR", "world": True} if got else None
    if world:
        got = _closes(f"CMDTY:{world}")
        return {"candles": got, "unit": each, "currency": "USD"} if got else None
    got = _times(at_home, _closes(DOLLAR), 1.0, False)
    return {"candles": got, "unit": each, "currency": "USD", "india": True} if got else None


def _tile(id_: str, money: str) -> dict | None:
    if id_.startswith("GOOD:"):
        return _good(id_[5:], money)
    got = _closes(id_)
    return {"candles": got} if got else None


def allowed(id_: str) -> bool:
    """What a tile may show: an index, a pair, a coin or a good, never a company (its price is on its own page and list)."""
    market, _, sym = id_.partition(":")
    return bool(sym) and len(id_) <= 40 and (sym in GOODS if market == "GOOD" else sym.startswith("^") if market in ("IN", "US") else market in ("FX", "CRYPTO"))


def board(ids: list[str], money: str = "INR") -> dict[str, dict | None]:
    """{id: {"candles": [{"t", "c"}], "unit", "currency", "world", "india"}}, None for one with no price just now."""
    ids = [i for i in dict.fromkeys(ids) if allowed(i)][:MAX_TILES]
    key = lambda i: (i, money if i.startswith("GOOD:") else "")
    out = {i: _kept.get(key(i)) for i in ids}
    jobs = {i: _pool.submit(_tile, i, money) for i in ids if out[i] is None}
    wait(list(jobs.values()), timeout=READ_WITHIN)
    for i, f in jobs.items():
        try:
            out[i] = f.result(timeout=0) if f.done() else None
        except Exception:
            out[i] = None
        if out[i]:
            _kept.set(key(i), out[i], KEEP)
    return out


def forget() -> None:
    _kept.clear()
