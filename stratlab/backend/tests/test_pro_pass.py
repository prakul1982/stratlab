"""A private Pro link (pro_pass, owner 25 Dec): Pro for the link's days from first use, for a new or an older account, within its seats and
its last day; never stored as a plan, never lengthened by a second use."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app import main  # noqa: F401, I001  (first: the app loads its jobs before the modules built on it)
from app import db, pro_pass, pro_trial
from app.config import settings
from tests import world
from tests.fake_db import headers

CODE = "acme-0123456789abcdef"


def link(code=CODE, **kw):
    ends = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    used = kw.pop("used", None)
    if used is not None:
        db.set_setting(pro_pass.KEY + code, json.dumps({"used": used}))
    settings.PRO_LINKS = json.dumps({**json.loads(settings.PRO_LINKS or "{}"), code: {"label": "Acme team", "days": 90, "seats": 2, "ends": ends, **kw}})


@pytest.fixture
def w(monkeypatch):
    monkeypatch.setattr(settings, "PRO_LINKS", "")
    built = world.build(monkeypatch)
    pro_trial.forget()
    yield built
    pro_trial.forget()
    built["close"]()


def use(w, who="free-token", code=CODE):
    return w["client"].post("/me/pass", json={"code": code}, headers=headers(who)).json()


def test_the_link_gives_an_older_free_account_pro_for_its_days(w):
    link()
    c = w["client"]
    assert c.get("/me", headers=headers("free-token")).json()["plan"] == "free"
    got = use(w)
    assert got["status"] == "given" and got["label"] == "Acme team"
    left = datetime.fromisoformat(got["until"]) - datetime.now(timezone.utc)
    assert timedelta(days=89, hours=23) < left <= timedelta(days=90)
    me = c.get("/me", headers=headers("free-token")).json()
    assert me["plan"] == "pro" and me["paid_plan"] == "free" and me["pro_trial"]["days_left"] == 90
    prof = next(p for p in w["db"].tables["profiles"] if p["id"] == "u-free")
    assert prof["plan"] == "free", "never stored as a plan"
    # a second use says so and gives no more time, nor takes another seat
    again = use(w)
    assert again["status"] == "already" and again["until"] == got["until"]
    assert json.loads(db.get_setting(pro_pass.KEY + CODE))["used"] == ["u-free"]


def test_it_replaces_the_seven_day_trial_and_never_shortens_time(w):
    link()
    now = datetime.now(timezone.utc)
    db.set_setting(pro_trial.ROW + "u-free", json.dumps({"until": (now + timedelta(days=7)).isoformat(), "at": now.isoformat()}))
    assert datetime.fromisoformat(use(w)["until"]) > now + timedelta(days=89)
    other = "acme-short-0123456789"
    link(other, days=5)
    assert datetime.fromisoformat(use(w, code=other)["until"]) > now + timedelta(days=89)


def test_a_wrong_an_ended_and_a_full_link_give_nothing(w):
    assert use(w)["status"] == "bad_code"
    assert use(w, code="NOT A CODE")["status"] == "bad_code"
    link(ends=(datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
    assert use(w)["status"] == "ended"
    link(seats=1, used=["someone"])
    assert use(w)["status"] == "full"
    assert pro_trial.row("u-free") is None
    assert w["client"].get("/me", headers=headers("free-token")).json()["plan"] == "free"


def test_a_paying_pro_account_uses_no_seat_and_signed_out_is_refused(w):
    link()
    assert use(w, "pro-token")["status"] == "paying"
    assert db.get_setting(pro_pass.KEY + CODE) is None
    assert w["client"].post("/me/pass", json={"code": CODE}).status_code == 401


def test_only_links_that_can_work_are_ready_and_the_log_never_says_a_code(w):
    assert pro_pass.startup_line() == "pro links: 0 ready"
    link()
    assert pro_pass.startup_line() == "pro links: 1 ready"
    for bad in ("not json", "[]", json.dumps({CODE: {"days": 90}}), json.dumps({CODE: "x"}), json.dumps({"short": {"days": 1, "seats": 1, "ends": "2030-01-01"}})):
        settings.PRO_LINKS = bad
        assert pro_pass.links() == {} and "holds no link that works" in pro_pass.startup_line()
        assert use(w)["status"] == "bad_code"
