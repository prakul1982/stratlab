import type { CSSProperties, ReactNode } from "react";
import type { Step } from "../../lib/dcfPicture";
import "./cashahead.css";

/** Parts that add up to a whole, one under the other: each bar starts where the one before it ended, and the whole is at the foot. */
export function Steps({ rows, label, say }: { rows: Step[]; label: string; say: (s: Step) => ReactNode }) {
  const top = Math.max(0, ...rows.flatMap((r) => [r.from, r.to])), low = Math.min(0, ...rows.flatMap((r) => [r.from, r.to])), span = top - low || 1, pc = (v: number) => (v - low) / span * 100;
  const place = (r: Step): CSSProperties => ({ left: `${pc(Math.min(r.from, r.to))}%`, width: `${Math.abs(r.to - r.from) / span * 100}%` }), after = (r: Step) => ({ "--at": pc(Math.max(r.from, r.to)) / 100 }) as CSSProperties;
  return (
    <ul className="viz-steps" aria-label={label} data-testid="viz-steps">
      {rows.map((r) => <li key={r.name} data-whole={r.whole ? "" : undefined}><span>{r.name}</span><span><span aria-hidden="true"><i data-tone={r.tone} style={place(r)} /></span><b style={after(r)}>{say(r)}</b></span></li>)}
    </ul>
  );
}
