"""Lane auto105 (owner, 2 Dec: "customers now", "i dont have time to do it manually"): hands-free growth loops. A visitor's guest test saved
after sign-in; share links with a preview picture drawn by the server, a way in for the reader and visits from them counted; the invite bonus
(+5 backtests each side, once per invited account, 5 a month for the inviter); four lifecycle emails built and off until the owner approves
them; the weekly theme article (noindex until approved); the founding price named in the upgrade prompt (frontend unit tests)."""
import io
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import main  # noqa: F401, I001  (first: the app loads its jobs before the modules built on it)
from app import blog, blog_research, db, email_previews, growth, guest_try, lifecycle, plans, public, share, share_card, weekly_article
from app.plans import IST
from tests import world
from tests.fake_db import headers

ADVICE = r"\b(buy(?! and hold)|sell|accumulate|upside|downside|target price|undervalued|overvalued|top picks?|recommend\w*|should)\b"


@pytest.fixture
def w(monkeypatch):
    built = world.build(monkeypatch)
    guest_try.forget()
    share_card.forget()
    growth._no_bonus.clear()
    share._made.clear()
    yield built
    built["close"]()


def png_size(png: bytes) -> tuple[int, int]:
    from PIL import Image
    return Image.open(io.BytesIO(png)).size


THEME_SNAP = {"v": 1, "kind": "theme", "region": "IN", "slug": "defence", "title": "Defence", "subtitle": "India · 9 checked companies in 3 layers",
              "made": "2026-12-02", "as_of": "1 Dec 2026", "facts": [], "sections": [], "app": "/research/themes?q=defence&region=IN",
              "page": "/themes/in/defence", "layers": [{"name": "Shipyards", "n": 3}, {"name": "Electronics", "n": 4}, {"name": "Ammunition", "n": 2}]}


# ---------- loop 2: share links ----------
def test_a_theme_link_has_its_own_preview_picture_drawn_once_and_a_way_in_for_the_reader(w):
    c = w["client"]
    token = share.publish("u-pro", dict(THEME_SNAP))
    page = c.get(f"/r/{token}")
    assert page.status_code == 200
    assert f'<meta property="og:image" content="https://stratlab.studio/r/{token}.png">' in page.text
    assert '<meta property="og:image:width" content="1200">' in page.text and f'content="https://stratlab.studio/r/{token}.png">' in page.text.split("twitter:image")[1][:80]
    # the reader's way in: the free try, no sign-in needed to start, said so; and links into the app say where the visit came from
    assert 'href="https://stratlab.studio/new?from=share" rel="nofollow">Test your own idea free, no sign-in to try</a>' in page.text
    assert "from=share" in page.text.split("See the full research on StratLab")[1][:400] or "from=share" in page.text
    img = c.get(f"/r/{token}.png")
    assert img.status_code == 200 and img.headers["content-type"] == "image/png" and png_size(img.content) == (1200, 630)
    assert "max-age=300" in img.headers["cache-control"]
    assert len(share_card._kept) == 1
    c.get(f"/r/{token}.png")
    assert len(share_card._kept) == 1, "drawn once, then served from memory"
    assert c.get("/r/AAAAAAAAAAAAAAAAAAAAAAAA.png").status_code == 404


def test_the_card_memory_is_bounded(monkeypatch):
    share_card.forget()
    monkeypatch.setattr(share_card, "KEPT", 3)
    for i in range(6):
        share_card.cached(("t", i), lambda: b"x")
    assert list(share_card._kept) == [("t", 3), ("t", 4), ("t", 5)]


def test_a_verdict_link_without_a_browser_card_gets_one_drawn_by_the_server(w):
    c = w["client"]
    snap = {"name": "EMA cross", "question": "", "instrument": {"symbol": "RELIANCE", "market": "IN"}, "tf": "1d",
            "range": {"from": "2021-12-01", "to": "2026-12-01"}, "created_at": "2026-12-02T10:00:00+00:00",
            "verdict": {"verdict": "no_edge", "headline": "Lost money after costs.", "summary": "s", "passed": 1, "total": 4, "checks": []},
            "stats": {"ret": -4.2, "buy_hold_ret": 11.7, "mdd": -20.0, "n": 37}, "series": {"t": [], "equity": [], "buy_hold": [], "indexed": True}}
    db.set_setting("share:tok12345", json.dumps(snap))
    img = c.get("/v/tok12345.png")
    assert img.status_code == 200 and png_size(img.content) == (1200, 630)
    page = c.get("/v/tok12345", params={"from": "share"}, headers={"user-agent": "Mozilla/5.0 (Linux; Android 14) Chrome/130"})
    assert 'content="https://stratlab.studio/v/tok12345.png"' in page.text
    assert 'url=https://stratlab.studio/verdict/tok12345?from=share"' in page.text, "the visit's ?from=share goes on into the app"
    assert c.get("/public/v/tok12345").json()["image"] is True
    assert c.get("/v/nothere99.png").status_code == 404


def test_visits_from_shared_links_are_counted_for_people_only(w):
    c = w["client"]
    token = share.publish("u-pro", dict(THEME_SNAP))
    person = {"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1"}
    c.get(f"/r/{token}", params={"from": "share"}, headers=person)
    c.get(f"/r/{token}", params={"from": "share"}, headers={"user-agent": "WhatsApp/2.24.1 A"})        # the link preview, not a person
    c.get(f"/r/{token}", params={"from": "share"}, headers={"user-agent": "facebookexternalhit/1.1"})
    c.get(f"/r/{token}", headers=person)                                                              # not from a shared link
    db.set_setting("share:tok12345", json.dumps({"name": "n", "verdict": {"headline": "h"}, "stats": {}}))
    c.get("/v/tok12345", params={"from": "share"}, headers=person)
    got = growth.share_visits()
    assert (got["r"], got["v"]) == (1, 1)
    # kept for 60 days only
    old = (datetime.now(timezone.utc) - timedelta(days=90))
    growth.count_share_visit("r", person["user-agent"], now=old)
    growth.count_share_visit("r", person["user-agent"])
    rows = json.loads(db.get_setting(growth.SHARE_VISITS))
    assert old.astimezone(IST).date().isoformat() not in rows and growth.share_visits()["r"] == 2


# ---------- loop 3: the invite bonus ----------
def invited(friend: str, by: str, at: datetime | None = None):
    at = at or datetime.now(timezone.utc)
    db.set_setting(f"ref:by:{friend}", json.dumps({"by": by, "at": at.isoformat(timespec="seconds")}))


def test_an_invited_friends_first_backtest_gives_both_five_more_once(w):
    invited("u-free", "u-basic")
    me = {"id": "u-free", "_plan": "free"}
    assert plans.limit_of(me, "backtests_per_month") == 5
    assert growth.on_backtest(me) == "given"
    assert plans.limit_of(me, "backtests_per_month") == 10
    assert plans.limit_of({"id": "u-basic", "_plan": "basic"}, "backtests_per_month") == 105
    assert plans.limit_of({"id": "u-pro", "_plan": "pro"}, "backtests_per_month") is None, "no limit stays no limit"
    # the second backtest, another process, a retry: nothing more
    growth._no_bonus.clear()
    assert growth.on_backtest(me) is None
    assert plans.limit_of(me, "backtests_per_month") == 10
    # next month the extra backtests are gone
    nxt = datetime.now(timezone.utc) + timedelta(days=40)
    assert growth.bonus("u-free", now=nxt) == 0
    # a "View as" plan reads the plan as it is
    assert plans.limit_of({"id": "u-free", "_plan": "free", "_view_as": "free"}, "backtests_per_month") == 5


def test_the_inviter_gets_at_most_five_bonuses_a_month(w):
    for i in range(7):
        invited(f"u-friend-{i}", "u-pro")
        assert growth.on_backtest({"id": f"u-friend-{i}", "_plan": "free"}) == ("given" if i < growth.MONTH_CAP else "capped")
        assert growth.bonus(f"u-friend-{i}") == growth.BONUS, "every friend gets theirs"
    assert growth.bonus("u-pro") == growth.BONUS * growth.MONTH_CAP
    assert growth.bonuses_of("u-pro")["bonus_used"] == growth.MONTH_CAP


def test_no_bonus_for_an_old_invite_one_under_review_or_an_account_nobody_invited(w):
    assert growth.on_backtest({"id": "u-basic"}) is None
    invited("u-old", "u-pro", at=datetime.now(timezone.utc) - timedelta(days=45))
    assert growth.on_backtest({"id": "u-old"}) is None
    invited("u-rev", "u-pro")
    db.set_setting("reward:u-rev", json.dumps({"by": "u-pro", "status": "review"}))
    assert growth.on_backtest({"id": "u-rev"}) is None
    assert growth.bonus("u-rev") == 0 and growth.bonus("u-pro") == 0
    db.set_setting("reward:u-rev", json.dumps({"by": "u-pro", "status": "waiting"}))      # the admin let it through
    assert growth.on_backtest({"id": "u-rev"}) == "given"


def test_the_bonus_follows_a_real_backtest_and_shows_on_me_and_the_invite_page(w):
    c = w["client"]
    invited("u-free", "u-basic")
    from tests.test_notebooks import EMA
    nb = c.post("/notebooks", json={"name": "bonus", "instrument": "CRYPTO:BTC-USD", "strategy": EMA}, headers=headers("free-token")).json()
    r = c.post(f"/notebooks/{nb['id']}/experiments", json={"days": 365}, headers=headers("free-token"))
    assert r.status_code == 200, r.text
    me = c.get("/me", headers=headers("free-token")).json()
    assert me["usage"]["backtests_limit"] == 10
    inv = c.get("/me/referrals", headers=headers("basic-token")).json()
    assert inv["bonus"] == 5 and inv["bonus_cap"] == 5 and inv["bonus_used"] == 1 and inv["bonus_this_month"] == 5


# ---------- loop 1: the guest's test, kept after sign-in ----------
def test_a_guest_test_is_saved_once_after_sign_in_and_not_counted(w):
    c = w["client"]
    assert c.post("/guest/save", json={"idea": "ema", "instrument": "CRYPTO:BTC-USD"}).status_code == 401, "nothing before sign-in"
    r = c.post("/guest/save", json={"idea": "ema", "instrument": "CRYPTO:BTC-USD"}, headers=headers("free-token"))
    assert r.status_code == 200, r.text
    nb = c.get(f"/notebooks/{r.json()['id']}", headers=headers("free-token")).json()
    assert nb["name"].startswith("20/50 EMA cross · BTC/USD") and len(nb["experiments"]) == 1
    assert nb["experiments"][0]["verdict"]["headline"] and nb["instrument"]["id"] == "CRYPTO:BTC-USD"
    assert nb["strategy"]["entry"], "the rules come along, to change and test again"
    assert c.get("/me", headers=headers("free-token")).json()["usage"]["backtests_used"] == 0, "not counted against the plan"
    again = c.post("/guest/save", json={"idea": "rsi2", "instrument": "IN:RELIANCE"}, headers=headers("free-token"))
    assert again.status_code == 409
    assert c.post("/guest/save", json={"idea": "made-up", "instrument": "IN:RELIANCE"}, headers=headers("basic-token")).status_code == 400
    assert json.loads(db.get_setting("guestsave:u-free"))["notebook"] == r.json()["id"]


def test_a_guest_save_that_fails_can_be_tried_again(w, monkeypatch):
    c = w["client"]
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(guest_try, "notebook_for", boom)
    assert c.post("/guest/save", json={"idea": "ema", "instrument": "CRYPTO:BTC-USD"}, headers=headers("basic-token")).status_code == 500
    assert db.get_setting("guestsave:u-basic") is None


# ---------- loop 4: lifecycle emails, off until the owner approves ----------
FREE = {"id": "u-x", "email": "x@example.com", "plan": "free"}


def at_ist(y, m, d, h=10):
    return datetime(y, m, d, h, tzinfo=IST).astimezone(timezone.utc)


def test_the_new_emails_are_in_the_previews_and_none_is_sent_while_the_switch_is_off(w):
    kinds = email_previews.registry()
    for k in ("growth_welcome", "growth_day2", "founding_reminder", "free_deck"):
        got = email_previews.describe(f"lifecycle_{k}", full=True)
        assert got["unsubscribe"] is True and "{unsubscribe_url}" not in got["html"], k
        assert f"lifecycle_{k}" in kinds
        import re
        assert not re.search(ADVICE, got["text"].split("--")[0], re.I), (k, got["text"])
    now = at_ist(2026, 12, 24)
    new = {**FREE, "created_at": (now - timedelta(hours=2)).isoformat()}
    off = lifecycle.due(new, now, {}, now.astimezone(IST).date().isoformat(), None, lambda: False)
    assert [k for k, _, _ in off] == ["welcome"], "the old welcome, as before"
    on = lifecycle.due(new, now, {}, now.astimezone(IST).date().isoformat(), None, lambda: False, growth=True)
    assert on[0][:2] == ("growth_welcome", "welcome"), "the new words, under the same key: nobody gets both"


def test_welcome_on_a_visit_follows_the_switch(w, monkeypatch):
    assert lifecycle.welcome_kind() == "welcome"
    growth.set_flag("emails", True)
    assert lifecycle.welcome_kind() == "growth_welcome"
    growth.set_flag("emails", False)
    assert growth.flags() == {"emails": False, "weekly_index": False}


def test_the_founding_reminder_goes_seven_days_before_to_active_free_accounts_that_never_paid(w):
    end = datetime(2026, 12, 31, 23, 59, tzinfo=IST)
    old = {**FREE, "created_at": "2026-10-01T00:00:00+00:00"}
    seen = lambda now: (now.astimezone(IST).date() - timedelta(days=3)).isoformat()      # noqa: E731
    kinds = lambda now, **kw: [k for k, _, _ in lifecycle.due(old, now, {}, kw.pop("seen", seen(now)), None, lambda: True, growth=True,  # noqa: E731
                                                               founding_end=end, paid=lambda: kw.get("paid", False), decks=lambda: True)]
    assert "founding_reminder" not in kinds(at_ist(2026, 12, 23))
    assert "founding_reminder" in kinds(at_ist(2026, 12, 24))
    assert "founding_reminder" in kinds(at_ist(2026, 12, 29)), "a sweep that missed the 24th still sends it before the end"
    assert "founding_reminder" not in kinds(at_ist(2026, 12, 24), paid=True), "never to someone who paid"
    assert "founding_reminder" not in kinds(at_ist(2026, 12, 24), seen="2026-10-01"), "only active accounts"
    paid_plan = {**old, "plan": "basic", "plan_status": "active", "razorpay_subscription_id": "sub_1"}
    assert "founding_reminder" not in [k for k, _, _ in lifecycle.due(paid_plan, at_ist(2026, 12, 24), {}, seen(at_ist(2026, 12, 24)), None,
                                                                     lambda: True, growth=True, founding_end=end, paid=lambda: False)]
    record = {"founding_reminder": "2026-12-24T05:00:00+00:00"}
    assert lifecycle.due(old, at_ist(2026, 12, 26), record, seen(at_ist(2026, 12, 26)), None, lambda: True, growth=True,
                         founding_end=end, paid=lambda: False, decks=lambda: True) == [], "once"
    assert "founding_reminder" not in [k for k, _, _ in lifecycle.due(old, at_ist(2026, 12, 24), {}, seen(at_ist(2026, 12, 24)), None,
                                                                     lambda: True, growth=False, founding_end=end, paid=lambda: False)], "off: nothing"


def test_the_free_deck_note_goes_in_the_first_week_once_a_month_unless_a_deck_was_made(w):
    old = {**FREE, "created_at": "2026-10-01T00:00:00+00:00"}
    def kinds(now, decks=False, record=None):
        return [(k, key) for k, key, _ in lifecycle.due(old, now, record or {}, now.astimezone(IST).date().isoformat(), None, lambda: True,
                                                        growth=True, decks=lambda: decks)]
    assert kinds(at_ist(2027, 1, 1)) == [("free_deck", "free_deck:2027-01")]
    assert kinds(at_ist(2027, 1, 9)) == []
    assert kinds(at_ist(2027, 1, 2), decks=True) == []
    assert kinds(at_ist(2027, 1, 3), record={"free_deck:2027-01": "2027-01-01T04:00:00+00:00"}) == []
    new = {**FREE, "created_at": at_ist(2027, 1, 1, 8).isoformat()}
    assert "free_deck" not in [k for k, _, _ in lifecycle.due(new, at_ist(2027, 1, 3), {"welcome": "x"}, "2027-01-03", None, lambda: True,
                                                             growth=True, decks=lambda: False)], "an account made this month was just welcomed"


def test_the_sweep_sends_the_new_emails_only_with_the_switch_on(w, monkeypatch):
    sent = []
    monkeypatch.setattr(lifecycle.alerts, "email_ready", lambda: True)
    monkeypatch.setattr(lifecycle.alerts, "send_email", lambda to, subject, text, html=None, headers=None: sent.append(subject))
    monkeypatch.setattr(lifecycle.db, "all_profiles", lambda: [{**FREE, "created_at": "2026-10-01T00:00:00+00:00"}])
    monkeypatch.setattr(lifecycle, "decks_this_month", lambda uid, now: 0)
    db.set_setting("lastseen:u-x", "2026-12-28")
    now = at_ist(2027, 1, 1)
    assert lifecycle.sweep(now) == 0 and sent == []
    growth.set_flag("emails", True)
    assert lifecycle.sweep(now) == 1 and sent == ["Your free theme deck for January"]


# ---------- loop 5: the weekly theme article ----------
def test_every_committed_theme_makes_an_article_of_its_own_figures_with_dated_facts_and_the_two_links():
    import re
    now = datetime(2026, 12, 9, 5, tzinfo=timezone.utc)
    for src in committed():
        post = weekly_article.article(src, now)
        assert weekly_article.problems(src, post) == [], post["slug"]
        assert post["slug"].startswith("weekly-") and blog.valid_slug(post["slug"])
        assert post["indexable"] is False and post["published"] is True
        text = blog.plain_text(post["blocks"])
        assert re.search(r"\d", post["title"]), "a hook with a figure"
        assert "Worked out on" in text and src["period"]["year"] in text, "the figures carry their dates"
        links = json.dumps(post["blocks"])
        assert f'"href": "{src["page"]}"' in links and '"href": "/new"' in links
        assert not re.search(ADVICE, f"{post['title']} {post['summary']} {text}", re.I), post["slug"]
        assert len(post["title"]) <= 160 and len(post["summary"]) <= 380


def committed() -> list[dict]:
    from pathlib import Path
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((Path(blog_research.__file__).with_name("blog_themes")).glob("*.json"))]


def test_one_article_a_week_from_wednesday_a_different_theme_each_week_and_the_switch_puts_them_in_search(w, monkeypatch):
    c = w["client"]
    monkeypatch.setattr(weekly_article, "sources", committed)        # the test world keeps no committed theme posts
    tue = datetime(2026, 12, 8, 10, tzinfo=IST)
    assert weekly_article.run_if_due(tue) is None, "not before Wednesday 9:00 IST"
    wed = datetime(2026, 12, 9, 10, tzinfo=IST)
    first = weekly_article.run_if_due(wed)
    assert first and first["result"] == "new" and first["indexable"] is False
    assert weekly_article.run_if_due(wed + timedelta(hours=5)) is None, "once a week"
    page = c.get(f"/blog/{first['slug']}")
    assert page.status_code == 200 and "noindex" in page.text
    assert first["slug"] not in c.get("/blog").text, "not listed while kept out of search"
    nxt = weekly_article.run_if_due(wed + timedelta(days=7))
    assert nxt and nxt["slug"] != first["slug"] and nxt["slug"].split("-2026")[0] != first["slug"].split("-2026")[0]
    # the owner's switch: both in search, and the next ones too
    r = c.put("/admin/growth/flags", json={"name": "weekly_index", "on": True}, headers=headers("admin-token"))
    assert r.status_code == 200 and r.json()["flags"]["weekly_index"] is True
    assert all(a["indexable"] for a in r.json()["articles"]) and len(r.json()["articles"]) == 2
    assert first["slug"] in c.get("/blog").text
    assert weekly_article.run_if_due(wed + timedelta(days=14))["indexable"] is True


def test_admin_growth_needs_the_owner(w):
    c = w["client"]
    assert c.get("/admin/growth", headers=headers("pro-token")).status_code == 403
    assert c.put("/admin/growth/flags", json={"name": "emails", "on": True}, headers=headers("pro-token")).status_code == 403
    g = c.get("/admin/growth", headers=headers("admin-token")).json()
    assert g["flags"] == {"emails": False, "weekly_index": False}
    assert set(g) >= {"invites", "bonus", "guest_saves", "share_visits", "articles"}
    assert c.put("/admin/growth/flags", json={"name": "nope", "on": True}, headers=headers("admin-token")).status_code == 400


# ---------- the 7-day Pro trial (owner, 2 Dec, through the coordinator) ----------
from app import pro_trial  # noqa: E402


def new_account(w, uid: str, made: datetime | None = None, email: str | None = None):
    made = made or datetime.now(timezone.utc) - timedelta(minutes=5)
    for p in w["db"].tables["profiles"]:
        if p["id"] == uid:
            p["created_at"] = made.isoformat()
            if email:
                p["email"] = email
    db.forget_profiles() if hasattr(db, "forget_profiles") else None


@pytest.fixture
def trial(w):
    pro_trial.forget()
    pro_trial.mark_start(datetime.now(timezone.utc) - timedelta(hours=1))
    yield w
    pro_trial.forget()


def test_a_new_account_gets_pro_for_seven_days_and_an_older_one_none(trial):
    c = trial["client"]
    new_account(trial, "u-free")
    me = c.get("/me", headers=headers("free-token")).json()
    assert me["plan"] == "pro" and me["paid_plan"] == "free"
    assert me["pro_trial"]["days_left"] == 7 and me["pro_trial"]["days"] == 7
    assert me["usage"]["backtests_limit"] is None, "Pro's limits while it runs"
    end = datetime.fromisoformat(me["pro_trial"]["until"])
    assert timedelta(days=6, hours=23) < end - datetime.now(timezone.utc) <= timedelta(days=7)
    # an account made before the trial was switched on (every existing one) never gets it
    old = c.get("/me", headers=headers("basic-token")).json()
    assert old["pro_trial"] is None
    assert pro_trial.row("u-basic") is None
    # nothing is stored as a plan: billing and the paying counts never see a trial
    prof = next(p for p in trial["db"].tables["profiles"] if p["id"] == "u-free")
    assert prof["plan"] == "free" and not prof.get("razorpay_subscription_id")


def test_one_trial_per_mailbox_and_none_for_an_account_made_again(trial):
    c = trial["client"]
    now = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    assert pro_trial.maybe_start({"id": "u-n1", "email": "Some.One+a@gmail.com", "created_at": now, "plan": "free"}) == "started"
    # the same Google account or address again, as another account (deleted and made again, or a +tag or dots)
    assert pro_trial.maybe_start({"id": "u-auto105-0", "email": "someone@googlemail.com",
                                  "created_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(), "plan": "free"}) == "used"
    assert pro_trial.row("u-auto105-0") is None and pro_trial.until({"id": "u-n1"})
    # a sign-in whose address isn't the profile's (the sign-in didn't prove it) starts none
    new_account(trial, "u-free", email="other@example.com")
    assert c.get("/me", headers=headers("free-token")).json()["pro_trial"] is None
    # an account a day old or more, and one already paying, get none
    assert pro_trial.maybe_start({"id": "u-x1", "email": "x1@example.com", "created_at": (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()}) is None
    assert pro_trial.maybe_start({"id": "u-x2", "email": "x2@example.com", "created_at": datetime.now(timezone.utc).isoformat(),
                                  "plan": "pro", "plan_status": "active"}) is None
    assert pro_trial.row("u-x1") is None and pro_trial.row("u-x2") is None


def test_at_the_end_the_account_is_free_again_with_its_data_kept_and_pro_locked(trial):
    c = trial["client"]
    new_account(trial, "u-free")
    from tests.test_notebooks import EMA
    nb = c.post("/notebooks", json={"name": "kept", "strategy": EMA, "instrument": "CRYPTO:BTC-USD"}, headers=headers("free-token")).json()
    assert c.get("/me", headers=headers("free-token")).json()["plan_info"]["fno"] is True
    # seven days later
    r = json.loads(db.get_setting("protrial:u-free"))
    db.set_setting("protrial:u-free", json.dumps({**r, "until": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()}))
    pro_trial._rows.update(read_at=-1e9)
    me = c.get("/me", headers=headers("free-token")).json()
    assert me["plan"] == "free" and me["pro_trial"] is None
    assert me["plan_info"]["fno"] is False and me["usage"]["backtests_limit"] == 5, "Free's locks and limits, as for any Free account"
    assert c.get(f"/notebooks/{nb['id']}", headers=headers("free-token")).status_code == 200, "data kept"
    assert pro_trial.admin_note("u-free")["state"] == "over"
    assert pro_trial.maybe_start({"id": "u-free", "email": "free@example.com", "created_at": datetime.now(timezone.utc).isoformat()}) is None, "never a second"


def test_paying_during_the_trial_ends_it_and_the_founding_count_never_counts_a_trial(trial, monkeypatch):
    from app import billing, offers
    c = trial["client"]
    new_account(trial, "u-free")
    c.get("/me", headers=headers("free-token"))
    assert pro_trial.admin_note("u-free")["state"] == "running"
    assert "u-free" not in (offers._paying_ids() or set())
    users = c.get("/admin/users", headers=headers("admin-token")).json()
    row = next(u for u in (users if isinstance(users, list) else users.get("users", [])) if u["id"] == "u-free")
    assert row["pro_trial"]["state"] == "running" and row["plan"] == "free" and row["paying"] is False
    monkeypatch.setattr(billing, "plan_for", lambda sub: "pro")
    prof = next(p for p in trial["db"].tables["profiles"] if p["id"] == "u-free")
    billing.activate(dict(prof), {"id": "sub_trial1", "current_end": int((datetime.now(timezone.utc) + timedelta(days=365)).timestamp())})
    assert pro_trial.admin_note("u-free")["state"] == "paid"
    assert pro_trial.until({"id": "u-free"}) is None


# ---------- LIVE20B-010: who makes StratLab ----------
def test_who_makes_stratlab_is_hidden_until_the_owner_types_a_name_and_shows_his_words_then(w, monkeypatch):
    from app import site_maker
    from app.config import settings
    c = w["client"]
    site_maker.forget()
    assert c.get("/public/maker").json() == {"maker": None}, "hidden while empty: nothing invented"
    assert c.put("/admin/maker", json={"name": "A Name"}, headers=headers("pro-token")).status_code == 403
    r = c.put("/admin/maker", json={"name": "  A <b>Name</b> ", "background": "Line one.\n Line two."}, headers=headers("admin-token"))
    assert r.status_code == 200 and r.json()["maker"] == {"name": "A Name", "background": "Line one. Line two.", "photo": ""}
    got = c.get("/public/maker").json()["maker"]
    assert got["name"] == "A Name" and got["background"] == "Line one. Line two." and got["photo"] is None
    assert got["contact"] == settings.REPLY_TO_EMAIL
    assert got["usage"] is None, "a small count is never shown"
    # from the floor up, the real count (the owner's own backtests left out), kept for an hour
    monkeypatch.setattr(site_maker, "backtests_run", lambda now=None: 1234)
    assert c.get("/public/maker").json()["maker"]["usage"] == "1,234 backtests run on StratLab so far"
    assert c.put("/admin/maker", json={"name": "A Name", "photo": "javascript:x"}, headers=headers("admin-token")).status_code == 400
    c.put("/admin/maker", json={"name": ""}, headers=headers("admin-token"))
    assert c.get("/public/maker").json() == {"maker": None}


def test_the_usage_figure_leaves_out_the_owner_and_is_counted_once_an_hour(w, monkeypatch):
    from app import site_maker
    site_maker.forget()
    for uid in ("u-free", "u-free", "u-basic", "u-admin"):
        db.add_usage(uid, "backtest")
    monkeypatch.setattr(site_maker, "_own_ids", lambda: {"u-admin"})
    assert site_maker.backtests_run(now=100.0) == 3
    db.add_usage("u-pro", "backtest")
    assert site_maker.backtests_run(now=200.0) == 3, "kept for the hour"
    assert site_maker.backtests_run(now=100.0 + site_maker.TTL + 1) == 4


# ---------- LIVE20B-003/004/005: the founding offer's words, places left, the student line ----------
def test_the_founding_words_say_the_saving_the_places_left_and_the_regular_prices(w, monkeypatch):
    from app import offers
    # (changed on purpose, price210: the owner, 23 Dec, "Keep Basic at 4,999"): the offer is Pro's alone, Basic has one price
    words = offers.founding_words({"basic": 4999, "pro": 19999}, 97, {"basic": 699, "pro": 1999})
    # (changed on purpose, Release 225: the year and the 100 places are said in the badge, as it stands over the monthly prices too)
    assert words["badge"] == "Pro yearly: save 37% · founding price for the first 100 members, ends 31 Dec"          # 1 - 14,999 / (1,999 x 12) = 37.5%
    assert words["places"] == "97 of 100 places left"
    assert words["card"] == {"basic": "", "pro": "Founding price until 31 Dec, kept on renewal"}
    assert words["regular"] == "Pro is ₹19,999 a year after 31 Dec 2026. Basic is ₹4,999 a year, before and after."
    assert "rupees only" in words["inr_only"]
    assert offers.founding_words({"basic": 4999, "pro": 19999})["places"] == "", "no count, no places line"
    # (changed on purpose, ux128 C21-3): nobody has paid yet, so "100 of 100 places left" is not shown
    assert offers.founding_words({"basic": 4999, "pro": 19999}, 100)["places"] == ""
    # the places left come from the same count that closes the offer
    monkeypatch.setattr(offers, "founding_open", lambda now=None: True)
    monkeypatch.setattr(offers, "paying_customers", lambda: 3)
    got = offers.founding_public()
    assert got["left"] == 97 and got["places"] == "97 of 100 places left"
    monkeypatch.setattr(offers, "paying_customers", lambda: None)
    assert offers.founding_public()["left"] is None


def test_the_student_price_is_said_signed_out_while_payments_are_on(w, monkeypatch):
    from app import billing, plans as plans_mod
    monkeypatch.setattr(billing, "enabled", lambda: True)
    st = plans_mod.offer_state()["student"]
    assert st["price"] == 2499 and st["line"].startswith("Student? Basic is ₹2,499 a year")
    monkeypatch.setattr(billing, "enabled", lambda: False)
    assert plans_mod.offer_state()["student"] is None
