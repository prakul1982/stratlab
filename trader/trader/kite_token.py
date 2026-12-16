"""Today's Kite access token, as StratLab's auto-login saved it.

Read only. The trader never logs in, logs out or invalidates a token: that would cut StratLab's own data feed.
StratLab keeps it in the settings table of its main database: Railway's Postgres (schema "app") once the move from
Supabase is done, before that "public". Both are tried.
"""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
KEYS = ("kite_access_token", "kite_token_day")
TABLES = ("app.app_settings", "public.app_settings")


def today_ist() -> str:
    return datetime.now(IST).date().isoformat()


def read_saved(conn) -> dict:
    """{key: value} for KEYS from the first settings table that has the token."""
    for table in TABLES:
        try:
            with conn.cursor() as cur:
                cur.execute(f"select key, value from {table} where key = any(%s)", (list(KEYS),))
                rows = dict(cur.fetchall())
            conn.rollback()     # nothing is written; end the read transaction
        except Exception:
            conn.rollback()
            continue
        if rows.get("kite_access_token"):
            return rows
    return {}


def todays_token(conn, fallback: str | None = None) -> str | None:
    """The saved token if it is today's, else the fallback (KITE_ACCESS_TOKEN), else None."""
    if conn is not None:
        rows = read_saved(conn)
        tok, day = rows.get("kite_access_token"), (rows.get("kite_token_day") or "")[:10]
        if tok and day == today_ist():
            return tok
    return fallback
