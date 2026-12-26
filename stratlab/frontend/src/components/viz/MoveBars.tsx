import { Link } from "react-router-dom";
import { signCls } from "../../lib/format";

export interface BarRow { id: string; name: string; title?: string; value: number | null; text: string; href?: string }

/** Names, each with a bar as long as its move and the figure at the end: green up, red down. `most`: the figure a full bar stands for (the largest here by itself). */
export function MoveBars({ rows, label, most, testId }: { rows: BarRow[]; label: string; most?: number; testId?: string }) {
  const top = most ?? Math.max(1e-9, ...rows.map((r) => Math.abs(r.value ?? 0)));
  return (
    <ul className="viz-bars" aria-label={label} data-testid={testId}>
      {rows.map((r) => (
        <li key={r.id}>
          {r.href ? <Link className="viz-bar-name" to={r.href} title={r.title}>{r.name}</Link> : <span className="viz-bar-name" title={r.title}>{r.name}</span>}
          <span><i className={`viz-bar ${(r.value ?? 0) < 0 ? "down" : (r.value ?? 0) > 0 ? "up" : ""}`} aria-hidden="true" style={{ width: `${Math.min(1, Math.abs(r.value ?? 0) / top) * 100}%` }} /></span>
          <span className={`viz-bar-v ${signCls(r.value, r.text)}`}>{r.text}</span>
        </li>))}
    </ul>
  );
}
