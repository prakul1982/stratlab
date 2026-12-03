"""A made-up NIFTY options market in the exchange's own daily F&O file format (the common UDiFF bhavcopy), for any trading
day: for the options backtest's tests and the browser tests' fake world. Nothing here is a real price.

The made-up market: NIFTY drifts from 24,000 by a seeded walk of about 0.8% a day; weekly expiries every Tuesday (the
trading day before when Tuesday is a holiday), the month's last Tuesday the monthly; strikes 50 apart within 8% of the
level; every option priced by Black's formula at 13% volatility with a small smile, its close in whole ticks; lot 75.
On an expiry day the expiring options' settlement column is the underlying's settlement price, as the exchange writes it."""
from __future__ import annotations

import io
import math
import random
import zipfile
from datetime import date, datetime, time, timedelta

from app.options import greeks as G

START = date(2023, 1, 2)
LEVEL = 24000.0
LOT = 75
VOL = 0.13
STEP = 50
BAND = 0.08
HEAD = ("TradDt,BizDt,Sgmt,Src,FinInstrmTp,FinInstrmId,ISIN,TckrSymb,SctySrs,XpryDt,FininstrmActlXpryDt,StrkPric,OptnTp,"
        "FinInstrmNm,OpnPric,HghPric,LwPric,ClsPric,LastPric,PrvsClsgPric,UndrlygPric,SttlmPric,OpnIntrst,ChngInOpnIntrst,"
        "TtlTradgVol,TtlTrfVal,TtlNbOfTxsExctd,SsnId,NewBrdLotQty,Rmks,Rsvd1,Rsvd2,Rsvd3,Rsvd4")


def trading(d: date) -> bool:
    from app.data.calendar import is_trading_day
    return is_trading_day("IN", d)


_levels: dict[date, float] = {START: LEVEL}


def level(d: date) -> float:
    """The made-up NIFTY close on a day: a seeded walk from START (a holiday keeps the day before's)."""
    if d <= START:
        return LEVEL
    if d in _levels:
        return _levels[d]
    x = max(k for k in _levels if k < d)
    v = _levels[x]
    while x < d:
        x += timedelta(days=1)
        if trading(x):
            v = round(v * math.exp(random.Random(f"nifty-eod:{x.isoformat()}").gauss(0.0003, 0.008)), 2)
        _levels[x] = v
    return v


def _tuesday_expiry(d: date) -> date:
    """The week's expiry: its Tuesday, or the trading day before it when that is a holiday."""
    e = d - timedelta(days=d.weekday()) + timedelta(days=1)
    while not trading(e):
        e -= timedelta(days=1)
    return e


def expiries(d: date) -> list[date]:
    """The expiries listed on a day: the next four weeklies and the next two monthlies (each month's last expiry)."""
    out, w = [], d - timedelta(days=d.weekday())
    while len(out) < 9:
        e = _tuesday_expiry(w)
        if e >= d:
            out.append(e)
        w += timedelta(days=7)
    monthly = {}
    for e in out:
        monthly[(e.year, e.month)] = max(monthly.get((e.year, e.month), e), e)
    keep = sorted(set(out[:4]) | set(sorted(monthly.values())[:2]))
    return keep


def _price(f: float, k: float, t: float, opt: str) -> float:
    m = math.log(k / f)
    vol = VOL + 0.35 * m * m - 0.04 * m
    return G.black76(f, k, t, max(0.05, vol), opt, G.RATE)


def day_csv(d: date) -> str:
    """The made-up NIFTY rows of a day's F&O file."""
    s = level(d)
    rows = [HEAD]
    at = datetime.combine(d, time(15, 30), G.IST)
    rng = random.Random(f"nifty-eod-oi:{d.isoformat()}")
    for e in expiries(d):
        ei = e.isoformat()
        t = max(0.0, (datetime.combine(e, time(15, 30), G.IST) - at).total_seconds() / (365 * 86400))
        f = s * math.exp(G.RATE * t)
        lo, hi = int(s * (1 - BAND) // STEP) * STEP, int(s * (1 + BAND) // STEP + 1) * STEP
        for k in range(lo, hi + STEP, STEP):
            for opt in ("CE", "PE"):
                if t <= 0:
                    close = max(0.05, (s - k) if opt == "CE" else (k - s))
                    settle = s
                else:
                    close = _price(f, float(k), t, opt)
                    settle = close
                close = max(0.05, round(round(close / 0.05) * 0.05, 2))
                settle = round(settle, 2) if t <= 0 else close
                oi = LOT * rng.randint(100, 20000)
                vol = rng.randint(0, 5000)
                rows.append(f"{d},{d},FO,NSE,IDO,1,,NIFTY,,{ei},{ei},{k:.2f},{opt},NIFTY{e:%y%b}{k}{opt},{close},{close},{close},"
                            f"{close},{close},{close},{s},{settle},{oi},0,{vol},0.00,0,F1,{LOT},,,,,")
        if e == max(expiries(d)):
            rows.append(f"{d},{d},FO,NSE,IDF,2,,NIFTY,,{ei},{ei},,,NIFTY{e:%y%b}FUT,{f:.2f},{f:.2f},{f:.2f},{f:.2f},{f:.2f},"
                        f"{f:.2f},{s},{f:.2f},1500000,0,100,0.00,0,F1,{LOT},,,,,")
    return "\n".join(rows) + "\n"


def zipped(d: date) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv", day_csv(d))
    return buf.getvalue()


class Files:
    """The exchange's archive as eod.Source reads it: the made-up NIFTY file for every trading day up to `today`."""

    def __init__(self, today: date | None = None):
        self.today = today or date.today()
        self.asked: list[str] = []

    def text(self, url: str) -> str | None:
        import re
        self.asked.append(url)
        m = re.search(r"BhavCopy_NSE_FO_0_0_0_(\d{4})(\d{2})(\d{2})_F_0000\.csv\.zip$", url)
        if not m:
            return None
        d = date(int(m[1]), int(m[2]), int(m[3]))
        if d > self.today or not trading(d) or d < START:
            return None
        return day_csv(d)


def source(today: date | None = None):
    """An eod.Source over the made-up market (no pace between files)."""
    from app.options import eod
    return eod.Source(Files(today), None, pace=0)
