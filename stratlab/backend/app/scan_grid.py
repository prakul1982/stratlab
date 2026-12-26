"""The trend scan's page (Release 249): every ready-made rule and every company of a group in one answer, so one look says who meets which.

A group's answer comes from the daily run, which reads the 500 largest companies of each market after the close (breadth.Runner, scan_presets.build). A stock of a
small group or a watchlist that the run doesn't read has its own candles read here, up to the same day. `now` reads a small group's charts as they stand (the session
still going, when it is). What a company is and how it moved (its sector, its distance from the year's high, its year) is the screener's own stored figure, never
worked out a second time; only the distance from the 200-day average and the small line of the past year are read from the stored closes."""
from . import closes, scan, scan_presets, screens

FACTS = ("name", "sector", "industry", "market_cap", "from_high", "chg_1y", "vol_x")
LINE = 36                          # points in a row's small line of the past year


def shape(values: list[float]) -> list[int]:
    """A year of closes as LINE whole numbers from 0 (its lowest) to 100 (its highest): enough for a line an inch wide."""
    v = [x for x in values if x is not None][-252:]
    if len(v) < 40:
        return []
    pts = [v[round(i * (len(v) - 1) / (LINE - 1))] for i in range(LINE)]
    lo, hi = min(pts), max(pts)
    return [round((p - lo) / (hi - lo) * 100) if hi > lo else 50 for p in pts]


def facts(region: str, symbols: list[str], lined: set[str]) -> dict[str, dict]:
    """{symbol: what is stored about it}; the line only for `lined` (the matches), which is what the page draws one for."""
    want, out = set(symbols), {}
    try:
        for r in screens.load_index(region).get("rows") or []:
            if r.get("symbol") in want:
                out[r["symbol"]] = {k: r.get(k) for k in FACTS}
    except Exception as e:             # a page without its sectors is still the scan
        print("scan grid: figures not read:", region, type(e).__name__, str(e)[:100])
    try:
        for s, line in closes.lines(region, symbols)["s"].items():
            v = [x for x in line if x is not None]
            got = out.setdefault(s, {})
            if len(v) >= 200:
                got["over_200"] = round((v[-1] / (sum(v[-200:]) / 200) - 1) * 100, 2)
            if s in lined:
                got["line"] = shape(v)
    except Exception as e:
        print("scan grid: closes not read:", region, type(e).__name__, str(e)[:100])
    return out


def rows_of(per: dict[str, dict], known: dict[str, dict], names: dict[str, dict]) -> list[dict]:
    """A row a company, matches or not: the most rules first, then its symbol."""
    out = []
    for sym, r in per.items():
        st, f = r.get("state") or {}, known.get(sym) or {}
        fresh = st.get("signal") or (("fresh" if (st.get("st_days") or 99) <= scan.FRESH else "st_s2") if "st_s2" in r["matches"] and st.get("st_days") is not None else None)
        out.append({"symbol": sym, "price": r["price"], "chg": r["chg"], "as_of": r["as_of"], **{k: st.get(k) for k in scan_presets.STATE}, "signal": fresh,
                    **{k: v for k, v in f.items() if k != "name"}, "name": f.get("name") or (names.get(sym) or {}).get("name"), "currency": "USD" if (names.get(sym) or {}).get("currency") == "USD" else "INR",
                    "matches": {pid: [m["days_ago"], m["day"], m["detail"]] for pid, m in r["matches"].items()}})
    return sorted(out, key=lambda r: (-len(r["matches"]), r["symbol"]))


def counts(rows: list[dict]) -> dict[str, int]:
    return {p["id"]: sum(1 for r in rows if p["id"] in r["matches"]) for p in scan_presets.PRESETS}
