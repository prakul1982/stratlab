import { useId, useRef, useState, type ReactNode } from "react";
import { Download } from "../IconsLite";
import { usePopover } from "./Dialog";

/** rel219 (the owner, 24 Dec: "streamline it", "give the same option for download in company too"): every file of a theme or a company behind one
 * Download button. The rows are the files' own buttons, kept in the page while the menu is closed, so a file being made carries on and its
 * progress is there when the menu is opened again; what a file says (its wait, its plan) stands under the rows. */
export function DownloadMenu({ label, testId, busy, wide, children }: { label: string; testId: string; busy?: boolean; /** four files: two by two where there is room */ wide?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null), trigger = useRef<HTMLButtonElement>(null), panel = useRef<HTMLDivElement>(null);
  const id = useId();
  usePopover(open, setOpen, trigger, panel, { outside: box });
  return (
    <div className="more-menu" ref={box} data-testid={testId}>
      <button type="button" ref={trigger} className="btn quiet sm" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <Download size={16} />{busy ? "Making your file…" : "Download"}<span className="more-caret" aria-hidden="true" /></button>
      <div className={`more-pop dl-pop${wide ? " wide" : ""}`} role="group" aria-label={label} id={id} ref={panel} hidden={!open}>{children}</div>
    </div>
  );
}

const PIC = {
  slides: <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M12 16v4M8 20h8M8 12V9M12 12V7.5M16 12v-2" /></>,
  guide: <><path d="M12 6.5C10 5 7 4.5 3.5 4.7V18c3.5-.2 6.5.3 8.5 1.8 2-1.5 5-2 8.5-1.8V4.7C17 4.5 14 5 12 6.5z" /><path d="M12 6.5v13.3" /></>,
  sheet: <><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M4 9.5h16M4 14.5h16M10 4v16" /></>,
  list: <><path d="M9 6.5h11M9 12h11M9 17.5h11" /><path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" /></>,
};

/** Release 230 (the owner, 25 Dec: "make a proper capsule for the industry guide explaining what it do and all same for slides"): one file of the
 * menu as a card: its picture, its name, what is inside and who it is for, then a button a format. What a file says while it is made, or why it
 * is not on the plan, stands under its own buttons. */
export function DownloadCard({ icon, title, tag, about, children }: { icon: keyof typeof PIC; title: string; tag?: string; about: string; children: ReactNode }) {
  return (
    <section className="dl-card" aria-label={title}>
      <span className="dl-pic" aria-hidden="true"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{PIC[icon]}</svg></span>
      <div className="dl-words"><p className="dl-name">{title}{tag && <span className="dl-tag">{tag}</span>}</p><p className="dl-about">{about}</p></div>
      <div className="dl-formats">{children}</div>
    </section>
  );
}
