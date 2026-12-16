"""Settings, read once from the environment. Everything has a safe default: paper mode, small limits."""
import os


def _env(key: str, default=None):
    v = os.environ.get(key)
    return default if v is None or v.strip() == "" else v.strip()


def _num(key: str, default: float) -> float:
    return float(_env(key, default))


# "paper" logs and simulates orders; only "live" sends real orders to Zerodha.
MODE = _env("TRADER_MODE", "paper").lower()
LIVE = MODE == "live"

# The Kite Connect app whose token StratLab's 08:00 auto-login saves (the "StratLabs" app).
KITE_API_KEY = _env("KITE_API_KEY")
# StratLab's main database, where the token is saved; read only, except the trader's own schema "trader".
DATABASE_URL = _env("DATABASE_URL")
# For a run without StratLab (tests, a one-off): a token given directly.
KITE_ACCESS_TOKEN = _env("KITE_ACCESS_TOKEN")

# Risk limits, in rupees.
MAX_RISK_PER_TRADE = _num("TRADER_MAX_RISK_PER_TRADE", 2000)
MAX_DAILY_LOSS = _num("TRADER_MAX_DAILY_LOSS", 3000)
MAX_OPEN_RISK = _num("TRADER_MAX_OPEN_RISK", 8000)
EQUITY_FLOOR = _num("TRADER_EQUITY_FLOOR", 85000)

# Which strategies run (comma separated).
STRATEGIES = [s.strip() for s in _env("TRADER_STRATEGIES", "nifty_spread,gold_petal").split(",") if s.strip()]

LOOP_SECONDS = int(_num("TRADER_LOOP_SECONDS", 60))

# StratLab's Supabase, read only: where the token is saved while StratLab's data hasn't moved to Railway yet.
SUPABASE_URL = _env("SUPABASE_URL")
SUPABASE_SERVICE_KEY = _env("SUPABASE_SERVICE_KEY")

# Credit spreads are sized by their worst case (the guide: 1-5% of the account per trade).
MAX_LOSS_PER_SPREAD = _num("TRADER_MAX_LOSS_PER_SPREAD", 5000)
