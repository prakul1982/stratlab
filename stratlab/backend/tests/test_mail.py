"""Newsletter email plumbing: the HTTPS email services, HTML and headers, signed unsubscribe and confirmation links,
and the public pages those links open."""
import json
import time
from email import message_from_bytes

import httpx
import pytest

from app import alerts, db, mail_tokens, newsletter_prefs
from app.config import settings
from tests import world as W


@pytest.fixture
def no_email(monkeypatch):
    for k in ("BREVO_API_KEY", "RESEND_API_KEY", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "ALERT_FROM_EMAIL"):
        monkeypatch.setattr(settings, k, "")
    monkeypatch.setattr(settings, "ADMIN_EMAILS", "owner@example.com, other@example.com")


def _capture(monkeypatch, status=201):
    calls = []

    def post(url, **kw):
        calls.append((url, kw))
        return httpx.Response(status, json={"message": "sender not verified"} if status >= 400 else {"messageId": "x"})
    monkeypatch.setattr(httpx, "post", post)
    return calls


def test_brevo_request_shape_and_sender_falls_back_to_the_first_admin(no_email, monkeypatch):
    monkeypatch.setattr(settings, "BREVO_API_KEY", "xkeysib-test")
    calls = _capture(monkeypatch)
    assert alerts.email_ready()
    alerts.send_email("a@b.c", "Hello", "Plain", html="<p>Rich</p>", headers={"List-Unsubscribe": "<https://x>"})
    url, kw = calls[0]
    assert url == "https://api.brevo.com/v3/smtp/email" and kw["headers"]["api-key"] == "xkeysib-test"
    assert kw["json"] == {"sender": {"name": "StratLab", "email": "owner@example.com"}, "to": [{"email": "a@b.c"}],
                          "subject": "Hello", "textContent": "Plain", "htmlContent": "<p>Rich</p>",
                          "headers": {"List-Unsubscribe": "<https://x>", **alerts.NO_TRACKING}, "replyTo": {"email": settings.REPLY_TO_EMAIL}}
    assert settings.REPLY_TO_EMAIL == "support@stratlab.studio"                # replies go to support@
    monkeypatch.setattr(settings, "ALERT_FROM_EMAIL", "news@stratlab.studio")
    alerts.send_email("a@b.c", "Hello", "Plain")                          # the old three-argument call
    assert calls[1][1]["json"]["sender"]["email"] == "news@stratlab.studio"
    # R23-001: an email with no unsubscribe of its own names StratLab's Manage emails page, never the mail service's link
    assert "htmlContent" not in calls[1][1]["json"] and calls[1][1]["json"]["headers"] == {**alerts.manage_unsubscribe_headers(), **alerts.NO_TRACKING}


def test_brevo_refusal_is_reported(no_email, monkeypatch):
    monkeypatch.setattr(settings, "BREVO_API_KEY", "k")
    _capture(monkeypatch, status=400)
    with pytest.raises(RuntimeError, match="sender not verified"):
        alerts.send_email("a@b.c", "s", "b")


def test_provider_order_brevo_then_resend_then_smtp(no_email, monkeypatch):
    calls = _capture(monkeypatch, status=200)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_USER", "bot@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "pw")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_x")
    monkeypatch.setattr(settings, "BREVO_API_KEY", "br_x")
    alerts.send_email("a@b.c", "s", "b")
    monkeypatch.setattr(settings, "BREVO_API_KEY", "")
    alerts.send_email("a@b.c", "s", "b", html="<b>b</b>", headers={"X-Test": "1"})
    assert [u for u, _ in calls] == ["https://api.brevo.com/v3/smtp/email", "https://api.resend.com/emails"]
    assert calls[1][1]["json"]["html"] == "<b>b</b>" and calls[1][1]["json"]["headers"] == {"X-Test": "1", **alerts.manage_unsubscribe_headers()}

    sent = []

    class FakeSMTP:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self): pass
        def login(self, *a): pass
        def send_message(self, msg): sent.append(msg)
    monkeypatch.setattr(alerts.smtplib, "SMTP_SSL", FakeSMTP)
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    assert alerts.email_ready()
    alerts.send_email("a@b.c", "s", "plain", html="<p>rich</p>", headers={"List-Unsubscribe": "<https://x.example/unsubscribe?t=abc>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"})
    msg = message_from_bytes(sent[0].as_bytes())
    assert msg.get_content_type() == "multipart/alternative" and msg["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert [p.get_content_type() for p in msg.get_payload()] == ["text/plain", "text/html"]
    alerts.send_email("a@b.c", "s", "plain")
    assert sent[1].get_content_type() == "text/plain"
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    assert not alerts.email_ready()


def test_tokens_round_trip_and_reject_tampering_and_old_confirm_links(monkeypatch):
    monkeypatch.setattr(settings, "MAIL_TOKEN_SECRET", "s3cret")
    t = mail_tokens.make("u-1", "unsubscribe", "market_in")
    assert mail_tokens.read(t, "unsubscribe") == ("u-1", "market_in")
    assert mail_tokens.read(t, "confirm") is None                          # made for something else
    payload, sig = t.split(".")
    forged = mail_tokens._b64(json.dumps(["u-2", "unsubscribe", "all", int(time.time())]).encode())
    for bad in (forged + "." + sig, payload + "." + sig[:-2] + "AA", payload, "", "a.b.c", "!!.??"):
        assert mail_tokens.read(bad, "unsubscribe") is None
    monkeypatch.setattr(settings, "MAIL_TOKEN_SECRET", "other")
    assert mail_tokens.read(t, "unsubscribe") is None                     # a different server secret
    monkeypatch.setattr(settings, "MAIL_TOKEN_SECRET", "s3cret")
    c = mail_tokens.make("u-1", "confirm", "a@b.c")
    later = time.time() + 2 * 86400
    monkeypatch.setattr(mail_tokens.time, "time", lambda: later)
    assert mail_tokens.read(c, "confirm") == ("u-1", "a@b.c")
    assert mail_tokens.read(t, "unsubscribe") == ("u-1", "market_in")
    later += 2 * 86400
    assert mail_tokens.read(c, "confirm") is None                          # past 3 days
    monkeypatch.setattr(mail_tokens.time, "time", lambda: later + 10 ** 8)
    assert mail_tokens.read(t, "unsubscribe") == ("u-1", "market_in")    # unsubscribe links never expire


def test_secret_falls_back_to_one_derived_from_the_service_key(monkeypatch):
    monkeypatch.setattr(settings, "MAIL_TOKEN_SECRET", "")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_KEY", "service-key")
    t = mail_tokens.make("u-1", "unsubscribe", "all")
    assert mail_tokens._secret() != b"service-key" and mail_tokens.read(t, "unsubscribe") == ("u-1", "all")


def test_unsubscribe_links_and_headers(monkeypatch):
    # on the public site's own domain, which forwards them to the API (R6V-016: readers saw the API's raw host)
    monkeypatch.setattr(settings, "PUBLIC_API_URL", "https://api.example.com")
    monkeypatch.setattr(settings, "PUBLIC_SITE_URL", "https://site.example.com")
    url = alerts.unsubscribe_url("u-1", "my_stocks")
    assert url.startswith("https://site.example.com/unsubscribe?t=") and "api.example.com" not in url
    assert mail_tokens.read(url.split("t=", 1)[1], "unsubscribe") == ("u-1", "my_stocks")
    h = alerts.list_unsubscribe_headers("u-1", "my_stocks")
    assert h["List-Unsubscribe"].startswith("<https://site.example.com/unsubscribe?t=") and h["List-Unsubscribe"].endswith(">")
    assert h["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"


def test_prefs_default_off_and_validate(monkeypatch):
    w = W.build(monkeypatch)
    try:
        assert newsletter_prefs.get("u-pro") == {"market_in": "off", "market_us": "off", "my_stocks": "off"}
        assert newsletter_prefs.set("u-pro", {"market_in": "daily"})["market_in"] == "daily"
        assert newsletter_prefs.get("u-pro") == {"market_in": "daily", "market_us": "off", "my_stocks": "off"}
        for bad in ({"market_in": "hourly"}, {"crypto": "daily"}):
            with pytest.raises(ValueError):
                newsletter_prefs.set("u-pro", bad)
    finally:
        w["close"]()


def test_unsubscribe_get_and_one_click_post_need_a_valid_link(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        newsletter_prefs.set("u-pro", {"market_in": "daily", "market_us": "weekly", "my_stocks": "daily"})
        t = mail_tokens.make("u-pro", "unsubscribe", "market_in")
        r = c.get("/unsubscribe", params={"t": t})
        assert r.status_code == 200 and "text/html" in r.headers["content-type"]
        assert "Unsubscribe from the India market brief?" in r.text and "<form method=post" in r.text
        assert newsletter_prefs.get("u-pro")["market_in"] == "daily"         # opening the link (a mail scanner) changes nothing
        r = c.post("/unsubscribe", params={"t": t, "page": 1})                # the button on that page
        assert "unsubscribed from the India market brief" in r.text and "text/html" in r.headers["content-type"]
        assert newsletter_prefs.get("u-pro") == {"market_in": "off", "market_us": "weekly", "my_stocks": "daily"}

        r = c.post("/unsubscribe", params={"t": mail_tokens.make("u-pro", "unsubscribe", "my_stocks")})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
        assert newsletter_prefs.get("u-pro")["my_stocks"] == "off"

        for bad in ("", "nonsense", t[:-3] + "xyz", mail_tokens.make("u-pro", "confirm", "all"),
                    mail_tokens.make("u-pro", "unsubscribe", "crypto")):
            assert c.get("/unsubscribe", params={"t": bad}).status_code == 400
            assert c.post("/unsubscribe", params={"t": bad}).status_code == 400
        assert newsletter_prefs.get("u-pro")["market_us"] == "weekly"         # bad links changed nothing

        c.post("/unsubscribe", params={"t": mail_tokens.make("u-pro", "unsubscribe", "all")})
        assert set(newsletter_prefs.get("u-pro").values()) == {"off"}
    finally:
        w["close"]()


def test_confirming_the_newsletter_address(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        sent = []
        monkeypatch.setattr(alerts, "send_email", lambda to, subject, body, html=None, headers=None: sent.append((to, body, html)))
        monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
        monkeypatch.setattr(settings, "SMTP_USER", "bot@example.com")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "pw")
        pro = db.get_profile("u-pro")
        assert alerts.newsletter_email(pro) == "pro@example.com" and not alerts.email_confirmed(pro)

        r = c.post("/me/email/confirm", headers=W.headers("email-pro-token"))
        assert r.json() == {"confirmed": False, "sent_to": "pro@example.com"}
        to, body, html = sent[0]
        link = next(ln.split(": ", 1)[1] for ln in body.splitlines() if ln.startswith("Confirm my email: "))
        assert to == "pro@example.com" and "/email/confirm?t=" in link and link in html.replace("&amp;", "&")

        assert c.get("/email/confirm", params={"t": "forged"}).status_code == 400
        assert c.post("/email/confirm", params={"t": "forged"}).status_code == 400
        r = c.get(link[link.index("/email/confirm"):])
        assert r.status_code == 200 and "pro@example.com" in r.text and "<form method=post" in r.text
        assert "alert emails you turned on" in r.text       # confirming covers the alert emails, not only newsletters
        assert not alerts.email_confirmed(db.get_profile("u-pro"))     # opening the link (a mail scanner) confirms nothing
        r = c.post(link[link.index("/email/confirm"):])                  # the button on that page
        assert r.status_code == 200 and "pro@example.com" in r.text
        assert alerts.email_confirmed(db.get_profile("u-pro"))
        assert c.post("/me/email/confirm", headers=W.headers("email-pro-token")).json() == {"confirmed": True, "sent_to": None}

        db.update_profile("u-pro", alert_email="new@example.com")          # a new address needs confirming again
        assert not alerts.email_confirmed(db.get_profile("u-pro"))

        for i in range(4):                                      # a new address each time: one address can only be sent 3 a day
            db.update_profile("u-free", alert_email=f"free{i}@example.com")
            c.post("/me/email/confirm", headers=W.headers("free-token"))
        db.update_profile("u-free", alert_email="free4@example.com")
        r = c.post("/me/email/confirm", headers=W.headers("free-token"))
        assert r.status_code == 200
        assert c.post("/me/email/confirm", headers=W.headers("free-token")).status_code == 429   # 5 an hour

        assert alerts.email_confirmed({"id": "u-admin", "email": "owner@example.com"})     # the admin's own address
        assert not alerts.email_confirmed({"id": "u-imposter", "email": "owner@example.com", "_email_verified": False})
        assert c.post("/me/email/confirm", headers=W.headers("admin-token")).json()["confirmed"] is True
    finally:
        w["close"]()


def test_a_confirmation_link_for_an_address_the_reader_has_since_changed_confirms_nothing(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        old = mail_tokens.make("u-pro", "confirm", "pro@example.com")
        db.update_profile("u-pro", alert_email="new@example.com")            # the address changed after the link was sent
        for call in (c.get, c.post):
            r = call("/email/confirm", params={"t": old})
            assert r.status_code == 400 and "This link doesn" in r.text and "Send StratLab newsletters" not in r.text
        assert not alerts.email_confirmed(db.get_profile("u-pro"))
        assert db.get_setting(alerts.CONFIRMED + "u-pro") is None
        fresh = mail_tokens.make("u-pro", "confirm", "New@Example.com")      # a link to the current address, in any case, still works
        assert c.get("/email/confirm", params={"t": fresh}).status_code == 200
        assert c.post("/email/confirm", params={"t": fresh}).status_code == 200
        assert alerts.email_confirmed(db.get_profile("u-pro"))
    finally:
        w["close"]()


def test_brevo_ip_block_says_where_to_turn_it_off():
    from types import SimpleNamespace
    from app import alerts
    r = SimpleNamespace(status_code=401, json=lambda: {"message": "We have detected you are using an unrecognised IP address 1.2.3.4. "
                                                                  "If you performed this action make sure to add the new IP address in this link: https://app.brevo.com/security/authorised_ips"})
    msg = str(alerts._refused("Brevo", r))
    assert "Authorized IPs" in msg and "turn IP blocking off" in msg and "https://app.brevo.com/security/authorised_ips" in msg


def test_one_address_is_sent_only_a_few_confirmations_a_day_whoever_asks(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        sent = []
        monkeypatch.setattr(alerts, "send_email", lambda to, subject, body, html=None, headers=None: sent.append(to))
        monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
        monkeypatch.setattr(settings, "SMTP_USER", "bot@example.com")
        monkeypatch.setattr(settings, "SMTP_PASSWORD", "pw")
        for uid in ("u-pro", "u-basic", "u-free"):                           # three accounts type in the same stranger's address
            db.update_profile(uid, alert_email="Victim@Example.com")
        tokens = ["pro-token", "basic-token", "free-token"]
        codes = [c.post("/me/email/confirm", headers=W.headers(t)).status_code for t in tokens * 2]
        assert codes == [200, 200, 200, 429, 429, 429]
        assert sent == ["Victim@Example.com"] * 3
        db.update_profile("u-pro", alert_email="other@example.com")          # another address is a separate count
        assert c.post("/me/email/confirm", headers=W.headers("pro-token")).status_code == 200
    finally:
        w["close"]()


def test_the_alert_test_does_not_pass_on_telegrams_own_error(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        monkeypatch.setattr(alerts, "telegram_ready", lambda: True)

        def refuse(chat, text):
            raise RuntimeError("Telegram 400: Bad Request: chat not found (token 123:SECRET)")
        monkeypatch.setattr(alerts, "send_telegram", refuse)
        db.update_profile("u-pro", telegram_chat_id="123456789")
        db.set_setting(alerts.TG_VERIFY + "u-pro", '{"verified": "123456789"}')     # Telegram only reaches a verified chat
        r = c.post("/me/alerts/test", headers=W.headers("pro-token"))
        assert r.status_code == 502
        assert "chat not found" not in r.text and "SECRET" not in r.text and "Telegram couldn't deliver to that chat" in r.text
    finally:
        w["close"]()


def test_the_alert_test_hides_the_mail_services_words_from_users_but_not_admins(monkeypatch):
    w = W.build(monkeypatch)
    try:
        c = w["client"]
        monkeypatch.setattr(alerts, "email_ready", lambda: True)
        monkeypatch.setattr(alerts, "email_confirmed", lambda p: True)

        def refuse(*a, **k):
            raise RuntimeError("Brevo refused the email (401). Brevo only accepts emails from authorized IPs")
        monkeypatch.setattr(alerts, "send_message", refuse)
        db.update_profile("u-pro", alert_email="pro@example.com")
        r = c.post("/me/alerts/test", headers=W.headers("pro-token"))
        assert r.status_code == 502 and "The email couldn't be sent right now." in r.text and "Brevo" not in r.text
        assert alerts.test({"id": "u-admin", "alert_email": "owner@example.com", "_plan": "basic"}, admin=True)[1]["email"].startswith("Brevo refused")
    finally:
        w["close"]()


# ---------- R23-001: no tracking on any email, and no mail-service unsubscribe on the always-sent ones ----------
def test_r23_001_every_kind_goes_untracked_and_always_sent_ones_name_our_manage_page(no_email, monkeypatch):
    from app import email_kit as kit, email_previews as P, lifecycle
    monkeypatch.setattr(settings, "BREVO_API_KEY", "xkeysib-test")
    monkeypatch.setattr(settings, "PUBLIC_SITE_URL", "https://stratlab.studio")
    monkeypatch.setattr(db, "get_setting", lambda k: None)
    calls = _capture(monkeypatch)
    manage = "<https://stratlab.studio/settings#newsletters>"
    subject, html, text = P.test_email()
    alerts.send_email("a@b.c", subject, text, html=html)                                   # test email
    subject, html, text = P.confirm_email("a@b.c", "https://stratlab.studio/email/confirm?t=x")
    alerts.send_email("a@b.c", subject, text, html=html)                                   # confirm your email
    for kind in ("receipt", "plan_ended"):                                                  # receipts and plan changes
        subject, html, text = lifecycle.build(kind, {"id": "u-1", "email": "a@b.c"}, lifecycle.sample(kind))
        html, text, h = kit.finish(html, text, "u-1", None)
        alerts.send_email("a@b.c", subject, text, html=html, headers=h)
    alerts.send_message("owner@example.com", "2 checks failing", "- Prices", "/admin", "Admin alert", alerts.ADMIN_WHY)   # admin note, no account
    for _, kw in calls:
        h = kw["json"]["headers"]
        assert h["List-Unsubscribe"] == manage and "List-Unsubscribe-Post" not in h, h
        assert h["X-Mailin-Track"] == h["X-Mailin-Track-Clicks"] == h["X-Mailin-Track-Opens"] == "0"
    assert len(calls) == 5
    calls.clear()
    html, text, h = kit.finish("<p>{unsubscribe_url}</p>", "{unsubscribe_url}", "u-1", "market_in")      # a newsletter keeps its own
    alerts.send_email("a@b.c", "Market Brief India", text, html=html, headers=h)
    h = calls[0][1]["json"]["headers"]
    assert h["List-Unsubscribe"].startswith("<https://stratlab.studio/unsubscribe?t=") and h["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert h["X-Mailin-Track-Clicks"] == "0" and h["X-Mailin-Track-Opens"] == "0"


# ---------- Release 242: the second email service, only when the first certainly didn't send ----------
class Services:
    """Both email services' answers: a status, or an error raised instead."""

    def __init__(self, brevo, resend=200):
        self.answer, self.asked = {"brevo": brevo, "resend": resend}, []

    def post(self, url, **kw):
        who = "brevo" if "brevo" in url else "resend"
        self.asked.append(who)
        a = self.answer[who]
        if isinstance(a, Exception):
            raise a
        return httpx.Response(a, json={"message": f"{who} says no"} if a >= 400 else {"id": "1"})


@pytest.fixture
def two(no_email, monkeypatch):
    from app import source_health
    monkeypatch.setattr(settings, "BREVO_API_KEY", "br_x")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "re_x")
    source_health.reset()

    def set_up(brevo, resend=200):
        s = Services(brevo, resend)
        monkeypatch.setattr(httpx, "post", s.post)
        return s
    yield set_up
    source_health.reset()


def _mail_row():
    from app import source_health
    return next(r for r in source_health.rows() if r["key"] == "mail")


@pytest.mark.parametrize("answer", [401, 402, 429, httpx.ConnectError("refused"), httpx.ConnectTimeout("no route")])
def test_resend_sends_what_brevo_certainly_did_not_and_admin_says_so(two, answer):
    s = two(answer)
    alerts.send_email("a@b.c", "s", "b")
    assert s.asked == ["brevo", "resend"]
    r = _mail_row()
    assert r["state"] == "warn" and r["owner"] and "The last email went by Resend" in r["detail"] and "Brevo" in r["detail"]
    from app import source_health
    c, = source_health.mail_checks()
    assert c.problem and c.owner_only and c.action
    s.answer["brevo"] = 201                             # the first works again: its row is good, and says who sends
    alerts.send_email("a@b.c", "s", "b")
    assert s.asked == ["brevo", "resend", "brevo"]
    assert _mail_row()["state"] == "ok" and "Sent by Brevo" in _mail_row()["detail"] and source_health.mail_checks()[0].problem is None


@pytest.mark.parametrize("answer", [500, 502, 504, 408, httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("cut")])
def test_an_email_that_may_have_gone_is_never_sent_again_by_the_other(two, answer):
    s = two(answer)
    with pytest.raises(Exception):
        alerts.send_email("a@b.c", "s", "b")
    assert s.asked == ["brevo"]


def test_both_refusing_says_both_and_no_second_key_asks_nobody_else(two, monkeypatch):
    s = two(401, 403)
    with pytest.raises(RuntimeError, match="Brevo refused.*Resend refused"):
        alerts.send_email("a@b.c", "s", "b")
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    s.asked.clear()
    with pytest.raises(RuntimeError):
        alerts.send_email("a@b.c", "s", "b")
    assert s.asked == ["brevo"]
