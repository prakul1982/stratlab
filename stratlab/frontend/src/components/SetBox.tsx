import { useId, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { IconSquare, Tag, type IconName, type Tint } from "./kit/blocks";
import "./setbox.css";

/* The boxes Settings, Account and the pages beside them are made of (the owner's pictures of 29 Dec 2026): a box with its icon, its name, a line under it and its own control; boxes
 * to pick one from; a list of facts; rows that share one outline. One part each, so a control stands in the same place on every page. */

const cols = (n: number) => ({ "--n": n }) as CSSProperties;

/** Boxes side by side: `n` in a row on a computer, two on a tablet, one on a phone (two when they are `small`). */
export function SetBoxes({ n, label, small, children, testId }: { n: number; label?: string; small?: boolean; children: ReactNode; testId?: string }) {
  return <div className="set-boxes" role={label ? "group" : undefined} aria-label={label} data-small={small ? "" : undefined} data-testid={testId} style={cols(n)}>{children}</div>;
}

export function SetBox({ icon, tint, name, line, tag, on, wide, danger, tall, children, testId, id }: { icon?: IconName; tint?: Tint; name: ReactNode; line?: ReactNode; /** at the end of the name's line */ tag?: ReactNode; on?: boolean; /** the whole row */ wide?: boolean; /** what it does can't be undone */ danger?: boolean;
  /** the icon above the name, for a box that says more */ tall?: boolean; children?: ReactNode; testId?: string; id?: string }) {
  return (
    <section className="set-box" id={id} data-testid={testId} data-on={on ? "" : undefined} data-wide={wide ? "" : undefined} data-danger={danger ? "" : undefined} data-tall={tall ? "" : undefined}>
      <header>{icon && <IconSquare icon={icon} tint={tint} size={36} />}<div className="set-words"><b>{name}</b>{line && <span>{line}</span>}</div>{tag && <span className="set-tag">{tag}</span>}</header>
      {children && <div className="set-do">{children}</div>}
    </section>);
}

export interface Choice { value: string; name: string; line?: ReactNode; icon?: IconName; tint?: Tint; /** a small drawing over the name */ art?: ReactNode }
/** One of a few, each a box that says what it does. A radio group: one tab stop, the arrow keys move and pick. `look`: "tall" has the icon over the name, "row" beside it; "tabs" are the
 * sections of a page (no "Picked": the blue outline says which is open), "tile" is a small box with its icon over its name, in the middle (a pop-up). */
export function ChoiceBoxes({ label, value, options, onChange, n, look = "tall", testId }: { label: string; value: string; options: Choice[]; onChange: (v: string) => void; n: number; look?: "tall" | "row" | "tabs" | "tile"; testId?: string }) {
  const id = useId(), stop = options.some((o) => o.value === value) ? value : options[0]?.value;
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const box = e.currentTarget, next = options[(Math.max(0, options.findIndex((o) => o.value === stop)) + step + options.length) % options.length];
    onChange(next.value);
    window.requestAnimationFrame(() => box.querySelector<HTMLElement>(`[data-v="${CSS.escape(next.value)}"]`)?.focus());
  };
  return (
    <div className="set-boxes" role="radiogroup" aria-label={label} data-look={look} data-small={look === "tabs" ? "" : undefined} data-testid={testId} style={cols(n)} onKeyDown={key}>
      {options.map((o) => {
        const on = o.value === value, picked = on && look !== "tabs" && look !== "tile" && <span className="set-tag"><Tag tint="blue">Picked</Tag></span>;
        return (
          <button key={o.value} type="button" role="radio" className="set-pick" aria-checked={on} aria-label={o.name} aria-describedby={o.line ? `${id}-${o.value}` : undefined} data-v={o.value} tabIndex={o.value === stop ? 0 : -1} onClick={() => { if (!on) onChange(o.value); }}>
            {o.art}{o.icon && <IconSquare icon={o.icon} tint={o.tint} size={36} />}
            <span className="set-words"><b>{o.name}</b>{o.line && <span id={`${id}-${o.value}`}>{o.line}</span>}</span>{picked}
          </button>);
      })}
    </div>);
}

/** What is known, a line each: its name on the left, its value at the right end. */
export function FactLines({ facts, label }: { facts: ([ReactNode, ReactNode] | null | false | undefined)[]; label: string }) {
  const list = facts.filter(Boolean) as [ReactNode, ReactNode][];
  return <dl className="set-facts" aria-label={label}>{list.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
}

/** Rows that share one outline, a thin line between them (usage, invoices, links, what was done). Each row: an icon, its words, then what the page puts at its end. */
export function LineRows({ label, children, testId, scroll }: { label: string; children: ReactNode; testId?: string; /** taller than this scrolls inside */ scroll?: number }) {
  return <ul className="set-rows" aria-label={label} data-testid={testId} tabIndex={scroll ? 0 : undefined} style={scroll ? { maxHeight: scroll } : undefined}>{children}</ul>;
}
export function LineRow({ icon, tint, name, line, children, testId, id }: { icon?: IconName; tint?: Tint; name: ReactNode; line?: ReactNode; children?: ReactNode; testId?: string; id?: string }) {
  return <li id={id} data-testid={testId}>{icon && <IconSquare icon={icon} tint={tint} size={34} />}<div className="set-words"><b>{name}</b>{line && <span>{line}</span>}</div>{children}</li>;
}

/** The one line that says how it all stands, in the colour of how it stands. */
export function StandLine({ icon, tint, name, children, testId, live }: { icon: IconName; tint: "green" | "orange" | "red" | "blue"; name?: ReactNode; children?: ReactNode; testId?: string; /** it changes while the page is open: read out when it does */ live?: boolean }) {
  return <div className="set-stand" data-tint={tint} role={live ? "status" : undefined} data-testid={testId}><IconSquare icon={icon} tint={tint} size={36} /><div className="set-words">{name && <b>{name}</b>}{children && <span>{children}</span>}</div></div>;
}
