"""R210 (the owner, 23 Dec: "blogs sort them out too, post whatever is needed, remove the rest, and I hope our loop of posting new is still
up"): the blog's daily upkeep publishes one good draft three days a week, removes drafts that can never go up, and leaves alone what a person
chose; the weekly article never tells one theme three weeks running."""
import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import blog, blog_research as BR, blog_tidy as T, weekly_article
from tests import world as W
from tests.fake_db import headers

IST = timezone(timedelta(hours=5, minutes=30))
MON = datetime(2026, 12, 21, 10, 5, tzinfo=IST)


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    yield world
    world["close"]()


SEEDS = [json.loads(p.read_text()) for p in sorted(Path(BR.__file__).with_name("blog_themes").glob("*.json"))]


def committed(i=0):
    src = copy.deepcopy(sorted(SEEDS, key=lambda s: -T._companies(s))[i])
    src["stamp"] = BR.theme_stamp()
    return src


def draft(src, day=MON, published=False, slug=None):
    post = {**BR.theme_post_from(src, day), "published": published}
    if slug:
        post["slug"] = slug
    blog._t().delete().eq("slug", post["slug"]).execute()
    blog.upsert_research(post, day)
    return post["slug"]


def empty(src, name):
    return {**copy.deepcopy(src), "theme": name, "sector": name, "rows": src["rows"][:1]}


def test_a_good_draft_goes_up_on_its_day_and_one_that_cannot_is_removed(w):
    a, b = draft(committed(0)), draft(committed(1))
    bad = draft(empty(committed(2), "Lamps"))
    st = T.run(MON)
    assert st["published"] == a and blog.get(a)["published"] and str(blog.get(a)["published_at"])[:10] == "2026-12-21"
    assert blog.get(bad) is None and st["removed"] == 1
    assert not blog.get(b)["published"] and st["ready"] == 1
    assert T.run(MON + timedelta(hours=3)) == T.status() and not blog.get(b)["published"]              # once a day
    T.run(MON + timedelta(days=1))
    assert not blog.get(b)["published"]                                                                  # Tuesday: none goes up
    assert T.run(MON + timedelta(days=3))["published"] == b


def test_a_draft_on_a_theme_the_blog_has_is_removed_and_a_published_post_never(w):
    up = draft(committed(0), published=True)
    twin = draft({**committed(0), "theme": "The same again"})
    T.run(MON)
    assert blog.get(up)["published"] and blog.get(twin) is None
    assert blog.remove_draft(up) is False and blog.get(up)


def test_a_post_hidden_in_admin_stays_hidden_and_kept(w):
    a = draft(committed(0), published=True)
    h = headers("admin-token")
    assert w["client"].post(f"/admin/blog/posts/{a}/published", headers=h, json={"published": False}).status_code == 200
    assert T.run(MON)["published"] is None and blog.get(a)["published"] is False
    got = w["client"].get("/admin/blog", headers=h).json()
    assert "Last tidy-up" in str(got)
    w["client"].post(f"/admin/blog/posts/{a}/published", headers=h, json={"published": True})
    assert a not in T.hidden_by_hand()


def test_a_thin_draft_waits_a_month_and_then_goes(w, monkeypatch):
    monkeypatch.setattr(T, "good", lambda src: False)
    a = draft(committed(0), day=MON - timedelta(days=10))
    assert T.run(MON)["drafts"] == 1 and blog.get(a)
    assert T.run(MON + timedelta(days=25))["removed"] == 1 and blog.get(a) is None


def test_near_names_are_one_theme():
    assert T.similar("Airlines", "Airline and travel") and T.similar("Airlines and travel", "Airline and travel")
    assert not T.similar("Private banks", "Public sector banks") and not T.similar("Cement", "Chemicals") and not T.similar("", "Cement")


def test_repeated_weekly_articles_keep_the_newest(w):
    for wk, name, day in ((50, "airline-and-travel", 9), (51, "airlines-and-travel", 16), (52, "airlines", 23), (49, "cement", 2)):
        blog.upsert_research({"slug": f"weekly-{name}-in-2026-w{wk}", "kind": "research", "market": "IN", "title": name, "summary": "Facts.",
                              "blocks": [{"t": "p", "text": "Facts."}], "published_at": datetime(2026, 12, day, 9, tzinfo=IST).isoformat()})
    assert sorted(T.weekly_repeats(datetime(2026, 12, 23, 11, tzinfo=IST))) == ["weekly-airline-and-travel-in-2026-w50", "weekly-airlines-and-travel-in-2026-w51"]


def test_the_weekly_article_moves_on_from_a_theme_told_lately(monkeypatch):
    src = committed(0)
    air = [{**src, "theme": t, "sector": t} for t in ("Airline and travel", "Airlines", "Zinc makers")]
    monkeypatch.setattr(weekly_article, "problems", lambda s, p: [])
    done = {weekly_article._key(air[0]): "2026-W50"}
    got, _ = weekly_article.pick({"done": done}, air, datetime(2026, 12, 16, 10, tzinfo=IST))
    assert got["theme"] == "Zinc makers"
    done[weekly_article._key(air[2])] = "2026-W51"                         # nothing else left: the near one is told again rather than none
    assert weekly_article.pick({"done": done}, air, datetime(2026, 12, 23, 10, tzinfo=IST)) is not None
