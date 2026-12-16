"""The trader's own state and log, in its own schema "trader". Nothing of StratLab's is written.

Without a database (tests, a dry run) it keeps everything in memory.
"""
import json
from datetime import datetime, timezone

SCHEMA = """
create schema if not exists trader;
create table if not exists trader.state (name text primary key, value jsonb not null, updated_at timestamptz default now());
create table if not exists trader.events (id bigserial primary key, at timestamptz default now(), mode text,
                                          kind text, strategy text, detail jsonb);
"""


class Store:
    def __init__(self, conn=None, mode: str = "paper"):
        self.conn, self.mode = conn, mode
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
        if self.conn is None:
            self.events.append(row)
            return
        with self.conn.cursor() as cur:
            cur.execute("insert into trader.events (mode, kind, strategy, detail) values (%s, %s, %s, %s::jsonb)",
                        (self.mode, kind, strategy, json.dumps(detail, default=str)))
        self.conn.commit()
