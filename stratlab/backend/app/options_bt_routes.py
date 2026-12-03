"""/options/backtest: backtest an option structure on the exchanges' end-of-day prices (Pro), and the sample result Free and
Basic see under the lock. The prices are read on demand (options/eod.py): the first backtest over days nobody has asked for
waits while they are read, and its page shows how far that has got."""
import json
import re
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends

from . import exchange_days as X
from .auth import current_profile
from .models import OptBacktestReq
from .options import backtest as B
from .options import eod
from .plans import FEATURE_PLAN, PLANS, allows
from .responses import err

router = APIRouter(prefix="/options/backtest", tags=["options"])
FEATURE = "options_backtest"
READY_AT = "19:30"                # India time: the day's F&O file is out by then (the stock futures desk's ready_at)
SECONDS_PER_DAY = 3.5             # a day's file: the pace between files and the download (for the page's estimate)
SYMBOL = re.compile(r"^[A-Z0-9&\-]{1,20}$")
SAMPLE = Path(__file__).parent / "options" / "sample_backtest.json"
# the underlying's daily candles a notebook's rules run on, by the broker's index names
CANDLES = {"NIFTY": "IN:NIFTY 50", "BANKNIFTY": "IN:NIFTY BANK", "FINNIFTY": "IN:NIFTY FIN SERVICE", "SENSEX": "IN:SENSEX"}


def _m():
    from . import main
    return main


def latest_day() -> date | None:
    """The newest day whose F&O file should be published by now."""
    return X.expected(X.ist_now(), READY_AT)


def trading_days(a: date, b: date) -> list[str]:
    out, d = [], a
    while d <= b:
        if X.trading(d):
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _check(req: OptBacktestReq) -> tuple[str, date, date]:
    s = req.strategy
    name = s.underlying.strip().upper()
    if not SYMBOL.match(name):
        err(422, "bad_underlying", "Pick an index or a stock with options.")
    if s.exchange == "BFO" and name != "SENSEX":
        err(422, "bad_underlying", "On BSE the backtest covers SENSEX options.")
    if s.exchange == "NFO" and name == "SENSEX":
        err(422, "bad_underlying", "SENSEX options trade on BSE: pick BSE as the exchange.")
    a, b = date.fromisoformat(req.start), date.fromisoformat(req.end)
    first, last = eod.first_day(name), latest_day()
    if a < first:
        err(422, "too_early", f"{name} options backtests start on {first:%-d %b %Y}: "
            + ("BSE's daily F&O file in its current form starts then." if eod.exchange_of(name) == "BFO" else "the earliest day kept."))
    if last and b > last:
        b = last
    if (b - a).days > eod.MAX_DAYS:
        err(422, "too_long", "One backtest covers up to three years. Pick a shorter period.")
    if b <= a:
        err(422, "too_short", "Pick a period that ends after it starts, with at least one published day.")
    return name, a, b


@router.post("")
def run(req: OptBacktestReq, profile=Depends(current_profile)):
    """Run a backtest, or start reading the days it needs: {"status": "done", "result"}, {"status": "fetching", ...} while
    its days are being read (ask again when they are), or {"status": "busy", ...} while another backtest's are."""
    if not allows(profile["_plan"], FEATURE):
        err(402, "upgrade_required", f"Options backtests are on the {PLANS[FEATURE_PLAN[FEATURE]]['name']} plan.")
    name, a, b = _check(req)
    days = trading_days(a, b)
    todo = eod.missing(name, days)
    if todo:
        st = eod.FETCHER.status()
        if st.get("running") and st.get("name") != name:
            return {"status": "busy", "fetch": _progress(st), "message": f"The prices of another backtest ({st.get('name')}) are being read. Yours start when they finish."}
        st = eod.FETCHER.start(name, days)
        if st.get("running"):
            return {"status": "fetching", "fetch": _progress(st), "have": len(days) - len(todo), "need": len(days)}
    loaded = B.load(name, a.isoformat(), b.isoformat(), days)
    if len(loaded) < 2:
        err(422, "no_data", f"No end-of-day prices for {name} options in this period: the exchange's files for these days "
            "couldn't be read, or the underlying had no options then.")
    req = req.model_copy(update={"strategy": req.strategy.model_copy(update={"underlying": name})})
    vix = None
    if req.strategy.vix:
        from . import vix as V
        vix = V.closes()
    signal = None
    if req.entry.mode == "signal":
        try:
            _, bars = _m().sip_closes(CANDLES.get(name, f"IN:{name}"))
        except Exception:
            bars = []
        if not bars:
            err(503, "no_candles", f"{name}'s daily candles couldn't be read for the rules. Try again in a minute.")
        signal = B.signal_days(bars, req.entry.rules, loaded[0].day)
    result = B.run_backtest(req, loaded, vix, signal)
    result["missing_days"] = len(days) - len(loaded)
    eod.touch(name, sorted({d[:7] for d in days}))
    return {"status": "done", "result": result}


def _progress(st: dict) -> dict:
    left = max(0, int(st.get("total") or 0) - int(st.get("done") or 0))
    return {"name": st.get("name"), "done": st.get("done", 0), "total": st.get("total", 0), "running": bool(st.get("running")),
            "eta_s": round(left * SECONDS_PER_DAY), "error": st.get("error")}


@router.get("/status")
def status(profile=Depends(current_profile)):
    """How far the reading of a backtest's days has got, and what is kept."""
    return {"fetch": _progress(eod.FETCHER.status()), "kept": eod.usage(), "first": {n: eod.first_day(n).isoformat() for n in eod.INDICES},
            "latest": (latest_day() or date.today()).isoformat()}


@router.get("/sample")
def sample():
    """One worked result on made-up prices, as the page shows it, for everyone: what a Pro backtest gives (the lock shows it on Free and Basic)."""
    try:
        return json.loads(SAMPLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        err(404, "no_sample", "No sample result is available.")
