import { useId, useRef, useState, type ReactNode } from "react";
import { Download } from "../IconsLite";
import { usePopover } from "./Dialog";

/** rel219 (the owner, 24 Dec: "streamline it", "give the same option for download in company too"): every file of a theme or a company behind one
 * Download button. The rows are the files' own buttons, kept in the page while the menu is closed, so a file being made carries on and its
 * progress is there when the menu is opened again; what a file says (its wait, its plan) stands under the rows. */
export function DownloadMenu({ label, testId, busy, children }: { label: string; testId: string; busy?: boolean; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null), trigger = useRef<HTMLButtonElement>(null), panel = useRef<HTMLDivElement>(null);
  const id = useId();
  usePopover(open, setOpen, trigger, panel, { outside: box });
  return (
    <div className="more-menu" ref={box} data-testid={testId}>
      <button type="button" ref={trigger} className="btn quiet sm" aria-expanded={open} aria-controls={id} onClick={() => setOpen(!open)}>
        <Download size={16} />{busy ? "Making your file…" : "Download"}<span className="more-caret" aria-hidden="true" /></button>
      <div className="more-pop dl-pop" role="group" aria-label={label} id={id} ref={panel} hidden={!open}>{children}</div>
    </div>
  );
}
