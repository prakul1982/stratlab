import type { CSSProperties, ReactNode } from "react";
import { changeDir } from "../../lib/format";
import { niceDomain } from "../../lib/chartFormat";
import "./dumbbells.css";

export interface Pair { id: string; name: string; /** what it is held against, under the name */ note?: ReactNode; /** where its dot stands, and where the tick it is held against does; null for no figure */ value: number | null; mark: number | null;
  /** the figure at the end of its line: how far apart they are */ text: string; /** the size of its dot, 0 to 1 */ size?: number; /** said in place of the line when a figure is missing */ none?: string; /** the whole of it in words, for a screen reader and under the pointer */ say: string }

// places on the scale are the data itself
const at = (x: number) => `${Math.round(x * 100) / 100}%`;
const from = (x: number): CSSProperties => ({ left: at(x) });
const across = (a: number, b: number): CSSProperties => ({ left: at(Math.min(a, b)), width: at(Math.abs(a - b)) });
const sized = (x: number, s = 0.5) => ({ left: at(x), "--s": s }) as CSSProperties;
/** Two figures of one thing on one scale (Release 246): a tick for what it is held against, a dot for its own, and a line between them that is green when it is
 * ahead and red when it is behind. Every row shares the scale under them, so the rows can be compared too. A row keeps its height while its figures are read (`wait`). */
export function Dumbbells({ rows, label, format, wait, testId = "dumbbells" }: { rows: Pair[]; label: string; /** a figure of the scale in words */ format: (v: number) => string; wait?: boolean; testId?: string }) {
  const vs = rows.flatMap((r) => (r.value == null || r.mark == null ? [] : [r.value, r.mark])), { min, max, ticks } = niceDomain(Math.min(0, ...vs), Math.max(0, ...vs) || 1, 5, true);
  const X = (v: number) => (v - min) / (max - min || 1) * 100;
  return (
    <div className="viz-duo" data-testid={testId} data-wait={wait ? "" : undefined}>
      <ul aria-label={label}>
        {rows.map((r) => {
          const both = !wait && r.value != null && r.mark != null, a = both ? X(r.value!) : 0, b = both ? X(r.mark!) : 0, tone = both ? changeDir(r.value! - r.mark!, r.text) : "flat";
          return (
            <li key={r.id} data-tone={tone} title={both ? r.say : undefined}>
              <span className="viz-duo-n"><b title={r.name}>{r.name}</b>{r.note && <small>{r.note}</small>}</span>
              <span className="viz-duo-w" aria-hidden="true">
                {vs.length > 0 && ticks.map((t) => <i key={t} className="grid" data-zero={t === 0 ? "" : undefined} style={from(X(t))} />)}
                {both && <><i className="join" style={across(a, b)} /><i className="mark" style={from(b)} /><i className="dot" style={sized(a, r.size)} /></>}
                {!both && !wait && r.none && <em>{r.none}</em>}
              </span>
              <span className="viz-duo-v" aria-hidden="true">{wait ? "…" : both ? r.text : "–"}</span>
              <span className="sr-only">{wait ? "Being read" : both ? r.say : r.none}</span>
            </li>);
        })}
      </ul>
      {vs.length > 0 && !wait ? <div className="viz-duo-foot" aria-hidden="true"><span className="viz-duo-w">{ticks.map((t) => <span key={t} style={from(X(t))}>{format(t)}</span>)}</span></div>
        : <div className="viz-duo-foot" aria-hidden="true" />}
    </div>
  );
}
