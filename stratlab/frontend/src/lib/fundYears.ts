/* What a fund's own daily NAVs say about money put in and about each year (the redesign, 88): the sums only, tested on their own (unit/ov-funds.test.mjs). */
type Point = [string, number];
export interface MonthlyIn { days: string[]; put: number[]; worth: number[]; times: number; in: number; now: number; gain: number; /** a year, on the days each sum went in; null under a year */ yearly: number | null }

const DAY = 86_400_000;
const monthOf = (d: string) => d.slice(0, 7);
/** The same sum put in on the first NAV of each month, and what the units are worth on every day after. The month the line opens in counts only when it opens on that month's
 * first days: a line that opens mid-month starts with the next one, so no month is counted for a part of itself. The last month is counted when its first NAV is in. */
export function eachMonth(points: Point[], sum: number): MonthlyIn | null {
  if (points.length < 2) return null;
  const start = Number(points[0][0].slice(8)) <= 7 ? "" : monthOf(points[0][0]);
  const days: string[] = [], put: number[] = [], worth: number[] = [], flows: string[] = [];
  let units = 0, paid = 0, last = start;
  for (const [d, nav] of points) {
    if (monthOf(d) !== last && nav > 0) { last = monthOf(d); units += sum / nav; paid += sum; flows.push(d); }
    if (paid) { days.push(d); put.push(paid); worth.push(units * nav); }
  }
  if (!days.length) return null;
  const now = worth[worth.length - 1], end = days[days.length - 1];
  return { days, put, worth, times: flows.length, in: paid, now, gain: now - paid, yearly: (Date.parse(end) - Date.parse(flows[0])) / DAY >= 365 ? yearlyOf(flows, sum, end, now) : null };
}
/** The one yearly rate at which equal sums on these days grow to `now` (what a statement calls XIRR), in percent. */
function yearlyOf(flows: string[], sum: number, end: string, now: number): number | null {
  const years = flows.map((d) => (Date.parse(end) - Date.parse(d)) / DAY / 365), grown = (r: number) => years.reduce((n, t) => n + sum * (1 + r) ** t, 0);
  let lo = -0.99, hi = 10;
  if (grown(lo) > now || grown(hi) < now) return null;
  for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (grown(m) < now) lo = m; else hi = m; }
  return ((lo + hi) / 2) * 100;
}

export interface YearMove { year: string; pct: number; /** the first and last days it is counted between */ from: string; to: string; /** the fund began in it, or it isn't over */ part: "first" | "now" | null }
/** Each calendar year's change, from the last NAV of the year before to its own last NAV, newest first. The year the line opens in is a part of a year unless a NAV of the year before is there. */
export function yearMoves(points: Point[], latest: string): YearMove[] {
  const ends = new Map<string, Point>();
  for (const p of points) ends.set(p[0].slice(0, 4), p);
  const years = [...ends.keys()], out: YearMove[] = [];
  years.forEach((y, i) => {
    const from = i ? ends.get(years[i - 1])! : points[0], to = ends.get(y)!;
    if (from[0] === to[0] || !(from[1] > 0)) return;
    out.push({ year: y, pct: (to[1] / from[1] - 1) * 100, from: from[0], to: to[0], part: i === 0 ? "first" : y === latest.slice(0, 4) && latest.slice(5) < "12-28" ? "now" : null });
  });
  return out.reverse();
}
/** "10 good years and 3 bad ones": whole years only; the parts of years are said apart. */
export function yearWords(moves: YearMove[]): string {
  const whole = moves.filter((m) => !m.part), up = whole.filter((m) => m.pct > 0).length, down = whole.length - up, n = (k: number, one: string) => `${k} ${one}${k === 1 ? "" : "s"}`;
  return !whole.length ? "No whole year yet" : !down ? `It rose in ${whole.length === 1 ? "its one whole year" : `all ${whole.length} whole years`}` : `It rose in ${up} of ${n(whole.length, "whole year")}`;
}
