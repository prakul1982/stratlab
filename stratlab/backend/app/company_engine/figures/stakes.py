"""rel215: what an Indian company owns in other listed companies, worked out from those companies' own filings: each quarter's shareholding
pattern names every promoter-group member and every public holder above 1% (shareholders.py, stored), so the patterns that name this company
say what it holds. (The deck review's F20: Bajaj Holdings, whose worth is its stakes in Bajaj Auto and Bajaj Finserv, had a page of a
lender's measures and nothing of what it owns; Grasim, Vedanta, Bajaj Finserv and M&M had none of theirs either.)

- `stored(symbol, name)`: the patterns that name it, asked of the database by its name (`patterns`: only the rows that hold it leave the
  database, never the whole index), each confirmed by the name itself (`same`), with the company's market value from the stored index.
- `stakes(inputs, own_cap)`: the model's block. A stake's worth is its share of that company's market value; the largest first. Only stakes
  held in the company's own name count: one held through a subsidiary is filed under the subsidiary's name.
- `worth_a_page`: a deck draws them from PAGE_MIN % of the company's own market value.

No total here is a valuation: unlisted businesses, cash, debt and the tax on a sale are not in it, and the page says so."""
from __future__ import annotations

import re
from datetime import date

from ...intel.net import TTLCache
from ..contracts import ListedStake, ListedStakes

PAGE_MIN = 10.0                         # % of the company's own market value its listed stakes are worth before a page of them is drawn
KEEP = 25
OLD_DAYS = 400                          # a pattern older than this says nothing of today
SCAN_MAX = 200                          # stored patterns sent for one name (a bank or a group's parent is named in a few dozen)
GENERIC = frozenset({"LIMITED", "COMPANY", "CORPORATION", "PRIVATE", "INDIA", "THE"})
KEPT_S = 6 * 3600                       # a name's answer is kept this long: patterns come once a quarter, a deck may be opened many times a day
_kept = TTLCache(max_items=300, max_bytes=4 * 1024 * 1024)
HOLDING = re.compile(r"\bholding compan(?:y|ies)\b", re.I)


def _core(name: str) -> tuple[str, ...]:
    """A company's name as words, its legal form's last words and a leading "The" off ("BAJAJ HOLDINGS AND INVESTMENT")."""
    from ... import shareholders
    w = shareholders.norm(name).split()
    while w and w[0] == "THE":
        w = w[1:]
    while len(w) > 1 and w[-1] == "LIMITED":
        w = w[:-1]
    return tuple(w)


def same(a: str, b: str) -> bool:
    """Whether two filed names are one company's: the same words, or one of three words or more cut short of the other's generic ending
    ("Pilani Investment And Industries" and "... Corporation Limited"). A fund, trust or subsidiary of the name is not ("Tata Steel Long
    Products", "Bajaj Finserv Flexi Cap Fund")."""
    x, y = _core(a), _core(b)
    if not x or not y:
        return False
    if x == y:
        return True
    s, t = sorted((x, y), key=len)
    return len(s) >= 3 and t[:len(s)] == s and all(w in GENERIC for w in t[len(s):])


def patterns(name: str) -> list[str]:
    """The database's text patterns for a stored pattern naming the company: its first two words as a filed name begins, with or without "The",
    and one or two characters between them ("BAJAJ HOLDINGS", "GAIL (India)"; three or five for "&" and "and"); [] for a name too short to ask
    by. They only choose the rows sent: `same` decides."""
    w = [x for x in _core(name) if re.fullmatch(r"[A-Z0-9]+", x)]
    if not w or len(w[0]) < 2:
        return []
    if len(w) == 1:
        mids, last = ["_", "__"], "L"                       # "ITC Limited", "ITC Ltd."
    elif w[1] == "AND":
        if len(w) < 3:
            return []
        mids, last = ["___", "_____"], w[2]
    else:
        mids, last = ["_", "__"], w[1]
    return [f'%"{the}{w[0]}{m}{last}%' for the in ("", "THE ") for m in mids]


def of_pattern(co: dict, names: list[str], today: date) -> dict | None:
    """The company's stake in one stored pattern ({"name", "q": {quarter: {rows}}}): its latest quarter, with the change on the quarter
    before; None when the latest quarter does not name it or is too old."""
    from ... import shareholders
    qs = co.get("q") if isinstance(co.get("q"), dict) else {}
    days = sorted(d for d in qs if isinstance(qs.get(d), dict))
    if not days:
        return None
    try:
        if (today - date.fromisoformat(days[-1])).days > OLD_DAYS:
            return None
    except ValueError:
        return None

    def held(d):
        rows = [r for r in shareholders._rows(qs[d]) if any(same(r["name"], n) for n in names)]
        return (round(sum(r["pct"] for r in rows), 4), sum(r["shares"] for r in rows)) if rows else None
    now = held(days[-1])
    if not now or now[0] <= 0 or now[0] > 100:
        return None
    before = held(days[-2]) if len(days) > 1 else None
    return {"pct": now[0], "shares": now[1], "quarter": days[-1], "prev_pct": before[0] if before else None,
            "filed": str(qs[days[-1]].get("filed") or "")[:10] or None, "url": str(qs[days[-1]].get("url") or "")}


def stored(region: str, symbol: str, name: str | None, today: date) -> dict | None:
    """{"rows": [{symbol, name, pct, prev_pct, shares, quarter, filed, url, cap}], "names": [...]} from what is stored; None when the
    company's name is not known or too short to ask by. Nothing is read from a source."""
    if region != "IN":
        return None
    from ... import db, shareholders
    from ...intel import routes
    own = db.json_value(db.get_setting(shareholders.KEY + symbol), {}) or {}
    names = [str(n) for n in dict.fromkeys([own.get("name"), name]) if n]
    asked = list(dict.fromkeys(p for n in names for p in patterns(n)))
    if not asked:
        return None
    found = _kept.get(symbol)
    if found is None:
        found = []
        for key, raw in db.settings_like(shareholders.KEY, asked, SCAN_MAX):
            sym = key[len(shareholders.KEY):]
            co = db.json_value(raw, {}) or {}
            got = of_pattern(co, names, today) if sym != symbol else None
            if got:
                found.append({"symbol": sym, "name": str(co.get("name") or sym), **got})
        _kept.set(symbol, found, KEPT_S)
    index = {r.get("symbol"): r for r in routes.index_rows(region) if isinstance(r, dict)}
    rows = [{**r, "name": str((index.get(r["symbol"]) or {}).get("name") or r["name"]), "cap": (index.get(r["symbol"]) or {}).get("market_cap")} for r in found]
    return {"names": names, "rows": sorted(rows, key=lambda x: x["symbol"])}


def forget() -> None:
    """Drop the kept answers (between tests)."""
    _kept.clear()


def holding_company(inputs: dict) -> bool:
    """Whether the exchange files it as a holding company."""
    from ..family import industry_path
    return any(HOLDING.search(str(p or "")) for p in industry_path(inputs))


def stakes(inputs: dict, own_cap: float | None, unit: str = "", insurer: bool = False) -> ListedStakes:
    """The model's block from the capture's "stakes" part. An insurer's stakes back its policies (LIC's came to more than its own market value):
    they are not what its shareholders own, so it has none here. Pure."""
    got = inputs.get("stakes") if isinstance(inputs.get("stakes"), dict) else None
    hc = inputs.get("region") == "IN" and holding_company(inputs)
    if got is None or insurer:
        return ListedStakes(holding_company=hc)

    def n(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    rows = []
    for r in got.get("rows") or []:
        pct, cap, before = n(r.get("pct")), n(r.get("cap")), n(r.get("prev_pct"))
        if pct is None:
            continue
        rows.append(ListedStake(symbol=str(r.get("symbol") or ""), name=str(r.get("name") or r.get("symbol") or ""), pct=round(pct, 2),
                                change_pts=round(pct - before, 2) if before is not None else None,
                                value=round(cap * pct / 100, 2) if cap and cap > 0 else None, quarter=str(r.get("quarter") or ""),
                                filed=r.get("filed") or None, url=str(r.get("url") or "")))
    rows.sort(key=lambda x: (-(x.value or 0.0), -x.pct, x.symbol))
    rows = rows[:KEEP]
    total = round(sum(x.value for x in rows if x.value is not None), 2) if any(x.value is not None for x in rows) else None
    return ListedStakes(rows=rows, total=total, unit=unit, holding_company=hc, read=True,
                        of_cap=round(total / own_cap * 100, 2) if total is not None and own_cap and own_cap > 0 else None)


def worth_a_page(s: ListedStakes) -> bool:
    return bool(s.rows) and s.of_cap is not None and s.of_cap >= PAGE_MIN
