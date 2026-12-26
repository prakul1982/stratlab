import type { CSSProperties } from "react";
import "./addbox.css";

const at = (v: number): CSSProperties => ({ left: `${v}%` });
/** A line from a period's lowest price to its highest with a dot where the price stands, and a tick for an average. The places are 0 to 100; `label` says it in words. */
export function RangeMark({ value, tick, label }: { value: number | null; tick?: number | null; label: string }) {
  if (value == null) return null;
  return <span className="viz-range" role="img" aria-label={label} title={label}>{tick != null && <u style={at(tick)} />}<i style={at(value)} /></span>;
}
