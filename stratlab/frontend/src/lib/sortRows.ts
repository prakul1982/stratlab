/* A list of outlined rows keeps the sorting its table had: the ways it can be put in order, by the words of a column. Pure. */
export interface SortWay<R> { value: string; label: string; of: (r: R) => string | number | null | undefined; /** the largest or the latest first */ down?: boolean }
/** The rows in the way picked ("" or an unknown one: as they came). What has no value stands last, whichever way. */
export function sortRows<R>(rows: readonly R[], ways: readonly SortWay<R>[], picked: string): R[] {
  const way = ways.find((w) => w.value === picked);
  if (!way) return [...rows];
  const none = (v: unknown) => v == null || v === "";
  return rows.map((r, i) => ({ r, i, v: way.of(r) })).sort((a, b) => {
    if (none(a.v) || none(b.v)) return Number(none(a.v)) - Number(none(b.v)) || a.i - b.i;
    const d = typeof a.v === "number" && typeof b.v === "number" ? a.v - b.v : String(a.v).localeCompare(String(b.v), "en-IN", { numeric: true });
    return (way.down ? -d : d) || a.i - b.i;
  }).map((x) => x.r);
}
