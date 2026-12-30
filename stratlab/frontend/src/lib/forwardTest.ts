/* The forward test page's sample session: what a session looks like once its alerts have come, shown until the reader has one of their own and marked as a sample. Every
 * figure of it is worked out from these six made-up alerts, so they add up as a real session's do. No React; checked in unit/forward-test.test.mjs. */
export interface SampleAlert { at: string; side: "in" | "out"; qty: number; price: number; charges: number }
export const SAMPLE_START = 100_000;
export const SAMPLE_NAME = "RELIANCE breakout";
const a = (at: string, side: "in" | "out", price: number, charges: number): SampleAlert => ({ at, side, qty: 40, price, charges });
export const SAMPLE: SampleAlert[] = [
  a("2 Dec 09:31", "in", 1398, 40), a("4 Dec 14:12", "out", 1431.5, 42), a("8 Dec 10:20", "in", 1435.85, 41), a("8 Dec 13:20", "out", 1419.85, 42), a("9 Dec 09:47", "in", 1427.2, 41), a("10 Dec 14:05", "out", 1476.1, 43)];

export interface SampleRow extends SampleAlert { /** after both charges; null for the alert that opened the trade */ result: number | null }
export interface SampleSession { rows: SampleRow[]; made: number; trades: number; won: number; /** the deepest fall from a high, in percent */ fall: number; curve: number[] }
export function sampleSession(alerts: SampleAlert[] = SAMPLE, start = SAMPLE_START): SampleSession {
  let open: SampleAlert | null = null, value = start, top = start, fall = 0;
  const curve = [start], results: number[] = [];
  const rows = alerts.map((x): SampleRow => {
    if (x.side === "in") { open = x; return { ...x, result: null }; }
    const result = open ? (x.price - open.price) * x.qty - open.charges - x.charges : 0;
    open = null; value += result; results.push(result); curve.push(value); top = Math.max(top, value); fall = Math.max(fall, ((top - value) / top) * 100);
    return { ...x, result };
  });
  return { rows, made: value - start, trades: results.length, won: results.filter((r) => r > 0).length, fall, curve };
}
