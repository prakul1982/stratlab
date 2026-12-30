import type { Tf } from "./types";

/** The lengths a test can run over, in days, for each candle size (what a market's prices go back to cuts them). */
export const PERIODS: Record<Tf, number[]> = {
  "1d": [182, 365, 730, 1095, 1825, 3650], "1h": [30, 90, 180, 365, 730], "15m": [30, 60, 90, 180, 365], "5m": [15, 30, 60, 120],
};

const DEFAULT_DAILY_DAYS = 1825;
/** The length a notebook's first test runs over: five years of daily candles (or all there is), a shorter span of intraday ones. */
export function firstPeriod(tf: Tf, maxDays: number): number | undefined {
  const all = PERIODS[tf].filter((d) => d <= maxDays);
  return tf === "1d" ? [...all].reverse().find((d) => d <= DEFAULT_DAILY_DAYS) : all[Math.min(1, all.length - 1)];
}
