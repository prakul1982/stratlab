import { useId, useRef, type ReactNode } from "react";
import { SectionControls, useSectionFrame } from "../Section";

/** A titled box (Box) the reader can close to its title and move among the boxes beside it, both kept for them (kit/Section). `name`: what it is kept under and read out as. */
export function KeptBox({ name, title, note, tools, children, id, testId }: { name: string; title?: ReactNode; note?: ReactNode; tools?: ReactNode; children: ReactNode; id: string; testId?: string }) {
  const el = useRef<HTMLElement>(null), hid = useId(), frame = useSectionFrame(el, { id, title: name });
  return (
    <section ref={el} className="kb-card" aria-label={name} data-testid={testId} data-section={frame.on ? frame.key ?? undefined : undefined}>
      <header className="kb-head"><h2 id={hid}>{note ? <><span>{title ?? name}</span> <small>{note}</small></> : title ?? name}</h2><div className="kb-tools kb-kept">{frame.open && tools}{frame.on && <SectionControls frame={{ ...frame, headingId: hid }} />}</div></header>
      {frame.open && children}
    </section>);
}
