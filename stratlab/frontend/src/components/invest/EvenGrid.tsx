import { Children, type CSSProperties, type ReactNode } from "react";
import { evenRows } from "../kit/blocks";
import "./invest.css";

const tracks = (n: number): CSSProperties => ({ "--t": n } as CSSProperties), span = (n: number): CSSProperties => ({ "--s": n } as CSSProperties);
/** Boxes side by side with no hole at the end of the last row: up to `cols` on a computer, two on a small one (an odd last one takes the row), one on a phone. */
export function EvenGrid({ children, cols = 4, label, testId }: { children: ReactNode; cols?: number; label?: string; testId?: string }) {
  const list = Children.toArray(children), g = evenRows(list.length, cols);
  return <div className="inv-even" role="group" aria-label={label} data-testid={testId} style={tracks(g.tracks)}>{list.map((c, i) => <div key={i} style={span(g.span[i])}>{c}</div>)}</div>;
}
