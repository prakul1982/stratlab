"""Orders. Paper mode fills at the limit price and only logs; live mode sends LIMIT orders to Zerodha and waits for
the fill. Every order is a LIMIT order (Zerodha refuses market orders for many F&O contracts through the API)."""
import time


class OrderFailed(Exception):
    pass


def tick_round(price: float, tick: float = 0.05) -> float:
    return round(round(price / tick) * tick, 2)


class Broker:
    def __init__(self, kite, store, live: bool):
        self.kite, self.store, self.live = kite, store, live

    def buy(self, inst: dict, qty: int, price: float, product: str, strategy: str) -> float:
        return self._order(inst, "BUY", qty, price, product, strategy)

    def sell(self, inst: dict, qty: int, price: float, product: str, strategy: str) -> float:
        return self._order(inst, "SELL", qty, price, product, strategy)

    def call(self, fn, **kw):
        """An order call. Railway sends traffic out over three static IPs, load-balanced per connection; Zerodha's
        whitelist may hold only some of them. A refusal for the IP places nothing, so: new connection, try again."""
        for i in range(8):
            try:
                return fn(**kw)
            except Exception as e:
                if "not allowed to place orders" not in str(e) or i == 7:
                    raise
                import requests
                self.kite.reqsession = requests.Session()
                self.store.log("ip_retry", None, attempt=i + 1)

    def _order(self, inst: dict, side: str, qty: int, price: float, product: str, strategy: str) -> float:
        price = tick_round(price, inst.get("tick_size") or 0.05)
        info = {"symbol": inst["tradingsymbol"], "exchange": inst["exchange"], "side": side, "qty": qty,
                "price": price, "product": product}
        if not self.live:
            self.store.log("paper_order", strategy, **info)
            return price
        oid = self.call(self.kite.place_order, variety="regular", exchange=inst["exchange"], tradingsymbol=inst["tradingsymbol"],
                                    transaction_type=side, quantity=qty, product=product, order_type="LIMIT",
                                    price=price, validity="DAY", tag="stratlabtrd")
        t0 = time.monotonic()
        self.store.log("order_sent", strategy, order_id=oid, **info)
        key = f"{inst['exchange']}:{inst['tradingsymbol']}"
        tick = inst.get("tick_size") or 0.05
        for i in range(60):     # about 30 s: checked every half second, re-priced to the touch every 5 s
            time.sleep(0.5)
            last = self.kite.order_history(oid)[-1]
            if last["status"] == "COMPLETE":
                mine = list(self.store.get("my_symbols") or [])
                if inst["tradingsymbol"] not in mine:
                    self.store.put("my_symbols", (mine + [inst["tradingsymbol"]])[-200:])
                try:                                    # the IP Zerodha just accepted: the reference for IP alerts
                    from .main import outbound_ip
                    ip = outbound_ip()
                    if not ip.startswith("unknown"):
                        self.store.put("good_ip", ip)
                except Exception:
                    pass
                self.store.log("order_filled", strategy, order_id=oid, avg=last["average_price"],
                               seconds=round(time.monotonic() - t0, 1), **info)
                return float(last["average_price"])
            if last["status"] in ("REJECTED", "CANCELLED"):
                raise OrderFailed(f"{side} {inst['tradingsymbol']} {last['status']}: {last.get('status_message')}")
            if i % 10 == 9 and i < 50:          # not filled: chase the price to the current touch
                try:
                    depth = (self.kite.quote([key])[key].get("depth") or {}).get("sell" if side == "BUY" else "buy") or []
                    touch = float(depth[0]["price"]) if depth and depth[0].get("price") else None
                    if touch and touch != info["price"]:
                        info["price"] = tick_round(touch, tick)
                        self.call(self.kite.modify_order, variety="regular", order_id=oid, price=info["price"])
                        self.store.log("order_repriced", strategy, order_id=oid, **info)
                except Exception as e:
                    self.store.log("reprice_failed", strategy, order_id=oid, error=str(e))
        try:
            self.call(self.kite.cancel_order, variety="regular", order_id=oid)
        except Exception as e:
            self.store.log("cancel_failed", strategy, order_id=oid, error=str(e))
        last = self.kite.order_history(oid)[-1]
        if float(last.get("filled_quantity") or 0) > 0:
            # a part fill is kept as an error for a person to look at; the strategy treats the order as failed
            self.store.log("partial_fill", strategy, order_id=oid, filled=last.get("filled_quantity"), **info)
        raise OrderFailed(f"{side} {inst['tradingsymbol']} not filled in time at {info['price']}")

    def stop_gtt(self, inst: dict, side: str, qty: int, trigger: float, last_price: float, product: str,
                 strategy: str, replace_id=None):
        """A GTT stop that stays with Zerodha (survives restarts and days). side is the exit side."""
        tick = inst.get("tick_size") or 0.05
        trigger = tick_round(trigger, tick)
        limit = tick_round(trigger * (0.995 if side == "SELL" else 1.005), tick)
        info = {"symbol": inst["tradingsymbol"], "side": side, "qty": qty, "trigger": trigger, "limit": limit}
        if not self.live:
            self.store.log("paper_stop", strategy, **info)
            return "paper"
        if replace_id and replace_id != "paper":
            try:
                self.kite.delete_gtt(replace_id)
            except Exception as e:
                self.store.log("gtt_delete_failed", strategy, gtt=replace_id, error=str(e))
        gid = self.call(self.kite.place_gtt, trigger_type="single", tradingsymbol=inst["tradingsymbol"], exchange=inst["exchange"],
                                  trigger_values=[trigger], last_price=last_price,
                                  orders=[{"transaction_type": side, "quantity": qty, "order_type": "LIMIT",
                                           "product": product, "price": limit}])
        gid = gid.get("trigger_id") if isinstance(gid, dict) else gid
        self.store.log("stop_placed", strategy, gtt=gid, **info)
        return gid

    def cancel_gtt(self, gid, strategy: str) -> None:
        if self.live and gid and gid != "paper":
            try:
                self.kite.delete_gtt(gid)
            except Exception as e:
                self.store.log("gtt_delete_failed", strategy, gtt=gid, error=str(e))
