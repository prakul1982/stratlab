"""Release 241: an issue price no list has published, taken from the exchange's listing-day file (the "previous close" of a share's first
trading day is the base price it starts from), only inside the issue's band, with its source kept, and dropped for a published one."""
from datetime import date, datetime, timezone

import pytest

from app import main  # noqa: F401, I001  (first: the app loads the newsletter job before the modules built on it)
from app import exchange_days, ipo, ipo_history, official_close

HEAD = "TradDt,TckrSymb,SctySrs,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric\n"
NOW = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)


def issue(sym="FIBE", listing="2026-12-17", low=170.0, high=179.0, **more):
    return {"id": f"in-{sym.lower()}", "market": "IN", "segment": "mainboard", "name": f"{sym} Limited", "symbol": sym, "open": "2026-12-10", "close": "2026-12-14",
            "listing": listing, "low": low, "high": high, "exchanges": ["NSE"], "currency": "INR", "nkey": sym.lower(), **more}


@pytest.fixture()
def file(monkeypatch):
    """The listing day's cash file with the given rows; the list of the days read."""
    reads = []

    def put(*rows):
        monkeypatch.setattr(exchange_days, "cash_closes", lambda files, day: reads.append(day) or exchange_days.cash_rows(HEAD + "\n".join(rows) + "\n"))
        return reads
    monkeypatch.setattr(official_close, "_src", {**official_close._src, "files": lambda: "files"})
    monkeypatch.setattr(ipo, "_official", lambda sym, d, now, fetch: None)
    return put


@pytest.mark.parametrize("sym,series,low,high,line,want", [
    ("FIBE", "EQ", 170, 179, "177.95,180.00,171.00,172.10,172.10,179.00", 179.0),            # main board, at the band's top
    ("MEHTAHITEC", "BE", 225, 240, "270.00,280.00,260.00,262.00,262.00,232.00", 232.0),        # priced inside the band: the file's own figure, never the top
    ("HARITIND", "SM", 114, 120, "114.00,115.00,108.00,109.50,109.50,120.00", 120.0),          # an NSE SME issue
    ("RUNWALENTR", "EQ", 290, 302, "300.00,310.00,299.00,301.00,301.00,305.00", None),         # outside its band
    ("GOVIN", "SM", 169, 178, "142.40,150.00,140.00,141.00,141.00,0.00", None),                # none given
    ("LATER", "EQ", 100, 110, "104.00,106.00,101.00,103.00,103.00,104.35", None),              # an ordinary close: not a first day after all
])
def test_a_missing_issue_price_comes_from_the_listing_days_base_price(file, sym, series, low, high, line, want):
    file(f"2026-12-17,{sym},{series},{line}")
    row = issue(sym, low=low, high=high)
    assert ipo.listing_day_prices(row, NOW)["open"] == float(line.split(",")[0])
    assert row.get("price") == want and row.get("price_source") == (ipo.FROM_LISTING_DAY if want else None)


def test_without_a_band_or_a_file_the_price_stays_missing(file, monkeypatch):
    file("2026-12-17,FIBE,EQ,177.95,180.00,171.00,172.10,172.10,179.00")
    row = issue(low=None, high=None)
    ipo.listing_day_prices(row, NOW)
    assert row.get("price") is None and row["listing_px"]["base"] == 179.0
    monkeypatch.setattr(exchange_days, "cash_closes", lambda files, day: None)
    row = issue()
    assert ipo.listing_day_prices(row, NOW) is None and row.get("price") is None               # never the band's top for want of a file


def test_a_row_kept_before_this_is_read_again_once_and_its_changes_are_worked_out(file):
    reads = file("2026-12-17,FIBE,EQ,177.95,180.00,171.00,172.10,172.10,179.00")
    old = issue(listing_px={"day": "2026-12-17", "open": 177.95, "close": 172.1}, listing_px_tried="2026-12-18",
                perf={"issue_price": None, "listing_price": 177.95, "latest": 168.0, "latest_date": "2026-12-24", "listed": "2026-12-17", "basis": "prices"})
    assert ipo.wants_listing_day(old, NOW) and ipo.backfill_listing_days([old], NOW) == 1
    assert not ipo.wants_listing_day(old, NOW) and ipo.backfill_listing_days([old], NOW) == 0 and len(reads) == 1
    got = ipo.list_row(old, NOW)
    assert got["price"] == 179.0 and got["price_source"] == ipo.FROM_LISTING_DAY
    assert got["perf"]["change_pct"] == round((168 / 179 - 1) * 100, 2) and got["perf"]["listing_change_pct"] == round((177.95 / 179 - 1) * 100, 2)
    priced = issue(price=179.0, listing_px={"day": "2026-12-17", "open": 177.95, "close": 172.1})
    assert not ipo.wants_listing_day(priced, NOW)                                              # a published price: nothing more is read


def test_a_second_read_that_fails_keeps_the_listing_day_it_had(file, monkeypatch):
    file()
    kept = {"day": "2026-12-17", "open": 177.95, "close": 172.1}
    assert ipo.listing_day_prices(issue(listing_px=dict(kept)), NOW) == kept
    monkeypatch.setattr(exchange_days, "cash_closes", lambda files, day: (_ for _ in ()).throw(RuntimeError("down")))
    assert ipo.listing_day_prices(issue(listing_px=dict(kept)), NOW) == kept


def test_a_published_price_replaces_it_and_the_history_keeps_which_is_which():
    ours = issue(price=179.0, price_source=ipo.FROM_LISTING_DAY)
    past = {"symbol": "FIBE", "name": "FIBE Limited", "series": "EQ", "segment": "mainboard", "open": "2026-12-10", "close": "2026-12-14", "listing": "2026-12-17",
            "low": 170.0, "high": 179.0, "price": None}
    read = lambda price: next(r for r in ipo.merge_india([ours], {"past": [{**past, "price": price}]}, [], [], [], [], date(2026, 12, 26)) if r["symbol"] == "FIBE")      # noqa: E731
    assert (read(None)["price"], read(None)["price_source"]) == (179.0, ipo.FROM_LISTING_DAY)                                                          # still none: kept
    assert read(178.0)["price"] == 178.0 and "price_source" not in read(178.0)
    kept = ipo_history.merge([ours], [past], [], date(2026, 12, 26))[0]
    assert (kept["price"], kept["price_source"]) == (179.0, ipo.FROM_LISTING_DAY)
    assert "price_source" not in ipo_history.merge([ours], [{**past, "price": 178.0}], [], date(2026, 12, 26))[0]
    # two rows of one issue joined: the published price wins whichever row stays, and never takes the other's source
    for a, b in ((ours, issue(price=178.0, symbol=None, id="in-bse-1", exchanges=["BSE"])), (issue(price=178.0), {**ours, "symbol": None, "id": "in-bse-1"})):
        one, = ipo.dedupe_india([dict(a), dict(b)])
        assert one["price"] == 178.0 and "price_source" not in one
