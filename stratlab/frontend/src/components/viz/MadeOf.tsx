import type { CSSProperties, ReactNode } from "react";
import { madeOf, type Part } from "../../lib/viz";

// sizes that are the data itself
const wide = (share: number): CSSProperties => ({ flexGrow: Math.max(share, 0.15) });
const long = (share: number) => ({ "--s": `${share}%` }) as CSSProperties;

/** What a whole is made of: one band, each part as wide as its share, and every part named under it with its share and its largest company. The names stand in
 * a list of their own, so a thin part's name is as readable as a wide one's, and a part too thin to draw is still there. On a phone each part is a row with its bar. */
export function MadeOf({ title, note, parts }: { title: ReactNode; note?: ReactNode; parts: Part[] }) {
  const { shown, small } = madeOf(parts), all = [...shown, ...small];
  if (all.length < 2) return null;
  const under = (p: Part) => {
    const n = p.count ?? 0;
    return p.lead ? (n > 1 ? `${p.lead}, ${n - 1} more` : p.lead) : n ? `${n} ${n === 1 ? "company" : "companies"}` : "";
  };
  const say = (v: number) => (v < 0.1 ? "under 0.1%" : v < 9.5 ? `${v.toFixed(v < 3 ? 1 : 0)}%` : `${Math.round(v)}%`);
  return (
    <section className="viz-made" aria-label={typeof title === "string" ? title : undefined} data-testid="made-of">
      <div className="viz-headline"><h3>{title}</h3>{note && <span className="k-note">{note}</span>}</div>
      <div className="viz-made-band" aria-hidden="true">
        {all.map((p, i) => <span key={p.id} data-step={Math.min(i, 7)} style={wide(p.share)}>{p.share >= 4 && <b>{say(p.share)}</b>}</span>)}
      </div>
      <ul>
        {all.map((p, i) => (
          <li key={p.id} data-step={Math.min(i, 7)} style={long(p.share)}>
            <i aria-hidden="true" />
            <span className="viz-made-name">{p.name}</span><b className="viz-made-share">{say(p.share)}</b>
            <span className="viz-made-lead">{under(p)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
