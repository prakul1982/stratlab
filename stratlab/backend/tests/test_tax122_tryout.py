"""tax122: the advance-tax try-out for a visitor (app/tax_tryout.py, GET /public/tax-tryout/sample, POST /public/tax-tryout).

A visitor with no account uploads a broker's tax P&L or tradebook and gets the tax report's summary and the advance tax by each due date:
the same functions the signed-in pages call, nothing stored, limited per address, size-capped."""
import copy
import json
import re
from datetime import date
from pathlib import Path

import pytest

from app import holdings_file as hf, money_advance_tax as adv, tax_lots as T, tax_tryout
from tests import world

FIX = Path(__file__).parent / "fixtures" / "tradebooks"
TODAY = date(2026, 12, 3)
BROKER_FILES = {"zerodha_tax_pnl.xlsx": "Zerodha", "zerodha_console_tradebook.csv": "Zerodha Console", "groww_order_history.xlsx": "Groww",
                "upstox_tradebook.csv": "Upstox", "angel_one_tradebook.xlsx": "Angel One", "icici_direct_tradebook.csv": "ICICI Direct",
                "hdfc_securities_tradebook.xls": "HDFC Securities"}


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    from app import money_routes
    monkeypatch.setattr(money_routes, "today", lambda: TODAY)
    tax_tryout._reads.clear()
    tax_tryout._samples.clear()
    tax_tryout._total, tax_tryout._hour = 0, ""
    yield built
    built["close"]()


def post(c, name: str, data: bytes | None = None, ip: str = "203.0.113.7"):
    raw = data if data is not None else (FIX / name).read_bytes()
    return c.post("/public/tax-tryout", params={"filename": name}, content=raw, headers={"Content-Type": "application/octet-stream", "X-Forwarded-For": ip})


def settings_snapshot(w) -> str:
    return json.dumps(copy.deepcopy(w["db"].tables), sort_keys=True, default=str)


# ---------- the sample ----------
def test_sample_gives_the_summary_and_the_instalments_with_no_sign_in(w):
    r = w["client"].get("/public/tax-tryout/sample")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["sample"] is True and d["fy"] == 2026 and d["label"] == "FY 2026-27"
    y = d["year"]
    assert y["stcg"]["net"] == 100000 and y["ltcg"]["net"] == 500000
    assert y["exemption"] == {"limit": 125000.0, "used": 125000.0, "left": 0.0} and y["ltcg_taxable"] == 375000
    assert y["intraday"]["count"] == 1 and y["fno"]["net"] == 45000
    a = d["advance"]
    assert a["due"] and a["tax"] == y["tax"] > 0
    by = {i["date"]: i for i in a["instalments"]}
    assert [i["pct"] for i in a["instalments"]] == [0.15, 0.45, 0.75, 1.0]
    assert by["2026-12-15"]["required"] == pytest.approx(0.75 * a["tax"], abs=0.01) and by["2027-03-15"]["required"] == a["tax"]
    assert a["by_dec"]["label"] == "15 Dec 2026" and a["by_mar"]["label"] == "15 Mar 2027"
    assert "Sample" in json.dumps(d) and "RELIANCE" not in json.dumps(d).upper()


def test_the_numbers_are_the_existing_code_not_new_rules(w):
    """The same trades through tax_lots and the Pro advance schedule (no TDS, nothing paid) give the page's figures."""
    trades, biz = tax_tryout.sample_trades(TODAY)
    c = T.compute(trades, {}, {}, TODAY.isoformat())
    eq, un = T.split_units(c)
    y = T.years_with_total([2026], eq, c["intraday"], [], un, c["names"], biz, {}, {}, limit=0)[2026]
    tax = y["total"]["rounded"]["tax"]
    s = adv.schedule(2026, tax, [tax] * 4, 0.0, [], TODAY, True, False)
    got = tax_tryout.sample()
    assert got["advance"]["tax"] == tax and s["due"]
    assert got["advance"]["by_dec"]["required"] <= round(0.75 * tax, 2) + 0.01
    assert [i["date"] for i in got["advance"]["instalments"]] == [d["date"] for d in adv.due_dates(2026)]


def test_gains_after_a_due_date_fall_in_the_later_instalments(w):
    """A sale after 15 Dec is not in the December amount (section 234C's proviso, as money_advance_tax works it)."""
    trades, biz = tax_tryout.sample_trades(TODAY)
    trades += [{**trades[0], "d": "2026-12-20", "side": "B", "price": 1000.0, "qty": 500.0}, {**trades[0], "d": "2027-02-01", "side": "S", "price": 3000.0, "qty": 500.0}]
    out = tax_tryout.work_out(trades, biz, {}, date(2027, 2, 2))
    a = out["advance"]
    assert a["by_dec"]["required"] < 0.75 * a["tax"] and a["by_mar"]["required"] == a["tax"]


# ---------- uploads ----------
@pytest.mark.parametrize("name,broker", BROKER_FILES.items())
def test_each_supported_brokers_file_reads_with_no_sign_in(w, name, broker):
    r = post(w["client"], name)
    assert r.status_code == 200, (name, r.text)
    d = r.json()
    assert d["broker"].startswith(broker.split()[0]) and d["sample"] is False and d["read"] > 0
    assert d["advance"]["instalments"][2]["date"] == "2026-12-15" and "year" in d


def test_nothing_is_stored_for_a_visitor(w):
    # the first read may warm the app's shared caches (the exchange's ISIN list, source health): none of them is the visitor's
    assert post(w["client"], "zerodha_tax_pnl.xlsx").status_code == 200
    keys = {r.get("key", "") for r in w["db"].tables.get("app_settings", [])}
    assert not [k for k in keys if re.search(r"tax|trade|advtax|lots", k, re.I)], keys
    before = settings_snapshot(w)
    for name in ("zerodha_tax_pnl.xlsx", "groww_order_history.xlsx", "upstox_tradebook.csv"):
        assert post(w["client"], name).status_code == 200
    assert w["client"].get("/public/tax-tryout/sample").status_code == 200
    assert settings_snapshot(w) == before, "the database changed: a visitor's file or result was kept"
    assert w["client"].get("/tax").status_code in (401, 403)              # still no account: the report is not theirs


def test_a_file_that_is_not_a_tax_file_is_refused_in_plain_words(w):
    r = post(w["client"], "notes.csv", b"hello,world\n1,2\n")
    assert r.status_code == 400 and r.json()["detail"]["code"] == "bad_file"
    r = post(w["client"], "empty.csv", b"")
    assert r.status_code == 400


def test_the_file_is_size_capped(w):
    big = b"a" * (tax_tryout.TRY_MAX_BYTES + 1)
    r = post(w["client"], "big.csv", big)
    assert r.status_code == 413 and r.json()["detail"]["code"] == "file_too_big"


def test_files_are_rate_limited_per_address_and_the_sample_is_not_counted(w):
    c = w["client"]
    for _ in range(tax_tryout.PER_ADDRESS_PER_HOUR):
        assert post(c, "upstox_tradebook.csv").status_code == 200
    r = post(c, "upstox_tradebook.csv")
    assert r.status_code == 429 and r.json()["detail"]["code"] == "tryout_limit"
    assert post(c, "upstox_tradebook.csv", ip="198.51.100.9").status_code == 200, "another address has its own allowance"
    assert c.get("/public/tax-tryout/sample", headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 200


def test_the_whole_site_has_an_hourly_cap_and_a_refused_read_is_given_back(w, monkeypatch):
    c = w["client"]
    monkeypatch.setattr(tax_tryout, "READS_PER_HOUR", 1)
    assert post(c, "upstox_tradebook.csv").status_code == 200
    r = post(c, "upstox_tradebook.csv", ip="198.51.100.9")
    assert r.status_code == 503 and r.json()["detail"]["code"] == "tryout_busy"
    tax_tryout._reads.clear()
    tax_tryout._total = 0
    who = tax_tryout.check("192.0.2.1")
    tax_tryout.release(who)
    assert tax_tryout._reads.get(who, 0) == 0


def test_the_address_is_kept_only_as_a_salted_hash_in_memory(w):
    post(w["client"], "upstox_tradebook.csv", ip="203.0.113.77")
    assert tax_tryout._reads and all("203.0.113.77" not in k for k in tax_tryout._reads)


def test_the_importers_name_the_brokers_the_page_lists():
    """The page's broker list (content/taxLanding.ts) is what the importers read."""
    assert {b for _, b in hf.BRAND} == {"Zerodha", "Groww", "Upstox", "Angel One", "ICICI Direct", "HDFC Securities"}
