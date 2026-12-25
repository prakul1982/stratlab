"""outreach138: StratLab's approved outreach email, from outreach@ through the Zoho Mail API (stubbed here)."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from app import db, outreach
from app.config import settings

MON_NOON = datetime(2026, 12, 7, 6, 30, tzinfo=timezone.utc)        # Monday 12:00 IST


class Resp:
    def __init__(self, code, body):
        self.status_code, self._body = code, body

    def json(self):
        return self._body


class Zoho:
    """Answers like Zoho: a token, the mail account, and each send recorded."""

    def __init__(self, refuse=(), boom=()):
        self.sent, self.trades, self.refuse, self.boom = [], [], set(refuse), set(boom)

    def post(self, url, timeout=None, data=None, json=None, headers=None):
        if url == outreach.ACCOUNTS:
            self.trades.append(data["grant_type"])
            if data["grant_type"] == "authorization_code":
                if data["code"] == "used":
                    return Resp(200, {"error": "invalid_code"})
                return Resp(200, {"access_token": "a1", "refresh_token": "r1", "expires_in": 3600})
            return Resp(200, {"access_token": "a2", "expires_in": 3600})
        assert headers["Authorization"].startswith("Zoho-oauthtoken ")
        assert url == f"{outreach.MAIL}/77/messages" and json["fromAddress"] == "outreach@stratlab.studio"
        if json["toAddress"] in self.boom:
            raise httpx.ReadTimeout("slow")
        if json["toAddress"] in self.refuse:
            return Resp(400, {"status": {"code": 400}})
        self.sent.append(json)
        return Resp(200, {"status": {"code": 200}, "data": {"messageId": "m"}})

    def get(self, url, headers=None, timeout=None):
        assert url == outreach.MAIL
        return Resp(200, {"status": {"code": 200}, "data": [{"accountId": "77"}]})


@pytest.fixture
def store(monkeypatch):
    kept = {}
    monkeypatch.setattr(db, "get_setting", lambda k: kept.get(k))
    monkeypatch.setattr(db, "set_setting", lambda k, v: kept.__setitem__(k, v))
    monkeypatch.setattr(settings, "OUTREACH_ON", "on")
    monkeypatch.setattr(settings, "OUTREACH_DAILY", "10")
    monkeypatch.setattr(settings, "ZOHO_CLIENT_ID", "cid")
    monkeypatch.setattr(settings, "ZOHO_CLIENT_SECRET", "cs")
    monkeypatch.setattr(settings, "ZOHO_GRANT_CODE", "fresh")
    monkeypatch.setattr(outreach, "_token", {"value": None, "until": 0.0})
    camp = {"id": "c1", "approved": "yes", "until": "2026-12-12", "subject": "Hello",
            "body": ["Dear {greeting},", "Body."],
            "to": [{"email": f"p{i}@firm.in", "greeting": f"Firm {i}"} for i in range(5)]}
    monkeypatch.setattr(outreach, "campaigns", lambda: [camp])
    return kept


def test_grant_code_is_traded_once_and_kept(store):
    z = Zoho()
    assert outreach.trade_grant_code(z) and json.loads(store[outreach.AUTH_KEY])["refresh"] == "r1"
    assert outreach.trade_grant_code(z) and z.trades == ["authorization_code"]     # the same code: not traded again


def test_a_used_grant_code_says_to_make_a_new_one(store, monkeypatch):
    monkeypatch.setattr(settings, "ZOHO_GRANT_CODE", "used")
    with pytest.raises(outreach.ZohoError, match="generate a new one"):
        outreach.trade_grant_code(Zoho())
    assert outreach.AUTH_KEY not in store


def test_sends_two_a_pass_each_address_once_with_the_opt_out(store):
    z = Zoho()
    outreach.trade_grant_code(z)
    assert outreach.run(MON_NOON, z) == 2
    assert [m["toAddress"] for m in z.sent] == ["p0@firm.in", "p1@firm.in"]
    assert z.sent[0]["content"].startswith("Dear Firm 0,\n\nBody.") and outreach.OPT_OUT in z.sent[0]["content"]
    assert z.sent[0]["mailFormat"] == "plaintext" and z.sent[0]["subject"] == "Hello"
    for _ in range(5):
        outreach.run(MON_NOON, z)
    assert sorted(m["toAddress"] for m in z.sent) == [f"p{i}@firm.in" for i in range(5)]     # five people, five emails
    assert outreach.status()["queued"] == 0


def test_the_daily_cap_holds(store, monkeypatch):
    monkeypatch.setattr(settings, "OUTREACH_DAILY", "3")
    z = Zoho()
    outreach.trade_grant_code(z)
    for _ in range(4):
        outreach.run(MON_NOON, z)
    assert len(z.sent) == 3
    outreach.run(MON_NOON.replace(day=8), z)          # the next day: room again
    assert len(z.sent) == 5


@pytest.mark.parametrize("when", [datetime(2026, 12, 5, 6, 30, tzinfo=timezone.utc),     # Saturday
                                  datetime(2026, 12, 7, 2, 0, tzinfo=timezone.utc),      # Monday 7:30 am IST
                                  datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc)])   # after the campaign's date
def test_nothing_outside_weekday_hours_or_after_the_campaign(store, when):
    z = Zoho()
    outreach.trade_grant_code(z)
    assert outreach.run(when, z) == 0 and z.sent == []


def test_the_switch_and_setup_gate_everything(store, monkeypatch):
    z = Zoho()
    assert outreach.run(MON_NOON, z) == 0                       # no refresh token yet
    outreach.trade_grant_code(z)
    monkeypatch.setattr(settings, "OUTREACH_ON", "")
    assert outreach.run(MON_NOON, z) == 0 and z.sent == []      # switched off


def test_a_refused_send_is_retried_but_a_timeout_never(store):
    z = Zoho(refuse={"p0@firm.in"}, boom={"p1@firm.in"})
    outreach.trade_grant_code(z)
    outreach.run(MON_NOON, z)
    led = json.loads(store[outreach.SENT_KEY])
    assert led["p0@firm.in"]["state"] == "refused" and led["p1@firm.in"]["state"] == "unknown"
    z.refuse.clear()
    z.boom.clear()
    for _ in range(4):
        outreach.run(MON_NOON, z)
    got = [m["toAddress"] for m in z.sent]
    assert "p0@firm.in" in got and "p1@firm.in" not in got     # a timeout may have sent it: never twice


def test_the_approved_list_is_well_formed():
    camps = json.loads(outreach.LIST.read_text())["campaigns"]
    assert camps
    for c in camps:
        assert c["approved"] and c["until"] and c["subject"] and "{greeting}" in c["body"][0]
        text = " ".join(c["body"]).lower()
        assert "profit" not in text and "guarantee" not in text
        assert "to" not in c                        # Release 233: the people are the server's private setting, never in this file


def test_the_people_come_from_the_private_setting_once_each(monkeypatch):
    """Release 233 (the owner, 25 Dec: "try to hide them all"): the repository is public, so it names nobody."""
    monkeypatch.setitem(outreach.state, "last_error", None)
    ids = [c["id"] for c in json.loads(outreach.LIST.read_text())["campaigns"]]
    monkeypatch.setattr(settings, "OUTREACH_PEOPLE", None)
    assert [c["to"] for c in outreach.campaigns()] == [[] for _ in ids]
    monkeypatch.setattr(settings, "OUTREACH_PEOPLE", "{not json")
    assert all(c["to"] == [] for c in outreach.campaigns()) and "OUTREACH_PEOPLE" in outreach.state["last_error"]
    asha = {"email": "Asha@firm.in", "greeting": "Asha", "topic": "options"}
    monkeypatch.setattr(settings, "OUTREACH_PEOPLE", json.dumps({ids[-1]: [asha, {"email": "asha@firm.in"}, {"email": "no address"}, "x"],
                                                                 "another": [asha]}))
    assert [c["to"] for c in outreach.campaigns()] == [[]] * (len(ids) - 1) + [[asha]]


def test_the_repository_names_nobody_we_write_to():
    """No campaign file, code or note holds a personal mailbox: a list of people is set on the server, never committed."""
    root = Path(__file__).resolve().parents[2]
    found = []
    for folder, kinds in ((root / "backend" / "app", ("*.json", "*.py", "*.csv", "*.md", "*.txt")), (root / "docs", ("*.md", "*.csv", "*.json", "*.txt"))):
        for f in (x for k in kinds for x in folder.rglob(k)):
            hits = re.findall(r"[\w.+-]+@(?:gmail|googlemail|yahoo|outlook|hotmail|rediffmail|icloud|proton|protonmail)\.[a-z.]{2,}", f.read_text(errors="ignore"), re.I)
            if hits:
                found.append((str(f.relative_to(root)), len(hits)))
    assert not found, found


def test_setup_loop_gives_up_in_time(store, monkeypatch):
    calls = {"n": 0}

    def down():
        calls["n"] += 1
        raise httpx.ConnectError("down")

    monkeypatch.setattr(outreach, "trade_grant_code", down)
    t = {"now": 0.0}
    outreach._setup_loop(clock=lambda: t["now"], wait=lambda s: t.__setitem__("now", t["now"] + s))
    assert calls["n"] == outreach.SETUP_FOR // 30 + 1 and outreach.state["setup"].startswith("waiting")
