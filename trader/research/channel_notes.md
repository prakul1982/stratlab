# What a practising Indian options trader's channel (Jan 2025 – Dec 2026) adds

Source: a Telegram export the owner shared (about 8,700 text messages from 2025–26), read in four parts. These are
my notes on market behaviour, not the channel's content. All P&L claims in the channel are unverified. The trader's
own posts show large drawdowns, a stated -10% year, "lost more than 2 crores in 6 months", and referral or paid
products. Treat it as a field guide to how the market behaves, not as a track record.

## Market behaviour seen repeatedly (2025–26)
- **Expiry days (Nifty: Tuesday; Sensex: Thursday).** From open to about 14:00–14:30 the ATM straddle decays hard.
  It often loses ~50% by the afternoon, and the weekly straddle loses ~20% a day with VIX steady. The last hour has
  violent spikes: OTM options move 3–40x. The closing auction from about Aug 2026 caused freak closes and was
  dropped on expiry around 15 Dec 2026.
- **VIX.** Low VIX (10–12) makes option buyers lose even when they're right about direction. Rising VIX means a
  wider move, not a direction. VIX falling right after a big decline is often followed by short covering.
- **Events move the market.** In 2025–26 these included: tariff tweets (Apr and Aug 2025), Operation Sindoor (May
  2025), RBI decisions (Apr/Aug/Oct 2025; 4 Dec 2026: a 50 bp surprise), the Budget (1 Feb), a war-linked sell-off
  (Feb–Mar 2026, VIX 19→27), BoJ hikes and state elections. Premiums inflate before events and collapse after.
- **Gaps.** After a large gap, OTM premiums are mispriced for 10–20 minutes. Overnight option gains usually fade in
  the first 5–15 minutes.
- **Intraday.** Mid-session is often dull. Big moves and reversals cluster from 13:00 to 14:30, around the European
  open and US-futures moves. Banks often lead Nifty, so Nifty rarely sustains a rise while banks are red.
- **Commodities.** Gold crashed about 12% in 4 weeks in Oct–Nov 2026. Crude ran from $75 to above $100 with war
  news. Overnight gaps jumped stops on MCX. MCX option books thin out near 23:30.
- **Execution.** Big or fast orders slip 2–3% on options in volatile moments. The broker had outages.

## What the trader does (for context)
- Mostly buys weekly index options, with some short straddles and strangles (35% stop per leg, 50% decay target)
  and credit spreads.
- Bias comes from the daily close vs the previous day's and the 3-day high/low. Hourly closes vs the 7 EMA act as
  the trend switch and stop. The ATM straddle is his gauge of the day's range.
- His sizing rules: smaller in chop, half size overnight, halve before events, add only to winners. His actual
  losses came from breaking these rules.

## Changes made to the bot (Dec 2026)
1. Credit spreads: no new spread when the last daily close broke the 3-day range against the trend.
2. Credit spreads: skip any leg whose bid-ask spread is more than 5% of its price (slippage).
3. Event days come from a list the bot reads from Supabase (`skip_days` in the control row) as well as config, so
   RBI, FOMC, Budget and election days can be added without a code change.
4. Shadow intraday buyer: no entries on Nifty expiry day, and none while India VIX is down on the day.
5. Already in place before: exits at 21 DTE, so nothing is held into expiry week.

## To test as data accumulates (not adopted yet)
- Event-day blackout vs holding, measured on our own spreads.
- Straddle-to-VIX "richness" as a timing filter for selling.
- Nifty-vs-banks divergence as a veto for bullish trades.
- Hourly close vs 7 EMA as an exit for the MCX trend futures, vs the current daily rule.

## The channel's own option-buy calls, scored against NSE prices (2021–2024)
998 explicit "BUY <index> <strike> CE/PE <price>" calls were matched to NSE's daily F&O files. The contract expiry is
the nearest one whose day range includes the stated price. Before costs:
- **Exit at the same day's close:** 33% winners, average +1.0%, median -14.3%.
- **Exit at the stated stop/target (default -30%/+60%), checked from the next day:** 23% winners, average -3.9%.
- 2024 (149 calls): average +16% but median -35%. A few 10x+ winners carry the average; the typical call lost a third.
- By index (exit at close): Nifty median -5%, Bank Nifty -14%, FinNifty -56%, Midcap Nifty -61%.

The calls behave like lottery tickets: most lose, and rare huge winners decide the average. After costs and slippage on
cheap options, and without the discipline to take every call, this does not suit a ₹1L account. Nothing from the calls
is used in the bot.

## The 2025–26 videos (83 videos, 410 minutes; 6 stills each, speech translated separately)
What they show:
- Mostly discretionary option *buying*: near-expiry OTM Sensex/Nifty weeklies, in 1,000–45,500 quantity, sometimes
  averaged down. No credit spreads anywhere. From Aug 2026 the focus moves to gold, WTI, BTC and offshore FX/CFDs.
- Method: daily for bias, 60m for structure, 15m (sometimes 5m) for entry; supply/demand boxes, trendlines, previous
  day high/low, one or two short MAs (once "MA cross 7/30" on 1h crude), Fibonacci pullbacks, option-chain OI change
  as confirmation from Apr 2026. Drawn risk:reward of 3–7, stops about 1% beyond the zone.
- P&L screens (+₹4.9L to +₹14.8L, losses of ₹70–93k) are chosen screenshots of open positions, not account history.

Market behaviour that matters to us:
- Event gaps decide everything: the Apr 2025 tariff crash/rebound and the +4% ceasefire gap on 12 May 2025 took
  far-OTM weeklies up 20–38x in a day; MCX gold puts went 3–4x on a 1% move on expiry day (30 Oct 2026); crude puts
  +150% in a session (10 Nov 2026). A short option spread caught there loses its full width.
- News gaps that lose the first 15-minute low tended to fade (one clear example, 4 Sep 2025).
- Budget day 2026 was broad risk-off: crude -4.8%, gold -4.8%, silver -8.6%.
- Displayed order-book walls can vanish (a pulled bid shown on a stock) — depth is not support.

How this is used:
- Confirms the bot's design: defined-risk widths only, exit spreads by 21 DTE (well before expiry gamma),
  event days skipped through `control.skip_days`.
- New ideas to test (not adopted): Nifty day-high breakout on a 5m close; 1h MA 7/30 trend filter with a 15m pullback
  entry on Crude Mini / Gold Petal; skip new trend-futures entries around scheduled US data at 19:30 IST.
- Not copied: averaging down, no-stop adds, position sizes, offshore brokers.
