import { useState, type ReactNode } from "react";
import { signCls } from "../../lib/format";

export interface AxisRow { id: string; name: string; /** where the mark ends; null leaves it out */ value: number | null; /** the figure said beside it */ text: ReactNode; /** its sign when it isn't the value's */ said?: string;
  /** its colour when that isn't up or down (Release 246): "near" stands out, "flat" is quiet */ tone?: "up" | "down" | "flat" | "near" }

/** Names down the side, each with a bar (or a line to a dot) either way from nothing and its figure (Release 241). When every row goes one way the line of nothing
 * stands at the left and the whole width is theirs. `most`: past this a mark is cut at the edge. A row under the pointer says its full facts.
 * `scale`: every value the marks share a scale with, for one picture in several groups. `zero`: what the line of nothing is, said over it. */
export function AxisBars({ rows, label, dot, tip, most, scale, zero: said, testId }: { rows: AxisRow[]; label: string; dot?: boolean; tip?: (id: string) => ReactNode; most?: number; scale?: number[]; zero?: string; testId?: string }) {
  const [on, setOn] = useState<string | null>(null);
  const cut = (v: number) => (most ? Math.max(-most, Math.min(most, v)) : v), vs = (scale ?? rows.flatMap((r) => (r.value == null ? [] : [r.value]))).map(cut);
  const up = Math.max(0, ...vs), down = Math.max(0, ...vs.map((v) => -v)), one = !up || !down, span = up + down || 1, zero = one ? (down && scale ? 100 : 0) : down / span * 100;
  const list = (
    <ul className={`viz-axis${dot ? " dot" : ""}`} aria-label={label} data-testid={testId} onPointerLeave={() => setOn(null)}>
      {rows.map((r) => {
        const v = cut(r.value ?? 0), w = Math.abs(v) / span * 100, right = v > 0 || (one && zero === 0), left = right ? zero : zero - w, tone = r.tone ?? (v > 0 ? "up" : v < 0 ? "down" : "flat");
        return (
          <li key={r.id} onPointerEnter={() => setOn(r.id)} onPointerDown={() => setOn(r.id)} data-on={on === r.id ? "" : undefined}>
            <span className="viz-axis-n">{r.name}</span>
            <span className="viz-axis-w" aria-hidden="true"><i className="zero" style={{ left: `${zero}%` }} />{r.value != null && <i className={tone} data-end={right ? "r" : "l"} style={{ left: `${left}%`, width: `${w}%` }} />}</span>
            <span className={`viz-axis-v ${r.said ?? signCls(r.value, "")}`}>{r.text}</span>
            {on === r.id && tip && <span className="viz-tip viz-axis-tip">{tip(r.id)}</span>}
          </li>);
      })}
    </ul>
  );
  return said ? <div className="viz-axis-in"><p className="viz-axis-zero" aria-hidden="true"><span /><span><i style={{ left: `${zero}%` }}>{said}</i></span><span /></p>{list}</div> : list;
}
