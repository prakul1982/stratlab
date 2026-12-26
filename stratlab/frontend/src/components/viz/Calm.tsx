import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Bell } from "../Icons";
import { PageHeader } from "../kit";
import "./calm.css";

/** A page's head by the calm rule (the owner, 26 Dec): the title says what the page found, on one line, with the page's own buttons at the right end of it. */
export function CalmHead({ children, label, ...head }: ComponentProps<typeof PageHeader> & { children?: ReactNode; /** the page's name, beside its headline for a screen reader */ label?: string }) {
  return <div className="viz-title calm-head" data-page-name={label}><PageHeader {...head} />{children && <div className="calm-actions">{children}</div>}</div>;
}

/** A button that opens a small box right under it: an alert's settings, a name to save under. Escape or a press outside closes it. */
export function PopButton({ label, text, icon, on, children, wide, testId, filled, disabled, at }: { /** the button's words */ text: ReactNode; /** the box's own name */ label: string; icon?: ReactNode;
  /** something in it is set */ on?: boolean; children: ReactNode; wide?: boolean | "form"; /* a form of three fields a line */ testId?: string; /** the page's one filled button (Save) */ filled?: boolean;
  /** the page isn't ready for it yet */ disabled?: boolean; /** the page opens and shuts it itself (a file was read: shut) */ at?: [boolean, (open: boolean) => void] }) {
  const own = useState(false), [open, setOpen] = at ?? own, root = useRef<HTMLDivElement>(null), id = useId();
  useEffect(() => {
    if (!open) return;
    const out = (e: Event) => { const t = e.target as Element; if (!root.current?.contains(t) && !t.closest?.("[role=dialog],[role=tooltip],[role=listbox]")) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented /* a note open inside it shut first */) { setOpen(false); root.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key); };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="pop" ref={root}>
      <button type="button" className="viz-pick pop-btn" aria-expanded={open} aria-controls={id} data-on={on ? "" : undefined} data-filled={filled ? "" : undefined} data-testid={testId} disabled={disabled} onClick={() => setOpen(!open)}>{icon}{text}</button>
      {open && <div className="pop-box" id={id} role="group" aria-label={label} data-wide={wide === true ? "" : wide || undefined}>{children}</div>}
    </div>
  );
}

/** The bell at the end of a page's title: what is on in its own words, its settings under it. */
export function AlertPop({ text, on, children, label = "Alert settings", testId = "page-alert" }: { text: string; on: boolean; children: ReactNode; label?: string; testId?: string }) {
  return <PopButton label={label} text={text} on={on} icon={<Bell size={16} />} testId={testId}>{children}</PopButton>;
}
