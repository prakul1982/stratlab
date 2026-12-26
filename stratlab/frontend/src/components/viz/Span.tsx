import { customLabel, parseCustom } from "./chips";
import { Pick } from "./FilterBar";
import { cutPoints, isRange, rangeFrom, rangeLabel, type RangeOption } from "../../lib/range";

/* The length of time a page's days are cut to (Release 241): the app's own ranges (lib/range.ts: only the ones the days reach) as one drop-down in the filter row,
 * ending with "Custom…", which takes any two days held. */

const WORDS: Record<string, string> = { "1w": "1 week", "1m": "1 month", "3m": "3 months", "6m": "6 months", ytd: "Year to date", "1y": "1 year", "2y": "2 years", "3y": "3 years", "5y": "5 years", all: "Every day held" };
/** A range in words: "3 months", "45 days", "3 Mar to 19 Nov 2026". */
export const spanName = (id: string): string => WORDS[id] ?? (parseCustom(id) ? customLabel(id) : rangeLabel(id));
const dates = (id: string) => { const c = parseCustom(id); return c?.kind === "dates" ? c : null; };
/** Whether days like these can be cut to it: every day, a range that starts inside them, or two days typed. */
export const isSpan = (id: string, times: string[]): boolean => id === "all" || dates(id) != null || (isRange(id) && rangeFrom(times, id) > 0);
/** The days inside it, both typed days counted. */
export function cutSpan<T extends { day: string }>(points: T[], id: string): T[] {
  const d = dates(id);
  return d ? points.filter((p) => p.day.slice(0, 10) >= d.from && p.day.slice(0, 10) <= d.to) : cutPoints(points, id);
}

export function SpanPick({ label = "Time range", times, options, value, fallback, onChange, disabled, testId }: { label?: string; /** the days held, oldest first (ISO) */ times: string[]; /** the ranges they reach (useRange) */ options: RangeOption[];
  value: string; fallback?: string; onChange: (v: string) => void; disabled?: boolean; testId?: string }) {
  const at = parseCustom(value) || options.some((o) => o.value === value) ? [] : [{ value, label: spanName(value) }];       // "45 days", from an older link
  const offered = [...options.map((o) => ({ value: o.value, label: spanName(o.value) })), ...at];
  return <Pick label={label} value={value} fallback={fallback} options={offered} onChange={onChange} disabled={disabled || times.length < 3} testId={testId}
    custom={times.length > 2 ? { kind: "dates", min: times[0].slice(0, 10), max: times[times.length - 1].slice(0, 10) } : undefined} />;
}
