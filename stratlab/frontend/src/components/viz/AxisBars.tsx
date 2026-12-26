import { useState, type ReactNode } from "react";
import { signCls } from "../../lib/format";

export interface AxisRow { id: string; name: string; /** where the mark ends; null leaves it out */ value: number | null; /** the figure said beside it */ text: ReactNode; /** its sign when it isn't the value's */ said?: string }

/** Names down the side, each with a bar (or a line to a dot) either way from nothing and its figure (Release 241). When every row goes one way the line of nothing
 * stands at the left and the whole width is theirs. `most`: past this a mark is cut at the edge. A row under the pointer says its full facts. */
export function AxisBars({ rows, label, dot, tip, most, testId }: { rows: AxisRow[]; label: string; dot?: boolean; tip?: (id: string) => ReactNode; most?: number; testId?: string }) {
  const [on, setOn] = useState<string | null>(null);
  const cut = (v: number) => (most ? Math.max(-most, Math.min(most, v)) : v), vs = rows.flatMap((r) => (r.value == null ? [] : [cut(r.value)]));
  const up = Math.max(0, ...vs), down = Math.max(0, ...vs.map((v) => -v)), one = !up || !down, span = up + down || 1, zero = one ? 0 : down / span * 100;
  return (
    <ul className={`viz-axis${dot ? " dot" : ""}`} aria-label={label} data-testid={testId} onPointerLeave={() => setOn(null)}>
      {rows.map((r) => {
        const v = cut(r.value ?? 0), w = Math.abs(v) / span * 100, left = one || v > 0 ? zero : zero - w, tone = v > 0 ? "up" : v < 0 ? "down" : "flat";
        return (
          <li key={r.id} onPointerEnter={() => setOn(r.id)} onPointerDown={() => setOn(r.id)} data-on={on === r.id ? "" : undefined}>
            <span className="viz-axis-n">{r.name}</span>
            <span className="viz-axis-w" aria-hidden="true"><i className="zero" style={{ left: `${zero}%` }} />{r.value != null && <i className={tone} data-end={one || v > 0 ? "r" : "l"} style={{ left: `${left}%`, width: `${w}%` }} />}</span>
            <span className={`viz-axis-v ${r.said ?? signCls(r.value, "")}`}>{r.text}</span>
            {on === r.id && tip && <span className="viz-tip viz-axis-tip">{tip(r.id)}</span>}
          </li>);
      })}
    </ul>
  );
}
