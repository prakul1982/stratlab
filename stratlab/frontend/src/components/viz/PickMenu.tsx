import { useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { usePopover } from "../kit/Dialog";
import type { PickOption } from "./FilterBar";
import "./scatter.css";

/** A filter that takes several choices (or one, with what it means in words): the same drop-down look as Pick, saying what is picked; it opens a short list of
 * boxes under it with the filter's explanation on top. Closes on a press outside or Escape. */
export function PickMenu({ label, options, on, onToggle, onClear, any = "Any", usual, noun, help, single, children, testId }: {
  label: string; options: PickOption[]; on: string[]; onToggle: (v: string) => void; onClear?: () => void; /** what nothing picked is called */ any?: string; /** what is picked when nothing is changed: said as `any`, not marked */ usual?: string[];
  /** the plural for a count ("sectors") */ noun: string; help?: ReactNode; /** one choice at a time */ single?: boolean; /** more controls that belong to this filter */ children?: ReactNode; testId?: string }) {
  const [open, setOpen] = useState(false);
  const btn = useRef<HTMLButtonElement>(null), panel = useRef<HTMLDivElement>(null);
  const id = useId();
  usePopover(open, setOpen, btn, panel);
  // a list opened near the right edge is moved left by what would run off the screen (on a phone it stood 35px outside)
  useLayoutEffect(() => {
    const el = panel.current;
    if (!open || !el) return;
    const over = el.getBoundingClientRect().right - (document.documentElement.clientWidth - 12);
    if (over > 0) el.style.left = `${-Math.ceil(over)}px`;
  }, [open]);
  const picked = options.filter((o) => on.includes(o.value)), asUsual = !!usual && usual.length === picked.length && picked.every((o) => usual.includes(o.value));
  const text = !picked.length || asUsual ? any : picked.length === 1 ? picked[0].label.replace(/ \(.*\)$/, "") : `${picked.length} ${noun}`;
  return (
    <span className="viz-menu">
      <button ref={btn} type="button" className="viz-pick" data-on={picked.length && !asUsual ? "" : undefined} aria-haspopup="dialog" aria-expanded={open} aria-controls={open ? id : undefined} onClick={() => setOpen((o) => !o)} data-testid={testId}>
        <span className="viz-pick-k">{label}</span><span className="viz-pick-v">{text}</span>
        <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
      </button>
      {open && (
        <div className="viz-menu-panel" id={id} ref={panel} role="dialog" aria-label={label}>
          {help && <p className="k-note">{help}</p>}
          <div className="viz-menu-list" role={single ? "radiogroup" : "group"} aria-label={label}>
            {single && <label><input type="radio" name={id} checked={!picked.length} onChange={() => onClear?.()} />{any}</label>}
            {options.map((o) => <label key={o.value}><input type={single ? "radio" : "checkbox"} name={single ? id : undefined} checked={on.includes(o.value)} onChange={() => onToggle(o.value)} />{o.label}</label>)}
          </div>
          {children}
          {!single && onClear && picked.length > 0 && <button type="button" className="viz-reset" onClick={onClear}>Clear</button>}
        </div>)}
    </span>
  );
}
