import type { CSSProperties } from "react";
import "./columns.css";

export interface RunPart { id: string; name: string; /** its own share of the whole, in percent */ share: number; text: string }

// heights are the data itself
const tall = (p: number): CSSProperties => ({ height: `${p}%` });
/** The largest few, one on another (Release 246): each column is what they come to together so far, its light top the part that one adds. `marks`: the
 * places whose sum is written over the column (1, 5, 10). The first `lead` stand in colour. */
export function RunColumns({ parts, lead = 5, marks = [1, 5, 10], fmt, label, testId }: { parts: RunPart[]; lead?: number; marks?: number[]; fmt: (v: number) => string; label: string; testId?: string }) {
  let run = 0;
  const cols = parts.map((p, i) => ({ ...p, place: i + 1, before: run, sum: (run += p.share) })), top = Math.max(1e-9, run);
  return (
    <ul className="viz-runc" aria-label={label} data-testid={testId}>
      {cols.map((c) => (
        <li key={c.id} title={`${c.name}: ${c.text}. The largest ${c.place === 1 ? "one" : c.place} together: ${fmt(c.sum)}`} data-lead={c.place <= lead ? "" : undefined}>
          <span className="viz-runc-w" aria-hidden="true"><i className="own" style={tall(c.share / top * 100)} /><i className="run" style={tall(c.before / top * 100)} />{(marks.includes(c.place) || c.place === cols.length) && <b>{fmt(c.sum)}</b>}</span>
          <span className="viz-runc-n" aria-hidden="true">{c.place}</span>
          <span className="sr-only">{c.name}: {c.text}, {fmt(c.sum)} with those before it</span>
        </li>))}
    </ul>
  );
}
