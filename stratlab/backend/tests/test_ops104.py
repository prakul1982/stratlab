"""Lane ops104 (owner, 2 Dec: "Admin keeps showing issues"): Admin's checks as rules, not as alarms.

- pypdf's notes about a file it read anyway were warnings Python's last-resort handler wrote to stderr, which Railway lists as errors (the
  only "errors" in production's logs since 1 Dec); they no longer reach stderr, and no Admin count ever sees them;
- the first hour after a restart: a job with nothing on record, a breadth round not come round yet and a new build's feature check wait;
- a weekend, a holiday or a restart is not an outside source failing: its row runs to the last failed read, not to now;
- in December the exchange holidays' live read failing is a Check while the year's list is all the exchange has published."""
from app import main  # noqa: F401, I001  (main first: it loads the modules in the order they need)
import io
import logging
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest

from app import admin_jobs, db, job_status, pdf_proc, source_health as H

IST = timezone(timedelta(hours=5, minutes=30))
NOW = 1_800_000_000.0           # a fixed moment (Jan 2027)


# ---------- pypdf's warnings: not errors ----------
def _pdf_with_noise() -> bytes:
    """A one-page PDF whose font dictionary names /Subtype twice and has a CFF font file (/FontFile3): reading its text makes pypdf note
    both, as production's filings did ("Multiple definitions in dictionary at byte … for key /Subtype", "fontTools is required…")."""
    content = b"BT /F1 12 Tf 72 712 Td (Revenue grew) Tj ET"
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /Subtype /Type1 /BaseFont /Helvetica /FontDescriptor 6 0 R >>",
        b"<< /Type /FontDescriptor /FontName /Helvetica /Flags 32 /FontFile3 7 0 R >>",
        b"<< /Length 4 /Subtype /Type1C >>\nstream\nabcd\nendstream",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref))
    return out.getvalue()


def test_pypdfs_notes_about_a_file_it_read_anyway_never_reach_stderr(capfd, caplog):
    data = _pdf_with_noise()
    assert len(data) < pdf_proc.SUBPROCESS_BYTES                   # read here, in the server's own process, as the small filings are
    capfd.readouterr()
    with caplog.at_level(logging.WARNING):
        pages, count = pdf_proc.page_texts(data, 5)
    assert not [r for r in caplog.records if r.name.startswith("pypdf")]     # no record made, so no handler can print it
    assert count == 1 and "Revenue" in (pages[0] or "")
    assert capfd.readouterr().err == ""                           # Railway lists every stderr line as an error


def test_pypdfs_warning_messages_are_below_its_loggers_level(capfd, caplog):
    from pypdf._utils import logger_error, logger_warning
    capfd.readouterr()
    logger_warning("fontTools is required to fully parse the encoding of a CFF Type1 font in font dictionary %(ft)s, but is not installed.",
                   source="pypdf._cmap", ft="/F1")
    logger_warning("Multiple definitions in dictionary at byte %(position)s for key %(key)s", source="pypdf.generic._data_structures",
                   position="0x1a2", key="/Subtype")
    assert capfd.readouterr().err == ""
    assert not logging.getLogger("pypdf._cmap").isEnabledFor(logging.WARNING)
    assert logging.getLogger("pypdf._cmap").isEnabledFor(logging.ERROR)       # pypdf's real errors still show
    with caplog.at_level(logging.WARNING):
        logger_warning("Multiple definitions in dictionary at byte %(position)s for key %(key)s", source="pypdf.generic._data_structures",
                       position="0x1a2", key="/Subtype")
        logger_error("a real pypdf error", source="pypdf._reader")
    assert [r.getMessage() for r in caplog.records if r.name.startswith("pypdf")] == ["a real pypdf error"]


def test_no_admin_count_sees_pypdfs_notes(monkeypatch):
    """Admin's server errors are the requests that crashed, nothing a library logs: reading a noisy PDF adds none."""
    monkeypatch.setattr(main, "RECENT_ERRORS", [])
    pdf_proc.page_texts(_pdf_with_noise(), 5)
    assert main.error_counts() == {"errors_since_restart": 0, "errors_before_restart": 0}
    assert main.fresh_errors(main.RECENT_ERRORS) == ([], 0)


# ---------- the first hour after a restart ----------
def test_a_job_with_nothing_on_record_waits_out_the_first_hour_after_a_restart(monkeypatch):
    monkeypatch.setattr(job_status, "STARTED", NOW)
    with monkeypatch.context() as m:
        m.setattr(job_status.time, "time", lambda: NOW + 20 * 60)
        fresh = admin_jobs._row("ter", "Fund costs (TER)", "Every 12 hours when someone opens the page", None)
        failed = admin_jobs._row("ter", "Fund costs (TER)", "Every 12 hours", None, error="Couldn't reach the fund house.")
    assert fresh["state"] == "ok" and fresh["error"] is None
    assert failed["state"] == "bad"                                # a run that failed is said at once, restart or not
    with monkeypatch.context() as m:
        m.setattr(job_status.time, "time", lambda: NOW + 61 * 60)
        later = admin_jobs._row("ter", "Fund costs (TER)", "Every 12 hours when someone opens the page", None)
    assert later["state"] == "warn"                                # still nothing an hour on: a Check, as before


def test_settling_is_only_the_hour_after_this_servers_start(monkeypatch):
    monkeypatch.setattr(job_status, "STARTED", NOW)
    assert job_status.settling(NOW) and job_status.settling(NOW + 3599)
    assert not job_status.settling(NOW + 3600) and not job_status.settling(NOW - 5)


def test_a_breadth_round_not_come_round_in_the_first_hour_is_not_late(monkeypatch):
    ist = lambda hhmm: datetime.fromisoformat(f"2026-10-01T{hhmm}:00+05:30")     # noqa: E731  (a Thursday, India open)
    st = {"IN": {"at": "2026-10-01T03:45:30+00:00", "day": "2026-10-01", "time": "09:15", "slot": "09:15", "quoted": 2344,
                 "stocks": 2563, "seconds": 9.4, "error": None}}
    monkeypatch.setattr(job_status, "STARTED", ist("09:30").timestamp())        # restarted after the 09:15 round
    assert admin_jobs.breadth_live_row(st, {}, ist("09:41"))["state"] == "ok"
    late = admin_jobs.breadth_live_row(st, {}, ist("10:35"))
    assert late["state"] == "warn" and "Late" in late["error"]                # an hour on, a missing round is late again


def test_a_new_builds_feature_check_waits_out_the_first_hour():
    assert main.PLATFORM_BUILD_AFTER >= timedelta(seconds=job_status.RESTART_GRACE)


# ---------- outside sources: a weekend or a restart is not a failure ----------
@pytest.fixture
def table(monkeypatch):
    store: dict = {}
    monkeypatch.setattr(db, "set_setting", lambda k, v: store.__setitem__(k, v))
    monkeypatch.setattr(db, "get_setting", lambda k: store.get(k))
    H.reset()
    yield store
    H.reset()


def _row(key: str, now: float) -> dict:
    return next(r for r in H.rows(now) if r["key"] == key)


def test_a_source_nobody_asks_over_the_weekend_is_not_down_by_monday(table):
    """Two refusals on a Friday evening, then no job reads the exchange's files until Monday: the row says what the reads showed."""
    H.record("nse-archive", True, now=NOW - 3600)
    H.record("nse-archive", False, "every archive host refused this server (403)", now=NOW)
    H.record("nse-archive", False, "every archive host refused this server (403)", now=NOW + 60)
    for later in (NOW + 3600, NOW + 26 * 3600, NOW + 60 * 3600):
        r = _row("nse-archive", later)
        assert r["state"] == "ok" and r["word"] == "Retrying", (later, r)


def test_a_source_that_kept_failing_is_still_a_check_then_down(table):
    """The rule still holds where the reads show it: failing for half an hour is a Check, failing for a day a Problem."""
    for i in range(0, 25 * 60 + 1, 30):                           # asked every half hour for 25 hours, refused each time
        H.record("nse-archive", False, "every archive host refused this server (403)", now=NOW + i * 60)
        if i == 60:
            assert _row("nse-archive", NOW + 61 * 60)["word"] == "Not answering"
    r = _row("nse-archive", NOW + 25 * 3600 + 30)
    assert r["state"] == "bad" and r["word"] == "Down" and "25 h" in r["detail"] and not r["owner"]


def test_a_failure_kept_from_before_a_restart_does_not_grow_into_down(table):
    H.record("sec", False, "The SEC didn't answer (ReadTimeout)", now=NOW)
    H.record("sec", False, "The SEC didn't answer (ReadTimeout)", now=NOW + 10)
    H._st.clear()
    H._loaded["done"] = False                                     # a new server, which hasn't asked the SEC yet
    r = _row("sec", NOW + 30 * 3600)
    assert r["before_restart"] and r["state"] == "ok" and r["word"] == "Retrying"


# ---------- the exchange holidays in December ----------
def test_the_holidays_read_failing_in_december_is_a_check_while_the_years_list_is_all_there_is(monkeypatch):
    err = {"at": None, "error": "Couldn't reach the exchange.", "count": 0}
    monkeypatch.setattr(main, "calendar_status", lambda: {"days_left": 29, "state": "ok", "auto": err})       # 2 Dec: to 31 Dec on file
    row = next(r for r in admin_jobs.rows() if r["id"] == "holidays")
    assert row["state"] == "warn" and row["note"] == "Holidays on file for 29 more days · live feed down" and row["error"]
    # past the day next year's list is due (data.calendar.NEXT_YEAR_DUE) the calendar says warn: a real shortage stays a Problem
    monkeypatch.setattr(main, "calendar_status", lambda: {"days_left": 10, "state": "warn", "auto": err})
    assert next(r for r in admin_jobs.rows() if r["id"] == "holidays")["state"] == "bad"


# ---------- memory: the backtest workers ----------
def test_idle_backtest_workers_are_shut_and_busy_ones_never(monkeypatch):
    from app import compute

    class Pool:
        shut = 0

        def shutdown(self, wait=True, cancel_futures=False):
            Pool.shut += 1
    monkeypatch.setattr(compute, "_pool", Pool())
    monkeypatch.setattr(compute, "_last_use", [1000.0])
    monkeypatch.setattr(compute, "_busy", [0])
    assert compute.release_idle(1000.0 + compute.IDLE_AFTER - 1) is False and Pool.shut == 0      # used a moment ago
    compute._busy[0] = 1
    assert compute.release_idle(1000.0 + compute.IDLE_AFTER + 1) is False and Pool.shut == 0      # a backtest is running
    compute._busy[0] = 0
    assert compute.release_idle(1000.0 + compute.IDLE_AFTER + 1) is True and Pool.shut == 1
    assert compute._pool is None                                   # the next backtest starts a worker again
    assert compute.release_idle(1e9) is False


def test_a_worker_is_replaced_after_its_share_of_backtests_and_the_janitor_shuts_idle_ones(monkeypatch):
    from app import compute, memguard
    got = {}
    monkeypatch.setenv("BACKTEST_PROCESSES", "2")
    monkeypatch.setattr(compute, "_pool", None)
    monkeypatch.setattr(compute, "ProcessPoolExecutor", lambda **kw: got.update(kw) or "pool")
    assert compute._get() == "pool" and got["max_tasks_per_child"] == compute.TASKS_PER_WORKER and got["max_workers"] == 2
    monkeypatch.setattr(compute, "_pool", None)
    calls = []
    monkeypatch.setattr(compute, "release_idle", lambda: calls.append(1))
    monkeypatch.setattr(memguard, "release_memory", lambda **k: {})
    monkeypatch.setattr(memguard, "over_soft", lambda: {})
    rounds = iter(range(2))

    def sleep(_):
        if next(rounds, None) is None:
            raise SystemExit
    with pytest.raises(SystemExit):
        memguard.janitor(sleep=sleep)
    assert calls == [1, 1]


def test_a_worker_gives_the_same_backtest_and_hands_its_memory_back(monkeypatch):
    from app import compute, memguard, research
    from app.models import Strategy
    from tests.stress_requests import EMA
    from tests.test_compute import data
    trims = []
    monkeypatch.setattr(memguard, "malloc_trim", lambda: trims.append(1) or True)
    s = Strategy(**EMA)
    assert compute._work(s.model_dump(), data())["trades"] == research.run(s, data())["trades"] and trims == [1]


# ---------- memory: the stored pages' 6-hourly read ----------
def test_the_mirrors_read_keeps_the_strings_of_unchanged_rows_and_takes_the_memory_turn(monkeypatch):
    import json
    from app import memguard
    from tests.fake_db import FakeSupabase
    fake = FakeSupabase()
    monkeypatch.setattr(db, "_client", fake)
    fake.tables.setdefault("app_settings", [])
    fake.tables["app_settings"] += [{"key": f"stocks:page:IN:S{i}", "value": json.dumps({"i": i})} for i in range(5)]
    orig = db._pages_from_db

    def parsed(prefix, page):          # as PostgREST answers: new strings on every read (mem253: taken over by kept_texts.Texts.take, a page of rows at a time)
        for rows in orig(prefix, page):
            yield [(k, json.loads(json.dumps(v))) for k, v in rows]
    monkeypatch.setattr(db, "_pages_from_db", parsed)
    db.forget_mirror()
    first = dict(db._mirror_rows("stocks:"))
    fake.tables["app_settings"][2]["value"] = json.dumps({"i": "changed"})
    turns = []
    real_heavy = memguard.heavy
    me = threading.get_ident()

    # (changed on purpose, int198: rm199's jobs can take a memory turn on another thread while this runs in the full suite, e.g.
    # "corp-actions-universe"; only this thread's turns are the reload's own, and exactly one is still required)
    def heavy(name, force_release=False):
        if threading.get_ident() == me:
            turns.append((name, force_release))
        return real_heavy(name, force_release)
    monkeypatch.setattr(memguard, "heavy", heavy)
    db._reload("stocks:", time.monotonic())
    again = db._mirror_rows("stocks:")
    assert turns == [("settings mirror: stocks:", True)]
    assert all(again[k] is first[k] for k in first if not k.endswith("S2"))      # the same objects: nothing moved
    assert again["stocks:page:IN:S2"] == json.dumps({"i": "changed"})
    db.forget_mirror()


def test_admin_memory_names_the_backtest_workers_memory(monkeypatch):
    from app import compute, memguard
    monkeypatch.setattr(compute, "workers_mb", lambda: [128.4, 130.1])
    assert memguard.status()["workers_mb"] == [128.4, 130.1]
    monkeypatch.undo()
    assert compute.workers_mb() == [] or all(v > 0 for v in compute.workers_mb())
