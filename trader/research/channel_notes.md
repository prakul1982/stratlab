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

## The D-sessions (paid course, D-1 to D-18): rules tested on 20 years of daily data
Data: Yahoo daily bars 2007–2026 for Nifty, Bank Nifty, Sensex, COMEX gold, WTI crude and USDINR. Script: `rules_bt.py`.

**3-Day Rule (D-7)**: a close beyond the last 3 days' high/low, traded in that direction, with the stop at the other
side of the 3 days and exit on stop or opposite signal. 0.05% cost per trade.
- Nifty: +0.41% a trade before 2016, about 0 since (2016–20: -0.02%, 2021+: -0.06%). Bank Nifty and Sensex: same decay.
- Gold about 0; crude negative since 2021; USDINR negative throughout.
- Verdict: it worked a decade ago and no longer does as a standalone trade. Not adopted.

**3-day close as a filter for our spreads**: short strike at 0.8x expected move, 10-day hold, 2010+.
- Cases the bot now vetoes (a close through the 3-day range against the trend) touched the short strike more often in
  Nifty up trends (21–26% vs 16–17%) but ended in the money less often. Mixed and small samples: the veto stays as is.

**Weekly Rule (D-7)**:
- **Friday close at the week's high:** the next week averaged Nifty +0.44% (63% up) vs +0.18% for any week (55%).
  It held in 2021+ (+0.38%, 65% up). Same for Bank Nifty and Sensex.
- **Friday close at the week's low:** no bearish follow-through; the next week was flat to up.
- Verdict: only the bullish half carries information. Use it, if at all, as a tilt towards bull put spreads, never
  as a reason to sell calls.

Still being processed: the session videos (D-10, D-13, D-14, D-16, D-17, D-18; about 6.7 hours, speech translated with
a frame every 10 s) and the note albums (D-9 live-market notes, D-12 hedging).

**More tests from the D-session notes (India VIX-based expected move, short strike at 0.8x, 10-day hold, 2012–2026):**
- **Tight 8–12 day ranges (D-3):** a short strike set from India VIX was no more likely to be reached after a tight range
  (Nifty 9–10% either way). VIX already prices it, so no rule was added. A realised-volatility move *would* be fooled
  (touch 17% → 24%), which is one reason the bot sizes from VIX.
- **Calls vs puts:** short call strikes were reached far more often than short put strikes: Nifty 16% vs 10%, Bank Nifty
  19–20% vs 11–12%, the same before and after 2019. Rallies are fast and VIX falls in them. **Changed:** call spreads now
  sell at 1.0 expected move (touch 7% Nifty, 12–13% Bank Nifty) while put spreads stay at 0.8.

**The note albums (D-9 live-market notebook, D-12 hedging):** in this course a "hedge" means *buying* an OTM call and put
together on expiry day (stop 50% of premium, target 100%), at set times (9:40, 12:00, 13:10, 14:00, 14:50), when the ATM
straddle is rich. It is a long-volatility intraday trade, and the claimed win rates (65–90%) come with no data. For us it
means: being short options into expiry-day afternoons is what this crowd attacks — which the 21-DTE exit already avoids.
His own 2023 account (D-1 photo): +1.51 Cr to -67.65L in about 10 weeks, with charges of 17.7L. That is the risk of
discretionary option trading without a drawdown rule, and why the bot halves size in a drawdown.

### Session videos, read with a frame every 10 s (speech translated from Hindi)
**D-10 "Big Money" (accumulation zones).**
- **The method:** On expiry day, buy an OTM weekly option when it falls back to the price band it sat in before an
  earlier 3x–11x rally on its own chart. The stop is 20–35% of the premium, the target 1:2 to 1:5. At most 2 a day,
  and the risk is 5% of capital. He claims about 65% winners.
- **Daily-bar test (`bigmoney.py`):** NSE index options 2023–2026. 85% of setups touched both the stop and the target
  on expiry day, so daily bars cannot tell which came first. The result lies anywhere between -0.8R and +1.8R a trade.
  Not decidable without intraday option history.
- **Action:** added as `expiry_zone` in **shadow mode** on Nifty expiry days. It builds its own record with real
  quotes and simulated fills.

**D-13 / the D-06 video: "value adjustments".**
- **The method:** On expiry day from 10:00, fair value for an OTM option is the price of the opposite option the same
  distance from spot. He buys when the option is ≥40% under that and the market is moving its way. Stop about 20%,
  booked at or just past fair value. A late-day variant (about 14:50, "3PM adjustment") caps the target at 2x.
- **The catch:** OTM puts are normally richer than equidistant calls (skew), so a plain mirror comparison calls nearly
  every OTM call "cheap". A test needs minute option quotes and a skew-adjusted baseline.
- **Action:** not added yet; a candidate for a second shadow strategy once `expiry_zone` has a record.

**D-14 "A mystery revealed": calendar seasonality.**
- **The claims:** turning points repeat on the same calendar dates (±2 days) across past years, and the first week of
  August falls when the market is trending up into it.
- **Tested on Nifty 2008–2026 (`season_bt.py`):**
  - Projected "reversal dates" were followed by a swing within ±2 days 69–72% of the time. Any random day gives 71%:
    swings are so frequent that the date method has no skill.
  - The first 5 trading days of August after an up trend averaged **+0.22%** (down only 36% of the time).
  - That is the opposite of the claim. No month stands out beyond chance with 18–19 years each.
- **The wider principle, tested too (`analog_bt.py`):** the session's core idea is "what happened before will happen
  again: read the chart's history and keep what repeats". Dates and the August pattern are only his two examples.
  - **The test:** for every day since 2013, find the 20 past stretches whose last 10, 20 or 40 days looked most like
    the latest ones. Use only data available at the time, and predict the next 5 or 10 days from what followed them.
  - **Result:** Nifty 50–52% right, Bank Nifty 49–51%, gold 50–51%. Always guessing "up" scored 54–59%, so the matched
    "history" added nothing.
- **Verdict:** rejected. What does repeat, and is measurable, is what the bot already uses:
  - trends persisting (the daily trend filters)
  - option sellers being paid for volatility (the spreads)
  - a close at the week's high being followed by more strength (the Weekly Rule finding)

**D-17 (behavioural analysis, gold).**
- **The method:** Box each day on a 15-minute XAUUSD chart in IST, draw lines at clock times and keep the times where
  big turns (≥0.5%) start. He kept 05:30, 07:00 and 17:30 IST and claims they "work 6–7 times in 10". The examples come
  from about 20 days in April 2026, with no tally and no entry, stop or target. He also says "gold can fall 5% in
  August".
- **Test (`gold_tod.py`):** COMEX gold hourly, about 2 years.
  - The 4-hour move after each hour reversed the prior 3-hour move 45–55% of the time at every hour (17:30 IST: 54%).
  - Trading against the prior move at 17:30 averaged +0.008%. Nothing stands out.
  - What the clock does predict is **size**, not direction: the next-4-hour move doubles from about 0.33% in the
    morning to 0.54–0.57% from 15:30–17:30 IST (London, then US data).
- **August:** gold rose in August in 14 of 20 years (average +2.4%). The claim is rejected.
- **Use:** none for direction. The bot's gold/crude trend futures already keep their stops with Zerodha (GTT), which
  matters most in that evening window.

**D-18 (mind and psychology):** fewer, larger, pre-planned trades in the one setup you know best, and only when the
reward is several times the risk. No new setup. His own list of methods: adjustments, 7 EMA, "numerical", Big Money,
anomalies.

**D-16 (psychology):** the rules a bot can use are the ones it already has: no size increase after losses, fewer trades in
a drawdown, stop at a hard loss level and review. He describes three stages, normal → negative → destructive, with
"one big trade to recover" as the last.

## The 2025–26 channel videos, read with speech (43 of 83 had market content; 5.8 hours)
**How he trades:**
- **What he waits for:**
  - A level marked in advance: day or week high/low, a supply/demand zone, a Fibonacci 0.5–0.618 pullback, or a
    round number.
  - Confirmation on a close: 15-minute or 1-hour for trades, daily or weekly for views.
  - The direction of the trend ("lower highs, look for lower lows").
- **The trade:** usually a cheap out-of-the-money option near expiry. The stop is drawn tight (Nifty 18–60 pts, gold
  10–16 pts, crude about 1%) with targets of 4–9x the risk. He enters about 30–50% first and adds on confirmation.
- **Recurring stories:** operators hunt stops, then the real move comes; short-covering spikes on expiry afternoons.
  - The best on-screen evidence: on 16 Apr 2026 the Sensex 78000 CE went from 52.9 to 109.6 in 11 minutes while open
    interest fell from 86.9 to 70.7 lakh.
- **His own admission (30 Nov 2026):** he stopped sharing Nifty/Sensex trades because they weren't working. Since
  August 2026 he trades gold, crude, FX and BTC.
- **What the screens show:**
  - No broker P&L wins are shown in these videos. One broker screen shows a -7.48L day (28 Apr 2025).
  - Several "opportunities" were posted after the options had already risen 150–350%.

**His dated calls checked against prices (Yahoo daily bars):**
- **Nifty/Sensex: 7 of 16 went his way.**
  - Right:
    - 24 Apr 2025 short
    - 12 Jun 2025 bearish
    - 21–29 Aug 2025 turn down
    - 26 Aug 2025 supply holds
    - 15–18 Dec 2025 fall (reached 25,726 vs his 25,700)
    - 22 Sep 2026 bounce
    - 29 Oct 2026 neckline breakout
  - Wrong:
    - 1 Apr 2025 Sensex recovery
    - 4 Apr 2025 long (stopped by the tariff gap)
    - 11 Apr 2025 short at 23,000 (gapped through)
    - 17 Apr 2025 "panic drop" (Nifty rose 1.8%)
    - 6–8 May 2025 24300 PE (expired near 26 vs 37 paid)
    - 13 May 2025 Sensex follow-through
    - 26 Jun 2025 short (Nifty +400)
    - 25 Sep 2025 upside call (Nifty fell)
    - 1 Oct 2026 "200-point rally" (it fell)
- **Gold/crude 2026: about half right.**
  - Right: gold below 4,070 on 22 Oct → 3,515 by 20 Nov; gold 6 Nov short; gold 30 Oct break; WTI 4 Nov short from 96;
    WTI 30 Nov bearish → 76.
  - Wrong: gold 31 Jul short (gold rose 6%); WTI 12 Nov long (stopped); the 10 Nov short and three 23–24 Nov shorts
    (all stopped).
- **Verdict:** direction about a coin flip. His tight-stop, big-target structure could still pay if executed exactly,
  but nothing shown proves it. His commodity calls worked mostly when gold and crude were in strong daily trends —
  the condition the bot's trend futures already trade.
