"""cdeck3a follow-up (company plan 3.7 "Credit ratings": rules, then a cheap AI read with a quote check): a rating filing whose stored
summary names no action has its letter read once by the AI, and the reply is kept only when its quote stands in the letter word for
word, the fixed rules read the same action from that quote, and every other field stands in the letter. At most AI_PER_DAY a day across
the app, counted as the company's deck reads; only from the idle turn or a click; a failed read stays "not_read" with its link."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.company_engine.figures import filings_upkeep as FU
from app.company_engine.figures import ratings as RT
from app.company_engine.model import build as MB
from tests import fake_ratings as FR
from tests.company_engine import cdeck3a_fixtures as F3

NOW = datetime(2026, 12, 16, 6, 0, tzinfo=timezone.utc)
LETTER = FR.LETTERS["https://nsearchives.nseindia.com/corporate/r4.pdf"]
R4 = "https://nsearchives.nseindia.com/corporate/r4.pdf"


def test_a_reply_is_kept_only_when_its_quote_and_fields_stand_in_the_letter():
    got, why = RT.check_reply(FR.reply(), LETTER)
    assert why == "" and got["action"] == "downgrade" and got["quote"] in LETTER
    assert (got["agency"], got["rating"], got["previous"], got["instrument"]) == ("India Ratings and Research", "IND D", "IND BB",
                                                                                  "long-term bank facilities")
    assert got["term"] == "long"
    dropped, _ = RT.check_reply(FR.reply(agency="CRISIL", rating="IND AAA"), LETTER)          # not in the letter: never kept as given
    assert dropped["agency"] == "India Ratings" and dropped["rating"] == "IND D"              # the rules' own reading of the quote


@pytest.mark.parametrize("reply,why", [
    (FR.reply(quote="India Ratings downgraded the company to IND D."), "the quote is not in the letter word for word"),
    (FR.reply(action="upgrade"), "the quote does not state that action"),
    (FR.reply(action="downgrade", quote="The rating action follows delays in debt servicing."), "the quote does not state that action"),
    ('{"action": null}', "the letter states no rating action"),
    ("I think it was a downgrade.", "the reply was not a JSON object"),
    (FR.reply(action="improved"), "not an action: improved"),
])
def test_a_reply_that_fails_a_check_is_not_read_never_guessed(reply, why):
    assert RT.check_reply(reply, LETTER) == (None, why)


def _store():
    box = {}
    return box, (lambda r, s: box.get(s)), (lambda r, s, v: box.__setitem__(s, v) or True)


def _caps(n=RT.AI_PER_DAY):
    used = {}

    def take(day, cap):
        if used.get(day, 0) >= min(cap, n):
            return False
        used[day] = used.get(day, 0) + 1
        return True
    return used, take


def test_a_letter_is_read_once_within_both_budgets_and_reaches_the_model():
    inp = F3.sunlit()
    box, get, put = _store()
    used, take = _caps()
    asked, spent = [], []

    def ask(system, text):
        asked.append(text)
        return FR.reply()
    docs = FR.Letters()
    got = RT.read_letters("IN", "SUNLIT", limit=5, docs=docs, ask=ask, now=NOW, piece=inp["kept"]["filings"], get=get, put=put,
                          day_take=take, spend=lambda r, s: spent.append(s) or True)
    assert got["read"] == 2 and got["ok"] == 1 and got["left"] == 0       # r4's letter read; the other's link is dead
    assert spent == ["SUNLIT", "SUNLIT"] and len(asked) == 1 and "Letter:" in asked[0]
    reads = box["SUNLIT"]["reads"]
    assert reads[R4]["state"] == "ok" and reads[R4]["reader"] == RT.AI_READER
    dead = next(v for k, v in reads.items() if k != R4)
    assert dead["state"] == "not_read" and dead["why"].startswith("not read: ValueError")
    again = RT.read_letters("IN", "SUNLIT", limit=5, docs=docs, ask=ask, now=NOW, piece=inp["kept"]["filings"], get=get, put=put,
                            day_take=take, spend=lambda r, s: True)
    assert again["read"] == 0 and len(asked) == 1                           # never read twice; the failed one waits a week
    later = RT.read_letters("IN", "SUNLIT", limit=5, docs=docs, ask=ask, now=NOW + timedelta(days=8), piece=inp["kept"]["filings"],
                            get=get, put=put, day_take=take, spend=lambda r, s: True)
    assert later["read"] == 1 and box["SUNLIT"]["reads"][next(k for k in reads if k != R4)]["tries"] == 2
    assert RT.read_letters("IN", "SUNLIT", limit=5, docs=docs, ask=ask, now=NOW + timedelta(days=20), piece=inp["kept"]["filings"],
                           get=get, put=put, day_take=take, spend=lambda r, s: True)["read"] == 0     # TRIES_MAX reached

    inp["rating_reads"] = box["SUNLIT"]["reads"]
    m = MB.build(inp, "2026-12-16T00:00:00+00:00")
    ai = next(r for r in m.ratings if r.date == "2025-05-20")
    assert (ai.action, ai.agency, ai.rating, ai.previous, ai.source_ref.kind, ai.reader) == (
        "downgrade", "India Ratings and Research", "IND D", "IND BB", "rating_letter_ai", RT.AI_READER)
    assert ai.quote in LETTER
    cov = m.ratings_coverage
    assert (cov.filings, cov.read) == (6, 5) and [x.date for x in cov.not_read] == ["2026-08-01"]
    assert "the letter's read did not state one" in cov.not_read[0].why and cov.not_read[0].url


def test_the_days_cap_across_the_app_and_the_deck_reads_budget_stop_the_reads():
    inp = F3.sunlit()
    box, get, put = _store()
    used, take = _caps(1)
    asked = []
    got = RT.read_letters("IN", "SUNLIT", limit=5, docs=FR.Letters(), ask=lambda s, t: asked.append(t) or FR.reply(), now=NOW,
                          piece=inp["kept"]["filings"], get=get, put=put, day_take=take, spend=lambda r, s: True)
    assert got["read"] == 1 and got["why"] == "the day's rating letter reads are spent" and got["left"] == 1
    box2, get2, put2 = _store()
    got = RT.read_letters("IN", "SUNLIT", limit=5, docs=FR.Letters(), ask=lambda s, t: 1 / 0, now=NOW, piece=inp["kept"]["filings"],
                          get=get2, put=put2, day_take=_caps()[1], spend=lambda r, s: False)
    assert got["read"] == 0 and got["why"] == "the day's company reads are spent" and "SUNLIT" not in box2
    assert RT.read_letters("US", "MSFT", docs=FR.Letters(), ask=lambda s, t: 1 / 0)["read"] == 0
    assert RT.AI_PER_DAY == 5


def test_a_failed_ai_call_is_not_read_and_never_raises():
    inp = F3.sunlit()
    box, get, put = _store()
    got = RT.read_letters("IN", "SUNLIT", limit=1, docs=FR.Letters({"https://x/a3": LETTER}), ask=lambda s, t: 1 / 0, now=NOW,
                          piece=inp["kept"]["filings"],
                          get=get, put=put, day_take=_caps()[1], spend=lambda r, s: True)
    assert got["read"] == 1 and got["ok"] == 0
    assert next(iter(box["SUNLIT"]["reads"].values()))["why"].startswith("not read: ZeroDivisionError")


def test_the_idle_turn_reads_one_letter_a_company_counted_as_its_deck_reads(monkeypatch):
    from app import shareholders
    from app.company_engine.figures import results_xbrl, upkeep

    def down(*a, **k):
        raise RuntimeError("prices are down")
    monkeypatch.setattr(upkeep, "fill_now", down)           # rel247: its closes are read first, and a failure there leaves the rest to be read
    monkeypatch.setattr(shareholders, "mark_deck", lambda sym: True)
    monkeypatch.setattr(shareholders, "deck_backfill", lambda sym, nse: {"read": 0, "left": 0})
    monkeypatch.setattr(results_xbrl, "refresh", lambda region, sym, nse, now=None: {"read": 0, "left": 0})
    seen = {}
    monkeypatch.setattr(RT, "read_letters", lambda region, sym, limit, now, spend: seen.update(limit=limit, spend=spend) or {"read": 1})
    out = FU.fill("IN", "SUNLIT", None, NOW)
    assert out["closes"].startswith("not read") and out["ratings"] == {"read": 1} and seen == {"limit": 1, "spend": RT.deck_spend}
