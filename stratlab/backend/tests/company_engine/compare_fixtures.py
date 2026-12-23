"""feat207cmp: the comparison deck's companies for its tests. The golden companies' models built from their frozen inputs (as
test_cdeck1b_golden builds them: no AI, no read), and hand-made banks (fake_company/fake_company2, every figure made up and round) under
names of their own, so a bank trio can be compared beside the golden HDFC Bank."""
from __future__ import annotations

import functools

from app.company_engine import serve
from app.company_engine.compare import refs as R
from app.company_engine.model import build as MB
from tests.company_engine import cdeck1a_fixtures as FX
from tests.company_engine import fake_company as F
from tests.company_engine import fake_company2 as F2

BUILT_AT = "2026-12-16T00:00:00+00:00"


@functools.lru_cache(maxsize=None)
def golden(slug: str):
    c = FX.companies()[slug]
    return serve.build(c["region"], c["symbol"], built_at=BUILT_AT, inputs=FX.golden(slug), readers=MB.Readers()).model


def renamed(m, symbol: str, name: str):
    """A hand-made model under another symbol and name (its own figures unchanged)."""
    return m.model_copy(update={"header": m.header.model_copy(update={"symbol": symbol, "name": name})})


def fake(key: str):
    if key == "ACMEBANK":
        return renamed(F2.bank_full(), "ACMEBANK", "Acme Bank Ltd")
    if key == "ZEDBANK":
        return renamed(F.bank_with_measures(), "ZEDBANK", "Zed Bank Ltd")
    if key == "USCO":                          # a second US company: the golden Microsoft's figures under another name
        return renamed(golden("msft"), "USCO", "Usco Corp")
    if key == "CEMX":
        return renamed(F2.cement_full(), "CEMX", "Cemx Cement Ltd")
    raise KeyError(key)


def model(key: str):
    """A golden company by its slug ("hdfcbank"), or a hand-made one by its symbol ("ACMEBANK")."""
    return fake(key) if key.isupper() else golden(key)


def compare_set(*keys: str) -> R.CompareSet:
    ms = [model(k) for k in keys]
    return R.CompareSet({m.header.symbol: m for m in ms}, [m.header.symbol for m in ms])


BANK_TRIO = ("hdfcbank", "ACMEBANK", "ZEDBANK")
PAIR = ("hindunilvr", "itc")
FOUR = ("hindunilvr", "itc", "maruti", "voltas")
FINANCIALS = ("hdfcbank", "bajfinance", "hdfclife")
CEMENT_PAIR = ("ultracemco", "CEMX")
US_PAIR = ("msft", "USCO")
MIXED = ("hdfcbank", "itc")
