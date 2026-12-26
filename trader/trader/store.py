"""The trader's own state and log, in its own schema "trader". Nothing of StratLab's is written.

Without a database (tests, a dry run) it keeps everything in memory. With SUPABASE_URL/SUPABASE_SERVICE_KEY set, every
event and state change is also copied to Supabase tables public.trader_events / public.trader_state (service key only),
so the bot can be watched from anywhere. A failed copy never stops trading.
"""
import json
import urllib.request
from datetime import datetime, timezone


class Mirror:
    def __init__(self, url: str | None, key: str | None):
        self.base = f"{url.rstrip('/')}/rest/v1" if url and key else None
        self.key = key

    def _post(self, table: str, body: dict, upsert: bool = False) -> None:
        if not self.base:
            return
        prefer = "return=minimal" + (",resolution=merge-duplicates" if upsert else "")
        req = urllib.request.Request(f"{self.base}/{table}", data=json.dumps(body, default=str).encode(), method="POST",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}",
                                              "Content-Type": "application/json", "Prefer": prefer})
        try:
            urllib.request.urlopen(req, timeout=5).read()
        except Exception as e:
            print(json.dumps({"kind": "mirror_failed", "table": table, "error": str(e)[:200]}), flush=True)

    def control(self) -> dict:
        """The 'control' row of public.trader_state, set from outside (e.g. {"pause": true, "sample_trade": "2026-12-17"})."""
        if not self.base:
            return {}
        req = urllib.request.Request(f"{self.base}/trader_state?name=eq.control&select=value",
                                     headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"})
        try:
            rows = json.loads(urllib.request.urlopen(req, timeout=5).read() or b"[]")
            return (rows[0]["value"] if rows else {}) or {}
        except Exception:
            return {}

    def event(self, row: dict) -> None:
        self._post("trader_events", row)

    def state(self, name: str, value) -> None:
        self._post("trader_state?on_conflict=name", {"name": name, "value": value,
                                                     "updated_at": datetime.now(timezone.utc).isoformat()}, upsert=True)

SCHEMA = """
create schema if not exists trader;
create table if not exists trader.state (name text primary key, value jsonb not null, updated_at timestamptz default now());
create table if not exists trader.events (id bigserial primary key, at timestamptz default now(), mode text,
                                          kind text, strategy text, detail jsonb);
"""


class Store:
    def __init__(self, conn=None, mode: str = "paper", mirror: Mirror | None = None):
        self.conn, self.mode, self.mirror = conn, mode, mirror or Mirror(None, None)
        self._state: dict = {}
        self.events: list[dict] = []
        if conn is not None:
            with conn.cursor() as cur:
                cur.execute(SCHEMA)
            conn.commit()

    def get(self, name: str, default=None):
        if self.conn is None:
            return self._state.get(name, default)
        with self.conn.cursor() as cur:
            cur.execute("select value from trader.state where name = %s", (name,))
            row = cur.fetchone()
        self.conn.commit()
        return row[0] if row else default

    def put(self, name: str, value) -> None:
        if name not in ("control", "relay_key"):         # a secret stays out of the copy
            self.mirror.state(name, value)
        if self.conn is None:
            self._state[name] = value
            return
        with self.conn.cursor() as cur:
            cur.execute("insert into trader.state (name, value, updated_at) values (%s, %s::jsonb, now()) "
                        "on conflict (name) do update set value = excluded.value, updated_at = now()",
                        (name, json.dumps(value)))
        self.conn.commit()

    def log(self, kind: str, strategy: str | None, **detail) -> None:
        row = {"at": datetime.now(timezone.utc).isoformat(), "mode": self.mode, "kind": kind, "strategy": strategy,
               "detail": detail}
        print(json.dumps(row, default=str), flush=True)
        self.mirror.event(row)
        if self.conn is None:
            self.events.append(row)
            return
        with self.conn.cursor() as cur:
            cur.execute("insert into trader.events (mode, kind, strategy, detail) values (%s, %s, %s, %s::jsonb)",
                        (self.mode, kind, strategy, json.dumps(detail, default=str)))
        self.conn.commit()
