import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { moreFiltersLabel, type FilterChip } from "./chips";

export interface PickOption { value: string; label: string; /** options under one heading */ group?: string }

/** One filter or view choice, as a drop-down that says its own name and what it stands at ("Size: Large"), marked when it isn't at its default. */
export function Pick({ label, value, options, onChange, fallback, testId, disabled }: { label: string; value: string; options: PickOption[]; onChange: (v: string) => void;
  /** the default's value: anything else is marked as changed */ fallback?: string; testId?: string; /** the plan or the page doesn't offer it now */ disabled?: boolean }) {
  const now = options.find((o) => o.value === value) ?? options[0];
  const groups = [...new Set(options.map((o) => o.group ?? ""))];
  const opt = (o: PickOption) => <option key={o.value} value={o.value}>{o.label}</option>;
  return (
    <label className="viz-pick" data-on={fallback !== undefined && value !== fallback ? "" : undefined} data-off={disabled ? "" : undefined}>
      <span className="viz-pick-k">{label}</span><span className="viz-pick-v" aria-hidden="true">{now?.label}</span>
      <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      <select aria-label={label} value={now?.value} disabled={disabled} onChange={(e) => onChange(e.target.value)} data-testid={testId}>
        {groups.map((g) => (g ? <optgroup key={g} label={g}>{options.filter((o) => o.group === g).map(opt)}</optgroup> : options.filter((o) => !o.group).map(opt)))}
      </select>
    </label>
  );
}

/** The filters behind "More filters", under the subject they belong to. */
export interface MoreGroup { name: string; children: ReactNode }

/** A page's filters in one row over its picture: they act on the picture and the table together. `count`: how much is left ("84 of 500 companies"). `end`: what
 * the page does with the result (save, alert, download).
 * The calm rule: the row holds at most five drop-downs, the ones used most; `more` is the rest, by subject, in a panel one press opens in place under the row, and
 * `moreSet` is how many of those are set. `chips` (filterChips) says every filter that is set, each with its own cross, and one Clear (`onReset`). */
export function FilterBar({ label = "Filters", children, count, changed = 0, onReset, end, more, moreSet, chips }: { label?: string; children: ReactNode; count?: ReactNode; changed?: number; onReset?: () => void; end?: ReactNode;
  more?: MoreGroup[]; moreSet?: number; chips?: FilterChip[] }) {
  const [open, setOpen] = useState(false);
  const id = useId(), btn = useRef<HTMLButtonElement>(null), bar = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    // first in line for Esc, so one press shuts a list that is open in the bar and the next one shuts the panel; another part's Esc is left alone
    const esc = (e: KeyboardEvent) => {
      if (e.key !== "Escape" || e.defaultPrevented || !bar.current || bar.current.querySelector("details[open]")) return;
      const at = document.activeElement;
      if (at && at !== document.body && !bar.current.contains(at)) return;
      setOpen(false); btn.current?.focus();
    };
    document.addEventListener("keydown", esc, true);
    return () => document.removeEventListener("keydown", esc, true);
  }, [open]);
  const row = (
    <>
      {children}
      {more && more.length > 0 && <button ref={btn} type="button" className="viz-more" aria-expanded={open} aria-controls={open ? id : undefined} data-on={moreSet ? "" : undefined} onClick={() => setOpen(!open)}>{moreFiltersLabel(moreSet)}</button>}
      {!chips && onReset && changed > 0 && <button type="button" className="viz-reset" onClick={onReset}>Reset</button>}
      {(count || end) && <span className="viz-filters-end">{count && <span className="k-note" role="status">{count}</span>}{end}</span>}
    </>
  );
  if (!more && !chips) return <div className="viz-filters" role="group" aria-label={label} data-testid="filter-bar">{row}</div>;
  return (
    <div ref={bar} className="viz-bar" role="group" aria-label={label} data-testid="filter-bar">
      <div className="viz-filters">{row}</div>
      {open && more && (
        <div id={id} className="viz-more-panel" role="group" aria-label="More filters" data-testid="more-filters">
          {more.map((g) => <div key={g.name} role="group" aria-label={g.name}><span className="viz-more-n" aria-hidden="true">{g.name}</span><div className="viz-filters">{g.children}</div></div>)}
        </div>)}
      {chips && chips.length > 0 && (
        <ul className="viz-chips" aria-label="Filters set" data-testid="filter-chips">
          {chips.map((c) => (
            <li key={c.label}><span className="viz-chip-t"><span className="viz-pick-k">{c.label}</span> <b>{c.value}</b></span>
              <button type="button" aria-label={`Remove ${c.label}`} title={`Remove ${c.label}`} onClick={c.onRemove}><svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M1 1l8 8M9 1L1 9" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg></button></li>))}
          {onReset && <li className="viz-chips-end"><button type="button" className="viz-reset" onClick={onReset}>Clear</button></li>}
        </ul>)}
    </div>
  );
}

/** A picture's own small controls (what places, sizes and colours its marks), at the end of its title's line. */
export function ViewControls({ children, label = "How the picture is drawn" }: { children: ReactNode; label?: string }) {
  return <div className="viz-controls" role="group" aria-label={label}>{children}</div>;
}

/** The day in one sentence under a page's title, from its own figures. Its place is held while they load, so nothing under it moves. */
export function Lead({ children, testId }: { children: ReactNode; testId?: string }) {
  return <p className="viz-lead" data-testid={testId}>{children}</p>;
}
