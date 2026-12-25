import type { ReactNode } from "react";
import { madeOf, type Part } from "../../lib/viz";

/** What a whole is made of, as one band: each part as wide as its share, its name and its largest company under it. On a phone the parts are rows with bars.
 * Parts under 1% are too thin to draw: they are named in words. */
export function MadeOf({ title, note, parts }: { title: ReactNode; note?: (small: Part[]) => ReactNode; parts: Part[] }) {
  const { shown, small } = madeOf(parts);
  if (shown.length < 2) return null;
  const under = (p: (typeof shown)[number]) => {
    const n = p.count ?? 0;
    return p.lead ? (n > 1 ? `${p.lead}, ${n - 1} more` : p.lead) : n ? `${n} ${n === 1 ? "company" : "companies"}` : "";
  };
  return (
    <section className="viz-made" aria-label={typeof title === "string" ? title : undefined} data-testid="made-of">
      <div className="viz-headline"><h3>{title}</h3>{note && <span className="k-note">{note(small)}</span>}</div>
      <ul>
        {shown.map((p, i) => (
          <li key={p.id} style={{ flexGrow: p.share, ["--s" as string]: `${p.share}%` }} data-step={Math.min(i, 7)} className={p.share < 9 ? "thin" : undefined}>
            <span className="viz-made-bar"><b>{p.share < 9.5 ? p.share.toFixed(p.share < 3 ? 1 : 0) : Math.round(p.share)}%</b></span>
            <span className="viz-made-name">{p.name}</span>
            <span className="viz-made-lead">{under(p)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
