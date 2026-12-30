import type { CSSProperties, ReactNode } from "react";
import { IconSquare, type IconName, type Tint } from "../kit/blocks";
import "./stackCols.css";

export interface StackColumn { id: string; name: string; /** the whole of its name, for the pointer */ full: string; n: number; parts: { id: string; tone: string; n: number }[] }

/** A column a period, stacked in its parts' colours, its whole over it (web246, Search filings). A period with nothing is a gap with its name under it. The pointer says its parts. */
export function StackCols({ cols, names, noun, label, testId = "stack-cols" }: { cols: StackColumn[]; names: Record<string, string>; /** what is counted, one and many */ noun: [string, string]; label: string; testId?: string }) {
  const top = Math.max(1, ...cols.map((c) => c.n)), every = Math.max(1, Math.ceil(cols.length / 12)), say = (n: number) => `${n.toLocaleString("en-IN")} ${n === 1 ? noun[0] : noun[1]}`;
  return (
    <ul className="viz-stacks" aria-label={label} data-testid={testId} data-many={cols.length > 6 ? "" : undefined} style={{ "--n": cols.length } as CSSProperties}>
      {cols.map((c, i) => (
        <li key={c.id} title={[`${c.full}: ${say(c.n)}`, ...(c.parts.length > 1 ? c.parts.map((p) => `${names[p.id]}: ${p.n.toLocaleString("en-IN")}`) : [])].join("\n")}>
          <span className="viz-stacks-w">{c.n > 0 && <b>{c.n.toLocaleString("en-IN")}</b>}{[...c.parts].reverse().map((p) => <i key={p.id} data-tone={p.tone} aria-hidden="true" style={{ height: `${p.n / top * 86}%` }} />)}</span>
          <span className="viz-stacks-n" data-some={(cols.length - 1 - i) % every === 0 ? "" : undefined}>{c.name}</span>
        </li>))}
    </ul>
  );
}

export interface NameBar { id: string; name: string; n: number; /** the figure as said at its end, when it isn't the count itself */ text?: string; /** its figures, for the pointer */ title: string; on?: boolean; /** what it is, as its drawing */ icon?: [IconName, Tint]; /** its own button at the end (Follow) */ act?: ReactNode; /** its bar's colour, where the names are kinds of a thing (a sector) */ tint?: Tint }
/** Names down the side, each with a bar as long as its count and the count at the end; a press chooses it (`onPick`). */
export function NameBars({ rows, label, onPick, testId = "name-bars" }: { rows: NameBar[]; label: string; onPick?: (id: string) => void; testId?: string }) {
  const top = Math.max(1, ...rows.map((r) => r.n));
  const line = (r: NameBar) => <><span>{r.name}</span><i aria-hidden="true"><em style={{ width: `${r.n / top * 100}%` }} /></i><b>{r.text ?? r.n.toLocaleString("en-IN")}</b></>;
  return (
    <ul className="viz-namebars" aria-label={label} data-testid={testId}>
      {rows.map((r) => <li key={r.id} data-tint={r.tint} data-act={r.act ? "" : undefined} data-icon={r.icon ? "" : undefined}>{r.icon && <IconSquare icon={r.icon[0]} tint={r.icon[1]} size={34} />}{onPick ? <button type="button" title={r.title} aria-pressed={!!r.on} onClick={() => onPick(r.id)}>{line(r)}</button> : <div title={r.title}>{line(r)}</div>}{r.act}</li>)}
    </ul>
  );
}
