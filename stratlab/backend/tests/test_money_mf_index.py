"""web246: each of your mutual fund schemes beside its own index. The published yearly returns of the scheme's plan, its index and its kind's
average, from the same kept table as the fund pages, for the schemes in the account and nobody else's."""
import pytest

from app import mf_schemes as S, money_mf_nav as N
from tests import fake_mf207
from tests.test_money_mf import DAILY, FREE, PRO, debt, flexi, navfiles, statement, upload, w  # noqa: F401  (fixtures)

CSV = (b"Date,Scheme,ISIN,AMFI code,Units,Amount,Type,NAV\n"
       b"2023-10-10,Parag Parikh Flexi Cap Fund - Direct Plan - Growth,INF879O01027,,100,6000,Purchase,60\n"
       b"2023-10-10,Tata Small Cap Fund - Regular Plan - Growth,,145208,100,3000,Purchase,30\n"
       b"2023-10-10,DSP Flexi Cap Fund - Direct Plan - Growth,,,10,900,Purchase,90\n"
       b"2023-10-10,Example Flexi Cap Fund - Direct Plan - Growth,INF000X01AB1,,10,200,Purchase,20\n")


@pytest.fixture
def table(monkeypatch, w):
    """The performance table and the NAV file of the fund pages' tests, with the made-up funds of the money tests beside them."""
    monkeypatch.setattr(N, "fetch_text", lambda url: fake_mf207.with_old_nav(DAILY))
    monkeypatch.setattr(S, "post_json", fake_mf207.post)
    monkeypatch.setattr(S, "fetch_text", lambda url: fake_mf207.master())
    for k, v in (("MIN_ROWS", 1), ("PAUSE", 0), ("BACKGROUND", False)):
        monkeypatch.setattr(S, k, v)
    N.forget(); S.forget()
    yield w["client"]
    N.forget(); S.forget()


def test_each_scheme_is_beside_its_own_index_and_kind(table):
    assert upload(table, CSV, name="funds.csv", password="").status_code == 200
    got = table.get("/money/mutual-funds/benchmarks", headers=PRO).json()
    keys = {s["name"].split(" - ")[0]: s["key"] for s in table.get("/money/mutual-funds", headers=PRO).json()["schemes"]}
    parag = got["schemes"][keys["Parag Parikh Flexi Cap Fund"]]
    assert (parag["id"], parag["plan"], parag["index"]) == ("parag-parikh-flexi-cap-fund", "direct", "Nifty 500 TRI")
    fund = S.funds()["by_id"][parag["id"]]
    row = next(r for r in S.returns_table(fund, S.category_average(S.funds(), fund["sub"])) if r["period"] == "3y")
    assert parag["returns"]["3y"] == {"scheme": row["direct"], "index": row["benchmark"], "kind": row["cat_direct"]}
    assert row["direct"] != row["regular"]
    # found by its AMFI code, and its own plan's return, not the direct one's
    tata = got["schemes"][keys["Tata Small Cap Fund"]]
    assert tata["plan"] == "regular" and tata["index"] == "Nifty Smallcap 250 TRI"
    assert tata["returns"]["3y"]["scheme"] == pytest.approx(5.19, abs=0.01)
    # found by its name alone
    assert got["schemes"][keys["DSP Flexi Cap Fund"]]["returns"]["1y"]["index"] is not None
    # a fund the table doesn't have is left without figures, not given another's
    assert got["schemes"].get(keys["Example Flexi Cap Fund"], {}).get("returns", {}) == {}
    assert got["date"] and got["reading"] is False


def test_only_the_persons_own_schemes_and_nothing_for_an_empty_account(table):
    assert upload(table, CSV, name="funds.csv", password="").status_code == 200
    assert table.get("/money/mutual-funds/benchmarks", headers=FREE).json()["schemes"] == {}
    assert table.get("/money/mutual-funds/benchmarks").status_code == 401


def test_an_empty_table_says_it_is_being_read(table, monkeypatch):
    monkeypatch.setattr(S, "start", lambda force=False: False)       # no read has finished yet
    assert upload(table, statement(flexi(), debt())).status_code == 200
    got = table.get("/money/mutual-funds/benchmarks", headers=PRO).json()
    assert got["reading"] is True and all(not s["returns"] for s in got["schemes"].values())
