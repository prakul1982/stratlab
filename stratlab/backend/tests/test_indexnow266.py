"""Release 266: Bing is told once a day which public pages are new or changed: only real changes, each once, a bounded number, from the live site alone."""
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app import main  # noqa: F401
from app import db, indexnow, sitemap_cache

NOW = datetime(2027, 1, 2, 2, 0, tzinfo=timezone.utc)          # 7:30 AM IST
S = "https://stratlab.studio"


def _xml(rows):
    return "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>" for u, d in rows)


@pytest.fixture
def site(monkeypatch):
    kv: dict = {}
    files = {"pages": [(S + "/plans", "2026-12-03"), (S + "/stocks", "2027-01-02")], "stocks-in-1": [(S + "/stocks/in/M&amp;M", "2027-01-01"), (S + "/stocks/in/TCS", "2026-12-20")]}
    monkeypatch.setattr(db, "get_setting", lambda k: kv.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kv.__setitem__(k, v))
    monkeypatch.setattr(sitemap_cache, "get", lambda name, build: _xml(files.get(name, [])))
    return SimpleNamespace(kv=kv, files=files, sent=[])


def _post(site, code=200):
    def post(url, json, timeout):
        site.sent.append(json)
        return SimpleNamespace(status_code=code)
    return post


def test_only_pages_that_changed_go_and_each_change_once(site):
    st = indexnow.run(NOW, _post(site))
    b = site.sent[0]
    assert b["urlList"] == [S + "/stocks", S + "/stocks/in/M&M"] and st["sent"] == 2 and "2 new or changed" in indexnow.words()
    assert b["host"] == "stratlab.studio" and b["keyLocation"] == f"{S}/{indexnow.KEY}.txt"
    site.files["pages"][0] = (S + "/plans", "2027-01-03")
    indexnow.run(NOW.replace(day=3), _post(site))
    assert site.sent[1]["urlList"] == [S + "/plans"]                # the two told yesterday aren't told again
    indexnow.run(NOW.replace(day=4), _post(site))
    assert len(site.sent) == 2 and "No page had changed" in indexnow.words()


def test_a_refused_sending_is_made_up_the_next_day_and_said_in_admin(site):
    assert indexnow.run(NOW, _post(site, 429))["error"] and indexnow.admin_row()
    indexnow.run(NOW.replace(day=3), _post(site))
    assert site.sent[1]["urlList"] == site.sent[0]["urlList"]

    def down(url, json, timeout):
        raise httpx.ConnectTimeout("no answer")
    site.files["blog"] = [(S + "/blog/x", "2027-01-04")]
    assert "didn't answer" in indexnow.run(NOW.replace(day=4), down)["error"]


def test_a_day_sends_a_bounded_number_the_sites_own_pages_first(site):
    site.files["stocks-us-1"] = [(f"{S}/stocks/us/A{i}", "2027-01-02") for i in range(2000)]
    rows = indexnow.changed(NOW)
    assert len(rows) == indexnow.MOST and rows[0][0] == S + "/stocks"


def test_only_the_live_site_sends_and_once_a_day(site, monkeypatch):
    assert not indexnow.due(NOW)                                     # a test run never does
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME", "production")
    monkeypatch.setattr(indexnow.settings, "PUBLIC_SITE_URL", S)
    assert indexnow.due(NOW) and not indexnow.due(NOW.replace(hour=0))
    indexnow.run(NOW, _post(site))
    assert not indexnow.due(NOW)


def test_the_key_is_the_file_at_the_sites_root():
    f = Path(__file__).resolve().parents[2] / "frontend" / "public" / f"{indexnow.KEY}.txt"
    assert f.read_text().strip() == indexnow.KEY
