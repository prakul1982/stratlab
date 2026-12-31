/** What a result's prices say about a business split off inside its dates: the server's own words (backend app/demergers.py, one rule for
 *  every test), shown beside the headline on every page that shows a result. "warn": the drop may still count as a loss, or the result was
 *  saved before StratLab adjusted for it. */
export interface DemergerSaid { tone: "info" | "warn"; text: string }

export function DemergerNote({ note, className }: { note?: DemergerSaid | null; className?: string }) {
  if (!note?.text) return null;
  return <p className={className ?? `k-note${note.tone === "warn" ? " k-warn-text" : ""}`} data-testid="demerger-note">{note.text}</p>;
}

/** On the market's pages (every company at its move): said once, under how the figures are made. */
export const DEMERGER_LINE = "When a company splits off a business, its earlier prices are set level with the first price after the split, so the value that moved to the new company isn't counted as a fall. Where that first price can't be read, no change is shown across that day.";

/** The same in a row of a table of results, only where the figures may still carry the loss; the whole sentence is on the result itself. */
export function DemergerFlag({ note }: { note?: DemergerSaid | null }) {
  return note?.tone === "warn" ? <span className="k-note k-warn-text" data-testid="demerger-flag" title={note.text}>A demerger may count as a loss here</span> : null;
}
