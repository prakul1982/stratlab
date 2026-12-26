"""deck241: models for the drawn slides of the company and the comparison deck. The golden decks hold their peers' names without figures and
the golden US deck no closes, so the peers' figures (as they stood on 24 Dec 2026, the approved picture's own) and a price line are put on
a copy of the golden model here."""
from __future__ import annotations

import math
from datetime import date

from app.company_engine import contracts as K
from tests.company_engine import compare_fixtures as CF
from tests.company_engine.fake_company import SRC, fv

# symbol: (market value, ROCE, P/E, net margin)
TCS_PEERS = {"INFY": (440000.0, 40.0, 14.3, 16.5), "HCLTECH": (378000.0, 30.4, 20.6, 13.2), "WIPRO": (181000.0, 17.8, 14.1, 14.8),
             "TECHM": (175000.0, 23.1, 31.6, 9.1), "LTM": (122000.0, 29.6, 23.3, 12.6), "COFORGE": (96635.0, 23.5, 43.0, 8.4),
             "PERSISTENT": (95353.0, 34.4, 52.8, 12.3)}
KEYS = (("cap", "₹ crore"), ("roce", "%"), ("pe", "x"), ("net_margin", "%"))


def median(vals: list[float]) -> float:
    vs = sorted(vals)
    n = len(vs)
    return vs[n // 2] if n % 2 else (vs[n // 2 - 1] + vs[n // 2]) / 2


def with_peers(model, rows: dict[str, tuple], names: dict[str, str] | None = None, keys=KEYS):
    """The model with these peers' figures ({symbol: a value a key, None for one not stored}) and their medians."""
    names = {**{p.symbol: p.name for p in model.peers.members}, **(names or {})}
    members = [K.PeerMember(symbol=s, name=names.get(s, s), source=SRC, figures={k: fv(k, v, unit=u) for (k, u), v in zip(keys, vals) if v is not None})
               for s, vals in rows.items()]
    aggs = {}
    for i, (k, u) in enumerate(keys):
        got = [vals[i] for vals in rows.values() if vals[i] is not None]
        if len(got) >= 3 and k != "cap":
            aggs[k] = K.Aggregate(id=f"peers:{k}:median", metric=k, method="median", value=median(got), n=len(got), of=len(rows),
                                  members=[s for s, vals in rows.items() if vals[i] is not None], scope="peers", unit=u)
    peers = model.peers.model_copy(update={"members": members, "aggregates": aggs, "enough": len(members) >= 3})
    return model.model_copy(update={"peers": peers})


def tcs():
    return with_peers(CF.model("tcs"), TCS_PEERS)


def with_closes(model, months: int = 120, start: float = 60.0, end_year: int = 2026):
    """The model with a month-end price line (a US golden model holds none)."""
    out = []
    for i in range(months):
        k = end_year * 12 + 11 - (months - 1 - i)
        out.append(K.Close(date=date(k // 12, k % 12 + 1, 28).isoformat(), price=round(start * 1.018 ** i * (1 + 0.12 * math.sin(i / 5)), 2)))
    return model.model_copy(update={"price": model.price.model_copy(update={"closes_month_end": out})})


def us(n_peers: int = 7):
    """Microsoft with seven peers' figures and a price line, all in dollars."""
    rows = {"AAPL": (3900000.0, 58.0, 33.1, 26.9), "GOOGL": (3700000.0, 32.0, 27.5, 32.2), "ORCL": (560000.0, 14.2, 41.0, 21.1),
            "CRM": (245000.0, 11.0, 34.7, 17.9), "ADBE": (150000.0, 38.0, 21.2, 30.0), "NOW": (180000.0, 15.5, 98.0, 13.4),
            "INTU": (185000.0, 17.0, 47.9, 20.5)}
    names = {"AAPL": "Apple Inc.", "GOOGL": "Alphabet Inc.", "ORCL": "Oracle Corporation", "CRM": "Salesforce, Inc.", "ADBE": "Adobe Inc.",
             "NOW": "ServiceNow, Inc.", "INTU": "Intuit Inc."}
    rows = dict(list(rows.items())[:n_peers])
    keys = (("cap", "$ million"), ("roce", "%"), ("pe", "x"), ("net_margin", "%"))
    return with_closes(with_peers(CF.model("msft"), rows, names, keys))
