import { useMemo, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useSize } from "./useSize";
import "./smalllines.css";

export interface LineBox { id: string; name: string; /** what it is doing, under its name */ sub?: ReactNode; to: string; /** its own line, and the one it is set against */ own: number[]; against?: number[] | null;
  /** where its line began: a level drawn across when nothing is set against it */ base?: number; figure: string; tone?: "up" | "down"; /** the other line's figure, or why there is none */ beside?: string; /** both lines in words */ says: string; marks?: ReactNode }
/** One line against another, as small as its box: what a page's own rows draw beside their words (an idea against holding). `shade`: the point it stands on a tint from. */
export type PairOf = Pick<LineBox, "own" | "against" | "base" | "says"> & { shade?: number | null };

/** Small boxes side by side, a thing in each: its line in blue against a quiet one (a session against holding its share, an idea against holding), its figure and the other's
 * under it. A box opens the thing. Each box has its own scale, so its two lines fill it. */
const across = (n: number) => (n <= 6 ? n : n <= 8 ? 4 : n <= 10 ? 5 : undefined);     // whole rows where the count allows it
export function SmallLines({ boxes, label, testId = "small-lines" }: { boxes: LineBox[]; label: string; testId?: string }) {
  return (
    <ul className="viz-sl" aria-label={label} data-testid={testId} data-across={across(boxes.length)}>
      {boxes.map((b) => (
        <li key={b.id} data-box={b.id}>
          <Link to={b.to}>
            <b className="viz-sl-n">{b.name}</b>
            {b.sub != null && <span className="viz-sl-s">{b.sub}</span>}
            <Pair b={b} />
            <span className="viz-sl-f"><strong className={b.tone ? `k-${b.tone}` : undefined}>{b.figure}</strong>{b.beside && <span>{b.beside}</span>}</span>
            {b.marks}
          </Link>
        </li>))}
    </ul>);
}
export function Pair({ b }: { b: PairOf }) {
  const [ref, { w, h }] = useSize<HTMLSpanElement>();
  const d = useMemo(() => {
    const all = [...b.own, ...(b.against ?? []), ...(b.base == null ? [] : [b.base])];
    if (w < 30 || h < 20 || b.own.length < 2) return null;
    let lo = Math.min(...all), hi = Math.max(...all);
    if (hi - lo < 1e-9) { lo -= 1; hi += 1; }
    const Y = (v: number) => 3 + (hi - v) / (hi - lo) * (h - 6);
    const path = (vs: number[]) => vs.map((v, i) => `${i ? "L" : "M"}${(i / (vs.length - 1) * (w - 4) + 2).toFixed(1)},${Y(v).toFixed(1)}`).join("");
    return { own: path(b.own), against: b.against && b.against.length > 1 ? path(b.against) : null, base: b.base == null ? null : Y(b.base) };
  }, [b, w, h]);
  return (
    <span className="viz-sl-p" ref={ref}>
      {d ? <svg width={w} height={h} role="img" aria-label={b.says}>
        {b.shade != null && b.shade > 0 && b.shade < b.own.length - 1 && (() => { const x = b.shade / (b.own.length - 1) * (w - 4) + 2; return <rect className="viz-sl-t" x={x} y="0" width={w - x} height={h} />; })()}
        {d.base != null && <line x1="0" x2={w} y1={d.base} y2={d.base} />}
        {d.against && <path className="viz-sl-g" d={d.against} />}
        <path className="viz-sl-l" d={d.own} />
      </svg> : b.own.length < 2 && <span className="viz-sl-w">{b.says}</span>}
    </span>);
}
