import type { CSSProperties, ReactNode } from "react";
import { sides, type Tint } from "../kit/blocks";
import "./pairbars.css";

const css = (o: Record<string, string | number>) => o as CSSProperties;
export interface Pair { id: string; bars: { name: string; value: number; text: ReactNode; tint: Tint }[] }
/** The one scale every pair of bars of a list shares: where nought stands and how much a point is worth. A loss goes left of it. */
export const pairScale = (pairs: readonly (Pair | null)[]) => sides(pairs.flatMap((p) => p?.bars.map((b) => b.value) ?? []));
/** Two bars one under the other, a fund and what it is held against, on the scale of the whole list. (The shared IndexBars draws one list on its own scale; asked for as a block, 30 Dec 2026.) */
export function PairBars({ pair, scale, label }: { pair: Pair; scale: { zero: number; unit: number }; label: string }) {
  return (
    <ul className="pairs" aria-label={label}>
      {pair.bars.map((b, i) => { const w = Math.abs(b.value) * scale.unit; return (
        <li key={b.name}><span className="pairs-name">{b.name}</span>
          <span className="pairs-track" aria-hidden="true">{scale.zero > 0 && <s style={css({ left: `${scale.zero * 100}%` })} />}{b.value !== 0 && <u data-tint={b.tint} style={css({ left: `${(b.value > 0 ? scale.zero : scale.zero - w) * 100}%`, width: `${w * 100}%`, "--i": i, "--from": b.value > 0 ? "left" : "right" })} />}</span>
          <b>{b.text}</b></li>); })}
    </ul>);
}
