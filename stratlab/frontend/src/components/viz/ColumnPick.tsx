import { useEffect, useId, useRef, useState } from "react";
import type { Column } from "../kit";

/** Which columns a table shows, as one choice kept with the page's others: the keys changed from the page's own set ("cap,sector"), "" for the page's own.
 * `extra`: the columns there to be added, off until picked. */
const flipped = (value: string) => new Set(value.split(",").filter(Boolean));
export function shownColumns<R>(all: Column<R>[], value: string, extra: readonly string[] = []): Column<R>[] {
  const f = flipped(value);
  return all.filter((c) => c.rowHeader || c.action || c.csvOnly || (extra.includes(c.key) ? f.has(c.key) : !f.has(c.key)));
}

/** The drop-down that picks a table's columns ("Columns: 7 of 9"): a tick a column; the one that names the row always stays. The download has what is shown. */
export function ColumnPick<R>({ all, value, onChange, extra = [] }: { all: Column<R>[]; value: string; onChange: (v: string) => void; extra?: readonly string[] }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null), id = useId();
  useEffect(() => {
    if (!open) return;
    const out = (e: Event) => { if (!root.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); root.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key); };
  }, [open]);
  const free = all.filter((c) => !c.rowHeader && !c.action && !c.csvOnly), f = flipped(value), on = (k: string) => (extra.includes(k) ? f.has(k) : !f.has(k));
  const name = (c: Column<R>) => (typeof c.header === "string" ? c.header : c.cardLabel ?? c.csvHeader ?? c.key);
  const toggle = (k: string) => { const n = new Set(f); if (n.has(k)) n.delete(k); else n.add(k); onChange([...n].join(",")); };
  const fixed = all.filter((c) => c.rowHeader && !c.csvOnly).length;
  return (
    <div className="viz-cols" ref={root}>
      <button type="button" className="viz-pick" aria-expanded={open} aria-controls={id} data-on={value ? "" : undefined} data-testid="column-pick" onClick={() => setOpen((o) => !o)}>
        <span className="viz-pick-k">Columns</span><span className="viz-pick-v">{free.filter((c) => on(c.key)).length + fixed} of {free.length + fixed}</span>
        <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      {open && <div className="viz-cols-list" id={id} role="group" aria-label="Columns of the table">{free.map((c) => (
        <label key={c.key}><input type="checkbox" checked={on(c.key)} onChange={() => toggle(c.key)} />{name(c)}</label>))}</div>}
    </div>
  );
}
