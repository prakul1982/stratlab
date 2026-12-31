import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { saysAny } from "./chips";
import type { PickOption } from "./FilterBar";

/** Several choices at once from one drop-down that looks like the others in its row: "Sectors: All", "Sectors: Banks", "Sectors: 3". `on` empty means all of them.
 * With `whole` it is a table's columns: the count of those shown. */
export function PickMany({ label, all = "All", options, on, onChange, disabled, testId, whole }: { label: string; all?: string; options: PickOption[]; on: string[]; onChange: (on: string[]) => void;
  disabled?: boolean; testId?: string; whole?: boolean }) {
  const box = useRef<HTMLDetailsElement>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!open) return;
    const away = (e: Event) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); box.current?.querySelector("summary")?.focus(); } };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc); };
  }, [open]);
  // the list stays on the screen: one that would pass its right edge is drawn that much further left
  const pop = useRef<HTMLDivElement>(null);
  const [shift, setShift] = useState<number | null>(null);
  useLayoutEffect(() => {
    if (!open || !pop.current || !box.current) { setShift(null); return; }
    // 12px inside the screen on either side: a box lined up with its button's right edge ran off the left of a phone (Release 246)
    const r = pop.current.getBoundingClientRect(), at = Math.max(12, Math.min(r.left, document.documentElement.clientWidth - 12 - r.width));
    setShift(Math.abs(at - r.left) < 1 ? null : at - box.current.getBoundingClientRect().left);
  }, [open]);
  const picked = options.filter((o) => on.includes(o.value));
  const said = whole ? `${picked.length} of ${options.length}` : !picked.length ? all : picked.length === 1 ? picked[0].label : String(picked.length);
  const toggle = (v: string) => onChange(on.includes(v) ? on.filter((x) => x !== v) : options.map((o) => o.value).filter((x) => x === v || on.includes(x)));
  const mark = <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
  if (disabled) return <span className="viz-pick" data-any={saysAny(all)} data-off="" data-testid={testId}><span className="viz-pick-k">{label}</span><span className="viz-pick-v">{all}</span>{mark}</span>;
  return (
    <details ref={box} className="viz-many" open={open} onToggle={(e) => setOpen((e.currentTarget as HTMLDetailsElement).open)} data-testid={testId}>
      <summary className="viz-pick" data-any={saysAny(said)} data-on={!whole && picked.length ? "" : undefined} aria-label={`${label}: ${said}`}>
        <span className="viz-pick-k">{label}</span><span className="viz-pick-v">{said}</span>
        {mark}
      </summary>
      <div ref={pop} className="viz-many-pop" style={shift != null ? { left: shift, right: "auto" } : undefined} role="group" aria-label={label}>
        {!whole && picked.length > 0 && <button type="button" className="viz-reset" onClick={() => onChange([])}>Show all</button>}
        {options.map((o) => <label key={o.value} className="k-check"><input type="checkbox" checked={on.includes(o.value)} onChange={() => toggle(o.value)} />{o.label}</label>)}
      </div>
    </details>
  );
}

/** A box that keeps only the companies whose name or symbol holds what is typed, in the picture and the table. */
export function FindBox({ value, onChange, label = "Find a company", testId, aside }: { value: string; onChange: (v: string) => void; label?: string; testId?: string;
  /** not the page's main job (words in the briefs of past days): on a phone it waits with the other filters while it is empty, so the row stays one row */ aside?: boolean }) {
  return (
    <label className="viz-find" data-aside={aside ? (value ? "set" : "") : undefined}>
      <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" /><path d="M16 16l4.5 4.5" /></svg>
      <input type="search" aria-label={label} placeholder={label} value={value} maxLength={40} onChange={(e) => onChange(e.target.value)} data-testid={testId} />
    </label>
  );
}
