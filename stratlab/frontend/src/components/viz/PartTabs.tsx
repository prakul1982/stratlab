import { useRef, type KeyboardEvent } from "react";
import "./parttabs.css";

export interface PartTab { value: string; label: string; /** the same on a phone, so every tab stays in view */ short?: string }

/** The parts of one view, one at a time, as words on a line with the open one underlined (a company's Overview, its filings). All of them are always in view: on a phone each has its
 * short name. The part itself is the page's: give it `id={partId(...)}` and role "tabpanel". */
export function PartTabs({ label, value, onChange, items, id }: { label: string; value: string; onChange: (v: string) => void; items: PartTab[]; /** names the tabs and their parts */ id: string }) {
  const list = useRef<HTMLDivElement>(null);
  const key = (e: KeyboardEvent) => {
    const i = items.findIndex((t) => t.value === value), to = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : null;
    if (to == null) return;
    e.preventDefault();
    const next = (to + items.length) % items.length;
    onChange(items[next].value);
    (list.current?.children[next] as HTMLElement | undefined)?.focus();
  };
  return (
    <div className="viz-parts" role="tablist" aria-label={label} ref={list} onKeyDown={key} data-testid={`${id}-tabs`}>
      {items.map((t) => (
        <button key={t.value} type="button" role="tab" id={`${id}-tab-${t.value}`} aria-selected={t.value === value} aria-controls={t.value === value ? `${id}-part` : undefined} tabIndex={t.value === value ? 0 : -1}
          aria-label={t.short ? t.label : undefined} onClick={() => onChange(t.value)}>{t.short ? <><span className="viz-parts-l">{t.label}</span><span className="viz-parts-s" aria-hidden="true">{t.short}</span></> : t.label}</button>))}
    </div>
  );
}
/** What the open part carries, so a screen reader ties it to its tab. */
export const partProps = (id: string, value: string) => ({ role: "tabpanel", id: `${id}-part`, "aria-labelledby": `${id}-tab-${value}` });
