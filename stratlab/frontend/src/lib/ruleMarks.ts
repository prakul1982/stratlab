/* Each rule after costs beside holding the same things, and what the rules add up to: the numbers behind the library's picture and the landing page's (components/pub/RulesCard.tsx).
 * On its own, so the landing page doesn't download the library's filters with it. Pure (unit/library-picture tests). */
import type { LibEntry } from "../components/LibraryBits";
import { axisScale, type Scale } from "./scatter";

export const ran = (e: LibEntry) => e.ran !== false && (e.stats.trades ?? 1) > 0;
export interface RuleMark { e: LibEntry; ret: number; hold: number | null; gap: number | null }

/** The rules with a return to draw; one that never traded has none, so it is counted, not drawn at 0%. */
export function ruleMarks(rows: LibEntry[]): RuleMark[] {
  return rows.filter((e) => ran(e) && e.stats.ret != null).map((e) => ({ e, ret: e.stats.ret!, hold: e.stats.buy_hold, gap: e.vs_hold?.gap ?? (e.stats.buy_hold == null ? null : e.stats.ret! - e.stats.buy_hold) }));
}
/** One scale for every row, nothing always on it; a few far results sit at its edge. */
export const ruleScale = (marks: RuleMark[], n = 6): Scale => axisScale(marks.flatMap((m) => (m.hold == null ? [m.ret] : [m.ret, m.hold])), { n, zero: true });

export interface LibFacts { n: number; ahead: number; compared: number; middle: number | null; failed: number; lost: number; calmer: number; fallsKnown: number }
/** What the rules drawn add up to: how many beat holding, the middle gap, and how many failed a check, lost money or fell less. */
export function libFacts(rows: LibEntry[]): LibFacts {
  const m = ruleMarks(rows), gaps = m.map((x) => x.gap).filter((g): g is number => g != null).sort((a, b) => a - b), k = gaps.length;
  const falls = m.filter((x) => x.e.stats.mdd != null && x.e.stats.hold_mdd != null);
  return { n: rows.length, ahead: gaps.filter((g) => g >= 0.05).length, compared: k, middle: k ? (gaps[(k - 1) >> 1] + gaps[k >> 1]) / 2 : null,
    failed: rows.filter((e) => (e.verdict.checks ?? []).some((c) => c.status === "fail")).length, lost: m.filter((x) => x.ret < 0).length,
    calmer: falls.filter((x) => Math.abs(x.e.stats.mdd!) < Math.abs(x.e.stats.hold_mdd!)).length, fallsKnown: falls.length };
}

/** Every dot where its gap says, moved up or down a line when another stands there: `wide` is the picture's width in dots. */
export function stackDots(at: number[], wide: number): number[] {
  const lines: number[][] = [];
  return at.map((x) => {
    for (let k = 0; ; k += 1) {
      const line = (lines[k] ??= []);
      if (line.every((y) => Math.abs(y - x) * wide >= 1.08)) { line.push(x); return k % 2 ? -(k + 1) / 2 : k / 2; }
    }
  });
}

/** How the cards stand: as the library lists them, or by one of their own figures, a rule that has none last. */
export const ORDERS = [{ value: "", label: "As listed" }, { value: "gap", label: "Furthest ahead of holding" }, { value: "ret", label: "Most made after costs" }, { value: "fall", label: "Smallest worst fall" }];
export const inOrder = (rows: LibEntry[], by: string): LibEntry[] => {
  const of = (e: LibEntry, v: number | null) => (ran(e) ? v : null);
  const v = (e: LibEntry) => (by === "gap" ? e.vs_hold?.gap : by === "ret" ? of(e, e.stats.ret) : of(e, e.stats.mdd) == null ? null : -Math.abs(e.stats.mdd!)) ?? null;
  return by ? [...rows].sort((a, b) => { const x = v(a), y = v(b); return x == null ? (y == null ? 0 : 1) : y == null ? -1 : y - x; }) : rows;
};
