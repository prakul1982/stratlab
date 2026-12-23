"""depth210: the AI reads a company's own page or deck asks for spend the app's monthly AI credit and stop at its cap (ai_spend), through the app's real
asking code with a fake transport: no test reaches the real Anthropic API. And a bank's CASA in its earlier quarters (SBI, PNB)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from app import ai_rank as AR
from app import ai_spend as S
from app.company_engine import measure_reads as MR
from app.intel import kpi_collect as C
from tests.test_ai_claude_budget import claude, clean, keys, spent  # noqa: F401
from tests.test_kpi_collect import Settings

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=IST)
REPLY = {"figures": [{"key": "casa", "value": "38.6", "unit": "%", "period": "Q2 FY26", "quote": "low cost deposits (CASA) stood at 38.6% of the total"}], "segments": []}
LATEST = "Sl. Parameters Sep'25 Jun'26 Sep'26 QoQ YoY\n7 Domestic CASA Share 37.3% 36.7% 36.6%\nCRAR 17.19% 16.77% 17.74%\n"
TABLE = "Sl. Parameters Mar'25 Dec'25 Mar'26 QoQ YoY\n7 Domestic CASA Share 38.0% 37.1% 37.0%\n"
WORDS = "In Q2 FY26 low cost deposits (CASA) stood at 38.6% of the total\n"
RURAL = "9 RRBs operating in 9 States\nCASA (%) at 51.1% in Q3 FY26\n"


class Feed:
    def __init__(self, docs):
        self.docs, self.asked = docs, 0

    def announcements(self, sym, days):
        self.asked += 1
        return [{"url": u, "at": f"{at}T10:00", "subject": "Investor Presentation", "text": "", "category": "presentation"} for u, (at, _t) in self.docs.items()
                if days > 300 or at > "2026-06"]


class Docs:
    def __init__(self, docs):
        self.docs, self.read = docs, []

    def text(self, url):
        self.read.append(url)
        return self.docs[url][1] + "\n" + "filler words of a presentation " * 80


@pytest.fixture
def bank(monkeypatch):
    docs = {"q2": ("2026-10-16", LATEST), "q4": ("2026-05-05", TABLE), "q3": ("2026-01-19", RURAL), "ago": ("2025-11-04", WORDS)}
    kv, seen = Settings(), []
    monkeypatch.setattr(C, "_db", lambda: kv)
    feed, api = Feed(docs), Docs(docs)
    C.setup(feed=lambda: feed, docs=lambda: api)
    keys(monkeypatch, "anthropic", "mistral")
    real = AR.ask_model

    def ask_model(name, model, system, text, max_tokens, want_json, deadline, transport=None, **k):
        assert name == "anthropic", "a read behind a page never uses the free models"
        return real(name, model, system, text, max_tokens, want_json, deadline, claude(seen, content=[{"type": "text", "text": json.dumps(REPLY)}]), **k)
    monkeypatch.setattr(AR, "ask_model", ask_model)
    monkeypatch.setattr(MR, "_updates_due", lambda sym, now: False)
    monkeypatch.setattr(MR, "_family", lambda r, sym: ("banks", False))
    MR.forget()
    yield type("Bank", (), {"kv": kv, "seen": seen, "api": api, "feed": feed})
    MR.forget()
    C.setup()


def test_a_page_s_reads_are_counted_against_the_month_s_ai_credit(bank):
    assert S.spent_usd() == 0
    got = MR.run("IN", "PNB", NOW)
    assert got["presentation"]["outcome"] == "read" and bank.seen and all("haiku" in b["model"] for b in bank.seen)
    assert S.view()["requests"] == len(bank.seen) and S.spent_usd() > 0
    assert C.used(NOW)["click"] == len(bank.seen)


def test_at_the_cap_nothing_is_asked_and_what_the_tables_state_is_still_read(bank):
    spent(99.0)
    got = MR.run("IN", "PNB", NOW)
    rec = C.stored("PNB")
    assert bank.seen == [] and C.used(NOW)["click"] == 0 and got["presentation"]["outcome"] == "rows"
    assert {m["key"]: m["v"] for m in rec["measures"]}["casa"] == 36.6
    assert [p["end"][:7] for p in rec["series"]["casa"]] == ["2025-03", "2025-09", "2025-12", "2026-03", "2026-06", "2026-09"]
    assert not C.wants_earlier("PNB") or C.ai_left()                    # what needs the AI waits, and is not looked at again meanwhile
    spent(0)
    MR.forget()
    MR.run("IN", "PNB", NOW + timedelta(days=C.LOOKUP_DAYS + 1))         # the month turned: asked when the exchange is next looked up
    assert bank.seen


def test_the_updates_wait_at_the_cap_and_are_not_marked_looked_through(bank, monkeypatch):
    from app import biz_updates as B
    monkeypatch.setattr(B, "_wire", {"feed": lambda: None, "docs": lambda: None, "ai": None})
    monkeypatch.setattr(B, "feed_items", lambda feed, sym: [{"at": "2026-12-01"}])
    monkeypatch.setattr(B, "updates", lambda items: items)
    monkeypatch.setattr(B, "candidates", lambda items: items)
    marked = []
    monkeypatch.setattr(B, "mark_checked", lambda *a: marked.append(a))
    monkeypatch.setattr(B, "read_new", lambda *a, **k: pytest.fail("asked at the cap"))
    spent(99.0)
    assert MR._read_updates("PNB", NOW)["read"] == 0 and marked == []


def test_a_bank_s_casa_is_read_from_its_earlier_presentations_once_tables_first(bank):
    MR.run("IN", "PNB", NOW)
    rec = C.stored("PNB")
    by = {p["end"][:7]: p["v"] for p in rec["series"]["casa"]}
    assert by["2025-03"] == 38.0 and by["2025-12"] == 37.1 and by["2026-09"] == 36.6      # the tables', no AI for them
    assert "q3" not in bank.api.read                                    # its quarter is in a later document's table
    n = len(bank.seen)
    MR.forget()
    assert not C.wants_earlier("PNB", "banks") and C.read_earlier("PNB", "banks", NOW) is None and len(bank.seen) == n
    assert not C.wants_earlier("RELIANCE", "oil_gas")


def test_a_rural_bank_s_share_on_a_later_page_is_never_the_bank_s_own():
    it = next(i for i in C.items_for("banks") if i.key == "casa")
    t = RURAL
    f = {"key": "casa", "value": "51.1", "unit": "%", "period": "Q3 FY26", "quote": "CASA (%) at 51.1% in Q3 FY26"}
    from datetime import date
    assert "rural banks" in C.check_figure(it, f, t, C.compact(t), date(2026, 1, 19))[1]
    assert not C._near({"end": "2025-12-31", "v": 51.1}, [{"end": "2026-03-31", "v": 39.5}]) and C._near({"end": "2025-12-31", "v": 38.9}, [{"end": "2026-03-31", "v": 39.5}])
