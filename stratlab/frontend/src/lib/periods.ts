import { customLabel, parseCustom, type CustomSpec } from "../components/viz/chips";
import { FULL, PERIOD_LABEL, PERIODS, type Period } from "./heatmap";
import { TYPED } from "./viewState";

/* A period the reader types ("3 Mar to 19 Nov 2026", Release 241's "Custom…") on the pages that draw every company at its move: beside the six fixed ones
 * each row carries, its own move stands in the seventh place (OWN), worked out on the server from the stored daily closes of exactly those days
 * (GET /invest/moves; backend closes.py), never the nearest step. */

/** The place of the reader's own dates in a row's moves, after the six of PERIODS. */
export const OWN = PERIODS.length;
/** What a page's period may stand at in its address. */
export const PERIOD_ALLOWED: readonly string[] = [...PERIODS, TYPED];
export const PERIOD_OPTIONS = PERIODS.map((k) => ({ value: k as string, label: PERIOD_LABEL[k] }));

export const ownDates = (p: string): { from: string; to: string } | null => { const c = parseCustom(p); return c?.kind === "dates" ? c : null; };
/** Where a period's move stands in a row; a typed value that isn't two days reads as the page's default. */
export const placeOf = (p: string, fallback: Period = "1d"): number => (ownDates(p) ? OWN : Math.max(0, PERIODS.indexOf((PERIODS as readonly string[]).includes(p) ? p as Period : fallback)));
/** Its name: "1 month", "3 Mar to 19 Nov 2026". */
export const periodName = (p: string, fallback: Period = "1d"): string => (ownDates(p) ? customLabel(p) : PERIOD_LABEL[PERIODS[placeOf(p, fallback)]]);
/** The same inside a sentence: "over 1 month", "from 3 Mar to 19 Nov 2026". */
export const overWords = (p: string, fallback: Period = "1d"): string => (ownDates(p) ? `from ${customLabel(p)}` : `over ${periodName(p, fallback).toLowerCase()}`);
/** The name of every period a row carries, the reader's own last when there is one. */
export const periodNames = (p: string): string[] => [...PERIODS.map((k) => PERIOD_LABEL[k]), ...(ownDates(p) ? [customLabel(p)] : [])];
/** The move that is drawn at full strength over it: the fixed period's, or for the reader's own the one nearest in length. */
export function fullOf(p: string, fallback: Period = "1d"): number {
  const d = ownDates(p);
  if (!d) return FULL[PERIODS[placeOf(p, fallback)]];
  const days = (Date.parse(d.to) - Date.parse(d.from)) / 86_400_000;
  return FULL[days <= 2 ? "1d" : days <= 14 ? "1w" : days <= 60 ? "1m" : days <= 180 ? "3m" : "1y"];
}
/** The boxes under "Custom…": the days whose closes are held; none before the server has kept them once. */
export const periodCustom = (held: string[] | null | undefined): CustomSpec | undefined => (held?.length === 2 ? { kind: "dates", min: held[0], max: held[1] } : undefined);
