import { useState, type CSSProperties } from "react";
import { startBars } from "../../lib/sipPicture";
import { monthLong, pct } from "../../lib/format";
import "./startbars.css";

const css = (o: Record<string, string | number>) => o as CSSProperties;
/** What the same SIP made a year, a bar for the month it began in: the lowest red, the highest green, and with a dip rule a line across each bar for the plain SIP. The bar under the
 * pointer (or a finger) is said over the chart; every bar is in the table under it. */
export function StartBars({ runs, label, dip }: { runs: { start: string; xirr: number; plain_xirr?: number | null }[]; label: string; dip?: boolean }) {
  const [at, setAt] = useState<number | null>(null), { zero, bars } = startBars(runs), on = at == null ? null : runs[at];
  const say = (r: (typeof runs)[number]) => `Started ${monthLong(r.start)}: ${pct(r.xirr * 100, 1)} a year${dip && r.plain_xirr != null ? `, ${pct(r.plain_xirr * 100, 1)} with no dip rule` : ""}`;
  const point = (x: number, box: DOMRect) => setAt(Math.max(0, Math.min(runs.length - 1, Math.floor(((x - box.left) / box.width) * runs.length))));
  return (
    <figure className="startbars" aria-label={label}>
      <figcaption aria-hidden="true">{on ? say(on) : label}</figcaption>
      <ul aria-label={label} data-n={runs.length} onPointerMove={(e) => point(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerDown={(e) => point(e.clientX, e.currentTarget.getBoundingClientRect())} onPointerLeave={() => setAt(null)}>
        <s aria-hidden="true" style={css({ top: `${zero}%` })} />
        {bars.map((b, i) => <li key={`${b.start}-${i}`} data-tone={b.tone || undefined} data-on={i === at ? "" : undefined}><i aria-hidden="true" style={css({ top: `${b.top}%`, height: `${b.height}%`, "--i": i })} />{b.plain != null && <u aria-hidden="true" style={css({ top: `${b.plain}%` })} />}<span className="sr-only">{say(runs[i])}</span></li>)}
      </ul>
      <p aria-hidden="true"><span>{monthLong(runs[0].start)}</span>{dip && <span className="startbars-key"><u />no dip rule</span>}<span>{monthLong(runs[runs.length - 1].start)}</span></p>
    </figure>);
}
