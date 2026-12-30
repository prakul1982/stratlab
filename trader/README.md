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

Derivatives only: index, stock, currency and commodity futures and options. No cash equity.

- `nifty_spread`, `banknifty_spread`: credit spread (sell premium) in the direction of the daily trend (close vs
  SMA20 vs SMA50), 30-50 days out, short strike ~0.8 expected moves away, only when India VIX is at least 25% up its
  1-year range. Skipped if estimated costs (₹160 for 4 legs, STT 0.15%) exceed 15% of the credit, and on
  `TRADER_SKIP_DAYS` (Budget, results, RBI). Exits at 50% of the credit, a loss of 2x the credit, or 21 days before
  expiry. Max loss per spread `TRADER_MAX_LOSS_PER_SPREAD` (₹5,000); the spread width is the real loss limit, since
  a gap can jump the stop.
- `gold_petal` (MCX Gold Petal), `silver_micro` (MCX Silver Micro), `crude_mini` (MCX Crude Oil Mini), `usdinr` (NSE currency futures): trend trades,
  1.5×ATR stop kept with Zerodha as a GTT (or watched every minute where a GTT is refused) and trailed daily.
- Semi-aggressive limits: per trade `TRADER_MAX_RISK_PER_TRADE` (₹8,000), daily loss `TRADER_MAX_DAILY_LOSS`
  (₹12,000), open risk `TRADER_MAX_OPEN_RISK` (₹25,000). It opens nothing that could
  take the account under `TRADER_EQUITY_FLOOR` (₹55,000) with every stop hit; under it, it halts until a
  person clears `halted` in `trader.state`.
- `nifty_intraday` (daily/60m/15m agreement, ATM weekly option) runs in **shadow mode** (`TRADER_SHADOW`): simulated
  fills, logged P&L, no real orders. SEBI and the Nifty option-return literature find intraday option buying negative
  after costs, so it trades for real only if its shadow record earns it.
- `expiry_zone` (D-10 "accumulation zone" buy on Nifty expiry day: an OTM option falling back to the base it
  rallied 3x from; stop 30%, target 2x the stop, max 2 a day) also runs in **shadow mode**. Daily option bars could not
  decide it, so it earns a live record first.
- `value_adjust` (D-13 "value adjustments" on Nifty expiry day: an OTM option on the side the market is moving, 40%+
  under its mirror option and clearly cheaper than the day's normal call/put skew; stop 20%, target the mirror price)
  runs in **shadow mode** too. Minute option history doesn't exist to backtest it.
- Sizing is a fixed risk per trade, halved while the account is >20% below its peak. Every entry checks Zerodha's
  basket margin first (at most 40% of the account). A strategy is benched only after 50+ trades with a negative edge
  at 95% confidence. Rule changes wait for 100 trades unless they fix a bug (weekly review).
- Everything is copied to Supabase `public.trader_events` / `public.trader_state`; the `control` row there can pause
  the bot or schedule a sample trade.
- Win rate (with its 95% range) and average win/loss are logged per strategy after every trade.

## Running

| Variable | |
|---|---|
| `TRADER_MODE` | `paper` (default: logs only) or `live` |
| `KITE_API_KEY` | the StratLabs app key |
| `DATABASE_URL` | StratLab's main Postgres (`${{Postgres.DATABASE_URL}}`) |

Railway: a separate service with root directory `trader/`; `railway.json` limits redeploys to `trader/**`.
Since 1 April 2026 Zerodha rejects API orders not sent from a static IP registered on the Kite developer profile,
so live mode needs the service's static outbound IP registered there.

When the machine has no fixed IP, `relay/relay.py` runs on a small server that does (systemd unit `kite-relay`) and
the control row's `"relay": "host:port"` sends the Kite calls through it. The trader makes the key and logs only its
SHA-256 (`relay_key_made`), which goes into the server's unit as `RELAY_KEY_SHA256`. The relay tunnels to Kite and
api.ipify.org only and can't read the calls. If it is down, calls go out directly and `ALERT_relay_down` is logged.

Tests: `cd trader && python -m pytest -q tests`.

Mac Wi-Fi: `bash trader/mac/wifi.sh` reports on the connection, stops the Mac sleeping on power and installs a
watcher that reconnects dead Wi-Fi and opens the sign-in page of a shared one (log: ~/stratlab-trader/wifi.log).

## Looking for entries all day (30 Dec 2026)

Entries are looked for every 15 minutes through the session (commodities 10:00-23:00, USDINR to 16:30, Nifty spreads
9:45-14:30). An open trade's trailing stop and trend are still reviewed once a day, on completed daily candles. No new
entry on the day a trade closed. A repeated reason for not trading is logged once a day.

For gold and silver the entry trend counts the current price as today's close. TradingView, 1-hour bars, 1 Jan 2024 to
30 Dec 2026, fixed size, before taxes and slippage:

| Market | Once a day | All day, live price |
|---|---|---|
| Gold Petal, 10 lots | +31,740, PF 1.31, max drawdown 58,130 | +57,880, PF 1.72, 40,620 |
| Silver Micro, 1 lot | +2,18,093, PF 2.23, 84,915 | +2,70,229, PF 2.87, 55,776 |
| Crude Mini, 1 lot | +48,308, PF 1.61, 18,814 | +33,690, PF 1.33, 21,800 |

So Crude Mini keeps its completed-candle signal and only the looking is all day (for margin or a limit that frees up).

A signal that the account has no margin or room for is traded on paper as `<strategy>_paper`. Natural gas, zinc,
aluminium and lead minis run on paper only. Paper results never count towards the real limits.
An entry must leave 10% of the account as free margin (`TRADER_MARGIN_BUFFER`).
