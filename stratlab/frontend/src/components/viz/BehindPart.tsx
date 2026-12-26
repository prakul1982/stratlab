import { useContext, useMemo, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { CardBar, PartBar } from "../kit/barSlot";
import "./behind-part.css";

/** What a part under the picture holds (Behind): its table, and what the figures are under it; its controls stand on the part's title line. The part's own name is its
 * title, so this has none; `label` names it for a screen reader. A card put in whole gives that line its (i) and its links (kit CardHead), unless its title says more
 * than the part's name does or it is one of several (`titled`). */
export function BehindPart({ label, tools, info, titled, stale, children, testId }: { label: string; titled?: boolean; /** its figures are being read again: dimmed until they come */ stale?: boolean; tools?: ReactNode; info?: ReactNode; children: ReactNode; testId?: string }) {
  const bar = useContext(PartBar), owner = useRef(""), cards = useMemo(() => (bar && !titled ? { ...bar, owner } : null), [bar, titled]);
  return (
    // the parts inside are never folded or moved on their own: the row is what opens and shuts
    <div className={`behind-part${stale ? " is-stale" : ""}`} role="group" aria-label={label} data-testid={testId} data-arrange="off" data-titled={titled ? "" : undefined}>
      {tools && (bar ? bar.tools && createPortal(<div className="behind-tools">{tools}</div>, bar.tools) : <div className="behind-tools">{tools}</div>)}
      <CardBar.Provider value={cards}>{children}</CardBar.Provider>
      {info && <p className="k-note">{info}</p>}
    </div>
  );
}
/** The last word at a page's foot: how the page's figures are made, a line for each. */
export function HowMade({ children }: { children: ReactNode }) { return <div className="behind-part behind-made">{children}</div>; }
