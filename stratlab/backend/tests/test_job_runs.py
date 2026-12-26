"""Release 245: when each job ran in the last two weeks."""
import json
from datetime import datetime, timezone

import pytest

from app import job_runs

NOW = datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc).timestamp()          # 11:30 am in India


@pytest.fixture
def store(monkeypatch):
    kept: dict[str, str] = {}
    writes: list[int] = []
    monkeypatch.setattr(job_runs.db, "get_setting", lambda k, *a: kept.get(k))
    monkeypatch.setattr(job_runs.db, "set_setting", lambda k, v: (kept.__setitem__(k, v), writes.append(1)))
    monkeypatch.setattr(job_runs, "_runs", None)
    monkeypatch.setattr(job_runs, "_saved_at", 0.0)
    monkeypatch.setattr(job_runs, "_changed", False)
    return kept, writes


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def row(id="ipo", last=None, state="ok", error=None, schedule="7:40 AM IST"):
    return {"id": id, "last_run": last, "state": state, "error": error, "schedule": schedule}


def test_a_new_run_is_written_once_and_a_trouble_when_it_begins_and_ends(store):
    kept, writes = store
    job_runs.note([row(last=iso(NOW - 600))], NOW)
    job_runs.note([row(last=iso(NOW - 600))], NOW + 600)
    assert [r[1] for r in job_runs.view(NOW)["runs"]["ipo"]] == ["ok"] and len(writes) == 1
    for t in (1200, 1800):
        job_runs.note([row(last=iso(NOW - 600), state="warn", error="The exchange sent a page")], NOW + t)
    assert [(r[1], r[2]) for r in job_runs.view(NOW + 1800)["runs"]["ipo"]] == [("ok", None), ("warn", "The exchange sent a page")]
    job_runs.note([row(last=iso(NOW + 2000))], NOW + 2400)
    assert [r[1] for r in job_runs.view(NOW + 2400)["runs"]["ipo"]] == ["ok", "warn", "ok"]


def test_a_quiet_change_is_written_at_most_every_half_hour_and_a_trouble_at_once(store):
    _kept, writes = store
    job_runs.note([row(last=iso(NOW))], NOW)
    job_runs.note([row(last=iso(NOW + 300))], NOW + 300)
    assert len(writes) == 1
    job_runs.note([row(last=iso(NOW + 300), state="bad", error="down")], NOW + 400)
    assert len(writes) == 2
    job_runs.note([row(last=iso(NOW + 2500))], NOW + 2500)
    assert len(writes) == 3


def test_a_job_that_runs_all_day_is_thinned_and_its_troubles_stay(store):
    kept, _w = store
    for i in range(0, 5 * 86400, 600):
        t = NOW - 5 * 86400 + i
        job_runs.note([row("memory", last=iso(t), state="warn" if i == 86400 else "ok", error="slow" if i == 86400 else None)], t)
    got = job_runs.view(NOW)["runs"]["memory"]
    assert len(got) <= job_runs.MOST and [r[2] for r in got if r[1] == "warn"] == ["slow"]
    day = [r for r in got if datetime.fromisoformat(r[0]).timestamp() > NOW - 86400]
    assert 20 <= len(day) <= 30 and len(got) - len(day) <= 20
    assert len(kept[job_runs.KEY]) < 4000
    job_runs.note([], NOW + 15 * 86400)
    assert job_runs.view(NOW + 15 * 86400)["runs"] == {}


def test_a_job_that_keeps_only_its_day_is_written_once_a_day_and_an_off_job_never(store):
    job_runs.note([row("deal-alerts", last="2026-12-25"), row("social", last=iso(NOW), schedule="Off")], NOW)
    job_runs.note([row("deal-alerts", last="2026-12-25")], NOW + 600)
    job_runs.note([row("deal-alerts", last="2026-12-26")], NOW + 1200)
    got = job_runs.view(NOW + 1200)["runs"]
    assert "social" not in got and [r[0][:10] for r in got["deal-alerts"]] == ["2026-12-25", "2026-12-26"]
    assert got["deal-alerts"][1][0] == iso(NOW + 1200).replace(".000000", "")


def test_a_broken_store_never_breaks_the_jobs_page(monkeypatch, store):
    monkeypatch.setattr(job_runs.db, "get_setting", lambda *a: (_ for _ in ()).throw(RuntimeError("down")))
    job_runs.note([row(last=iso(NOW))], NOW)


def test_the_setting_is_small_json(store):
    kept, _ = store
    job_runs.note([row(str(i), last=iso(NOW)) for i in range(63)], NOW)
    assert isinstance(json.loads(kept[job_runs.KEY]), dict) and len(kept[job_runs.KEY]) < 3000


def test_what_an_invoice_was_for():
    from app import invoices
    say = lambda kind, words: invoices.bought({"kind": kind, "item": {"description": words}})       # noqa: E731
    assert [say("plan", "StratLab Pro plan, yearly subscription"), say("plan", "StratLab Basic plan, monthly subscription"), say("tax_pass", "x"), say("deck_pass", "x"), invoices.bought({})] \
        == ["pro", "basic", "tax_pass", "deck_pass", "other"]
