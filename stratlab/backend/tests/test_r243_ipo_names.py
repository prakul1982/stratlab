"""Release 243: one issue is one row however SEBI's list writes the company (26 Dec: three issues stood twice on the IPO pages, once with their
dates and once as an empty filing, and Admin said the exchanges didn't list them)."""
from datetime import date

import pytest

from app import main  # noqa: F401, I001  (main first: it loads the modules in the order they need)
from app import ipo as I
from app.intel import ipo_sources as S

TODAY = date(2026, 12, 26)
PAIRS = [("Shriram Food Industry Limited - Red Herring Prospectus", "Shriram Food Industry Limited"),
         ("Sagar Defence Engineering Limite", "Sagar Defence Engineering Limited"),
         ("Foodlink F&B Holdings India Limited", "Foodlink F&B Holdings (India) Limited")]


@pytest.mark.parametrize("sebi, exchange", PAIRS)
def test_one_company_has_one_key(sebi, exchange):
    assert S.name_key(sebi) == S.name_key(exchange)


def test_different_companies_keep_different_keys():
    names = ["Coal India Limited", "Coal Mines Limited", "India Cements Limited", "Limi Foods Limited", "Prospectus Media Limited", "India Limited"]
    keys = [S.name_key(n) for n in names]
    assert all(keys) and len(set(keys)) == len(names)


def test_the_filing_list_gives_the_company_s_whole_name():
    row = '<tr><td>Dec {d}, 2026</td><td><a href="https://www.sebi.gov.in/x_{d}.html" title="{t}">x</a></td></tr>'
    page = row.format(d=23, t=PAIRS[0][0]) + row.format(d=16, t="Sagar Defence Engineering Limite - RHP") + row.format(d=15, t="A-One Foods Limited - DRHP")
    got = S.sebi_listing(page)
    assert [(g["company"], g["kind"]) for g in got] == [
        ("Shriram Food Industry Limited", "rhp"), ("Sagar Defence Engineering Limited", "rhp"), ("A-One Foods Limited", "drhp")]


@pytest.mark.parametrize("sebi, exchange", PAIRS)
def test_a_stored_double_row_becomes_one_with_its_document(sebi, exchange):
    doc = {"kind": "RHP", "label": sebi, "url": "https://www.sebi.gov.in/x_106.html", "date": "2026-12-16", "source": "sebi"}
    old = [{"id": "in-bse-5009", "market": "IN", "name": exchange, "exchanges": ["BSE"], "nkey": "an older rule's key", "open": "2026-12-22", "close": "2026-12-24"},
           {"id": "in-f-106", "market": "IN", "name": sebi, "exchanges": [], "nkey": "another", "filed": "2026-12-16", "docs": [doc]}]
    red = [{"kind": "rhp", "date": "2026-12-16", "company": S.company_name(sebi), "title": sebi, "url": doc["url"]}]
    none = {"upcoming": [], "current": [], "past": []}
    for listed in (red, []):                      # still on SEBI's page, and after it has left it
        rows = I.merge_india(old, none, [], [], [], listed, TODAY)
        assert [r["id"] for r in rows] == ["in-bse-5009"] and [d["url"] for d in rows[0]["docs"]] == [doc["url"]]
        assert I.india_gaps(rows, none, [], [], red, TODAY, I._now()) == []
