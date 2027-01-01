"""B: the long piece kept (company plan 3.4): the 10-year Screener tables stored once per company, so a deck never depends on a live
Screener read (fragile, rate-limited) and builds the same from what is stored.

- What it keeps: the P&L, balance sheet, cash flow and Ratios tables, the quarters and the shareholding table of the page the app picked
  (Screener._pick: consolidated where filed), the page's basis, name, industry path and description, and the other basis page's P&L and
  balance sheet when that page is in the source's own cache (no read is made for it: `other_page` peeks the parsed-page cache).
- Where: the shared store (app/computed.py), kind "company:long", key [region, symbol]: one entry a company, replaced by the next whole
  read. The admin capture route (company_engine/inputs.long_piece) reads it back under the same kind and key.
- When: `keep` is called from main.deep_base after the company's Screener read came whole (rows in its results table), on the deep
  dive's own pool so the person's request never waits on it. No new read, no job, no loop: it rides a read that was happening anyway.
- Bound: each table to its last columns (TABLE_COLS) and rows (ROWS_MAX), the whole piece to MAX_BYTES of JSON (the shareholding table,
  then the quarters, dropped first, named in `trimmed`); a piece the same as the stored one (its content hash) is not written again.
  `sweep` removes the pieces of companies not opened for SWEEP_DAYS outside a kept set (the NIFTY 500), for a weekly idle turn to call.
- Restatements (K5): a past year's sales, profit, net worth, borrowings or cash from operations that moved by more than RESTATED_PCT
  from the stored piece to the new one is recorded in the piece's `restated` (the newest RESTATED_MAX), with both values and the day
  it was seen.
- Phase 3, the standalone summary: when the other page is the standalone one, its sales, net profit, equity capital, reserves and
  borrowings by year are also kept compactly as `standalone` ({"basis", "tables": {"pl", "balance"} with those rows only, "kept_at"}).
  A later whole read whose standalone page is not in the source's cache carries the stored summary forward (`carried` names the day it
  was kept), so the consolidated-against-standalone profit (figures/long.consolidation) is not lost between reads."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

from ...theme_engine import hashing
from . import long as L

KIND = L.LONG_KIND
SCHEMA = "company-long/1"
# R218: the readers' version a piece was read with. Release 217 read more of a statement (standalone accounts when the group's skip years; the
# US balance sheet's and cash flow's totals), and a piece kept before it is read again at the company's next click (current). Not in the hash.
READER_US = 5               # Release 262: 5, a US company's cash flow, capital spending, dividends, interest and depreciation as its newest report states them
READER = 4                  # Release 236: 4, an Indian company's filed capex and a US one's whole depreciation and amortisation; 3 (rel225), a US company's operating income as filed, its newest balance sheet and when its results came out
TABLES = ("pl", "balance", "cashflow", "ratios_table", "quarters", "shareholding")
TABLE_COLS = {"pl": 13, "balance": 13, "cashflow": 12, "ratios_table": 12, "quarters": 13, "shareholding": 12}
ROWS_MAX = 40
MAX_BYTES = 160 * 1024
DROP_ORDER = ("shareholding", "quarters")
SUMMARY_ROWS = {"pl": ("Sales", "Revenue", "Net Profit", "EPS"), "balance": ("Equity Capital", "Reserves", "Borrowings", "Borrowing")}
RESTATED_PCT = 1.0
RESTATED_MAX = 40
SWEEP_DAYS = 180
RESULTS_DAYS_MAX = 12
LANDED_MAX = 200
_landed: dict[tuple[str, str], float] = {}


def _table(t, cols_max: int) -> dict | None:
    if not isinstance(t, dict) or not t.get("cols") or not isinstance(t.get("rows"), dict):
        return None
    cols = list(t["cols"])
    keep = min(len(cols), cols_max)
    rows = {}
    for label, vals in list(t["rows"].items())[:ROWS_MAX]:
        vals = list(vals or [])
        vals = vals + [None] * (len(cols) - len(vals))
        rows[str(label)] = [v if isinstance(v, (int, float)) and not isinstance(v, bool) else None for v in vals[len(cols) - keep:len(cols)]]
    gone = {"capex_uncovered": [str(c) for c in t["capex_uncovered"]]} if t.get("capex_uncovered") else {}        # (screener.with_capex)
    return {"cols": [str(c) for c in cols[len(cols) - keep:]], "rows": rows, **gone}


def _size(x) -> int:
    return len(json.dumps(x, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8"))


def summary_of(other: dict | None, kept_at: str) -> dict | None:
    """The standalone summary (see the module's note) of a piece's `other` block, or None when it is not the standalone page's (pure)."""
    if not isinstance(other, dict) or other.get("basis") != "standalone" or not isinstance(other.get("tables"), dict):
        return None
    tables = {}
    for k, starts in SUMMARY_ROWS.items():
        t = other["tables"].get(k)
        if isinstance(t, dict) and t.get("cols"):
            rows = {lab: v for lab, v in (t.get("rows") or {}).items() if str(lab).strip().lower().startswith(tuple(x.lower() for x in starts))}
            if rows:
                tables[k] = {"cols": list(t["cols"]), "rows": rows}
    return {"basis": "standalone", "tables": tables, "kept_at": kept_at} if tables.get("pl") else None


def piece_of(page: dict, region: str, symbol: str, other: dict | None = None, kept_at: str | None = None) -> dict | None:
    """The long piece of one whole Screener page (pure). None when the page holds no results table (not whole: nothing is kept)."""
    if not isinstance(page, dict) or not (page.get("pl") or {}).get("cols"):
        return None
    whole = {**page, **(page.get("whole") or {})}          # (rel265: every period is kept; what the deck reads is on one basis, ComputedStore.get)
    tables = {k: t for k in TABLES if (t := _table(whole.get(k), TABLE_COLS[k])) is not None}
    oth = None
    if isinstance(other, dict) and (other.get("pl") or {}).get("cols"):
        ob = "standalone" if (page.get("basis") or "consolidated") == "consolidated" else "consolidated"
        oth = {"basis": ob, "tables": {k: t for k in ("pl", "balance") if (t := _table(other.get(k), TABLE_COLS[k])) is not None}}
    out = {"schema": SCHEMA, "reader": READER_US if region == "US" else READER, "region": region, "symbol": symbol, "basis": page.get("basis") or "consolidated",
           "basis_note": page.get("basis_note") or "", "name": page.get("name") or "", "industry_path": list(page.get("industry_path") or [])[:4],
           "about": str(page.get("about") or "")[:1200], "bank": bool(page.get("bank")), "unit": page.get("unit") or "",
           "url": page.get("url") or "", "fetched_at": page.get("fetched_at") or "", "tables": tables, "other": oth}
    if page.get("scale_left_out"):               # ov252: the years filed at the wrong scale, for the deck to say so (figure_scale)
        out["scale_left_out"] = [str(y) for y in page["scale_left_out"]]
    if page.get("years_apart"):                  # rel265: periods on another basis left out (data_rules.one_basis), for the deck to say so
        out["years_apart"] = True
    if page.get("results_days"):                 # R211: a US company's earnings releases' days (figures/us_long), for its results-day moves
        out["results_days"] = [str(d)[:10] for d in page["results_days"]][-RESULTS_DAYS_MAX:]
    if page.get("results_when") and out.get("results_days"):         # rel225: and whether each came out before the open, in the session or after it
        out["results_when"] = {d: str(w) for d, w in page["results_when"].items() if d in out["results_days"]}
    if isinstance(page.get("balance_now"), dict):                    # rel225: the newest quarter's balance sheet (latest_figures.balance_now)
        out["balance_now"] = dict(page["balance_now"])
    out["kept_at"] = kept_at or datetime.now(timezone.utc).isoformat(timespec="minutes")
    std = summary_of(oth, out["kept_at"])
    if std:
        out["standalone"] = std
    out["hash"] = piece_hash(out)
    trimmed = []
    for k in DROP_ORDER:
        if _size(out) <= MAX_BYTES:
            break
        if tables.pop(k, None) is not None:
            trimmed.append(k)
    if _size(out) > MAX_BYTES:
        return None
    if trimmed:
        out["trimmed"] = trimmed
    return out


def piece_hash(piece: dict) -> str:
    """The content hash a piece is compared by: its basis, tables, other page and (phase 3) standalone summary; a piece with no summary
    hashes as before."""
    return hashing.content_hash({k: piece.get(k) for k in ("basis", "tables", "other", *(k for k in ("standalone", "results_days", "results_when", "balance_now") if piece.get(k)))})


def carry_standalone(old: dict | None, new: dict) -> dict:
    """`new` with the stored piece's standalone summary carried forward when the new read has none and its basis is the same (pure)."""
    if new.get("standalone") or not isinstance(old, dict) or old.get("basis") != new.get("basis"):
        return new
    std = old.get("standalone") or summary_of(old.get("other"), str(old.get("kept_at") or ""))
    if not isinstance(std, dict) or not (std.get("tables") or {}).get("pl"):
        return new
    out = {**new, "standalone": {**std, "carried": str(std.get("carried") or std.get("kept_at") or "")[:10]}}
    out["hash"] = piece_hash(out)
    return out


def with_kept_capex(region: str, symbol: str, page: dict, store=None) -> dict:
    """Release 236: `page` with the purchases of fixed assets the stored piece holds, where the source's breakdown couldn't be read this time
    (screener.with_lines: capex_unread): a past year's filed line doesn't change. A year the piece doesn't hold stays unknown. Never raises."""
    t = page.get("cashflow") if isinstance(page.get("cashflow"), dict) else {}
    if not page.get("capex_unread") or not t.get("cols"):
        return page
    try:
        old = (store or ComputedStore()).get(region, symbol)
        was = (old.get("tables") or {}).get("cashflow") or {} if isinstance(old, dict) and old.get("basis") == (page.get("basis") or "consolidated") else {}
        row = next((v for k, v in (was.get("rows") or {}).items() if str(k).lower().startswith("capex")), None)
        if not row:
            return page
        held = {str(c).strip(): v for c, v in zip(was.get("cols") or [], row)}
        gone = {str(c).strip() for c in was.get("capex_uncovered") or []}
        cols = [str(c).strip() for c in t["cols"]]
        return {**{k: v for k, v in page.items() if k != "capex_unread"},
                "cashflow": {**t, "rows": {**(t.get("rows") or {}), "Capex": [held.get(c) for c in cols]},
                             "capex_uncovered": [c for c in cols if c not in held or c in gone]}}
    except Exception as e:
        print("company long: kept capex:", region, symbol, type(e).__name__, str(e)[:100])
        return page


def _k1_values(piece: dict) -> dict[tuple[str, str], float]:
    """{(year label, line): value} of the K1 lines in a piece."""
    tables = piece.get("tables") or {}
    years, keys, _raw = L._years_and_keys(tables.get("pl"))
    vals, _labels = L.table_values(tables, keys)
    out = {}
    for line in L.K1_LINES:
        for y, v in zip(years, vals.get(line) or []):
            if v is not None:
                out[(y.label, line)] = float(v)
    return out


def restated(old: dict | None, new: dict, seen_at: str) -> list[dict]:
    """The new piece's restatements: its own earlier ones carried over, and each K1 line of a year both pieces hold that moved by more
    than RESTATED_PCT (the newest RESTATED_MAX kept)."""
    if not isinstance(old, dict) or not old.get("tables") or old.get("basis") != new.get("basis"):      # R217: another basis restates nothing
        return list(new.get("restated") or [])[:RESTATED_MAX]
    a, b = _k1_values(old), _k1_values(new)
    found = []
    for (year, line), now in sorted(b.items()):
        before = a.get((year, line))
        if before is None:
            continue
        base = abs(before) if before else abs(now)
        if base and abs(now - before) / base * 100 > RESTATED_PCT:
            found.append({"year": year, "line": line, "before": before, "now": now, "seen_at": seen_at[:10]})
    seen = {(x["year"], x["line"], x["now"]) for x in found}
    carried = [x for x in old.get("restated") or [] if isinstance(x, dict) and (x.get("year"), x.get("line"), x.get("now")) not in seen
               and (x.get("year"), x.get("line")) not in {(f["year"], f["line"]) for f in found}]
    return (found + carried)[:RESTATED_MAX]


def on_one_basis(piece: dict) -> dict:
    """Release 265: an Indian company's kept tables under the rule its page is read by (data_rules.one_basis), a piece kept before the rule among them. The hash stays the piece's own."""
    from ... import data_rules
    tables = piece.get("tables")
    if not isinstance(tables, dict) or not tables.get("pl") or not tables.get("quarters"):
        return piece
    got = data_rules.one_basis(tables)
    return piece if got is tables else {**piece, "years_apart": True, "whole": got["whole"], "tables": {k: got[k] for k in tables}}


class ComputedStore:
    """The shared store, as the capture route reads it (computed.get / computed.put under KIND, key [region, symbol])."""

    def get(self, region: str, symbol: str) -> dict | None:
        from ... import computed
        hit = computed.get(KIND, [region, symbol], count=False)
        piece = hit.get("value") if isinstance(hit, dict) and isinstance(hit.get("value"), dict) else None
        return on_one_basis(piece) if region == "IN" and piece else piece

    def put(self, region: str, symbol: str, value: dict) -> bool:
        from ... import computed
        return computed.put(KIND, [region, symbol], value, label=f"{region}:{symbol}", region=region) is not None


def other_page(screener, source_symbol: str, basis: str) -> dict | None:
    """The other basis page of a company, from the Screener source's own parsed-page cache only (never a read): the standalone page when
    the picked one is consolidated, and the other way round. None when it is not in the cache."""
    if screener is None or not source_symbol:
        return None
    base = f"/company/{source_symbol}/"
    path = base if (basis or "consolidated") == "consolidated" else base + "consolidated/"
    try:
        hit = screener.cache.get(("parsed", path))
    except Exception:
        return None
    p = hit[1] if isinstance(hit, tuple) and len(hit) == 2 else None
    return p if isinstance(p, dict) else None


def keep(region: str, symbol: str, page: dict, screener=None, source_symbol: str | None = None, store=None,
         now: str | None = None) -> dict | None:
    """Keep one company's long piece from a whole Screener page (see the module's note). Returns what was stored, or None when nothing
    was (not whole, the same as the stored piece, or too large). Never raises: a piece not kept is a data gap, never a failed request."""
    try:
        store = store or ComputedStore()
        now = now or datetime.now(timezone.utc).isoformat(timespec="minutes")
        other = other_page(screener, source_symbol or symbol, str((page or {}).get("basis") or "consolidated"))
        new = piece_of(page, region, symbol, other, kept_at=now)
        if new is None:
            return None
        old = store.get(region, symbol)
        new = carry_standalone(old, new)
        if current(old) and old.get("hash") == new["hash"]:
            return None
        new["restated"] = restated(old, new, now)
        if not store.put(region, symbol, new):
            return None
        _landed.pop((region, symbol), None)
        _landed[(region, symbol)] = time.time()
        while len(_landed) > LANDED_MAX:
            _landed.pop(next(iter(_landed)))
        return new
    except Exception as e:
        print("company long: not kept:", region, symbol, type(e).__name__, str(e)[:100])
        return None


def current(piece: dict | None) -> bool:
    """Whether a stored piece was read with today's readers (READER); an older one is read again at the company's next click."""
    return isinstance(piece, dict) and int(piece.get("reader") or 1) >= (READER_US if piece.get("region") == "US" else READER)


def landed_at(region: str, symbol: str) -> float:
    """When this process last stored a piece for the company (0 when it has not): a deck or workbook begun before it lacks its figures."""
    return _landed.get((region, symbol), 0.0)


def sweep(keep_symbols: set[str], today: datetime | None = None, days: int = SWEEP_DAYS) -> int:
    """Remove the long pieces not written or read for `days` whose company is outside `keep_symbols` ("IN:TCS"); the count removed. For
    a weekly idle turn (nothing schedules it in phase 1)."""
    from ... import computed
    cut = ((today or datetime.now(timezone.utc)) - timedelta(days=days)).timestamp()
    gone = 0
    for hk, e in list((computed.index(KIND).get("entries") or {}).items()):
        if str(e.get("label") or "") in keep_symbols:
            continue
        if max(float(e.get("at") or 0), float(e.get("last") or 0)) < cut and computed.remove(KIND, hk):
            gone += 1
    return gone
