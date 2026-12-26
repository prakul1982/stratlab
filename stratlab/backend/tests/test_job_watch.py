"""Release 242: nothing that runs by itself can stop quietly. The code is read for every job started, every pass run inside another job's
loop and every endless loop, and each must have its entry (and so its Admin row and its alarm); a loop that ended, stands still or keeps
failing, and work not done on its days, are problems of the job's own row that the self-fixer tries again and then mails once."""
import ast
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import admin_jobs, autofix, db, job_status, job_watch as J, leader, main
from tests import world as W
from tests.fake_db import headers

APP = Path(main.__file__).parent
UTC = timezone.utc


@pytest.fixture
def w(monkeypatch):
    world = W.build(monkeypatch)
    monkeypatch.setattr(J, "_starts", {})
    monkeypatch.setattr(job_status, "_passes", {})
    monkeypatch.setattr(leader, "beats", {})
    monkeypatch.setattr(job_status, "STARTED", time.time() - 2 * job_status.RESTART_GRACE)
    yield world
    world["close"]()


def row(id):
    return {r["id"]: r for r in admin_jobs.rows()}[id]


# ---------- every job in the code has its entry ----------
def _name(f) -> str:
    return f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")


def started_in_main() -> set[str]:
    tree = ast.parse((APP / "main.py").read_text(encoding="utf-8"))
    return {n.args[0].value for n in ast.walk(tree) if isinstance(n, ast.Call) and _name(n.func) == "_start"
            and n.args and isinstance(n.args[0], ast.Constant)}


def passes_in_main() -> set[str]:
    """`<object>.tick(now)` handed to another job's loop, as the stock alerts are (and Release 240's rule alerts)."""
    tree = ast.parse((APP / "main.py").read_text(encoding="utf-8"))
    out = set()
    for lam in (n for n in ast.walk(tree) if isinstance(n, ast.Lambda)):
        c = lam.body
        if isinstance(c, ast.Call) and _name(c.func) == "tick" and isinstance(c.func, ast.Attribute):
            out.add("tick:" + _name(c.func.value))
    return out


def endless_loops() -> dict[str, int]:
    """Every function with a loop that sleeps or asks who leads and never ends by its own count: "module.Class.function" -> its line."""
    out = {}
    for p in sorted(APP.rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        mod = ".".join(p.relative_to(APP).with_suffix("").parts)

        def visit(node, names):
            for c in ast.iter_child_nodes(node):
                if isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    visit(c, names + [c.name])
                    continue
                if isinstance(c, ast.While):
                    calls = {_name(x.func) for x in ast.walk(c) if isinstance(x, ast.Call)}
                    test = ast.unparse(c.test)
                    if calls & {"sleep", "wait", "leading", "beat"} and (test in ("True", "1") or "runs is None" in test or test.startswith("not self._stop")):
                        out[".".join([mod, *names])] = c.lineno
                visit(c, names)
        visit(tree, [])
    return out


# the loop of each listed job: the function its thread runs (a new loop needs a line here, and so an entry in job_watch.LOOPS or NOT_JOBS)
LOOP_OF = {
    "live.LiveManager._loop": "live-loop", "kite_auto.AutoLogin._loop": "auto_login", "options.recorder.Recorder.start.loop": "recorder",
    "scan.Alerts._loop": "scan_alerts_job", "intel.filings.Alerts._loop": "filing_alerts_job", "money_mf_nav.keep_fresh": "mf-nav",
    "main.holiday_job": "holidays", "main.rates_job": "fx-rates", "main.platform_job": "platform-check", "main.weekly_job": "weekly-summary",
    "connect.jobs.Job._loop": "connect_job", "newsletter.job.Job._loop": "newsletter_job", "results.Job._loop": "results_job",
    "corp_actions.Job._loop": "corp_job", "money_calendar.Job._loop": "money_calendar_job", "lifecycle.Job._loop": "lifecycle_job",
    "money_advance_tax.Job._loop": "advance_tax_job", "invite_rewards.Job._loop": "invite_job", "rules_watch.Job._loop": "rules_watch_job",
    "money_networth.Job._loop": "networth_job", "audit.MarketAudit.loop": "market-audit", "main.stock_list_job": "stock-list",
    "screens.Indexer.loop": "screens-index", "main.stock_price_refresh_job": "stock-prices", "main.rotation_job": "rotation",
    "breadth_live.LiveJob._loop": "breadth_live_job", "closing_auction.Job._loop": "closing_auction_job", "mood_job.Job._loop": "mood_job",
    "biz_updates.Job._loop": "biz_job", "shareholders.Job._loop": "holders_job", "doc_index.Job._loop": "doc_index.job",
    "supply_links.Job._loop": "supply_links.job", "ipo.Job._loop": "ipo.job", "ai_rank.RerankJob.loop": "ai_providers.job",
    "memguard.janitor": "memory-janitor", "intel.theme_recheck.Job._loop": "theme_recheck.job", "social.Job._loop": "social.job", "autofix.loop": "autofix",
}


def test_every_job_started_and_every_pass_in_anothers_loop_has_its_entry():
    known = {x.start for x in J.LOOPS} | set(J.ONCE)
    starts, ticks = started_in_main(), passes_in_main()
    assert len(starts) > 40 and "tick:stock_checker" in ticks          # the reading of the code found them
    missing = sorted((starts | ticks) - known)
    assert not missing, f"Give {missing} an entry in app/job_watch.py LOOPS: its Admin row and its alarm come from it."
    waiting = {x.start for x in J.LOOPS if x.needs and not hasattr(main, x.needs)}
    gone = sorted({x.start for x in J.LOOPS} - starts - ticks - waiting)
    assert not gone, f"{gone} no longer start: take their entries out."
    assert not J.unlisted()


def test_every_endless_loop_in_the_code_is_a_listed_job_or_said_not_to_be_one():
    loops = endless_loops()
    missing = sorted(set(loops) - set(LOOP_OF) - set(J.NOT_JOBS))
    assert not missing, f"{[f'{k} (line {loops[k]})' for k in missing]}: start it with main._start and list it in app/job_watch.py, or say in NOT_JOBS why it is no job."
    assert not sorted((set(LOOP_OF) | set(J.NOT_JOBS)) - set(loops)), "a loop listed here is gone from the code"
    known = {x.start for x in J.LOOPS}
    assert set(LOOP_OF.values()) <= known


def test_every_entry_has_its_row_and_every_row_its_way_to_run_again(w):
    rows = {r["id"]: r for r in admin_jobs.rows()}
    for x in J.LOOPS:
        if not x.needs or hasattr(main, x.needs):
            assert set(x.rows) <= set(rows), x.start
    for id in ("stock-alerts", "scan-alerts", "filing-alerts", "deal-alerts", "screen-notes", "named-holders", "business-updates", "stock-futures",
               "stock-lending", "margin-funding", "fund-nav", "net-worth", "money-reminders", "tax-reminders", "invites"):
        assert rows[id]["run"] == [{"label": "Run now", "path": f"/admin/jobs/run?id={id}"}] and rows[id]["schedule"], id
        assert not (rows[id]["error"] or ""), rows[id]
    ids = [r["id"] for r in admin_jobs.rows()]
    assert len(ids) == len(set(ids))
    assert len({x.rows[0] for x in J.LOOPS}) == len(J.LOOPS)


def test_the_thread_names_in_the_list_are_the_ones_the_code_uses():
    text = "\n".join(p.read_text(encoding="utf-8") for p in APP.rglob("*.py") if p.name != "job_watch.py")
    for x in J.LOOPS:
        assert not x.thread or f'name="{x.thread}"' in text, x.thread


# ---------- a loop that stops ----------
def test_a_loop_whose_thread_ended_is_a_problem_of_its_own_row_and_is_started_again(w, monkeypatch):
    ran, stop = [], threading.Event()

    def start():
        ran.append(1)
        t = threading.Thread(target=(lambda: None) if len(ran) == 1 else (lambda: stop.wait(5)), name="filing-alerts", daemon=True)
        t.start()
        if len(ran) == 1:
            t.join()
    main._start("filing_alerts_job", start)
    r = row("filing-alerts")
    assert r["state"] == "bad" and "its loop ended" in r["error"] and r["run"][0]["label"] == "Start it again"
    c = next(c for c in admin_jobs.job_checks() if c.id == "job:filing-alerts")
    assert c.problem and c.mail
    c.fix()
    assert len(ran) == 2 and J.loop_problem(J.entry("filing_alerts_job")) is None
    assert row("filing-alerts")["state"] != "bad"
    with pytest.raises(RuntimeError):                     # alive now: never a second loop beside it
        J.restart("filing_alerts_job")
    stop.set()


def test_a_loop_that_stands_still_and_one_that_never_started_are_told_apart(w, monkeypatch):
    stop = threading.Event()
    main._start("deals_job", lambda: threading.Thread(target=lambda: stop.wait(5), name="deals", daemon=True).start())
    x = J.entry("deals_job")
    now = time.time()
    assert J.loop_problem(x, now=now) is None
    assert "hasn't come round for 4 hours" in J.loop_problem(x, now=now + 4 * 3600 + 60)
    leader.beats["deals"] = now + 4 * 3600
    assert J.loop_problem(x, now=now + 4 * 3600 + 60) is None
    monkeypatch.setattr(J, "QUIET", 1)
    leader.beats.clear()
    J._starts["deals_job"]["at"] -= 4 * 3600
    c = next(c for c in admin_jobs.job_checks() if c.id == "job:deal-alerts")
    assert c.fix is None and "Restart the server" in c.action            # a thread can't be ended from outside
    stop.set()

    def broken():
        raise RuntimeError("no module named x")
    monkeypatch.setattr(main, "_failed_starts", {})
    main._start("networth_job", broken)
    assert "couldn't start: no module named x" in row("net-worth")["error"]


def test_a_follower_and_a_job_switched_off_are_no_problem(w, monkeypatch):
    main._start("deals_job", lambda: None)                 # started, no thread
    assert J.loop_problem(J.entry("deals_job"))
    monkeypatch.setattr(leader.current, "leading", lambda: False)
    assert J.loop_problem(J.entry("deals_job")) is None
    monkeypatch.undo()
    assert all(x.on for x in J.LOOPS if x.start in ("recorder", "auto_login", "ai_providers.job", "autofix"))


def test_the_beat_is_kept_for_the_listed_loops_only():
    t = [threading.Thread(target=leader.leading, name=n) for n in ("deals", "a-request-thread")]
    [x.start() for x in t]
    [x.join() for x in t]
    assert "deals" in leader.beats and "a-request-thread" not in leader.beats
    assert set(leader.beats) <= leader.WATCHED


# ---------- passes ----------
def test_a_failed_pass_clears_at_the_next_good_one_and_three_in_a_row_are_a_problem(w):
    st = {"last_error": None}

    def bad():
        raise ConnectionError("database busy")
    job_status.one_pass("filing-alerts", bad, st)
    assert st["last_error"] == "database busy" and row("filing-alerts")["state"] != "bad"
    job_status.one_pass("filing-alerts", lambda: 1, st)
    assert st["last_error"] is None and job_status.passes("filing-alerts")["fails"] == 0
    st["last_error"] = "NSE: 2 files not read"             # what the job itself said stays until it says otherwise
    job_status.one_pass("filing-alerts", lambda: 1, st)
    assert st["last_error"] == "NSE: 2 files not read"
    for _ in range(J.FAILS):
        job_status.one_pass("filing-alerts", bad, st)
    r = row("filing-alerts")
    assert r["state"] == "bad" and "last 3 passes failed: database busy" in r["error"]


def test_stock_alerts_failing_inside_the_scan_loop_are_seen(w, monkeypatch):
    from app import scan

    def boom(now):
        raise RuntimeError("quotes down")
    monkeypatch.setattr(main.stock_checker, "tick", boom)
    check = main.scan_alerts_job.checks[0]
    assert scan.check_key(check) == "tick:stock_checker"
    for _ in range(J.FAILS):
        job_status.one_pass(scan.check_key(check), lambda: check(datetime.now(UTC)))
    assert "quotes down" in row("stock-alerts")["error"] and not row("scan-alerts")["error"]


def test_a_pass_already_going_is_not_doubled():
    ran = []

    def outer():
        t = threading.Thread(target=lambda: job_status.one_pass("x-once", lambda: ran.append("second")))
        t.start()
        t.join()
        ran.append("first")
    job_status.one_pass("x-once", outer)
    assert ran == ["first"]


# ---------- work not done ----------
def test_missed_turns_count_only_the_days_the_job_runs():
    fri, mon = date(2026, 11, 13), date(2026, 11, 16)
    assert J.missed("IN", fri, mon) == 0 and J.missed("day", fri, mon) == 2          # a weekend is no missed trading day
    assert J.missed("IN", fri, date(2026, 11, 18)) == 2
    assert J.missed("US", date(2026, 11, 25), date(2026, 11, 27)) == 0                # Thanksgiving
    assert J.missed("week", date(2026, 11, 14), date(2026, 11, 21)) == 0 and J.missed("week", date(2026, 11, 14), date(2026, 11, 23)) == 1
    assert J.missed("month", date(2026, 11, 1), date(2026, 12, 2)) == 0 and J.missed("month", date(2026, 11, 1), date(2026, 12, 3)) == 1


def test_a_job_that_no_longer_does_its_work_is_a_problem_though_its_loop_runs(w):
    now = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    x = J.entry("money_calendar_job")
    assert J.overdue(x, None, now) is None                                 # nothing on record yet: "Not run yet", not late
    db.set_setting("moneycaljob:reminders", "2026-11-19")
    assert J.overdue(x, None, now) is None
    db.set_setting("moneycaljob:reminders", "2026-11-16")
    assert J.overdue(x, None, now) == "Hasn't run since 16 Nov 2026; it should run every day."
    db.set_setting("scanalert-day:US", '{"day": "2026-11-16", "status": "done", "beat": 0, "sent": []}')
    db.set_setting("scanalert-day:IN", '{"day": "2026-11-19", "status": "done", "beat": 0, "sent": []}')
    assert J.overdue(J.entry("scan_alerts_job"), None, now) == "US: hasn't run since 16 Nov 2026; it should run every trading day."
    db.set_setting("weekly-summary-week", "2026-W45")
    assert "every week" in J.overdue(J.entry("weekly-summary"), None, now)
    old = (datetime.now(timezone.utc) - timedelta(days=9)).date().isoformat()
    db.set_setting("moneycaljob:reminders", old)
    assert "Hasn't run since" in row("money-reminders")["error"]


def test_the_problem_goes_through_the_self_fixer_and_one_email(w, monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(days=9)).date().isoformat()
    db.set_setting("moneycaljob:reminders", old)
    ran, sent = [], []
    monkeypatch.setattr(main.money_calendar_job, "tick", lambda now: ran.append(now))

    def run(c):
        n = len(ran)
        c.fix()
        for _ in range(200):                     # the pass runs behind the button
            if len(ran) > n:
                return True, ""
            time.sleep(0.01)
        return False, "no pass"
    t0 = datetime.now(UTC)
    st = autofix._empty()
    only = lambda: [c for c in admin_jobs.job_checks() if c.id == "job:money-reminders"]
    for h in range(0, 30):
        checks = only()
        monkeypatch.setattr(autofix, "_app", main.app)
        autofix.sweep(checks, t0 + timedelta(hours=h), st, send=lambda s, t: sent.append(s) or True, run=run)
    assert len(ran) == autofix.TRIES and len(sent) == 1 and "Money reminders" in sent[0]


# ---------- Run now ----------
def test_run_now_is_for_admins_and_knows_its_jobs(w, monkeypatch):
    c = w["client"]
    ran = []
    monkeypatch.setattr(main.deals_job, "tick", lambda now: ran.append(now))
    assert c.post("/admin/jobs/run?id=deal-alerts", headers=headers("pro-token")).status_code in (401, 403)
    assert c.post("/admin/jobs/run?id=nope", headers=headers("admin-token")).status_code == 404
    assert c.post("/admin/jobs/run?id=deal-alerts", headers=headers("admin-token")).json() == {"started": True, "job": "deal-alerts"}
    for _ in range(100):
        if ran:
            break
        time.sleep(0.02)
    assert len(ran) == 1


def test_a_job_started_without_an_entry_still_shows(w):
    main._start("brand-new-job", lambda: None)
    r = next(r for r in admin_jobs.rows() if r["id"] == "unlisted-brand-new-job")
    assert r["name"] == "brand-new-job"


def test_the_daily_check_looks_after_the_self_fixer():
    from app import platform_check as pc
    now = time.time()
    assert pc.check_self_fixer(True, None, now - 600, now)["state"] == "pass"
    assert pc.check_self_fixer(True, "Stopped: its loop ended.", now, now)["state"] == "fail"
    assert "3 hours" in pc.check_self_fixer(True, None, now - 3 * 3600 - 5, now)["detail"]
    assert pc.check_self_fixer(False, "Stopped", None, now)["state"] == "pass"
