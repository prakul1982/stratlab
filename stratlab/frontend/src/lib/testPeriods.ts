import type { Tf } from "./types";

/** The lengths a test can run over, in days, for each candle size (what a market's prices go back to cuts them). */
export const PERIODS: Record<Tf, number[]> = {
  "1d": [182, 365, 730, 1095, 1825, 3650], "1h": [30, 90, 180, 365, 730], "15m": [30, 60, 90, 180, 365], "5m": [15, 30, 60, 120],
};
