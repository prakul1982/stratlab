import { useEffect, useId, useLayoutEffect, useRef, useState, type ComponentProps, type ReactNode } from "react";
import { Bell } from "../Icons";
import { keepOnPage } from "../../lib/keepInView";
import { shortTitle } from "../../lib/calmHead";
import { PageHeader } from "../kit";
import "./title.css";
import "./calm.css";

/** A page's head by the calm rule (the owner, 26 Dec): the title says what the page found, on one line, with the page's own buttons at the right end of it. */
export function CalmHead({ children, label, ...head }: ComponentProps<typeof PageHeader> & { children?: ReactNode; /** the page's name, beside its headline for a screen reader */ label?: string }) {
  // the page's name stands where its headline will be: a phone keeps two lines for it, so the page doesn't move when the figures come
  const wait = !!label && head.title === label && (head.asOfPending ?? ("asOf" in head && head.asOf === undefined));
  return <div className="viz-title calm-head" data-page-name={label} data-short={shortTitle(head.title) ? "" : undefined} data-wait={wait ? "" : undefined}><PageHeader infoAtTitle {...head} />{children && <div className="calm-actions">{children}</div>}</div>;
}

/** A button that opens a small box right under it: an alert's settings, a name to save under. Escape or a press outside closes it. */
export function PopButton({ label, text, icon, on, children, wide, testId, filled, disabled, at, value, keep }: { /** the button's words */ text: ReactNode; /** the box's own name */ label: string; icon?: ReactNode;
  /** something in it is set */ on?: boolean; children: ReactNode; wide?: boolean | "form"; /* a form of three fields a line */ testId?: string; /** the page's one filled button (Save) */ filled?: boolean;
  /** the page isn't ready for it yet */ disabled?: boolean; /** the page opens and shuts it itself (a file was read: shut) */ at?: [boolean, (open: boolean) => void];
  /** in a row of filters: what it stands at, said beside its name as a drop-down does ("Tax already paid ₹86,273") */ value?: ReactNode; /** what is in it stays as it was while it is shut (an answer the reader got there) */ keep?: boolean }) {
  const own = useState(false), [open, setOpen] = at ?? own, root = useRef<HTMLDivElement>(null), box = useRef<HTMLDivElement>(null), id = useId();
  useLayoutEffect(() => { if (open) keepOnPage(box.current); }, [open]);
  useEffect(() => {
    if (!open) return;
    const out = (e: Event) => { const t = e.target as Element; if (!root.current?.contains(t) && !t.closest?.("[role=dialog],[role=tooltip],[role=listbox]")) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented /* a note open inside it shut first */) { setOpen(false); root.current?.querySelector("button")?.focus(); } };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key); };
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="pop" ref={root}>
      <button type="button" className="viz-pick pop-btn" aria-expanded={open} aria-controls={id} data-on={on ? "" : undefined} data-filled={filled ? "" : undefined} data-testid={testId} disabled={disabled} onClick={() => setOpen(!open)}>{value == null ? <>{icon}{text}</> : <><span className="viz-pick-k">{text}</span><span className="viz-pick-v">{value}</span>
        <svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg></>}</button>
      {(open || keep) && <div ref={box} className="pop-box" hidden={!open} id={id} role="group" aria-label={label} data-wide={wide === true ? "" : wide || undefined}>{children}</div>}
    </div>
  );
}

/** The bell at the end of a page's title: what is on in its own words, its settings under it. */
export function AlertPop({ text, on, children, label = "Alert settings", testId = "page-alert" }: { text: string; on: boolean; children: ReactNode; label?: string; testId?: string }) {
  return <PopButton label={label} text={text} on={on} icon={<Bell size={16} />} testId={testId}>{children}</PopButton>;
}
