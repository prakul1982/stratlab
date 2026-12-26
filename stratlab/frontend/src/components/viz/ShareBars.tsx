import type { CSSProperties } from "react";
import { Link } from "react-router-dom";
import "./share-bars.css";

// sizes that are the data itself
const long = (share: number): CSSProperties => ({ width: `${share * 100}%` });
const down = (n: number) => ({ "--rows": n }) as CSSProperties;

export interface ShareBar { id: string; name: string; /** its share of the whole, in percent; null draws no bar */ share: number | null; text: string; /** its full facts, on hover and for a screen reader */ facts?: string; href?: string; /** the bar's colour, when it isn't the page's blue */ tone?: "muted" | "down" }

/** What a whole is shared between, largest first: a name, a bar as long as its share and the figure. Two columns on a computer, read down the first and then the second; `one`: a
 * single column of money, each name over its bar. */
export function ShareBars({ rows, label, testId, one }: { rows: ShareBar[]; label: string; testId?: string; one?: boolean }) {
  const top = Math.max(1e-9, ...rows.map((r) => r.share ?? 0)), half = Math.ceil(rows.length / 2);
  return (
    <ul className="viz-shares" aria-label={label} data-testid={testId} data-one={one ? "" : undefined} style={down(half)}>
      {rows.map((r) => (
        <li key={r.id} data-bar={r.tone} title={r.facts}>
          {r.href ? <Link className="viz-share-n" to={r.href}>{r.name}</Link> : <span className="viz-share-n">{r.name}</span>}
          <span aria-hidden="true"><i style={long((r.share ?? 0) / top)} /></span>
          <b>{r.text}</b>
        </li>))}
    </ul>
  );
}
