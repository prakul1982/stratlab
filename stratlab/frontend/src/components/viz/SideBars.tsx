import type { ReactNode } from "react";
import type { Tone } from "./Plot";
import "./plot.css";

/** A few sides, each with its own bars on one scale and its figures (Release 241): what foreign and Indian funds bought and sold on a day. */
export function SideBars({ sides }: { sides: { name: string; note?: ReactNode; tone: Tone; bars: { name: string; value: number | null | undefined; text: string; /** drawn lighter */ light?: boolean }[] }[] }) {
  const top = Math.max(...sides.flatMap((s) => s.bars.map((b) => b.value ?? 0)), 1);
  return (
    <div className="viz-sidebars">{sides.map((s) => (
      <div key={s.name}><p><b>{s.name}</b><span>{s.note}</span></p>
        {s.bars.map((b) => <span className="viz-sidebar" key={b.name}><small>{b.name}</small><i><em className={s.tone} data-light={b.light ? "" : undefined} style={{ width: `${(b.value ?? 0) / top * 100}%` }} /></i><b>{b.text}</b></span>)}
      </div>))}</div>
  );
}
