/* The strategy library's picture (Release 241): every rule after costs beside buying the same things and holding them, on one scale. Pure, with unit tests. */
import type { LibEntry } from "../components/LibraryBits";
import { fits, inCustom, parseCustom } from "../components/viz/chips";
import { ran } from "./ruleMarks";
export { libFacts, ruleMarks, ruleScale, type LibFacts, type RuleMark } from "./ruleMarks";

export const LIB_HOLD: [string, string][] = [["", "Any"], ["ahead", "Ahead of holding"], ["behind", "Behind holding"], ["calmer", "Smaller worst fall"]];
export const LIB_SIDE: [string, string][] = [["", "Any"], ["long", "Buys only"], ["both", "Buys and sells short"], ["short", "Sells short only"]];

/** Years between the first and the last day a rule was tested on. */
export const yearsTested = (e: LibEntry): number | null => (e.range ? Math.round((Date.parse(e.range.to) - Date.parse(e.range.from)) / 3155760000) / 10 : null);
export const madeTrades = (e: LibEntry): number | null => (ran(e) ? e.stats.trades : null);
export const worstFall = (e: LibEntry): number | null => (ran(e) && e.stats.mdd != null ? Math.abs(e.stats.mdd) : null);
export const LIB_FALL: [string, string][] = [["", "Any"], ["10", "10% or less"], ["20", "20% or less"], ["35", "35% or less"]];
export const LIB_MADE: [string, string][] = [["", "Any"], ["30", "30 or more"], ["100", "100 or more"], ["300", "300 or more"]];
export const LIB_YEARS: [string, string][] = [["", "Any"], ["3", "3 years or more"], ["5", "5 years or more"], ["10", "10 years or more"]];

/** The filters the page makes itself, over the rows in hand. A number typed under "Custom…" is a range: the points ahead of holding (below nothing: behind), the
 * worst fall, the trades made, the years tested. */
export function sift(rows: LibEntry[], f: { hold: string; side: string; tf: string; fall?: string; made?: string; years?: string }): LibEntry[] {
  return rows.filter((e) => {
    const gap = e.vs_hold?.gap ?? null, calmer = ran(e) && e.stats.mdd != null && e.stats.hold_mdd != null && Math.abs(e.stats.mdd) < Math.abs(e.stats.hold_mdd);
    if (f.hold === "ahead" && !(gap != null && gap >= 0.05)) return false;
    if (f.hold === "behind" && !(gap != null && gap <= -0.05)) return false;
    if (f.hold === "calmer" && !calmer) return false;
    if (parseCustom(f.hold) && !inCustom(parseCustom(f.hold), gap)) return false;
    if (!fits(f.fall ?? "", worstFall(e), true) || !fits(f.made ?? "", madeTrades(e)) || !fits(f.years ?? "", yearsTested(e))) return false;
    if (f.side && (e.side || "long") !== f.side) return false;
    return !f.tf || e.tf === f.tf;
  });
}

