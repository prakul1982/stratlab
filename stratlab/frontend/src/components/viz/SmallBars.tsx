import { useMemo, useState, type PointerEvent } from "react";
import { useSize } from "./useSize";
import "./smallbars.css";

export interface SmallBox { id: string; name: string; /** the newest figure, in words */ now: string; /** "plain": more of it is neither better nor worse */ tone?: "good" | "plain"; mark?: string;
  values: (number | null)[]; /** each bar's figure in words, for the pointer */ says: string[] }

/** Small charts side by side, one measure in each box, a bar a period and the same periods in every box: the newest in the page's ink, one below nothing in red, hanging from
 * the line. Pointing at a period in one box marks it, and says its figure, in all of them. A box's height is the page's. */
export function SmallBars({ boxes, cols, label, testId = "small-bars" }: { boxes: SmallBox[]; cols: string[]; label: string; testId?: string }) {
  const [at, setAt] = useState<number | null>(null);
  return (
    <ul className="viz-small" aria-label={label} data-testid={testId} onPointerLeave={() => setAt(null)}>
      {boxes.map((b) => (
        <li key={b.id} data-box={b.id}>
          <div className="viz-small-h"><span>{b.name}{b.mark && <sup>{b.mark}</sup>}</span><b>{at == null ? b.now : b.says[at]}</b></div>
          <One box={b} cols={cols} at={at} onAt={setAt} />
        </li>))}
    </ul>
  );
}

function One({ box, cols, at, onAt }: { box: SmallBox; cols: string[]; at: number | null; onAt: (i: number | null) => void }) {
  const [ref, { w, h }] = useSize<HTMLDivElement>(), n = cols.length;
  const d = useMemo(() => {
    if (w < 40 || h < 30 || !n) return null;
    const xs = box.values.map((v) => v ?? 0), top = Math.max(0, ...xs), low = Math.min(0, ...xs), ih = h - 20, slot = w / n, bw = Math.max(2, Math.min(slot * 0.86, 44));
    return { Y: (v: number) => (top - v) / (top - low || 1) * ih, slot, bw, last: box.values.reduce<number>((m, v, i) => (v == null ? m : i), -1) };
  }, [box.values, w, h, n]);
  // years that all end in the same month are said by the year alone
  const yearly = new Set(cols.map((c) => c.split(" ")[0])).size === 1, short = (c: string) => (yearly ? c.replace(/^[A-Z][a-z]{2} (\d{4})$/, "$1") : c), mid = Math.floor((n - 1) / 2), wide = cols.length > 2 && w > 210;
  const move = (e: PointerEvent) => { if (d) { const r = e.currentTarget.getBoundingClientRect(); onAt(Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left) / d.slot)))); } };
  return (
    <div className="viz-small-p" ref={ref}>
      {d && (
        <svg width={w} height={h} role="img" aria-label={`${box.name}, ${cols[0]} to ${cols[n - 1]}: ${cols.map((c, i) => `${c} ${box.says[i]}`).join(", ")}.`} onPointerMove={move} onPointerDown={move}>
          {box.values.map((v, i) => { if (v == null) return null; const a = d.Y(Math.max(0, v)), z = d.Y(Math.min(0, v)), tall = Math.max(1.5, z - a);
            return <rect key={cols[i]} x={d.slot * i + (d.slot - d.bw) / 2} width={d.bw} y={v < 0 ? a : z - tall} height={tall} rx="1.5" data-c={box.tone === "plain" ? "plain" : v < 0 ? "loss" : i === d.last ? "now" : "was"} data-on={at === i ? "" : undefined} />; })}
          <line x1="0" x2={w} y1={d.Y(0)} y2={d.Y(0)} />
          {at == null ? <>
            <text x="0" y={h - 3}>{short(cols[0])}</text>{wide && <text x={d.slot * (mid + 0.5)} y={h - 3} textAnchor="middle">{short(cols[mid])}</text>}{n > 1 && <text x={w} y={h - 3} textAnchor="end">{short(cols[n - 1])}</text>}
          </> : <text className="on" x={Math.max(24, Math.min(w - 24, d.slot * (at + 0.5)))} y={h - 3} textAnchor="middle">{cols[at]}</text>}
        </svg>)}
    </div>
  );
}
