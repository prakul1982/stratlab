import { useMemo, useState, type PointerEvent, type ReactNode } from "react";
import type { Tint } from "../kit/blocks";
import { useSize } from "./useSize";
import "./bands.css";

export interface BandOf { id: string; name: string; values: (number | null)[]; /** its colour's name: ink, blue, gold, sand, orange, flat */ tone?: string; /** or a colour of the blocks, where tiles under it name it */ tint?: Tint }

/** What a whole was made of, period by period: bands one over the other that add up to it (who owned a company), the first at the foot. `whole`: what the top stands for. */
export function Bands({ cols, bands, whole = 100, label, say, testId = "bands", children, bars }: { cols: string[]; bands: BandOf[]; whole?: number; label: string; say: (v: number) => string; testId?: string; children?: ReactNode; /** a column for each period, each named, instead of bands that run on */ bars?: boolean }) {
  const [box, { w, h }] = useSize<HTMLDivElement>();
  const [at, setAt] = useState<number | null>(null);
  const d = useMemo(() => {
    if (w < 60 || h < 40 || cols.length < 2) return null;
    const X = (i: number) => i / (cols.length - 1) * w, sums = cols.map(() => 0);
    const slot = w / cols.length, bw = Math.min(64, slot * 0.66);
    return bands.map((b) => {
      const under = [...sums]; cols.forEach((_, i) => { sums[i] = Math.min(whole, sums[i] + Math.max(0, b.values[i] ?? 0)); });
      const Y = (v: number) => (1 - v / whole) * h;
      if (bars) return sums.map((v, i) => { const x = slot * (i + .5) - bw / 2; return v > under[i] ? `M${x.toFixed(1)},${Y(v).toFixed(1)}h${bw.toFixed(1)}V${Y(under[i]).toFixed(1)}h${(-bw).toFixed(1)}Z` : ""; }).join("");
      return `M${sums.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).join("L")}L${under.map((v, i) => `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).reverse().join("L")}Z`;
    });
  }, [bands, cols, w, h, whole, bars]);
  const move = (e: PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(cols.length - 1, bars ? Math.floor((e.clientX - r.left) / w * cols.length) : Math.round((e.clientX - r.left) / w * (cols.length - 1))))); };
  const last = cols.length - 1, x = at == null ? 0 : bars ? (at + .5) / cols.length * w : at / last * w;
  const every = bars ? Math.max(1, Math.ceil(cols.length * 62 / Math.max(1, w))) : 1;
  return (
    <div className="viz-bands-box">
      <div className="viz-bands" data-bars={bars ? "" : undefined} ref={box} data-testid={testId} data-n={cols.length}>
        {d && <svg width={w} height={h} role="img" aria-label={`${label}, ${cols[0]} to ${cols[last]}. ${bands.map((b) => `${b.name} ${b.values[last] == null ? "no figure" : say(b.values[last]!)}`).join(", ")}.`} onPointerMove={move} onPointerDown={move} onPointerLeave={() => setAt(null)}>
          {d.map((p, i) => <path key={bands[i].id} data-tone={bands[i].tone} data-tint={bands[i].tint} d={p} />)}
          {at != null && !bars && <line x1={x} x2={x} y1="0" y2={h} />}</svg>}
        {at != null && <div className="viz-tip" style={x > w / 2 ? { right: w - x + 8 } : { left: x + 8 }}><b>{cols[at]}</b>{[...bands].reverse().map((b) => <span key={b.id}>{b.name} <strong>{b.values[at] == null ? "–" : say(b.values[at]!)}</strong></span>)}</div>}
      </div>
      <div className="viz-bands-x" data-bars={bars ? "" : undefined} aria-hidden="true">{bars ? cols.map((c, i) => <span key={c}>{(last - i) % every === 0 ? c : ""}</span>) : <><span>{cols[0]}</span><span>{cols[last]}</span></>}</div>
      {children}
    </div>
  );
}
