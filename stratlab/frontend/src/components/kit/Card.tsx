import { Fragment, isValidElement, useContext, useEffect, useId, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { PartBar, useCardBar } from "./barSlot";
import { Info } from "../ui";
import "./titlenote.css";
import { SectionControls, SectionCtx, useSection, useSectionFrame } from "./Section";

/** The one card: 24px padding (16px on a phone), 14px radius, 16px between its parts. `compact` lays its children in one
 * row, for a card that has little to say (an empty list). */
export function Card({ id, children, compact, label, testId, className }: { id?: string; children: ReactNode; compact?: boolean; label?: string; testId?: string; className?: string }) {
  // a page section (a card with a title) can be closed to its header and moved among the cards beside it, remembered (kit/Section.tsx)
  const el = useRef<HTMLElement>(null);
  const frame = useSectionFrame(el, { id, allowed: !compact });
  const folded = frame.on && !frame.open;
  const part = useContext(PartBar);          // in a part of the same name, the part is the landmark, not both
  return (
    <section ref={el} id={id} className={`k-card${compact ? " compact" : ""}${folded ? " k-folded" : ""}${className ? ` ${className}` : ""}`} aria-label={label && part?.head === label ? undefined : label}
      data-testid={testId} data-section={frame.on ? frame.key ?? undefined : undefined}>
      <SectionCtx.Provider value={frame}>{children}</SectionCtx.Provider>
    </section>
  );
}

/** A few quiet words after a card's title ("Newsletters  by email, each as often as you choose"). The card's name, and the names built from it, leave them out: a count in them may change. */
export const TitleNote = ({ children }: { children: ReactNode }) => <small className="k-title-note">{children}</small>;

/** A title and its quiet words apart: the words stand after the heading, so on a phone they take a whole line under it and the (i) stays at the title's end. */
function parted(title: ReactNode): [ReactNode, ReactNode[]] {
  if (!isValidElement<{ children?: ReactNode }>(title) || title.type !== Fragment || !Array.isArray(title.props.children)) return [title, []];
  const isNote = (x: ReactNode) => isValidElement(x) && x.type === TitleNote, all = title.props.children as ReactNode[];
  if (!all.some(isNote)) return [title, []];
  const rest = all.filter((x) => x != null && typeof x !== "boolean" && !isNote(x) && !(typeof x === "string" && !x.trim())).map((x) => (typeof x === "string" ? x.trimEnd() : x));
  return [rest.length === 1 ? rest[0] : <>{rest.map((x, i) => <Fragment key={i}>{x}</Fragment>)}</>, all.filter(isNote)];
}

/** The words in a title, for names built from it ("About Markets"). */
export function textOf(node: ReactNode): string {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number") return String(node);
  if (Array.isArray(node)) return node.map(textOf).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return node.type === TitleNote ? "" : textOf(node.props.children);
  return "";
}

/** The row at the top of a card: the title and its (i) on the left, the card's controls (range, Table, a button) on the
 * right in the same row. It wraps under the title on a narrow screen. The (i) sits beside the heading, not inside it,
 * and is named after the title ("About Markets") unless `infoLabel` says otherwise. */
export function CardHead({ title, info, infoLabel, actions, sub, level = 2 }: { title: ReactNode; info?: ReactNode; infoLabel?: string; actions?: ReactNode; sub?: ReactNode; level?: 2 | 3 }) {
  const H = `h${level}` as "h2" | "h3";
  const words = textOf(title).replace(/\s+/g, " ").trim();
  // a card's main title (h2) names its section, which gets the close and move buttons; a sub-title (h3) does not
  const frame = useSection();
  const hid = useId(), bar = useCardBar(hid, level === 2);
  const mine = !!frame && level === 2;
  const { setTitle, setHeadingId } = frame ?? {};
  useEffect(() => {
    if (!mine || !setTitle || !setHeadingId) return;
    setTitle(words);
    setHeadingId(hid);
    return () => { setTitle(""); setHeadingId(null); };
  }, [mine, words, hid, setTitle, setHeadingId]);
  // ui100: a title made of parts ("Layer 2 · " and the layer's name; "Tax, " and the year) flows as one line of words: in the heading's flex row
  // each part was its own item, so on a phone "Layer / 2 ·" stacked in a column beside the name, and "Tax,   FY 2025-26" had a gap in it
  const [name, notes] = parted(title), text = typeof name === "string" || typeof name === "number" ? name : <span className="k-card-title-text">{name}</span>;
  const heading = info || notes.length ? (
    <div className="k-card-titlerow" data-noted={notes.length ? "" : undefined}>
      <H className="k-card-title" id={mine ? hid : undefined}>{text}</H>{notes.map((x, i) => <Fragment key={i}>{x}</Fragment>)}
      {info && <Info label={infoLabel ?? (words ? `About ${words}` : "About this card")}>{info}</Info>}
    </div>
  ) : <H className="k-card-title" id={mine ? hid : undefined}>{text}</H>;
  // a part of Behind has its name on its own title line: the card's (i) and controls join it there, and the card's title is for a screen reader
  if (bar) return (
    <>
      {bar.head === words ? <span className="sr-only" id={mine ? hid : undefined}>{text} {notes}</span> : <H className="sr-only" id={mine ? hid : undefined}>{text} {notes}</H>}
      {info && bar.info && createPortal(<Info label={infoLabel ?? (words ? `About ${words}` : "About this card")}>{info}</Info>, bar.info)}
      {actions && bar.tools && createPortal(<div className="k-card-actions">{actions}</div>, bar.tools)}
      {sub != null && <span className="k-small k-muted">{sub}</span>}
    </>);
  return (
    <div className="k-card-head">
      {/* `sub`: a line under the title, beside the controls (R17-004: the cards that drew their own h2 for it had no section frame) */}
      {sub != null ? <div className="k-stack k-card-headtext">{heading}<span className="k-small k-muted">{sub}</span></div> : heading}
      {actions && <div className="k-card-actions">{actions}</div>}
      {mine && frame.on && <SectionControls frame={frame} />}
    </div>
  );
}
