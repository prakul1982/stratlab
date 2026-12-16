# trader

A small, separate service that places real orders on the owner's own Zerodha account. It is not part of the
StratLab app: nothing in `stratlab/` imports it and it imports nothing from there.

## How it uses StratLab

- **Token, read only.** It reads `kite_access_token` / `kite_token_day` from StratLab's settings table
  (`app.app_settings`, falling back to `public.app_settings`) after StratLab's 08:00 auto-login. It never logs in,
  logs out or invalidates a token, so StratLab's feed is never disturbed.
- **Same Kite app.** `KITE_API_KEY` must be the key StratLab's token belongs to. It makes a few dozen calls a day.
- **Its own tables.** It writes only to schema `trader` (`trader.state`, `trader.events`).

## Strategies and limits

- `nifty_spread`: Nifty credit spread (sell premium) in the direction of the daily trend (close vs SMA20 vs SMA50),
  25-50 days out, short strike ~0.8 expected moves away, only when India VIX is at least 25% up its 1-year range.
  Exits at 50% of the credit, a loss of 2x the credit, or 7 days before expiry. Max loss per spread
  `TRADER_MAX_LOSS_PER_SPREAD` (₹5,000). Win rate and average win/loss are logged after every trade.
- `gold_petal`: MCX Gold Petal futures trend trade, 1.5×ATR stop kept with Zerodha as a GTT and trailed daily.
- Per trade at most `TRADER_MAX_RISK_PER_TRADE` (₹2,000), daily loss limit `TRADER_MAX_DAILY_LOSS` (₹3,000),
  open risk `TRADER_MAX_OPEN_RISK` (₹8,000). Under `TRADER_EQUITY_FLOOR` (₹85,000) it halts until a person clears
  `halted` in `trader.state`.

## Running

| Variable | |
|---|---|
| `TRADER_MODE` | `paper` (default: logs only) or `live` |
| `KITE_API_KEY` | the StratLabs app key |
| `DATABASE_URL` | StratLab's main Postgres (`${{Postgres.DATABASE_URL}}`) |

Railway: a separate service with root directory `trader/`; `railway.json` limits redeploys to `trader/**`.
Since 1 April 2026 Zerodha rejects API orders not sent from a static IP registered on the Kite developer profile,
so live mode needs the service's static outbound IP registered there.

Tests: `cd trader && python -m pytest -q tests`.
