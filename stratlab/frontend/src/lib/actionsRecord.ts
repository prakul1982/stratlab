/* One company's whole record of dividends, bonuses, splits and the rest (Release 241; people file their tax from it): the years to pick, the rows of a year
 * or of any two days, and the dividends added up. Pure, so the unit tests can read it. */
import { parseCustom } from "../components/viz/chips";
import type { Region } from "./research";
import type { CorpAction } from "../components/CorpActions";

export type RecordRow = Pick<CorpAction, "kind" | "amount" | "ex_date"> & Partial<CorpAction>;

/* The years a record is cut into: India's financial year, 1 April to 31 March, named by the year it starts in; the US calendar year. */
/** "2025" for a day of India's 2025-26, or of the US year 2025. */
export const yearOf = (region: Region, iso: string): string => { const y = Number(iso.slice(0, 4)); return String(region === "IN" && Number(iso.slice(5, 7)) < 4 ? y - 1 : y); };
/** "2025-26 (Apr to Mar)" or "2025". */
export const yearName = (region: Region, year: string): string => (region === "IN" ? `${year}-${String((Number(year) + 1) % 100).padStart(2, "0")} (Apr to Mar)` : year);
/** Every year with a row in it, newest first. */
export const yearsIn = (region: Region, days: string[]): string[] => [...new Set(days.map((d) => yearOf(region, d)))].sort((a, b) => Number(b) - Number(a));
/** Whether a day is in what was picked: a year, two typed days, or everything (""). */
export function inYear(region: Region, pick: string, iso: string): boolean {
  const two = parseCustom(pick), day = iso.slice(0, 10);
  return !pick || (two?.kind === "dates" ? day >= two.from && day <= two.to : yearOf(region, day) === pick);
}

/** The rows of a year ("2025": from 1 April in India, the calendar year in the US), of two typed days ("c:from..to"), or all of them; of one kind or every kind. */
export const recordRows = <R extends RecordRow>(rows: R[], region: Region, year: string, kind = ""): R[] =>
  rows.filter((r) => (!kind || r.kind === kind) && inYear(region, year, r.ex_date));

/** The dividends among them added up, as declared a share, and how many state no amount (they are not in the sum). Whole units of 1/10,000, so no digit is lost. */
export function dividendsOf(rows: RecordRow[]): { n: number; sum: number; unstated: number } {
  const paid = rows.filter((r) => r.kind === "dividend"), stated = paid.filter((r) => r.amount != null && r.amount > 0);
  return { n: stated.length, sum: stated.reduce((t, r) => t + Math.round(r.amount! * 1e4), 0) / 1e4, unstated: paid.length - stated.length };
}
