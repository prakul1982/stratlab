import type { Column } from "../kit";
import { PickMany } from "./PickMany";

/** Which columns a table shows, as one choice kept with the page's others: the keys changed from the page's own set ("cap,sector"), "" for the page's own.
 * `extra`: the columns there to be added, off until picked. */
const flipped = (value: string) => new Set(value.split(",").filter(Boolean));
export function shownColumns<R>(all: Column<R>[], value: string, extra: readonly string[] = []): Column<R>[] {
  const f = flipped(value);
  return all.filter((c) => c.rowHeader || c.action || c.csvOnly || (extra.includes(c.key) ? f.has(c.key) : !f.has(c.key)));
}

/** The drop-down that picks a table's columns ("Columns: 7 of 9"): a tick a column; the one that names the row always stays. The download has what is shown. */
export function ColumnPick<R>({ all, value, onChange, extra = [] }: { all: Column<R>[]; value: string; onChange: (v: string) => void; extra?: readonly string[] }) {
  const free = all.filter((c) => !c.rowHeader && !c.action && !c.csvOnly), f = flipped(value), on = (k: string) => (extra.includes(k) ? f.has(k) : !f.has(k));
  return <PickMany whole label="Columns" testId="column-pick" on={free.filter((c) => on(c.key)).map((c) => c.key)}
    options={free.map((c) => ({ value: c.key, label: typeof c.header === "string" ? c.header : c.cardLabel ?? c.csvHeader ?? c.key }))}
    onChange={(now) => onChange(free.map((c) => c.key).filter((k) => now.includes(k) === extra.includes(k)).join(","))} />;
}
