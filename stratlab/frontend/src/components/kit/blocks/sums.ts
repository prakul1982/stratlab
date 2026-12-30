/* The sums behind the shared boxes: pure, so each is tested on its own (unit/blocks.test.mjs). */

/** Shares of a whole in whole percents, or tenths, that add up to exactly 100 (largest remainder): "33%, 33%, 34%", never 99 or 101. A part too small
 * for one of them is 0 here and is said in words (`shareText`): no other part gives one up for it (30 Dec 2026: Property read 34.8% beside the server's 34.9%). */
export function sharesOf(values: readonly number[], dp = 1): number[] {
  const total = values.reduce((a, v) => a + Math.max(0, v), 0), unit = 10 ** dp;
  if (!(total > 0)) return values.map(() => 0);
  const raw = values.map((v) => (Math.max(0, v) / total) * 100 * unit), out = raw.map(Math.floor);
  let left = Math.round(100 * unit - out.reduce((a, b) => a + b, 0));
  for (const i of raw.map((r, k) => [r - Math.floor(r), k] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1]).map((q) => q[1])) { if (left <= 0) break; out[i] += 1; left -= 1; }
  return out.map((v) => v / unit);
}
/** A share in words: "12.6%", and "under 0.1%" for a part that is there but smaller than that. */
export const shareText = (pct: number, value: number, dp = 1): string => (pct === 0 && value > 0 ? `under ${1 / 10 ** dp}%` : `${pct}%`);
/** How full a limit is, in percent of its track: 0 draws nothing, more than the limit is full. */
export const fillPct = (used: number, of: number): number => (used > 0 && of > 0 ? Math.min(100, (used / of) * 100) : 0);
/** How many tiles a row holds at the most: 5 stay on one line, 6 are three and three, 7 are four and three. */
/** The width of the longest unbroken figure among these, in ems of the tile's bold type: "$99,998.50" broke after its point in a narrow tile (30 Dec 2026), so a row of
 * tiles whose longest figure doesn't fit writes them all a little smaller. Words may wrap and don't count. */
export const figureEms = (values: unknown[]): number => Math.max(0, ...values.map((v) => (typeof v !== "string" && typeof v !== "number" ? 0
  : Math.max(0, ...String(v).split(/\s+/).filter((x) => /\d/.test(x)).map((x) => [...x].reduce((n, c) => n + (/[.,:]/.test(c) ? 0.3 : /[%A-Z]/.test(c) ? 0.85 : 0.62), 0))))));
export const spread = (n: number): number => (n <= 5 ? Math.max(1, n) : n === 6 ? 3 : n === 9 ? 3 : n === 10 ? 5 : 4);

/** The largest `keep` parts and the rest as one, "Others". */
export function topAndOthers<T extends { id: string; value: number }>(parts: readonly T[], keep: number, others: (value: number, n: number) => T): T[] {
  const list = [...parts].filter((p) => p.value > 0).sort((a, b) => b.value - a.value);
  if (list.length <= keep + 1) return list;
  const rest = list.slice(keep);
  return [...list.slice(0, keep), others(rest.reduce((a, p) => a + p.value, 0), rest.length)];
}

/** One scale for bars on both sides of a middle line: where the line stands (0 to 1) and how much a unit is worth. All gains: the line is at the left edge. */
export function sides(values: readonly number[]): { zero: number; unit: number } {
  const hi = Math.max(0, ...values), lo = Math.max(0, ...values.map((v) => -v)), all = hi + lo;
  return all > 0 ? { zero: lo / all, unit: 1 / all } : { zero: 0, unit: 0 };
}

const DAY = 86_400_000;
const at = (iso: string) => Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10));
/** Days from `today` to `iso`, both plain dates. */
export const daysTo = (iso: string, today: string): number => Math.round((at(iso) - at(today)) / DAY);
/** "today", "tomorrow", "in 12 days", "yesterday", "12 days ago". */
export function inDays(iso: string, today: string): string {
  const n = daysTo(iso, today);
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n === -1 ? "yesterday" : n > 0 ? `in ${n} days` : `${-n} days ago`;
}
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
/** The group a coming date stands under: "This week" (to Sunday), then its month, with the year when it is another one. A day gone by is "Earlier". */
export function dateGroup(iso: string, today: string): string {
  const n = daysTo(iso, today), wd = (new Date(at(today)).getUTCDay() + 6) % 7;      // Monday 0
  if (n < 0) return "Earlier";
  if (n <= 6 - wd) return "This week";
  if (n <= 13 - wd) return "Next week";
  const y = iso.slice(0, 4);
  return MONTHS[+iso.slice(5, 7) - 1] + (y === today.slice(0, 4) ? "" : ` ${y}`);
}
/** Dated rows under their groups, earliest first (or the newest first, for days gone by), in the order given within a day. */
export function byGroup<T extends { date: string }>(rows: readonly T[], today: string, newest = false): { name: string; rows: T[] }[] {
  const out: { name: string; rows: T[] }[] = [];
  for (const r of rows.map((x, i) => [x, i] as const).sort((a, b) => (newest ? -1 : 1) * a[0].date.localeCompare(b[0].date) || a[1] - b[1]).map((q) => q[0])) {
    const name = dateGroup(r.date, today), g = out.find((q) => q.name === name);
    if (g) g.rows.push(r); else out.push({ name, rows: [r] });
  }
  return out;
}

/** Rows of boxes with no hole at the end: `n` boxes, at most `cols` a row, the rows as even as can be with the longer ones first (5 as 3 and 2, 7 as 4 and 3), every row the full
 * width. `tracks` is the grid's columns, `span` how many each box takes, `end` the box that ends each box's row (its panel opens right after that one). */
export function evenRows(n: number, cols: number): { tracks: number; span: number[]; end: number[] } {
  const c = Math.max(1, Math.min(cols, n)), rows = Math.ceil(n / c), big = Math.ceil(n / Math.max(1, rows)), short = big * rows - n;
  const tracks = short ? big * (big - 1) || 1 : big, span: number[] = [], end: number[] = [];
  for (let r = 0, i = 0; r < rows; r += 1) { const size = r >= rows - short ? big - 1 : big; for (let k = 0; k < size; k += 1) { span.push(tracks / size); end.push(i + size - 1); } i += size; }
  return { tracks, span, end };
}
