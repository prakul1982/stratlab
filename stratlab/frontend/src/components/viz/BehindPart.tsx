import type { ReactNode } from "react";
import "./behind-part.css";

/** What a closed row holds once it is opened (Behind): its controls on one line, its table, and what the figures are under it. The row's own name is its title, so
 * the part has none; `label` names it for a screen reader. A card put in whole keeps its (i) and its links and its title is for a screen reader alone, unless the title
 * says more than the row's name does (`titled`: the session, the group). */
export function BehindPart({ label, tools, info, titled, stale, children, testId }: { label: string; titled?: boolean; /** its figures are being read again: dimmed until they come */ stale?: boolean; tools?: ReactNode; info?: ReactNode; children: ReactNode; testId?: string }) {
  return (
    // the parts inside are never folded or moved on their own: the row is what opens and shuts
    <div className={`behind-part${stale ? " is-stale" : ""}`} role="group" aria-label={label} data-testid={testId} data-arrange="off" data-titled={titled ? "" : undefined}>
      {tools && <div className="behind-tools">{tools}</div>}
      {children}
      {info && <p className="k-note">{info}</p>}
    </div>
  );
}
/** The closed card's last row: how the page's figures are made, a line for each. */
export function HowMade({ children }: { children: ReactNode }) { return <div className="behind-part behind-made">{children}</div>; }
