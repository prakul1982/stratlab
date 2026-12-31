import { isValidElement, useId, useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { minusNode } from "../../../lib/format";
import { IconSquare, type IconName, type Tint } from "./icons";
import { tone, type Tone } from "./card";
export { Box, BoxRow, Rows, Tag, useScrolls, type Tone } from "./card";
import { PARTS } from "./colours";
import { evenRows } from "./even";
import { figureEms, fillPct, shareText, sharesOf, spread } from "./sums";

/** The words of a tile's figure (here and not kit/Card's: that one brought the tables and the forms, 54 kB, to every public page that draws a tile). */
const textOf = (node: ReactNode): string => (typeof node === "string" || typeof node === "number" ? String(node) : Array.isArray(node) ? node.map(textOf).join("")
  : isValidElement<{ children?: ReactNode }>(node) ? textOf(node.props.children) : "");
/** The grid of a set of tiles on a computer: even rows with no hole at the end; narrower screens have their own rule (blocks.css). */
const grid = (n: number, cols?: number) => { const g = evenRows(n, cols ?? spread(n)); return { set: { "--t": g.tracks, "--n": Math.min(n, cols ?? spread(n)) } as CSSProperties, at: (i: number) => ({ "--s": g.span[i] } as CSSProperties) }; };

export interface FigureTile { label: string; value: ReactNode; note?: ReactNode; tone?: Tone; icon?: IconName; tint?: Tint; on?: boolean; /** a line or a bar under it */ under?: ReactNode; to?: string; testId?: string; /** what the label means: pressed, it opens in the tile, under its note (content/words withMeanings) */ means?: string }
/** A label pressed for its meaning, one open at a time in a set: the meaning stands under the tile's note, so no figure moves. */
function useTold() {
  const [open, setOpen] = useState<string | null>(null), id = useId();
  return {
    label: (t: FigureTile): ReactNode => (t.means ? <span><button type="button" className="k-term" aria-expanded={open === t.label} aria-controls={open === t.label ? id : undefined} title="What this means" onClick={() => setOpen((v) => (v === t.label ? null : t.label))}>{t.label}</button></span> : years(t.label)),
    means: (t: FigureTile): ReactNode => (t.means && open === t.label ? <span id={id} className="k-term-means">{t.means}</span> : null),
  };
}
/** A few figures side by side, each in its own outlined tile: a label, the figure, what it is counted over. Every tile of a row keeps its lines level. */
export function FigureTiles({ tiles, label, cols, testId }: { tiles: (FigureTile | null | false | undefined)[]; label: string; cols?: number; testId?: string }) {
  const list = tiles.filter(Boolean) as FigureTile[], told = useTold();
  if (!list.length) return null;
  const g = grid(list.length, cols);
  return (
    <div className="kb-tiles" role="list" aria-label={label} data-testid={testId} style={{ ...g.set, "--w": figureEms(list.map((t) => textOf(t.value))).toFixed(2) } as CSSProperties} data-odd={list.length % 2 ? "" : undefined}>
      {list.map((t, i) => (
        <div key={t.label} className="kb-tile" style={g.at(i)} role="listitem" data-on={t.on ? "" : undefined} data-testid={t.testId}>
          <span className="kb-k">{t.icon && <IconSquare icon={t.icon} tint={t.tint} size={26} />}{t.to ? <Link to={t.to}>{years(t.label)}</Link> : told.label(t)}</span>
          <b className={`kb-v${tone(t.tone)}`}>{minusNode(t.value)}</b>
          <span className="kb-d">{t.note}{told.means(t)}</span>{t.under && <div className="kb-under">{t.under}</div>}
        </div>))}
    </div>);
}

/** A financial year in a label stays on one line ("Last 12 months, and FY 2026-27" broke after "2026-"). */
const years = (t: string): ReactNode => (/FY \d{4}-\d{2}/.test(t) ? <span>{t.split(/(FY \d{4}-\d{2})/).map((x, i) => (i % 2 ? <span key={i} className="nowrap">{x}</span> : x))}</span> : t);

/** Figures that belong to one thing, on one outlined strip with a divider between them (a scheme, a loan, a tax rate). */
export function FigureLine({ figures, label }: { figures: (Omit<FigureTile, "icon" | "tint"> | null | false | undefined)[]; label: string }) {
  const list = figures.filter(Boolean) as FigureTile[], told = useTold();
  if (!list.length) return null;
  return (
    <div className="kb-line" role="list" aria-label={label} style={{ "--n": list.length } as CSSProperties} data-odd={list.length % 2 ? "" : undefined}>
      {list.map((t) => <div key={t.label} role="listitem" data-testid={t.testId}><span className="kb-k">{told.label(t)}</span><b className={`kb-v${tone(t.tone)}`}>{minusNode(t.value)}</b>{(t.note || told.means(t)) && <span className="kb-d">{t.note}{told.means(t)}</span>}</div>)}
    </div>);
}

export interface SumPart { /** what stands before it */ op?: "=" | "−" | "+" | "×"; label: string; value: ReactNode; note?: ReactNode; tone?: Tone; testId?: string }
/** A sum in boxes: Net worth = What you own − What you owe. The first is the answer, in blue. A sum that doesn't hold (a cost isn't known) is no sum: leave the signs out and say why in `note`. */
export function SumRow({ parts, label, note }: { parts: (SumPart | null | false | undefined)[]; label: string; note?: ReactNode }) {
  const list = parts.filter(Boolean) as SumPart[];
  return (
    <div className="kb-sumbox">
      <div className="kb-sum" role="list" aria-label={label}>
        {list.map((p, i) => (
          <div key={p.label} role="listitem" className="kb-sumcell">{p.op && <i className="kb-op">{p.op}</i>}
            <div className="kb-tile" data-on={i === 0 ? "" : undefined} data-testid={p.testId}><span className="kb-k">{p.label}</span><b className={`kb-v kb-big${tone(p.tone)}`}>{minusNode(p.value)}</b><span className="kb-d">{p.note}</span></div>
          </div>))}
      </div>
      {note && <p className="kb-fine">{note}</p>}
    </div>);
}

export interface SharePart { id: string; name: string; value: number; /** the exact amount in words */ text?: ReactNode; note?: ReactNode; tint?: Tint; icon?: IconName; onOpen?: () => void; to?: string }
const tintOf = (p: SharePart, i: number): Tint => p.tint ?? (p.id === "others" ? "grey" : PARTS[i % PARTS.length]);
/** One thick bar of a whole and its parts, 4px between them; under it `ShareBoxes` names every part, so no part is without a name. */
export function SplitBar({ parts, label, of, thin }: { parts: SharePart[]; label: string; /** what the whole bar stands for, when two bars share a scale */ of?: number; thin?: boolean }) {
  const list = parts.filter((p) => p.value > 0), total = list.reduce((a, p) => a + p.value, 0), pct = sharesOf(list.map((p) => p.value));
  if (!total) return null;
  return (
    <div className="kb-split" data-thin={thin ? "" : undefined} role="img" aria-label={`${label}: ${list.map((p, i) => `${p.name} ${shareText(pct[i], p.value)}`).join(", ")}`} style={of && of > total ? { width: `${(total / of) * 100}%` } : undefined}>
      {list.map((p, i) => <i key={p.id} data-tint={tintOf(p, i)} style={{ flexGrow: p.value / total, "--i": i } as CSSProperties} title={`${p.name} ${shareText(pct[i], p.value)}`} />)}
    </div>);
}
export function ShareBoxes({ parts, label, cols, testId }: { parts: SharePart[]; label: string; cols?: number; testId?: string }) {
  const list = parts.filter((p) => p.value > 0), pct = sharesOf(list.map((p) => p.value)), g = grid(list.length, cols);
  const words = (p: SharePart, i: number) => (
    <>{p.icon ? <IconSquare icon={p.icon} tint={tintOf(p, i)} size={34} /> : <i className="kb-dot" data-tint={tintOf(p, i)} aria-hidden="true" />}
      <span className="kb-words"><b>{p.name}</b>{(p.text != null || p.note) && <em>{p.text}{p.text != null && p.note ? ", " : ""}{p.note}</em>}</span><strong>{shareText(pct[i], p.value)}</strong></>);
  return (
    <ul className="kb-shares" aria-label={label} data-testid={testId} style={g.set}>
      {list.map((p, i) => <li key={p.id} style={g.at(i)} data-id={p.id}>{p.to ? <Link className="kb-share" to={p.to}>{words(p, i)}</Link> : p.onOpen ? <button type="button" className="kb-share" onClick={p.onOpen}>{words(p, i)}</button> : <div className="kb-share">{words(p, i)}</div>}</li>)}
    </ul>);
}

/** How much of a limit is used: the used part in colour on a quiet track. Nothing used draws nothing; two parts of a whole (SplitBar) drew the part that is left as a full bar (Invite, 30 Dec 2026). */
export function FillBar({ label, used, of, tint = "blue" }: { label: string; used: number; of: number; tint?: Tint }) {
  const pct = fillPct(used, of);
  return <span className="kb-track kb-fill" role="img" aria-label={`${label}: ${used.toLocaleString("en-IN")} of ${of.toLocaleString("en-IN")} used`}>{pct > 0 && <u data-tint={tint} style={{ width: `${pct}%` }} />}</span>;
}

/** The one line about the reader's own file or data: what it covers, bring it again, delete it. */
export function SlimRow({ icon = "doc", tint = "grey", name, children, actions, dashed, testId }: { icon?: IconName; tint?: Tint; name: ReactNode; children?: ReactNode; actions?: ReactNode; dashed?: boolean; testId?: string }) {
  return <div className="kb-slim" data-dashed={dashed ? "" : undefined} data-testid={testId}><IconSquare icon={icon} tint={tint} size={34} /><div className="kb-words"><b>{name}</b>{children && <em>{children}</em>}</div>{actions && <div className="kb-tools">{actions}</div>}</div>;
}
/** Sentences with an icon each, in even pairs: what a method, a rule or a note says, never loose bullets. */
export function FactBoxes({ facts, label, cols = 2 }: { facts: ({ icon: IconName; tint?: Tint; name?: ReactNode; text: ReactNode } | null | false | undefined)[]; label: string; cols?: number }) {
  const list = facts.filter(Boolean) as { icon: IconName; tint?: Tint; name?: ReactNode; text: ReactNode }[], g = grid(list.length, cols);
  return <ul className="kb-facts" aria-label={label} style={g.set}>{list.map((f, i) => <li key={i} className="kb-row" style={g.at(i)} data-named={f.name ? "" : undefined}><IconSquare icon={f.icon} tint={f.tint} size={34} /><div className="kb-words">{f.name && <b>{f.name}</b>}<em>{f.text}</em></div></li>)}</ul>;
}
/** Notes on the figures above them, each in a box with its (i), in even pairs: `false` leaves one out, and none at all draws nothing. */
export function NoteBoxes({ notes, label, cols }: { notes: (ReactNode | false | null | undefined)[]; label: string; /** 1 in a narrow card */ cols?: number }) {
  const list = notes.filter(Boolean);
  return list.length ? <FactBoxes label={label} cols={cols} facts={list.map((text) => ({ icon: "info", tint: "grey", text }))} /> : null;
}
/** The row that waits for something: nothing here yet, and the one button that brings it. */
export function EmptyBox({ icon = "plus", tint = "blue", name, children, action, testId }: { icon?: IconName; tint?: Tint; name: ReactNode; children?: ReactNode; action?: ReactNode; testId?: string }) {
  return <SlimRow icon={icon} tint={tint} name={name} dashed actions={action} testId={testId}>{children}</SlimRow>;
}
