"""Release 266: an index's public list (/stocks/us/index/sp-500) is whole on one page, each member with its sector and market value as its own page
shows them, the ten largest and the sectors over it, and the list as a file."""
import csv
import io
import re

from app import main, stock_pages
from tests.test_seo1 import linked_companies, w  # noqa: F401


def _rows(region, syms):
    return [{"symbol": s, "sector": "Energy" if i % 3 else "Technology", "market_cap": 1000.0 * (i + 1), "price": 10.0} for i, s in enumerate(syms)]


def test_every_member_has_its_sector_and_value_and_the_list_is_a_file(w, monkeypatch):
    c = w["client"]
    _name, syms, _d = stock_pages.index_lists("IN")["nifty-50"]
    rows = _rows("IN", syms)
    rows[0]["market_cap"] = None                                     # one without a value is said without one, never guessed
    monkeypatch.setattr(stock_pages, "_sized", lambda region: rows if region == "IN" else [])
    monkeypatch.setattr(stock_pages, "_row_cap", lambda region, r: r.get("market_cap"))
    t = c.get("/stocks/in/index/nifty-50").text
    assert t.count("data-more") == len(syms) + t.count("ul.dir [data-more]") + t.count(":has([data-more])")
    top = re.search(r"data-index-top>(.*?)</table>", t, re.S).group(1)
    assert top.count("<tr>") == 11 and re.findall(r'href="/stocks/in/([^"]+)"', top)[0].replace("%26", "&") == syms[-1]
    assert "data-index-sectors" in t and linked_companies(t) == set(syms)
    r = c.get("/stocks/in/index/nifty-50/list.csv")
    got = list(csv.DictReader(io.StringIO(r.text)))
    assert r.headers["content-type"].startswith("text/csv") and "noindex" in r.headers["x-robots-tag"] and "nifty-50-companies.csv" in r.headers["content-disposition"]
    assert [x["Symbol"] for x in got] == syms and {x["Sector"] for x in got} == {"Energy", "Technology"}
    assert c.get("/stocks/in/index/nifty-9000/list.csv").status_code == 404 and c.get("/stocks/xx/index/nifty-50/list.csv").status_code == 404


def test_with_too_few_values_nothing_is_called_the_largest(w, monkeypatch):
    syms = stock_pages.index_lists("IN")["nifty-50"][1]
    monkeypatch.setattr(stock_pages, "_sized", lambda region: _rows(region, syms[:3]))
    t = w["client"].get("/stocks/in/index/nifty-50").text
    assert "data-index-top>" not in t and "data-index-sectors>" not in t and linked_companies(t) == set(syms)


def test_an_index_of_500_is_on_one_page_and_its_old_second_page_leads_to_it(w, monkeypatch):
    syms = [f"S{i}" for i in range(498)]
    monkeypatch.setattr(stock_pages, "index_lists", lambda region: {"sp-500": ("S&P 500", syms, "2027-01-01")} if region == "US" else {})
    c = w["client"]
    r = c.get("/stocks/us/index/sp-500/2", follow_redirects=False)
    assert r.status_code == 301 and r.headers["location"] == "/stocks/us/index/sp-500"
    t = c.get("/stocks/us/index/sp-500").text
    assert len(linked_companies(t, "us")) == 498 and "1 Jan 2027" in t
    assert c.get("/stocks/us/index/sp-500/3", follow_redirects=False).status_code == 404


def test_a_public_page_counts_a_visit_with_the_browsers_own_name():
    assert "$raw_user_agent: ua" in stock_pages.PV_JS
    assert main.app is not None
