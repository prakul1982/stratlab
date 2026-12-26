"""A US headline's link never shows the news supplier's address: it is one of ours, sent on to the publisher (the owner, 26 Dec: used, never named)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main, news_links
from app.branding import public_research
from app.config import settings
from app.intel.finnhub import Finnhub

AID = "a1" * 32
THEIRS = f"https://finnhub.io/api/news?id={AID}"
STORY = "https://www.example-paper.com/markets/a-story?x=1"


@pytest.fixture(autouse=True)
def fresh():
    news_links._where.clear()
    yield
    news_links._where.clear()


def opened(monkeypatch, to):
    asked = []

    def ask(aid):
        asked.append(aid)
        if isinstance(to, Exception):
            raise to
        return to
    monkeypatch.setattr(news_links, "_ask", ask)
    c = TestClient(main.app)
    return (lambda path=f"/stocks/news/{AID}": c.get(path, follow_redirects=False)), asked


def test_the_feeds_own_addresses_become_ours_and_others_stay():
    assert news_links.ours(THEIRS) == f"{settings.PUBLIC_SITE_URL}/stocks/news/{AID}"
    for other in (STORY, "https://finnhub.io/pricing", THEIRS + "&next=https://evil.example", "", None, 5):
        assert news_links.ours(other) == other


def test_both_news_reads_give_our_links(monkeypatch):
    monkeypatch.setattr(settings, "FINNHUB_API_KEY", "k")
    fh = Finnhub(httpx.MockTransport(lambda r: httpx.Response(200, json=[{"headline": "h", "url": THEIRS}, {"headline": "i", "url": STORY}])))
    for rows in (fh.news("ZZTEST"), fh.market_news()):
        assert [n["url"] for n in rows] == [news_links.ours(THEIRS), STORY]


def test_a_kept_payload_and_its_logo_name_no_supplier():
    out = public_research({"logo": "https://static2.finnhub.io/file/x.png", "news": [{"headline": "h", "url": THEIRS}],
                           "stories": [{"items": [{"url": THEIRS}, {"url": STORY}]}]})
    assert "finnhub" not in json.dumps(out).lower() and out["logo"] is None and out["stories"][0]["items"][1]["url"] == STORY
    assert public_research({"logo": "https://stratlab.studio/icon-512.png"})["logo"] == "https://stratlab.studio/icon-512.png"


def test_opening_one_goes_to_the_publisher_and_asks_once(monkeypatch):
    get, asked = opened(monkeypatch, STORY)
    for _ in range(2):
        r = get()
        assert r.status_code == 302 and r.headers["location"] == STORY and "noindex" in r.headers["x-robots-tag"]
    assert asked == [AID]


@pytest.mark.parametrize("to", ["", "/pricing", "https://finnhub.io/", "https://static.finnhub.io/x", "javascript:alert(1)", "http://[", httpx.ConnectError("no")])
def test_an_article_that_cant_be_found_says_so(monkeypatch, to):
    get, _ = opened(monkeypatch, to)
    r = get()
    assert r.status_code == 404 and "This article can't be opened" in r.text.replace("&#x27;", "'") and "finnhub" not in r.text.lower()


@pytest.mark.parametrize("aid", ["abc", "a1" * 32 + "0", "https:%2F%2Fevil.example", "A1" * 32])
def test_only_the_feeds_own_ids_are_looked_up(monkeypatch, aid):
    get, asked = opened(monkeypatch, STORY)
    assert get(f"/stocks/news/{aid}").status_code in (301, 404) and asked == []
