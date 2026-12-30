import { marketOf, type HoldRow, type Rate } from "./holdingsPicture";
import { shortCo } from "./viz";

export type Mover = { id: string; name: string; full: string; day: number; pct: number | null };
const largest = (rows: HoldRow[], rate: Rate, of: (r: HoldRow) => { v: number | null | undefined; pct: number | null }): Mover[] => {
  const by = new Map<string, Mover>();
  for (const r of rows) {
    const x = rate(r), { v, pct } = of(r);
    if (x == null || !v) continue;
    const id = `${marketOf(r)}:${r.symbol}`, had = by.get(id);
    if (had) { had.day += x * v; had.pct = null; }        // one stock in two accounts is one bar
    else by.set(id, { id, name: r.name && r.name.length <= 22 ? r.name : r.symbol, full: r.name ? shortCo(r.name) : r.symbol, day: x * v, pct });
  }
  return [...by.values()].sort((a, b) => Math.abs(b.day) - Math.abs(a.day));
};
/** Each holding's part of the day's change in rupees, the largest first either way: the same rows the day's total adds up (a price from another session is left out). */
export const movedBy = (rows: HoldRow[], rate: Rate, session: string | null | undefined): Mover[] =>
  largest(rows, rate, (r) => ({ v: session && r.session && r.session !== session ? null : r.day, pct: r.day_pct }));
/** The same of what each has gained or lost since it was bought. */
export const gainedBy = (rows: HoldRow[], rate: Rate): Mover[] => largest(rows, rate, (r) => ({ v: r.pnl, pct: r.pnl_pct }));
