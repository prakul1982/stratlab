import type { CSSProperties } from "react";
import { NOTCHES, pulledTo, valueNotch, type Spread } from "../../lib/scatter";
import "./scatter.css";

const rail = (a: number, z: number) => ({ "--a": `${a / NOTCHES * 100}%`, "--z": `${z / NOTCHES * 100}%` }) as CSSProperties;

/** One number filter as a picture: a bar for each part of its range (how many companies sit there), the ones the limits keep in blue, and a handle for each limit. A
 * handle at its end means no limit. The typed boxes beside it hold the same two numbers. */
export function SpreadSlider({ label, spread, min, max, onChange, fmt }: { label: string; spread: Spread; min: number | null; max: number | null;
  onChange: (side: "min" | "max", v: number | null) => void; fmt: (v: number) => string }) {
  const a = valueNotch(spread, min, "min"), z = valueNotch(spread, max, "max"), top = Math.max(...spread.bins, 1), n = spread.bins.length;
  const pull = (side: "min" | "max", notch: number) => onChange(side, side === "min" ? pulledTo(spread, side, a, Math.min(notch, z - 1)) : pulledTo(spread, side, z, Math.max(notch, a + 1)));
  const said = (v: number | null, none: string) => (v == null ? none : fmt(v));
  return (
    <div className="viz-spread" data-testid="spread" data-idle={min == null && max == null ? "" : undefined}>
      <svg viewBox={`0 0 ${n * 8} 38`} preserveAspectRatio="none" aria-hidden="true">
        {spread.bins.map((c, i) => { const hgt = c ? Math.max(2, Math.sqrt(c / top) * 36) : 0, mid = (i + 0.5) / n * NOTCHES;
          return <rect key={i} className={mid >= a && mid <= z ? "in" : undefined} x={i * 8 + 0.8} width={6.4} y={38 - hgt} height={hgt} rx="1" />; })}
      </svg>
      <span className="viz-rail" style={rail(a, z)} />
      <input type="range" min={0} max={NOTCHES} value={a} aria-label={`${label}, lowest kept`} aria-valuetext={said(min, "no lowest limit")} onChange={(e) => pull("min", Number(e.target.value))} data-over={a > NOTCHES / 2 ? "" : undefined} />
      <input type="range" min={0} max={NOTCHES} value={z} aria-label={`${label}, highest kept`} aria-valuetext={said(max, "no highest limit")} onChange={(e) => pull("max", Number(e.target.value))} />
    </div>
  );
}
