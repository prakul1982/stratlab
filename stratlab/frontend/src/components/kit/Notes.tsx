import type { ReactNode } from "react";

/** The long qualifiers under a table or a card, one short sentence or two each, in the page's small muted type, so a figure's caveat is read as a note, not a wall of bullets.
 * One note is a plain line; two or more are a list, without numbers (the owner, 30 Dec 2026; they were numbered since 29 Oct, which made a lone note "1."). `start`: a page whose
 * sentences name a note by its number keeps the numbers. */
export function Notes({ items, label = "Notes", start, testId }: { items: ReactNode[]; label?: string; start?: number; testId?: string }) {
  const shown = items.filter((x) => x != null && x !== false && x !== "");
  if (!shown.length) return null;
  if (shown.length === 1 && start == null) return <p className="k-note" role="note" aria-label={label} data-testid={testId}>{shown[0]}</p>;
  const List = start == null ? "ul" : "ol";
  return <List className="k-notes" aria-label={label} {...(start == null ? {} : { start })} data-testid={testId}>{shown.map((x, i) => <li key={i}>{x}</li>)}</List>;
}
