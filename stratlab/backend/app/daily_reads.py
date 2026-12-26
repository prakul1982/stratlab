"""One light read a day of the figures that were read only when somebody opened a page (Release 242): the dollar rate for tax, the
Reserve Bank's rates, AMFI's fund table and scheme list, the fund costs and the fund houses' monthly portfolios. Through a quiet week they
stood still, and a rate that stopped arriving was noticed by nobody.

No loop of its own: the fund NAV job (money_mf_nav.keep_fresh), which already comes round every 15 minutes, calls tick(). Once a day, from
START in the morning in India, one source after another, each only when its stored copy is old, by the reader's own rules (its own pause
after a failure, its own lock with a page asking for the same). A source that fails says so on its own row, which the self-fixer tries
again and then mails."""
from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone

from . import db

IST = timezone(timedelta(hours=5, minutes=30))
START = (7, 30)                    # IST: after the evening's files are out, before people are up
MARK = "dailyreads:day"
WAIT = 15 * 60                     # at most this long for one source's read; it carries on by itself after
FX_OLD = 7                         # days: no gap between two of SBI's sheets has passed 6 since August 2021; the tax rate looks back this far

status: dict = {"last_run": None, "read": [], "failed": {}}


def _wait(module, wait: float = WAIT) -> None:
    """Start a module's own background read (it reads only what is old) and wait for it, so one source is read at a time."""
    if not module.start():
        return
    until = time.time() + wait
    while module.status().get("running") and time.time() < until:
        time.sleep(1)


def _liquid() -> None:
    from . import stock_futures, universes
    universes.refresh_liquid(stock_futures.table().get("rows") or [])


def steps() -> list[tuple[str, object]]:
    from . import mf_portfolio, mf_schemes, money_fx, money_mf_ter, rbi_rates, universes
    return [("the dollar rate", lambda: money_fx.ensure("USD")), ("the Reserve Bank's rates", rbi_rates.current),
            ("the S&P 500 list", universes.refresh_sp500), ("the most traded F&O stocks", _liquid),
            ("the fund table and scheme list", lambda: _wait(mf_schemes)), ("the fund costs", lambda: _wait(money_mf_ter)),
            ("the fund houses' portfolios", lambda: _wait(mf_portfolio))]


def run(now: datetime) -> dict:
    read, failed = [], {}
    for name, fn in steps():
        try:
            fn()
            read.append(name)
        except Exception as e:                      # the next one is read all the same
            failed[name] = str(e)[:160] or type(e).__name__
    status.update(last_run=now.astimezone(timezone.utc).isoformat(timespec="seconds"), read=read, failed=failed)
    return dict(status)


def tick(now: datetime | None = None) -> bool:
    """The day's read when it is due. The day is written down first: a source that hangs the read isn't asked again until tomorrow by
    this job (its own row has the self-fixer)."""
    now = now or datetime.now(timezone.utc)
    ist = now.astimezone(IST)
    day = ist.date().isoformat()
    if (ist.hour, ist.minute) < START or db.get_setting(MARK) == day:
        return False
    db.set_setting(MARK, day)
    run(now)
    return True


# ---------- the dollar rate for tax ----------
def dollar_rate(today: date | None = None) -> dict:
    """The stored rate's newest day, and what is wrong with it (Release 242: a page used the last known rate however old, and nothing said so)."""
    from . import money_fx
    today = today or datetime.now(IST).date()
    hist = money_fx.ensure("USD", fetch=False)
    newest = {k: max(hist.get(k) or {}, default=None) for k in ("sbi", "rbi")}
    age = (today - date.fromisoformat(newest["sbi"])).days if newest["sbi"] else None
    error = None
    if age is None:
        error = "No dollar rate for tax is stored." if hist.get("at") or newest["rbi"] else None
    elif age > FX_OLD:
        other = newest["rbi"]
        error = (f"State Bank of India's dollar rate for tax stops at {_day(newest['sbi'])}, {age} days ago; a new one normally comes within {FX_OLD} days. "
                 + (f"Sales and dividends after it use the Reserve Bank's rate, which runs to {_day(other)}." if other and other > newest["sbi"]
                    else "Later sales and dividends have no rate."))
    rate = (hist.get("sbi") or {}).get(newest["sbi"]) if newest["sbi"] else None
    return {"at": hist.get("at"), "newest": newest["sbi"], "rate": rate, "reserve_bank": newest["rbi"], "age": age, "error": error,
            "days": len(hist.get("sbi") or {})}


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"
