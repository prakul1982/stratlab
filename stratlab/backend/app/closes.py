"""Every stock's daily closes of the last year and a bit, kept whole for one use: a period the reader types ("3 Mar to 19 Nov 2026") on the pages that
draw each company at its move (Movers, Breadth, Sector rotation, the Invest home; Release 241, the owner: "people can input whatever they want to").

Nothing here reads a price source. The daily breadth run already reads each stock's candles for its counts; as it goes it hands them here (`Keeper.add`),
and at its end one value a market is stored (closes:<region>): the days, and each stock's closes as whole numbers, each one less the one before it, so
2,000 stocks over 470 days are a little over a megabyte. The change between two days is worked out as the six fixed periods are (heatmap.changes): from
the last close on or before the first day to the last close on or before the last one, never the nearest step. An answer is shared by everyone for a while."""
from __future__ import annotations

import math
from array import array
from bisect import bisect_right
from datetime import date, timedelta

from . import db
from .intel.net import TTLCache
from .packed import pack, unpack

KEY = "closes:"                       # closes:<region> = packed {"day", "days": [...], "s": {symbol: "scale|c0,d1,,d3"}, "i": {group: the same}}
KEEP_DAYS = 470                       # calendar days kept (a usual run reads as many: breadth.RECENT_DAYS)
STALE_DAYS = 7                        # a stock whose last close is this much older than the period's end was suspended: no change over it
_docs = TTLCache(max_items=2, max_bytes=16 * 1024 * 1024)        # the last read market's closes, so a second pair of days doesn't read them again
_moves = TTLCache(max_items=60, max_bytes=8 * 1024 * 1024)       # (region, stored day, from, to) -> its answer
DOC_FOR, MOVES_FOR = 300, 3600


class Keeper:
    """Closes gathered stock by stock while the daily run goes: a day's place on one list of days and its close, six bytes each."""

    def __init__(self, through: str):
        self.through = through
        self.first = (date.fromisoformat(through) - timedelta(days=KEEP_DAYS)).isoformat()
        self.at: dict[str, int] = {}
        self.got: dict[str, tuple[array, array]] = {}
        self.index: dict[str, tuple[array, array]] = {}

    def _put(self, into: dict, name: str, pairs) -> None:
        where, what = array("H"), array("d")
        for d, c in pairs:
            if self.first <= d <= self.through and c and math.isfinite(c) and c > 0:
                where.append(self.at.setdefault(d, len(self.at)))
                what.append(c)
        if len(where) > 1:
            into[name] = (where, what)

    def add(self, symbol: str, bars: list[dict]) -> None:
        by: dict[str, float] = {}
        for b in bars or []:
            try:
                by[str(b["t"])[:10]] = float(b["c"])
            except (KeyError, TypeError, ValueError):
                continue
        self._put(self.got, symbol, by.items())

    def add_index(self, group: str, closes: dict[str, float] | None) -> None:
        self._put(self.index, group, (closes or {}).items())

    def doc(self, day: str) -> dict:
        days = sorted(self.at)
        place = {self.at[d]: i for i, d in enumerate(days)}
        line = lambda t: _line({place[w]: c for w, c in zip(*t)}, len(days))  # noqa: E731
        return {"day": day, "days": days, "s": {s: line(t) for s, t in self.got.items()}, "i": {g: line(t) for g, t in self.index.items()}}


def _line(at: dict[int, float], n: int) -> str:
    """A stock's closes on `n` days as text: a hundredth is the unit, a ten-thousandth for one that was ever under 100; a day without a close is blank."""
    scale, was, out = 10_000 if min(at.values()) < 100 else 100, 0, []
    for i in range(n):
        c = at.get(i)
        if c is None:
            out.append("")
        else:
            v = round(c * scale)
            out.append(str(v - was))
            was = v
    return f"{scale}|{','.join(out).rstrip(',')}"


def _closes(line: str, ends: tuple[int, int]) -> list[tuple[int, int] | None]:
    """For each place in `ends` (the earlier first): (the place of the last close at or before it, that close in the line's own unit), or None."""
    out, was, seen, parts = [], 0, None, line.partition("|")[2].split(",")
    start = 0
    for end in ends:
        for i in range(start, min(end + 1, len(parts))):
            if parts[i]:
                was += int(parts[i])
                seen = (i, was)
        start = max(start, end + 1)
        out.append(seen)
    return out


def save(region: str, keeper: Keeper, day: str) -> list[str] | None:
    """Store the run's closes; the first and last day held, for the pages' "Custom…" (heatmap.save keeps them with its rows)."""
    if not keeper.got:
        return None
    doc = keeper.doc(day)
    db.set_setting(KEY + region, pack(doc))
    clear()
    return [doc["days"][0], doc["days"][-1]]


def clear() -> None:
    _docs.clear()
    _moves.clear()


def load(region: str) -> dict:
    got = _docs.get(region)
    if got is None:
        got = unpack(db.get_setting(KEY + region) or "")
        if got.get("days"):
            _docs.set(region, got, DOC_FOR)
    return got


def series(region: str, symbol: str, through: str, n: int) -> list[tuple[str, float]]:
    """A stock's last `n` closes held on or before `through`, oldest first: [(day, close)]. Empty when none is held."""
    doc = load(region)
    days, line = doc.get("days") or [], (doc.get("s") or {}).get(symbol)
    if not line:
        return []
    scale, _, body = line.partition("|")
    out, was = [], 0
    for d, x in zip(days, body.split(",")):
        if x:
            was += int(x)
            if d <= through:
                out.append((d, was / int(scale)))
    return out[-n:]


class Unheld(ValueError):
    """The days asked for aren't held; the message says which are."""


def moves(region: str, start: str, end: str) -> dict:
    """The change in percent of every stock held, and of each group's index, from the last close on or before `start` to the last on or before `end`:
    {"from", "to" (the sessions those closes are of), "stocks": {symbol: change}, "index": {group: change}}. A stock with no close by `start` (it was
    listed later), or suspended by `end`, is left out."""
    from .dividends import day_words
    doc = load(region)
    days = doc.get("days") or []
    if days and end > days[-1]:                  # a run has stored a newer day since this copy was read
        _docs.clear()
        doc = load(region)
        days = doc.get("days") or []
    if len(days) < 2:
        raise Unheld("The daily closes for your own dates are stored after the next session. The fixed periods work now.")
    if start < days[0]:
        raise Unheld(f"The days held start on {day_words(days[0])}: give that day or a later one.")
    if end > days[-1]:
        raise Unheld(f"The newest day held is {day_words(days[-1])}: give that day or an earlier one.")
    ends = (bisect_right(days, start) - 1, bisect_right(days, end) - 1)
    if ends[0] >= ends[1]:
        raise Unheld("There was no trading day between those two days: give two days further apart.")
    key = (region, doc.get("day"), *ends)
    hit = _moves.get(key)
    if hit is not None:
        return hit
    stale = date.fromisoformat(days[ends[1]]) - timedelta(days=STALE_DAYS)

    def change(line: str) -> float | None:
        a, b = _closes(line, ends)
        if a is None or b is None or a[1] <= 0 or date.fromisoformat(days[b[0]]) < stale:
            return None
        return round((b[1] / a[1] - 1) * 100, 2)

    over = lambda lines: {k: c for k, v in (lines or {}).items() if (c := change(v)) is not None}  # noqa: E731
    out = {"from": days[ends[0]], "to": days[ends[1]], "stocks": over(doc.get("s")), "index": over(doc.get("i"))}
    _moves.set(key, out, MOVES_FOR)
    return out


def lines(region: str, symbols: list[str], groups: list[str] = ()) -> dict:
    """The stored closes themselves, for the few stocks a person holds: {"days": [...], "s": {symbol: [close or None, a place a day]}, "i": {group: the same}}.
    A stock that isn't held (an ETF, one listed on BSE alone) is left out."""
    doc = load(region)
    days = doc.get("days") or []

    def spread(line: str) -> list[float | None]:
        scale, _, text = line.partition("|")
        was, out = 0, []
        for part in text.split(",") if text else []:
            was += int(part) if part else 0
            out.append(round(was / int(scale), 4) if part else None)
        return out + [None] * (len(days) - len(out))
    return {"days": days, "s": {s: spread(doc["s"][s]) for s in symbols if s in (doc.get("s") or {})},
            "i": {g: spread(doc["i"][g]) for g in groups if g in (doc.get("i") or {})}}
