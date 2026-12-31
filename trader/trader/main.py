"""The trader's loop: once a minute, on weekdays, run each strategy with today's token.

Run: python -m trader.main
"""
import os
import time
import traceback
from datetime import datetime

import urllib3.util.connection
from kiteconnect import KiteConnect

# Zerodha checks orders against the whitelisted static IPv4. On a machine with IPv6 (the owner's Mac), requests would
# otherwise go out over a temporary IPv6 address that changes and is not whitelisted.
urllib3.util.connection.HAS_IPV6 = False

from . import config, relay, risk
from .broker import Broker
from .store import Mirror, Store
from .strategies import AluminiumMini, BankNiftyCredit, CrudeBreakout, CrudeMini, ExpiryZone, Forecast, GoldPetal, LeadMini, NatGasMini, NiftyCredit, NiftyIntraday, SilverMicro, UsdInr, ValueAdjust, ZincMini, correct_result, slot_of
from .kite_token import IST, todays_token


# Where this copy runs. The control row's "runner" ("mac" by default, or "railway") says which one trades; the
# other stands by, so the two never trade at once.
HOST = os.environ.get("TRADER_HOST") or ("railway" if os.environ.get("RAILWAY_ENVIRONMENT") or os.environ.get("RAILWAY_SERVICE_ID") else "mac")
KNOWN_IPS = {x.strip() for x in os.environ.get("TRADER_KNOWN_IPS", "").split(",") if x.strip()}
WHITELISTED_IP = os.environ.get("TRADER_WHITELISTED_IP", "106.219.123.30")


def check_ip(store, ip: str) -> None:
    """Alert (once per new address) when the outbound IP is not the one Zerodha last accepted an order from. The
    home connection's IPv4 is dynamic, so a router restart moves it and every order is refused until it is
    whitelisted again in the Kite developer console."""
    good = store.get("good_ip") or WHITELISTED_IP
    if ip.startswith("unknown") or ip == good or ip in KNOWN_IPS or store.get("ip_alerted") == ip:
        return
    store.put("ip_alerted", ip)
    store.log("ALERT_ip_changed", None, old=good, new=ip,
              note="Zerodha will refuse orders until the new IP is whitelisted in Kite")


def _connect():
    if not config.DATABASE_URL:
        return None
    import psycopg
    # A connection left idle overnight can die silently (wifi, NAT, sleep); without these a query on it waits forever
    # and the loop with it (17 Dec: no sign of life from 23:45 on).
    return psycopg.connect(config.DATABASE_URL, autocommit=False, connect_timeout=15, keepalives=1,
                           keepalives_idle=30, keepalives_interval=10, keepalives_count=3,
                           options="-c statement_timeout=20000")


STALL_SECONDS = 600
_beat = [time.monotonic()]


def _watchdog() -> None:
    """If one pass of the loop takes over STALL_SECONDS, something is hung: exit, and launchd (KeepAlive) restarts."""
    while True:
        time.sleep(30)
        if time.monotonic() - _beat[0] > STALL_SECONDS:
            print('{"kind": "stalled", "note": "loop stuck; exiting for a restart"}', flush=True)
            os._exit(3)


def outbound_ip() -> str:
    """The IPv4 Zerodha sees: the relay's when the calls go through it."""
    import requests
    try:
        r = requests.get("https://api.ipify.org", timeout=10, proxies=relay.state["proxies"] or None)
        r.raise_for_status()
        return r.text.strip()
    except Exception as e:
        return f"unknown ({type(e).__name__})"


def sample_trade(kite, broker, store, nfo, now, commodity: bool = False, tag: str = "") -> None:
    """One-off check of the whole order path: buy 1 lot and sell it straight back, logging how long each step took.
    Options: the nearest-weekly at-the-money Nifty put, 9:20-15:00. commodity=True: 1 lot of Gold Petal (nfo is then
    the MCX list), 9:05-23:00. Runs once on the date in the control row."""
    from datetime import time as dtime
    from .strategies import GoldPetal, NiftyIntraday, _best, _slim
    flag, window = ("sample_mcx_done", (dtime(9, 5), dtime(23, 0))) if commodity else ("sample_done", (dtime(9, 20), dtime(15, 0)))
    done = f"{now.date().isoformat()}@{tag}"         # once a day per machine
    if store.get(flag) == done or not (window[0] <= now.time() <= window[1]):
        return
    store.put(flag, done)
    t0 = time.monotonic()
    if commodity:
        inst = _slim(GoldPetal.pick_contract(nfo, now.date()))
    else:
        spot = float(kite.ltp(["NSE:NIFTY 50"])["NSE:NIFTY 50"]["last_price"])
        exp = NiftyIntraday.pick_expiry(nfo, now.date())
        inst = _slim(NiftyIntraday.atm(nfo, exp, spot, "down"))
    key = f"{inst['exchange']}:{inst['tradingsymbol']}"
    q = kite.quote([key])[key]
    t_quote = time.monotonic() - t0
    ask, lot = _best(q, "sell"), (1 if commodity else int(inst["lot_size"]))     # MCX quantity is in lots
    paid = None
    try:
        t1 = time.monotonic()
        paid = broker.buy(inst, lot, ask, "MIS", "sample")
        t_buy = time.monotonic() - t1
        q = kite.quote([key])[key]
        t2 = time.monotonic()
        got = broker.sell(inst, lot, _best(q, "buy") or float(q["last_price"]), "MIS", "sample")
        t_sell = time.monotonic() - t2
        store.log("sample_trade", "sample", symbol=inst["tradingsymbol"], qty=lot, bought=paid, sold=got,
                  pnl_before_costs=round((got - paid) * lot * (GoldPetal.MULT if commodity else 1), 2), quote_s=round(t_quote, 2), buy_fill_s=round(t_buy, 1),
                  sell_fill_s=round(t_sell, 1), ok=True)
    except Exception as e:
        kind = "ALERT_sample_left_open" if paid is not None else "sample_trade"     # MIS: Zerodha squares off by 15:20
        store.log(kind, "sample", symbol=inst["tradingsymbol"], ok=False, error=f"{type(e).__name__}: {e}")


def ip_test(kite, store) -> None:
    """Whether Zerodha takes orders from this IP, at no cost: buy 1 NIFTYBEES at Rs 1, far outside the price band, so
    it is rejected (or, if it sits open, cancelled at once). A PermissionException means the IP is not whitelisted."""
    try:
        oid = kite.place_order(variety="regular", exchange="NSE", tradingsymbol="NIFTYBEES", transaction_type="BUY",
                               quantity=1, product="CNC", order_type="LIMIT", price=1, validity="DAY", tag="iptest")
        time.sleep(1)
        hist = kite.order_history(oid)[-1]
        if hist.get("status") not in ("REJECTED", "CANCELLED", "COMPLETE"):
            kite.cancel_order(variety="regular", order_id=oid)
        store.log("test_order", None, ok=True, order_id=oid, status=hist.get("status"),
                  message=hist.get("status_message"))
    except Exception as e:
        store.log("test_order", None, ok="not allowed to place orders" not in str(e), error=f"{type(e).__name__}: {e}")
        if "not allowed to place orders" in str(e):
            return
    ip = outbound_ip()                  # Zerodha took the order past its IP check: this address is whitelisted
    if not ip.startswith("unknown"):
        store.put("good_ip", ip)


def main() -> None:
    conn = _connect()
    store = Store(conn, config.MODE, Mirror(config.SUPABASE_URL, config.SUPABASE_SERVICE_KEY))
    my_ip = outbound_ip()
    store.log("started", None, mode=config.MODE, strategies=config.STRATEGIES, outbound_ip=my_ip)
    if any(x != "none" for x in config.STRATEGIES):
        check_ip(store, my_ip)
    try:
        relay.ensure_key(store)
    except Exception as e:
        store.log("error", None, error=f"relay key: {type(e).__name__}")
    kite, token_in_use, inst_day, nfo, mcx, cds = None, None, None, [], [], []
    import threading
    threading.Thread(target=_watchdog, daemon=True).start()
    beat_slot = None
    while True:
        _beat[0] = time.monotonic()
        now = datetime.now(IST).replace(tzinfo=None)
        if beat_slot != slot_of(now, 5) and any(x != "none" for x in config.STRATEGIES):
            beat_slot = slot_of(now, 5)
            store.mirror.state(f"heartbeat_{HOST}", now.strftime("%Y-%m-%d %H:%M"))     # Supabase only: shows the loop is alive
        try:
            if now.weekday() < 5 and now.hour >= 9:
                token = todays_token(conn, config.KITE_ACCESS_TOKEN, (config.SUPABASE_URL, config.SUPABASE_SERVICE_KEY))
                if not token:
                    if store.get("waiting_day") != now.date().isoformat():
                        store.put("waiting_day", now.date().isoformat())
                        store.log("no_token", None, note="waiting for StratLab's daily Kite login")
                else:
                    if token != token_in_use:
                        kite = KiteConnect(api_key=config.KITE_API_KEY)
                        kite.set_access_token(token)
                        token_in_use = token
                        test_key = f"{token[-6:]}@{my_ip}@v4"     # once per token and per outbound IP
                        if os.environ.get("TRADER_TEST_ORDER") == "1" and store.get("test_order_done") != test_key:
                            store.put("test_order_done", test_key)
                            ip_test(kite, store)
                    if inst_day != now.date():
                        nfo, mcx, inst_day = kite.instruments("NFO"), kite.instruments("MCX"), now.date()
                        try:
                            cds = kite.instruments("CDS")
                        except Exception as e:
                            cds = []
                            store.log("error", None, error=f"CDS instruments: {e}")
                    broker = Broker(kite, store, config.LIVE)
                    shadow = Broker(kite, store, False)       # simulated fills for strategies on probation
                    active = [s for s in config.STRATEGIES if s != "none"]
                    control = store.mirror.control() if active else {}     # a switched-off copy takes no actions
                    if active and (control.get("runner") or "mac") != HOST:
                        if store.get(f"standby_{HOST}") != now.date().isoformat():
                            store.put(f"standby_{HOST}", now.date().isoformat())
                            store.log("standby", None, host=HOST, runner=control.get("runner") or "mac")
                        active, control = [], {}
                    if not active:
                        time.sleep(config.LOOP_SECONDS)
                        continue
                    if relay.update(kite, store, control):
                        my_ip = outbound_ip()
                        if not relay.bypassed():
                            check_ip(store, my_ip)
                    if active and store.get("ip_slot") != slot_of(now, 30):
                        store.put("ip_slot", slot_of(now, 30))
                        my_ip = outbound_ip()
                        if not relay.bypassed():
                            check_ip(store, my_ip)
                    if active and config.LIVE and now.hour < 23 and store.get("dd_slot") != slot_of(now, 15):
                        store.put("dd_slot", slot_of(now, 15))
                        risk.update_drawdown(kite, store)
                        try:
                            risk.account_snapshot(kite, store)
                            if (store.get("account_now") or {}).get("at") == datetime.now(IST).strftime("%Y-%m-%d %H:%M"):
                                Forecast(kite, broker, store).free_margin()     # only on a reading taken just now
                            risk.outside_orders(kite, store)
                        except Exception as e:
                            store.log("account_failed", None, error=str(e))
                    if active and config.LIVE and control.get("reset_peak") and \
                            store.get("reset_peak_done") != str(control.get("reset_peak")):
                        # owner's own trades or withdrawals moved the account: start the drawdown count from here
                        store.put("reset_peak_done", str(control.get("reset_peak")))
                        store.put("equity_peak", 0)
                        store.put("equity_ok", 0)
                        risk.update_drawdown(kite, store)
                        store.log("peak_reset", None, peak=store.get("equity_peak"), note=str(control.get("reset_peak")))
                    fix = control.get("correct") or {}      # {"strategy", "was", "now"}: a result recorded wrongly
                    if active and fix and store.get("correct_done") != str(fix):
                        store.put("correct_done", str(fix))
                        correct_result(store, fix["strategy"], float(fix["was"]), float(fix["now"]))
                    trim = control.get("trim") or {}        # {"key": "forecast_<id>", "to": lots}: once
                    if active and trim and store.get("trim_done") != str(trim):
                        store.put("trim_done", str(trim))
                        Forecast(kite, broker, store).trim(trim["key"], int(trim["to"]))
                    rerun = control.get("rerun") or {}       # {"date": today, "names": [...]}: decide again today
                    if rerun.get("date") == now.date().isoformat() and store.get("rerun_done") != str(rerun):
                        store.put("rerun_done", str(rerun))
                        for name in rerun.get("names") or []:
                            st = store.get(name) or {}
                            if st.get("last_day") == now.date().isoformat():
                                st["last_day"] = None
                                store.put(name, st)
                        store.log("rerun", None, names=rerun.get("names"))
                    if control.get("ip_test") == now.date().isoformat() and \
                            store.get("ip_test_done") != f"{now.date()}@{my_ip}":
                        store.put("ip_test_done", f"{now.date()}@{my_ip}")
                        ip_test(kite, store)
                    config.SKIP_DAYS |= set(control.get("skip_days") or [])     # event days added from outside
                    if control.get("sample_trade") == now.date().isoformat():
                        sample_trade(kite, broker, store, nfo, now, tag=my_ip)
                    if control.get("sample_commodity") == now.date().isoformat():
                        sample_trade(kite, broker, store, mcx, now, commodity=True, tag=my_ip)
                    if control.get("pause"):
                        if store.get("paused_day") != now.date().isoformat():
                            store.put("paused_day", now.date().isoformat())
                            store.log("paused", None, note="control row says pause: no strategy runs")
                        time.sleep(config.LOOP_SECONDS)
                        continue
                    for cls, insts in ((NiftyCredit, nfo), (BankNiftyCredit, nfo), (NiftyIntraday, nfo), (ExpiryZone, nfo), (ValueAdjust, nfo), (GoldPetal, mcx), (SilverMicro, mcx),
                                       (CrudeMini, mcx), (UsdInr, cds), (Forecast, mcx), (CrudeBreakout, mcx),
                                       (NatGasMini, mcx), (ZincMini, mcx), (AluminiumMini, mcx), (LeadMini, mcx)):
                        if cls.name in config.STRATEGIES:
                            try:     # one strategy's failure doesn't stop the others
                                cls(kite, shadow if cls.name in config.SHADOW else broker, store).step(now, insts)
                            except Exception as e:
                                store.log("error", cls.name, error=str(e), trace=traceback.format_exc()[-1500:])
                                if conn is not None:
                                    try:
                                        conn.rollback()
                                    except Exception:
                                        pass
        except Exception as e:
            store.log("error", None, error=str(e), trace=traceback.format_exc()[-1500:])
            if conn is not None:
                try:
                    conn.rollback()
                except Exception:
                    try:
                        conn = _connect()
                        store.conn = conn
                    except Exception as e2:
                        print(f"reconnect failed: {e2}", flush=True)
        time.sleep(config.LOOP_SECONDS)


if __name__ == "__main__":
    main()
