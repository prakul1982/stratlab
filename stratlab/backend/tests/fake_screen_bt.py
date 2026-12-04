"""feat118: made-up prices, annual figures and a company list for backtesting a screen in the browser tests (visual_server): 40 companies
and an index over 12 years, ending 30 Nov 2026. Deterministic; nothing here is a real company's price."""
import datetime as dt
import random
from types import SimpleNamespace

END = dt.date(2026, 11, 30)


def bars(seed: int, drift: float, n: int = 3100) -> list[dict]:
    rnd, out, p, t = random.Random(seed), [], 100.0, END
    days = []
    while len(days) < n:
        if t.weekday() < 5:
            days.append(t)
        t -= dt.timedelta(days=1)
    for t in reversed(days):
        p *= 1 + rnd.gauss(drift, 0.014)
        out.append({"t": t.isoformat(), "o": p * (1 + rnd.gauss(0, 0.002)), "h": p * 1.01, "l": p * 0.99, "c": p, "v": 1e5 + 1e6 * rnd.random()})
    return out


def deps() -> SimpleNamespace:
    books = {f"FAKE{i:02d}": bars(i, 0.0003 + 0.0001 * (i % 5)) for i in range(40)}
    index = bars(777, 0.0004)
    years = [{"year": f"Mar {y}", "sales": 100 * 1.15 ** (y - 2018), "profit": 10 * 1.15 ** (y - 2018), "opm": 18} for y in range(2018, 2027)]
    return SimpleNamespace(load=lambda r, s, days: books[s], bench=lambda r, days: index, facts=lambda r, s: {"years": years, "annual_filed": "2026-05-20"},
                           rows=lambda r: [{"symbol": s, "name": f"Fake Company {s[-2:]}", "market_cap": 1000 - i} for i, s in enumerate(books)],
                           today=lambda: END)
