import type { ReactNode } from "react";
import "./spread.css";

/** A figure as a bar with a mark where the figure it is held against stands: ahead of the mark in one colour, behind it in the other. The figures themselves are
 * written beside it, so this is only drawn. */
export function VsBar({ value, against, lo, hi }: { value: number | null; against: number | null; lo: number; hi: number }) {
  if (value == null || hi <= lo) return null;
  const at = (v: number) => ((Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo)) * 100, a = Math.min(at(0), at(value)), b = Math.max(at(0), at(value));
  return (
    <span className="viz-vsbar" aria-hidden="true" data-tone={against == null ? "flat" : value >= against ? "up" : "down"}>
      <i style={{ left: `${a}%`, width: `${Math.max(1, b - a)}%` }} />{against != null && <u style={{ left: `${at(against)}%` }} />}
    </span>
  );
}

/** A table's cell for a figure held against another: the figure at the left, the other in small words at the right, both over one bar with a mark. */
export function VsCell({ text, beside, ...bar }: { text: ReactNode; /** the figure it is held against, in words */ beside?: ReactNode; value: number | null; against: number | null; lo: number; hi: number }) {
  return <span className="viz-vscell"><span className="viz-vswords">{text}{beside && <small>{beside}</small>}</span><VsBar {...bar} /></span>;
}

/** Two sides of one whole in a table's cell: the first side's part in green, the rest in red. The figure stands beside it. */
export function TwoSides({ part }: { part: number }) {
  return <span className="viz-twoside" aria-hidden="true"><i style={{ width: `${Math.max(0, Math.min(100, part))}%` }} /></span>;
}
