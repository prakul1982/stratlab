"""fill107 (owner, 2 Dec): each Claude key's credit is a grant the Console shows, renewing to $100 a month on its own date; the owner enters
what is left and when it renews, the key that renews first is asked first, and a one-time "Fill the site with AI" run spends what is left
on company reads, theme intros and weekly drafts. Stubs and fake transports only: nothing here reaches the real Anthropic API, and the
keys are made-up strings."""
import json
import time
from datetime import datetime, timezone

import httpx
import pytest

from app import ai_clients as C
from app import ai_fill as F
from app import ai_providers as P
from app import ai_rank as R
from app import ai_spend as S
from app import theme_drafts, theme_intro
from app.ai_catalog import PROVIDERS
from app.ai_reply import AIBusy
from app.config import settings

K1 = "sk-test-first-key-0000000000aaaa"
K2 = "sk-test-second-key-000000000bbbb"
SONNET = "claude-sonnet-5-5"
GOOD = json.dumps({"entry": [{"l": {"t": "price"}, "op": "gt", "r": {"t": "sma", "p": 50}}], "mentioned": []})
USAGE = {"input_tokens": 1000, "output_tokens": 500}           # $0.002 + $0.005 on Sonnet
LOW_CREDIT = (400, {"type": "error", "error": {"type": "invalid_request_error",
                                               "message": "Your credit balance is too low to access the Anthropic API."}})
DAY = 86400


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    R._auth_fails.clear()
    for p in PROVIDERS.values():
        monkeypatch.setattr(settings, p.key_env, "")
        monkeypatch.setattr(settings, p.model_env, "auto")
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", K1)
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY_2", K2)
    monkeypatch.setattr(settings, "AI_PROVIDERS", "auto")
    monkeypatch.setattr(settings, "AI_PROVIDERS_RESEARCH", "auto")
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "ANTHROPIC_MONTHLY_CAP_USD", 99.0)
    monkeypatch.setattr(settings, "ANTHROPIC_SONNET_UNTIL_USD", 75.0)
    monkeypatch.setattr(settings, "ANTHROPIC_2_CREDIT_USD", 100.0)
    monkeypatch.setattr(P, "_sleep", lambda s: None)
    monkeypatch.setattr(F, "BACKOFF", (0, 0, 0))
    F._state.clear()
    F._stop.clear()
    yield
    F._stop.set()
    if F._thread is not None:
        F._thread.join(5)
    F._state.clear()


def claude(sent: list, answers: dict | None = None):
    def handler(req: httpx.Request):
        who = {K1: "k1", K2: "k2"}.get(req.headers.get("x-api-key"), "other")
        sent.append(who)
        if answers and who in answers:
            code, body = answers[who]
            return httpx.Response(code, json=body)
        return httpx.Response(200, json={"content": [{"type": "text", "text": GOOD}], "stop_reason": "end_turn", "usage": USAGE})
    return httpx.MockTransport(handler)


def ask(transport):
    return C.AnthropicHTTP(transport=transport).call(SONNET, "s", "t", 100, True, time.time() + 20, task="research")


# ---------- the Console's credit per key ----------
def test_nothing_entered_keeps_todays_order_the_second_key_first():
    sent = []
    ask(claude(sent))
    assert sent == ["k2"] and S.first_slot() == 2


def test_the_key_that_renews_first_is_asked_first_and_its_spend_comes_off_its_credit():
    now = time.time()
    S.set_credit(1, 72.66, now + 3 * DAY)
    S.set_credit(2, 99.45, now + 23 * DAY)
    assert S.first_slot() == 1
    sent = []
    ask(claude(sent))
    assert sent == ["k1"]
    assert S.credit_left(1) == pytest.approx(72.66 - 0.007, abs=1e-4)
    assert S.credit_left(2) == pytest.approx(99.45)
    keys = {k["slot"]: k for k in S.keys_view()}
    assert keys[1]["state"] == "active" and keys[2]["state"] == "standby"
    assert keys[1]["renews_at"] == pytest.approx(now + 3 * DAY) and keys[1]["console_left_usd"] == 72.66
    assert "sk-test" not in json.dumps(S.view())                      # never a key value


def test_a_used_up_first_key_hands_the_same_request_to_the_second():
    now = time.time()
    S.set_credit(1, 50, now + 2 * DAY)
    S.set_credit(2, 99, now + 20 * DAY)
    sent = []
    out = ask(claude(sent, {"k1": LOW_CREDIT}))
    assert out.text == GOOD and sent == ["k1", "k2"]
    assert S.credit_gone(1) and S.first_slot() == 2                 # skipped until it renews
    sent.clear()
    ask(claude(sent))
    assert sent == ["k2"]


def test_a_key_with_nothing_left_of_its_credit_is_not_asked():
    now = time.time()
    S.set_credit(1, 0.01, now + 2 * DAY)
    S.set_credit(2, 99, now + 20 * DAY)
    sent = []
    ask(claude(sent))
    assert sent == ["k2"]


def test_the_credit_renews_to_100_a_month_on_same_day_and_time():
    now = time.time()
    S.set_credit(1, 10, now - 60)                                   # its renewal has just passed
    S.mark_spent("credit balance too low", key=1)
    S._credit_cache.clear()
    rec = S.credit_info(1)
    assert rec["left_usd"] == 100 and rec["renewed"] is True
    d0, d1 = datetime.fromtimestamp(now - 60, timezone.utc), datetime.fromtimestamp(rec["renews_at"], timezone.utc)
    assert (d1.day, d1.hour, d1.minute) == (min(d0.day, d1.day), d0.hour, d0.minute) and d1 > d0
    assert not S.credit_gone(1)                                      # the API's "used up" is over with the new grant
    assert S.next_month_same_time(datetime(2026, 1, 31, 5, 48, tzinfo=timezone.utc).timestamp()) == \
        datetime(2026, 2, 28, 5, 48, tzinfo=timezone.utc).timestamp()


def test_a_held_back_reserve_stops_a_job_short_of_the_credit():
    S.set_credit(1, 3.5, time.time() + 2 * DAY)
    S.set_credit(2, 2.0, time.time() + 9 * DAY)
    assert S.room_usd(1, 3) == pytest.approx(0.5) and S.room_usd(2, 3) == 0
    with S.holding_back(3.4):
        assert S.reserve(200_000, key=1) is None                     # $0.20 would pass $3.50 - $3.40
    assert S.reserve(200_000, key=1) is not None


def test_only_keeps_a_job_to_one_provider_and_leaves_everyone_else_alone(monkeypatch):
    monkeypatch.setattr(settings, "GROQ_API_KEY", "gsk-test")
    assert {n for n, _ in P.plan("research")} >= {"anthropic", "groq"}
    with P.only("anthropic"):
        assert {n for n, _ in P.plan("research")} == {"anthropic"}
    assert "groq" in {n for n, _ in P.plan("research")}


def test_a_meter_counts_one_jobs_replies_and_the_month_counts_them_too():
    m = {}
    with S.metered(m):
        S.record(SONNET, USAGE, key=2)
    S.record(SONNET, USAGE, key=2)
    assert m == {"micros": 7000, "input": 1000, "output": 500, "requests": 1}
    assert S._current2()["micros"] == 14000


# ---------- the run ----------
def stub_run(monkeypatch, reads=None, read=None):
    written = {"reads": [], "intros": [], "drafts": []}
    monkeypatch.setattr(F, "ranked_companies", lambda n: (reads or [("IN", "TCS"), ("US", "AAPL"), ("IN", "INFY")])[:n])
    monkeypatch.setattr(F, "read_fresh", lambda r, s, entries: s == "INFY")

    def one_read(r, s):
        if read:
            return read(r, s)
        S.record(SONNET, USAGE, key=S.first_slot())                 # what a real read's reply adds to the meters
        written["reads"].append(s)
        return "written"
    monkeypatch.setattr(F, "write_read", one_read)
    monkeypatch.setattr(F, "theme_entries", lambda: [{"region": "IN", "name": "defence", "label": "Defence"}])
    monkeypatch.setattr(F, "write_intro", lambda e: written["intros"].append(e["name"]) or "written")
    monkeypatch.setattr(F, "draft_entries", lambda: [{"region": "US", "name": "semis", "label": "Semiconductors", "slug": "semiconductors"}])
    monkeypatch.setattr(F, "write_draft", lambda e: written["drafts"].append(e["name"]) or "written")
    monkeypatch.setattr(theme_drafts, "exists", lambda slug: False)
    monkeypatch.setattr(F, "_queue", _queue_without_store(F._queue))
    return written


def _queue_without_store(real):
    def q(part):
        if part == "intros":
            return [("intro", e, False) for e in F.theme_entries()]
        if part == "drafts":
            return [("draft", e, False) for e in F.draft_entries()]
        return real(part)
    return q


def run_to_end(**kw):
    F.start(**kw)
    F._thread.join(10)
    return F.view()


def test_the_run_writes_reads_then_intros_then_drafts_skipping_fresh_reads(monkeypatch):
    written = stub_run(monkeypatch)
    v = run_to_end()
    assert v["state"] == "done" and not v["running"]
    assert sorted(written["reads"]) == ["AAPL", "TCS"] and written["intros"] == ["defence"] and written["drafts"] == ["semis"]
    reads = v["parts"]["reads"]
    assert (reads["queued"], reads["done"], reads["written"], reads["skipped"], reads["failed"]) == (3, 3, 2, 1, 0)
    assert reads["usd"] == pytest.approx(0.014) and v["usd"] == pytest.approx(0.014) and reads["requests"] == 2
    assert "estimate" in v["estimate_note"] and "Console" in v["estimate_note"]
    assert json.loads(S._store().get(F.RUN_ROW))["state"] == "done"            # progress kept for after a restart


def test_the_default_cap_is_what_the_keys_have_left_less_3_dollars_each(monkeypatch):
    S.set_credit(1, 72.66, time.time() + 3 * DAY)
    S.set_credit(2, 99.45, time.time() + 23 * DAY)
    assert F.room()["total"] == pytest.approx(72.66 - 3 + 99.45 - 3, abs=0.01)
    stub_run(monkeypatch)
    v = run_to_end(cap_usd=1000)
    assert v["cap_usd"] == pytest.approx(166.11, abs=0.01)                       # never past what the keys have


def test_the_run_stops_at_its_cap(monkeypatch):
    stub_run(monkeypatch, reads=[("IN", f"S{i}") for i in range(20)])
    v = run_to_end(cap_usd=0.02)
    assert v["state"] == "done" and "cap" in v["stop_reason"]
    assert v["parts"]["reads"]["written"] < 20 and v["parts"]["intros"]["written"] == 0


def test_a_billing_error_stops_the_run_cleanly_and_claude_is_paused_for_everyone(monkeypatch):
    def broke(r, s):
        R.record_fail("anthropic", SONNET, C.CallError("credit", "the free credit is used up (400: Your credit balance is too low)",
                                                        wait=6 * 3600, scope="provider"))
        raise AIBusy(detail="No AI model could answer. Claude · claude-sonnet-5-5: the free credit is used up (400: Your credit balance is too low)")
    stub_run(monkeypatch, read=broke)
    v = run_to_end()
    assert v["state"] == "billing" and "credit" in v["stop_reason"] and v["last_error"]["kind"] == "billing"
    assert v["parts"]["intros"]["written"] == 0                       # nothing after it
    assert R.ready("anthropic", SONNET) > 0                           # the app's normal routing skips Claude: the free providers answer


def test_a_rate_limit_is_waited_out_and_the_item_tried_again(monkeypatch):
    tries = []

    def busy_once(r, s):
        tries.append(s)
        if len(tries) == 1:
            raise AIBusy(detail="No AI model could answer. Claude · claude-sonnet-5-5: rate limited (429)")
        return "written"
    stub_run(monkeypatch, reads=[("IN", "TCS")], read=busy_once)
    v = run_to_end()
    assert tries == ["TCS", "TCS"] and v["parts"]["reads"]["written"] == 1 and v["state"] == "done"


def test_stop_and_a_restart_mid_run(monkeypatch):
    import threading
    gate = threading.Event()
    stub_run(monkeypatch, read=lambda r, s: gate.wait(5) and "written")
    F.start()
    assert F.view()["running"]
    with pytest.raises(ValueError):
        F.start()                                                     # one run at a time
    F.stop()
    gate.set()
    F._thread.join(5)
    v = F.view()
    assert v["state"] == "stopped" and v["stop_reason"] == "Stopped by the owner."
    # a restart while running: the kept progress says "interrupted" and Start carries on
    S._store().set(F.RUN_ROW, json.dumps({**F._blank(), "state": "running"}))
    F._state.clear()
    assert F.view()["state"] == "interrupted"


def test_no_claude_key_no_run():
    settings.ANTHROPIC_API_KEY, settings.ANTHROPIC_API_KEY_2 = "", ""
    with pytest.raises(ValueError, match="No Claude key"):
        F.start()


def test_the_auto_run_starts_two_days_before_each_renewal_once(monkeypatch):
    stub_run(monkeypatch)
    now = time.time()
    S.set_credit(1, 40, now + 1.5 * DAY)
    S.set_credit(2, 90, now + 20 * DAY)
    assert F.auto_tick(now) is False                                  # off by default
    F.set_auto(True)
    assert F.auto_tick(now - 2 * DAY) is False                        # too early
    assert F.auto_tick(now) is True
    F._thread.join(10)
    assert F.view()["auto"] is not None and F._state["auto"] is True
    assert F.auto_tick(now + 60) is False                             # once per renewal


# ---------- theme intros ----------
P_THEME = {"sector": "Defence", "summary": "Companies that make equipment for the armed forces.", "core": "Defence production",
           "value_chain": [{"layer": "Shipbuilding", "companies": [{"ticker": "MAZDOCK", "name": "Mazagon Dock", "verified": True}]},
                           {"layer": "Electronics", "companies": [{"ticker": "BEL", "name": "Bharat Electronics", "verified": True}]}]}
GOOD_INTRO = ("Defence covers listed companies that make equipment for the armed forces. Its chain runs from shipbuilding to "
              "electronics, with Mazagon Dock and Bharat Electronics among them.")


def test_an_intro_is_checked_against_the_stored_facts():
    snap = theme_intro.snapshot("IN", "defence", P_THEME)
    assert theme_intro.problem(GOOD_INTRO, snap) is None
    assert "advice" in theme_intro.problem(GOOD_INTRO + " Investors should buy the leaders.", snap)
    assert "figure" in theme_intro.problem("Defence covers 47 listed companies that make equipment. Its chain runs from ships to radars.", snap)
    assert "sentences" in theme_intro.problem("Defence covers listed companies that make equipment for the armed forces and more", snap)


def test_an_intro_is_kept_shown_and_dropped_once_the_map_changes(monkeypatch):
    monkeypatch.setattr(P, "complete", lambda *a, **k: json.dumps({"intro": GOOD_INTRO}))
    kept: dict = {}
    from app import computed
    monkeypatch.setattr(computed, "put", lambda kind, key, value, **kw: kept.__setitem__(tuple(key), value) or {"hk": "x"})
    monkeypatch.setattr(computed, "get", lambda kind, key, count=True: {"value": kept[tuple(key)]} if tuple(key) in kept else None)
    theme_intro.clear_memory()
    assert theme_intro.write("IN", "defence", P_THEME)["result"] == "written"
    assert theme_intro.current("IN", "defence", P_THEME) == GOOD_INTRO
    assert theme_intro.write("IN", "defence", P_THEME)["result"] == "same"
    changed = {**P_THEME, "value_chain": P_THEME["value_chain"][:1]}
    assert theme_intro.current("IN", "defence", changed) is None       # back to today's text
    assert theme_intro.due("IN", "defence", changed)


def test_an_intro_that_fails_its_checks_is_not_kept(monkeypatch):
    monkeypatch.setattr(P, "complete", lambda *a, **k: json.dumps({"intro": "Defence has 300 companies and a bullish outlook. Buy now."}))
    from app import computed
    monkeypatch.setattr(computed, "put", lambda *a, **k: pytest.fail("kept a failed intro"))
    monkeypatch.setattr(computed, "get", lambda *a, **k: None)
    theme_intro.clear_memory()
    assert theme_intro.write("IN", "defence", P_THEME)["result"] == "failed"


# ---------- weekly drafts ----------
def test_a_draft_is_stored_hidden_and_noindex_with_only_stored_figures(monkeypatch):
    from app import blog, public_themes
    view = {"label": "Semiconductors", "region": "US", "members": 2, "prices": "2026-12-01", "summary": "Chip makers.",
            "layers": [{"name": "Foundries", "companies": [{"name": "Intel Corp", "cap": "$190.2B", "revenue": "$53.1B", "year": "2025"}]},
                       {"name": "Design", "companies": [{"name": "Nvidia Corp", "cap": "$4.1T", "revenue": "$130.5B", "year": "2025"}]}]}
    monkeypatch.setattr(public_themes, "view", lambda e, p: view)
    answer = {"title": "Semiconductors: foundries and design", "summary": "How the chain runs from design to foundries.",
              "paragraphs": ["The theme runs from chip design to foundries. Nvidia Corp has a market value of $4.1T.",
                             "Intel Corp reported revenue of $53.1B for 2025. Intel Corp has a market value of $190.2B. It will rally 40%.",
                             "Short."]}
    monkeypatch.setattr(P, "complete", lambda *a, **k: json.dumps(answer))
    stored = []
    monkeypatch.setattr(blog, "get", lambda slug: None)
    monkeypatch.setattr(blog, "upsert_research", lambda post, now=None: stored.append(post) or "new")
    entry = {"region": "US", "name": "semiconductor", "label": "Semiconductors", "slug": "semiconductors"}
    got = theme_drafts.write(entry, {"value_chain": []})
    assert got["result"] == "written" and got["slug"].startswith("ai-week-semiconductors-us-")
    post = stored[0]
    assert post["published"] is False and post["indexable"] is False
    text = json.dumps(post["blocks"])
    assert "rally" not in text and "40%" not in text and "$53.1B" in text       # the sentence with a made-up figure left out


def test_reaching_the_kept_back_credit_never_pauses_claude_for_everyone():
    settings.ANTHROPIC_API_KEY_2 = ""
    S.set_credit(1, 3.02, time.time() + 2 * DAY)                    # $0.02 beyond the reserve: less than a request may cost
    sent = []
    with S.holding_back(3.0), pytest.raises(C.CallError) as e:
        ask(claude(sent))
    assert e.value.kind == "tier" and "kept back" in e.value.detail and sent == []
    R.record_fail("anthropic", SONNET, e.value)
    assert R.ready("anthropic", SONNET) == 0                          # people's own requests still reach Claude
    ask(claude(sent))
    assert sent == ["k1"]


@pytest.mark.parametrize("bad", ["Infinity", "-Infinity", "NaN", "1e300"])
def test_a_renewal_day_that_is_no_day_is_refused_and_nothing_is_kept(bad, monkeypatch):
    """rel206 (found by test_stress_fuzz): an infinite renews_at was stored, and Admin's AI page answered 500 from then on."""
    from fastapi.testclient import TestClient
    from app import admin, ai_spend, main
    kept = []
    monkeypatch.setattr(ai_spend, "set_credit", lambda *a, **k: kept.append(a))
    main.app.dependency_overrides[admin.admin_profile] = lambda: {"id": "u-admin", "email": "owner@example.com"}
    try:
        r = TestClient(main.app).post("/admin/ai/credit", content='{"slot": 1, "left_usd": 10, "renews_at": %s}' % bad,
                                      headers={"content-type": "application/json"})
    finally:
        main.app.dependency_overrides.clear()
    assert r.status_code == 422 and kept == []
