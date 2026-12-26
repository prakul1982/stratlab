import type { CSSProperties } from "react";
import type { SpreadTone } from "./Spread";
import "./split-bars.css";

export interface SplitBar { id: string; name: string; /** the figure at the end of its line */ end: string; parts: { id: string; /** its amount and what it is: "₹1,25,000 tax-free" */ name: string; value: number; tone: SpreadTone | "ink" | string }[] }

// sizes that are the data itself
const wide = (share: number): CSSProperties => ({ width: `${share * 100}%` });
/** Amounts on one scale, each bar cut into what the amount is made of (Release 246): the name and its figure on one line, the bar under it, and every part in words under
 * that, so a part too thin to write in is still said. */
export function SplitBars({ rows, label, testId }: { rows: SplitBar[]; label: string; testId?: string }) {
  const sum = (r: SplitBar) => r.parts.reduce((n, p) => n + p.value, 0), top = Math.max(1e-9, ...rows.map(sum));
  return (
    <ul className="viz-split" aria-label={label} data-testid={testId}>
      {rows.map((r) => (
        <li key={r.id}>
          <span className="viz-split-n">{r.name}</span><b>{r.end}</b>
          <span className="viz-split-b" aria-hidden="true">{r.parts.map((p) => <i key={p.id} data-tone={p.tone} style={wide(p.value / top)} />)}</span>
          <span className="viz-split-p">{r.parts.map((p) => <span key={p.id} data-tone={p.tone}><i aria-hidden="true" />{p.name}</span>)}</span>
        </li>))}
    </ul>
  );
}
