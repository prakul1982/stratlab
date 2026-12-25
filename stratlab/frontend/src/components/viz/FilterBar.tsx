import type { ReactNode } from "react";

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

/** A page's filters in one row over its picture: they act on the picture and the table together. `count`: how much is left ("84 of 500 companies"). `end`: what
 * the page does with the result (save, alert, download). */
export function FilterBar({ label = "Filters", children, count, changed = 0, onReset, end }: { label?: string; children: ReactNode; count?: ReactNode; changed?: number; onReset?: () => void; end?: ReactNode }) {
  return (
    <div className="viz-filters" role="group" aria-label={label} data-testid="filter-bar">
      {children}
      {onReset && changed > 0 && <button type="button" className="viz-reset" onClick={onReset}>Reset</button>}
      {(count || end) && <span className="viz-filters-end">{count && <span className="k-note" role="status">{count}</span>}{end}</span>}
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
