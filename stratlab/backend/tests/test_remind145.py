"""remind145 (owner, 6 Dec: "yes build the email reminder"): advance tax reminders for a visitor, no sign-in, with consent and a
confirmation first."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import db, mail_tokens, main, money_advance_tax as A, tax_remind as R

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def store(monkeypatch):
    """The settings store in memory, as the outreach tests keep it."""
    kept: dict = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(db, "delete_setting", lambda k: kept.pop(k, None))
    monkeypatch.setattr(db, "all_settings_with_prefix", lambda p, page=1000: [(k, v) for k, v in list(kept.items()) if k.startswith(p)])
    R._hour.update(h="", by={}, all=0)
    R._pruned["day"] = ""
    return kept


class Outbox:
    def __init__(self):
        self.sent = []

    def __call__(self, to, subject, text, html, headers):
        self.sent.append((to, subject, text, html))


def _link(outbox) -> str:
    text = outbox.sent[-1][2]
    return text[text.index("/reminders/tax/confirm?t="):].split()[0].split("t=", 1)[1]


def test_consent_and_a_real_address_are_needed():
    box = Outbox()
    with pytest.raises(R.Refused) as e:
        R.ask("a@b.in", False, "1.1.1.1", box, NOW)
    assert e.value.code == "consent_needed"
    with pytest.raises(R.Refused) as e:
        R.ask("not-an-email", True, "1.1.1.1", box, NOW)
    assert e.value.code == "bad_email" and box.sent == []


def test_one_confirmation_then_nothing_until_it_is_pressed():
    box = Outbox()
    assert R.ask("Investor@Example.in ", True, "1.1.1.1", box, NOW) == {"sent": True}
    assert len(box.sent) == 1 and box.sent[0][0] == "investor@example.in" and box.sent[0][1] == "Confirm your advance tax reminders"
    assert R.confirmed() == []                                    # pending: no reminder goes out yet
    assert R.ask("investor@example.in", True, "2.2.2.2", box, NOW + timedelta(hours=2)) == {"sent": True}
    assert len(box.sent) == 1                                     # at most one confirmation a day per address, whoever asks
    t = _link(box)
    assert R.address_of(t) == "investor@example.in" and R.confirmed() == []          # reading the link confirms nothing
    assert R.confirm(t) == "investor@example.in"
    assert R.confirmed() == [(R.visitor_id("investor@example.in"), "investor@example.in")]
    assert R.ask("investor@example.in", True, "3.3.3.3", box, NOW + timedelta(days=2)) == {"sent": True} and len(box.sent) == 1


def test_a_forged_or_other_token_confirms_nothing():
    box = Outbox()
    R.ask("x@y.com", True, "1.1.1.1", box, NOW)
    other = mail_tokens.make(R.visitor_id("x@y.com"), R.CONFIRM, "someone@else.com")
    assert R.confirm(other) is None and R.confirm("junk.token") is None
    assert R.confirm(mail_tokens.make(R.visitor_id("x@y.com"), "unsubscribe", "x@y.com")) is None
    assert R.confirmed() == []


def test_asks_are_limited_per_address_and_for_the_site(monkeypatch):
    box = Outbox()
    for i in range(R.PER_ADDRESS_PER_HOUR):
        R.ask(f"p{i}@q.com", True, "9.9.9.9", box, NOW)
    with pytest.raises(R.Refused) as e:
        R.ask("p9@q.com", True, "9.9.9.9", box, NOW)
    assert e.value.status == 429
    monkeypatch.setattr(R, "SITE_PER_HOUR", 4)
    R.ask("z@q.com", True, "8.8.8.8", box, NOW)
    with pytest.raises(R.Refused) as e:
        R.ask("w@q.com", True, "7.7.7.7", box, NOW)
    assert e.value.status == 503


def test_unsubscribe_erases_the_address_and_prune_erases_the_unconfirmed():
    box = Outbox()
    R.ask("keep@me.in", True, "1.1.1.1", box, NOW)
    R.confirm(_link(box))
    vid = R.visitor_id("keep@me.in")
    assert R.off(vid) and R.confirmed() == []
    assert "email" not in R._row(vid) and R.counts()["off"] == 1
    R.ask("never@confirms.in", True, "2.2.2.2", box, NOW)
    assert R.prune(NOW + timedelta(days=3)) == 0 and R.counts()["pending"] == 1
    R._pruned["day"] = ""
    assert R.prune(NOW + timedelta(days=9)) == 1 and R.counts()["pending"] == 0


def test_the_routes_ask_confirm_with_a_button_and_unsubscribe(monkeypatch):
    sent = []
    monkeypatch.setattr(main.alerts, "email_ready", lambda: True)
    monkeypatch.setattr(main.alerts, "send_email", lambda to, subject, text, html=None, headers=None: sent.append((to, text)))
    c = TestClient(main.app)
    assert c.post("/public/tax-reminder", json={"email": "r@s.in", "consent": False}).status_code == 400
    r = c.post("/public/tax-reminder", json={"email": "r@s.in", "consent": True})
    assert r.status_code == 200 and len(sent) == 1
    t = sent[0][1][sent[0][1].index("t=") + 2:].split()[0]
    page = c.get(f"/reminders/tax/confirm?t={t}")
    assert page.status_code == 200 and "Start my reminders" in page.text and R.confirmed() == []
    assert "Reminders on" in c.post(f"/reminders/tax/confirm?t={t}").text and len(R.confirmed()) == 1
    assert c.get("/reminders/tax/confirm?t=bad").status_code == 400
    u = mail_tokens.make(R.visitor_id("r@s.in"), "unsubscribe", R.UNSUB)
    assert "advance tax reminders" in c.get(f"/unsubscribe?t={u}").text and len(R.confirmed()) == 1     # the page asks first
    assert c.post(f"/unsubscribe?t={u}").status_code == 200 and R.confirmed() == []


def test_no_email_service_no_ask(monkeypatch):
    monkeypatch.setattr(main.alerts, "email_ready", lambda: False)
    assert TestClient(main.app).post("/public/tax-reminder", json={"email": "r@s.in", "consent": True}).status_code == 503


def test_the_daily_job_sends_confirmed_visitors_the_reminder_once(monkeypatch):
    box = Outbox()
    R.ask("v1@a.in", True, "1.1.1.1", box, NOW)
    R.confirm(_link(box))
    R.ask("v2@a.in", True, "2.2.2.2", box, NOW)                  # never confirmed: never reminded
    mails = []
    monkeypatch.setattr(A.alerts, "email_ready", lambda: True)
    monkeypatch.setattr(A.alerts, "send_email", lambda to, subject, text, html=None, headers=None: mails.append((to, subject, text, headers)))
    monkeypatch.setattr(A, "subscribers", lambda: [])
    eve = datetime(2026, 12, 8, 4, 0, tzinfo=ZoneInfo("UTC"))            # 09:30 IST, 7 days before 15 Dec
    job = A.Job()
    assert job.tick(eve) == 1 and [m[0] for m in mails] == ["v1@a.in"]
    to, subject, text, headers = mails[0]
    assert "15 Dec" in subject and "/tax/advance-tax" in text and "/unsubscribe?t=" in text
    assert "asked for advance tax reminders on stratlab.studio" in text and "List-Unsubscribe" in headers
    assert job.tick(eve) == 0                                                # once
