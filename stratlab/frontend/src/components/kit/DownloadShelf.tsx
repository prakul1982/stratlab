import { createContext, useContext, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import "./downloads.css";

/** The files of a theme or a company, on the page itself (Release 231, the owner, 25 Dec: "how would I know there is a theme guide unless I click on
 * download?"; then "in a box like before, just don't keep very big font or very bold"): a small box a file, a line on what it holds, and its
 * formats as buttons of one size. What a file says for all of them (the month's count, a file being made) stands under the row (`dl-row`). */
export function DownloadShelf({ label, testId, children }: { label: string; testId: string; children: ReactNode }) {
  const [line, setLine] = useState<HTMLElement | null>(null);
  return <div className="dl-shelf" role="group" aria-label={label} data-testid={testId}><NoteLine.Provider value={line}>{children}</NoteLine.Provider><div className="dl-note" ref={setLine} /></div>;
}

/** the line under the row of cards, once the shelf is on the page */
const NoteLine = createContext<HTMLElement | null>(null);

/** What a file says while it is being made, or why it can't be: on a line of its own under the row of cards, never among a card's
 * buttons, where it squeezed the card's words and was drawn over them (26 Dec), nor in the card, which stretched the others beside it.
 * Outside a shelf it stands where it is written. */
export function DownloadNote({ children }: { children: ReactNode }) {
  const line = useContext(NoteLine);
  return line ? createPortal(children, line) : <>{children}</>;
}
