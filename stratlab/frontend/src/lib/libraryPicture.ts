/* The strategy library's picture (Release 241): every rule after costs beside buying the same things and holding them, on one scale. Pure, with unit tests. */
import type { LibEntry } from "../components/LibraryBits";
import { axisScale, type Scale } from "./scatter";

const ran = (e: LibEntry) => e.ran !== false && (e.stats.trades ?? 1) > 0;
export interface RuleMark { e: LibEntry; ret: number; hold: number | null; gap: number | null }

/** The rules with a return to draw; one that never traded has none, so it is counted, not drawn at 0%. */
export function ruleMarks(rows: LibEntry[]): RuleMark[] {
  return rows.filter((e) => ran(e) && e.stats.ret != null).map((e) => ({ e, ret: e.stats.ret!, hold: e.stats.buy_hold, gap: e.vs_hold?.gap ?? (e.stats.buy_hold == null ? null : e.stats.ret! - e.stats.buy_hold) }));
}
/** One scale for every row, nothing always on it; a few far results sit at its edge. */
export const ruleScale = (marks: RuleMark[], n = 6): Scale => axisScale(marks.flatMap((m) => (m.hold == null ? [m.ret] : [m.ret, m.hold])), { n, zero: true });

export const LIB_HOLD: [string, string][] = [["", "Any"], ["ahead", "Ahead of holding"], ["behind", "Behind holding"], ["calmer", "Smaller worst fall"]];
export const LIB_SIDE: [string, string][] = [["", "Any"], ["long", "Buys only"], ["both", "Buys and sells short"], ["short", "Sells short only"]];

/** The filters the page makes itself, over the rows in hand. */
export function sift(rows: LibEntry[], f: { hold: string; side: string; tf: string }): LibEntry[] {
  return rows.filter((e) => {
    const gap = e.vs_hold?.gap ?? null, calmer = ran(e) && e.stats.mdd != null && e.stats.hold_mdd != null && Math.abs(e.stats.mdd) < Math.abs(e.stats.hold_mdd);
    if (f.hold === "ahead" && !(gap != null && gap >= 0.05)) return false;
    if (f.hold === "behind" && !(gap != null && gap <= -0.05)) return false;
    if (f.hold === "calmer" && !calmer) return false;
    if (f.side && (e.side || "long") !== f.side) return false;
    return !f.tf || e.tf === f.tf;
  });
}

export interface LibFacts { n: number; ahead: number; compared: number; middle: number | null; failed: number; lost: number; calmer: number; fallsKnown: number }
/** What the rules drawn add up to: how many beat holding, the middle gap, and how many failed a check, lost money or fell less. */
export function libFacts(rows: LibEntry[]): LibFacts {
  const m = ruleMarks(rows), gaps = m.map((x) => x.gap).filter((g): g is number => g != null).sort((a, b) => a - b), k = gaps.length;
  const falls = m.filter((x) => x.e.stats.mdd != null && x.e.stats.hold_mdd != null);
  return { n: rows.length, ahead: gaps.filter((g) => g >= 0.05).length, compared: k, middle: k ? (gaps[(k - 1) >> 1] + gaps[k >> 1]) / 2 : null,
    failed: rows.filter((e) => (e.verdict.checks ?? []).some((c) => c.status === "fail")).length, lost: m.filter((x) => x.ret < 0).length,
    calmer: falls.filter((x) => Math.abs(x.e.stats.mdd!) < Math.abs(x.e.stats.hold_mdd!)).length, fallsKnown: falls.length };
}
