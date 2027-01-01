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

# Risk limits, in rupees on a 1L base (the owner raised the risk per trade from 4% on 28 Dec 2026): 8% a trade, 12% a day,
# 25% open at once. The owner: the account must not go below 50k. So a trade opens only if the account would still
# be at the floor (55k: 5k spare for gaps and costs) with every stop hit, its own too. All but the floor grow with the account (size_mult, x1.3 at 1.3L).
MAX_RISK_PER_TRADE = _num("TRADER_MAX_RISK_PER_TRADE", 8000)
MAX_DAILY_LOSS = _num("TRADER_MAX_DAILY_LOSS", 12000)
MAX_OPEN_RISK = _num("TRADER_MAX_OPEN_RISK", 25000)
EQUITY_FLOOR = _num("TRADER_EQUITY_FLOOR", 55000)

# Which strategies run (comma separated).
STRATEGIES = [s.strip() for s in _env("TRADER_STRATEGIES", "nifty_spread,banknifty_spread,nifty_intraday,expiry_zone,value_adjust,gold_petal,silver_micro,crude_mini,usdinr,forecast,crude_breakout,natgas_mini,zinc_mini,aluminium_mini,lead_mini").split(",") if s.strip()]

LOOP_SECONDS = int(_num("TRADER_LOOP_SECONDS", 60))

# StratLab's Supabase, read only: where the token is saved while StratLab's data hasn't moved to Railway yet.
SUPABASE_URL = _env("SUPABASE_URL")
SUPABASE_SERVICE_KEY = _env("SUPABASE_SERVICE_KEY")

# Credit spreads are sized by their worst case (the guide: 1-5% of the account per trade).
# Several lots when the cap allows (1 lot of a 100-wide Nifty spread loses at most ~5-6k).
MAX_LOSS_PER_SPREAD = _num("TRADER_MAX_LOSS_PER_SPREAD", 7500)

# Days with no new credit spreads (scheduled jumps: Budget, election results, RBI policy). Comma-separated ISO dates.
SKIP_DAYS = {d.strip() for d in _env("TRADER_SKIP_DAYS", "2027-02-01").split(",") if d.strip()}

# Strategies that run in shadow mode: signals, fills and P&L are simulated and logged, no real order is sent, until
# they have a live-like record (research: intraday option buying is negative after costs for retail in India).
SHADOW = {x.strip() for x in _env("TRADER_SHADOW", "nifty_intraday,expiry_zone,value_adjust,natgas_mini,zinc_mini,aluminium_mini,lead_mini").split(",") if x.strip()}

# Block an entry whose margin is more than this share of the account, or more than what is free.
MAX_MARGIN_FRAC = _num("TRADER_MAX_MARGIN_FRAC", 0.60)
# Free margin left after an entry, as a part of the account: futures losses are debited daily, and a shortfall lets
# Zerodha close positions (30 Dec 2026: a gold entry left almost nothing free).
MARGIN_BUFFER = _num("TRADER_MARGIN_BUFFER", 0.10)
DRAWDOWN_HALVE = _num("TRADER_DRAWDOWN_HALVE", 0.20)

# Profits are put to work: every rupee limit above scales with the account over BASE_EQUITY (1.3L -> x1.3), up to
# MAX_GROW, re-read every 15 minutes. Below the base nothing shrinks except through the drawdown halving.
BASE_EQUITY = _num("TRADER_BASE_EQUITY", 100000)
MAX_GROW = _num("TRADER_MAX_GROW", 2.0)
