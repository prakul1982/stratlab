import { fmtDateTime, fmtTime, toDate, when } from "./format";

/* When a session's order filled. A rule's order on intraday candles is kept by its candle, named by the candle's start; it filled at the candle's close (R11C-011: "Entry rule
 * · 14:00" read as the price at 14:00). The orders list says the span, a trade's row and the open position the moment. */
const MINUTES: Record<string, number> = { "5m": 5, "15m": 15, "1h": 60 };
const CANDLE_ORDER = /^(Entry rule|Short entry|Exit rule|Stop loss|Trailing stop|Target|Time exit|Square-off|Daily loss cap)$/;

/** The close of the intraday candle that starts at `iso`: its length later, or the market's close (`close`, "15:30") where that comes first (an hour candle from 15:15 ends at
 * 15:30). Null on daily candles and for a time that can't be read. */
export function candleEnd(iso: string | null | undefined, tf: string, tz: string, close?: string | null): Date | null {
  const mins = MINUTES[tf], d = iso && mins ? toDate(iso) : null;
  if (!d) return null;
  const end = new Date(d.getTime() + mins * 60_000);
  if (close && /^\d{2}:\d{2}$/.test(close)) {
    const startT = fmtTime(d, { tz }), endT = fmtTime(end, { tz }), at = (t: string) => +t.slice(0, 2) * 60 + +t.slice(3);
    if (startT < close && endT > close) return new Date(d.getTime() + (at(close) - at(startT)) * 60_000);
  }
  return end;
}

/** An intraday candle by the time it covers, "8 Oct, 09:30–09:45": a paper session's rule order fills at its end, a backtest's at the open of the candle after the signal, its
 * start. A daily candle is its day. */
export function candleSpan(iso: string | null | undefined, tf: string, tz: string, close?: string | null): string {
  if (!iso || !MINUTES[tf]) return when(iso, tz, false);
  const end = candleEnd(iso, tf, tz, close);
  return end ? `${fmtDateTime(toDate(iso)!, { tz, year: false })}–${fmtTime(end, { tz })}` : "–";
}

/** When an order was sent, as the orders list says it: a rule's by its candle, any other at its time. */
export function orderWhen(t: string, why: string, tz: string, tf?: string, close?: string | null): string {
  return tf && tf !== "1d" && CANDLE_ORDER.test(why) ? `${candleSpan(t, tf, tz, close)} candle` : when(t, tz, true, true);
}

/** The moment an order filled, for a row that gives one time: the close of a rule's candle, any other order's own time. */
export const filledAt = (t: string, why: string | null | undefined, tf: string, tz: string, close?: string | null): string =>
  (CANDLE_ORDER.test(why ?? "") ? candleEnd(t, tf, tz, close)?.toISOString() : null) ?? t;
