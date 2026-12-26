"""Which broker a sale in the tax report came through (web246): kept with each trade as its file is read, and said beside the sales so the page can
show one broker's alone. Nothing is worked out from it: the matching, the gains and the tax are the same whoever the broker is."""

SEVERAL = "Several brokers"


def plain(broker: str | None) -> str | None:
    """The broker, not which of its files it was ("Zerodha Console" is Zerodha); a file in the plain layout is said as that."""
    b = (broker or "").strip()
    return "A plain CSV" if b == "CSV" else b.removesuffix(" Console").removesuffix(" Kite")[:40] or None


def stamp(trades: list[dict], broker: str | None) -> list[dict]:
    """A file's trades with its broker's name on each."""
    b = plain(broker)
    return [{**t, "bk": b} for t in trades] if b else trades


def name_sales(years: list[dict], trades: list[dict], files: list[dict], key_of) -> None:
    """Each sale's broker, from the trades it came from: that company's sales of that day. A trade saved before brokers were kept has one only when
    every file is one broker's. A sale that came from no trade file (a fund's, a US share's) has none."""
    of_files = {plain(f.get("broker")) for f in files} - {None}
    lone = next(iter(of_files)) if len(of_files) == 1 else None
    by: dict[tuple, set] = {}
    for t in trades:
        if t["side"] == "S":
            by.setdefault((key_of(t), t["d"]), set()).add(t.get("bk") or lone)
    for y in years:
        for r in y["rows"]:
            got = by.get((r["key"], r["sold"])) if not r.get("mf") else None
            if got and None not in got:
                r["broker"] = next(iter(got)) if len(got) == 1 else SEVERAL
