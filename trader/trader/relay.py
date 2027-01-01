"""Sends the Kite calls through the owner's relay server, which has a fixed IP (trader/relay/relay.py).

The control row's "relay" ("host:port") turns it on, "" turns it off. The key is made here once, stays in the
trader's own Postgres (never in the Supabase copy), and only its SHA-256 is logged, for the server's setup.
When the relay can't be reached the calls go out directly: data keeps coming, only new orders are refused."""
import hashlib
import secrets
import socket

KEY = "relay_key"
FAILS_TO_DROP = 3
state = {"addr": None, "up": False, "fails": 0, "proxies": {}}


def ensure_key(store) -> str:
    key = store.get(KEY)
    if not key:
        key = secrets.token_urlsafe(32)
        store.put(KEY, key)
        store.log("relay_key_made", None, sha256=hashlib.sha256(key.encode()).hexdigest())
    return key


def _reachable(addr: str) -> bool:
    host, port = addr.rsplit(":", 1)
    try:
        socket.create_connection((host, int(port)), timeout=5).close()
        return True
    except (OSError, ValueError):
        return False


def update(kite, store, control: dict) -> bool:
    """Once a loop: point kite at the relay, or directly when it is off or down. True when the route changed.
    An empty control (Supabase didn't answer) keeps the current relay."""
    if control:
        addr = str(control.get("relay") or "") or None
        if addr != state["addr"]:
            state.update(addr=addr, up=False, fails=0)
    addr, was = state["addr"], dict(state["proxies"])
    if addr and _reachable(addr):
        if not state["up"]:
            store.log("relay_up", None, relay=addr)
        state.update(up=True, fails=0, proxies={"https": f"http://bot:{ensure_key(store)}@{addr}"})
    elif addr:
        state["fails"] += 1
        if state["fails"] == FAILS_TO_DROP:
            state["up"] = False
            store.log("ALERT_relay_down", None, relay=addr,
                      note="orders will be refused until the relay server is back; stops at Zerodha still work")
        if state["fails"] >= FAILS_TO_DROP:
            state["proxies"] = {}
    else:
        state["proxies"] = {}
    kite.proxies = state["proxies"]
    return state["proxies"] != was


def bypassed() -> bool:
    """A relay is set but not in use: the outbound IP is then the home one, which isn't meant to be whitelisted."""
    return bool(state["addr"]) and not state["proxies"]
