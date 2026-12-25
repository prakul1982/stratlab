import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Bell } from "../Icons";
import { PageHeader } from "../kit";
import "./calm.css";

/** A page's head by the calm rule (the owner, 26 Dec): the title says what the page found, on one line, with the page's own buttons at the right end of it. */
export function CalmHead({ children, label, ...head }: ComponentProps<typeof PageHeader> & { children?: ReactNode; /** the page's name, beside its headline for a screen reader */ label?: string }) {
  return <div className="viz-title calm-head" data-page-name={label}><PageHeader {...head} />{children && <div className="calm-actions">{children}</div>}</div>;
}

/** A button that opens a small box right under it: more filters, an alert's settings, a name to save under. Escape or a press outside closes it. */
export function PopButton({ label, text, icon, on, children, wide, testId }: { /** the button's words */ text: ReactNode; /** the box's own name */ label: string; icon?: ReactNode;
  /** something in it is set */ on?: boolean; children: ReactNode; wide?: boolean; testId?: string }) {
  const [open, setOpen] = useState(false), root = useRef<HTMLDivElement>(null), id = useId();
  useEffect(() => {
    if (!open) return;
    const out = (e: Event) => { const t = e.target as Element; if (!root.current?.contains(t) && !t.closest?.("[role=dialog],[role=tooltip],[role=listbox]")) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); root.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key); };
  }, [open]);
  return (
    <div className="pop" ref={root}>
      <button type="button" className="viz-pick pop-btn" aria-expanded={open} aria-controls={id} data-on={on ? "" : undefined} data-testid={testId} onClick={() => setOpen((o) => !o)}>{icon}{text}</button>
      {open && <div className="pop-box" id={id} role="group" aria-label={label} data-wide={wide ? "" : undefined}>{children}</div>}
    </div>
  );
}

/** The bell at the end of a page's title: what is on in its own words, its settings under it. */
export function AlertPop({ text, on, children, label = "Alert settings", testId = "page-alert" }: { text: string; on: boolean; children: ReactNode; label?: string; testId?: string }) {
  return <PopButton label={label} text={text} on={on} icon={<Bell size={16} />} testId={testId}>{children}</PopButton>;
}

/** The filters used less, behind one button at the end of the row, grouped by subject; it says how many of them are set. */
export function MoreFilters({ set, children }: { set: number; children: ReactNode }) {
  return <PopButton wide label="More filters" text={set ? `More filters, ${set} set` : "More filters"} on={set > 0} testId="more-filters">{children}</PopButton>;
}
export function MoreGroup({ title, children }: { title: string; children: ReactNode }) {
  return <fieldset className="more-group"><legend>{title}</legend>{children}</fieldset>;
}

export interface SetChip { key: string; text: string; clear: () => void }
/** Every filter that is set, wherever it was set, a chip each with a cross; one Reset after them. Nothing when none is. */
export function SetChips({ chips, onReset }: { chips: (SetChip | null | false | undefined | "")[]; onReset: () => void }) {
  const list = chips.filter(Boolean) as SetChip[];
  if (!list.length) return null;
  return (
    <div className="set-chips" role="group" aria-label="Filters set" data-testid="set-chips">
      {list.map((c) => <button key={c.key} type="button" onClick={c.clear} aria-label={`Remove ${c.text}`}>{c.text}<svg width="9" height="9" viewBox="0 0 9 9" aria-hidden="true"><path d="M1 1l7 7M8 1L1 8" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg></button>)}
      <button type="button" className="viz-reset" onClick={onReset}>Reset</button>
    </div>
  );
}
