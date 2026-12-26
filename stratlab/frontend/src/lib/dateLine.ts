/* The line of dates ahead (components/viz/DateLine.tsx): where a day stands on it, and which dates have room for their words. */
/** Where each date stands on the line of dates ahead (0 to 1): today a little in from the start. */
const START = 0.04;
const day = (d: string) => Date.parse(`${d}T00:00:00Z`) / 86_400_000;
export const onLine = (date: string, today: string, end: string): number => { const n = Math.max(1, day(end) - day(today)); return Math.max(0, Math.min(1, START + ((day(date) - day(today)) / n) * (1 - START * 2))); };
export interface DateSpot { id: string; x: number; label: string; /** over the line, under it, or not said (its words would run into another's) */ side: "over" | "under" | null }
/** The dates' words along a line `width` wide: over and under it in turn, none on another's. */
export function dateSpots(dates: { id: string; at: number; label: string }[], width: number, px = 7.4): DateSpot[] {
  const ends = { over: -Infinity, under: -Infinity };
  let next: "over" | "under" = "over";
  return dates.map((d) => {
    const w = d.label.length * px, x = d.at * width, left = Math.max(0, Math.min(width - w, x - w / 2));
    const side = ([next, next === "over" ? "under" : "over"] as const).find((s) => left >= ends[s] + 6) ?? null;
    if (side) { ends[side] = left + w; next = side === "over" ? "under" : "over"; }
    return { id: d.id, x, label: d.label, side };
  });
}
