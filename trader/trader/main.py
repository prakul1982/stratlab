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

from . import config
from .broker import Broker
from .store import Store
from .strategies import BankNiftyCredit, CrudeMini, GoldPetal, NiftyCredit, UsdInr
from .kite_token import IST, todays_token


def _connect():
    if not config.DATABASE_URL:
        return None
    import psycopg
    return psycopg.connect(config.DATABASE_URL, autocommit=False)


def outbound_ip() -> str:
    import urllib.request
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=10) as r:
            return r.read().decode().strip()
    except Exception as e:
        return f"unknown ({e})"


def main() -> None:
    conn = _connect()
    store = Store(conn, config.MODE)
    my_ip = outbound_ip()
    store.log("started", None, mode=config.MODE, strategies=config.STRATEGIES, outbound_ip=my_ip)
    kite, token_in_use, inst_day, nfo, mcx, cds = None, None, None, [], [], []
    while True:
        now = datetime.now(IST).replace(tzinfo=None)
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
                            try:     # 1 NIFTYBEES at Rs 1: far outside the price band, it can never fill
                                oid = kite.place_order(variety="regular", exchange="NSE", tradingsymbol="NIFTYBEES",
                                                       transaction_type="BUY", quantity=1, product="CNC",
                                                       order_type="LIMIT", price=1, validity="DAY", tag="iptest")
                                hist = kite.order_history(oid)[-1]
                                store.log("test_order", None, order_id=oid, status=hist.get("status"),
                                          message=hist.get("status_message"))
                            except Exception as e:
                                store.log("test_order", None, error=f"{type(e).__name__}: {e}")
                    if inst_day != now.date():
                        nfo, mcx, inst_day = kite.instruments("NFO"), kite.instruments("MCX"), now.date()
                        try:
                            cds = kite.instruments("CDS")
                        except Exception as e:
                            cds = []
                            store.log("error", None, error=f"CDS instruments: {e}")
                    broker = Broker(kite, store, config.LIVE)
                    for cls, insts in ((NiftyCredit, nfo), (BankNiftyCredit, nfo), (GoldPetal, mcx),
                                       (CrudeMini, mcx), (UsdInr, cds)):
                        if cls.name in config.STRATEGIES:
                            try:     # one strategy's failure doesn't stop the others
                                cls(kite, broker, store).step(now, insts)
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
                    conn = _connect()
                    store.conn = conn
        time.sleep(config.LOOP_SECONDS)


if __name__ == "__main__":
    main()
