import type { CSSProperties, ReactNode } from "react";
import "./fill-columns.css";

export interface FillColumn { id: string; name: string; /** a word under the name: "next" */ note?: ReactNode; /** what the column stands for in all, and in words */ whole: number; wholeText: string;
  /** how much of it there is, drawn over it from the foot */ part?: number | null; partText?: string; /** all of it in words */ say: string }

// heights are the data itself
const tall = (share: number): CSSProperties => ({ height: `${share * 100}%` });
/** Columns filled from the foot (Release 246): what was due by a date, and how much of it was paid by then. Both figures stand on the column; one too short to write in
 * says its own just over it. Filled past the top, the due is a line across it. */
export function FillColumns({ columns, label, testId }: { columns: FillColumn[]; label: string; testId?: string }) {
  const top = Math.max(1e-9, ...columns.flatMap((c) => [c.whole, c.part ?? 0]));
  return (
    <ul className="viz-fill" aria-label={label} data-testid={testId}>
      {columns.map((c) => {
        const w = c.whole / top, p = (c.part ?? 0) / top;
        return (
          <li key={c.id} title={c.say}>
            <span className="viz-fill-w" aria-hidden="true">
              <i className="whole" style={tall(w)} />
              {p > 0 && <i className="part" style={tall(p)} data-low={p < 0.12 ? "" : undefined} data-over={p > w ? "" : undefined}>{Math.abs(p - w) > 0.001 || p >= 0.12 ? <b>{c.partText}</b> : null}</i>}
              {p > w && w > 0 && <i className="line" style={tall(w)} />}
              <span className="top" style={tall(Math.max(w, p))}><b>{c.wholeText}</b></span>
            </span>
            <span className="viz-fill-n" aria-hidden="true">{c.name}{c.note && <small>{c.note}</small>}</span>
            <span className="sr-only">{c.say}</span>
          </li>);
      })}
    </ul>
  );
}
