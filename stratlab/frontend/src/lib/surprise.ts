/** A results row as the company page gives it: `compared` false when the result and the estimate aren't on one basis (backend intel/estimates.py). */
export type ResultRow = { period: string; actual: number; estimate: number; surprise_pct: number | null; compared?: boolean; why?: string | null };

/** Whether a beat or a miss may be said of a quarter. */
export const isCompared = (r: ResultRow): boolean => r.compared !== false;

/** At or above the estimate; only ever asked of a compared quarter. Against an estimate of 0 there is no percentage. */
export const isBeat = (r: ResultRow): boolean => (r.surprise_pct != null ? r.surprise_pct >= 0 : r.actual >= r.estimate);

/** A result this close to its estimate (percent) is about what was expected: two sources' averages of the same analysts differ by as much (Costco's
 * quarter to Nov 2026: 4.93 against 5.05 here, 4.92 to 4.96 elsewhere). */
export const CLOSE = 3;
const isClose = (r: ResultRow): boolean => r.surprise_pct != null && Math.abs(r.surprise_pct) <= CLOSE;

/** "2 of 3 quarters beat analysts' earnings-per-share estimate", counted over the compared quarters alone, and how many are left out. */
export function beatsSaid(rows: ResultRow[]): string {
  const can = rows.filter(isCompared), out = rows.length - can.length;
  if (!can.length) return "No beat or miss is given: we can't tell whether these results and estimates count earnings the same way.";
  const near = can.filter(isClose).length;
  const close = !near ? "" : near === can.length ? `; ${near === 1 ? "it was" : near === 2 ? "both were" : `all ${near} were`} within ${CLOSE}% of it, about as expected`
    : `; ${near} ${near === 1 ? "was" : "were"} within ${CLOSE}% of it, about as expected`;
  const said = `${can.filter(isBeat).length} of ${can.length} quarter${can.length === 1 ? "" : "s"} beat analysts' earnings-per-share estimate${close}.`;
  return out ? `${said} ${out} more ${out === 1 ? "isn't" : "aren't"} compared.` : said;
}

/** The surprise percentage worked out from the two figures as they are printed (2 decimals), so the page's own numbers
 * give the percentage beside them: 1.85 vs 1.81 is +2.2%, not the +2.4% of the unrounded figures. Null against an
 * estimate of 0. */
export function surpriseShown(actual: number, estimate: number): number | null {
  const a = Math.round(actual * 100) / 100, e = Math.round(estimate * 100) / 100;
  return e ? ((a - e) / Math.abs(e)) * 100 : null;
}
