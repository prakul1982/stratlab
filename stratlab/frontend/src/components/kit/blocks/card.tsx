import type { ReactNode } from "react";
import type { Tint } from "./icons";

/* The two plainest blocks, a card and a tag, on their own: a public page that draws only these downloads only these (vite.config.ts "card"). */
export function Tag({ children, tint = "grey" }: { children: ReactNode; tint?: Tint }) { return <span className="kb-tag" data-tint={tint}>{children}</span>; }

/** An outlined card on the page with its title line: name, a small count or date beside it, its own controls at the right end. */
export function Box({ title, note, tools, children, id, testId, on, label }: { title?: ReactNode; note?: ReactNode; tools?: ReactNode; children: ReactNode; id?: string; testId?: string; /** the main one of its row: a blue outline */ on?: boolean; label?: string }) {
  return (
    <section className="kb-card" id={id} data-testid={testId} data-on={on ? "" : undefined} aria-label={label ?? (typeof title === "string" ? title : undefined)}>
      {(title || tools) && <header className="kb-head"><h2>{note ? <><span>{title}</span> <small>{note}</small></> : title}</h2>{tools && <div className="kb-tools">{tools}</div>}</header>}
      {children}
    </section>);
}
