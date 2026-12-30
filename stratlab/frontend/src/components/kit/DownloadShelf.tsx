import { createContext, useContext, useEffect, useId, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import "./downloads.css";
import { saysIt, type Said } from "../../lib/sayOnce";

const PIC = {
  slides: <><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M12 16v4M8 20h8M8 12V9M12 12V7.5M16 12v-2" /></>,
  guide: <><path d="M12 6.5C10 5 7 4.5 3.5 4.7V18c3.5-.2 6.5.3 8.5 1.8 2-1.5 5-2 8.5-1.8V4.7C17 4.5 14 5 12 6.5z" /><path d="M12 6.5v13.3" /></>,
  sheet: <><rect x="4" y="4" width="16" height="16" rx="2" /><path d="M4 9.5h16M4 14.5h16M10 4v16" /></>,
  list: <><path d="M9 6.5h11M9 12h11M9 17.5h11" /><path d="M4.5 6.5h.01M4.5 12h.01M4.5 17.5h.01" /></>,
};

/** The files of a theme or a company, on the page itself (Release 231, the owner, 25 Dec: "how would I know there is a theme guide unless I click on
 * download?"; then "in a box like before, just don't keep very big font or very bold"): a small box a file, a line on what it holds, and its
 * formats as buttons of one size. What a file says for all of them (the month's count, a file being made) stands under the row (`dl-row`). */
export function DownloadShelf({ label, testId, children }: { label: string; testId: string; children: ReactNode }) {
  const [line, setLine] = useState<HTMLElement | null>(null);
  const [said, setSaid] = useState<Said>([]);
  const notes = useMemo(() => ({ line, said, setSaid }), [line, said]);
  return <div className="dl-shelf" role="group" aria-label={label} data-testid={testId}><NoteLine.Provider value={notes}>{children}</NoteLine.Provider><div className="dl-note" ref={setLine} /></div>;
}

/** the line under the row of cards, once the shelf is on the page, and what its buttons say there */
const NoteLine = createContext<{ line: HTMLElement | null; said: Said; setSaid: (f: (was: Said) => Said) => void } | null>(null);

/** What a file says (`words`) while it is being made, or why it can't be, and once however many buttons say it (ov252: a company's PDF and
 * PowerPoint both pressed, "being checked" stood twice): on a line of its own under the row of cards, never among a card's
 * buttons, where it squeezed the card's words and was drawn over them (26 Dec), nor in the card, which stretched the others beside it.
 * Outside a shelf it stands where it is written. */
export function DownloadNote({ words, children }: { words: string; children: ReactNode }) {
  const shelf = useContext(NoteLine), me = useId(), setSaid = shelf?.setSaid;
  useEffect(() => {
    if (!setSaid || !words) return;
    setSaid((was) => [...was, [me, words]]);
    return () => setSaid((was) => was.filter(([b]) => b !== me));
  }, [setSaid, me, words]);
  if (!shelf?.line) return <>{children}</>;
  return saysIt(shelf.said, me, words) ? createPortal(children, shelf.line) : null;
}

/** One file's box: its picture, its words and its formats. What it has to say goes under the row (`DownloadNote`). */
export function DownloadCard({ icon, title, about, children }: { icon: keyof typeof PIC; title: string; about: string; children: ReactNode }) {
  return (
    <section className="dl-card" aria-label={title}>
      <svg className="dl-pic" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{PIC[icon]}</svg>
      <div className="dl-words"><p className="dl-name">{title}</p><p className="dl-about">{about}</p></div>
      <div className="dl-formats">{children}</div>
    </section>
  );
}
